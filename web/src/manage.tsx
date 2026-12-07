import { useState } from "react";
import { ArrowRight, ArrowUpRight, Bell, Database, Heart, Mail, Plus, Radio, Save, ScanLine, SlidersHorizontal, Trash2 } from "lucide-react";
import { type AdminData, type AlertRow, type Favorite, type Profile, type Source, type WebOffersData, api, date, money, useData } from "./data";
import { Empty, Failure, Head, Loading, ProductInfo, Score, StockFlag } from "./ui";
import { Offers } from "./pages";

const newProfile = (): Profile => ({
  name: "", enabled: true, email: true, brands: [], conditions: ["new"],
  min_seller_score: 80, min_score: 70, repeat_drop: 5, notify_restock: true, notify_promo: true,
  notify_record: true, notify_merchant: true, allow_anomaly: false, immediate_stock: true
});
const technical: [string, string, number, number, boolean?][] = [
  ["min_speed", "Fréquence min. (MT/s)", 3200, 20000], ["max_speed", "Fréquence max. (MT/s)", 3200, 20000],
  ["max_cl", "CAS maximal (CL)", 8, 200], ["max_ns", "Latence max. (ns)", 0.1, 100, true],
  ["max_height", "Hauteur max. (mm)", 0.1, 150, true], ["max_voltage", "Tension max. (V)", 0.01, 5, true],
  ["min_warranty", "Garantie min. (mois)", 0, 1200]
];
const priceRules: [string, string, number, number, boolean?][] = [
  ["max_total", "Total livré max. (€)", 0.01, 10000, true], ["max_per_gb", "Prix max. par Go (€)", 0.01, 1000, true],
  ["max_shipping", "Port max. (€)", 0, 1000, true], ["min_discount", "Économie réelle min. (%)", 0, 99, true],
  ["min_seller_score", "Fiabilité vendeur min. / 100", 0, 100], ["min_score", "Score d’alerte min. / 100", 0, 100],
  ["repeat_drop", "Nouvelle baisse min. (%)", 0.01, 90, true],
];
const moneyKeys = new Set(["max_total", "max_per_gb", "max_shipping"]);
const switches = [
  ["enabled", "Profil actif"], ["email", "Notifications d’offres"], ["immediate_stock", "Stock immédiat uniquement"],
  ["notify_restock", "Retour en stock"], ["notify_promo", "Nouveau code ou vente flash"], ["notify_record", "Nouveau prix record"],
  ["notify_merchant", "Nouveau marchand moins cher"], ["allow_anomaly", "Alerter aussi sur les prix anormaux"],
];

