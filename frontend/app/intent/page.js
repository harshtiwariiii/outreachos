"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { PERSONA_LABEL, SIGNAL_LABEL } from "@/lib/format";
import { ScoreRing } from "@/components/charts";
import { IconBuilding, IconCopy, IconFlask, IconMail, IconPlus, IconSparkle, IconTarget, IconTrash } from "@/components/Icons";
import { Button, EmptyState, EngineBadge, Field, StageBadge, useAction, useToast } from "@/components/ui";

const SIGNAL_TYPES = Object.entries(SIGNAL_LABEL);
const daysAgoIso = (d) => new Date(Date.now() - Number(d || 0) * 86400000).toISOString();

const PRESET = {
  profile: { name: "Acme Corp", industry: "B2B SaaS", size: "200-500", description: "" },
  signals: [
    { type: "funding_round", detail: "Series B last month", days: 20 },
    { type: "hiring_trend", detail: "Hiring 5+ SDRs", days: 7 },
    { type: "tech_stack_change", detail: "Evaluating new sales engagement tools", days: 3 },
  ],
};

export default function IntentLabPage() {
  const router = useRouter();
  const toast = useToast();
  const [profile, setProfile] = useState(PRESET.profile);
  const [signals, setSignals] = useState(PRESET.signals);
  const [result, setResult] = useState(null);
  const [email, setEmail] = useState(null);
  const [emailForm, setEmailForm] = useState({ name: "Jordan Lee", tone: "professional" });
  const { busy, run } = useAction();

  const setSignal = (i, k, v) => setSignals((s) => s.map((x, j) => (j === i ? { ...x, [k]: v } : x)));
  const triggers = () =>
    signals.filter((s) => s.detail.trim()).map((s) => ({ type: s.type, detail: s.detail.trim(), occurred_at: daysAgoIso(s.days) }));

  const analyze = async () => {
    const r = await run("run", () => api.intentWorkflow({ account_profile: profile, signals: { triggers: triggers() } }));
    if (r) { setResult(r); setEmail(null); }
  };

  const draft = async () => {
    const pain = result?.research.key_pain_points[0] || "Manual prospect research slows down outbound";
    const r = await run("email", () => api.quickOutreach({ name: emailForm.name || "there", company: profile.name, pain, tone: emailForm.tone }));
    if (r) setEmail(r);
  };

  const save = async () => {
    const acc = await run("save", async () => {
      const a = await api.createAccount({
        name: profile.name.trim(), industry: profile.industry || null, size: profile.size || null, description: profile.description || null,
      });
      for (const t of triggers()) await api.addSignal(a.id, t);
      await api.analyze(a.id);
      return a;
    }, "Saved as a tracked account");
    if (acc) router.push(`/accounts/${acc.id}`);
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Intent Lab</h1>
          <p>Try the Research → Scoring → Outreach agents on any company. Nothing is saved unless you choose to.</p>
        </div>
      </div>

      <div className="grid grid-1-2">
        <div className="stack" style={{ alignSelf: "start" }}>
          <section className="card card-pad stack" style={{ gap: 12 }}>
            <h2>Company</h2>
            <Field label="Name"><input className="input" value={profile.name} onChange={(e) => setProfile({ ...profile, name: e.target.value })} /></Field>
            <div className="form-grid">
              <Field label="Industry"><input className="input" value={profile.industry} onChange={(e) => setProfile({ ...profile, industry: e.target.value })} /></Field>
              <Field label="Employees"><input className="input" value={profile.size} onChange={(e) => setProfile({ ...profile, size: e.target.value })} placeholder="200-500" /></Field>
            </div>
            <Field label="Description (optional)"><textarea className="textarea" rows={2} value={profile.description} onChange={(e) => setProfile({ ...profile, description: e.target.value })} /></Field>
          </section>

          <section className="card card-pad stack" style={{ gap: 10 }}>
            <div className="row-between">
              <h2>Buyer signals</h2>
              <Button size="sm" icon={IconPlus} onClick={() => setSignals([...signals, { type: "website_visit", detail: "", days: 0 }])}>Add</Button>
            </div>
            {signals.length === 0 && <p className="small muted">No signals — the score will rely on ICP fit only.</p>}
            {signals.map((s, i) => (
              <div key={i} className="stack" style={{ gap: 6, paddingBottom: 10, borderBottom: "1px solid var(--border)" }}>
                <div className="row">
                  <select className="select" value={s.type} onChange={(e) => setSignal(i, "type", e.target.value)} aria-label="Signal type">
                    {SIGNAL_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                  <label className="row small muted nowrap" title="How many days ago it happened">
                    <input className="input" type="number" min="0" max="365" style={{ width: 66 }} value={s.days} onChange={(e) => setSignal(i, "days", e.target.value)} />
                    days ago
                  </label>
                  <Button size="sm" variant="ghost" className="btn-danger btn-icon" icon={IconTrash} aria-label="Remove signal" onClick={() => setSignals(signals.filter((_, j) => j !== i))} />
                </div>
                <input className="input" value={s.detail} placeholder="What happened?" onChange={(e) => setSignal(i, "detail", e.target.value)} aria-label="Signal detail" />
              </div>
            ))}
            <Button variant="primary" icon={IconSparkle} busy={busy === "run"} disabled={!profile.name.trim()} onClick={analyze}>
              {busy === "run" ? "Agents working…" : "Run agents"}
            </Button>
          </section>
        </div>

        <div className="stack" style={{ alignSelf: "start" }}>
          {!result ? (
            <div className="card">
              <EmptyState icon={IconFlask} title="Run the agents to see results">
                The Research Agent writes a brief, the Scoring Agent blends a rules score with AI judgement, and the Outreach Agent drafts an email.
              </EmptyState>
            </div>
          ) : (
            <>
              <section className="card card-pad">
                <div className="row wrap" style={{ gap: 20 }}>
                  <ScoreRing score={result.scoring.intent_score} />
                  <div className="stack" style={{ gap: 8, flex: 1, minWidth: 200 }}>
                    <div className="row wrap"><StageBadge stage={result.scoring.stage} /><EngineBadge engine={result.scoring.engine} /></div>
                    <div className="small muted tabular">
                      Rules {result.scoring.rule_score} · AI {result.scoring.llm_score ?? "offline"} · ICP fit {Math.round(result.research.icp_fit_score * 100)}%
                    </div>
                    <p>{result.scoring.reason}</p>
                  </div>
                  <Button icon={IconBuilding} busy={busy === "save"} onClick={save}>Save as account</Button>
                </div>
              </section>
              <section className="card card-pad stack" style={{ gap: 12 }}>
                <div className="row-between"><h2>Research brief</h2><EngineBadge engine={result.research.engine} /></div>
                <p>{result.research.company_overview}</p>
                <div className="grid grid-2" style={{ gap: 14 }}>
                  <div>
                    <h3 style={{ marginBottom: 8 }}>Pain points</h3>
                    <ul className="pill-list">{result.research.key_pain_points.map((p, i) => <li key={i}><IconTarget />{p}</li>)}</ul>
                  </div>
                  <div>
                    <h3 style={{ marginBottom: 8 }}>Who to contact</h3>
                    <ul className="pill-list">
                      {result.research.decision_makers.map((d, i) => (
                        <li key={i} style={{ justifyContent: "space-between" }}><span>{d.title}</span><span className="badge">{PERSONA_LABEL[d.persona] || d.persona}</span></li>
                      ))}
                    </ul>
                  </div>
                </div>
              </section>
              <section className="card card-pad stack" style={{ gap: 12 }}>
                <h2>Quick outreach draft</h2>
                <div className="row wrap">
                  <input className="input" style={{ maxWidth: 220 }} value={emailForm.name} onChange={(e) => setEmailForm({ ...emailForm, name: e.target.value })} placeholder="Recipient name" aria-label="Recipient name" />
                  <select className="select" style={{ maxWidth: 160 }} value={emailForm.tone} onChange={(e) => setEmailForm({ ...emailForm, tone: e.target.value })} aria-label="Tone">
                    <option value="professional">Professional</option><option value="friendly">Friendly</option><option value="direct">Direct</option>
                  </select>
                  <Button icon={IconMail} busy={busy === "email"} onClick={draft}>Draft email</Button>
                </div>
                {email && (
                  <div className="stack" style={{ gap: 8 }}>
                    <div className="row-between"><strong>{email.subject}</strong><EngineBadge engine={email.engine} /></div>
                    <div className="email-body">{email.body}</div>
                    <div className="row">
                      <Button size="sm" variant="ghost" icon={IconCopy} onClick={() => navigator.clipboard.writeText(`Subject: ${email.subject}\n\n${email.body}`).then(() => toast("Copied"), () => toast("Clipboard not available", "error"))}>Copy</Button>
                      <span className="small subtle">{email.reasoning}</span>
                    </div>
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
