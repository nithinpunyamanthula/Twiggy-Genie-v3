import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Moon,
  ArrowUpRight,
  Utensils,
  Languages,
  MapPin,
  ChevronDown,
  ShoppingBag,
  Store,
  Clock3,
  Volume2,
  VolumeX,
  SquarePen,
  SendHorizonal,
  Mic,
  Sparkles,
  Flame,
  Salad,
  Sun,
  RotateCcw,
  Check,
  X,
  ShieldCheck,
  LoaderCircle,
  AlertCircle,
  WandSparkles,
  CheckCheck,
  AudioLines,
  UserRound,
  ReceiptText,
} from "lucide-react";
import {
  api,
  inr,
  diets,
  tag,
  stream,
  setToken,
  token,
  tokenKey,
  Message,
  Cart,
  Order,
  Account,
  Config,
  Dish,
} from "./api";
import {
  AccountForm,
  CartPanel,
  DishCard,
  Details,
  Explore,
  GroupPanel,
  Modal,
  OrderCard,
  Settings,
} from "./panels";
import "./main.css";
const greeting = [
  {
    img: "paneer",
    icon: Flame,
    title: "Spicy under ₹300",
    text: "Show me something spicy under ₹300",
  },
  {
    img: "salad",
    icon: Salad,
    title: "Light & healthy",
    text: "Find me a light healthy meal",
  },
  {
    img: "dosa",
    icon: Sun,
    title: "South Indian",
    text: "Show me South Indian food",
  },
];
const prompts = [
  ["Ready in 30 min", "Find food within 30 minutes", Clock3],
  ["Meal for two", "Suggest a meal combo", Utensils],
  ["Surprise me", "Surprise me", WandSparkles],
  ["My usual", "My usual", RotateCcw],
] as const;
function Welcome({ send }: { send: (t: string) => void }) {
  return (
    <section className="welcome">
      <div className="spark">
        <img src="/assets/genie.svg" alt="" />
        <i />
        <i />
        <i />
      </div>
      <h1>
        What are you <em>craving?</em>
      </h1>
      <p>Tell me your mood, budget or dietary needs.</p>
      <div className="ideas">
        {greeting.map(({ img, icon: Icon, title, text }) => (
          <button key={img} onClick={() => send(text)}>
            <img alt="" src={"/assets/" + img + ".jpg"} />
            <ArrowUpRight className="idea-arrow" size={20} />
            <span>
              <Icon size={17} />
              {title}
            </span>
          </button>
        ))}
      </div>
      <div className="wrap prompt-list">
        {prompts.map(([l, t, I]) => (
          <button key={l} className="chip" onClick={() => send(t)}>
            <I size={16} />
            {l}
          </button>
        ))}
      </div>
    </section>
  );
}
function Review({ c }: { c: Cart }) {
  return (
    <div className="review stack">
      {c.items.map((d) => (
        <div className="row between" key={d.id}>
          <Details d={d} />
          <b>
            {d.quantity} × {inr(d.price)}
          </b>
        </div>
      ))}
      <div className="row detail">
        <MapPin size={15} />
        {c.address}
      </div>
      <div className="row between">
        <b>Total incl. all fees</b>
        <b>{inr(c.total)}</b>
      </div>
      <div className="wrap safe">
        <span>
          <Check />
          {diets[c.restrictions.diet]} profile
        </span>
        <span>
          <Check />
          Within {inr(c.restrictions.budget)}
        </span>
        {!!c.restrictions.allergens.length && (
          <span>
            <ShieldCheck />
            No listed {c.restrictions.allergens.join(", ").replaceAll("_", " ")}
          </span>
        )}
      </div>
      <div className="tiny">
        Menu tags only. Kitchen cross-contact is unknown.
      </div>
    </div>
  );
}
function TraceList({ msg }: { msg: Message }) {
  const list = msg.traces;
  if (!list.length) return null;
  const last = list.at(-1)!;
  return (
    <details className="traces">
      <summary>
        {last.state === "running" ? (
          <>
            <LoaderCircle className="spin" />
            {tag(last.name)}…
          </>
        ) : (
          <>
            <CheckCheck />
            {list.length} tool call{list.length > 1 ? "s" : ""}
          </>
        )}
        <ChevronDown />
      </summary>
      {list.map((t) => (
        <div key={t.index} className="row between">
          <code>{t.name}</code>
          <span>
            {t.state === "running"
              ? "…"
              : (t.code === "OK" ? "Done" : t.code) + " · " + t.ms + " ms"}
          </span>
        </div>
      ))}
      {msg.usage && <div>Planner · {msg.usage.engine}</div>}
    </details>
  );
}
function App() {
  const [dark, setDark] = useState(
    () =>
      localStorage.getItem("twiggy-theme") === "dark" ||
      (!localStorage.getItem("twiggy-theme") &&
        matchMedia("(prefers-color-scheme:dark)").matches),
  );
  const [voice, setVoice] = useState(
    () => localStorage.getItem("twiggy-voice") || "en-IN",
  );
  useEffect(() => {
    const theme = dark ? "dark" : "light";
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("twiggy-theme", theme);
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", dark ? "#191926" : "#ffffff");
  }, [dark]);
  const [cfg, config] = useState<Config>(),
    [me, account] = useState<Account>(),
    [cart, setCart] = useState<Cart>(),
    [orders, setOrders] = useState<Order[]>([]);
  const [messages, change] = useState<Message[]>([]),
    [busy, working] = useState(false),
    [input, setInput] = useState(""),
    [speech, speak] = useState(false),
    [listening, listen] = useState(false);
  const [modal, open] = useState(""),
    [warn, notice] = useState(""),
    [join, setJoin] = useState(""),
    [fatal, failed] = useState("");
  const thread = useRef<HTMLDivElement>(null),
    mic = useRef<any>(null),
    field = useRef<HTMLTextAreaElement>(null),
    loading = useRef(false);
  async function refresh() {
    const [bag, history] = await Promise.all([api("cart"), api("orders")]);
    setCart(bag.cart);
    setOrders(history);
  }
  useEffect(() => {
    async function boot() {
      config(await api("config"));
      if (token()) {
        try {
          account(await api("profile"));
        } catch (e: any) {
          if (e.status !== 401) throw e;
          sessionStorage.removeItem(tokenKey);
        }
      }
      if (!token()) {
        setToken(
          (
            await api("eval/token", {
              city: "Hyderabad",
              diet: "veg",
              budget: 500,
              allergens: [],
            })
          ).token,
        );
        account(await api("profile"));
      }
      await refresh();
      const invite = new URLSearchParams(location.hash.slice(1)).get("join");
      if (invite) {
        setJoin(invite);
        open("Join group order");
        history.replaceState(null, "", "/");
      }
    }
    boot().catch((e) => failed(e.message));
  }, []);
  useEffect(() => {
    if (warn) {
      const timer = setTimeout(() => notice(""), 6000);
      return () => clearTimeout(timer);
    }
  }, [warn]);
  const live = orders
    .filter((o) => !["DELIVERED", "CANCELLED"].includes(o.status))
    .map((o) => o.order_id)
    .join(",");
  useEffect(() => {
    if (!live) return;
    const controller = new AbortController();
    // Leave connections available for MCP-backed chat and cart edits on HTTP/1.1.
    const ids = live.split(",");
    const poll = window.setInterval(
      () => {
        if (!controller.signal.aborted)
          api<Order[]>("orders", undefined, undefined, controller.signal)
            .then(setOrders)
            .catch(() => {});
      },
      ids.length > 3 ? 3000 : 12000,
    );
    for (const id of ids.slice(0, 3)) {
      stream(
        "orders/" + id + "/events",
        undefined,
        (event, o: Order) => {
          if (event === "order")
            setOrders((prev) =>
              prev.map((old) => (old.order_id === o.order_id ? o : old)),
            );
        },
        controller.signal,
      ).catch(() => {
        if (!controller.signal.aborted)
          notice(
            "Live tracking interrupted. Checking order status periodically.",
          );
      });
    }
    return () => {
      controller.abort();
      clearInterval(poll);
    };
  }, [live]);
  useEffect(() => {
    if (!cart?.group_active) return;
    const id = setInterval(
      () =>
        api("cart")
          .then((r) => setCart(r.cart))
          .catch(() => {}),
      2500,
    );
    return () => clearInterval(id);
  }, [cart?.group_active]);
  useEffect(() => {
    const t = thread.current;
    if (!t) return;
    const item = t.querySelector("article:last-child");
    if (!busy && item && messages.at(-1)?.dishes?.length) {
      t.scrollTop +=
        item.getBoundingClientRect().top - t.getBoundingClientRect().top;
    } else t.scrollTop = t.scrollHeight;
  }, [messages, busy, live]);
  const last = messages.at(-1);
  async function send(text: string, shown?: string) {
    text = text.trim();
    if (!text || loading.current) return;
    const cleared = text.toLowerCase() === "new chat";
    loading.current = true;
    working(true);
    open("");
    setInput("");
    notice("");
    if (field.current) field.current.style.height = "";
    const msg: Message = {
      prompt: shown ?? text,
      text: "",
      kind: "loading",
      traces: [],
    };
    const update = () =>
      change([...messages, { ...msg, traces: [...msg.traces] }]);
    if (!cleared) update();
    try {
      await stream(
        "chat",
        { text, review_id: last?.review_id ?? "no-preview" },
        (event, data) => {
          if (event === "error") throw new Error(data.message);
          if (event === "tool") msg.traces[data.index - 1] = data;
          if (event === "delta") msg.text += data.text;
          if (event === "done") Object.assign(msg, data);
          if (!cleared) update();
        },
      );
      if (msg.kind === "loading")
        throw new Error(
          "The reply was interrupted. Check Orders before retrying.",
        );
      if (cleared) change([]);
      if (speech && window.speechSynthesis && !cleared) {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(
          msg.text.replaceAll("₹", "rupees "),
        );
        utterance.lang = "en-IN";
        window.speechSynthesis.speak(utterance);
      }
    } catch (e: any) {
      notice(e.message);
      msg.text = e.message;
      msg.kind = "error";
      update();
    } finally {
      try {
        await refresh();
      } catch (e: any) {
        notice(e.message);
      }
      working(false);
      loading.current = false;
    }
  }
  function record() {
    if (listening) {
      mic.current?.stop();
      return;
    }
    const Recognition =
      (window as any).SpeechRecognition ||
      (window as any).webkitSpeechRecognition;
    if (!Recognition) {
      notice(
        "Voice input isn’t supported here. Try Chrome or Edge, or type your message.",
      );
      return;
    }
    try {
      const r = (mic.current = new Recognition());
      r.lang = voice;
      r.interimResults = false;
      r.maxAlternatives = 1;
      r.onresult = (e: any) => {
        setInput(e.results[0][0].transcript.slice(0, 800));
        field.current?.focus();
      };
      r.onend = () => listen(false);
      r.onerror = () => {
        listen(false);
        notice("I couldn’t hear you. Check microphone access or type instead.");
      };
      r.start();
      listen(true);
    } catch {
      notice("Voice input is unavailable.");
    }
  }
  if (fatal)
    return (
      <div className="center stack">
        <AlertCircle />
        <p>{fatal}</p>
        <button className="primary" onClick={() => location.reload()}>
          Try again
        </button>
      </div>
    );
  if (!me || !cart || !cfg)
    return (
      <div className="center">
        <LoaderCircle className="spin" />
        Loading Twiggy…
      </div>
    );
  const p = me.profile;
  const add = (d: Dish) => send("Add " + d.id, "Add " + d.name);
  const reorder = (o: Order) =>
    send(
      "Reorder " + o.order_id,
      "Reorder from " + o.cart.items[0].restaurant_name,
    );
  const cancel = (o: Order) =>
    send(
      "cancel " + o.order_id,
      "Cancel my order from " + o.cart.items[0]?.restaurant_name,
    );
  const bag = (
    <CartPanel p={p} cart={cart} send={send} busy={busy} open={open} />
  );
  const close = () => {
    open("");
    setJoin("");
  };
  return (
    <div className="app">
      <header className="top">
        <div className="width between row">
          <div className="row brand-loc">
            <div className="brand row">
              <img src="/assets/genie.svg" alt="" />
              <span>
                Twiggy <em>Genie</em>
              </span>
            </div>
            <span className="divide" />
            <button
              className="location"
              onClick={() => open("Your preferences")}
              disabled={busy}
            >
              <MapPin />
              {p.city}
              <ChevronDown size={15} />
            </button>
          </div>
          <div className="row utilities">
            <button
              className="icon theme"
              aria-label={dark ? "Light mode" : "Dark mode"}
              title={dark ? "Light mode" : "Dark mode"}
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <nav className="row" aria-label="Ordering tools">
              <button
                className="explore-nav"
                onClick={() => open("Explore menus")}
              >
                <Store />
                <span>Explore</span>
              </button>
              <button
                onClick={() => {
                  refresh().catch((e) => notice(e.message));
                  open("Orders");
                }}
                aria-label="Orders"
              >
                <ReceiptText />
                <span>Orders</span>
                {live && <i />}
              </button>
              <button
                className="mobile-bag"
                onClick={() => open("Your cart")}
                aria-label="Your cart"
              >
                <ShoppingBag />
                <span>Cart</span>
                {cart.items.length > 0 && <small>{cart.items.length}</small>}
              </button>
              <button
                className="avatar"
                onClick={() => open("Account")}
                disabled={busy}
                aria-label="Account"
              >
                {me.email ? <b>{me.email[0].toUpperCase()}</b> : <UserRound />}
                <span>Account</span>
              </button>
            </nav>
          </div>
        </div>
      </header>
      <div className="width layout">
        <section className="chat panel">
          <div className="row between section-head">
            <h2 className="row">
              <Sparkles className="purple" size={20} />
              Genie chat
            </h2>
            <div className="row actions">
              <button
                className="icon"
                title="Voice language and examples"
                aria-label="Voice language and examples"
                onClick={() => open("Languages")}
              >
                <Languages />
              </button>
              <button
                className="icon"
                title={speech ? "Mute replies" : "Read replies aloud"}
                aria-label="Read replies aloud"
                aria-pressed={speech}
                onClick={() => {
                  if (!window.speechSynthesis) {
                    notice("Voice output is unavailable in this browser.");
                    return;
                  }
                  window.speechSynthesis.cancel();
                  speak(!speech);
                }}
              >
                {speech ? <Volume2 /> : <VolumeX />}
              </button>
              <button
                className="new"
                onClick={() => {
                  if (messages.length) send("New chat");
                  else field.current?.focus();
                }}
                title="Start a new conversation and keep your cart"
                disabled={busy}
              >
                <SquarePen size={16} />
                New chat
              </button>
            </div>
          </div>
          <div className="thread" ref={thread}>
            {!messages.length ? (
              <Welcome send={send} />
            ) : (
              <div className="history" role="log" aria-label="Conversation">
                {messages.map((m, i) => {
                  const current = i === messages.length - 1 && !busy;
                  const o =
                    m.order &&
                    (orders.find((o) => o.order_id === m.order?.order_id) ??
                      m.order);
                  return (
                    <article key={i}>
                      <div className="bubble">{m.prompt}</div>
                      <div className="reply">
                        <img src="/assets/genie.svg" alt="Genie" width="32" />
                        <div className="reply-main">
                          <TraceList msg={m} />
                          <p aria-live={current ? "polite" : "off"}>
                            {m.text || (!m.traces.length ? "Thinking…" : "")}
                          </p>
                          {m.browse_action && current && (
                            <button
                              className="outline"
                              onClick={() => send(m.browse_action!.prompt)}
                            >
                              {m.browse_action.label}
                            </button>
                          )}
                          {m.dishes?.map((d) => (
                            <DishCard
                              d={d}
                              key={d.id}
                              disabled={!current}
                              add={() => add(d)}
                            />
                          ))}
                          {m.pair_total && current && (
                            <button
                              className="primary"
                              onClick={() => send("Add both")}
                            >
                              Add both · {inr(m.pair_total)}
                            </button>
                          )}
                          {m.cart && (
                            <>
                              <Review c={m.cart} />
                              {current &&
                                (m.cart.version === cart.version ? (
                                  <div className="row approvals">
                                    <button
                                      className="primary"
                                      onClick={() =>
                                        send(
                                          m.kind === "confirm_again"
                                            ? "Yes confirm again"
                                            : "Yes",
                                        )
                                      }
                                    >
                                      {m.kind === "confirm_again"
                                        ? "Confirm again"
                                        : "Yes, place order"}{" "}
                                      · {inr(m.cart.total)}
                                    </button>
                                    <button
                                      className="outline"
                                      onClick={() => send("No")}
                                    >
                                      No
                                    </button>
                                  </div>
                                ) : (
                                  <button
                                    className="outline"
                                    onClick={() => send("Review cart")}
                                  >
                                    Cart changed. Review again
                                  </button>
                                ))}
                            </>
                          )}
                          {o && (
                            <OrderCard
                              o={o}
                              cancel={() => cancel(o)}
                              reorder={() => reorder(o)}
                              busy={busy}
                            />
                          )}
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>
          <footer className="composer">
            <form
              className="entry"
              onSubmit={(e) => {
                e.preventDefault();
                send(input);
              }}
            >
              <textarea
                ref={field}
                rows={1}
                placeholder={
                  listening
                    ? "Listening…"
                    : "Ask Genie for a dish, cuisine or craving…"
                }
                aria-label="Message Genie"
                value={input}
                maxLength={800}
                onChange={(e) => {
                  setInput(e.target.value);
                  e.target.style.height = "0";
                  e.target.style.height =
                    Math.min(112, e.target.scrollHeight) + "px";
                }}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    send(input);
                  }
                }}
              />
              <button
                type="button"
                title="Dictate a message"
                aria-label="Dictate a message"
                aria-pressed={listening}
                className={"icon " + (listening ? "listening" : "")}
                onClick={record}
              >
                {listening ? <AudioLines /> : <Mic />}
              </button>
              <button
                className="send"
                aria-label="Send message"
                disabled={busy || !input.trim()}
              >
                {busy ? <LoaderCircle className="spin" /> : <SendHorizonal />}
              </button>
            </form>
            <p className="caption">
              <button
                className="language-link"
                onClick={() => open("Languages")}
              >
                English, Hinglish & Telugu
              </button>{" "}
              <span>·</span> Simulated orders
              {cfg.model && <span> · Gemini enabled</span>}
            </p>
          </footer>
        </section>
        <aside>{bag}</aside>
      </div>
      {warn && (
        <div className="toast row" role="alert">
          {warn}
          <button
            className="icon"
            aria-label="Dismiss"
            onClick={() => notice("")}
          >
            <X />
          </button>
        </div>
      )}
      {modal && (
        <Modal key={modal} title={modal} close={close}>
          {modal === "Languages" && (
            <div className="stack">
              <p>
                Genie understands English, Hinglish and common Telugu ordering
                phrases. Replies are in English.
              </p>
              <label>
                Dictation language
                <select
                  value={voice}
                  onChange={(e) => {
                    setVoice(e.target.value);
                    localStorage.setItem("twiggy-voice", e.target.value);
                  }}
                >
                  <option value="en-IN">English (India)</option>
                  <option value="te-IN">Telugu</option>
                </select>
              </label>
              <p className="tiny">
                Check the text before sending. Dictation depends on your browser
                and may use its speech service.
              </p>
              <b>Try a request</b>
              {[
                "Show me a meal combo",
                "Bhai spicy veg chahiye, peanuts nahi",
                "నాకు పనీర్ బిర్యానీ కావాలి",
              ].map((t) => (
                <button
                  className="outline"
                  key={t}
                  onClick={() => {
                    close();
                    setInput(t);
                    field.current?.focus();
                  }}
                >
                  {t}
                </button>
              ))}
            </div>
          )}
          {modal === "Explore menus" && (
            <Explore p={p} cfg={cfg} add={add} busy={busy} cart={cart} />
          )}
          {modal === "Your preferences" && (
            <Settings
              p={p}
              cfg={cfg}
              hasCart={!!cart.items.length}
              save={async (draft) => {
                account(
                  await api(
                    "profile?clear_cart=" + Boolean(cart.items.length),
                    draft,
                    "PUT",
                  ),
                );
                change([]);
                await refresh();
                close();
              }}
            />
          )}
          {modal === "Account" && (
            <>
              <button
                className="profile-intro row"
                onClick={() => open("Your preferences")}
              >
                <UserRound />
                <span>
                  <b>
                    {p.city} · {diets[p.diet]}
                  </b>
                  <small>Set up your delivery and food preferences</small>
                </span>
                <ArrowUpRight />
              </button>
              <AccountForm
                me={me}
                login={(t) => {
                  setToken(t);
                  location.reload();
                }}
                logout={() =>
                  api("auth/logout", {}).finally(() => {
                    sessionStorage.removeItem(tokenKey);
                    location.reload();
                  })
                }
              />
            </>
          )}
          {modal === "Your cart" && (
            <div className="mobile-cart stack">{bag}</div>
          )}
          {modal === "Orders" && (
            <div className="stack">
              {orders.length ? (
                orders.map((o) => (
                  <OrderCard
                    key={o.order_id}
                    o={o}
                    busy={busy}
                    cancel={() => cancel(o)}
                    reorder={() => reorder(o)}
                  />
                ))
              ) : (
                <>
                  <p>Your simulated orders will appear here.</p>
                  <button
                    className="outline"
                    onClick={() => open("Explore menus")}
                  >
                    Explore menus
                  </button>
                </>
              )}
            </div>
          )}
          {modal.includes("roup order") && (
            <GroupPanel
              code={join}
              close={close}
              active={cart.group_active}
              refresh={refresh}
            />
          )}
        </Modal>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
