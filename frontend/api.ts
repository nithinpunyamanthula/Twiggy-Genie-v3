export type Profile = {
  city: string;
  address: string;
  diet: string;
  allergens: string[];
  budget: number;
  lat: number | null;
  lng: number | null;
  max_eta: number | null;
};
export type Config = {
  cities: string[];
  allergens: string[];
  cuisines: string[];
  model: string | null;
};
export type Account = { profile: Profile; email: string | null };
export type Dish = {
  id: string;
  name: string;
  restaurant_id: string;
  restaurant_name: string;
  price: number;
  veg_type: string;
  jain_friendly: boolean;
  allergens: string[];
  rating: number;
  eta_minutes: number;
  spice_level: number;
  cuisine: string;
  why?: string;
};
export type Item = Dish & { quantity: number; line_total: number };
export type Cart = {
  items: Item[];
  total: number;
  version: number;
  eta_minutes: number;
  address: string;
  city: string;
  restrictions: {
    diet: string;
    allergens: string[];
    budget: number;
    max_eta?: number;
  };
  group_active: boolean;
};
export type Order = {
  order_id: string;
  placed_at: number;
  status: string;
  cart: Cart;
  total: number;
  cancellable: boolean;
  cancel_until: number;
};
export type Trace = {
  name: string;
  index: number;
  state: string;
  ms: number;
  ok?: boolean;
  matches?: number;
  code?: string;
};
export type Reply = {
  kind: string;
  pair_total?: number;
  browse_action?: { label: string; prompt: string };
  quantity?: number;
  text: string;
  cart?: Cart;
  order?: Order;
  review_id?: string;
  dishes?: Dish[];
  expires_at?: number;
  usage?: { engine: string };
};
export type Message = Reply & { prompt: string; traces: Trace[] };
export const tokenKey = "twiggy-session-v1";
export const token = () => sessionStorage.getItem(tokenKey);
export const setToken = (t: string) => sessionStorage.setItem(tokenKey, t);
export const inr = (x: number) => "₹" + x.toLocaleString("en-IN");
export const tag = (x: string) =>
  x.replaceAll("_", " ").replace(/^./, (s) => s.toUpperCase());
export const diets: Record<string, string> = {
  veg: "Vegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
  nonveg: "Non-vegetarian",
};
const headers = () => ({
  "Content-Type": "application/json",
  Authorization: "Bearer " + (token() || ""),
});
export async function api<T = any>(
  path: string,
  body?: unknown,
  method?: string,
  signal?: AbortSignal,
): Promise<T> {
  const r = await fetch("/api/" + path, {
    headers: headers(),
    method: method ?? (body !== undefined ? "POST" : "GET"),
    body: JSON.stringify(body),
    signal,
  });
  const data = await r
    .json()
    .catch(() => ({ message: "The server could not respond." }));
  if (!r.ok) {
    const e = Object.assign(new Error(data.message || "Request failed."), {
      status: r.status,
    });
    throw e;
  }
  return data;
}
export async function stream(
  path: string,
  body: unknown,
  receive: (event: string, data: any) => void,
  signal?: AbortSignal,
) {
  const r = await fetch("/api/" + path, {
    headers: headers(),
    body: JSON.stringify(body),
    method: body ? "POST" : "GET",
    signal,
  });
  if (!r.ok || !r.body)
    throw new Error((await r.json()).message || "Unable to connect");
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += value.replace(/\r/g, "");
      let i;
      while ((i = buffer.indexOf("\n\n")) !== -1) {
        const [a, b] = buffer.slice(0, i).split("\n");
        buffer = buffer.slice(i + 2);
        if (b?.startsWith("data: "))
          receive(a.slice(7), JSON.parse(b.slice(6)));
      }
    }
  } finally {
    reader.releaseLock();
  }
}
