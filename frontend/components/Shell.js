"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { clearToken, getToken } from "@/lib/auth";
import { clearMe, isAdmin, useMe } from "@/lib/user";
import {
  IconBuilding, IconDashboard, IconFlask, IconGauge, IconLogout, IconMail, IconMoon, IconSun, IconUsers,
} from "./Icons";
import { ToastProvider } from "./ui";

const NAV = [
  { href: "/", label: "Dashboard", icon: IconDashboard },
  { href: "/accounts", label: "Accounts", icon: IconBuilding },
  { href: "/outreach", label: "Outreach", icon: IconMail },
  { href: "/intent", label: "Intent Lab", icon: IconFlask },
  { href: "/scoring", label: "How scoring works", icon: IconGauge },
];
const ADMIN_NAV = [{ href: "/team", label: "Team", icon: IconUsers }];

function AiStatus() {
  const [status, setStatus] = useState(null);
  const [offline, setOffline] = useState(false);
  useEffect(() => {
    let alive = true;
    const load = () =>
      api.status()
        .then((s) => alive && (setStatus(s.llm), setOffline(false)))
        .catch(() => alive && setOffline(true));
    load();
    const t = setInterval(load, 30000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  let led = "", title = "Checking…", detail = "";
  if (offline) {
    title = "API offline";
    detail = "Start the backend";
  } else if (status) {
    const claude = status.provider === "anthropic";
    if (status.available && status.model_installed) {
      led = "on"; title = "AI online"; detail = claude ? `Claude · ${status.model}` : status.model;
    } else if (!status.enabled) {
      led = "warn"; title = "Rules mode"; detail = "LLM disabled";
    } else if (claude) {
      led = "warn"; title = "Rules mode"; detail = "Add an Anthropic API key";
    } else {
      led = "warn"; title = "Rules mode";
      detail = status.available ? `Pull ${status.model}` : "Ollama not running";
    }
  }
  return (
    <Link href="/scoring" className="status-pill" style={{ textDecoration: "none" }} title={status?.detail || ""}>
      <span className={`led ${led}`} />
      <span><strong>{title}</strong>{detail}</span>
    </Link>
  );
}

function ThemeToggle() {
  const [theme, setTheme] = useState(null);
  useEffect(() => setTheme(document.documentElement.dataset.theme || "light"), []);
  const flip = () => {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch { /* private mode */ }
    setTheme(next);
  };
  return (
    <button type="button" className="btn btn-ghost btn-sm" onClick={flip} aria-label="Toggle dark mode">
      {theme === "dark" ? <IconSun /> : <IconMoon />}
      <span className="hide-sm">{theme === "dark" ? "Light mode" : "Dark mode"}</span>
    </button>
  );
}

function SignOut() {
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => setSignedIn(Boolean(getToken())), []);
  if (!signedIn) return null;
  return (
    <button
      type="button"
      className="btn btn-ghost btn-sm"
      onClick={() => { clearToken(); clearMe(); window.location.assign("/login"); }}
    >
      <IconLogout />
      <span className="hide-sm">Sign out</span>
    </button>
  );
}

function WhoAmI({ me }) {
  if (!me || me.id === null) return null;
  return (
    <div className="small muted" style={{ textAlign: "center" }} title={me.email || ""}>
      Signed in as <strong style={{ color: "var(--text)" }}>{me.name}</strong>
      {me.role === "admin" ? " · admin" : ""}
    </div>
  );
}

export default function Shell({ children }) {
  const path = usePathname();
  if (path === "/login") return <ToastProvider>{children}</ToastProvider>;
  return <AppShell path={path}>{children}</AppShell>;
}

function AppShell({ path, children }) {
  const me = useMe();
  const isActive = (href) => (href === "/" ? path === "/" : path.startsWith(href));
  const nav = isAdmin(me) ? [...NAV, ...ADMIN_NAV] : NAV;
  return (
    <ToastProvider>
      <div className="shell">
        <aside className="sidebar">
          <Link href="/" className="brand" style={{ textDecoration: "none", color: "inherit" }}>
            <div className="brand-mark">O</div>
            <div>
              <div className="brand-name">OutreachOS</div>
              <div className="brand-tag">AI outbound platform</div>
            </div>
          </Link>
          <nav className="nav">
            {nav.map(({ href, label, icon: Icon }) => (
              <Link key={href} href={href} className={isActive(href) ? "active" : ""} title={label}>
                <Icon />
                <span>{label}</span>
              </Link>
            ))}
          </nav>
          <div className="sidebar-foot">
            <WhoAmI me={me} />
            <AiStatus />
            <div className="row" style={{ justifyContent: "center" }}>
              <ThemeToggle />
              <SignOut />
            </div>
          </div>
        </aside>
        <main className="main">{children}</main>
      </div>
    </ToastProvider>
  );
}
