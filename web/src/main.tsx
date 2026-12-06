import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity, Bell, ChevronRight, Heart, LayoutDashboard, LockKeyhole, LogOut, MemoryStick,
  Menu, Radio, Settings2, SlidersHorizontal, TrendingUp, X
} from "lucide-react";
import { api, setZone } from "./data";
import { Catalog, Dashboard, History, Kit, MarketPage } from "./pages";
import { Admin, Alerts, Favorites, Profiles } from "./manage";
import { Failure, Loading } from "./ui";
import "./style.css";

const nav = [
  ["", "Tableau de bord", LayoutDashboard], ["catalogue", "Catalogue", MemoryStick],
  ["historique", "Historique des prix", Activity], ["marche", "Marché DDR5", TrendingUp],
  ["profils", "Profils", SlidersHorizontal], ["favoris", "Favoris", Heart],
  ["alertes", "Alertes", Bell], ["administration", "Administration", Settings2]
] as const;

interface SessionInfo {
  user: string;
  timezone: string;
  auth_required: boolean;
}

function Brand() {
  return <div className="brand"><div className="brand-mark"><MemoryStick size={23} strokeWidth={2.2} /></div>
    <div><strong>DDR5 <span>Deal Hunter</span></strong><small>Veille mémoire 2 × 16 Go</small></div></div>;
}

function Login({ signedIn }: { signedIn: (info: SessionInfo) => void }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      await api("/login", "POST", {username, password});
      signedIn(await api<SessionInfo>("/session"));
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  return <div className="login-shell"><section className="panel login-panel">
    <Brand /><div className="login-heading"><LockKeyhole size={21} /><h1>Connexion</h1></div>
    {error && <Failure error={error} />}
    <form onSubmit={submit}><label>Utilisateur<input autoComplete="username" required maxLength={80} value={username}
      onChange={e => setUsername(e.target.value)} /></label>
      <label>Mot de passe<input type="password" autoComplete="current-password" required maxLength={256} value={password}
        onChange={e => setPassword(e.target.value)} /></label>
      <button className="button primary wide" disabled={busy}>{busy ? "Connexion…" : "Se connecter"} <ChevronRight size={17} /></button>
    </form>
  </section></div>;
}

function App() {
  const [session, setSession] = useState<SessionInfo | null | undefined>(undefined);
  const [error, setError] = useState("");
  const [hash, setHash] = useState(location.hash.slice(1));
  const [menu, setMenu] = useState(false);
  const [route, subroute] = hash.split("/");
  function signedIn(info: SessionInfo) {
    setZone(info.timezone);
    setSession(info);
  }
  useEffect(() => {
    void api<SessionInfo>("/session").then(signedIn).catch(() => setSession(null));
    const onHash = () => { setHash(location.hash.slice(1)); setMenu(false); window.scrollTo(0, 0); };
    const expired = () => setSession(null);
    window.addEventListener("hashchange", onHash);
    document.addEventListener("auth-expired", expired);
    return () => { window.removeEventListener("hashchange", onHash); document.removeEventListener("auth-expired", expired); };
  }, []);
  if (session === undefined) return <div className="login-shell"><Loading /></div>;
  if (!session) return <Login signedIn={signedIn} />;
  const navKey = route === "kit" ? "catalogue" : route;
  const title = nav.find(([path]) => path === navKey)?.[1] || "Tableau de bord";
  const page = route === "catalogue" ? <Catalog /> : route === "kit" && /^\d+$/.test(subroute || "") ? <Kit key={subroute} id={subroute} /> :
    route === "historique" ? <History key={subroute || ""} initial={/^\d+$/.test(subroute || "") ? subroute : undefined} /> :
    route === "marche" ? <MarketPage /> : route === "profils" ? <Profiles /> : route === "favoris" ? <Favorites /> :
    route === "alertes" ? <Alerts /> : route === "administration" ? <Admin /> : <Dashboard />;
  async function logout() {
    try { await api("/logout", "POST"); setSession(null); }
    catch (err) { setError((err as Error).message); }
  }
  return <div className="app-shell">
    <a className="skip" href="#contenu" onClick={e => { e.preventDefault(); document.getElementById("contenu")?.focus(); }}>Aller au contenu</a>
    {menu && <button className="overlay" aria-label="Fermer le menu" onClick={() => setMenu(false)} />}
    <aside className={"sidebar " + (menu ? "open" : "")} id="navigation">
      <a href="#" aria-label="Accueil DDR5 Deal Hunter"><Brand /></a>
      <nav aria-label="Navigation principale">{nav.map(([r, label, Icon]) =>
        <a key={r} href={"#" + r} className={r === navKey ? "selected" : ""} aria-current={r === navKey ? "page" : undefined}>
          <Icon size={17} strokeWidth={1.75} /><span>{label}</span>{r === navKey && <ChevronRight size={15} className="nav-chevron" />}
        </a>)}</nav>
      <div className="sidebar-bottom"><Radio size={17} /><div><strong>France métropolitaine</strong><small>Prix TTC, livraison comprise</small></div></div>
    </aside>
    <div className="app-main">
      <header className="topbar"><div className="topbar-left"><button className="icon-btn mobile-menu" aria-label={menu ? "Fermer le menu" : "Ouvrir le menu"}
        aria-expanded={menu} aria-controls="navigation" onClick={() => setMenu(!menu)}>{menu ? <X size={20} /> : <Menu size={20} />}</button>
        <span>DDR5 Deal Hunter</span><ChevronRight size={14} /><strong>{title}</strong></div>
        {session.auth_required !== false && <button className="button sign-out" onClick={() => void logout()}
          aria-label="Se déconnecter"><span>{session.user}</span><LogOut size={17} /></button>}</header>
      <main className="content" id="contenu" tabIndex={-1}>{error && <Failure error={error} />}{page}</main>
    </div>
  </div>;
}

createRoot(document.getElementById("root")!).render(<App />);
