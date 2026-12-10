"use client";

import { Fragment, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { STAGE_LABEL } from "@/lib/format";
import { isAdmin, useMe } from "@/lib/user";
import { IconBook, IconCheck, IconGauge, IconMail, IconRadar, IconSparkle } from "@/components/Icons";
import { Banner, Button, ErrorBanner, Skeleton, useAction, useLoad } from "@/components/ui";

function SystemStatus({ status }) {
  const llm = status.llm;
  const ready = llm.available && llm.model_installed;
  const claude = llm.provider === "anthropic";
  return (
    <section className="card card-pad">
      <div className="row-between" style={{ marginBottom: 10 }}>
        <h2>AI engine</h2>
        <span className={`badge ${ready ? "badge-good" : "badge-warn"}`}>{ready ? "Online" : "Rules mode"}</span>
      </div>
      <dl className="kv">
        {claude ? (
          <>
            <dt>Provider</dt><dd>Claude API (Anthropic) — hosted, works on any server</dd>
            <dt>Model</dt><dd><code>{llm.model}</code></dd>
            <dt>Retrieval</dt><dd>Keyword search over the knowledge base</dd>
          </>
        ) : (
          <>
            <dt>Provider</dt><dd>Ollama (runs locally — data never leaves your machine)</dd>
            <dt>Endpoint</dt><dd><code>{llm.base_url}</code></dd>
            <dt>Chat model</dt><dd><code>{llm.model}</code> {llm.available && <span className="small subtle">{llm.model_installed ? "installed" : "not installed"}</span>}</dd>
            <dt>Embeddings</dt><dd><code>{llm.embedding_model}</code> {llm.available && <span className="small subtle">{llm.embedding_model_installed ? "installed" : "not installed"}</span>}</dd>
          </>
        )}
        <dt>Version</dt><dd>{status.app} {status.version}</dd>
      </dl>
      {!ready && (
        <div className="mt-16">
          <Banner>
            {!llm.enabled
              ? "AI is switched off (LLM_ENABLED=false)."
              : claude
                ? "The Claude API key isn’t set."
                : llm.available ? "Ollama is running but the model isn’t installed yet." : "Ollama isn’t reachable."}{" "}
            Every agent automatically falls back to deterministic rules, so the app keeps working.{" "}
            {claude ? (
              <>To enable AI, set <code>ANTHROPIC_API_KEY</code> on the server (on Render: Environment) and redeploy.</>
            ) : (
              <>
                To enable AI locally, install Ollama and run:
                <div className="code" style={{ marginTop: 8 }}>{`ollama pull ${llm.model}\nollama pull ${llm.embedding_model}`}</div>
                On a hosted server, set <code>LLM_PROVIDER=anthropic</code> and <code>ANTHROPIC_API_KEY</code> instead.
              </>
            )}
          </Banner>
        </div>
      )}
    </section>
  );
}

function EmailDelivery({ email }) {
  return (
    <section className="card card-pad">
      <div className="row-between" style={{ marginBottom: 10 }}>
        <h2>Email delivery</h2>
        <span className={`badge ${email.smtp ? "badge-good" : ""}`}>{email.smtp ? "Sending on" : "Manual sending"}</span>
      </div>
      <dl className="kv">
        <dt>Sending</dt><dd>{email.smtp ? <>Approved emails can be sent from <code>{email.sender}</code></> : "Copy or open approved emails in your mail app"}</dd>
        <dt>Reply detection</dt><dd>{email.imap ? "On — replies and bounces are found automatically" : "Off — mark replies by hand"}</dd>
      </dl>
      {!email.smtp && (
        <p className="small muted" style={{ marginTop: 10 }}>
          To send from the app, set <code>SMTP_HOST</code>, <code>SMTP_USERNAME</code> and <code>SMTP_PASSWORD</code> (for Gmail, use an app password).
          Add <code>IMAP_HOST</code> to detect replies automatically.
        </p>
      )}
    </section>
  );
}

function WeightsTable({ meta, onSaved }) {
  const me = useMe();
  const editable = isAdmin(me);
  const [draft, setDraft] = useState({});
  const { busy, run } = useAction();
  useEffect(() => setDraft(Object.fromEntries(meta.signal_types.map((s) => [s.value, s.weight]))), [meta]);
  const max = meta.max_signal_weight;
  const changed = meta.signal_types.some((s) => Number(draft[s.value]) !== s.weight);
  const custom = meta.signal_types.some((s) => s.weight !== s.default_weight);
  const valid = Object.values(draft).every((v) => Number.isInteger(Number(v)) && v !== "" && Number(v) >= 0 && Number(v) <= max);
  const save = () =>
    run("save", () => api.saveWeights(Object.fromEntries(Object.entries(draft).map(([k, v]) => [k, Number(v)]))),
      "Weights saved — scores update the next time each account is analyzed").then((r) => r && onSaved());
  const reset = () => run("reset", () => api.resetWeights(), "Default weights restored").then((r) => r && onSaved());

  return (
    <section className="card">
      <div className="card-head">
        <h2>Signal weights</h2>
        <span className="hint">{editable ? `points added per signal · editable (0–${max})` : "points added per signal"}</span>
      </div>
      <div className="card-body table-wrap">
        <table className="table">
          <thead><tr><th>Signal</th><th className="num">Weight</th><th style={{ width: "40%" }} /></tr></thead>
          <tbody>
            {[...meta.signal_types].sort((a, b) => b.default_weight - a.default_weight).map((s) => (
              <tr key={s.value}>
                <td>
                  {s.label}
                  {s.weight !== s.default_weight && <span className="small subtle"> · default {s.default_weight}</span>}
                </td>
                <td className="num">
                  {editable ? (
                    <input className="input tabular" type="number" min={0} max={max} step={1} style={{ width: 72, textAlign: "right" }}
                      aria-label={`${s.label} weight`} value={draft[s.value] ?? ""}
                      onChange={(e) => setDraft((d) => ({ ...d, [s.value]: e.target.value }))} />
                  ) : <strong>{s.weight}</strong>}
                </td>
                <td><div className="score-bar" style={{ width: "100%" }}><span style={{ width: `${(Math.min(Number(draft[s.value] ?? s.weight) || 0, max) / max) * 100}%` }} /></div></td>
              </tr>
            ))}
          </tbody>
        </table>
        {editable && (
          <div className="row wrap" style={{ marginTop: 12 }}>
            <Button size="sm" variant="primary" icon={IconCheck} busy={busy === "save"} disabled={!changed || !valid} onClick={save}>Save weights</Button>
            {custom && <Button size="sm" variant="ghost" busy={busy === "reset"} onClick={reset}>Restore defaults</Button>}
            {!valid && <span className="small" style={{ color: "var(--critical-text)" }}>Weights must be whole numbers from 0 to {max}.</span>}
          </div>
        )}
      </div>
    </section>
  );
}

export default function ScoringPage() {
  const meta = useLoad(() => api.meta(), []);
  const status = useLoad(() => api.status(), []);
  const m = meta.data;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>How scoring works</h1>
          <p>Every intent score is explainable: a transparent rules score, blended with AI judgement.</p>
        </div>
      </div>
      <ErrorBanner error={meta.error || status.error} onRetry={() => { meta.reload(); status.reload(); }} />

      <div className="grid grid-2">
        <section className="card card-pad">
          <h2 style={{ marginBottom: 14 }}>The agent pipeline</h2>
          <ol className="step-list">
            <li><div><strong className="row"><IconRadar width={15} height={15} /> Capture signals</strong><p className="muted small">Funding, hiring, tool changes, website visits and more are logged per account — typed in by reps, or found automatically on public job boards and in the news.</p></div></li>
            <li><div><strong className="row"><IconBook width={15} height={15} /> Retrieve context (RAG)</strong><p className="muted small">The most relevant passages from the account’s knowledge base are found by embedding similarity (keyword match when offline).</p></div></li>
            <li><div><strong className="row"><IconSparkle width={15} height={15} /> Research Agent</strong><p className="muted small">Writes a company brief, pain points and the roles to contact — instructed never to invent facts.</p></div></li>
            <li><div><strong className="row"><IconGauge width={15} height={15} /> Scoring Agent</strong><p className="muted small">Blends the rules score below with the model’s own 0–100 judgement.</p></div></li>
            <li><div><strong className="row"><IconMail width={15} height={15} /> Outreach Agent</strong><p className="muted small">Drafts a short email from the research. A human approves every email before it is sent.</p></div></li>
          </ol>
        </section>
        {status.data ? (
          <div className="stack">
            <SystemStatus status={status.data} />
            {status.data.email && <EmailDelivery email={status.data.email} />}
          </div>
        ) : <div className="card card-pad"><Skeleton height={180} /></div>}
      </div>

      {!m ? (
        <div className="mt-16"><Skeleton height={260} /></div>
      ) : (
        <div className="stack mt-16">
          <section className="card card-pad">
            <h2 style={{ marginBottom: 8 }}>The formula</h2>
            <div className="code" style={{ fontSize: 13 }}>
{`rules score = Σ (signal weight × recency factor) + ICP fit × ${m.scoring.icp_bonus_max}      (capped at 100)
final score = ${(1 - m.scoring.llm_weight) * 100}% × rules score + ${m.scoring.llm_weight * 100}% × AI score          (rules only when AI is offline)`}
            </div>
            <p className="small muted" style={{ marginTop: 10 }}>
              The stage is always derived from the final score, so the two can never disagree. Accounts at or above{" "}
              <strong>{m.scoring.hot_threshold}</strong> are flagged as hot.
            </p>
          </section>

          <div className="grid grid-3-1">
            <WeightsTable meta={m} onSaved={meta.reload} />
            <div className="stack">
              <section className="card card-pad">
                <h2 style={{ marginBottom: 10 }}>Recency decay</h2>
                <dl className="kv">
                  {m.scoring.recency.map((r) => (
                    <Fragment key={r.factor}><dt>{r.max_age_days ? `≤ ${r.max_age_days} days` : "Older"}</dt><dd className="tabular">× {r.factor}</dd></Fragment>
                  ))}
                </dl>
              </section>
              <section className="card card-pad">
                <h2 style={{ marginBottom: 10 }}>Buying stages</h2>
                <dl className="kv">
                  <dt>{STAGE_LABEL.awareness}</dt><dd>0 – {m.scoring.stage_thresholds.interest - 1}</dd>
                  <dt>{STAGE_LABEL.interest}</dt><dd>{m.scoring.stage_thresholds.interest} – {m.scoring.stage_thresholds.consideration - 1}</dd>
                  <dt>{STAGE_LABEL.consideration}</dt><dd>{m.scoring.stage_thresholds.consideration} – {m.scoring.stage_thresholds.decision - 1}</dd>
                  <dt>{STAGE_LABEL.decision}</dt><dd>{m.scoring.stage_thresholds.decision} – 100</dd>
                </dl>
              </section>
            </div>
          </div>

          <div className="grid grid-2">
            <section className="card card-pad">
              <h2 style={{ marginBottom: 10 }}>Ideal customer profile</h2>
              <p className="small muted" style={{ marginBottom: 10 }}>ICP fit starts at 30%, +40% for a target industry, +30% for a target company size. Configure via <code>ICP_INDUSTRIES</code> / <code>ICP_SIZES</code>.</p>
              <dl className="kv">
                <dt>Industries</dt><dd>{m.icp.industries.join(", ")}</dd>
                <dt>Company sizes</dt><dd>{m.icp.sizes.join(", ")}</dd>
              </dl>
            </section>
            <section className="card card-pad">
              <h2 style={{ marginBottom: 10 }}>Time-saved estimate</h2>
              <p className="small muted" style={{ marginBottom: 10 }}>The dashboard’s “rep time saved” figure is an estimate based on these assumptions about manual effort. Tune them via <code>MINUTES_SAVED_PER_RESEARCH</code> / <code>MINUTES_SAVED_PER_EMAIL</code>.</p>
              <dl className="kv">
                <dt>Per analysis</dt><dd>{m.roi.minutes_per_research} minutes of manual research</dd>
                <dt>Per email</dt><dd>{m.roi.minutes_per_email} minutes of writing</dd>
              </dl>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
