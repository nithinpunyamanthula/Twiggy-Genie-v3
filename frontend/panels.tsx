import { useState, useEffect, useRef, ReactNode } from "react";
import {
  Store,
  ChevronRight,
  RotateCcw,
  ShoppingBag,
  Users,
  Clock3,
  Leaf,
  Search,
  Check,
  Minus,
  Plus,
  Trash2,
  X,
  SlidersHorizontal,
  Star,
  Flame,
  ShieldCheck,
  Clipboard,
  Wallet,
  UtensilsCrossed,
} from "lucide-react";
import {
  Profile,
  Config,
  Account,
  Cart,
  Dish,
  Order,
  api,
  diets,
  inr,
  tag,
} from "./api";

export function Modal({
  children,
  title,
  close,
}: {
  children: ReactNode;
  title: string;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
      aria-label={title}
    >
      <div className="modal-inner">
        <header className="row between">
          <h2>{title}</h2>
          <button onClick={close} className="icon" aria-label="Close">
            <X />
          </button>
        </header>
        <div className="modal-body">{children}</div>
      </div>
    </dialog>
  );
}
export function Details({ d }: { d: Dish }) {
  return (
    <div className="dish-copy">
      <div className="row name">
        <span
          className={"veg " + d.veg_type}
          title={d.veg_type}
          aria-label={d.veg_type}
        ></span>
        <b>{d.name}</b>
      </div>
      <div className="detail">
        {d.restaurant_name} · {d.id}
      </div>
      <div className="row meta">
        <span>
          <Star fill="#ffb630" color="#ffb630" />
          {d.rating}
        </span>
        <span>
          <Clock3 />
          {d.eta_minutes} min
        </span>
        <span>
          <Flame />
          {d.spice_level}/5
        </span>
        <span>
          {d.veg_type === "egg" ? "Egg" : diets[d.veg_type]}
          {d.jain_friendly ? " · Jain" : ""}
        </span>
      </div>
      <div className="detail">
        {d.allergens.length
          ? "Lists " + d.allergens.map(tag).join(", ")
          : "No allergens listed"}
      </div>
    </div>
  );
}
export function DishCard({
  d,
  add,
  disabled,
}: {
  d: Dish;
  add: () => void;
  disabled: boolean;
}) {
  return (
    <div className="dish-card row">
      <div className="dish-info">
        <Details d={d} />
        <div className="match">
          <ShieldCheck size={14} />
          {d.why || "Fits your profile and spending limit"}
        </div>
      </div>
      <div className="price">
        <b>{inr(d.price)}</b>
        <button
          className="outline"
          aria-label={"Add " + d.name + " " + d.id}
          disabled={disabled}
          onClick={add}
        >
          <Plus size={15} />
          Add
        </button>
      </div>
    </div>
  );
}
type Common = { p: Profile; cfg: Config };
export function Explore({
  p,
  cfg,
  add,
  cart,
  busy,
}: { add: (d: Dish) => void; cart: Cart; busy: boolean } & Common) {
  const [q, setQ] = useState(""),
    [filter, setFilter] = useState(""),
    [sort, setSort] = useState("rating"),
    [rows, setRows] = useState<Dish[] | null>(null),
    [err, error] = useState("");
  const [tab, setTab] = useState("Dishes");
  const [price, setPrice] = useState(""),
    [eta, setEta] = useState(""),
    [rating, setRating] = useState(""),
    [heat, setHeat] = useState("");
  const remaining = cart.restrictions.budget - cart.total;
  const [venue, setVenue] = useState(cart.items[0]?.restaurant_id || "");
  const [restaurants, setRestaurants] = useState<
    {
      name: string;
      id: string;
      cuisine: string;
      rating: number;
      distance_km: number;
      eta_minutes: number;
    }[]
  >([]);
  useEffect(() => {
    api("search", { ...cart.restrictions, limit: 20 })
      .then((v) => setRestaurants(v.restaurants))
      .catch((e) => error(e.message));
  }, []);
  useEffect(() => {
    setRows(null);
    error("");
    const controller = new AbortController();
    const timer = setTimeout(() => {
      api(
        "search",
        {
          ...cart.restrictions,
          budget: Math.max(1, remaining),
          max_price: Number(price) || undefined,
          min_rating: Number(rating),
          max_eta: eta
            ? Math.min(Number(eta), cart.restrictions.max_eta ?? 1440)
            : cart.restrictions.max_eta,
          ...(heat === "hot"
            ? { min_spice: 4 }
            : heat === "mild"
              ? { max_spice: 2 }
              : {}),
          query: q.trim(),
          cuisine: filter,
          sort_by: sort,
          limit: 100,
          restaurant_id: venue,
        },
        undefined,
        controller.signal,
      )
        .then((x) => setRows(x.dishes))
        .catch((e) => {
          if (!controller.signal.aborted) error(e.message);
        });
    }, 180);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [q, filter, sort, venue, price, eta, rating, heat, cart.version]);
  return (
    <div className="stack">
      <div className="tabs">
        {["Dishes", "Restaurants"].map((name) => (
          <button
            key={name}
            aria-pressed={tab === name}
            onClick={() => {
              setTab(name);
              setQ("");
            }}
          >
            {name}
          </button>
        ))}
      </div>
      <label className="field">
        <Search size={18} />
        <input
          value={q}
          maxLength={100}
          placeholder={"Search " + tab.toLowerCase() + " in " + p.city}
          onChange={(e) => setQ(e.target.value)}
          aria-label="Search menus"
        />
      </label>
      {tab === "Restaurants" ? (
        <div className="stack venues">
          <p className="tiny">
            Open restaurants matching your saved preferences in {p.city}. Times
            show the fastest eligible item.
          </p>
          {restaurants
            .filter((r) =>
              (r.name + " " + r.cuisine + " " + r.id)
                .toLowerCase()
                .includes(q.trim().toLowerCase()),
            )
            .map((r) => (
              <button
                key={r.id}
                className="venue row"
                onClick={() => {
                  setQ("");
                  setTab("Dishes");
                  setVenue(r.id);
                  setFilter("");
                  setHeat("");
                  setEta("");
                  setRating("");
                  setPrice("");
                }}
              >
                <Store />
                <span>
                  <b>{r.name}</b>
                  <small>
                    {r.cuisine} · {r.distance_km} km · {r.eta_minutes} min
                  </small>
                </span>
                <Star size={14} />
                {r.rating}
                <ChevronRight size={16} />
              </button>
            ))}
          {err && <p role="alert">{err}</p>}
          {!restaurants.some((r) =>
            (r.name + " " + r.cuisine + " " + r.id)
              .toLowerCase()
              .includes(q.trim().toLowerCase()),
          ) && <p>No matching restaurants.</p>}
        </div>
      ) : (
        <>
          <div className="grid2">
            <select
              aria-label="Cuisine"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              <option value="">All cuisines</option>
              {cfg.cuisines.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
            <select
              aria-label="Sort results"
              value={sort}
              onChange={(e) => setSort(e.target.value)}
            >
              <option value="rating">Top rated</option>
              <option value="price">Lowest price</option>
              <option value="eta">Fastest</option>
              <option value="light">Light meals</option>
            </select>
          </div>
          <select
            aria-label="Restaurant"
            value={venue}
            onChange={(e) => setVenue(e.target.value)}
          >
            <option value="">All restaurants</option>
            {restaurants.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} · {r.id}
              </option>
            ))}
          </select>
          <details className="filters">
            <summary>Price, delivery, rating and spice</summary>
            <div className="grid2">
              <label>
                Max price (₹)
                <input
                  type="number"
                  min="1"
                  max="100000"
                  placeholder={String(remaining)}
                  value={price}
                  onChange={(e) => setPrice(e.target.value)}
                />
              </label>
              <label>
                Max ETA (min)
                <input
                  type="number"
                  min="1"
                  max="1440"
                  value={eta}
                  placeholder="Any"
                  onChange={(e) => setEta(e.target.value)}
                />
              </label>
              <label>
                Venue rating
                <select
                  value={rating}
                  onChange={(e) => setRating(e.target.value)}
                >
                  <option value="">Any</option>
                  <option value="4">4.0+</option>
                  <option value="4.5">4.5+</option>
                </select>
              </label>
              <label>
                Spice
                <select value={heat} onChange={(e) => setHeat(e.target.value)}>
                  <option value="">Any</option>
                  <option value="mild">Mild (0–2)</option>
                  <option value="hot">Hot (4–5)</option>
                </select>
              </label>
            </div>
          </details>
          <p className="tiny">
            Showing up to 100 eligible dishes. Menu tags can’t guarantee kitchen
            safety. One restaurant per order.
          </p>
          {err ? (
            <p className="warning">{err}</p>
          ) : !rows ? (
            <p>Searching…</p>
          ) : rows.length ? (
            rows.map((d) => (
              <DishCard
                d={{
                  ...d,
                  why: inr(remaining - d.price) + " left in budget after one",
                }}
                key={d.id}
                disabled={
                  busy ||
                  (!!cart.items.length &&
                    cart.items[0].restaurant_id !== d.restaurant_id)
                }
                add={() => add(d)}
              />
            ))
          ) : (
            <p>No matching dishes. Try another filter or restaurant.</p>
          )}
        </>
      )}
    </div>
  );
}
export function Settings({
  p,
  cfg,
  hasCart,
  save,
}: { save: (p: Profile) => Promise<void>; hasCart: boolean } & Common) {
  const [draft, update] = useState<Profile>(p),
    [err, error] = useState(""),
    [pending, setPending] = useState(false);
  const merge = (patch: Partial<Profile>) => update({ ...draft, ...patch });
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        error("");
        setPending(true);
        try {
          await save(draft);
        } catch (e: any) {
          error(e.message);
        } finally {
          setPending(false);
        }
      }}
    >
      <div className="grid2">
        <label>
          Delivery city
          <select
            value={draft.city}
            onChange={(e) =>
              merge({ city: e.target.value, address: "", lat: null, lng: null })
            }
          >
            {cfg.cities.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Diet
          <select
            value={draft.diet}
            onChange={(e) => merge({ diet: e.target.value })}
          >
            {Object.entries(diets).map(([i, t]) => (
              <option key={i} value={i}>
                {t}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        Delivery address
        <input
          placeholder="Use demo city centre"
          maxLength={180}
          value={draft.address}
          onChange={(e) => merge({ address: e.target.value })}
        />
      </label>
      <details>
        <summary>Delivery coordinates for ETA</summary>
        <div className="grid2">
          {(["lat", "lng"] as const).map((k) => (
            <label key={k}>
              {k === "lat" ? "Latitude" : "Longitude"}
              <input
                type="number"
                step="any"
                min={k === "lat" ? -90 : -180}
                max={k === "lat" ? 90 : 180}
                value={draft[k] ?? ""}
                onChange={(e) =>
                  merge({
                    [k]: e.target.value === "" ? null : Number(e.target.value),
                  })
                }
              />
            </label>
          ))}
        </div>
        <p className="tiny">
          Enter both coordinates or use the city average. Street text alone does
          not change delivery time.
        </p>
      </details>
      <div className="grid2">
        <label>
          Order limit (₹)
          <input
            required
            type="number"
            min="1"
            max="100000"
            value={draft.budget || ""}
            onChange={(e) => merge({ budget: Number(e.target.value) })}
          />
        </label>
        <label>
          Max ETA (min)
          <input
            placeholder="No limit"
            type="number"
            min="1"
            max="1440"
            value={draft.max_eta ?? ""}
            onChange={(e) => merge({ max_eta: Number(e.target.value) || null })}
          />
        </label>
      </div>
      <div>
        <b>Avoid these allergens</b>
        <div className="wrap tags">
          {cfg.allergens.map((x) => (
            <button
              type="button"
              aria-pressed={draft.allergens.includes(x)}
              className="chip"
              key={x}
              onClick={() =>
                merge({
                  allergens: draft.allergens.includes(x)
                    ? draft.allergens.filter((a) => a !== x)
                    : [...draft.allergens, x],
                })
              }
            >
              {draft.allergens.includes(x) && <Check size={14} />}
              {tag(x)}
            </button>
          ))}
        </div>
      </div>
      <p className="tiny">
        Filters use the catalogue’s listed tags. Cross-contact and unlisted
        ingredients can’t be verified. Use a demo address.
      </p>
      {hasCart && (
        <label className="row warning">
          <input type="checkbox" required />
          Clear my current cart and close group links when saving.
        </label>
      )}
      {err && (
        <p role="alert" className="warning">
          {err}
        </p>
      )}
      <button disabled={pending} className="primary">
        Save preferences
      </button>
    </form>
  );
}

export function AccountForm({
  me,
  login,
  logout,
}: {
  me: Account;
  login: (t: string) => void;
  logout: () => void;
}) {
  const [signup, setMode] = useState(false),
    [err, error] = useState(""),
    [busy, setBusy] = useState(false);
  if (me.email)
    return (
      <div className="stack">
        <b>{me.email}</b>
        <p>Sign in again to see your saved cart, preferences and orders.</p>
        <button className="outline" onClick={logout}>
          Sign out
        </button>
      </div>
    );
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const values = Object.fromEntries(
          new FormData(e.currentTarget).entries(),
        );
        setBusy(true);
        try {
          const r = await api("auth/" + (signup ? "signup" : "login"), {
            ...values,
            ...(signup ? { profile: me.profile } : {}),
          });
          login(r.token);
        } catch (ex: any) {
          error(ex.message);
        } finally {
          setBusy(false);
        }
      }}
    >
      <h3>{signup ? "Create an account" : "Sign in to Twiggy"}</h3>
      <p className="tiny">
        Guest carts and orders stay in this session. A new account starts with
        your current preferences.
      </p>
      <label>
        Email
        <input type="email" name="email" autoComplete="email" required />
      </label>
      <label>
        Password
        <input
          type="password"
          name="password"
          placeholder="At least 10 characters"
          minLength={10}
          maxLength={150}
          required
          autoComplete={signup ? "new-password" : "current-password"}
        />
      </label>
      {err && (
        <p role="alert" className="warning">
          {err}
        </p>
      )}
      <button className="primary" disabled={busy}>
        {signup ? "Create account" : "Sign in"}
      </button>
      <button
        type="button"
        className="link"
        onClick={() => {
          error("");
          setMode(!signup);
        }}
      >
        {signup ? "Already registered? Sign in" : "New here? Create an account"}
      </button>
    </form>
  );
}

