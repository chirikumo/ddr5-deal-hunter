import { useState } from "react";
import { Activity, ArrowRight, Bell, Database, Heart, ListFilter, MemoryStick, Radar, Search, TrendingUp } from "lucide-react";
import {
  type Catalogue, type DashboardData, type Detail, type Market, type Offer, type HistorySeries, type Profile, type WebOffersData,
  api, conditions, date, decimal, money, params, periods, useData
} from "./data";
import {
  Empty, Failure, Head, HistoryChart, Loading, MarketChart, Metrics, OfferLink, ProductArt, ProductInfo, Score, StatusLine, StockFlag, Trend
} from "./ui";

function Quote({offer}: {offer?: Offer}) {
  if (!offer) return <>—</>;
  return <>{money(offer.total ?? offer.price)}
    {offer.total == null ? <div className="subtle">{offer.extra.price_country === "DE" ? "Tarif allemand TTC, hors port" : "Hors port"}</div> :
      offer.extra.shipping_estimated && <div className="subtle">Livré, estimé</div>}
    {(offer.extra.public_cache_age ?? 0) > 3600 && <div className="subtle">Fiche en cache · {Math.floor((offer.extra.public_cache_age ?? 0) / 3600)} h</div>}</>;
}

function WebOffersPanel() {
  const {data, error} = useData<WebOffersData>("/web-offers", 30000);
  return <section className="panel">
    <div className="panel-heading"><div className="section-title"><Search size={20} /><div>
      <h2>Offres de la veille Web</h2>
      <p>{data?.checked_at ? "Dernière vérification · " + date(data.checked_at) : "Marketplaces et autres boutiques en ligne"}</p>
    </div></div></div>
    {error ? <Failure error={error} /> : !data ? <Loading /> : !data.offers.length ?
      <Empty title={data.checked_at ? "Aucune offre récente" : "En attente du premier relevé Web"}
        detail={data.max_total ? "Prix maximal de la veille · " + money(data.max_total) + " livré" : undefined} /> :
      <div className="table-scroll"><table><thead><tr><th>Kit DDR5</th><th>Marchand</th><th>Prix du kit</th><th>Port France</th><th>Total livré</th><th /></tr></thead>
        <tbody>{data.offers.map(offer => <tr key={JSON.stringify([offer.reference, offer.merchant, offer.seller])}>
          <td><strong>{offer.name}</strong><div className="subtle">{offer.reference} · 2 × 16 Go</div></td>
          <td>{offer.merchant}{offer.seller && offer.seller !== offer.merchant && <div className="subtle">{offer.seller}</div>}</td>
          <td>{money(offer.price)}</td><td>{money(offer.shipping)}</td><td className="price">{money(offer.total)}</td>
          <td><OfferLink offer={offer} /></td>
        </tr>)}</tbody></table></div>}
  </section>;
}

