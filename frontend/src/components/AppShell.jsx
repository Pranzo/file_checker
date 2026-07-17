import { NavLink, useNavigate } from "react-router-dom";
import { Sun, Moon, SignOut, Folders, Users, Waveform } from "@phosphor-icons/react";
import { useAuth } from "@/contexts/AuthContext";
import { useTheme } from "@/contexts/ThemeContext";

export default function AppShell({ children }) {
  const { user, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="grid h-screen grid-cols-[260px_1fr] bg-background text-foreground">
      {/* Sidebar */}
      <aside className="flex flex-col border-r border-border bg-[hsl(var(--surface))]">
        <div className="flex items-center gap-3 border-b border-border px-6 py-6">
          <div
            className="flex h-10 w-10 items-center justify-center border border-border bg-primary text-primary-foreground"
            aria-hidden
          >
            <Waveform size={22} weight="bold" />
          </div>
          <div className="leading-tight">
            <div className="font-black tracking-tight text-lg">AFVP</div>
            <div className="label-eyebrow !text-[0.6rem]">FILE VALIDATION</div>
          </div>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1" data-testid="sidebar-nav">
          <SidebarLink to="/" icon={<Folders size={18} weight="bold" />} label="Projects" testid="nav-projects" />
          {user?.role === "admin" && (
            <SidebarLink to="/admin/users" icon={<Users size={18} weight="bold" />} label="User Management" testid="nav-users" />
          )}
        </nav>

        <div className="border-t border-border px-4 py-4 space-y-3">
          <div className="terminal-line text-muted-foreground truncate" data-testid="sidebar-user-email">
            {user?.email}
          </div>
          <div className="flex items-center justify-between gap-2">
            <span
              className={`label-eyebrow px-2 py-1 border ${
                user?.role === "admin"
                  ? "border-primary text-primary"
                  : "border-border text-muted-foreground"
              }`}
              data-testid="sidebar-user-role"
            >
              {user?.role}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={toggle}
                aria-label="Toggle theme"
                data-testid="theme-toggle"
                className="flex h-8 w-8 items-center justify-center border border-border hover:bg-muted"
              >
                {theme === "dark" ? <Sun size={16} weight="bold" /> : <Moon size={16} weight="bold" />}
              </button>
              <button
                type="button"
                onClick={handleLogout}
                aria-label="Logout"
                data-testid="logout-btn"
                className="flex h-8 w-8 items-center justify-center border border-border hover:bg-muted"
              >
                <SignOut size={16} weight="bold" />
              </button>
            </div>
          </div>
        </div>
      </aside>

      {/* Main */}
      <main className="overflow-y-auto">{children}</main>
    </div>
  );
}

function SidebarLink({ to, icon, label, testid }) {
  return (
    <NavLink
      to={to}
      end
      data-testid={testid}
      className={({ isActive }) =>
        `flex items-center gap-3 px-3 py-2.5 border ${
          isActive
            ? "border-primary bg-primary/10 text-primary"
            : "border-transparent text-foreground hover:bg-muted hover:border-border"
        }`
      }
    >
      {icon}
      <span className="font-semibold text-sm tracking-tight">{label}</span>
    </NavLink>
  );
}
