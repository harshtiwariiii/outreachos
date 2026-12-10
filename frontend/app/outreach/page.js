"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useSystemStatus } from "@/lib/system";
import { EmailCard, EmailComposer } from "@/components/Email";
import { IconMail, IconRefresh, IconSparkle } from "@/components/Icons";
import { Button, EmptyState, ErrorBanner, Skeleton, useAction, useLoad } from "@/components/ui";

// [key, label, statuses shown]
const FILTERS = [
  ["", "All", null],
  ["draft", "Drafts", ["draft"]],
  ["approved", "Approved", ["approved"]],
  ["sent", "Awaiting reply", ["sent"]],
  ["replied", "Replied", ["replied", "meeting_booked"]],
  ["closed", "No reply / bounced", ["no_reply", "bounced"]],
];

export default function OutreachPage() {
  const [filter, setFilter] = useState("");
  const [composing, setComposing] = useState(false);
  const emails = useLoad(() => api.emails(), []);
  const accounts = useLoad(() => api.accounts({ sort: "intent" }), []);
  const system = useSystemStatus();
  const { busy, run } = useAction();

  const all = emails.data || [];
  const matches = (statuses) => (e) => !statuses || statuses.includes(e.status);
  const counts = Object.fromEntries(FILTERS.map(([k, , st]) => [k, all.filter(matches(st)).length]));
  const active = FILTERS.find(([k]) => k === filter);
  const shown = all.filter(matches(active[2]));

  const checkReplies = () =>
    run("replies", () => api.checkReplies(), (r) =>
      r.replied || r.bounced
        ? `Found ${r.replied} repl${r.replied === 1 ? "y" : "ies"} and ${r.bounced} bounce(s)`
        : `No new replies (${r.checked} message(s) checked)`
    ).then((r) => r && emails.reload());

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Outreach</h1>
          <p>AI-drafted emails move from draft → approved → sent → reply. Nothing leaves without human review.</p>
        </div>
        <div className="actions">
          {system?.email?.imap && (
            <Button icon={IconRefresh} busy={busy === "replies"} onClick={checkReplies}>Check for replies</Button>
          )}
          <Button variant="primary" icon={IconSparkle} onClick={() => setComposing(true)}>Draft new email</Button>
        </div>
      </div>

      <div className="tabs" role="tablist">
        {FILTERS.map(([k, label]) => (
          <button key={k || "all"} type="button" role="tab" aria-selected={filter === k} className={filter === k ? "on" : ""} onClick={() => setFilter(k)}>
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
            title={filter ? `No emails in “${active[1]}”` : "No emails yet"}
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
              onChange={() => emails.reload()}
              onCreated={(created) => { emails.setData([created, ...all]); setFilter(""); }}
              onDelete={(d) => emails.setData(all.filter((x) => x.id !== d.id))}
            />
          ))}
        </div>
      )}

      {composing && (
        <EmailComposer
          accounts={accounts.data || []}
          onClose={() => setComposing(false)}
          onCreated={(e) => { emails.setData([e, ...all]); setFilter(""); }}
        />
      )}
    </div>
  );
}
