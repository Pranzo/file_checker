import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, LockKey, Shield } from "@phosphor-icons/react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/AuthContext";
import { useTheme } from "@/contexts/ThemeContext";

export default function LoginPage() {
  const { user, login } = useAuth();
  const { theme, toggle } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from?.pathname || "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (user) navigate(from, { replace: true });
  }, [user, from, navigate]);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    const res = await login(email.trim(), password);
    setSubmitting(false);
    if (!res.ok) {
      setError(res.error);
      toast.error(res.error);
      return;
    }
    toast.success("Authenticated");
    navigate(from, { replace: true });
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-[1.1fr_1fr] bg-background text-foreground">
      {/* Left: brand column */}
      <div className="relative hidden lg:flex flex-col justify-between p-12 border-r border-border bg-[hsl(var(--surface))]">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center border border-border bg-primary text-primary-foreground">
            <Shield size={22} weight="bold" />
          </div>
          <div className="leading-tight">
            <div className="font-black tracking-tight text-lg">AFVP</div>
            <div className="label-eyebrow !text-[0.6rem]">ROLLINGARRAYS INTERNAL</div>
          </div>
        </div>

        <div className="max-w-xl">
          <div className="label-eyebrow mb-6" data-testid="brand-tagline">Automated File Validation</div>
          <h1 className="text-4xl xl:text-6xl font-black tracking-tighter leading-[0.95]">
            Templates. Data. <span className="text-primary">Validated.</span>
          </h1>
          <p className="mt-6 text-base text-muted-foreground max-w-md leading-relaxed">
            Organize files by projects, lock-in master templates, and detect structural &amp; formatting drift the instant sample data lands.
          </p>

          <div className="mt-10 grid grid-cols-3 gap-px border border-border bg-border">
            <Stat number="21" label="Domain Files" />
            <Stat number="50" label="Row Guardrail" />
            <Stat number="85%" label="Auto-Map Threshold" />
          </div>
        </div>

        <div className="terminal-line text-muted-foreground">
          <span className="text-primary">$</span> afvp&nbsp;--auth&nbsp;domain=@rollingarrays.tech
        </div>
      </div>

      {/* Right: form column */}
      <div className="flex flex-col p-6 lg:p-12">
        <div className="ml-auto">
          <button
            type="button"
            onClick={toggle}
            className="label-eyebrow px-3 py-2 border border-border hover:bg-muted"
            data-testid="login-theme-toggle"
          >
            {theme === "dark" ? "Light Mode" : "Dark Mode"}
          </button>
        </div>

        <div className="my-auto max-w-md w-full mx-auto">
          <div className="label-eyebrow mb-3">Passcode Access</div>
          <h2 className="text-3xl font-black tracking-tight mb-2" data-testid="login-heading">
            Sign in to your workspace
          </h2>
          <p className="text-sm text-muted-foreground mb-8">
            Domain-restricted to <span className="font-mono text-foreground">@rollingarrays.tech</span>. SSO-ready.
          </p>

          <form onSubmit={submit} className="space-y-5" data-testid="login-form">
            <FieldLabel>Email</FieldLabel>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@rollingarrays.tech"
              required
              autoFocus
              data-testid="login-email-input"
              className="w-full bg-transparent border border-border px-4 py-3 font-mono text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/40"
            />

            <FieldLabel>Passcode</FieldLabel>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••"
              required
              data-testid="login-passcode-input"
              className="w-full bg-transparent border border-border px-4 py-3 font-mono text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/40"
            />

            {error && (
              <div
                className="border border-[hsl(var(--destructive))] bg-[hsl(var(--error-bg))] px-4 py-3 text-sm text-[hsl(var(--destructive))]"
                data-testid="login-error"
                role="alert"
              >
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              data-testid="login-submit"
              className="w-full flex items-center justify-center gap-2 bg-primary text-primary-foreground px-4 py-3 font-bold tracking-tight uppercase text-sm border border-primary hover:bg-[hsl(var(--primary-hover))] disabled:opacity-60"
            >
              {submitting ? "Authenticating…" : "Sign In"}
              <ArrowRight size={16} weight="bold" />
            </button>

            <div className="pt-4 text-xs text-muted-foreground flex items-center gap-2">
              <LockKey size={14} weight="bold" />
              <span>Access reset? Contact your workspace admin.</span>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

const FieldLabel = ({ children }) => (
  <label className="label-eyebrow block !mb-2">{children}</label>
);

const Stat = ({ number, label }) => (
  <div className="bg-[hsl(var(--surface))] p-5">
    <div className="font-black text-2xl tracking-tight">{number}</div>
    <div className="label-eyebrow mt-1">{label}</div>
  </div>
);
