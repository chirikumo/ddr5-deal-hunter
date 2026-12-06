import { type ReactNode } from "react";
import { Activity, ArrowDownRight, ArrowUpRight, CircleAlert, LoaderCircle, MemoryStick, Radio, TrendingUp } from "lucide-react";
import { Area, AreaChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  type ChartPoint, type HistorySeries, type Offer, type Product, type Stats, calendarDay, date, decimal, money, stocks
} from "./data";

export function Head({ title, text, action }: { title: string; text?: string; action?: ReactNode }) {
  return <div className="page-head"><div><h1>{title}</h1>{text && <p>{text}</p>}</div>{action}</div>;
}

export function Empty({ title, detail, action, icon = <MemoryStick size={25} /> }: { title: string; detail?: string; action?: ReactNode; icon?: ReactNode }) {
  return <div className="empty"><div className="empty-icon">{icon}</div><h3>{title}</h3>
    {detail && <p>{detail}</p>}{action}</div>;
}

export function Failure({ error }: { error: string }) {
  return <div role="alert" className="notice error"><CircleAlert size={18} />{error}</div>;
}

export function Loading() {
  return <div className="empty" role="status"><LoaderCircle className="animate-spin" size={23} /> Chargement…</div>;
}

export function ProductArt({ product }: { product: Product }) {
  return <div className="product-art">{product.image ?
    <img alt="" src={product.image} loading="lazy" referrerPolicy="no-referrer"
      onError={e => { e.currentTarget.hidden = true; }} /> : null}
    <MemoryStick size={29} strokeWidth={1.4} aria-hidden="true" />
  </div>;
}

export function ProductInfo({ product }: { product: Product }) {
  return <div className="product-info"><ProductArt product={product} /><div>
    <a className="product-name" href={"#kit/" + product.id}>{product.name}</a>
    <div className="subtle">{product.brand} · {product.specs.speed ? decimal(product.specs.speed) + " MT/s" : "Fréquence inconnue"}
      {product.specs.cl ? " · CL" + product.specs.cl : ""}{product.specs.expo ? " · EXPO" : ""}</div>
  </div></div>;
}

export function Score({ score }: { score?: number }) {
  return score == null ? <span className="muted">—</span> :
    <span className={"score " + (score >= 85 ? "high" : score >= 70 ? "good" : "")}>{score}<small>/100</small></span>;
}

export function StockFlag({ stock }: { stock: string }) {
  return <span className={"stock " + (stock === "in_stock" ? "online" : "")}><i />{stocks[stock] || "Non revérifié"}</span>;
}

export function OfferLink({ offer }: { offer: Pick<Offer, "merchant" | "url"> }) {
  return <a className="icon-btn ext" aria-label={"Voir l’offre chez " + offer.merchant} href={offer.url}
    target="_blank" rel="noopener noreferrer"><ArrowUpRight size={17} /></a>;
}

export function Metrics({ stats }: { stats: Stats }) {
  return <div className="four-metrics">
    {[["Plus bas", stats.min], ["Médiane", stats.median], ["Moyenne", stats.average], ["Plus haut", stats.max]].map(([label, amount]) =>
      <div key={label}><span>{label}</span><strong>{money(amount as number)}</strong></div>)}
  </div>;
}

const chartProps = {
  tick: { fill: "#9199a2", fontSize: 11 },
  tickLine: false as const,
  axisLine: false as const
};
const tooltipStyle = { background: "#1c2229", border: "1px solid #343d46", borderRadius: 9, color: "#e9edf0" };

