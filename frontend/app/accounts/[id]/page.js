"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { PERSONA_LABEL, SIGNAL_LABEL, STAGE_LABEL, formatDate, timeAgo } from "@/lib/format";
import AccountForm from "@/components/AccountForm";
import { ScoreHistory, ScoreRing } from "@/components/charts";
import { EmailCard, EmailComposer } from "@/components/Email";
import {
  IconArrowLeft, IconBolt, IconBook, IconEdit, IconExternal, IconGlobe, IconLinkedin, IconMail, IconPlus,
  IconRadar, IconRefresh, IconSparkle, IconTarget, IconTrash, IconUsers,
} from "@/components/Icons";
import {
  Banner, Button, EmptyState, EngineBadge, ErrorBanner, Field, Modal, PriorityTag, Skeleton, StageBadge,
  useAction, useLoad,
} from "@/components/ui";

const SIGNAL_TYPES = Object.entries(SIGNAL_LABEL);
const today = () => new Date().toISOString().slice(0, 10);

/* ------------------------------------------------------------------ tabs */
function SignalsTab({ account, onChange }) {
  const [form, setForm] = useState({ type: "funding_round", detail: "", source: "", occurred_at: today() });
  const [lastRefresh, setLastRefresh] = useState(null);
  const { busy, run } = useAction();
  const refresh = async () => {
    const r = await run("refresh", () => api.refreshSignals(account.id), (x) =>
      x.added.length ? `Found ${x.added.length} new signal(s) — re-run the analysis to update the score` : "No new signals found");
    if (r) { setLastRefresh(r); if (r.added.length) onChange(); }
  };
  const add = async (e) => {
    e.preventDefault();
    const ok = await run("add", () => api.addSignal(account.id, {
      type: form.type,
      detail: form.detail.trim(),
      source: form.source.trim() || null,
      occurred_at: form.occurred_at ? new Date(`${form.occurred_at}T12:00:00Z`).toISOString() : null,
    }), "Signal added — re-run the analysis to update the score");
    if (ok) { setForm((f) => ({ ...f, detail: "", source: "" })); onChange(); }
  };
  return (
    <div className="grid grid-1-2">
      <form className="card card-pad stack" onSubmit={add} style={{ gap: 12, alignSelf: "start" }}>
        <h2>Log a buyer signal</h2>
        <Field label="Type">
          <select className="select" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
            {SIGNAL_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
        <Field label="What happened *">
          <textarea className="textarea" rows={3} required maxLength={2000} value={form.detail} onChange={(e) => setForm({ ...form, detail: e.target.value })} placeholder="Raised a $20M Series B" />
        </Field>
        <div className="form-grid">
          <Field label="Source"><input className="input" value={form.source} maxLength={120} onChange={(e) => setForm({ ...form, source: e.target.value })} placeholder="Press release" /></Field>
          <Field label="Date"><input className="input" type="date" value={form.occurred_at} max={today()} onChange={(e) => setForm({ ...form, occurred_at: e.target.value })} /></Field>
        </div>
        <Button type="submit" variant="primary" icon={IconPlus} busy={busy === "add"} disabled={!form.detail.trim()}>Add signal</Button>
      </form>
      <div className="card card-pad">
        <div className="row-between wrap" style={{ marginBottom: 12 }}>
          <p className="small muted" style={{ maxWidth: 520 }}>
            <strong>Find new signals</strong> checks the company’s public job board (Greenhouse / Lever) for open sales roles and Google News for funding, launches, leadership changes and expansion.
          </p>
          <Button icon={IconRefresh} busy={busy === "refresh"} onClick={refresh}>Find new signals</Button>
        </div>
        {lastRefresh && (
          <p className="small subtle" style={{ marginBottom: 12 }}>
            Checked: {lastRefresh.checked.join(", ") || "nothing"}
            {lastRefresh.errors.length > 0 && ` · problems: ${lastRefresh.errors.join(", ")}`}
          </p>
        )}
        {account.signals.length === 0 ? (
          <EmptyState icon={IconRadar} title="No signals yet">Funding rounds, hiring spikes, tool changes and website visits all raise the intent score.</EmptyState>
        ) : (
          <div className="list">
            {account.signals.map((s) => (
              <div key={s.id} className="list-item">
                <div className="icon-chip"><IconRadar /></div>
                <div className="grow">
                  <div className="row wrap">
                    <strong>{SIGNAL_LABEL[s.type] || s.type}</strong>
                    {s.source && <span className="small subtle">· {s.source}</span>}
                    {s.automatic && <span className="badge badge-accent" title="Found automatically by a signal connector">Auto</span>}
                  </div>
                  <div>
                    {s.detail}
                    {s.url && /^https?:\/\//i.test(s.url) && (
                      <a href={s.url} target="_blank" rel="noopener noreferrer" className="small" style={{ marginLeft: 6, whiteSpace: "nowrap" }}>
                        Source <IconExternal width={12} height={12} />
                      </a>
                    )}
                  </div>
                  <div className="small subtle">{formatDate(s.occurred_at || s.created_at)}</div>
                </div>
                <Button size="sm" variant="ghost" className="btn-danger" icon={IconTrash} aria-label="Delete signal" busy={busy === `del${s.id}`}
                  onClick={() => run(`del${s.id}`, () => api.deleteSignal(account.id, s.id), "Signal removed").then(onChange)} />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function ContactsTab({ account, onChange, onDraft }) {
  const [form, setForm] = useState({ name: "", title: "", email: "", linkedin_url: "" });
  const { busy, run } = useAction();
  const suggested = account.latest_analysis?.decision_makers || [];
  const add = async (e) => {
    e.preventDefault();
    const ok = await run("add", () => api.addContact(account.id, Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim() || null]))), "Contact added");
    if (ok) { setForm({ name: "", title: "", email: "", linkedin_url: "" }); onChange(); }
  };
  return (
    <div className="grid grid-1-2">
      <div className="stack" style={{ alignSelf: "start" }}>
        <form className="card card-pad stack" onSubmit={add} style={{ gap: 12 }}>
          <h2>Add a contact</h2>
          <Field label="Name *"><input className="input" required maxLength={200} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Job title"><input className="input" maxLength={200} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="VP of Sales" /></Field>
          <Field label="Email"><input className="input" type="email" maxLength={254} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
          <Field label="LinkedIn URL"><input className="input" maxLength={300} value={form.linkedin_url} onChange={(e) => setForm({ ...form, linkedin_url: e.target.value })} /></Field>
          <Button type="submit" variant="primary" icon={IconPlus} busy={busy === "add"} disabled={!form.name.trim()}>Add contact</Button>
        </form>
        {suggested.length > 0 && (
          <div className="card card-pad">
            <h3 style={{ marginBottom: 8 }}>Roles the AI suggests targeting</h3>
            <div className="list">
              {suggested.map((d, i) => (
                <div key={i} className="list-item" style={{ padding: "7px 0" }}>
                  <div className="grow">{d.title}</div>
                  <span className="badge">{PERSONA_LABEL[d.persona] || d.persona}</span>
                  <Button size="sm" variant="ghost" onClick={() => setForm((f) => ({ ...f, title: d.title }))}>Use</Button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
      <div className="card card-pad">
        {account.contacts.length === 0 ? (
          <EmptyState icon={IconUsers} title="No contacts yet">Add the people you want to reach — the Outreach Agent tailors each email to their role.</EmptyState>
        ) : (
          <div className="list">
            {account.contacts.map((c) => (
              <div key={c.id} className="list-item">
                <div className="icon-chip neutral" style={{ fontWeight: 650 }}>{c.name.slice(0, 1).toUpperCase()}</div>
                <div className="grow">
                  <div className="cell-title">{c.name}</div>
                  <div className="cell-sub">{c.title || "No title"}{c.email && ` · ${c.email}`}</div>
                </div>
                {c.linkedin_url && /^https?:\/\//i.test(c.linkedin_url) && (
                  <a className="btn btn-sm btn-ghost btn-icon" href={c.linkedin_url} target="_blank" rel="noopener noreferrer" aria-label="LinkedIn profile"><IconLinkedin /></a>
                )}
                <Button size="sm" icon={IconMail} onClick={() => onDraft(c.id)}>Draft email</Button>
                <Button size="sm" variant="ghost" className="btn-danger" icon={IconTrash} aria-label="Delete contact" busy={busy === `del${c.id}`}
                  onClick={() => run(`del${c.id}`, () => api.deleteContact(account.id, c.id), "Contact removed").then(onChange)} />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function KnowledgeTab({ account, onChange }) {
  const docs = useLoad(() => api.knowledge(account.id), [account.id]);
  const [form, setForm] = useState({ title: "", content: "" });
  const [open, setOpen] = useState(null);
  const { busy, run } = useAction();
  const add = async (e) => {
    e.preventDefault();
    const doc = await run("add", () => api.addKnowledge(account.id, { title: form.title.trim(), content: form.content.trim() }),
      (d) => (d.embedded ? `Indexed in ${d.chunk_count} chunk(s) with embeddings` : `Stored in ${d.chunk_count} chunk(s) (keyword search — embeddings offline)`));
    if (doc) { setForm({ title: "", content: "" }); docs.reload(); onChange(); }
  };
  return (
    <div className="grid grid-1-2">
      <form className="card card-pad stack" onSubmit={add} style={{ gap: 12, alignSelf: "start" }}>
        <h2>Add knowledge</h2>
        <p className="small muted">Paste call notes, website copy or news. The Research Agent retrieves the most relevant passages (RAG) every time it analyzes this account.</p>
        <Field label="Title *"><input className="input" required maxLength={200} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Discovery call notes" /></Field>
        <Field label="Content *"><textarea className="textarea" rows={8} required maxLength={50000} value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} /></Field>
        <Button type="submit" variant="primary" icon={IconPlus} busy={busy === "add"} disabled={!form.title.trim() || !form.content.trim()}>Add to knowledge base</Button>
      </form>
      <div className="card card-pad">
        <ErrorBanner error={docs.error} onRetry={docs.reload} />
        {!docs.data ? <Skeleton height={80} /> : docs.data.length === 0 ? (
          <EmptyState icon={IconBook} title="Knowledge base is empty">Context you add here makes the AI research far more specific.</EmptyState>
        ) : (
          <div className="list">
            {docs.data.map((d) => (
              <div key={d.id} className="list-item">
                <div className="icon-chip"><IconBook /></div>
                <div className="grow">
                  <div className="row wrap">
                    <strong>{d.title}</strong>
                    <span className="badge">{d.chunk_count} chunk(s)</span>
                    <span className={`badge ${d.embedded ? "badge-good" : ""}`}>{d.embedded ? "Embedded" : "Keyword only"}</span>
                  </div>
                  <p className={`muted small ${open === d.id ? "" : "clamp-2"}`} style={{ marginTop: 4, whiteSpace: "pre-wrap" }}>{d.content}</p>
                  <button type="button" className="btn btn-ghost btn-sm" style={{ paddingLeft: 0 }} onClick={() => setOpen(open === d.id ? null : d.id)}>{open === d.id ? "Show less" : "Show more"}</button>
                </div>
                <Button size="sm" variant="ghost" className="btn-danger" icon={IconTrash} aria-label="Delete document" busy={busy === `del${d.id}`}
                  onClick={() => run(`del${d.id}`, () => api.deleteKnowledge(account.id, d.id), "Document removed").then(() => { docs.reload(); onChange(); })} />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function EmailsTab({ account, emails, onDraft, onChange }) {
  if (!emails.data) return <Skeleton height={120} />;
  return (
    <div className="stack">
      <div className="row-between">
        <p className="muted">{emails.data.length} email(s) for {account.name}</p>
        <Button variant="primary" icon={IconSparkle} onClick={() => onDraft(undefined)}>Draft email</Button>
      </div>
      {emails.data.length === 0 ? (
        <div className="card"><EmptyState icon={IconMail} title="No outreach yet">Generate a personalised draft grounded in this account’s research.</EmptyState></div>
      ) : (
        emails.data.map((e) => (
          <EmailCard key={e.id} email={e} showAccount={false}
            onChange={() => { emails.reload(); onChange(); }}
            onCreated={() => { emails.reload(); onChange(); }}
            onDelete={() => { emails.reload(); onChange(); }} />
        ))
      )}
    </div>
  );
}

function HistoryTab({ account }) {
  const history = useLoad(() => api.analyses(account.id), [account.id, account.last_analyzed_at]);
  if (!history.data) return <Skeleton height={120} />;
  if (history.data.length === 0) return <div className="card"><EmptyState icon={IconSparkle} title="Not analyzed yet">Run the AI analysis to create the first score.</EmptyState></div>;
  return (
    <div className="stack">
      <div className="card card-pad">
        <h2 style={{ marginBottom: 10 }}>Intent score over time</h2>
        <ScoreHistory analyses={history.data} />
      </div>
      <div className="card table-wrap">
        <table className="table">
          <thead><tr><th>When</th><th className="num">Final</th><th className="num">Rules</th><th className="num">AI</th><th>Stage</th><th>Engine</th><th className="num">Context</th><th className="num">Time</th></tr></thead>
          <tbody>
            {history.data.map((a) => (
              <tr key={a.id}>
                <td className="nowrap">{new Date(a.created_at).toLocaleString()}</td>
                <td className="num"><strong>{a.intent_score}</strong></td>
                <td className="num">{a.rule_score}</td>
                <td className="num">{a.llm_score ?? "—"}</td>
                <td><StageBadge stage={a.stage} /></td>
                <td><EngineBadge engine={a.engine} model={a.model} /></td>
                <td className="num">{a.context_chunks_used}</td>
                <td className="num">{(a.duration_ms / 1000).toFixed(1)}s</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ page */
export default function AccountPage({ params }) {
  const id = params.id;
  const router = useRouter();
  const acc = useLoad(() => api.account(id), [id]);
  const emails = useLoad(() => api.emails({ account_id: id }), [id]);
  const [tab, setTab] = useState("signals");
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [composer, setComposer] = useState(null); // { contactId }
  const { busy, run } = useAction();

  const a = acc.data;
  const analysis = a?.latest_analysis;

  const enrichFromWebsite = () =>
    run("enrich", () => api.enrich(id), (r) =>
      `Read ${r.preview.title || a.website}: ${r.updated_fields.length ? `filled in ${r.updated_fields.join(" and ")}, ` : ""}saved the page to the knowledge base`
    ).then((r) => r && acc.reload());

  const analyze = () =>
    run("analyze", () => api.analyze(id), (r) => `Scored ${r.intent_score}/100 · ${STAGE_LABEL[r.stage]} (${r.engine === "llm" ? "AI" : r.engine === "mixed" ? "AI + rules" : "rules"})`).then(acc.reload);

  if (!a) {
    return (
      <div className="page">
        <ErrorBanner error={acc.error} onRetry={acc.reload} />
        {acc.error?.status === 404 ? (
          <div className="card"><EmptyState title="Account not found" action={<Link className="btn" href="/accounts">Back to accounts</Link>} /></div>
        ) : acc.loading && <div className="stack"><Skeleton height={40} width="40%" /><Skeleton height={220} /></div>}
      </div>
    );
  }

  const openDraft = (contactId) => setComposer({ contactId });
  const ACTION_HANDLERS = {
    analyze, reanalyze: analyze,
    add_signals: () => setTab("signals"),
    add_contact: () => setTab("contacts"),
    draft_email: () => openDraft(undefined),
    follow_up: () => setTab("emails"),
    respond: () => setTab("emails"),
    meeting: () => setTab("emails"),
    fix_contact: () => setTab("contacts"),
    review: () => setTab("emails"),
    send: () => setTab("emails"),
    nurture: () => setTab("signals"),
  };
  const na = a.next_action;

  const tabs = [
    ["signals", "Signals", a.signal_count],
    ["contacts", "Contacts", a.contact_count],
    ["knowledge", "Knowledge base", a.knowledge_count],
    ["emails", "Outreach", a.email_count],
    ["history", "Score history", null],
  ];

  return (
    <div className="page">
      <Link href="/accounts" className="small row" style={{ marginBottom: 12, width: "fit-content" }}><IconArrowLeft width={14} height={14} /> Accounts</Link>
      <div className="page-head">
        <div>
          <div className="row wrap" style={{ gap: 10 }}>
            <h1>{a.name}</h1>
            <StageBadge stage={a.stage} />
          </div>
          <p>
            {[a.industry, a.size && `${a.size} employees`, a.location].filter(Boolean).join(" · ") || "No firmographics yet"}
            {a.website && <> · <a href={/^https?:\/\//.test(a.website) ? a.website : `https://${a.website}`} target="_blank" rel="noopener noreferrer">{a.website}</a></>}
            {a.owner_name && <> · Owner: <strong>{a.owner_name}</strong></>}
          </p>
        </div>
        <div className="actions">
          <Button icon={IconEdit} onClick={() => setEditing(true)}>Edit</Button>
          {a.website && (
            <Button icon={IconGlobe} busy={busy === "enrich"} onClick={enrichFromWebsite} title="Read the website: fill in empty details and add the page to the knowledge base">
              Read website
            </Button>
          )}
          <Button className="btn-danger" icon={IconTrash} onClick={() => setConfirmDelete(true)}>Delete</Button>
          <Button icon={IconMail} onClick={() => openDraft(undefined)}>Draft email</Button>
          <Button variant="primary" icon={IconSparkle} busy={busy === "analyze"} onClick={analyze}>
            {busy === "analyze" ? "Analyzing…" : analysis ? "Re-run AI analysis" : "Run AI analysis"}
          </Button>
        </div>
      </div>

      <ErrorBanner error={acc.error} onRetry={acc.reload} />

      {na && na.code !== "nurture" && (
        <div className="card card-pad row-between wrap" style={{ marginBottom: 16, borderLeft: "3px solid var(--accent)" }}>
          <div className="row">
            <div className="icon-chip"><IconBolt /></div>
            <div>
              <div className="row"><strong>Next best action: {na.label}</strong><PriorityTag priority={na.priority} /></div>
              <div className="small muted">{na.detail}</div>
            </div>
          </div>
          <Button size="sm" variant="primary" busy={busy === "analyze" && (na.code === "analyze" || na.code === "reanalyze")} onClick={ACTION_HANDLERS[na.code]}>
            {na.label}
          </Button>
        </div>
      )}

      <div className={`grid grid-1-2 ${acc.loading ? "loading-frame" : ""}`} style={{ marginBottom: 22 }}>
        <section className="card card-pad">
          <div className="row" style={{ gap: 18, alignItems: "center" }}>
            <ScoreRing score={a.intent_score} />
            <div className="stack" style={{ gap: 8, flex: 1, minWidth: 0 }}>
              {analysis ? (
                <>
                  <div className="row wrap"><EngineBadge engine={analysis.engine} model={analysis.model} /><span className="small subtle">{timeAgo(analysis.created_at)}</span></div>
                  <dl className="kv" style={{ gridTemplateColumns: "90px 1fr" }}>
                    <dt>Rules score</dt><dd className="tabular">{analysis.rule_score}</dd>
                    <dt>AI score</dt><dd className="tabular">{analysis.llm_score ?? "— (offline)"}</dd>
                    <dt>ICP fit</dt><dd className="tabular">{Math.round(analysis.icp_fit_score * 100)}%</dd>
                  </dl>
                </>
              ) : (
                <p className="muted small">No score yet. Add signals and run the AI analysis.</p>
              )}
            </div>
          </div>
          {analysis && (
            <>
              <div className="divider" />
              <h3 style={{ marginBottom: 4 }}>Why this score</h3>
              <p className="muted">{analysis.reason}</p>
              <p className="small subtle" style={{ marginTop: 8 }}>
                {analysis.context_chunks_used} knowledge passage(s) used · {(analysis.duration_ms / 1000).toFixed(1)}s ·{" "}
                <Link href="/scoring">How scoring works</Link>
              </p>
            </>
          )}
        </section>

        <section className="card card-pad">
          <h2 style={{ marginBottom: 8 }}>Research brief</h2>
          {analysis ? (
            <div className="stack" style={{ gap: 14 }}>
              <p>{analysis.company_overview}</p>
              <div className="grid grid-2" style={{ gap: 14 }}>
                <div>
                  <h3 style={{ marginBottom: 8 }}>Key pain points</h3>
                  <ul className="pill-list">{analysis.key_pain_points.map((p, i) => <li key={i}><IconTarget />{p}</li>)}</ul>
                </div>
                <div>
                  <h3 style={{ marginBottom: 8 }}>Who to contact</h3>
                  <ul className="pill-list">
                    {analysis.decision_makers.map((d, i) => (
                      <li key={i} style={{ justifyContent: "space-between" }}>
                        <span>{d.title}</span>
                        <span className="badge">{PERSONA_LABEL[d.persona] || d.persona}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          ) : (
            <>
              {a.description && <p style={{ marginBottom: 12 }}>{a.description}</p>}
              <Banner kind="info">The Research Agent will summarise the company, extract pain points and suggest who to contact.</Banner>
            </>
          )}
        </section>
      </div>

      <div className="tabs" role="tablist">
        {tabs.map(([key, label, count]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} className={tab === key ? "on" : ""} onClick={() => setTab(key)}>
            {label}{count !== null && <span className="count">{count}</span>}
          </button>
        ))}
      </div>

      {tab === "signals" && <SignalsTab account={a} onChange={acc.reload} />}
      {tab === "contacts" && <ContactsTab account={a} onChange={acc.reload} onDraft={openDraft} />}
      {tab === "knowledge" && <KnowledgeTab account={a} onChange={acc.reload} />}
      {tab === "emails" && <EmailsTab account={a} emails={emails} onDraft={openDraft} onChange={acc.reload} />}
      {tab === "history" && <HistoryTab account={a} />}

      {editing && (
        <AccountForm
          title="Edit account" submitLabel="Save changes" initial={a} onClose={() => setEditing(false)}
          onSubmit={async (payload) => {
            const body = Object.fromEntries(Object.entries(payload).map(([k, v]) => [k, v || null]));
            body.name = payload.name;
            const r = await run("edit", () => api.updateAccount(id, body), "Account updated");
            if (r) acc.reload();
            return Boolean(r);
          }}
        />
      )}
      {confirmDelete && (
        <Modal title={`Delete ${a.name}?`} onClose={() => setConfirmDelete(false)}
          footer={<>
            <Button onClick={() => setConfirmDelete(false)}>Cancel</Button>
            <Button variant="primary" style={{ background: "var(--critical)", borderColor: "var(--critical)" }} busy={busy === "delete"}
              onClick={() => run("delete", () => api.deleteAccount(id), `Deleted ${a.name}`).then((r) => r !== undefined && router.push("/accounts"))}>
              Delete account
            </Button>
          </>}>
          <p>This permanently removes the account with its {a.contact_count} contact(s), {a.signal_count} signal(s), analyses, knowledge base and {a.email_count} email(s).</p>
        </Modal>
      )}
      {composer && (
        <EmailComposer
          account={a} defaultContactId={composer.contactId} onClose={() => setComposer(null)}
          onCreated={() => { emails.reload(); acc.reload(); setTab("emails"); }}
        />
      )}
    </div>
  );
}