function EditProfile({ original, done }: {original: Profile; done: (saved: boolean) => void}) {
  const [values, setValues] = useState(original);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [brandText, setBrandText] = useState(original.brands.join(", "));
  const set = (key: string, value: Profile[string]) => setValues(prev => ({...prev, [key]: value}));
  const numberGroup = (group: typeof technical) => group.map(([key, label, min, max, fraction]) => {
    const value = values[key];
    return <label key={key}>{label}<input type="number" min={min} max={max} step={fraction ? "0.01" : "1"}
      value={value == null ? "" : moneyKeys.has(key) ? Number(value) / 100 : Number(value)}
      onChange={e => set(key, e.target.value === "" ? null : moneyKeys.has(key) ?
        Math.round(Number(e.target.value) * 100) : Number(e.target.value))} /></label>;
  });
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setSaving(true); setError("");
    const {id, ...data} = values;
    data.brands = brandText.split(",").map(brand => brand.trim()).filter(Boolean);
    try { await api(id ? "/profiles/" + id : "/profiles", id ? "PUT" : "POST", data); done(true); }
    catch (err) { setError((err as Error).message); } finally { setSaving(false); }
  }
  return <section className="panel body-panel edit-panel">
    <h2>{values.id ? "Modifier le profil" : "Nouveau profil"}</h2>
    <p>DDR5 de bureau · 2 × 16 Go. Les critères laissés vides restent facultatifs.</p>
    {error && <Failure error={error} />}
    <form onSubmit={submit}>
      <div className="form-grid"><label>Nom du profil<input required maxLength={80} value={values.name} onChange={e => set("name", e.target.value)} /></label>
        <label>Marques séparées par une virgule<input placeholder="G.Skill, Corsair, Kingston" value={brandText} onChange={e => setBrandText(e.target.value)} /></label>
        <label>Couleur<input placeholder="Blanc, Noir…" maxLength={40} value={String(values.color || "")} onChange={e => set("color", e.target.value || null)} /></label>
      </div>
      <fieldset><legend>Caractéristiques</legend><div className="form-grid">{numberGroup(technical)}
        {[["expo", "AMD EXPO"], ["xmp", "Intel XMP 3.0"], ["rgb", "RGB"]].map(([key, label]) => <label key={key}>{label}
          <select value={values[key] == null ? "" : String(values[key])} onChange={e => set(key, e.target.value === "" ? null : e.target.value === "true")}>
            <option value="">Indifférent</option><option value="true">Oui</option><option value="false">Non</option></select></label>)}
      </div><div className="checks">{[["new", "Neuf"], ["refurbished", "Reconditionné"], ["used", "Occasion"]].map(([id, label]) =>
        <label className="check" key={id}><input type="checkbox" checked={values.conditions.includes(id)}
          onChange={e => set("conditions", e.target.checked ? [...values.conditions, id] : values.conditions.filter(c => c !== id))} />{label}</label>)}</div></fieldset>
      <fieldset><legend>Prix et score</legend><div className="form-grid">{numberGroup(priceRules)}</div></fieldset>
      <fieldset><legend>Notifications</legend><div className="checks">{switches.map(([key, label]) =>
        <label className="check" key={key}><input type="checkbox" checked={Boolean(values[key])}
          onChange={e => set(key, e.target.checked)} />{label}</label>)}</div></fieldset>
      <div className="actions"><button type="submit" className="button primary" disabled={saving}><Save size={16} />Enregistrer</button>
        <button type="button" className="button secondary" onClick={() => done(false)}>Annuler</button></div>
    </form>
  </section>;
}

export function Profiles() {
  const [editing, setEditing] = useState<Profile>();
  const [failure, setFailure] = useState("");
  const {data, error, refresh} = useData<Profile[]>("/profiles");
  async function change(profile: Profile, remove: boolean) {
    setFailure("");
    const {id, ...body} = profile;
    if (remove && !window.confirm("Supprimer le profil « " + profile.name + " » ?")) return;
    try {
      await api("/profiles/" + id, remove ? "DELETE" : "PUT", remove ? undefined : {...body, enabled: !body.enabled});
      refresh();
    } catch (err) { setFailure((err as Error).message); }
  }
  return <><Head title="Profils de recherche" text="Définissez vos seuils pour les kits 2 × 16 Go."
    action={<button className="button primary" onClick={() => setEditing(newProfile())}><Plus size={17} />Nouveau profil</button>} />
    {(error || failure) && <Failure error={error || failure} />}
    {editing && <EditProfile key={editing.id ?? "new"} original={editing} done={saved => { setEditing(undefined); if (saved) refresh(); }} />}
    {!data ? !error && <Loading /> : !data.length ? <section className="panel"><Empty title="Aucun profil" icon={<SlidersHorizontal size={23} />} /></section> :
      <div className="profile-grid">{data.map(profile => <section key={profile.id} className="panel body-panel profile-card">
        <div className="profile-title"><h2>{profile.name}</h2><span className={"status-pill " + (profile.enabled ? "active" : "")}>{profile.enabled ? "Actif" : "En pause"}</span></div>
        <div className="tags"><span className="tag">{profile.min_score as number}/100 min.</span>
          {profile.max_total != null && <span className="tag">{money(Number(profile.max_total))} max.</span>}
          {profile.min_speed != null && <span className="tag">{profile.min_speed as number} MT/s min.</span>}
          {profile.max_cl != null && <span className="tag">CL{profile.max_cl as number} max.</span>}
          <span className="tag">{profile.email ? "E-mail actif" : "E-mail en pause"}</span></div>
        <div className="actions"><button className="button secondary" onClick={() => setEditing(profile)}>Modifier</button>
          <button className="button secondary" onClick={() => void change(profile, false)}>{profile.enabled ? "Suspendre" : "Activer"}</button>
          <button className="icon-btn danger" aria-label="Supprimer le profil" onClick={() => void change(profile, true)}><Trash2 size={16} /></button></div>
      </section>)}</div>}
  </>;
}

