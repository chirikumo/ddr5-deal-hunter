import { useCallback, useEffect, useState } from "react";

export async function api<T>(path: string, method = "GET", data?: unknown): Promise<T> {
  const response = await fetch("/api" + path, {
    method,
    headers: { "X-DDR5-Request": "1", ...(data === undefined ? {} : { "Content-Type": "application/json" }) },
    body: data === undefined ? undefined : JSON.stringify(data)
  });
  if (!response.ok) {
    if (response.status === 401 && path !== "/login" && path !== "/session") document.dispatchEvent(new Event("auth-expired"));
    const error = await response.json().catch(() => null);
    throw new Error(typeof error?.detail === "string" ? error.detail : Array.isArray(error?.detail) ?
      error.detail.map((item: {loc: string[]; msg: string}) => item.loc.slice(1).join(".") + " · " + item.msg).join(" · ") :
      "La requête a échoué (" + response.status + ").");
  }
  return (response.headers.get("content-type")?.includes("application/json") ? await response.json() : await response.blob()) as T;
}

export function useData<T>(path: string, interval = 0) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision(value => value + 1), []);
  useEffect(() => {
    let current = true;
    const load = () => api<T>(path).then(value => {
      if (current) { setData(value); setError(""); }
    }).catch((failure: Error) => { if (current) setError(failure.message); });
    setData(undefined);
    setError("");
    if (!path) return;
    void load();
    const timer = interval > 0 ? window.setInterval(load, interval) : undefined;
    return () => { current = false; if (timer !== undefined) window.clearInterval(timer); };
  }, [path, interval, revision]);
  return { data, error, refresh };
}

const cents = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
let timezone = "Europe/Paris";
export const setZone = (zone: string) => { timezone = zone; };
export const money = (val?: number | null) => val == null ? "—" : cents.format(val / 100);
export const date = (val?: number | null) => val ? new Intl.DateTimeFormat("fr-FR", {
  timeZone: timezone, dateStyle: "short", timeStyle: "short"
}).format(new Date(val * 1000)) : "—";
export const calendarDay = (val: number) => new Intl.DateTimeFormat("fr-FR", {
  day: "numeric", month: "short", timeZone: "UTC"
}).format(new Date((val - 719163) * 86400000));
export const decimal = (n: number) => new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 }).format(n);
export const conditions = { new: "Neuf", refurbished: "Reconditionné", used: "Occasion", unknown: "État non renseigné" };
export const stocks: Record<string, string> = { in_stock: "En stock", out_of_stock: "Épuisé", preorder: "Précommande", unknown: "Stock non confirmé" };
export const periods = [7, 30, 90, 180, 365];
export const params = (items: Record<string, string | number | boolean | undefined>) =>
  "?" + new URLSearchParams(Object.entries(items).filter(([, value]) => value !== "" && value !== undefined).map(([k, v]) => [k, String(v)]));
export type Stock = "in_stock" | "out_of_stock" | "preorder" | "unknown";

export interface Specs {
  capacity: 32; modules: 2; per_module: 16; form: string;
  speed?: number; cl?: number; expo?: boolean; xmp?: boolean; rgb?: boolean; color?: string;
  height?: number; voltage?: number;
}
export interface Product {
  id: number; name: string; brand: string; image?: string; specs: Specs; ns?: number; added_at: number;
}
export interface Stats {
  days: number; min: number | null; max: number | null; median: number | null; average: number | null;
}
export interface Offer {
  id: number; product_id: number; source: string; merchant: string; url: string; seller?: string; condition: keyof typeof conditions;
  price: number; total?: number; shipping?: number; stock: Stock; destination: boolean; score?: number;
  assessment: {
    reasons?: string[]; confidence?: string; band?: string; anomaly?: boolean; inflated?: boolean;
    saving?: number; per_gb?: number; score_profile?: string; profiles?: Record<string, {name: string; score: number}>;
  };
  extra: {coupon?: string; flash?: boolean; warranty?: number; mpn?: string; gtin?: string; sale_direct?: boolean; shipping_estimated?: boolean; public_cache_age?: number; price_country?: string };
  last_seen: number; restock_at?: number; seller_score?: number;
}
export interface Catalogue {
  total: number; items: { product: Product; best?: Offer; shops: number }[];
}
export interface WebOffersData {
  checked_at: number | null;
  max_total: number | null;
  offers: {
    name: string; reference: string; merchant: string; seller: string | null; url: string;
    price: number; shipping: number; total: number;
  }[];
}
export interface ChartPoint { day: number; price: number; per_gb: number; kits?: number }
export interface Market {
  series: ChartPoint[]; summary: Stats;
  changes: Record<number, {change: number | null; kits: number}>;
  performance: {
    form: string; ns: number; expo?: boolean; xmp?: boolean; rgb?: boolean; color?: string;
    frequencies: {speed: number; median: number; kits: number}[];
  }[];
  cohorts: {
    form: string; speed: number; cl: number; expo?: boolean; xmp?: boolean; rgb?: boolean; color?: string;
    kits: number; ns: number; average: number; median: number; per_gb: number;
    brands: {name: string; index: number; kits: number}[]; merchants: {name: string; index: number; kits: number}[];
  }[];
}
export interface DashboardData {
  products: number; active_sources: number; deals_today: number; email_sent: number; desktop_sent: number;
  running: boolean; busy: boolean; smtp: boolean; last?: number; next?: number; errors: number;
  offer_channel: "desktop" | "email" | null;
  top: { product: Product; offer: Offer }[]; market: Market;
}
export interface Detail {product: Product; offers: Offer[]; stats: Record<string, Stats>; favorite?: number}
export interface HistorySeries { product: Product; points: ChartPoint[]; stats: Stats }
export interface Favorite { product: Product; target: number; offers: Offer[] }
export interface Profile {
  id?: number; name: string; enabled: boolean; email: boolean; brands: string[]; conditions: string[];
  [key: string]: string | string[] | number | boolean | null | undefined;
}
export interface Source {
  id: string; name: string; note: string; mode: "public" | "feed"; ready: boolean; enabled: boolean; interval: number;
  compare_url?: string | null;
  minimum: number; last?: number; next?: number; failures: number; details: string;
}
export interface AdminData {
  sources: Source[]; preferences: Record<string, boolean | number>; smtp: boolean; busy: boolean; scheduler: boolean;
  desktop_notifications: boolean; offer_channel: DashboardData["offer_channel"];
  resources: { peak_ram_mb: number; cpu_avg_pct: number; uptime_seconds: number };
  logs: { at: number; level: string; text: string }[];
}
export interface AlertRow {
  id: number; kind: string; status: string; subject: string; at: number; sent_at?: number; attempts: number; error?: string;
  channel: "desktop" | "email";
  merchant?: string; details: { product?: string; total?: number; score?: number; url?: string; source?: string; stock?: Stock }; live_stock?: Stock;
}