export function Dashboard() {
  const { data, error } = useData<DashboardData>("/dashboard", 30000);
  if (!data) return <><Head title="Tableau de bord" text="Veille des kits DDR5 de bureau · 2 × 16 Go" />{error ? <Failure error={error} /> : <Loading />}</>;
  const cards = [
    { label: "Kits surveillés", amount: data.products, icon: <MemoryStick size={19} /> },
    { label: "Marchands actifs", amount: data.active_sources, icon: <Radar size={19} /> },
    { label: "Offres aujourd’hui", amount: data.deals_today, icon: <Activity size={19} /> },
    { label: "Notifications envoyées", amount: data.email_sent + data.desktop_sent, icon: <Bell size={19} /> }
  ];
  return <>
    <Head title="Tableau de bord" text="Veille des kits DDR5 de bureau · 2 × 16 Go"
      action={<StatusLine running={data.running} count={data.active_sources} busy={data.busy} next={data.next} errors={data.errors} />} />
    {error && <Failure error={error} />}
    <div className="metrics">{cards.map(card => <div className="panel metric" key={card.label}>
      <div className="metric-label">{card.label}<div className="metric-icon">{card.icon}</div></div><strong>{card.amount}</strong>
    </div>)}</div>
    <WebOffersPanel />
    <div className="dashboard-grid">
      <section className="panel market-panel">
        <div className="panel-heading"><div className="section-title"><TrendingUp size={20} /><div>
          <h2>Évolution du marché</h2><p>Prix moyen livré · France métropolitaine</p>
        </div></div><a className="text-link" href="#marche">Voir le marché <ArrowRight size={15} /></a></div>
        <div className="market-value"><strong>{money(data.market.summary.average)}</strong>
          <Trend change={data.market.changes[30]} /><span className="market-period">Sur 30 jours</span>
        </div>
        <MarketChart points={data.market.series} />
      </section>
      <section className="panel collect-panel">
        <div className="panel-heading"><div className="section-title"><Activity size={20} /><div><h2>État du bot</h2><p>Collecte et notifications</p></div></div></div>
        <dl className="system">
          <div><dt>Dernière analyse</dt><dd>{date(data.last)}</dd></div>
          <div><dt>Prochaine analyse</dt><dd>{date(data.next)}</dd></div>
          <div><dt>Sources en erreur</dt><dd>{data.errors}</dd></div>
          <div><dt>Canal des alertes</dt><dd>{data.offer_channel === "desktop" ? "Bureau" : data.offer_channel === "email" ? "E-mail" : "À configurer"}</dd></div>
        </dl><a className="button secondary wide" href="#administration">Gérer la collecte <ArrowRight size={16} /></a>
      </section>
    </div>
    <section className="panel">
      <div className="panel-heading"><div className="section-title"><Radar size={20} /><div><h2>Meilleures offres du moment</h2><p>Stock et prix relevés. Port estimé signalé le cas échéant.</p></div></div>
        <a className="text-link" href="#catalogue">Ouvrir le catalogue <ArrowRight size={15} /></a></div>
      {data.top.length ? <div className="table-scroll"><table className="offer-compact"><thead><tr><th>Kit DDR5</th><th>Marchand</th><th>Total livré</th><th>Score</th><th /></tr></thead>
        <tbody>{data.top.map(({ product, offer }) => <tr key={offer.id}>
          <td><ProductInfo product={product} /></td><td>{offer.merchant}</td><td className="price"><Quote offer={offer} /></td><td><Score score={offer.score} /></td><td><OfferLink offer={offer} /></td>
        </tr>)}</tbody></table></div> : <Empty title="Aucune offre disponible" detail={data.active_sources ?
          "La prochaine analyse relèvera les offres éligibles." :
          "Activez une source dans Administration pour commencer la surveillance."} action={!data.active_sources && <a className="button primary" href="#administration">Consulter les sources <ArrowRight size={16} /></a>} />}
    </section>
  </>;
}

