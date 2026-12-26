"""A small state machine. Only a dedicated affirmative turn can call place_order."""

import asyncio
import contextlib
import json
import logging
import re

from . import commerce, db
from .catalogue import combine
from .client import Tools, session
from .language import NO, YES, assisted, normalize, parse, servings
from .models import Restrictions, CITIES
from .recommend import comparison_request, comparison_text, pair, explain

ACTIVE = set()


def say(kind, text, **more):
    return {"kind": kind, "text": text, **more}


def choice(rows, *, distinct=False):
    seen = set()
    picks = []
    for d in rows:
        key = d["name"].split(" (")[0]
        if key in seen:
            continue
        seen.add(key)
        picks.append(d)
    if distinct:
        return picks[:3]
    return (picks + [d for d in rows if d not in picks])[:3]


def venue_hint(requested, venues):
    """Suggest a menu to inspect, never silently reinterpret a restaurant name."""

    def split(name):
        words = name.casefold().split()
        suffix = words.pop() if words and words[-1].isdigit() else None
        return words, suffix

    stem, suffix = split(requested)
    candidates = []
    for venue in venues:
        name, number = split(venue["name"])
        if stem and name == stem:
            candidates.append((0, venue))
        elif suffix and suffix == number:
            candidates.append((1, venue))
    if candidates:
        return min(candidates, key=lambda x: (x[0], -x[1]["rating"], x[1]["id"]))[1]


def terms(filters):
    return {
        k: v
        for k, v in filters.items()
        if k in ("budget", "allergens", "diet", "max_eta")
    }


