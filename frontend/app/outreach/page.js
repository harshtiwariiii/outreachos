"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { EmailCard, EmailComposer } from "@/components/Email";
import { IconMail, IconSparkle } from "@/components/Icons";
import { Button, EmptyState, ErrorBanner, Skeleton, useLoad } from "@/components/ui";

const FILTERS = [
  ["", "All"],
  ["draft", "Drafts"],
  ["approved", "Approved"],
  ["sent", "Sent"],
];

export default function OutreachPage() {
  const [status, setStatus] = useState("");
  const [composing, setComposing] = useState(false);
  const emails = useLoad(() => api.emails(), []);
  const accounts = useLoad(() => api.accounts({ sort: "intent" }), []);

  const all = emails.data || [];
  const counts = Object.fromEntries(FILTERS.map(([k]) => [k, k ? all.filter((e) => e.status === k).length : all.length]));
  const shown = status ? all.filter((e) => e.status === status) : all;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Outreach</h1>
          <p>AI-drafted emails move from draft → approved → sent. Nothing leaves without human review.</p>
        </div>
        <Button variant="primary" icon={IconSparkle} onClick={() => setComposing(true)}>Draft new email</Button>
      </div>

      <div className="tabs" role="tablist">
        {FILTERS.map(([k, label]) => (
          <button key={k || "all"} type="button" role="tab" aria-selected={status === k} className={status === k ? "on" : ""} onClick={() => setStatus(k)}>
            {label}<span className="count">{counts[k]}</span>
          </button>
        ))}
      </div>

      <ErrorBanner error={emails.error} onRetry={emails.reload} />

      {!emails.data ? (
        <div className="stack">{[1, 2].map((i) => <Skeleton key={i} height={180} />)}</div>
      ) : shown.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={IconMail}
            title={status ? `No ${FILTERS.find(([k]) => k === status)[1].toLowerCase()} emails` : "No emails yet"}
            action={<Button variant="primary" icon={IconSparkle} onClick={() => setComposing(true)}>Draft new email</Button>}
          >
            Pick an account and the Outreach Agent writes a short, specific email grounded in its research.
          </EmptyState>
        </div>
      ) : (
        <div className="stack">
          {shown.map((e) => (
            <EmailCard
              key={e.id}
              email={e}
              onChange={(u) => emails.setData(all.map((x) => (x.id === u.id ? u : x)))}
              onDelete={(d) => emails.setData(all.filter((x) => x.id !== d.id))}
            />
          ))}
        </div>
      )}

      {composing && (
        <EmailComposer
          accounts={accounts.data || []}
          onClose={() => setComposing(false)}
          onCreated={(e) => { emails.setData([e, ...all]); setStatus(""); }}
        />
      )}
    </div>
  );
}
