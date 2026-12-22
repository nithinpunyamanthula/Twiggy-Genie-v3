"""One authority for the REST API and every MCP tool. Integer INR throughout."""

import json
import os
import time

from .catalogue import DISHES, combine, inspect_dish, search
from .db import Problem, connection, digest, dumps, secret, uid
from .models import (
    Cart,
    CartResult,
    Line,
    Order,
    Outcome,
    Preview,
    Profile,
    Restrictions,
    Search,
    Tracked,
)

PREVIEW_TTL = int(os.getenv("PREVIEW_SECONDS", "300"))
STEP = max(0.05, float(os.getenv("ORDER_STEP_SECONDS", "20")))
STATES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")


def user(c, u):
    r = c.execute("SELECT * FROM users WHERE id=?", (u,)).fetchone()
    if not r:
        raise Problem("UNAUTHORIZED", "User not found.", 401)
    return dict(r)


def profile(r):
    return Profile.model_validate_json(r["profile"])


def info(u):
    with connection() as c:
        r = user(c, u)
        return {"profile": profile(r), "email": r["email"]}


def invalidate(c, u, group=False):
    c.execute("DELETE FROM previews WHERE uid=?", (u,))
    if group:
        c.execute("DELETE FROM invites WHERE uid=?", (u,))


def change_profile(u, p, clear):
    with connection(True) as c:
        row = user(c, u)
        if json.loads(row["cart"]) and not clear:
            raise Problem(
                "CART_PRESENT", "Clear your cart before changing delivery preferences."
            )
        c.execute(
            "UPDATE users SET profile=?,cart='{}',rules='{}',version=version+1 WHERE id=?",
            (p.model_dump_json(), u),
        )
        c.execute("UPDATE sessions SET dialogue='{}' WHERE uid=?", (u,))
        invalidate(c, u, True)
    return info(u)


def find(u, s, menu=False):
    return search(info(u)["profile"], s, menu)


def materialize(c, r):
    p = profile(r)
    rules = combine(p, Restrictions.model_validate_json(r["rules"]))
    items = []
    for key, count in json.loads(r["cart"]).items():
        if key not in DISHES:
            raise Problem("NOT_FOUND", "Dish not found.", 404)
        dish = inspect_dish(p, rules, DISHES[key])
        items.append(
            Line(**dish.model_dump(), quantity=count, line_total=count * dish.price)
        )
    if len({x.restaurant_id for x in items}) > 1:
        raise Problem(
            "SINGLE_RESTAURANT",
            "Only one restaurant per order. Clear this cart or swap the current dish first.",
        )
    total = sum(x.line_total for x in items)
    if total > rules.budget:
        raise Problem(
            "BUDGET",
            f"₹{total:,} exceeds your ₹{rules.budget:,} limit. The cart was not changed.",
        )
    active = c.execute(
        "SELECT 1 FROM invites WHERE uid=? AND until>?", (r["id"], time.time())
    ).fetchone()
    return Cart(
        items=items,
        version=r["version"],
        restrictions=rules,
        total=total,
        eta_minutes=max((x.eta_minutes for x in items), default=0),
        address=p.address,
        city=p.city,
        group_active=bool(active),
    )


def view(u):
    with connection() as c:
        return CartResult(cart=materialize(c, user(c, u)))


def edit(c, u, x):
    r = user(c, u)
    if x.expected_version is not None and x.expected_version != r["version"]:
        raise Problem("STALE", "Your cart changed. Check it and try again.")
    items = json.loads(r["cart"])
    k = x.dish_id.upper()
    if x.action == "clear":
        items = {}
    elif x.action == "constrain":
        if not items:
            raise Problem("EMPTY", "Add an item before changing cart limits.")
    elif x.action == "remove":
        if k not in items:
            raise Problem("NOT_IN_CART", "Select an item in this cart.")
        del items[k]
    else:
        if k not in DISHES:
            raise Problem("NOT_FOUND", "Supply a valid dish ID.", 404)
        if x.action == "replace":
            old = x.replace_dish_id.upper()
            if old not in items:
                raise Problem("NOT_IN_CART", "Select an item to replace.")
            del items[old]
        items[k] = x.quantity + (items.get(k, 0) if x.action != "set" else 0)
        if items[k] > 50:
            raise Problem("QUANTITY", "Maximum 50 servings per dish.")
    # Validate the entire batch before publishing a single new version.
    for addition in x.additional_items:
        key = addition.dish_id.upper()
        items[key] = items.get(key, 0) + addition.quantity
        if items[key] > 50:
            raise Problem("QUANTITY", "Maximum 50 servings per dish.")
    extra = (
        combine(Restrictions.model_validate_json(r["rules"]), x)
        if items
        else Restrictions()
    )
    r.update(
        cart=json.dumps(items), rules=extra.model_dump_json(), version=r["version"] + 1
    )
    cart = materialize(c, r)
    c.execute(
        "UPDATE users SET cart=?,rules=?,version=? WHERE id=?",
        (r["cart"], r["rules"], r["version"], u),
    )
    invalidate(c, u, not items)
    return CartResult(
        cart=cart.model_copy(update={"group_active": cart.group_active and bool(items)})
    )


def modify(u, x):
    with connection(True) as c:
        return edit(c, u, x)


def snapshot(cart):
    return dumps(cart.model_dump(exclude={"group_active"}))