export function GroupPanel({
  close,
  refresh,
  code,
  active,
}: {
  close: () => void;
  refresh: () => void;
  code: string;
  active: boolean;
}) {
  const [link, setLink] = useState(""),
    [menu, setMenu] = useState<{
      restaurant: string;
      city: string;
      dishes: Dish[];
      version: number;
    } | null>(null),
    [msg, setMsg] = useState(""),
    [pending, setPending] = useState(false);
  const join = () =>
    api("groups/join", { invite: code })
      .then(setMenu)
      .catch((e) => {
        setMenu(null);
        setMsg(e.message);
      });
  useEffect(() => {
    if (code) join();
  }, [code]);
  if (code)
    return (
      <div className="stack">
        <p>
          You can add one eligible serving at a time. Only the host can review
          and place this group order.
        </p>
        {msg && <p className="info">{msg}</p>}
        {menu && (
          <>
            <b>
              {menu.restaurant} · {menu.city}
            </b>
            {menu.dishes.length ? (
              menu.dishes.map((d) => (
                <DishCard
                  d={d}
                  key={d.id}
                  disabled={pending}
                  add={async () => {
                    setPending(true);
                    try {
                      await api("groups/join", {
                        invite: code,
                        change: {
                          dish_id: d.id,
                          expected_version: menu.version,
                        },
                      });
                      setMsg("Added " + d.name + " to the group cart.");
                      await join();
                    } catch (e: any) {
                      setMsg(e.message);
                      await join();
                    } finally {
                      setPending(false);
                    }
                  }}
                />
              ))
            ) : (
              <p>No remaining matches.</p>
            )}
          </>
        )}
        <button className="outline" onClick={close}>
          Back to my cart
        </button>
      </div>
    );
  return (
    <div className="stack">
      <p>
        Friends with this link can add dishes to your cart for 30 minutes. Each
        addition cancels the previous preview. Only you can approve checkout.
      </p>
      {link && (
        <>
          <input
            aria-label="Invite link"
            readOnly
            value={link}
            onFocus={(e) => e.currentTarget.select()}
          />
          <button
            className="primary"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(link);
                setMsg("Link copied.");
              } catch {
                setMsg("Select the link to copy it manually.");
              }
            }}
          >
            <Clipboard />
            Copy link
          </button>
        </>
      )}
      {!link && (
        <button
          className="primary"
          onClick={async () => {
            try {
              const x = await api("groups", {});
              setLink(location.origin + "/#join=" + x.invite);
              refresh();
            } catch (e: any) {
              setMsg(e.message);
            }
          }}
        >
          {active ? "Replace existing link" : "Create group link"}
        </button>
      )}
      {(active || link) && (
        <button
          className="outline"
          onClick={async () => {
            try {
              await api("groups", undefined, "DELETE");
              refresh();
              close();
            } catch (e: any) {
              setMsg(e.message);
            }
          }}
        >
          End group access
        </button>
      )}
      {msg && <p role="status">{msg}</p>}
    </div>
  );
}