export function Catalog() {
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [page, setPage] = useState(1);
  const [more, setMore] = useState(false);
  const [search, setSearch] = useState("");
  const { data, error } = useData<Catalogue>("/catalog" + params({ ...filters, page }));
  const prof = useData<Profile[]>("/profiles");
  const set = (key: string, value: string) => { setFilters(current => ({...current, [key]: value})); setPage(1); };
  return <><Head title="Catalogue DDR5" text="Kits DIMM 32 Go · 2 × 16 Go" />
    <WebOffersPanel />
    <section className="panel filter-panel">
      <div className="filter-line">
        <form className="search" onSubmit={e => { e.preventDefault(); set("q", search); }}>
          <Search size={18} /><input aria-label="Rechercher dans le catalogue" placeholder="Rechercher un kit ou une marque" value={search}
            onChange={e => { setSearch(e.target.value); if (!e.target.value) set("q", ""); }} />
          <button type="submit" className="small-button">Chercher</button>
        </form>
        <button className="button secondary" onClick={() => setMore(!more)} aria-expanded={more}><ListFilter size={16} /> Filtres</button>
        <label className="sort">Trier<select value={filters.sort || "score"} onChange={e => set("sort", e.target.value)}>
          <option value="score">Score</option><option value="price">Prix livré</option><option value="item_price">Prix article</option><option value="speed">Fréquence</option>
          <option value="latency">Latence réelle</option><option value="recent">Plus récents</option>
        </select></label>
      </div>
      {more && <div className="form-grid filter-extra">
        <label>Fréquence min. (MT/s)<input type="number" min={3200} max={20000} value={filters.min_speed || ""} onChange={e => set("min_speed", e.target.value)} /></label>
        <label>CL max.<input type="number" min={8} max={200} value={filters.max_cl || ""} onChange={e => set("max_cl", e.target.value)} /></label>
        <label>Prix livré max. (€)<input type="number" min={0} step="0.01"
          onChange={e => set("max_total", e.target.value ? String(Math.round(Number(e.target.value) * 100)) : "")} /></label>
        <label>État<select value={filters.condition || ""} onChange={e => set("condition", e.target.value)}>
          <option value="">Tous</option>{Object.entries(conditions).filter(([id]) => id !== "unknown").map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
        {[["expo", "AMD EXPO"], ["xmp", "Intel XMP 3.0"], ["rgb", "RGB"]].map(([key, label]) =>
          <label key={key}>{label}<select value={filters[key] || ""} onChange={e => set(key, e.target.value)}>
            <option value="">Indifférent</option><option value="true">Oui</option><option value="false">Non</option>
          </select></label>)}
        <label>Profil<select value={filters.profile_id || ""} onChange={e => set("profile_id", e.target.value)}>
          <option value="">Tous</option>{prof.data?.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        <label className="check"><input type="checkbox" checked={filters.only_stock === "true"}
          onChange={e => set("only_stock", e.target.checked ? "true" : "")} /> Stock immédiat</label>
      </div>}
    </section>
    <section className="panel">
      <div className="panel-heading"><h2>{data ? data.total + " kit" + (data.total > 1 ? "s" : "") : "Résultats"}</h2></div>
      {error ? <Failure error={error} /> : !data ? <Loading /> : !data.items.length ?
        <Empty title="Aucun kit à afficher" detail="Le catalogue se remplit au prochain relevé des sources actives. Vous pouvez aussi ajuster les filtres." /> :
        <div className="table-scroll"><table><thead><tr><th>Kit DDR5</th><th>Stock</th><th>Marchands</th><th>Prix relevé</th><th>Score</th></tr></thead>
          <tbody>{data.items.map(({product, best, shops}) => <tr key={product.id}><td><ProductInfo product={product} /></td>
            <td>{best ? <StockFlag stock={best.stock} /> : <span className="muted">Aucune offre récente</span>}</td>
            <td>{shops}</td><td className="price"><Quote offer={best} /></td><td><Score score={best?.score} /></td></tr>)}</tbody></table></div>}
      {data && data.total > 24 && <div className="pagination"><button className="button secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>Précédent</button>
        <span>Page {page} / {Math.ceil(data.total / 24)}</span><button className="button secondary" disabled={page * 24 >= data.total} onClick={() => setPage(page + 1)}>Suivant</button></div>}
    </section>
  </>;
}

export function Offers({ offers }: {offers: Offer[] }) {
  if (!offers.length) return <Empty title="Aucune offre récente" detail="Les prix historiques restent consultables." />;
  return <div className="table-scroll"><table><thead><tr><th>Marchand</th><th>Disponibilité</th><th>Prix du kit</th><th>Port France</th><th>Total livré</th><th>Score</th><th /></tr></thead>
    <tbody>{offers.map(offer => <tr key={offer.id}>
      <td><strong>{offer.merchant}</strong><div className="subtle">{offer.seller || (offer.extra.sale_direct ? "Vente directe" : "Vendeur non confirmé")} · {conditions[offer.condition]}</div>
        {offer.seller_score != null && <div className="subtle">Vendeur {offer.seller_score}/100</div>}
        {offer.extra.coupon && <div className="subtle">Code {offer.extra.coupon}</div>}
        {offer.extra.flash && <div className="subtle">Vente flash signalée</div>}
        {offer.extra.warranty && <div className="subtle">Garantie de {offer.extra.warranty} mois</div>}
      </td>
      <td><StockFlag stock={offer.stock} /><div className="subtle">{date(offer.last_seen)}</div>
        {offer.restock_at && <div className="subtle">Retour · {date(offer.restock_at)}</div>}</td>
      <td>{money(offer.price)}
        {offer.extra.price_country === "DE" && <div className="subtle">TVA France à confirmer</div>}
        {(offer.extra.public_cache_age ?? 0) > 3600 && <div className="subtle">Fiche en cache · {Math.floor((offer.extra.public_cache_age ?? 0) / 3600)} h</div>}
      </td><td>{money(offer.shipping)}{offer.extra.shipping_estimated && <div className="subtle">Barème standard</div>}</td><td className="price">{offer.total == null ? "—" : <Quote offer={offer} />}
        {offer.total != null && <div className="subtle">{money(offer.assessment.per_gb)} / Go</div>}</td>
      <td><Score score={offer.score} /><details className="explanation"><summary>Détail</summary>
        <p>Confiance {offer.assessment.confidence || "non établie"}</p>
        {offer.assessment.score_profile && <p>Score du profil {offer.assessment.score_profile}</p>}
        {Object.values(offer.assessment.profiles || {}).map(p => <p key={p.name}>{p.name} · {p.score}/100</p>)}
        {offer.assessment.reasons?.map(reason => <p key={reason}>{reason}</p>)}</details></td>
      <td><OfferLink offer={offer} /></td>
    </tr>)}</tbody></table></div>;
}

export function Kit({ id }: { id: string }) {
  const [condition, setCondition] = useState("new");
  const [target, setTarget] = useState("");
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState("");
  const { data, error, refresh } = useData<Detail>("/products/" + id + "?condition=" + condition);
  if (!data) return <><Head title="Fiche du kit" />{error ? <Failure error={error} /> : <Loading />}</>;
  const {product, favorite} = data;
  const s = product.specs;
  const tri = (v?: boolean) => v == null ? "Non renseigné" : v ? "Oui" : "Non";
  async function save(e: React.FormEvent) {
    e.preventDefault(); setSaving(true); setFailure("");
    try { await api("/favorites/" + id, "PUT", {target: Math.round(Number(target || (favorite || 0) / 100) * 100)}); refresh(); }
    catch (err) { setFailure((err as Error).message); } finally { setSaving(false); }
  }
  return <><Head title={product.name} text={product.brand + " · DDR5 2 × 16 Go"} action={<a className="button secondary" href="#catalogue">Retour au catalogue</a>} />
    <div className="dashboard-grid">
      <section className="panel body-panel kit-specs"><ProductArt product={product} /><dl>
        {Object.entries({ "Format": s.form, "Fréquence": s.speed && decimal(s.speed) + " MT/s", "CAS": s.cl && "CL" + s.cl,
          "Latence réelle": product.ns && decimal(product.ns) + " ns", "EXPO": tri(s.expo), "XMP 3.0": tri(s.xmp),
          "RGB": tri(s.rgb), "Couleur": s.color, "Hauteur": s.height && decimal(s.height) + " mm",
          "Tension": s.voltage && decimal(s.voltage) + " V" }).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value || "—"}</dd></div>)}
      </dl></section>
      <section className="panel body-panel"><h2>Prix cible</h2>
        <p>Le bot vous prévient quand un vendeur fiable propose ce kit neuf en stock à votre prix cible livré.</p>
        {failure && <Failure error={failure} />}
        <form className="favorite-form" onSubmit={save}><label>Montant livré (€)<input type="number" min="0.01" max="10000" step="0.01" required
          value={target || (favorite ? String(favorite / 100) : "")} onChange={e => setTarget(e.target.value)} /></label>
          <button className="button primary" disabled={saving}><Heart size={16} />{favorite ? "Mettre à jour" : "Ajouter aux favoris"}</button></form>
      </section>
    </div>
    <section className="panel"><div className="panel-heading"><h2>Comparaison des marchands</h2></div><Offers offers={data.offers} /></section>
    <section className="panel"><div className="panel-heading"><h2>Statistiques par période</h2><div className="actions">
      <select aria-label="État des offres" value={condition} onChange={e => setCondition(e.target.value)}>
        <option value="new">Neuf</option><option value="refurbished">Reconditionné</option><option value="used">Occasion</option>
      </select><a className="button secondary" href={"#historique/" + id}>Comparer l’historique</a>
    </div></div><div className="table-scroll"><table><thead><tr><th>Période</th><th>Jours observés</th><th>Plus bas</th><th>Moyenne</th><th>Médiane</th><th>Plus haut</th></tr></thead>
      <tbody>{periods.map(window => <tr key={window}><td>{window} j</td><td>{data.stats[window].days}</td>
        <td>{money(data.stats[window].min)}</td><td>{money(data.stats[window].average)}</td><td>{money(data.stats[window].median)}</td><td>{money(data.stats[window].max)}</td></tr>)}</tbody>
    </table></div></section>
  </>;
}