function FavoriteCard({ favorite, changed, fail }: { favorite: Favorite; changed: () => void; fail: (text: string) => void }) {
  const [target, setTarget] = useState(String(favorite.target / 100));
  const {product, offers} = favorite;
  async function update(remove: boolean) {
    fail("");
    try { await api("/favorites/" + product.id, remove ? "DELETE" : "PUT", remove ? undefined : {target: Math.round(Number(target) * 100)}); changed(); }
    catch (err) { fail((err as Error).message); }
  }
  return <section className="panel"><div className="panel-heading">
    <ProductInfo product={product} /><form className="actions" onSubmit={e => { e.preventDefault(); void update(false); }}>
      <label className="short">Cible (€)<input type="number" min="0.01" max="10000" step="0.01" required value={target} onChange={e => setTarget(e.target.value)} /></label>
      <button className="button secondary">Enregistrer</button><button type="button" className="icon-btn danger" aria-label="Retirer le favori" onClick={() => void update(true)}><Trash2 size={16} /></button>
    </form></div><Offers offers={offers} /></section>;
}

export function Favorites() {
  const {data, error, refresh} = useData<Favorite[]>("/favorites");
  const [failure, setFailure] = useState("");
  return <><Head title="Favoris" text="Suivez un prix cible livré pour chaque kit." action={<a className="button secondary" href="#catalogue">Parcourir les kits</a>} />
    {(error || failure) && <Failure error={error || failure} />}
    {!data ? !error && <Loading /> : !data.length ? <section className="panel">
      <Empty title="Aucun kit favori" detail="Ouvrez une fiche dans le catalogue et renseignez votre prix cible." icon={<Heart size={25} />} />
    </section> : data.map(favorite => <FavoriteCard key={favorite.product.id} favorite={favorite} changed={refresh} fail={setFailure} />)}
  </>;
}

const mailStatus: Record<string, string> = {pending: "En attente", sent: "Envoyé", failed: "Échec", cancelled: "Annulé"};
const mailKind: Record<string, string> = {offer: "Offre", incident: "Incident", report: "Rapport", test: "Test"};

export function Alerts() {
  const [page, setPage] = useState(1);
  const {data, error} = useData<AlertRow[]>("/alerts?page=" + page, 20000);
  return <><Head title="Historique des alertes" text="Notifications de bureau, e-mails et dernier stock relevé." />
    <section className="panel">{error ? <Failure error={error} /> : !data ? <Loading /> : !data.length ?
      <Empty title="Aucune notification" icon={<Bell size={24} />} /> :
      <div className="table-scroll"><table><thead><tr><th>Notification</th><th>Marchand</th><th>Total</th><th>Score</th><th>Dernier stock</th><th>Envoi</th><th /></tr></thead>
        <tbody>{data.map(row => <tr key={row.id}><td><strong>{row.details.product || row.subject}</strong>
          <div className="subtle">{mailKind[row.kind]} · {row.channel === "desktop" ? "Bureau" : "E-mail"} · {date(row.at)}</div></td><td>{row.merchant || row.details.source || "—"}</td>
          <td>{money(row.details.total)}</td><td><Score score={row.details.score} /></td>
          <td>{row.details.product ? <StockFlag stock={row.live_stock || "unverified"} /> : "—"}</td>
          <td>{mailStatus[row.status]}<div className="subtle">{row.sent_at ? date(row.sent_at) : row.error || "—"}</div></td>
          <td>{row.details.url && <a className="icon-btn" href={row.details.url} target="_blank" rel="noopener noreferrer" aria-label="Ouvrir l’offre"><ArrowUpRight size={17} /></a>}</td>
        </tr>)}</tbody></table></div>}
      {(page > 1 || data?.length === 50) && <div className="pagination">
        <button className="button secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>Précédent</button>
        <span>Page {page}</span><button className="button secondary" disabled={data?.length !== 50} onClick={() => setPage(page + 1)}>Suivant</button></div>}
    </section>
  </>;
}

