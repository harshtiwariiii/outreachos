"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { isAdmin, useMe } from "@/lib/user";
import { IconGlobe } from "./Icons";
import { Banner, Button, Field, Modal } from "./ui";

const EMPTY = { name: "", industry: "", website: "", size: "", location: "", description: "", job_board: "" };
const SIZES = ["1-10", "10-50", "50-200", "200-500", "500-1000", "1000-5000", "5000+"];

export default function AccountForm({ initial, title = "New account", submitLabel = "Create account", onSubmit, onClose }) {
  const [form, setForm] = useState({ ...EMPTY, ...Object.fromEntries(Object.entries(initial || {}).map(([k, v]) => [k, v ?? ""])) });
  const [ownerId, setOwnerId] = useState(initial?.owner_id ?? "");
  const [users, setUsers] = useState([]);
  const [busy, setBusy] = useState(false);
  const [filling, setFilling] = useState(false);
  const [fillNote, setFillNote] = useState(null);
  const me = useMe();
  const admin = isAdmin(me);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  useEffect(() => {
    if (admin) api.users().then((u) => setUsers(u.filter((x) => x.active))).catch(() => setUsers([]));
  }, [admin]);

  // Read the company website and fill in the empty fields.
  const fill = async () => {
    setFilling(true);
    setFillNote(null);
    try {
      const p = await api.enrichPreview(form.website.trim());
      setForm((f) => ({
        ...f,
        name: f.name || p.name || "",
        industry: f.industry || p.industry || "",
        description: f.description || p.description || "",
      }));
      setFillNote({ kind: "info", text: `Filled from ${p.title || p.website}${p.engine === "llm" ? " with AI" : ""}. Check the details before saving.` });
    } catch (e) {
      setFillNote({ kind: "error", text: e.message });
    } finally {
      setFilling(false);
    }
  };

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    const payload = Object.fromEntries(Object.keys(EMPTY).map((k) => [k, form[k].trim()]));
    if (admin && users.length) payload.owner_id = ownerId === "" ? null : Number(ownerId);
    const ok = await onSubmit(payload);
    setBusy(false);
    if (ok !== false) onClose();
  };

  return (
    <Modal
      title={title}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={busy} type="submit" form="account-form" disabled={!form.name.trim()}>{submitLabel}</Button>
        </>
      }
    >
      <form id="account-form" onSubmit={submit} className="form-grid">
        <Field label="Website" className="full">
          <div className="row">
            <input className="input" style={{ flex: 1 }} value={form.website} onChange={set("website")} maxLength={300} placeholder="acme.com" autoFocus={!initial} />
            <Button icon={IconGlobe} busy={filling} disabled={form.website.trim().length < 4} onClick={fill} title="Read the website and fill in empty fields">
              Fill from website
            </Button>
          </div>
        </Field>
        {fillNote && <div className="full"><Banner kind={fillNote.kind}>{fillNote.text}</Banner></div>}
        <Field label="Company name *" className="full">
          <input className="input" value={form.name} onChange={set("name")} required maxLength={200} autoFocus={Boolean(initial)} placeholder="Acme Corp" />
        </Field>
        <Field label="Industry">
          <input className="input" value={form.industry} onChange={set("industry")} maxLength={120} placeholder="B2B SaaS" />
        </Field>
        <Field label="Employees">
          <select className="select" value={form.size} onChange={set("size")}>
            <option value="">Unknown</option>
            {SIZES.map((s) => <option key={s} value={s}>{s}</option>)}
            {form.size && !SIZES.includes(form.size) && <option value={form.size}>{form.size}</option>}
          </select>
        </Field>
        <Field label="Location">
          <input className="input" value={form.location} onChange={set("location")} maxLength={120} placeholder="Berlin, DE" />
        </Field>
        <Field label="Job board (Greenhouse / Lever)">
          <input className="input" value={form.job_board} onChange={set("job_board")} maxLength={100} pattern="[A-Za-z0-9][A-Za-z0-9_\-]*" placeholder="Guessed from the website" title="The company's slug, e.g. 'acme' for boards.greenhouse.io/acme" />
        </Field>
        {admin && users.length > 0 && (
          <Field label="Owner" className="full">
            <select className="select" value={ownerId} onChange={(e) => setOwnerId(e.target.value)}>
              <option value="">Unassigned</option>
              {users.map((u) => <option key={u.id} value={u.id}>{u.name} ({u.role})</option>)}
            </select>
          </Field>
        )}
        <Field label="Description" className="full">
          <textarea className="textarea" value={form.description} onChange={set("description")} maxLength={5000} placeholder="What does the company do?" />
        </Field>
      </form>
    </Modal>
  );
}