class Turn:
    def __init__(self, user, token, text, review, tools):
        self.u = user
        self.token = token
        self.text = text
        self.t = normalize(text)
        self.review = review
        self.call = tools
        self.state = db.dialogue(token)
        self.usage = {"engine": "local", "cost_usd": 0}

    def save(self):
        db.dialogue(self.token, self.state)

    def fail(self, r):
        return say("blocked", r["message"], code=r["code"])

    def present(self, r, second=False):
        c = r["cart"]
        handle = db.secret()
        self.state["pending"] = {
            "key": r["confirmation_id"],
            "review": handle,
            "version": c["version"],
            "second": second,
            "expiry": r["expires_at"],
        }
        label = " + ".join(f"{d['quantity']} × {d['name']}" for d in c["items"])
        note = f"{label} from {c['items'][0]['restaurant_name']} · ₹{c['total']:,} · about {c['eta_minutes']} min."
        if second:
            note += " This is over ₹2,000. No order has been placed. Confirm again?"
        else:
            if c["total"] > 2000:
                note += " This needs two approvals."
            note += " Place this order?"
        return say(
            "confirm_again" if second else "preview",
            note,
            cart=c,
            review_id=handle,
            expires_at=r["expires_at"],
        )

    async def preview(self):
        r = await self.call("preview_order")
        if not r["ok"]:
            return self.fail(r)
        return self.present(r)

    async def mutate(self, cart, **args):
        r = await self.call("add_to_cart", expected_version=cart["version"], **args)
        if not r["ok"]:
            return self.fail(r)
        self.state.clear()
        if not r["cart"]["items"]:
            self.state.clear()
            return say("cleared", "Your cart is empty. What would you like to try?")
        self.state["focus"] = args.get("dish_id") or r["cart"]["items"][-1]["id"]
        return await self.preview()

    async def no_match(self, f, cart, balance, result, swapping):
        """Separate missing inventory from price constraints. Never make a substitute selection."""
        city = cart["city"]
        qty = f.get("quantity", 1)
        cause = result["code"]
        if cause == "OK":  # A swap that would put back the same item.
            cause = "FILTERED"
        source = next(
            (k for k in ("restaurant_name", "query", "cuisine") if f.get(k)), None
        )
        label = f.get(source, "food")
        self.state.clear()
        self.state["waiting"] = terms(f)
        if qty > 1 and not swapping:
            self.state["waiting"]["quantity"] = qty
        if cause == "VENUE_UNAVAILABLE":
            message = f"I couldn’t find an open restaurant named {label} in {city}."
        elif cause == "NOT_LISTED":
            message = f"No open menu in {city} lists {label} for this search."
        else:
            message = f"No eligible match for {label} in {city} within ₹{balance:,}."
        if f.get("allergens"):
            excluded = ", ".join(f["allergens"]).replace("_", " ")
            message += f" I excluded dishes tagged with {excluded}."

        # If the original food is available in a smaller quantity, keep the search
        # intact. The button requests a new read-only search, never a smaller order.
        unit_price = result.get("minimum_unit_price")
        if (
            not swapping
            and source
            and unit_price
            and unit_price <= balance < unit_price * qty
        ):
            fits = balance // unit_price
            unit = "serving" if fits == 1 else "servings"
            prompt = f"Show matching options for {fits} {unit}"
            self.state["retry"] = {
                "prompt": normalize(prompt),
                "version": cart["version"],
                "filters": {**f, "quantity": fits},
            }
            total = unit_price * qty
            return say(
                "unavailable",
                f"The lowest price for {label} is ₹{unit_price:,} each. "
                f"{qty} servings cost ₹{total:,}, ₹{total - balance:,} over your remaining budget. "
                f"Nothing was added. Show {fits} {unit} within ₹{balance:,} instead?",
                code="NO_MATCH",
                reason=cause,
                quantity=qty,
                dishes=[],
                browse_action={"label": prompt, "prompt": prompt},
                availability={
                    "city": city,
                    "field": source,
                    "target": label,
                    "remaining": balance,
                    "requested_floor": unit_price,
                    "alternative_floor": None,
                },
            )

        # Preserve hard filters while explicitly broadening the requested name or course.
        # These are read-only MCP searches. No description is returned by the catalogue.
        options, action, minimum = [], None, None
        course = bool(f.get("cuisine")) and not f.get("query")
        if not swapping:
            base = {
                k: v
                for k, v in f.items()
                if k
                in (
                    "min_rating",
                    "min_spice",
                    "max_spice",
                    "min_price",
                    "max_price",
                    "nonveg_only",
                    "veg_only",
                )
            }
            base.update(terms(f))
            base.update(
                budget=balance,
                quantity=qty,
                sort_by=f.get("sort_by", "price"),
                restaurant_id=cart["items"][0]["restaurant_id"]
                if cart["items"]
                else "",
                limit=20,
            )
            words = f.get("query", "").split()
            if not course and len(words) > 1:
                # Leave room for different dishes after grouping portion variants.
                related = await self.call(
                    "search_restaurants", query=words[0], **{**base, "limit": 100}
                )
                if not related["ok"]:
                    return self.fail(related)
                options = choice(related["dishes"], distinct=True)
            if not options:
                broad = await self.call("search_restaurants", **base)
                if not broad["ok"]:
                    return self.fail(broad)
                minimum = broad.get("minimum_unit_price")
                if not course:
                    options = choice(broad["dishes"], distinct=True)
                if cause == "VENUE_UNAVAILABLE":
                    near = venue_hint(label, broad.get("restaurants", []))
                    if near:
                        options = choice(near["matching_dishes"], distinct=True)
                        message += f" A different restaurant, {near['name']} ({near['id']}), has matching dishes."
                        action = {
                            "label": f"View {near['name']} menu",
                            "prompt": f"Show menu {near['id']}",
                        }

        question = "Which other dish should I check?"
        if options:
            explain(options, f, balance)
            self.state.update(
                picks=options,
                filters={**terms(f), "quantity": qty},
                version=cart["version"],
            )
            if len(options) > 1 and not action:
                action = {
                    "label": "Compare price and delivery",
                    "prompt": "Show price and delivery comparison",
                }
            if qty > 1:
                question = f"Which alternative would you like for {qty} servings within ₹{balance:,}?"
            else:
                question = "Which alternative would you like to review?"
        elif not swapping and minimum and minimum * qty > balance:
            fits = balance // minimum
            if qty > 1:
                message += f" Even the cheapest eligible alternative costs ₹{minimum * qty:,} for {qty} servings at ₹{minimum:,} each."
            else:
                message += (
                    f" Even the cheapest eligible alternative costs ₹{minimum:,}."
                )
            message += (
                f" That’s ₹{minimum * qty - balance:,} over your remaining budget."
            )
            if fits:
                unit = "serving" if fits == 1 else "servings"
                question = f"Your ₹{balance:,} cap covers at most {fits} {unit}. Which dish and serving count should I check?"
                action = {
                    "label": f"Show options for {fits} {unit}",
                    "prompt": f"Show other options for {fits} {unit}",
                }
            else:
                question = f"Your limit is ₹{balance:,}. Start a new chat to change the request limit. What else should I check?"
        elif course:
            question = f"Which other type of food should I check within ₹{balance:,}?"
            if minimum and not swapping:
                action = {
                    "label": f"Browse other courses within ₹{balance:,}",
                    "prompt": "Show other options",
                }
        elif qty > 1:
            question = (
                f"What other dish or serving count should I check within ₹{balance:,}?"
            )
        if action:
            # Preserve filters on the next read-only browse request.
            self.state["waiting"].update(
                {
                    k: v
                    for k, v in base.items()
                    if k
                    in (
                        "min_rating",
                        "min_spice",
                        "max_spice",
                        "min_price",
                        "max_price",
                        "nonveg_only",
                        "veg_only",
                    )
                }
            )
        return say(
            "unavailable",
            message + " Nothing was added. " + question,
            code="NO_MATCH",
            dishes=options,
            reason=cause,
            quantity=qty,
            browse_action=action,
            availability={
                "city": city,
                "field": source,
                "target": label,
                "remaining": balance,
                "alternative_floor": minimum,
            },
        )

    async def run(self):
        t = self.t
        pending = self.state.pop("pending", None)
        # Clear the old conversational approval before the first asynchronous call.
        self.save()
        if t in YES:
            if not pending and self.state.get("picks"):
                return say(
                    "options",
                    "Which of these dishes should I add?",
                    dishes=self.state["picks"],
                )
            if not pending or self.review != pending["review"]:
                return say(
                    "clarify",
                    "There’s no matching preview. Would you like to review your cart?",
                )
            r = await self.call("place_order", confirmation_id=pending["key"])
            if r["code"] == "CONFIRM_AGAIN":
                return self.present(r, True)
            if not r["ok"]:
                return self.fail(r)
            self.state.clear()
            o = r["order"]
            return say(
                "placed",
                f"Order placed for ₹{o['total']:,}. I’ll track it here.",
                order=o,
            )
        if t in NO or t.startswith(
            ("no thanks ", "don't order", "do not place", "do not order")
        ):
            return say(
                "declined", "I haven’t placed an order. You can still edit your cart."
            )
        if re.match(r"^(?:yes|haan|confirm)\b", t):
            return say(
                "clarify", "I’ve paused checkout. What would you like to change?"
            )
        if t == "new chat":
            self.state.clear()
            return say("reset", "New chat started.")
        if t in (
            "preview",
            "review",
            "review cart",
            "show cart",
            "checkout",
            "place order",
            "place the order",
            "order now",
            "view cart",
            "cart",
            "show my cart",
            "review order",
            "check out",
            "total",
            "how much",
            "kitna hua",
            "bill",
            "show total",
        ) or re.fullmatch(
            r"(?:what(?:'s| is)|show me) (?:my |the |cart )?(?:cart )?(?:total|bill|cost|price)(?: now)?|how much (?:is (?:it|that|my cart|the total)|does it cost|do i owe)",
            t,
        ):
            return await self.preview()
        if (
            re.search(r"\b(track|status|where is|cancel (?:my |the |tg-))", t)
            and "cart" not in t
        ):
            orders = commerce.history(self.u)
            if not orders:
                return say(
                    "clarify",
                    "There are no orders to track yet. What would you like to order?",
                )
            m = re.search(r"tg-[0-9a-f]{24}", t)
            cancel = t.startswith("cancel")
            if cancel and not re.fullmatch(
                r"cancel (?:my |the )?(?:(?:last |latest )?order|(?:order )?tg-[0-9a-f]{24})",
                t,
            ):
                return say(
                    "clarify", "Which order should I cancel? Select it in Orders."
                )
            if "tg-" in t and not m:
                return say("clarify", "Which order ID should I check?")
            if cancel and not m and sum(x.cancellable for x in orders) > 1:
                return say(
                    "clarify",
                    "Which order would you like to cancel? You can choose one in Orders.",
                )
            oid = m[0].upper() if m else orders[0].order_id
            r = await self.call(
                "cancel_order" if cancel else "track_order", order_id=oid
            )
            if not r["ok"]:
                return self.fail(r)
            o = r["order"]
            return say(
                "tracking",
                "Your order is " + o["status"].lower().replace("_", " ") + ".",
                order=o,
            )
        response = await self.call("view_cart")
        if not response["ok"]:
            return self.fail(response)
        c = response["cart"]
        lines = c["items"]
        if t in (
            "clear cart",
            "empty cart",
            "clear my cart",
            "start over",
            "new order",
            "reset cart",
            "clear",
        ):
            return await self.mutate(c, action="clear")
        if t in (
            "hello",
            "hi",
            "hey",
            "something",
            "anything",
            "something nice",
            "i am hungry",
            "i'm hungry",
            "food",
            "hungry",
            "kuch acha",
        ):
            return say(
                "clarify",
                "What sounds good — something spicy, a light meal or a particular dish?",
            )
        if any(
            re.search(r"\b" + city.lower() + r"\b", t) and city != c["city"]
            for city in CITIES
        ):
            return say(
                "clarify",
                f"Your delivery city is {c['city']}. Would you like to change it in Preferences?",
            )
        picks = self.state.get("picks", [])
        if picks and self.state.get("version") != c["version"]:
            limits = terms(self.state.get("filters", {}))
            self.state.clear()
            self.state["waiting"] = limits
            return say(
                "blocked",
                "Your cart changed. Please request fresh options.",
                code="STALE",
            )
        comparison = comparison_request(t)
        if comparison:
            if not picks:
                return say("clarify", "Which dishes would you like me to compare?")
            metric, selecting = comparison
            if not selecting:
                count = self.state["filters"].get("quantity", 1)
                return say(
                    "options",
                    comparison_text(picks, count, metric),
                    dishes=picks,
                    quantity=count,
                )
            # Route the selected ID through the same checks as a clicked dish card.
            selected = min(picks, key=lambda d: d[metric])
            t = "add " + selected["id"].lower()
        if t in ("add both", "add the pair", "add the combo"):
            bundle = self.state.get("pair")
            if not bundle or self.state.get("version") != c["version"]:
                return say("clarify", "Which meal combination should I check?")
            return await self.mutate(
                c,
                dish_id=bundle[0],
                additional_items=[{"dish_id": bundle[1]}],
                **terms(self.state["filters"]),
            )
        if re.search(r"\b(usual|reorder|same as last time|order again)\b", t):
            exact = re.fullmatch(r"reorder (tg-[0-9a-f]{24})", t)
            if "tg-" in t and not exact:
                return say("clarify", "Which past order should I review?")
            old = next(
                (
                    o
                    for o in commerce.history(self.u)
                    if o.status != "CANCELLED"
                    and (not exact or o.order_id == exact[1].upper())
                ),
                None,
            )
            if not old:
                return say(
                    "clarify",
                    "You have no previous orders yet. Which dish should we start with?",
                )
            if lines:
                return say(
                    "clarify",
                    "Your cart already has items. Would you like to clear it before reordering?",
                )
            prior_restrictions = self.state.get("waiting") or self.state.get(
                "filters", {}
            )
            request, error = parse("reorder" if exact else t)
            if error:
                return say("clarify", error)
            if set(request) - set(terms(request)):
                return say("clarify", "Should I show your previous dishes first?")
            rules = combine(
                Restrictions(**terms(prior_restrictions)),
                Restrictions(**terms(request)),
                Restrictions(**c["restrictions"]),
            ).model_dump(exclude_none=True)
            # A whole reorder is one atomic batch. Each line is revalidated before preview.
            m = await self.call(
                "get_menu", restaurant_id=old.cart.items[0].restaurant_id, **rules
            )
            ids = {d.id for d in old.cart.items}
            picks = [d for d in m.get("dishes", []) if d["id"] in ids]
            if exact or t in (
                "reorder",
                "order again",
                "same as last time",
                "reorder my last order",
            ):
                if len(picks) != len(ids):
                    return say(
                        "unavailable",
                        "Part of that order is unavailable under your current limits. Would you like alternatives?",
                    )
                first, *rest = old.cart.items
                return await self.mutate(
                    c,
                    dish_id=first.id,
                    quantity=first.quantity,
                    additional_items=[
                        {"dish_id": d.id, "quantity": d.quantity} for d in rest
                    ],
                    **rules,
                )
            if not picks:
                return say(
                    "unavailable",
                    "Your last order no longer matches this menu or profile. Would you like other options?",
                )
            self.state.clear()
            self.state.update(picks=picks, filters=rules, version=c["version"])
            return say(
                "options",
                "These dishes from your last order still match your profile. Which one would you like?",
                dishes=picks,
            )
        retry = self.state.pop("retry", None)
        retrying = bool(re.fullmatch(r"show matching options for [0-9]+ servings?", t))
        if retrying:
            if not retry or retry["prompt"] != t or retry["version"] != c["version"]:
                return say(
                    "clarify",
                    "That offer has changed. Which dish should I check again?",
                )
            f = retry["filters"]
        else:
            f, error = parse(t)
            if error:
                return say("clarify", error)
        previous = self.state.get("filters", {})
        prior = self.state.get("waiting") or previous
        self.state.pop("pair", None)
        if prior:
            sticky = combine(Restrictions(**terms(prior)), Restrictions(**terms(f)))
            f.update(sticky.model_dump(exclude_none=True, exclude_defaults=True))
        if len(re.findall(r"\bd\d{4}\b", t)) > 1 and not re.search(
            r"\b(swap|replace)\b", t
        ):
            return say("clarify", "Which single dish should I change first?")
        if re.match(r"^(?:show|view|find|check|what|tell|describe)\b", t) and f.get(
            "dish_id"
        ):
            result = await self.call("search_restaurants", **f)
            if not result["ok"]:
                return self.fail(result)
            if not result["dishes"]:
                return say(
                    "unavailable",
                    "That dish doesn’t match your profile or filters. What else should I check?",
                )
            self.state.clear()
            self.state.update(picks=result["dishes"], filters=f, version=c["version"])
            return say("options", "Would you like this dish?", dishes=result["dishes"])
        named = [
            d
            for d in lines
            if d["id"].lower() in t
            or (
                f.get("query")
                and all(w in d["name"].lower().split() for w in f["query"].split())
            )
        ]
        target = (
            named[0]
            if len(named) == 1
            else lines[0]
            if len(lines) == 1 and not f.get("dish_id")
            else None
        )
        if not target and not named and not f.get("query") and not f.get("dish_id"):
            target = next(
                (d for d in lines if d["id"] == self.state.get("focus")), None
            )
        browse = bool(
            re.search(
                r"\b(show|find|list|suggest|options|browse|menu|recommend|choices|right now|time of day|what|which|compare)\b",
                t,
            )
        )
        if (
            re.search(r"\b(?:or|either)\b", t)
            and f.get("query")
            and len(f["query"].split()) > 1
            and not f.get("allergens")
            and "or less" not in t
        ):
            return say("clarify", "Which one of those dishes should I look for first?")
        if t.startswith(("remove ", "delete ", "take out ")):
            if not target or (f.get("query") and not named):
                return say("clarify", "Which cart item should I remove?")
            if re.search(
                r"^(?:remove|delete|take out) (?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|ek|do|teen)\b",
                t,
            ):
                remaining = target["quantity"] - servings(t)
                if remaining < 0:
                    return say(
                        "clarify",
                        f"You have {target['quantity']} servings. How many should I remove?",
                    )
                if remaining:
                    return await self.mutate(
                        c,
                        dish_id=target["id"],
                        quantity=remaining,
                        action="set",
                        **terms(f),
                    )
            return await self.mutate(
                c, dish_id=target["id"], action="remove", **terms(f)
            )
        if t in ("add another", "one more", "add one more", "another one", "ek aur"):
            if not target:
                return say("clarify", "Which item should I add another serving of?")
            return await self.mutate(c, dish_id=target["id"], **terms(f))
        if re.search(
            r"^(?:make (?:it|that|them)|change (?:it )?to|double it|set d\d{4}|[a-z]+ kar do|two please)\b",
            t,
        ) and not re.search(r"(?:spic|mild|cheap|hotter)", t):
            if not target:
                if not lines and f.get("quantity"):
                    self.state["waiting"] = {**terms(f), "quantity": f["quantity"]}
                return say("clarify", "Which dish should I change the quantity of?")
            n = (
                target["quantity"] * 2
                if t == "double it"
                else (2 if t == "two please" else servings(t))
            )
            if n == 1 and not re.search(r"\b(1|one|ek)\b", t):
                return say("clarify", "How many servings would you like?")
            if n > 50:
                return say(
                    "clarify", "The limit is 50 servings. How many should I add?"
                )
            return await self.mutate(
                c, dish_id=target["id"], quantity=n, action="set", **terms(f)
            )
        if (
            lines
            and f
            and set(f) <= set(terms(f))
            and not browse
            and not re.search(
                r"\b(show|find|suggest|recommend|add|order|food|dinner|lunch|options)\b",
                t,
            )
        ):
            if f.get("budget", 0) > c["restrictions"]["budget"]:
                return say(
                    "clarify",
                    "This cart has a lower cap. Would you like to clear it and start a new order?",
                )
            return await self.mutate(c, action="constrain", **terms(f))
        if (
            previous
            and not lines
            and re.search(r"\b(?:cheaper|faster|milder|spicier)\b", t)
        ):
            anchor = next(iter(self.state.get("picks", [])), None)
            if anchor:
                for word, key, field, delta in (
                    ("cheaper", "max_price", "price", -1),
                    ("faster", "max_eta", "eta_minutes", -1),
                    ("milder", "max_spice", "spice_level", -1),
                    ("spicier", "min_spice", "spice_level", 1),
                ):
                    if word in t:
                        limit = anchor[field] + delta
                        if (
                            limit < 0
                            or (key in ("max_price", "max_eta") and limit == 0)
                            or (key == "min_spice" and limit > 5)
                        ):
                            return say(
                                "unavailable",
                                "That option is already at the limit. Which other dish should I check?",
                            )
                        f[key] = limit
                        browse = True
        swapping = not browse and bool(
            re.search(
                r"\b(swap|replace|milder|less spicy|make it milder|cheaper|spicier)\b",
                t,
            )
        )
        if swapping:
            old_text = re.split(r"\s+(?:with|for|to)\s+", t, 1)
            if len(old_text) > 1:
                before, _ = parse(old_text[0])
                old = [
                    x
                    for x in lines
                    if x["id"] == before.get("dish_id")
                    or (
                        before.get("query")
                        and all(
                            w in x["name"].lower().split()
                            for w in before["query"].split()
                        )
                    )
                ]
                if (before.get("dish_id") or before.get("query")) and len(old) != 1:
                    return say(
                        "clarify", "Which matching item in your cart should I replace?"
                    )
                if len(old) == 1:
                    target = old[0]
                f, error = parse(old_text[1])
                if error:
                    return say("clarify", error)
                if (
                    not before.get("dish_id")
                    and not before.get("query")
                    and len(lines) == 1
                ):
                    target = lines[0]
                f.update(
                    combine(
                        Restrictions(**terms(prior)),
                        Restrictions(**terms(before)),
                        Restrictions(**terms(f)),
                    ).model_dump(exclude_none=True, exclude_defaults=True)
                )
            if not target:
                return say(
                    "clarify", "Which item in the cart would you like me to swap?"
                )
            if f.get("dish_id") == target["id"]:
                f.pop("dish_id", None)
            if re.search("milder|less spicy|kam teekha", t):
                if target["spice_level"] < 1:
                    return say(
                        "unavailable",
                        "That’s already at spice level zero. Would you like another dish?",
                    )
                f["max_spice"] = target["spice_level"] - 1
                if not f.get("query") and not f.get("dish_id"):
                    f["query"] = target["name"].split(" (")[0]
            if "spicier" in t:
                f["min_spice"] = target["spice_level"] + 1
            if "cheaper" in t:
                f["max_price"] = target["price"] - 1
            f["quantity"] = target["quantity"]
            if len(lines) > 1 or ("max_spice" in f and not f.get("dish_id")):
                f["restaurant_id"] = target["restaurant_id"]
            if not set(f) - {"quantity", "restaurant_id", *terms(f)}:
                return say("clarify", "What should I replace it with?")
        ordinals = {"first": 0, "second": 1, "third": 2, "1": 0, "2": 1, "3": 2}
        match = re.fullmatch(
            r"(?:please )?(?:(?:add|order|choose|take|pick|i'll take|i want|go with) )?"
            r"(?:the )?(first|second|third|[123])(?: one| option)?(?: please)?",
            t,
        )
        if match:
            idx = ordinals[match[1]]
            if idx >= len(picks):
                return say("clarify", "Which dish would you like?")
            f["dish_id"] = picks[idx]["id"]
        elif not swapping and re.search(
            r"\b(?:cheapest|fastest|quickest|first|second|third) (?:one|option)\b", t
        ):
            # An unrecognized qualifier must never turn a reference into a
            # catalogue-wide purchase. Keep the new restrictions for the next turn.
            self.state.clear()
            self.state["waiting"] = {
                **terms(f),
                "quantity": f.get("quantity", previous.get("quantity", 1)),
            }
            return say(
                "clarify",
                "I need to recheck the choices with those changes. Which dish should I search for?",
            )
        if f.get("dish_id") and not swapping:
            if set(f) - {"dish_id", "quantity", *terms(f)}:
                selection = await self.call("search_restaurants", **f)
                if not selection.get("dishes"):
                    return say(
                        "blocked",
                        "That dish doesn’t match your filters. What should I check instead?",
                        code="FILTERED",
                    )
            # A selection inherits the offered count. A clarification can carry
            # a count too, but a missing one must not override a multi-serving offer.
            waiting = self.state.get("waiting", {})
            offered = previous if any(x["id"] == f["dish_id"] for x in picks) else {}
            if not re.search(r"\b(?:add|order|get) (?:one|1|ek)\b", t):
                f.setdefault(
                    "quantity", offered.get("quantity", waiting.get("quantity", 1))
                )
            return await self.mutate(
                c, dish_id=f["dish_id"], quantity=f.get("quantity", 1), **terms(f)
            )
        combo = bool(
            re.search(
                r"\b(?:meal combo|meal combination|two different dishes|pair of dishes|suggest a combo)\b",
                t,
            )
        )
        if combo and f.get("query") == "combo":
            f.pop("query")
        model_choice = False
        if (
            not swapping
            and not combo
            and not retrying
            and not f.get("dish_id")
            and not f.get("restaurant_id")
        ):
            local = f.copy()
            f, self.usage = await assisted(self.text, f, previous)
            model_choice = f != local
        refining = bool(
            previous
            and not swapping
            and not combo
            and re.search(
                r"\b(?:only|instead|those|them|ones|cheaper|faster|milder|spicier|under|within|without|no|avoid|make that|also|below|exclude)\b",
                t,
            )
            and not re.search(r"\b(?:other options|another dish)\b", t)
        )
        if refining:
            for k in (
                "quantity",
                "query",
                "cuisine",
                "restaurant_id",
                "min_spice",
                "max_spice",
                "min_rating",
            ):
                if k in previous and not (
                    k == "restaurant_id" and f.get("restaurant_name")
                ):
                    if k in ("min_spice", "max_spice") and (
                        "min_spice" in f or "max_spice" in f
                    ):
                        continue
                    f.setdefault(k, previous[k])
        if self.state.get("waiting") and not swapping:
            prior = self.state["waiting"]
            if re.search(
                r"\b(?:(?:add|order|get|for) (?:one|1|ek)\b|(?:one|1|ek) (?:serving|portion|plate)\b)",
                t,
            ):
                f.setdefault("quantity", 1)
            restrictions = combine(
                Restrictions(**terms(prior)), Restrictions(**terms(f))
            )
            f = {**prior, **f, **restrictions.model_dump(exclude_none=True)}
        other_options = t.startswith("show other options")
        if retrying or other_options:
            f.setdefault("sort_by", "price")
        if (
            not combo
            and not (set(f) - {"quantity", "allergens", "budget", "max_eta", "diet"})
            and not re.search(
                r"\b(?:surprise me|recommend|whatever|anything else|other options|food|something|lunch|dinner|meal|options|suggest|anything|first|second|third)\b",
                t,
            )
        ):
            self.state["waiting"] = f
            self.state.pop("picks", None)
            return say("clarify", "Which dish or cuisine would you like to try?")
        active = combine(Restrictions(**c["restrictions"]), Restrictions(**terms(f)))
        f.update(active.model_dump(exclude_none=True))
        qty = f.get("quantity", 1)
        balance = active.budget - c["total"] + (target["line_total"] if swapping else 0)
        if balance <= 0:
            return say(
                "blocked",
                "There’s no budget left for this edit. Please change the cart or your saved budget.",
                code="BUDGET",
            )
        if lines and not swapping:
            f.setdefault("restaurant_id", lines[0]["restaurant_id"])
        if f.get("min_spice", 0) > 5:
            return say(
                "unavailable",
                "That’s already at the maximum spice level. Would you like another dish?",
            )
        if combo:
            if qty != 1:
                return say(
                    "clarify",
                    "I can suggest one serving each of two dishes. What total budget should I use?",
                )
            found = await self.call(
                "search_restaurants",
                **{**f, "sort_by": "price", "limit": 100, "budget": balance},
            )
            if not found["ok"]:
                return self.fail(found)
            dishes = pair(found["dishes"], balance)
            if not dishes:
                self.state.clear()
                self.state["waiting"] = terms(f)
                return say(
                    "unavailable",
                    f"I couldn’t pair two different dishes within ₹{balance:,}. Should I look for a single dish?",
                )
            total = sum(d["price"] for d in dishes)
            self.state.clear()
            self.state.update(
                pair=[d["id"] for d in dishes],
                version=c["version"],
                filters=f,
                picks=dishes,
            )
            return say(
                "options",
                f"One of each from {dishes[0]['restaurant_name']} costs ₹{total:,} together. Add both?",
                dishes=explain(dishes, f, balance),
                pair_total=total,
            )
        if (
            "menu" in t
            and f.get("restaurant_id")
            and not f.get("cuisine")
            and not f.get("restaurant_name")
        ):
            result = await self.call(
                "get_menu",
                restaurant_id=f["restaurant_id"],
                **{
                    k: v
                    for k, v in f.items()
                    if k
                    in (
                        "query",
                        "quantity",
                        "min_price",
                        "min_rating",
                        "nonveg_only",
                        "sort_by",
                        "diet",
                        "allergens",
                        "max_eta",
                        "min_spice",
                        "max_spice",
                    )
                },
                max_price=min(balance, f.get("max_price", balance)),
                budget=balance,
            )
        else:
            result = await self.call(
                "search_restaurants", **{**f, "budget": balance, "limit": 12}
            )
        if not result["ok"]:
            return self.fail(result)
        rows = [d for d in result["dishes"] if not swapping or d["id"] != target["id"]]
        if not rows:
            return await self.no_match(f, c, balance, result, swapping)
        if not swapping and (refining or model_choice or browse):
            options = choice(rows, distinct=other_options) if "menu" not in t else rows
            explain(options, f, balance)
            self.state.update(picks=options, filters=f, version=c["version"])
            self.state.pop("waiting", None)
            return say(
                "options",
                f"Here are {len(options)} matching options in {c['city']}. Which would you like?",
                dishes=options,
            )
        if swapping:
            # Prefer a milder serving of the exact variant before changing portion or style.
            rows.sort(key=lambda d: d["name"] != target["name"])
        item = rows[0]
        return await self.mutate(
            c,
            dish_id=item["id"],
            quantity=qty,
            action="replace" if swapping else "add",
            replace_dish_id=target["id"] if swapping else "",
            **terms(f),
        )


async def run_turn(q, user, token, text, review, base):
    async def push(event, data):
        await q.put((event, data))

    sid = db.digest(token)
    if sid in ACTIVE:
        await push(
            "error",
            {"message": "Wait for the current reply before sending another message."},
        )
        await q.put(None)
        return
    ACTIVE.add(sid)
    try:
        async with session(base, token) as client:
            tools = Tools(client, push)
            turn = Turn(user, token, text, review, tools)
            result = await turn.run()
            turn.save()
            result.update(usage=turn.usage, tool_calls=tools.count)
        for part in re.findall(r"\S+\s*", result["text"]):
            await push("delta", {"text": part})
            await asyncio.sleep(0.005)
        await push("done", result)
    except Exception as ex:
        logging.error("Genie turn unavailable (%s)", type(ex).__name__)
        await push(
            "error",
            {
                "message": "I lost the connection. Check your cart and Orders before retrying."
            },
        )
    finally:
        ACTIVE.discard(sid)
        await q.put(None)


async def stream(user, token, text, review, base):
    queue = asyncio.Queue()
    task = asyncio.create_task(run_turn(queue, user, token, text, review, base))
    try:
        while (item := await queue.get()) is not None:
            name, data = item
            yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