export function OrderCard({
  o,
  cancel,
  reorder,
  busy,
}: {
  o: Order;
  reorder: () => void;
  cancel: () => void;
  busy: boolean;
}) {
  const steps = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
  ];
  const n = steps.indexOf(o.status);
  return (
    <div className="order-card stack">
      <div className="row between">
        <b>{tag(o.status.toLowerCase())}</b>
        <b>{inr(o.total)}</b>
      </div>
      {n >= 0 && (
        <div className="steps" aria-label={"Step " + (n + 1) + " of 5"}>
          {steps.map((s, i) => (
            <span key={s} className={i <= n ? "active" : ""} />
          ))}
        </div>
      )}
      <p>{o.cart.items.map((d) => d.quantity + " × " + d.name).join(", ")}</p>
      <div className="detail">
        {o.cart.items[0]?.restaurant_name} ·{" "}
        {new Date(o.placed_at * 1000).toLocaleString("en-IN")}
        <br />
        {o.order_id}
      </div>
      {n >= 0 && (
        <button className="link" disabled={busy} onClick={reorder}>
          <RotateCcw />
          Review same order
        </button>
      )}
      {o.cancellable && (
        <button className="outline" disabled={busy} onClick={cancel}>
          Cancel order
        </button>
      )}
    </div>
  );
}

