"use client";

import { useState } from "react";
import { Button, Field, Modal } from "./ui";

const EMPTY = { name: "", industry: "", website: "", size: "", location: "", description: "" };
const SIZES = ["1-10", "10-50", "50-200", "200-500", "500-1000", "1000-5000", "5000+"];

export default function AccountForm({ initial, title = "New account", submitLabel = "Create account", onSubmit, onClose }) {
  const [form, setForm] = useState({ ...EMPTY, ...Object.fromEntries(Object.entries(initial || {}).map(([k, v]) => [k, v ?? ""])) });
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    const payload = Object.fromEntries(Object.keys(EMPTY).map((k) => [k, form[k].trim()]));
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
        <Field label="Company name *" className="full">
          <input className="input" value={form.name} onChange={set("name")} required maxLength={200} autoFocus placeholder="Acme Corp" />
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
        <Field label="Website">
          <input className="input" value={form.website} onChange={set("website")} maxLength={300} placeholder="acme.com" />
        </Field>
        <Field label="Location">
          <input className="input" value={form.location} onChange={set("location")} maxLength={120} placeholder="Berlin, DE" />
        </Field>
        <Field label="Description" className="full">
          <textarea className="textarea" value={form.description} onChange={set("description")} maxLength={5000} placeholder="What does the company do?" />
        </Field>
      </form>
    </Modal>
  );
}
