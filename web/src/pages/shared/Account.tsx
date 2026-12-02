import { KeyRound, UserCog, UserPlus, Users } from "lucide-react";
import { useState, type FormEvent } from "react";
import { TextSizeControl } from "../../components/layout/ZoomNotice";
import { Field, Input, Select } from "../../components/ui/form";
import { Modal, useToast } from "../../components/ui/overlay";
import { Alert, Badge, Button, Card, CardHeader, PageHeader } from "../../components/ui/primitives";
import { api, setToken } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { formatDate } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Role, User } from "../../lib/types";

export default function Account() {
  useDocumentTitle("Account");
  const { user } = useAuth();
  return (
    <>
      <PageHeader icon={<UserCog />} title="Account" subtitle={user?.anonymous ? "Authentication is disabled on this server." : `Signed in as @${user?.username}`} />
      <div className="grid grid-cols-1 gap-6 @4xl:grid-cols-2">
        <Card>
          <CardHeader title="Profile" />
          <dl className="grid grid-cols-[7.5rem_1fr] gap-y-3 text-sm">
            <dt className="text-muted">Name</dt><dd className="font-medium text-ink">{user?.display_name}</dd>
            <dt className="text-muted">Username</dt><dd className="text-ink">{user?.username}</dd>
            <dt className="text-muted">Role</dt><dd><Badge tone="brand" className="capitalize">{user?.role}</Badge></dd>
          </dl>
          <div className="mt-6 border-t border-line pt-5">
            <p className="text-sm font-semibold text-ink">Text size</p>
            <p className="mb-3 text-xs text-muted">Makes everything in ExplainGrade larger on this device.</p>
            <div className="max-w-xs"><TextSizeControl /></div>
          </div>
        </Card>
        {!user?.anonymous && <PasswordCard />}
      </div>
      {user?.role === "admin" && !user.anonymous && <UserAdmin currentId={user.id} />}
    </>
  );
}

function PasswordCard() {
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const mismatch = confirm.length > 0 && next !== confirm;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const result = await api.post<{ access_token: string }>("/api/auth/change-password", { current_password: current, new_password: next });
      setToken(result.access_token);
      setCurrent(""); setNext(""); setConfirm("");
      toast("Password changed. Other sessions were signed out.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <Card>
      <CardHeader title="Change password" subtitle="Signs you out everywhere else." />
      <form onSubmit={submit} className="space-y-4">
        <Field label="Current password" htmlFor="pw-current"><Input id="pw-current" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} /></Field>
        <Field label="New password" htmlFor="pw-new" hint="At least 10 characters; avoid common passwords."><Input id="pw-new" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} /></Field>
        <Field label="Confirm new password" htmlFor="pw-confirm" error={mismatch ? "Passwords don't match." : null}><Input id="pw-confirm" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} /></Field>
        {error && <Alert tone="bad">{error}</Alert>}
        <Button type="submit" loading={pending} disabled={!current || !next || next !== confirm} icon={<KeyRound className="size-4" />}>Update password</Button>
      </form>
    </Card>
  );
}