function SourceRow({source, changed, fail}: {source: Source; changed: () => void; fail: (text: string) => void}) {
  const [interval, setIntervalValue] = useState(source.interval);
  const [pending, setPending] = useState(false);
  async function save(enabled: boolean) {
    fail(""); setPending(true);
    try { await api("/admin/sources/" + source.id, "PUT", {enabled, interval}); changed(); }
    catch (err) { fail((err as Error).message); } finally { setPending(false); }
  }
  return <tr><td><strong>{source.name}</strong>{source.mode === "public" && <div className="subtle">Pages publiques</div>}<div className="subtle">{source.note}</div>
      {source.compare_url && <a className="text-link" href={source.compare_url} target="_blank" rel="noopener noreferrer">Ouvrir {source.name} <ArrowUpRight size={14} /></a>}</td>
    <td>{!source.ready ? <span className="muted">Sans collecte directe</span> : <span className={"status-pill " + (source.enabled && !source.failures ? "active" : "")}>
      {source.failures ? "Erreur" : source.enabled ? "Actif" : "En pause"}</span>}</td>
    <td>{source.last ? date(source.last) : "—"}<div className="subtle">{source.details}</div></td>
    <td>{source.ready && <form className="actions source-form" onSubmit={e => { e.preventDefault(); void save(source.enabled); }}>
      <input aria-label={"Intervalle en secondes · " + source.name} type="number" min={source.minimum} max={604800} value={interval} required
        onChange={e => setIntervalValue(Number(e.target.value))} /><button className="small-button" aria-label="Enregistrer l’intervalle" disabled={pending}><Save size={14} /></button>
      <button className="small-button" type="button" disabled={pending || interval < source.minimum || interval > 604800}
        onClick={() => void save(!source.enabled)}>{source.enabled ? "Suspendre" : "Activer"}</button>
    </form>}</td></tr>;
}

function PrefForm({data, done, failed}: {data: Record<string, boolean | number>; done: () => void; failed: (text: string) => void}) {
  const [value, setValue] = useState(data);
  const fields: [string, string, number, number][] = [
    ["failure_hours", "Panne prolongée (heures)", 1, 168], ["min_history_days", "Historique min. (jours)", 2, 30],
    ["anomaly_discount", "Baisse anormale (%)", 25, 95], ["anomalous_floor", "Prix anormal sous (€)", 0, 1000],
    ["market_drop", "Baisse de référence du score (%)", 5, 60]
  ];
  async function save(e: React.FormEvent) {
    e.preventDefault(); failed("");
    try { await api("/admin/preferences", "PUT", value); done(); }
    catch (err) { failed((err as Error).message); }
  }
  return <form className="body-panel" onSubmit={save}>
    <div className="form-grid">{fields.map(([id, title, min, max]) => <label key={id}>{title}
      <input type="number" required min={min} max={max} step={id === "anomalous_floor" ? "0.01" : "1"}
        value={Number(value[id]) / (id === "anomalous_floor" ? 100 : 1)}
        onChange={e => setValue({...value, [id]: Math.round(Number(e.target.value) * (id === "anomalous_floor" ? 100 : 1))})} /></label>)}</div>
    <div className="actions preference-actions"><label className="check"><input type="checkbox" checked={Boolean(value.week_report)}
      onChange={e => setValue({...value, week_report: e.target.checked})} /> Rapport hebdomadaire par e-mail</label>
      <button className="button secondary"><Save size={16} />Enregistrer</button></div>
  </form>;
}

