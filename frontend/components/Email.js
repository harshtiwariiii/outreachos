"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { IconCheck, IconCopy, IconEdit, IconMail, IconSend, IconSparkle, IconTrash } from "./Icons";
import { Banner, Button, EmailStatusBadge, EngineBadge, Field, Modal, useAction, useToast } from "./ui";

const TONES = [
  ["professional", "Professional"],
  ["friendly", "Friendly"],
  ["direct", "Direct"],
];

/* ------------------------------------------------------------------ composer */
// Generates a draft with the Outreach Agent. If `account` is given the account
// picker is hidden.
export function EmailComposer({ account, accounts, defaultContactId, onClose, onCreated }) {
  const [accountId, setAccountId] = useState(account?.id || "");
  const [contacts, setContacts] = useState(account?.contacts || []);
  const [contactId, setContactId] = useState(defaultContactId ?? account?.contacts?.[0]?.id ?? "");
  const [tone, setTone] = useState("professional");
  const [focus, setFocus] = useState("");
  const [needsAnalysis, setNeedsAnalysis] = useState(account ? !account.latest_analysis : false);
  const { busy, run } = useAction();

  useEffect(() => {
    if (account || !accountId) return;
    api.account(accountId).then((a) => {
      setContacts(a.contacts);
      setContactId(a.contacts[0]?.id ?? "");
      setNeedsAnalysis(!a.latest_analysis);
    }).catch(() => setContacts([]));
  }, [account, accountId]);

  const generate = async () => {
    const email = await run(
      "gen",
      () => api.generateEmail({
        account_id: Number(accountId),
        contact_id: contactId === "" ? null : Number(contactId),
        tone,
        focus: focus.trim() || null,
      }),
      (e) => (e.engine === "llm" ? "AI draft ready for review" : "Draft created from template (AI offline)")
    );
    if (email) {
      onCreated?.(email);
      onClose();
    }
  };

  return (
    <Modal
      title="Draft outreach email"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" icon={IconSparkle} busy={busy === "gen"} disabled={!accountId} onClick={generate}>
            {busy === "gen" ? "Writing…" : "Generate draft"}
          </Button>
        </>
      }
    >
      <div className="stack">
        {!account && (
          <Field label="Account">
            <select className="select" value={accountId} onChange={(e) => setAccountId(e.target.value)}>
              <option value="">Choose an account…</option>
              {(accounts || []).map((a) => <option key={a.id} value={a.id}>{a.name}{a.intent_score != null ? ` · intent ${a.intent_score}` : ""}</option>)}
            </select>
          </Field>
        )}
        {needsAnalysis && accountId && (
          <Banner>This account hasn’t been analyzed yet. The email will be more specific after running the AI analysis.</Banner>
        )}
        <div className="form-grid">
          <Field label="Recipient">
            <select className="select" value={contactId} onChange={(e) => setContactId(e.target.value)} disabled={!accountId}>
              <option value="">No specific contact</option>
              {contacts.map((c) => <option key={c.id} value={c.id}>{c.name}{c.title ? ` — ${c.title}` : ""}</option>)}
            </select>
          </Field>
          <Field label="Tone">
            <div className="segmented" role="group">
              {TONES.map(([v, l]) => (
                <button type="button" key={v} className={tone === v ? "on" : ""} onClick={() => setTone(v)}>{l}</button>
              ))}
            </div>
          </Field>
        </div>
        <Field label="Extra instructions (optional)">
          <textarea className="textarea" rows={3} maxLength={500} value={focus} onChange={(e) => setFocus(e.target.value)} placeholder="e.g. Mention their expansion into Germany, keep it under 80 words" />
        </Field>
        <p className="small subtle">
          The Outreach Agent grounds the email in the latest analysis, the strongest buyer signal and the recipient’s role.
          It never sends anything — every draft waits for your approval.
        </p>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------------ card */
export function EmailCard({ email, onChange, onDelete, showAccount = true }) {
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState(email.subject);
  const [body, setBody] = useState(email.body);
  const { busy, run } = useAction();
  const toast = useToast();

  useEffect(() => { setSubject(email.subject); setBody(email.body); }, [email.subject, email.body]);

  const update = (key, data, msg) =>
    run(key, () => api.updateEmail(email.id, data), msg).then((e) => { if (e) { onChange?.(e); setEditing(false); } });

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(`Subject: ${email.subject}\n\n${email.body}`);
      toast("Copied to clipboard");
    } catch {
      toast("Clipboard not available", "error");
    }
  };
  const mailto = `mailto:${encodeURIComponent(email.contact_email || "")}?subject=${encodeURIComponent(email.subject)}&body=${encodeURIComponent(email.body)}`;

  return (
    <article className="card email-card">
      <div className="row-between wrap">
        <div className="email-meta">
          <EmailStatusBadge status={email.status} />
          <EngineBadge engine={email.engine} />
          {showAccount && <Link href={`/accounts/${email.account_id}`} style={{ fontWeight: 600 }}>{email.account_name}</Link>}
          <span>
            To {email.contact_name ? `${email.contact_name}${email.contact_title ? `, ${email.contact_title}` : ""}` : "no contact selected"}
          </span>
          <span>· {email.tone}</span>
          <span>· {email.sent_at ? `sent ${timeAgo(email.sent_at)}` : `drafted ${timeAgo(email.created_at)}`}</span>
        </div>
        <Button size="sm" variant="ghost" className="btn-danger" icon={IconTrash} aria-label="Delete email"
          busy={busy === "del"}
          onClick={() => run("del", () => api.deleteEmail(email.id), "Email deleted").then((r) => r !== undefined && onDelete?.(email))}
        />
      </div>

      {editing ? (
        <div className="stack" style={{ gap: 10 }}>
          <input className="input" value={subject} onChange={(e) => setSubject(e.target.value)} maxLength={300} aria-label="Subject" />
          <textarea className="textarea" rows={9} value={body} onChange={(e) => setBody(e.target.value)} aria-label="Body" />
        </div>
      ) : (
        <>
          <div className="email-subject">{email.subject}</div>
          <div className="email-body">{email.body}</div>
        </>
      )}

      <div className="row wrap">
        {editing ? (
          <>
            <Button size="sm" variant="primary" icon={IconCheck} busy={busy === "save"} disabled={!subject.trim() || !body.trim()}
              onClick={() => update("save", { subject: subject.trim(), body: body.trim() }, "Changes saved")}>Save</Button>
            <Button size="sm" onClick={() => { setEditing(false); setSubject(email.subject); setBody(email.body); }}>Cancel</Button>
          </>
        ) : (
          <>
            {email.status === "draft" && (
              <Button size="sm" variant="primary" icon={IconCheck} busy={busy === "approve"} onClick={() => update("approve", { status: "approved" }, "Approved")}>Approve</Button>
            )}
            {email.status === "approved" && (
              <>
                <a className="btn btn-sm btn-primary" href={mailto} onClick={() => update("sent", { status: "sent" }, "Opened in your mail app and marked as sent")}>
                  <IconMail /> Open in mail app
                </a>
                <Button size="sm" icon={IconSend} busy={busy === "sent"} onClick={() => update("sent", { status: "sent" }, "Marked as sent")}>Mark sent</Button>
              </>
            )}
            {email.status !== "sent" && <Button size="sm" icon={IconEdit} onClick={() => setEditing(true)}>Edit</Button>}
            <Button size="sm" variant="ghost" icon={IconCopy} onClick={copy}>Copy</Button>
            {email.status !== "draft" && (
              <Button size="sm" variant="ghost" busy={busy === "revert"} onClick={() => update("revert", { status: "draft" }, "Moved back to drafts")}>Move to drafts</Button>
            )}
          </>
        )}
      </div>
    </article>
  );
}