function UserAdmin({ currentId }: { currentId: string | null }) {
  const toast = useToast();
  const { data, reload, setData } = useApi<{ users: User[] }>("/api/auth/users");
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState({ username: "", display_name: "", password: "", role: "teacher" as Role });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [resetting, setResetting] = useState<User | null>(null);
  const [tempPassword, setTempPassword] = useState("");
  const [resetError, setResetError] = useState<string | null>(null);

  async function resetPassword(e: FormEvent) {
    e.preventDefault();
    if (!resetting?.id) return;
    setPending(true);
    setResetError(null);
    try {
      await api.patch(`/api/auth/users/${resetting.id}`, { password: tempPassword });
      toast(`Password reset for @${resetting.username}. Their other sessions were signed out; share the new password privately.`);
      setResetting(null);
      setTempPassword("");
    } catch (err) {
      setResetError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  async function update(id: string, patch: Partial<Pick<User, "role" | "is_active">>) {
    try {
      const updated = await api.patch<User>(`/api/auth/users/${id}`, patch);
      setData({ users: (data?.users ?? []).map((u) => (u.id === id ? updated : u)) });
      toast("User updated.");
    } catch (err) {
      toast((err as Error).message, "bad");
    }
  }

  async function create(e: FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      await api.post("/api/auth/users", form);
      toast(`Created ${form.role} @${form.username}. Share the password with them privately.`);
      setAdding(false);
      setForm({ username: "", display_name: "", password: "", role: "teacher" });
      reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <Card className="mt-6" padded={false}>
      <div className="p-5 sm:p-6 sm:pb-4">
        <CardHeader title="Users" subtitle="Admins manage teacher and student accounts." action={<Button size="sm" onClick={() => setAdding(true)} icon={<UserPlus className="size-4" />}>Add user</Button>} />
      </div>
      {/* Narrow: one card per user */}
      <ul className="divide-y divide-line border-t border-line @3xl:hidden">
        {(data?.users ?? []).map((u) => (
          <li key={u.id} className="space-y-3 px-5 py-4">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0"><p className="truncate font-semibold text-ink">{u.display_name}</p><p className="truncate text-xs text-muted">@{u.username} · last sign-in {formatDate(u.last_login_at)}</p></div>
              <button disabled={u.id === currentId} onClick={() => update(u.id!, { is_active: !u.is_active })} className="shrink-0 disabled:opacity-60">
                {u.is_active ? <Badge tone="ok">Active</Badge> : <Badge tone="neutral">Disabled</Badge>}
              </button>
            </div>
            <div className="flex items-center gap-3">
              <Select aria-label={`Role for ${u.username}`} value={u.role} disabled={u.id === currentId} onChange={(e) => update(u.id!, { role: e.target.value as Role })} className="flex-1">
                <option value="student">Student</option><option value="teacher">Teacher</option><option value="admin">Admin</option>
              </Select>
              {u.id !== currentId && (
                <Button variant="secondary" size="sm" onClick={() => { setResetting(u); setTempPassword(""); setResetError(null); }}>Reset password</Button>
              )}
            </div>
          </li>
        ))}
      </ul>
      <div className="hidden @3xl:block">
        <table className="w-full text-sm">
          <thead className="border-y border-line bg-surface-2/60 text-left text-xs font-bold uppercase tracking-wider text-muted">
            <tr><th className="px-5 py-3 font-semibold">User</th><th className="px-3 py-3 font-semibold">Role</th><th className="px-3 py-3 font-semibold">Status</th><th className="px-5 py-3 font-semibold">Last sign-in</th><th className="px-5 py-3" /></tr>
          </thead>
          <tbody className="divide-y divide-line">
            {(data?.users ?? []).map((u) => (
              <tr key={u.id}>
                <td className="px-5 py-3"><p className="font-medium text-ink">{u.display_name}</p><p className="text-xs text-muted">@{u.username}</p></td>
                <td className="px-3 py-3">
                  <Select aria-label={`Role for ${u.username}`} value={u.role} disabled={u.id === currentId} onChange={(e) => update(u.id!, { role: e.target.value as Role })} className="w-32 py-1.5">
                    <option value="student">Student</option><option value="teacher">Teacher</option><option value="admin">Admin</option>
                  </Select>
                </td>
                <td className="px-3 py-3">
                  <button disabled={u.id === currentId} onClick={() => update(u.id!, { is_active: !u.is_active })} className="disabled:opacity-60">
                    {u.is_active ? <Badge tone="ok">Active</Badge> : <Badge tone="neutral">Disabled</Badge>}
                  </button>
                </td>
                <td className="px-5 py-3 text-muted">{formatDate(u.last_login_at)}</td>
                <td className="px-5 py-3 text-right">
                  {u.id !== currentId && (
                    <button onClick={() => { setResetting(u); setTempPassword(""); setResetError(null); }} className="text-xs font-semibold text-brand">Reset password</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!data?.users.length && <p className="flex items-center gap-2 px-6 py-5 text-sm text-muted"><Users className="size-4" />No users loaded.</p>}

      <Modal open={!!resetting} onClose={() => setResetting(null)} title={`Reset password for @${resetting?.username ?? ""}`}
        footer={<><Button variant="secondary" onClick={() => setResetting(null)}>Cancel</Button>
          <Button form="reset-password" type="submit" loading={pending} disabled={tempPassword.length < 10}>Reset password</Button></>}>
        <form id="reset-password" onSubmit={resetPassword} className="space-y-4">
          <Field label="New temporary password" htmlFor="reset-pass" hint="At least 10 characters. They should change it on their Account page after signing in.">
            <Input id="reset-pass" type="password" autoComplete="new-password" value={tempPassword} onChange={(e) => setTempPassword(e.target.value)} autoFocus />
          </Field>
          {resetError && <Alert tone="bad">{resetError}</Alert>}
        </form>
      </Modal>

      <Modal open={adding} onClose={() => setAdding(false)} title="Add user"
        footer={<><Button variant="secondary" onClick={() => setAdding(false)}>Cancel</Button><Button form="add-user" type="submit" loading={pending}
          disabled={form.username.length < 3 || !form.display_name || form.password.length < 10}>Create</Button></>}>
        <form id="add-user" onSubmit={create} className="space-y-4">
          <Field label="Full name" htmlFor="u-name"><Input id="u-name" value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} /></Field>
          <Field label="Username" htmlFor="u-user"><Input id="u-user" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} /></Field>
          <Field label="Temporary password" htmlFor="u-pass" hint="At least 10 characters. Ask them to change it after signing in."><Input id="u-pass" type="password" autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
          <Field label="Role" htmlFor="u-role"><Select id="u-role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
            <option value="teacher">Teacher</option><option value="student">Student</option><option value="admin">Admin</option></Select></Field>
          {error && <Alert tone="bad">{error}</Alert>}
        </form>
      </Modal>
    </Card>
  );
}