export function CartPanel({
  cart: c,
  p,
  busy,
  open,
  send,
}: {
  cart: Cart;
  p: Profile;
  busy: boolean;
  open: (s: string) => void;
  send: (s: string, shown?: string) => void;
}) {
  const items = c.items;
  return (
    <>
      <section className="bag panel">
        <div className="row between section-head">
          <h2 className="row">
            <ShoppingBag size={21} />
            Your cart
            {items.length > 0 && (
              <span className="count">
                {items.reduce((n, d) => n + d.quantity, 0)}
              </span>
            )}
          </h2>
          {items.length > 0 && (
            <button
              className="link"
              disabled={busy}
              onClick={() => send("clear cart")}
            >
              Clear
            </button>
          )}
        </div>
        {items.length === 0 ? (
          <div className="empty">
            <img src="/assets/bag.svg" width="155" alt="" />
            <h3>Your cart is empty</h3>
            <p>
              Tell Genie what you’re craving
              <br />
              or browse nearby menus.
            </p>
            <button className="outline" onClick={() => open("Explore menus")}>
              <UtensilsCrossed size={16} />
              Explore menus
            </button>
          </div>
        ) : (
          <div className="cart-body stack">
            <div className="row between">
              <b>{items[0].restaurant_name}</b>
              <span className="row eta">
                <Clock3 size={14} /> {c.eta_minutes} min
              </span>
            </div>
            {items.map((d) => (
              <div className="cart-line stack" key={d.id}>
                <div className="row name">
                  <span className={"veg " + d.veg_type} />
                  <b>{d.name}</b>
                </div>
                <div className="row between">
                  <div className="stepper">
                    <button
                      aria-label={"Decrease " + d.name}
                      disabled={busy}
                      onClick={() =>
                        send(
                          d.quantity === 1
                            ? "remove " + d.id
                            : "set " + d.id + " to " + (d.quantity - 1),
                          "Reduce " + d.name,
                        )
                      }
                    >
                      {d.quantity === 1 ? <Trash2 /> : <Minus />}
                    </button>
                    {d.quantity}
                    <button
                      aria-label={"Increase " + d.name}
                      disabled={busy}
                      onClick={() =>
                        send(
                          "set " + d.id + " to " + (d.quantity + 1),
                          "Add one more " + d.name,
                        )
                      }
                    >
                      <Plus />
                    </button>
                  </div>
                  <b>{inr(d.line_total)}</b>
                </div>
              </div>
            ))}
            <div className="row between">
              <b>Total</b>
              <b>{inr(c.total)}</b>
            </div>
            <progress
              aria-label="Budget used"
              value={c.total}
              max={c.restrictions.budget}
            />
            <div className="detail">
              No extra fees · {inr(c.restrictions.budget - c.total)} left in
              budget
            </div>
            <button
              disabled={busy}
              className="primary"
              onClick={() => send("Review cart")}
            >
              Review order
            </button>
            <button
              disabled={busy}
              className="link"
              onClick={() => open("Group order")}
            >
              <Users />
              {c.group_active ? "Manage group link" : "Start a group order"}
            </button>
          </div>
        )}
      </section>
      <section className="panel prefs">
        <div className="row between">
          <h3 className="row">
            <SlidersHorizontal size={18} />
            Preferences
          </h3>
          <button
            disabled={busy}
            className="link"
            onClick={() => open("Your preferences")}
          >
            Edit
          </button>
        </div>
        <div className="pref-line">
          <Leaf color="#20915b" />
          <span>Diet</span>
          <b>{diets[p.diet]}</b>
        </div>
        <div className="pref-line">
          <Wallet />
          <span>Budget</span>
          <b>{inr(p.budget)}</b>
        </div>
        <div className="pref-line">
          <ShieldCheck />
          <span>Allergens</span>
          <b>
            {p.allergens.length ? p.allergens.map(tag).join(", ") : "None set"}
          </b>
        </div>
      </section>
    </>
  );
}
