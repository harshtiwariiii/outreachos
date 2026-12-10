"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useSystemStatus } from "@/lib/system";
import { isAdmin, useMe } from "@/lib/user";
import { IconPlus, IconTrash, IconUsers } from "@/components/Icons";
import {
  Banner, Button, EmptyState, ErrorBanner, Field, Modal, Skeleton, useAction, useLoad,
} from "@/components/ui";

const EMPTY = { name: "", email: "", password: "", role: "rep" };

function AddUser({ onClose, onCreated }) {
  const [form, setForm] = useState(EMPTY);
  const { busy, run } = useAction();
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const submit = async (e) => {
    e.preventDefault();
    const u = await run("add", () => api.createUser({ ...form, name: form.name.trim(), email: form.email.trim() }), (x) => `Added ${x.name}`);
    if (u) { onCreated(u); onClose(); }
  };
  return (
    <Modal title="Add a team member" onClose={onClose}
      footer={<>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="primary" type="submit" form="user-form" busy={busy === "add"}
          disabled={!form.name.trim() || !form.email.trim() || form.password.length < 10}>Add member</Button>
      </>}>
      <form id="user-form" className="form-grid" onSubmit={submit}>
        <Field label="Name *" className="full"><input className="input" required maxLength={200} value={form.name} onChange={set("name")} autoFocus /></Field>
        <Field label="Work email *" className="full"><input className="input" type="email" required maxLength={254} value={form.email} onChange={set("email")} /></Field>
        <Field label="Temporary password * (10+ characters)">
          <input className="input" type="text" required minLength={10} maxLength={200} value={form.password} onChange={set("password")} autoComplete="new-password" />
        </Field>
        <Field label="Role">
          <select className="select" value={form.role} onChange={set("role")}>
            <option value="rep">Rep — works accounts and outreach</option>
            <option value="admin">Admin — also manages team and scoring</option>
          </select>
        </Field>
        <p className="small muted full">Share the password with them privately. They sign in with their email and this password.</p>
      </form>
    </Modal>
  );
}

function ResetPassword({ user, onClose }) {
  const [password, setPassword] = useState("");
  const { busy, run } = useAction();
  const save = async () => {
    const r = await run("pw", () => api.updateUser(user.id, { password }), `Password changed for ${user.name}`);
    if (r) onClose();
  };
  return (
    <Modal title={`New password for ${user.name}`} onClose={onClose}
      footer={<>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="primary" busy={busy === "pw"} disabled={password.length < 10} onClick={save}>Save password</Button>
      </>}>
      <Field label="New password (10+ characters)">
        <input className="input" type="text" autoFocus minLength={10} maxLength={200} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
      </Field>
    </Modal>
  );
}

export default function TeamPage() {
  const me = useMe();
  const system = useSystemStatus();
  const users = useLoad(() => api.users(), []);
  const [adding, setAdding] = useState(false);
  const [resetting, setResetting] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const { busy, run } = useAction();

  if (me && !isAdmin(me)) {
    return <div className="page"><div className="card"><EmptyState icon={IconUsers} title="Admins only">Ask an admin to manage team members.</EmptyState></div></div>;
  }
  const update = (u, data, msg) => run(`u${u.id}`, () => api.updateUser(u.id, data), msg).then((r) => r && users.reload());

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Team</h1>
          <p>Give each rep their own sign-in. Reps see the whole pipeline and can filter to the accounts they own.</p>
        </div>
        <Button variant="primary" icon={IconPlus} onClick={() => setAdding(true)}>Add member</Button>
      </div>

      {system && !system.auth?.enabled && (
        <div style={{ marginBottom: 16 }}>
          <Banner kind="info">Sign-in is switched off on this server (no <code>APP_PASSWORD</code> set), so anyone can open the app. Team accounts take effect once a password is set — as on the hosted version.</Banner>
        </div>
      )}
      <ErrorBanner error={users.error} onRetry={users.reload} />

      <div className="card">
        {!users.data ? (
          <div className="card-pad"><Skeleton height={120} /></div>
        ) : users.data.length === 0 ? (
          <EmptyState icon={IconUsers} title="No team members yet" action={<Button variant="primary" icon={IconPlus} onClick={() => setAdding(true)}>Add member</Button>}>
            Right now everyone signs in with the shared access password as an admin. Add reps so each person has their own login and account list.
          </EmptyState>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Member</th><th>Role</th><th className="num">Accounts</th><th>Status</th><th>Added</th><th /></tr></thead>
              <tbody>
                {users.data.map((u) => (
                  <tr key={u.id}>
                    <td><div className="cell-title">{u.name}{me?.id === u.id && <span className="subtle"> (you)</span>}</div><div className="cell-sub">{u.email}</div></td>
                    <td>
                      <select className="select" style={{ width: 110 }} value={u.role} disabled={busy === `u${u.id}` || me?.id === u.id}
                        onChange={(e) => update(u, { role: e.target.value }, `${u.name} is now ${e.target.value === "admin" ? "an admin" : "a rep"}`)}>
                        <option value="rep">Rep</option>
                        <option value="admin">Admin</option>
                      </select>
                    </td>
                    <td className="num">{u.account_count}</td>
                    <td><span className={`badge ${u.active ? "badge-good" : ""}`}>{u.active ? "Active" : "Deactivated"}</span></td>
                    <td className="small subtle nowrap">{formatDate(u.created_at)}</td>
                    <td className="num nowrap">
                      <Button size="sm" variant="ghost" onClick={() => setResetting(u)}>Reset password</Button>
                      {me?.id !== u.id && (
                        <>
                          <Button size="sm" variant="ghost" busy={busy === `u${u.id}`}
                            onClick={() => update(u, { active: !u.active }, u.active ? `${u.name} can no longer sign in` : `${u.name} can sign in again`)}>
                            {u.active ? "Deactivate" : "Reactivate"}
                          </Button>
                          <Button size="sm" variant="ghost" className="btn-danger" icon={IconTrash} aria-label={`Delete ${u.name}`} onClick={() => setDeleting(u)} />
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {adding && <AddUser onClose={() => setAdding(false)} onCreated={() => users.reload()} />}
      {resetting && <ResetPassword user={resetting} onClose={() => setResetting(null)} />}
      {deleting && (
        <Modal title={`Delete ${deleting.name}?`} onClose={() => setDeleting(null)}
          footer={<>
            <Button onClick={() => setDeleting(null)}>Cancel</Button>
            <Button variant="primary" style={{ background: "var(--critical)", borderColor: "var(--critical)" }} busy={busy === "del"}
              onClick={() => run("del", () => api.deleteUser(deleting.id), `Deleted ${deleting.name}`).then((r) => { if (r !== undefined) { setDeleting(null); users.reload(); } })}>
              Delete member
            </Button>
          </>}>
          <p>{deleting.name} will no longer be able to sign in. Their {deleting.account_count} account(s) stay in the pipeline, unassigned. To keep the history, deactivate instead.</p>
        </Modal>
      )}
    </div>
  );
}
