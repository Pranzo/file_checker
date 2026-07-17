import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FolderPlus, ArrowRight, FileText, Files, Trash } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import ConfirmDialog from "@/components/ConfirmDialog";

export default function Dashboard() {
  const [projects, setProjects] = useState(null);
  const [showCreate, setShowCreate] = useState(false);
  const [pendingDelete, setPendingDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const load = async () => {
    try {
      const { data } = await api.get("/projects");
      setProjects(data);
    } catch (e) {
      toast.error(formatApiErrorDetail(e.response?.data?.detail) || e.message);
      setProjects([]);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await api.delete(`/projects/${pendingDelete.id}`);
      toast.success(`Deleted project "${pendingDelete.name}"`);
      setPendingDelete(null);
      load();
    } catch (e) {
      toast.error(formatApiErrorDetail(e.response?.data?.detail) || e.message);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="p-8 lg:p-12 max-w-[1400px]">
      <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4 mb-10">
        <div>
          <div className="label-eyebrow mb-3">Workspace</div>
          <h1 className="text-4xl sm:text-5xl font-black tracking-tighter" data-testid="dashboard-heading">
            Projects
          </h1>
          <p className="text-sm text-muted-foreground mt-3 max-w-lg">
            Each project holds its own master templates and sample data files. Templates in one project never affect another.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          data-testid="new-project-btn"
          className="flex items-center gap-2 bg-primary text-primary-foreground px-5 py-3 font-bold uppercase tracking-tight text-sm border border-primary hover:bg-[hsl(var(--primary-hover))]"
        >
          <FolderPlus size={18} weight="bold" />
          New Project
        </button>
      </div>

      {projects === null ? (
        <div className="label-eyebrow animate-pulse">Loading…</div>
      ) : projects.length === 0 ? (
        <EmptyState onCreate={() => setShowCreate(true)} />
      ) : (
        <div className="grid gap-px bg-border border border-border grid-cols-1 md:grid-cols-2 xl:grid-cols-3">
          {projects.map((p) => (
            <ProjectCard key={p.id} project={p} onDelete={() => setPendingDelete(p)} />
          ))}
        </div>
      )}

      {showCreate && (
        <CreateProjectModal
          onClose={() => setShowCreate(false)}
          onCreated={() => {
            setShowCreate(false);
            load();
          }}
        />
      )}

      <ConfirmDialog
        open={!!pendingDelete}
        title={`Delete project "${pendingDelete?.name || ""}"?`}
        description={
          <>
            This will permanently delete the project along with{" "}
            <span className="font-mono font-bold text-foreground">
              {pendingDelete?.template_count || 0}
            </span>{" "}
            template(s) and{" "}
            <span className="font-mono font-bold text-foreground">
              {pendingDelete?.file_count || 0}
            </span>{" "}
            sample file(s) it contains. This action cannot be undone.
          </>
        }
        confirmText="Delete Project"
        busy={deleting}
        onCancel={() => (deleting ? null : setPendingDelete(null))}
        onConfirm={confirmDelete}
      />
    </div>
  );
}

function ProjectCard({ project, onDelete }) {
  return (
    <div className="group relative bg-[hsl(var(--surface))] p-6 hover:bg-muted" data-testid={`project-card-${project.id}`}>
      <div className="flex items-start justify-between mb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center border border-border bg-background">
            <FileText size={16} weight="bold" />
          </div>
          <div className="label-eyebrow">Project</div>
          <span
            className="label-eyebrow px-2 py-0.5 border border-border text-muted-foreground"
            data-testid={`project-delimiter-badge-${project.id}`}
            title="Default delimiter"
          >
            {project.default_delimiter === "pipe" ? "PIPE |" : "COMMA ,"}
          </span>
        </div>
        <button
          onClick={onDelete}
          className="opacity-0 group-hover:opacity-100 border border-border p-1 hover:border-destructive hover:text-destructive"
          aria-label="Delete project"
          data-testid={`project-delete-${project.id}`}
        >
          <Trash size={14} weight="bold" />
        </button>
      </div>

      <h3 className="text-xl font-bold tracking-tight mb-2 truncate">{project.name}</h3>
      <p className="text-sm text-muted-foreground line-clamp-2 min-h-[2.5rem]">
        {project.description || "No description"}
      </p>

      <div className="mt-6 grid grid-cols-2 gap-px bg-border border border-border">
        <MiniStat icon={<FileText size={14} weight="bold" />} value={project.template_count} label="Templates" />
        <MiniStat icon={<Files size={14} weight="bold" />} value={project.file_count} label="Files" />
      </div>

      <Link
        to={`/projects/${project.id}`}
        data-testid={`project-open-${project.id}`}
        className="mt-6 inline-flex items-center gap-2 text-sm font-bold uppercase tracking-tight text-primary hover:gap-3 transition-[gap]"
      >
        Open Project <ArrowRight size={14} weight="bold" />
      </Link>
    </div>
  );
}

const MiniStat = ({ icon, value, label }) => (
  <div className="bg-[hsl(var(--surface))] p-3">
    <div className="flex items-center gap-2 text-muted-foreground">{icon}<span className="label-eyebrow">{label}</span></div>
    <div className="font-mono font-bold text-lg mt-1">{value}</div>
  </div>
);

function EmptyState({ onCreate }) {
  return (
    <div className="border border-dashed border-border p-16 text-center max-w-2xl">
      <div className="label-eyebrow mb-3">Empty Workspace</div>
      <h3 className="text-2xl font-bold tracking-tight mb-2">No projects yet</h3>
      <p className="text-sm text-muted-foreground mb-6">
        Create your first project folder to start uploading master templates and validating sample data.
      </p>
      <button
        onClick={onCreate}
        data-testid="empty-create-project"
        className="inline-flex items-center gap-2 bg-primary text-primary-foreground px-5 py-3 font-bold uppercase tracking-tight text-sm border border-primary hover:bg-[hsl(var(--primary-hover))]"
      >
        <FolderPlus size={18} weight="bold" />
        Create Project
      </button>
    </div>
  );
}

function CreateProjectModal({ onClose, onCreated }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [delimiter, setDelimiter] = useState("comma");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post("/projects", {
        name: name.trim(),
        description: description.trim(),
        default_delimiter: delimiter,
      });
      toast.success("Project created");
      onCreated();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div className="w-full max-w-lg border-2 border-border bg-[hsl(var(--surface))]" data-testid="create-project-modal">
        <div className="border-b border-border px-6 py-4 flex items-center justify-between">
          <div>
            <div className="label-eyebrow">New Project</div>
            <h2 className="text-xl font-bold tracking-tight mt-1">Create a project folder</h2>
          </div>
          <button onClick={onClose} className="label-eyebrow border border-border px-3 py-1 hover:bg-muted" data-testid="modal-close">
            Close
          </button>
        </div>
        <form onSubmit={submit} className="p-6 space-y-4">
          <div>
            <label className="label-eyebrow block mb-2">Name</label>
            <input
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              maxLength={120}
              placeholder="e.g. Payroll Q3"
              data-testid="project-name-input"
              className="w-full bg-transparent border border-border px-4 py-3 font-mono text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/40"
            />
          </div>
          <div>
            <label className="label-eyebrow block mb-2">Description (optional)</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              maxLength={500}
              rows={3}
              placeholder="What lives in this project?"
              data-testid="project-desc-input"
              className="w-full bg-transparent border border-border px-4 py-3 font-mono text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/40 resize-none"
            />
          </div>
          <div>
            <label className="label-eyebrow block mb-2">Default CSV Delimiter</label>
            <div className="grid grid-cols-2 gap-px bg-border border border-border" data-testid="project-delimiter-toggle">
              {[
                { key: "comma", label: "Comma  ,", hint: "field1,field2,field3" },
                { key: "pipe", label: "Pipe  |", hint: "field1|field2|field3" },
              ].map((opt) => (
                <button
                  type="button"
                  key={opt.key}
                  onClick={() => setDelimiter(opt.key)}
                  data-testid={`project-delimiter-${opt.key}`}
                  className={`text-left p-3 bg-[hsl(var(--surface))] ${
                    delimiter === opt.key ? "border-b-2 border-primary" : "hover:bg-muted"
                  }`}
                >
                  <div className="label-eyebrow">{opt.label}</div>
                  <div className="terminal-line text-muted-foreground mt-1 truncate">{opt.hint}</div>
                </button>
              ))}
            </div>
            <div className="terminal-line text-muted-foreground mt-2">
              Applies to CSV files only. Overridable per template. XLSX is not affected.
            </div>
          </div>
          <div className="flex items-center justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="label-eyebrow px-4 py-3 border border-border hover:bg-muted">
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy || !name.trim()}
              data-testid="create-project-submit"
              className="bg-primary text-primary-foreground px-5 py-3 font-bold uppercase tracking-tight text-sm border border-primary hover:bg-[hsl(var(--primary-hover))] disabled:opacity-50"
            >
              {busy ? "Creating…" : "Create"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