export function History({ initial }: {initial?: string}) {
  const [ids, setIds] = useState<string[]>(initial ? [initial] : []);
  const [days, setDays] = useState(30);
  const [condition, setCondition] = useState("new");
  const [perGb, setPerGb] = useState(false);
  const [q, setQ] = useState("");
  const lookup = useData<Catalogue>("/catalog" + params({ q, size: 40 }));
  const selection = ids.map(id => "products=" + encodeURIComponent(id)).join("&");
  const results = useData<HistorySeries[]>(ids.length ? "/history?" + selection + "&days=" + days + "&condition=" + condition : "");
  return <><Head title="Historique des prix" text="Comparez jusqu’à cinq références. Chaque point représente le prix livré le plus bas observé ce jour-là." />
    <section className="panel filter-panel"><div className="filter-line">
      <label>Rechercher un kit<input placeholder="Marque ou référence" value={q} onChange={e => setQ(e.target.value)} /></label>
      <label>Ajouter à la comparaison<select value="" onChange={e => { if (e.target.value) setIds([...ids, e.target.value]); }} disabled={ids.length >= 5}>
        <option value="">Choisir un kit</option>{lookup.data?.items.filter(({product}) => !ids.includes(String(product.id))).map(({product}) =>
          <option key={product.id} value={product.id}>{product.name}</option>)}</select></label>
      <label>État<select value={condition} onChange={e => setCondition(e.target.value)}><option value="new">Neuf</option>
        <option value="refurbished">Reconditionné</option><option value="used">Occasion</option></select></label>
      <label className="check"><input type="checkbox" checked={perGb} onChange={e => setPerGb(e.target.checked)} /> Prix par Go</label>
    </div>{lookup.error && <Failure error={lookup.error} />}
      <div className="tags">{ids.map(id => <button key={id} className="tag" onClick={() => setIds(ids.filter(item => item !== id))}>
        {results.data?.find(row => String(row.product.id) === id)?.product.name || "Kit " + id} ×</button>)}</div>
    </section>
    <section className="panel market-panel"><div className="panel-heading"><h2>{perGb ? "Prix par Go" : "Prix livré observé"}</h2>
      <div className="segments">{periods.map(p => <button key={p} aria-pressed={p === days} onClick={() => setDays(p)}>{p} j</button>)}</div></div>
      {results.error ? <Failure error={results.error} /> : !ids.length ? <Empty title="Sélectionnez un kit" icon={<Activity size={24} />} /> :
        results.data ? <HistoryChart series={results.data} perGb={perGb} /> : <Loading />}
    </section>
    {results.data?.map(({product, stats, points}) => <section key={product.id} className="panel body-panel stat-panel">
      <h2>{product.name}</h2><p>{stats.days} jour{stats.days !== 1 ? "s" : ""} observé{stats.days !== 1 ? "s" : ""}{points.length > 1 ?
        " · " + money(points[0].price) + " → " + money(points.at(-1)?.price) : ""}</p><Metrics stats={stats} />
    </section>)}
  </>;
}