def authorize(c, u, cart, stage=1):
    token = secret()
    expiry = time.time() + PREVIEW_TTL
    c.execute(
        "INSERT OR REPLACE INTO previews VALUES(?,?,?,?,?)",
        (u, digest(token), snapshot(cart), expiry, stage),
    )
    return dict(
        cart=cart,
        confirmation_id=token,
        expires_at=expiry,
        requires_second_confirmation=cart.total > 2000,
    )


def preview(u):
    with connection(True) as c:
        cart = materialize(c, user(c, u))
        if not cart.items:
            raise Problem("EMPTY", "Your cart is empty.")
        return Preview(
            **authorize(c, u, cart),
            message="Show this exact preview and ask for explicit approval.",
        )


def place(u, confirmation_id):
    with connection(True) as c:
        rec = c.execute(
            "SELECT * FROM previews WHERE uid=? AND digest=? AND until>?",
            (u, digest(confirmation_id), time.time()),
        ).fetchone()
        if not rec:
            raise Problem(
                "INVALID_CONFIRMATION",
                "Preview expired, changed or already used. Review your cart again.",
            )
        cart = materialize(c, user(c, u))
        if not cart.items or snapshot(cart) != rec["snapshot"]:
            raise Problem("CHANGED", "Your order changed. Review it again.")
        if cart.total > 2000 and rec["stage"] == 1:
            return Outcome(
                **authorize(c, u, cart, 2),
                ok=False,
                code="CONFIRM_AGAIN",
                message="Over ₹2,000. No order placed. Obtain a separate second yes before using this new ID.",
            )
        oid = "TG-" + uid().upper()
        c.execute(
            "INSERT INTO orders VALUES(?,?,?,?,?,0)",
            (oid, u, snapshot(cart), time.time(), STEP),
        )
        invalidate(c, u, True)
        c.execute(
            "UPDATE users SET cart='{}',rules='{}',version=version+1 WHERE id=?", (u,)
        )
        return Outcome(
            order=as_order(
                c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
            ),
            message="Simulated order placed.",
        )


def as_order(r):
    cart = Cart.model_validate_json(r["snapshot"])
    t = r["placed"]
    n = min(4, max(0, int((time.time() - t) / r["step"])))
    state = "CANCELLED" if r["cancelled"] else STATES[n]
    return Order(
        order_id=r["id"],
        cart=cart,
        total=cart.total,
        status=state,
        placed_at=t,
        cancel_until=t + 2 * r["step"],
        delivery_at=t + 4 * r["step"],
        cancellable=state in STATES[:2],
    )


def history(u):
    with connection() as c:
        return [
            as_order(r)
            for r in c.execute(
                "SELECT * FROM orders WHERE uid=? ORDER BY placed DESC LIMIT 50", (u,)
            )
        ]


def lookup(c, u, oid):
    r = c.execute("SELECT * FROM orders WHERE uid=? AND id=?", (u, oid)).fetchone()
    if not r:
        raise Problem("ORDER_NOT_FOUND", "Order not found.", 404)
    return as_order(r)


def track(u, oid, cancel=False):
    with connection(cancel) as c:
        order = lookup(c, u, oid)
        if cancel:
            if not order.cancellable:
                raise Problem(
                    "TOO_LATE", "Cancellation is allowed until preparation starts."
                )
            c.execute("UPDATE orders SET cancelled=1 WHERE uid=? AND id=?", (u, oid))
            order = lookup(c, u, oid)
        return Tracked(order=order)


def invite(u, revoke=False):
    with connection(True) as c:
        if revoke:
            c.execute("DELETE FROM invites WHERE uid=?", (u,))
            return {"active": False}
        if not materialize(c, user(c, u)).items:
            raise Problem("EMPTY", "Add a dish to choose a restaurant first.")
        code = secret()
        c.execute(
            "INSERT OR REPLACE INTO invites VALUES(?,?,?)",
            (u, digest(code), time.time() + 1800),
        )
        return {"active": True, "invite": code}


def contribute(guest, code, change=None):
    """A link grants append-only access and a menu. It never returns the host's profile or address."""
    with connection(True) as c:
        h = c.execute(
            "SELECT uid FROM invites WHERE digest=? AND until>?",
            (digest(code), time.time()),
        ).fetchone()
        if not h:
            raise Problem("EXPIRED", "This group link is no longer active.", 404)
        host = h[0]
        r = user(c, host)
        cart = materialize(c, r)
        if not cart.items:
            raise Problem("EMPTY", "This group has ended.")
        g = profile(user(c, guest))
        p = profile(r)
        remaining = cart.restrictions.budget - cart.total
        if remaining <= 0:
            raise Problem("BUDGET", "The group has reached its budget.")
        constraints = combine(
            g,
            cart.restrictions,
            change or Restrictions(),
            Restrictions(budget=remaining),
        )
        menu = search(
            p,
            Search(
                restaurant_id=cart.items[0].restaurant_id,
                limit=25,
                **constraints.model_dump(),
            ),
            True,
        )
        if change:
            if (
                change.action != "add"
                or change.additional_items
                or change.quantity != 1
                or change.dish_id not in {d.id for d in menu.dishes}
            ):
                raise Problem("INVALID", "Choose one eligible serving.")
            from .models import Change

            edit(
                c,
                host,
                Change(
                    dish_id=change.dish_id, expected_version=change.expected_version
                ),
            )
            return {"added": True}
        return {
            "restaurant": cart.items[0].restaurant_name,
            "city": p.city,
            "dishes": menu.dishes,
            "version": cart.version,
        }
