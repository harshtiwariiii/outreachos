"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { STAGE_LABEL, STAGES, timeAgo } from "@/lib/format";
import { useMe } from "@/lib/user";
import AccountForm from "@/components/AccountForm";
import {
  IconBuilding, IconDownload, IconPlus, IconRadar, IconRefresh, IconSearch, IconSparkle, IconUpload,
} from "@/components/Icons";
import {
  Banner, Button, EmptyState, ErrorBanner, Field, Modal, PriorityTag, ScoreBadge, Skeleton, StageBadge,
  useAction, useLoad, useToast,
} from "@/components/ui";

const CSV_TEMPLATE = `name,industry,size,website,location,description
Globex Corporation,B2B SaaS,200-500,globex.example,Chicago US,Workflow automation for finance teams
Initech,Software,50-200,initech.example,Austin US,Developer tooling`;

function ImportModal({ onClose, onDone }) {
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const { busy, run } = useAction();
  const fileRef = useRef(null);

  const readFile = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setText(String(reader.result || ""));
    reader.readAsText(file);
  };
  const submit = async () => {
    const r = await run("import", () => api.importCsv(text));
    if (r) {
      setResult(r);
      onDone(r);
    }
  };

  return (
    <Modal
      wide
      title="Import accounts from CSV"
      onClose={onClose}
      footer={
        result ? <Button variant="primary" onClick={onClose}>Done</Button> : (
          <>
            <Button onClick={onClose}>Cancel</Button>
            <Button variant="primary" icon={IconUpload} busy={busy === "import"} disabled={!text.trim()} onClick={submit}>Import</Button>
          </>
        )
      }
    >
      {result ? (
        <div className="stack">
          <Banner kind="info">
            Created <strong>{result.created}</strong> account(s), skipped <strong>{result.skipped}</strong> duplicate(s).
          </Banner>
          {result.errors.length > 0 && (
            <div>
              <h3 style={{ marginBottom: 6 }}>Rows that need attention</h3>
              <ul className="small muted">{result.errors.map((e) => <li key={e}>{e}</li>)}</ul>
            </div>
          )}
        </div>
      ) : (
        <div className="stack">
          <p className="muted">
            Upload a CSV exported from your CRM or a spreadsheet. A <code>name</code> column is required;{" "}
            <code>industry</code>, <code>size</code>, <code>website</code>, <code>location</code> and{" "}
            <code>description</code> are optional. Existing names are skipped.
          </p>
          <div className="row wrap">
            <input ref={fileRef} type="file" accept=".csv,text/csv" onChange={readFile} className="sr-only" id="csv-file" />
            <Button icon={IconUpload} onClick={() => fileRef.current?.click()}>Choose file</Button>
            <Button variant="ghost" onClick={() => setText(CSV_TEMPLATE)}>Use sample rows</Button>
          </div>
          <Field label="CSV content">
            <textarea className="textarea" rows={8} value={text} onChange={(e) => setText(e.target.value)} placeholder={CSV_TEMPLATE} style={{ fontFamily: "ui-monospace, Consolas, monospace", fontSize: 12 }} />
          </Field>
        </div>
      )}
    </Modal>
  );
}

