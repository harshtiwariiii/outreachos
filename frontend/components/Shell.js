"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { clearToken, getToken } from "@/lib/auth";
import {
  IconBuilding, IconDashboard, IconFlask, IconGauge, IconLogout, IconMail, IconMoon, IconSun,
} from "./Icons";
import { ToastProvider } from "./ui";

const NAV = [
  { href: "/", label: "Dashboard", icon: IconDashboard },
  { href: "/accounts", label: "Accounts", icon: IconBuilding },
  { href: "/outreach", label: "Outreach", icon: IconMail },
  { href: "/intent", label: "Intent Lab", icon: IconFlask },
  { href: "/scoring", label: "How scoring works", icon: IconGauge },
];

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
    if (status.available && status.model_installed) {
      led = "on"; title = "AI online"; detail = status.model;
    } else if (!status.enabled) {
      led = "warn"; title = "Rules mode"; detail = "LLM disabled";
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
      onClick={() => { clearToken(); window.location.assign("/login"); }}
    >
      <IconLogout />
      <span className="hide-sm">Sign out</span>
    </button>
  );
}

export default function Shell({ children }) {
  const path = usePathname();
  const isActive = (href) => (href === "/" ? path === "/" : path.startsWith(href));
  if (path === "/login") return <ToastProvider>{children}</ToastProvider>;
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
            {NAV.map(({ href, label, icon: Icon }) => (
              <Link key={href} href={href} className={isActive(href) ? "active" : ""} title={label}>
                <Icon />
                <span>{label}</span>
              </Link>
            ))}
          </nav>
          <div className="sidebar-foot">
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
