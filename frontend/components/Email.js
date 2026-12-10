"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { EMAIL_STATUS_LABEL, OUTCOMES, timeAgo } from "@/lib/format";
import { useSystemStatus } from "@/lib/system";
import {
  IconCalendar, IconCheck, IconCopy, IconEdit, IconMail, IconReply, IconSend, IconSparkle, IconTrash,
} from "./Icons";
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
const OUTCOME_ACTIONS = [
  ["replied", "Got a reply", IconReply, "Marked as replied"],
  ["meeting_booked", "Meeting booked", IconCalendar, "Meeting booked – nice work"],
  ["no_reply", "No reply", null, "Marked as no reply"],
  ["bounced", "Bounced", null, "Marked as bounced"],
];

function when(email) {
  if (email.outcome_at && OUTCOMES.includes(email.status)) {
    return `${EMAIL_STATUS_LABEL[email.status].toLowerCase()} ${timeAgo(email.outcome_at)}`;
  }
  return email.sent_at ? `sent ${timeAgo(email.sent_at)}` : `drafted ${timeAgo(email.created_at)}`;
}

export function EmailCard({ email, onChange, onDelete, onCreated, showAccount = true }) {
  const [editing, setEditing] = useState(false);
  const [confirmSent, setConfirmSent] = useState(false);
  const [subject, setSubject] = useState(email.subject);
  const [body, setBody] = useState(email.body);
  const { busy, run } = useAction();
  const toast = useToast();
  const system = useSystemStatus();
  const canSmtp = Boolean(system?.email?.smtp && email.contact_email);

  useEffect(() => { setSubject(email.subject); setBody(email.body); }, [email.subject, email.body]);

  const apply = (e) => { if (e) { onChange?.(e); setEditing(false); setConfirmSent(false); } return e; };
  const update = (key, data, msg) => run(key, () => api.updateEmail(email.id, data), msg).then(apply);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(`Subject: ${email.subject}\n\n${email.body}`);
      toast("Copied to clipboard");
    } catch {
      toast("Clipboard not available", "error");
    }
  };
  const followUp = () =>
    run("follow", () => api.followUp(email.id, email.tone), (e) => (e.engine === "llm" ? "AI follow-up drafted" : "Follow-up drafted from template"))
      .then((e) => e && onCreated?.(e));
  const mailto = `mailto:${encodeURIComponent(email.contact_email || "")}?subject=${encodeURIComponent(email.subject)}&body=${encodeURIComponent(email.body)}`;
  const sent = Boolean(email.sent_at);

  return (
    <article className="card email-card">
      <div className="row-between wrap">
        <div className="email-meta">
          <EmailStatusBadge status={email.status} />
          <EngineBadge engine={email.engine} />
          {email.step > 1 && <span className="badge">Follow-up #{email.step - 1}</span>}
          {showAccount && <Link href={`/accounts/${email.account_id}`} style={{ fontWeight: 600 }}>{email.account_name}</Link>}
          <span>
            To {email.contact_name ? `${email.contact_name}${email.contact_title ? `, ${email.contact_title}` : ""}` : "no contact selected"}
          </span>
          <span>· {email.tone}</span>
          <span>· {when(email)}</span>
          {email.score_at_send !== null && email.score_at_send !== undefined && (
            <span title="Intent score when the email was sent">· score {email.score_at_send} at send</span>
          )}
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

      {confirmSent && (
        <Banner kind="info">
          <div className="row-between wrap">
            <span>Did you send it from your mail app? It is only marked as sent when you confirm.</span>
            <span className="row">
              <Button size="sm" variant="primary" icon={IconCheck} busy={busy === "sent"} onClick={() => update("sent", { status: "sent" }, "Marked as sent")}>Yes, mark as sent</Button>
              <Button size="sm" onClick={() => setConfirmSent(false)}>Not yet</Button>
            </span>
          </div>
        </Banner>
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
                {canSmtp && (
                  <Button size="sm" variant="primary" icon={IconSend} busy={busy === "smtp"}
                    onClick={() => run("smtp", () => api.sendEmail(email.id), `Sent to ${email.contact_email}`).then(apply)}>
                    Send now
                  </Button>
                )}
                <a className={`btn btn-sm ${canSmtp ? "" : "btn-primary"}`} href={mailto} onClick={() => setConfirmSent(true)}>
                  <IconMail /> Open in mail app
                </a>
                {!confirmSent && (
                  <Button size="sm" variant="ghost" icon={IconSend} busy={busy === "sent"} onClick={() => update("sent", { status: "sent" }, "Marked as sent")}>I sent it another way</Button>
                )}
              </>
            )}
            {email.status === "sent" && OUTCOME_ACTIONS.map(([status, label, Icon, msg]) => (
              <Button key={status} size="sm" variant={status === "replied" ? "primary" : undefined} icon={Icon || undefined}
                busy={busy === status} onClick={() => update(status, { status }, msg)}>{label}</Button>
            ))}
            {email.status === "replied" && (
              <Button size="sm" variant="primary" icon={IconCalendar} busy={busy === "meeting_booked"}
                onClick={() => update("meeting_booked", { status: "meeting_booked" }, "Meeting booked – nice work")}>Meeting booked</Button>
            )}
            {(email.status === "sent" || email.status === "no_reply") && (
              <Button size="sm" icon={IconSparkle} busy={busy === "follow"} onClick={followUp}>Draft follow-up</Button>
            )}
            {!sent && <Button size="sm" icon={IconEdit} onClick={() => setEditing(true)}>Edit</Button>}
            <Button size="sm" variant="ghost" icon={IconCopy} onClick={copy}>Copy</Button>
            {OUTCOMES.includes(email.status) && (
              <Button size="sm" variant="ghost" busy={busy === "undo"} onClick={() => update("undo", { status: "sent" }, "Outcome cleared")}>Undo outcome</Button>
            )}
            {(email.status === "approved" || email.status === "sent") && (
              <Button size="sm" variant="ghost" busy={busy === "revert"} onClick={() => update("revert", { status: "draft" }, "Moved back to drafts")}>Move to drafts</Button>
            )}
          </>
        )}
      </div>
    </article>
  );
}