export function Admin() {
  const {data, error, refresh} = useData<AdminData>("/admin", 20000);
  const {data: webOffers} = useData<WebOffersData>("/web-offers", 30000);
  const [failure, setFailure] = useState("");
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState(false);
  async function action(name: string) {
    setFailure(""); setNotice(""); setPending(true);
    try {
      const result = await api<Blob | object>("/admin/" + name, "POST");
      if (result instanceof Blob) {
        const url = URL.createObjectURL(result);
        const a = document.createElement("a");
        a.href = url; a.download = "ddr5-hunter-" + new Date().toISOString().slice(0, 10) + ".sqlite3";
        a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
        setNotice("Sauvegarde créée.");
      } else setNotice(name === "scan" ? "Collecte directe demandée. Les délais de chaque source restent applicables." : "Test mis en file. Consultez les alertes pour vérifier l’envoi.");
      refresh();
    } catch (err) { setFailure((err as Error).message); } finally { setPending(false); }
  }
  return <><Head title="Administration" text="Sources, envois, ressources et sauvegardes."
    action={<button className="button primary" disabled={pending || !data?.scheduler || data.busy} onClick={() => void action("scan")}><ScanLine size={17} />Lancer la collecte directe</button>} />
    {(error || failure) && <Failure error={error || failure} />}{notice && <div className="notice" role="status">{notice}</div>}
    {data ? <>
      <div className="dashboard-grid">
        <section className="panel body-panel"><div className="section-title"><Radio size={20} /><h2>Ressources du processus</h2></div>
          <dl className="system"><div><dt>Pic de RAM</dt><dd>{data.resources.peak_ram_mb == null ? "—" : `${data.resources.peak_ram_mb} Mio`}</dd></div>
            <div><dt>CPU moyen</dt><dd>{data.resources.cpu_avg_pct} %</dd></div>
            <div><dt>Temps actif</dt><dd>{Math.floor(data.resources.uptime_seconds / 60)} min</dd></div></dl></section>
        <section className="panel body-panel"><div className="section-title"><Database size={20} /><h2>Outils</h2></div>
          <div className="action-column"><button className="button secondary" onClick={() => void action("test-email")}
            disabled={pending || !data.smtp || !data.scheduler}><Mail size={16} />Tester l’e-mail</button>
            <button className="button secondary" onClick={() => void action("test-notification")}
              disabled={pending || !data.desktop_notifications || !data.scheduler}><Bell size={16} />Tester la notification de bureau</button>
            <button className="button secondary" onClick={() => void action("backup")} disabled={pending}><Database size={16} />Sauvegarder et télécharger</button></div>
          {data.offer_channel === "desktop" && <p>Les alertes d’offres s’affichent sur le bureau Linux qui héberge le bot.</p>}
          {!data.offer_channel && <p>Activez les notifications de bureau ou configurez le serveur SMTP dans le fichier .env.</p>}</section>
      </div>
      <section className="panel"><div className="panel-heading"><div>
        <h2>Veille Web</h2><p>Le bot local relève les prix et les stocks des marchands actifs toutes les 30 minutes par défaut.</p>
        {webOffers?.checked_at && <p>Dernier relevé Web · {date(webOffers.checked_at)}</p>}
      </div><a className="text-link" href="#catalogue">Voir les offres Web <ArrowRight size={15} /></a></div></section>
      <section className="panel"><div className="panel-heading"><div>
        <h2>Collecte directe du bot local</h2><p>État des collecteurs qui relèvent les marchands configurés.</p>
      </div></div>
        <div className="table-scroll"><table><thead><tr><th>Source</th><th>État du collecteur</th><th>Dernière collecte directe</th><th>Intervalle et activation</th></tr></thead>
          <tbody>{data.sources.map(source => <SourceRow key={source.id} source={source} changed={refresh} fail={setFailure} />)}</tbody></table></div></section>
      <section className="panel"><div className="panel-heading"><h2>Détection et maintenance</h2></div>
        <PrefForm data={data.preferences} done={() => { setNotice("Réglages enregistrés."); refresh(); }} failed={setFailure} /></section>
      <section className="panel"><div className="panel-heading"><h2>Journaux d’activité</h2></div>
        {data.logs.length ? <div className="table-scroll"><table><thead><tr><th>Heure</th><th>Niveau</th><th>Événement</th></tr></thead>
          <tbody>{data.logs.map((row, i) => <tr key={i}><td>{date(row.at)}</td><td>{row.level === "error" ? "Erreur" : "Info"}</td><td>{row.text}</td></tr>)}</tbody></table></div> :
          <Empty title="Aucun événement enregistré" />}</section>
    </> : !error && <Loading />}
  </>;
}