export function MarketChart({ points, perGb = false }: { points: ChartPoint[]; perGb?: boolean }) {
  const prop = perGb ? "per_gb" : "price";
  if (!points.length) return <div className="empty-chart">
    <div className="grid-lines" />
    <Empty title="En attente d’observations" detail="La courbe se remplit à partir des prix livrés et des stocks confirmés." icon={<Activity size={25} />} />
  </div>;
  return <div className="chart" aria-label="Graphique des prix observés">
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={points} margin={{ top: 16, right: 12, bottom: 0, left: 0 }}>
        <defs><linearGradient id="priceFill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor="#c6ef73" stopOpacity={0.28} /><stop offset="100%" stopColor="#c6ef73" stopOpacity={0.015} />
        </linearGradient></defs>
        <CartesianGrid vertical={false} stroke="#2b323a" strokeDasharray="4 5" />
        <XAxis dataKey="day" tickFormatter={calendarDay} minTickGap={23} {...chartProps} />
        <YAxis tickFormatter={money} width={66} domain={["auto", "auto"]} {...chartProps} />
        <Tooltip labelFormatter={value => calendarDay(Number(value))} contentStyle={tooltipStyle}
          formatter={value => [money(Number(value)), perGb ? "Prix par Go" : "Prix moyen"]} />
        <Area type="linear" dataKey={prop} stroke="#cbef83" strokeWidth={2} fill="url(#priceFill)"
          isAnimationActive={false} dot={points.length === 1} />
      </AreaChart>
    </ResponsiveContainer>
  </div>;
}

export function HistoryChart({ series, perGb }: { series: HistorySeries[]; perGb: boolean }) {
  const rows = new Map<number, Record<string, number>>();
  for (const {product, points} of series) for (const point of points) {
    const row = rows.get(point.day) || { day: point.day };
    row[String(product.id)] = point[perGb ? "per_gb" : "price"];
    rows.set(point.day, row);
  }
  const colors = ["#cbef83", "#66caf3", "#f0b879", "#bda0ff", "#fc8f9f"];
  if (!rows.size) return <Empty title="Aucune observation pour cette sélection" detail="Essayez une autre période ou un autre état du produit." icon={<TrendingUp size={24} />} />;
  return <><div className="chart history-chart">
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={[...rows.values()].sort((a, b) => a.day - b.day)} margin={{ top: 16, right: 16, bottom: 4, left: 0 }}>
        <CartesianGrid vertical={false} stroke="#2b323a" strokeDasharray="4 5" />
        <XAxis dataKey="day" tickFormatter={calendarDay} minTickGap={24} {...chartProps} />
        <YAxis tickFormatter={money} width={66} domain={["auto", "auto"]} {...chartProps} />
        <Tooltip labelFormatter={value => calendarDay(Number(value))} contentStyle={tooltipStyle} formatter={value => money(Number(value))} />
        {series.map((item, index) => <Line key={item.product.id} dataKey={String(item.product.id)} name={item.product.name}
          type="linear" stroke={colors[index]} strokeWidth={2} connectNulls={false} dot={item.points.length <= 6} isAnimationActive={false} />)}
      </LineChart>
    </ResponsiveContainer>
  </div><div className="legend">{series.map((item, index) => <span key={item.product.id}><i style={{ background: colors[index] }} />{item.product.name}</span>)}</div></>;
}

export function Trend({ change }: { change?: {change: number | null; kits: number} }) {
  if (!change || change.change == null) return <span className="muted">—</span>;
  const down = change.change <= 0;
  return <span className={"trend " + (down ? "down" : "up")}>
    {down ? <ArrowDownRight size={15} /> : <ArrowUpRight size={15} />}
    {change.change > 0 ? "+" : ""}{decimal(change.change)} % <small> · {change.kits} kit{change.kits > 1 ? "s" : ""}</small>
  </span>;
}

export function StatusLine({ running, busy, next, errors, count }: {
  running: boolean; busy: boolean; next?: number; errors: number; count: number
}) {
  const label = !running ? "Planificateur arrêté" : busy ? "Collecte en cours" : !count ? "Aucun flux actif" :
    errors ? "Collecte partielle" : "Surveillance active";
  return <div className="system-line"><span className={"status-pill " + (count && !errors && running ? "active" : "")}>
    <Radio size={15} />{label}</span>{next ? <span>Prochaine analyse · {date(next)}</span> : null}</div>;
}