function AccountsInner() {
  const router = useRouter();
  const params = useSearchParams();
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [stage, setStage] = useState(params.get("stage") || "");
  const [sort, setSort] = useState("intent");
  const [owner, setOwner] = useState("");
  const me = useMe();
  const [showNew, setShowNew] = useState(params.get("new") === "1");
  const [showImport, setShowImport] = useState(false);
  const { busy, run } = useAction();

  useEffect(() => {
    const t = setTimeout(() => setQuery(search.trim()), 250);
    return () => clearTimeout(t);
  }, [search]);

  const { data, error, loading, reload } = useLoad(() => api.accounts({ search: query, stage, sort, owner }), [query, stage, sort, owner]);

  const create = async (payload) => {
    const acc = await run("create", () => api.createAccount(payload), `Created ${payload.name}`);
    if (!acc) return false;
    router.push(`/accounts/${acc.id}`);
    return true;
  };
  const analyzeAll = () =>
    run("analyze", () => api.analyzeAll({}), (r) => `Analyzed ${r.analyzed} account(s)`).then(reload);
  const seed = () => run("seed", () => api.seed(), (r) => `Loaded ${r.created} demo accounts`).then(reload);
  const findSignals = () =>
    run("signals", () => api.refreshAllSignals({ owner }), (r) =>
      r.added ? `Found ${r.added} new signal(s) — run “Analyze all” to update scores` : "No new signals found"
    ).then(reload);

  const filtered = query || stage || owner;
  const showOwner = (data || []).some((a) => a.owner_name);
  const accounts = data || [];

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Accounts</h1>
          <p>Every target company, ranked by live buying intent.</p>
        </div>
        <div className="actions">
          <Button icon={IconUpload} onClick={() => setShowImport(true)}>Import CSV</Button>
          <Button icon={IconDownload} busy={busy === "export"} onClick={() => run("export", api.downloadExport, "Export downloaded")}>Export</Button>
          <Button icon={IconRadar} busy={busy === "signals"} onClick={findSignals} disabled={!accounts.length}>Find new signals</Button>
          <Button icon={IconRefresh} busy={busy === "analyze"} onClick={analyzeAll} disabled={!accounts.length}>Analyze all</Button>
          <Button variant="primary" icon={IconPlus} onClick={() => setShowNew(true)}>New account</Button>
        </div>
      </div>

      <div className="row wrap" style={{ marginBottom: 14, justifyContent: "space-between" }}>
        <div className="row wrap">
          <div className="search">
            <IconSearch />
            <input className="input" placeholder="Search name or industry…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search accounts" />
          </div>
          <div className="segmented" role="group" aria-label="Filter by stage">
            <button type="button" className={!stage ? "on" : ""} onClick={() => setStage("")}>All</button>
            {STAGES.map((s) => (
              <button type="button" key={s} className={stage === s ? "on" : ""} onClick={() => setStage(s)}>{STAGE_LABEL[s]}</button>
            ))}
          </div>
          {me && (
            <div className="segmented" role="group" aria-label="Filter by owner">
              <button type="button" className={!owner ? "on" : ""} onClick={() => setOwner("")}>Everyone</button>
              {me.id !== null && <button type="button" className={owner === "me" ? "on" : ""} onClick={() => setOwner("me")}>Mine</button>}
              <button type="button" className={owner === "unassigned" ? "on" : ""} onClick={() => setOwner("unassigned")}>Unassigned</button>
            </div>
          )}
        </div>
        <label className="row small muted">
          Sort
          <select className="select" style={{ width: 150 }} value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="intent">Highest intent</option>
            <option value="recent">Recently added</option>
            <option value="name">Name A–Z</option>
          </select>
        </label>
      </div>

      <ErrorBanner error={error} onRetry={reload} />

      <div className={`card ${loading && data ? "loading-frame" : ""}`}>
        {!data && loading ? (
          <div className="card-pad stack">{[1, 2, 3, 4].map((i) => <Skeleton key={i} height={36} />)}</div>
        ) : accounts.length === 0 ? (
          filtered ? (
            <EmptyState icon={IconSearch} title="No matching accounts">Try a different search, stage or owner filter.</EmptyState>
          ) : (
            <EmptyState
              icon={IconBuilding}
              title="No accounts yet"
              action={
                <div className="actions" style={{ justifyContent: "center" }}>
                  <Button variant="primary" icon={IconPlus} onClick={() => setShowNew(true)}>New account</Button>
                  <Button icon={IconSparkle} busy={busy === "seed"} onClick={seed}>Load demo data</Button>
                </div>
              }
            >
              Add a target company, import a CSV from your CRM, or load demo data.
            </EmptyState>
          )
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Account</th>
                  <th>Intent</th>
                  <th>Stage</th>
                  <th className="num">Signals</th>
                  <th className="num">Contacts</th>
                  <th>Next action</th>
                  {showOwner && <th>Owner</th>}
                  <th>Last scored</th>
                </tr>
              </thead>
              <tbody>
                {accounts.map((a) => (
                  <tr key={a.id} className="clickable" onClick={() => router.push(`/accounts/${a.id}`)}>
                    <td>
                      <div className="cell-title">{a.name}</div>
                      <div className="cell-sub">{[a.industry, a.size && `${a.size} emp.`, a.location].filter(Boolean).join(" · ") || "—"}</div>
                    </td>
                    <td><ScoreBadge score={a.intent_score} /></td>
                    <td><StageBadge stage={a.stage} /></td>
                    <td className="num">{a.signal_count}</td>
                    <td className="num">{a.contact_count}</td>
                    <td>
                      {a.next_action && (
                        <div className="row">
                          <PriorityTag priority={a.next_action.priority} />
                          <span className="small">{a.next_action.label}</span>
                        </div>
                      )}
                    </td>
                    {showOwner && <td className="small nowrap">{a.owner_name || <span className="subtle">—</span>}</td>}
                    <td className="small subtle nowrap">{a.last_analyzed_at ? timeAgo(a.last_analyzed_at) : "Never"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {accounts.length > 0 && <p className="small subtle mt-16">{accounts.length} account(s)</p>}

      {showNew && <AccountForm onSubmit={create} onClose={() => setShowNew(false)} />}
      {showImport && (
        <ImportModal
          onClose={() => setShowImport(false)}
          onDone={(r) => { if (r.created) toast(`Imported ${r.created} account(s)`); reload(); }}
        />
      )}
    </div>
  );
}

export default function AccountsPage() {
  return (
    <Suspense fallback={<div className="page"><Skeleton height={300} /></div>}>
      <AccountsInner />
    </Suspense>
  );
}
