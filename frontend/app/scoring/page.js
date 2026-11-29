"use client";

import { Fragment } from "react";
import { api } from "@/lib/api";
import { STAGE_LABEL } from "@/lib/format";
import { IconBook, IconGauge, IconMail, IconRadar, IconSparkle } from "@/components/Icons";
import { Banner, ErrorBanner, Skeleton, useLoad } from "@/components/ui";

function SystemStatus({ status }) {
  const llm = status.llm;
  const ready = llm.available && llm.model_installed;
  return (
    <section className="card card-pad">
      <div className="row-between" style={{ marginBottom: 10 }}>
        <h2>AI engine</h2>
        <span className={`badge ${ready ? "badge-good" : "badge-warn"}`}>{ready ? "Online" : "Rules mode"}</span>
      </div>
      <dl className="kv">
        <dt>Provider</dt><dd>Ollama (runs locally — data never leaves your machine)</dd>
        <dt>Endpoint</dt><dd><code>{llm.base_url}</code></dd>
        <dt>Chat model</dt><dd><code>{llm.model}</code> {llm.available && <span className="small subtle">{llm.model_installed ? "installed" : "not installed"}</span>}</dd>
        <dt>Embeddings</dt><dd><code>{llm.embedding_model}</code> {llm.available && <span className="small subtle">{llm.embedding_model_installed ? "installed" : "not installed"}</span>}</dd>
        <dt>Version</dt><dd>{status.app} {status.version}</dd>
      </dl>
      {!ready && (
        <div className="mt-16">
          <Banner>
            {!llm.enabled ? "AI is switched off (LLM_ENABLED=false)." : llm.available ? "Ollama is running but the model isn’t installed yet." : "Ollama isn’t reachable."}{" "}
            Every agent automatically falls back to deterministic rules, so the app keeps working. To enable AI, install Ollama and run:
            <div className="code" style={{ marginTop: 8 }}>{`ollama pull ${llm.model}\nollama pull ${llm.embedding_model}`}</div>
          </Banner>
        </div>
      )}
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
            <li><div><strong className="row"><IconRadar width={15} height={15} /> Capture signals</strong><p className="muted small">Funding, hiring, tool changes, website visits and more are logged per account.</p></div></li>
            <li><div><strong className="row"><IconBook width={15} height={15} /> Retrieve context (RAG)</strong><p className="muted small">The most relevant passages from the account’s knowledge base are found by embedding similarity (keyword match when offline).</p></div></li>
            <li><div><strong className="row"><IconSparkle width={15} height={15} /> Research Agent</strong><p className="muted small">Writes a company brief, pain points and the roles to contact — instructed never to invent facts.</p></div></li>
            <li><div><strong className="row"><IconGauge width={15} height={15} /> Scoring Agent</strong><p className="muted small">Blends the rules score below with the model’s own 0–100 judgement.</p></div></li>
            <li><div><strong className="row"><IconMail width={15} height={15} /> Outreach Agent</strong><p className="muted small">Drafts a short email from the research. A human approves every email before it is sent.</p></div></li>
          </ol>
        </section>
        {status.data ? <SystemStatus status={status.data} /> : <div className="card card-pad"><Skeleton height={180} /></div>}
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
            <section className="card">
              <div className="card-head"><h2>Signal weights</h2><span className="hint">points added per signal</span></div>
              <div className="card-body table-wrap">
                <table className="table">
                  <thead><tr><th>Signal</th><th className="num">Weight</th><th style={{ width: "45%" }} /></tr></thead>
                  <tbody>
                    {[...m.signal_types].sort((a, b) => b.weight - a.weight).map((s) => (
                      <tr key={s.value}>
                        <td>{s.label}</td>
                        <td className="num"><strong>{s.weight}</strong></td>
                        <td><div className="score-bar" style={{ width: "100%" }}><span style={{ width: `${(s.weight / 25) * 100}%` }} /></div></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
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
