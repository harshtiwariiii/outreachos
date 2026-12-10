"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { getToken, safeNext, setToken } from "@/lib/auth";
import { clearMe } from "@/lib/user";
import { Banner, Button, Field, Spinner } from "@/components/ui";

function LoginInner() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [checking, setChecking] = useState(true);
  const [slow, setSlow] = useState(false);
  const [password, setPassword] = useState("");
  const [email, setEmail] = useState("");
  const [teamAccounts, setTeamAccounts] = useState(false);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    // Free hosting sleeps when idle; the first request can take ~a minute.
    const t = setTimeout(() => setSlow(true), 3000);
    api.authStatus()
      .then((s) => {
        if (!s.required || getToken()) router.replace(next);
        else { setTeamAccounts(Boolean(s.user_accounts)); setChecking(false); }
      })
      .catch((e) => { setError(e.message); setChecking(false); })
      .finally(() => clearTimeout(t));
    return () => clearTimeout(t);
  }, [next, router]);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { token, expires_at } = await api.login(password, email.trim());
      setToken(token, expires_at);
      clearMe();
      router.replace(next);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <div className="login-wrap">
      <div className="card login-card">
        <div className="brand" style={{ padding: 0, marginBottom: 18 }}>
          <div className="brand-mark">O</div>
          <div>
            <div className="brand-name">OutreachOS</div>
            <div className="brand-tag">AI outbound platform</div>
          </div>
        </div>
        {checking ? (
          <div className="stack" style={{ gap: 10, alignItems: "center", padding: "18px 0" }}>
            <Spinner />
            <p className="muted small" style={{ textAlign: "center" }}>
              {slow ? "Waking up the server — free hosting sleeps when idle. This can take up to a minute…" : "Connecting…"}
            </p>
          </div>
        ) : (
          <form onSubmit={submit} className="stack" style={{ gap: 14 }}>
            <div>
              <h1 style={{ fontSize: 18 }}>Sign in</h1>
              <p className="muted small" style={{ marginTop: 4 }}>
                {teamAccounts
                  ? "Use your work email and password. Admins can leave the email empty and use the access password."
                  : "Enter the access password you were given."}
              </p>
            </div>
            {error && <Banner kind="error">{error}</Banner>}
            {teamAccounts && (
              <Field label="Work email">
                <input className="input" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" />
              </Field>
            )}
            <Field label="Password">
              <input className="input" type="password" autoFocus={!teamAccounts} autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
            <Button type="submit" variant="primary" busy={busy} disabled={!password}>Sign in</Button>
          </form>
        )}
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginInner />
    </Suspense>
  );
}
