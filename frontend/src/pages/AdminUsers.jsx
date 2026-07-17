import { useEffect, useState } from "react";
import { UserPlus, Trash, Key } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";

export default function AdminUsers() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState(null);
  const [showAdd, setShowAdd] = useState(false);
  const [resetTarget, setResetTarget] = useState(null);

  const load = async () => {
    try {
      const { data } = await api.get("/auth/users");
      setUsers(data);
    } catch (e) {
      toast.error(formatApiErrorDetail(e.response?.data?.detail) || e.message);
      setUsers([]);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const remove = async (id) => {
    if (!window.confirm("Remove this user's access?")) return;
    try {
      await api.delete(`/auth/users/${id}`);
      toast.success("User removed");
      load();
    } catch (e) {
      toast.error(formatApiErrorDetail(e.response?.data?.detail) || e.message);
    }
  };

  return (
    <div className="p-8 lg:p-12 max-w-[1200px]">
      <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4 mb-10">
        <div>
          <div className="label-eyebrow mb-3">Admin</div>
          <h1 className="text-4xl font-black tracking-tighter" data-testid="admin-heading">User Management</h1>
          <p className="text-sm text-muted-foreground mt-3 max-w-lg">
            Only <span className="font-mono">@rollingarrays.tech</span> emails may be added. Reset passcodes on demand.
          </p>
        </div>
        <button
          onClick={() => setShowAdd(true)}
          data-testid="add-user-btn"
          className="flex items-center gap-2 bg-primary text-primary-foreground px-5 py-3 font-bold uppercase tracking-tight text-sm border border-primary hover:bg-[hsl(var(--primary-hover))]"
        >
          <UserPlus size={18} weight="bold" />
          Add User
        </button>
      </div>

      {users === null ? (
        <div className="label-eyebrow animate-pulse">Loading…</div>
      ) : (
        <div className="border border-border overflow-x-auto">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                <th className="grid-cell grid-header text-left">Email</th>
                <th className="grid-cell grid-header text-left">Name</th>
                <th className="grid-cell grid-header text-left">Role</th>
                <th className="grid-cell grid-header text-left">Created</th>
                <th className="grid-cell grid-header text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-muted" data-testid={`user-row-${u.id}`}>
                  <td className="grid-cell font-bold">{u.email}</td>
                  <td className="grid-cell text-muted-foreground">{u.name || "—"}</td>
                  <td className="grid-cell">
                    <span
                      className={`label-eyebrow px-2 py-0.5 border ${
                        u.role === "admin" ? "border-primary text-primary" : "border-border text-muted-foreground"
                      }`}
                    >
                      {u.role}
                    </span>
                  </td>
                  <td className="grid-cell text-muted-foreground">{u.created_at?.slice(0, 10)}</td>
                  <td className="grid-cell text-right">
                    <div className="inline-flex gap-2">
                      <button
                        onClick={() => setResetTarget(u)}
                        className="border border-border px-2 py-1 hover:border-primary hover:text-primary inline-flex items-center gap-1"
                        data-testid={`reset-passcode-${u.id}`}
                      >
                        <Key size={12} weight="bold" />
                        <span className="label-eyebrow">Reset</span>
                      </button>
                      {u.id !== currentUser?.id && (
                        <button
                          onClick={() => remove(u.id)}
                          className="border border-border p-1.5 hover:border-destructive hover:text-destructive"
                          aria-label="Delete user"
                          data-testid={`delete-user-${u.id}`}
                        >
                          <Trash size={14} weight="bold" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {showAdd && <AddUserModal onClose={() => setShowAdd(false)} onCreated={() => { setShowAdd(false); load(); }} />}
      {resetTarget && (
        <ResetPasscodeModal
          user={resetTarget}
          onClose={() => setResetTarget(null)}
          onDone={() => setResetTarget(null)}
        />
      )}
    </div>
  );
}

function AddUserModal({ onClose, onCreated }) {
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [passcode, setPasscode] = useState("");
  const [role, setRole] = useState("user");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/auth/users", { email: email.trim(), name: name.trim() || undefined, passcode, role });
      toast.success("User created");
      onCreated();
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
      <div className="w-full max-w-lg border-2 border-border bg-[hsl(var(--surface))]" data-testid="add-user-modal">
        <div className="border-b border-border px-6 py-4">
          <div className="label-eyebrow">New User</div>
          <h2 className="text-xl font-bold tracking-tight mt-1">Add access</h2>
        </div>
        <form onSubmit={submit} className="p-6 space-y-4">
          <Field label="Email">
            <input
              autoFocus
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              placeholder="name@rollingarrays.tech"
              data-testid="new-user-email"
              className="w-full bg-transparent border border-border px-4 py-3 font-mono text-sm outline-none focus:border-primary"
            />
          </Field>
          <Field label="Name (optional)">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Full name"
              data-testid="new-user-name"
              className="w-full bg-transparent border border-border px-4 py-3 font-mono text-sm outline-none focus:border-primary"
            />
          </Field>
          <Field label="Passcode">
            <input
              type="text"
              value={passcode}
              onChange={(e) => setPasscode(e.target.value)}
              required
              minLength={3}
              placeholder="min 3 characters"
              data-testid="new-user-passcode"
              className="w-full bg-transparent border border-border px-4 py-3 font-mono text-sm outline-none focus:border-primary"
            />
          </Field>
          <Field label="Role">
            <div className="grid grid-cols-2 gap-px bg-border border border-border">
              {["user", "admin"].map((r) => (
                <button
                  type="button"
                  key={r}
                  onClick={() => setRole(r)}
                  data-testid={`new-user-role-${r}`}
                  className={`p-3 bg-[hsl(var(--surface))] label-eyebrow ${
                    role === r ? "text-primary border-b-2 border-primary" : "hover:bg-muted"
                  }`}
                >
                  {r}
                </button>
              ))}
            </div>
          </Field>

          {error && (
            <div className="border border-[hsl(var(--destructive))] bg-[hsl(var(--error-bg))] px-4 py-3 text-sm text-[hsl(var(--destructive))]" data-testid="add-user-error">
              {error}
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="label-eyebrow px-4 py-3 border border-border hover:bg-muted">
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              data-testid="add-user-submit"
              className="bg-primary text-primary-foreground px-5 py-3 font-bold uppercase tracking-tight text-sm border border-primary hover:bg-[hsl(var(--primary-hover))] disabled:opacity-50"
            >
              {busy ? "Creating…" : "Create User"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function ResetPasscodeModal({ user, onClose, onDone }) {
  const [passcode, setPasscode] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post(`/auth/users/${user.id}/reset-passcode`, { passcode });
      toast.success(`Passcode reset for ${user.email}`);
      onDone();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
      <div className="w-full max-w-md border-2 border-border bg-[hsl(var(--surface))]" data-testid="reset-passcode-modal">
        <div className="border-b border-border px-6 py-4">
          <div className="label-eyebrow">Reset Passcode</div>
          <h2 className="text-xl font-bold tracking-tight mt-1 truncate">{user.email}</h2>
        </div>
        <form onSubmit={submit} className="p-6 space-y-4">
          <Field label="New passcode">
            <input
              autoFocus
              type="text"
              value={passcode}
              onChange={(e) => setPasscode(e.target.value)}
              required
              minLength={3}
              data-testid="reset-passcode-input"
              className="w-full bg-transparent border border-border px-4 py-3 font-mono text-sm outline-none focus:border-primary"
            />
          </Field>
          <div className="flex items-center justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="label-eyebrow px-4 py-3 border border-border hover:bg-muted">
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              data-testid="reset-passcode-submit"
              className="bg-primary text-primary-foreground px-5 py-3 font-bold uppercase tracking-tight text-sm border border-primary hover:bg-[hsl(var(--primary-hover))] disabled:opacity-50"
            >
              {busy ? "Saving…" : "Reset"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

const Field = ({ label, children }) => (
  <div>
    <label className="label-eyebrow block mb-2">{label}</label>
    {children}
  </div>
);