export function MarketPage() {
  const [days, setDays] = useState(30);
  const [perGb, setPerGb] = useState(false);
  const { data, error } = useData<Market>("/market?days=" + days, 60000);
  return <><Head title="Marché de la DDR5" text="Kits neufs de 32 Go · France métropolitaine · port estimé signalé sur les offres" />
    {error ? <Failure error={error} /> : !data ? <Loading /> : <>
      <section className="panel market-panel"><div className="panel-heading"><div>
        <h2>{perGb ? "Prix moyen par Go" : "Prix moyen des kits observés"}</h2><p>Un prix minimum par référence et par jour</p>
      </div><div className="actions"><label className="check"><input type="checkbox" checked={perGb} onChange={e => setPerGb(e.target.checked)} /> Par Go</label>
        <div className="segments">{periods.map(p => <button key={p} aria-pressed={days === p} onClick={() => setDays(p)}>{p} j</button>)}</div></div></div>
        <div className="market-value"><strong>{money(perGb && data.summary.average != null ? Math.round(data.summary.average / 32) : data.summary.average)}</strong>
          <Trend change={data.changes[days]} /></div><MarketChart points={data.series} perGb={perGb} />
      </section>
      <section className="panel"><div className="panel-heading"><h2>Variations à références communes</h2></div>
        <div className="period-metrics">{periods.map(p => <div key={p}><span>{p} jours</span><Trend change={data.changes[p]} /></div>)}</div>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Comparaison par caractéristiques</h2>
        <p>Fréquence, latence, format, profils mémoire, couleur et RGB identiques par groupe.</p></div></div>
        {!data.cohorts.length ? <Empty title="Aucun groupe comparable" icon={<Database size={24} />} /> :
          <div className="table-scroll"><table><thead><tr><th>Groupe</th><th>Kits</th><th>Prix médian</th><th>Prix / Go</th><th>Marques</th><th>Marchands</th></tr></thead>
            <tbody>{data.cohorts.map((g, index) => <tr key={index}><td>{g.form} · {g.speed} MT/s · CL{g.cl}
              <div className="subtle">{decimal(g.ns)} ns · {g.expo ? "EXPO" : "EXPO " + (g.expo === false ? "absent" : "inconnu")} · {g.xmp ? "XMP" : "XMP " + (g.xmp === false ? "absent" : "inconnu")} · {g.rgb ? "RGB" : g.rgb === false ? "Sans RGB" : "RGB inconnu"} · {g.color || "Couleur inconnue"}</div></td>
              <td>{g.kits}</td><td>{money(g.median)}</td><td>{money(g.per_gb)}</td>
              <td>{g.brands.map(entry => <div key={entry.name}>{entry.name} · indice {entry.index} ({entry.kits})</div>)}</td>
              <td>{g.merchants.map(entry => <div key={entry.name}>{entry.name} · indice {entry.index} ({entry.kits})</div>)}</td></tr>)}</tbody></table></div>}
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Fréquence et prix à latence comparable</h2>
        <p>Latence CAS arrondie au dixième de nanoseconde, autres caractéristiques identiques. Ordre par prix médian livré.</p></div></div>
        {!data.performance.length ? <Empty title="Pas encore de fréquences comparables" icon={<Activity size={24} />} /> :
          <div className="table-scroll"><table><thead><tr><th>Catégorie</th><th>Fréquences · Prix médian · Taille de l’échantillon</th></tr></thead>
            <tbody>{data.performance.map((group, index) => <tr key={index}>
              <td>{group.form} · {decimal(group.ns)} ns
                <div className="subtle">{group.expo == null ? "EXPO inconnu" : group.expo ? "EXPO" : "Sans EXPO"} · {group.xmp == null ? "XMP inconnu" : group.xmp ? "XMP" : "Sans XMP"} · {group.rgb == null ? "RGB inconnu" : group.rgb ? "RGB" : "Sans RGB"} · {group.color || "Couleur inconnue"}</div></td>
              <td>{group.frequencies.map(freq => <div key={freq.speed}>{freq.speed} MT/s · {money(freq.median)} · {freq.kits} kit{freq.kits > 1 ? "s" : ""}</div>)}</td>
            </tr>)}</tbody></table></div>}
      </section>
    </>}
  </>;
}
