import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Inbox,
  LibraryBig,
  ScanEye,
  Target,
  ChartNoAxesCombined,
  Settings2,
  RefreshCw,
  Upload,
  Moon,
  Sun,
  Layers3,
  X,
  Menu,
  ChevronRight,
} from "lucide-react";
import "@fontsource-variable/inter";
import "@fontsource-variable/newsreader";
import "./style.css";
import "./studio.css";
import { api, go, tell, useData, type Status } from "./data";
import { Home, Library, Importer } from "./Library";
import { Studio } from "./Studio";
import { Practice, Analytics } from "./Study";
import { Queue, SettingsPage } from "./Operations";
const nav = [
  ["inbox", "Inbox", Inbox],
  ["library", "Library", LibraryBig],
  ["review", "Review studio", ScanEye],
  ["practice", "Practice", Target],
  ["analytics", "Insights", ChartNoAxesCombined],
  ["queue", "Analysis queue", Layers3],
  ["settings", "Settings", Settings2],
] as const;
function App() {
  const [path, setPath] = useState(location.hash.slice(1) || "inbox"),
    [tick, bump] = useState(0),
    [msg, say] = useState(""),
    [dark, theme] = useState(localStorage.theme === "dark"),
    [menu, show] = useState(false);
  const refresh = () => bump((t) => t + 1);
  const status = useData<Status>("status", tick);
  useEffect(() => {
    const hash = () => {
      setPath(location.hash.slice(1) || "inbox");
      show(false);
      window.scrollTo(0, 0);
      refresh();
    };
    const notice = (e: Event) => say((e as CustomEvent).detail);
    const error = (e: PromiseRejectionEvent) => {
      e.preventDefault();
      tell(e.reason?.message || "Operation failed");
    };
    window.addEventListener("hashchange", hash);
    window.addEventListener("notice", notice);
    window.addEventListener("unhandledrejection", error);
    const timer = setInterval(() => {
      if (!document.hidden) refresh();
    }, 2000);
    return () => {
      clearInterval(timer);
      window.removeEventListener("hashchange", hash);
      window.removeEventListener("notice", notice);
      window.removeEventListener("unhandledrejection", error);
    };
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = localStorage.theme = dark
      ? "dark"
      : "light";
  }, [dark]);
  useEffect(() => {
    if (msg) {
      const timer = setTimeout(() => say(""), 6500);
      return () => clearTimeout(timer);
    }
  }, [msg]);
  if (!status) return <main>{msg || "Opening your study…"}</main>;
  const [page, id, ply] = path.split("?")[0].split("/");
  const ctx = { status, refresh, tick };
  const running = status.queue.filter((j) =>
    ["running", "queued"].includes(j.status),
  ).length;
  const label = nav.find((n) => n[0] === page)?.[1] || "Import PGN";
  return (
    <>
      <aside className={menu ? "show" : ""}>
        <a className="brand" href="#inbox">
          <img src="/mark.svg" alt="" />
          Plytrace
        </a>
        <nav>
          {nav.map(([key, name, Icon], i) => (
            <a
              key={key}
              className={
                (i === 5 ? "divide " : "") + (key === page ? "active" : "")
              }
              href={"#" + key}
              aria-current={key === page ? "page" : undefined}
            >
              <Icon />
              {name}
              {key === "practice" && status.due > 0 ? (
                <b>{status.due}</b>
              ) : key === "queue" && running > 0 ? (
                <b>{running}</b>
              ) : null}
            </a>
          ))}
        </nav>
        <div className="bottom">
          <a href="#settings" className="row">
            <i className={"dot " + (status.engine.error ? "off" : "")} />
            {status.engine.name || "Check engine"}
          </a>
          <p>
            For study between games only.
            <br />
            Independent of Chess.com.
          </p>
        </div>
      </aside>
      {menu && (
        <button
          aria-label="Close menu"
          className="shade"
          onClick={() => show(false)}
        />
      )}
      <div className="shell">
        <header>
          <button
            className="icon burger"
            aria-label="Navigation"
            onClick={() => show(!menu)}
          >
            <Menu />
          </button>
          <span className="crumb">
            Workspace <ChevronRight /> <b>{label}</b>
          </span>
          <span className="grow" />
          <button
            className="icon"
            aria-label="Toggle theme"
            onClick={() => theme(!dark)}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
          <button
            className="flat"
            disabled={status.sync.busy}
            onClick={async () => {
              await api("sync", {});
              refresh();
              tell(
                "Checking eligible archives. Cached months keep their schedule.",
              );
            }}
          >
            <RefreshCw />
            {status.sync.busy ? "Syncing" : "Sync"}
          </button>
          <button className="primary" onClick={() => go("import")}>
            <Upload />
            Import PGN
          </button>
          <a
            href="#settings"
            className="profile"
            title={status.settings.username}
          >
            {status.settings.username.slice(0, 2).toUpperCase()}
          </a>
        </header>
        <main key={status.settings.username + path}>
          {page === "library" ? (
            <Library {...ctx} />
          ) : page === "review" ? (
            <Studio
              {...ctx}
              id={Number(id)}
              start={ply == null ? undefined : Number(ply)}
            />
          ) : page === "practice" ? (
            <Practice {...ctx} />
          ) : page === "analytics" ? (
            <Analytics {...ctx} />
          ) : page === "queue" ? (
            <Queue {...ctx} />
          ) : page === "settings" ? (
            <SettingsPage {...ctx} />
          ) : page === "import" ? (
            <Importer {...ctx} />
          ) : (
            <Home {...ctx} />
          )}
        </main>
      </div>
      {msg && (
        <button role="alert" className="toast" onClick={() => say("")}>
          {msg}
          <X />
        </button>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
