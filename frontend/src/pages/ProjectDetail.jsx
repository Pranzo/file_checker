import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Upload,
  FileText,
  Files,
  Trash,
  CheckCircle,
  Warning,
  Question,
  CaretDown,
  CaretUp,
  Sparkle,
  ShieldCheck,
  ArrowsClockwise,
  DownloadSimple,
  XCircle,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import ConfirmDialog from "@/components/ConfirmDialog";

export default function ProjectDetail() {
  const { id } = useParams();
  const [project, setProject] = useState(null);
  const [templates, setTemplates] = useState([]);
  const [files, setFiles] = useState([]);
  const [columnConfig, setColumnConfig] = useState({ types: [], date_formats: [] });
  const [step, setStep] = useState("templates");

  const load = useCallback(async () => {
    try {
      const [p, t, f, cfg] = await Promise.all([
        api.get(`/projects/${id}`),
        api.get(`/projects/${id}/templates`),
        api.get(`/projects/${id}/files`),
        api.get(`/catalog/column-config`),
      ]);
      setProject(p.data);
      setTemplates(t.data);
      setFiles(f.data);
      setColumnConfig(cfg.data);
    } catch (e) {
      toast.error(formatApiErrorDetail(e.response?.data?.detail) || e.message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  if (!project) {
    return <div className="p-8 label-eyebrow animate-pulse">Loading project…</div>;
  }

  return (
    <div className="p-8 lg:p-12 max-w-[1400px]">
      <Link
        to="/"
        data-testid="back-to-dashboard"
        className="label-eyebrow inline-flex items-center gap-2 mb-6 hover:text-primary"
      >
        <ArrowLeft size={14} weight="bold" /> Back to Projects
      </Link>

      <div className="mb-8 flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4">
        <div>
          <div className="label-eyebrow mb-2 flex items-center gap-3">
            <span>Project</span>
            <span
              className="label-eyebrow px-2 py-0.5 border border-border text-muted-foreground"
              data-testid="project-delimiter-label"
              title="Default CSV delimiter"
            >
              {project.default_delimiter === "pipe" ? "PIPE  |" : "COMMA  ,"}
            </span>
          </div>
          <h1 className="text-4xl font-black tracking-tighter" data-testid="project-title">{project.name}</h1>
          {project.description && (
            <p className="text-sm text-muted-foreground mt-3 max-w-2xl">{project.description}</p>
          )}
        </div>
        <div className="flex items-center gap-px bg-border border border-border">
          <MiniBadge value={templates.length} label="Templates" />
          <MiniBadge value={files.length} label="Sample Files" />
        </div>
      </div>

      {/* Stepper */}
      <div className="mb-6 grid grid-cols-2 gap-px bg-border border border-border">
        <StepButton
          active={step === "templates"}
          num="01"
          title="Upload Master Templates"
          hint="Sets validation rules"
          onClick={() => setStep("templates")}
          testid="step-templates"
        />
        <StepButton
          active={step === "samples"}
          num="02"
          title="Bulk Upload Sample Data"
          hint="Auto-mapped to templates"
          onClick={() => setStep("samples")}
          testid="step-samples"
        />
      </div>

      {step === "templates" ? (
        <TemplatesSection
          projectId={id}
          project={project}
          templates={templates}
          columnConfig={columnConfig}
          reload={load}
        />
      ) : (
        <SamplesSection
          projectId={id}
          project={project}
          templates={templates}
          files={files}
          reload={load}
        />
      )}
    </div>
  );
}

const MiniBadge = ({ value, label }) => (
  <div className="bg-[hsl(var(--surface))] px-5 py-3">
    <div className="font-mono font-bold text-lg leading-none">{value}</div>
    <div className="label-eyebrow mt-1">{label}</div>
  </div>
);

function StepButton({ active, num, title, hint, onClick, testid }) {
  return (
    <button
      type="button"
      onClick={onClick}
      data-testid={testid}
      className={`text-left p-5 bg-[hsl(var(--surface))] ${
        active ? "border-b-2 border-primary" : "hover:bg-muted"
      }`}
    >
      <div className="flex items-center gap-3">
        <span className={`font-mono font-bold text-2xl ${active ? "text-primary" : "text-muted-foreground"}`}>
          {num}
        </span>
        <div>
          <div className="font-bold tracking-tight">{title}</div>
          <div className="label-eyebrow mt-1">{hint}</div>
        </div>
      </div>
    </button>
  );
}

/* ---------------------- Templates section ---------------------- */
function TemplatesSection({ projectId, project, templates, columnConfig, reload }) {
  const [uploading, setUploading] = useState(false);
  const [nameOverride, setNameOverride] = useState("");
  const [delimiterOverride, setDelimiterOverride] = useState(project.default_delimiter || "comma");
  const [expanded, setExpanded] = useState(null);
  const [pendingDelete, setPendingDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const inputRef = useRef(null);

  const pick = () => inputRef.current?.click();

  const onFile = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    const params = { delimiter: delimiterOverride };
    if (nameOverride.trim()) params.name = nameOverride.trim();
    setUploading(true);
    try {
      await api.post(`/projects/${projectId}/templates`, form, { params });
      toast.success(`Template parsed: ${file.name}`);
      setNameOverride("");
      reload();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setUploading(false);
    }
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await api.delete(`/projects/${projectId}/templates/${pendingDelete.id}`);
      toast.success(`Deleted template "${pendingDelete.name}"`);
      setPendingDelete(null);
      reload();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setDeleting(false);
    }
  };

  const updateColumn = async (templateId, order, patch) => {
    try {
      await api.patch(`/projects/${projectId}/templates/${templateId}/columns/${order}`, patch);
      toast.success("Type updated — system learned your preference");
      reload();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="surface-panel p-6">
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h2 className="text-2xl font-bold tracking-tight">Master Templates</h2>
            <p className="text-sm text-muted-foreground mt-1 max-w-xl">
              Upload a clean CSV/XLSX. Its headers, column order, data types, and date formats become the validation rules.
            </p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <div
              className="inline-flex border border-border"
              data-testid="template-delimiter-toggle"
              title="Override this template's delimiter"
            >
              {["comma", "pipe"].map((opt) => (
                <button
                  key={opt}
                  type="button"
                  onClick={() => setDelimiterOverride(opt)}
                  data-testid={`template-delimiter-${opt}`}
                  className={`label-eyebrow px-3 py-2 ${
                    delimiterOverride === opt
                      ? "bg-primary text-primary-foreground"
                      : "hover:bg-muted"
                  }`}
                >
                  {opt === "pipe" ? "PIPE |" : "COMMA ,"}
                </button>
              ))}
            </div>
            <input
              value={nameOverride}
              onChange={(e) => setNameOverride(e.target.value)}
              placeholder="Optional template name"
              data-testid="template-name-input"
              className="bg-transparent border border-border px-3 py-2 font-mono text-sm outline-none focus:border-primary min-w-[220px]"
            />
            <input
              ref={inputRef}
              type="file"
              accept=".csv,.xlsx,.xls,.xlsm"
              onChange={onFile}
              className="hidden"
              data-testid="template-file-input"
            />
            <button
              onClick={pick}
              disabled={uploading}
              data-testid="template-upload-btn"
              className="flex items-center gap-2 bg-primary text-primary-foreground px-4 py-2 font-bold uppercase tracking-tight text-sm border border-primary hover:bg-[hsl(var(--primary-hover))] disabled:opacity-50"
            >
              <Upload size={16} weight="bold" />
              {uploading ? "Parsing…" : "Upload Template"}
            </button>
          </div>
        </div>
      </div>

      {templates.length === 0 ? (
        <div className="border border-dashed border-border p-12 text-center">
          <FileText size={32} weight="bold" className="mx-auto mb-3 text-muted-foreground" />
          <div className="label-eyebrow mb-2">No templates yet</div>
          <p className="text-sm text-muted-foreground">Upload the first master template to start validating.</p>
        </div>
      ) : (
        <div className="space-y-px bg-border border border-border">
          {templates.map((t) => (
            <div key={t.id} className="bg-[hsl(var(--surface))]">
              <div className="flex items-start justify-between gap-4 p-5" data-testid={`template-row-${t.id}`}>
                <div className="flex items-start gap-3 min-w-0">
                  <div className="flex h-9 w-9 items-center justify-center border border-border bg-background flex-shrink-0">
                    <FileText size={16} weight="bold" />
                  </div>
                  <div className="min-w-0">
                    <div className="font-bold tracking-tight truncate flex items-center gap-2">
                      <span className="truncate">{t.name}</span>
                      <span className="label-eyebrow px-2 py-0.5 border border-border text-muted-foreground shrink-0">
                        {t.delimiter === "pipe" ? "PIPE |" : "COMMA ,"}
                      </span>
                    </div>
                    <div className="terminal-line text-muted-foreground truncate">
                      {t.filename} · {t.schema?.columns?.length ?? 0} cols · {t.schema?.row_count ?? 0} sample rows
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setExpanded(expanded === t.id ? null : t.id)}
                    className="label-eyebrow px-3 py-2 border border-border hover:bg-muted flex items-center gap-1"
                    data-testid={`template-toggle-${t.id}`}
                  >
                    {expanded === t.id ? <CaretUp size={12} weight="bold" /> : <CaretDown size={12} weight="bold" />}
                    Schema
                  </button>
                  <button
                    onClick={() => setPendingDelete(t)}
                    className="border border-border p-2 hover:border-destructive hover:text-destructive"
                    aria-label="Delete template"
                    data-testid={`template-delete-${t.id}`}
                  >
                    <Trash size={14} weight="bold" />
                  </button>
                </div>
              </div>
              {expanded === t.id && (
                <SchemaTable
                  schema={t.schema}
                  columnConfig={columnConfig}
                  onUpdate={(order, patch) => updateColumn(t.id, order, patch)}
                />
              )}
            </div>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={!!pendingDelete}
        title={`Delete template "${pendingDelete?.name || ""}"?`}
        description={
          <>
            This will permanently remove the template and its locked-in schema.
            Any sample files auto-mapped to it will be marked as{" "}
            <span className="font-mono font-bold text-foreground">unmapped</span>.
            {" "}This action cannot be undone.
          </>
        }
        confirmText="Delete Template"
        busy={deleting}
        onCancel={() => (deleting ? null : setPendingDelete(null))}
        onConfirm={confirmDelete}
      />
    </div>
  );
}

function SchemaTable({ schema, columnConfig, onUpdate }) {
  if (!schema?.columns?.length) return null;
  const types = columnConfig?.types || [];
  const formats = columnConfig?.date_formats || [];
  return (
    <div className="border-t border-border overflow-x-auto">
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className="grid-cell grid-header text-left">#</th>
            <th className="grid-cell grid-header text-left">Column</th>
            <th className="grid-cell grid-header text-left">Type</th>
            <th className="grid-cell grid-header text-left">Date Format</th>
            <th className="grid-cell grid-header text-left">Samples</th>
          </tr>
        </thead>
        <tbody>
          {schema.columns.map((c) => (
            <tr key={c.order} className="hover:bg-muted">
              <td className="grid-cell text-muted-foreground">{c.order + 1}</td>
              <td className="grid-cell font-bold">
                <div className="flex items-center gap-2">
                  <span className="truncate">{c.name}</span>
                  {c.learned && (
                    <span
                      title="Applied from learned type"
                      className="label-eyebrow px-1.5 py-0.5 border border-primary text-primary inline-flex items-center gap-1"
                      data-testid={`schema-learned-${c.order}`}
                    >
                      <Sparkle size={10} weight="fill" /> LEARNED
                    </span>
                  )}
                </div>
              </td>
              <td className="grid-cell">
                <select
                  value={c.type}
                  onChange={(e) => onUpdate(c.order, { type: e.target.value })}
                  data-testid={`schema-type-${c.order}`}
                  className={`bg-transparent border px-2 py-1 font-mono text-xs outline-none focus:border-primary ${
                    TYPE_COLORS[c.type] || TYPE_COLORS.string
                  }`}
                >
                  {types.map((t) => (
                    <option key={t} value={t}>{t}</option>
                  ))}
                </select>
              </td>
              <td className="grid-cell">
                {c.type === "date" ? (
                  <select
                    value={c.date_format || ""}
                    onChange={(e) => onUpdate(c.order, { date_format: e.target.value })}
                    data-testid={`schema-format-${c.order}`}
                    className="bg-transparent border border-border px-2 py-1 font-mono text-xs outline-none focus:border-primary"
                  >
                    <option value="">—</option>
                    {formats.map((f) => (
                      <option key={f} value={f}>{f}</option>
                    ))}
                  </select>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </td>
              <td className="grid-cell text-muted-foreground truncate">
                {(c.sample_values || []).join(" | ") || "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const TYPE_COLORS = {
  string: "border-border text-muted-foreground",
  integer: "border-primary text-primary",
  float: "border-primary text-primary",
  number: "border-primary text-primary",
  date: "border-[hsl(var(--warning-highlight))] text-[hsl(var(--warning-highlight))]",
  email: "border-[hsl(var(--success))] text-[hsl(var(--success))]",
  boolean: "border-[hsl(var(--success))] text-[hsl(var(--success))]",
};

const TypePill = ({ type }) => (
  <span className={`label-eyebrow px-2 py-0.5 border ${TYPE_COLORS[type] || TYPE_COLORS.string}`}>
    {type}
  </span>
);

/* ---------------------- Samples section ---------------------- */
function SamplesSection({ projectId, project, templates, files, reload }) {
  const [uploading, setUploading] = useState(false);
  const [truncationPrompt, setTruncationPrompt] = useState(null); // {files:File[]}
  const [pendingFiles, setPendingFiles] = useState(null);
  const [pendingDelete, setPendingDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const inputRef = useRef(null);

  const pick = () => inputRef.current?.click();

  const onFiles = async (e) => {
    const list = Array.from(e.target.files || []);
    e.target.value = "";
    if (!list.length) return;
    // Row-limit guardrail: since we can't reliably count rows client-side pre-parse,
    // we honor the PRD by asking the user to confirm truncation upfront when any file
    // is >200KB (a heuristic that likely exceeds 50 rows). Server will still discard rows 51+.
    const oversized = list.some((f) => f.size > 40 * 1024);
    if (oversized) {
      setPendingFiles(list);
      setTruncationPrompt({ count: list.length });
    } else {
      await doUpload(list);
    }
  };

  const doUpload = async (list) => {
    if (!templates.length) {
      toast.error("Upload at least one master template first.");
      return;
    }
    const form = new FormData();
    list.forEach((f) => form.append("files", f));
    setUploading(true);
    try {
      const { data } = await api.post(`/projects/${projectId}/files`, form);
      const failed = data.results.filter((r) => r.error);
      failed.forEach((r) => toast.error(`${r.filename}: ${r.error}`));
      const ok = data.results.length - failed.length;
      if (ok) toast.success(`${ok} file(s) processed`);
      reload();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setUploading(false);
      setPendingFiles(null);
      setTruncationPrompt(null);
    }
  };

  const confirmDeleteSample = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await api.delete(`/projects/${projectId}/files/${pendingDelete.id}`);
      toast.success(`Deleted "${pendingDelete.filename}"`);
      setPendingDelete(null);
      reload();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setDeleting(false);
    }
  };

  const setMapping = async (fid, templateId) => {
    try {
      await api.patch(`/projects/${projectId}/files/${fid}/mapping`, {
        template_id: templateId || null,
      });
      toast.success("Mapping updated");
      reload();
    } catch (err) {
      toast.error(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="surface-panel p-6">
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h2 className="text-2xl font-bold tracking-tight">Sample Data Files</h2>
            <p className="text-sm text-muted-foreground mt-1 max-w-xl">
              Bulk upload multiple CSV/XLSX. Filenames are auto-matched to templates via fuzzy string matching (≥85% confidence).
              CSVs parse with the matched template&apos;s delimiter, falling back to project default{" "}
              <span className="font-mono font-bold">
                {project.default_delimiter === "pipe" ? "|" : ","}
              </span>.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <input
              ref={inputRef}
              type="file"
              multiple
              accept=".csv,.xlsx,.xls,.xlsm"
              onChange={onFiles}
              className="hidden"
              data-testid="sample-file-input"
            />
            <button
              onClick={pick}
              disabled={uploading || templates.length === 0}
              data-testid="sample-upload-btn"
              className="flex items-center gap-2 bg-primary text-primary-foreground px-4 py-2 font-bold uppercase tracking-tight text-sm border border-primary hover:bg-[hsl(var(--primary-hover))] disabled:opacity-50"
            >
              <Upload size={16} weight="bold" />
              {uploading ? "Parsing…" : "Upload Files"}
            </button>
          </div>
        </div>
        {templates.length === 0 && (
          <div className="mt-4 border border-[hsl(var(--warning-highlight))] bg-[hsl(var(--warning-bg))] px-4 py-3 text-sm">
            You need at least one master template before uploading sample data.
          </div>
        )}
      </div>

      {files.length === 0 ? (
        <div className="border border-dashed border-border p-12 text-center">
          <Files size={32} weight="bold" className="mx-auto mb-3 text-muted-foreground" />
          <div className="label-eyebrow mb-2">No sample files yet</div>
          <p className="text-sm text-muted-foreground">Upload data files to run validation.</p>
        </div>
      ) : (
        <div className="space-y-px bg-border border border-border">
          {files.map((f) => (
            <SampleRow
              key={f.id}
              file={f}
              templates={templates}
              onDelete={() => setPendingDelete(f)}
              onMap={(tid) => setMapping(f.id, tid)}
            />
          ))}
        </div>
      )}

      {truncationPrompt && (
        <TruncationModal
          count={truncationPrompt.count}
          onCancel={() => {
            setTruncationPrompt(null);
            setPendingFiles(null);
          }}
          onConfirm={() => doUpload(pendingFiles || [])}
        />
      )}

      <ConfirmDialog
        open={!!pendingDelete}
        title={`Delete sample file "${pendingDelete?.filename || ""}"?`}
        description="The parsed preview and any manual mapping you set on this file will be permanently removed. This action cannot be undone."
        confirmText="Delete File"
        busy={deleting}
        onCancel={() => (deleting ? null : setPendingDelete(null))}
        onConfirm={confirmDeleteSample}
      />
    </div>
  );
}

function SampleRow({ file, templates, onDelete, onMap }) {
  const [expanded, setExpanded] = useState(false);
  const [validating, setValidating] = useState(false);
  const mapped = templates.find((t) => t.id === file.mapped_template_id);
  const status = file.mapping_status;

  const openValidate = () => {
    if (!mapped) {
      toast.error("Map this file to a template first.");
      return;
    }
    setValidating((v) => !v);
    setExpanded(false);
  };

  return (
    <div className="bg-[hsl(var(--surface))]" data-testid={`sample-row-${file.id}`}>
      <div className="flex items-start justify-between gap-4 p-5">
        <div className="flex items-start gap-3 min-w-0 flex-1">
          <div className="flex h-9 w-9 items-center justify-center border border-border bg-background flex-shrink-0">
            <StatusIcon status={status} />
          </div>
          <div className="min-w-0 flex-1">
            <div className="font-bold tracking-tight truncate">{file.filename}</div>
            <div className="terminal-line text-muted-foreground truncate">
              {file.total_rows} rows{file.truncated ? " (truncated to 50)" : ""} · match score {file.mapping_score}%
              {file.domain_hint ? ` · domain hint: ${file.domain_hint}` : ""}
            </div>
            <div className="mt-3 flex items-center gap-2 flex-wrap">
              <StatusPill status={status} />
              <select
                value={mapped?.id || ""}
                onChange={(e) => onMap(e.target.value)}
                data-testid={`sample-mapping-select-${file.id}`}
                className="bg-transparent border border-border px-3 py-1.5 font-mono text-xs outline-none focus:border-primary"
              >
                <option value="">— Unmapped —</option>
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>{t.name}</option>
                ))}
              </select>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={openValidate}
            disabled={!mapped}
            className={`label-eyebrow px-3 py-2 border flex items-center gap-1 ${
              validating
                ? "border-primary bg-primary/10 text-primary"
                : "border-border hover:bg-muted disabled:opacity-40 disabled:hover:bg-transparent"
            }`}
            data-testid={`sample-validate-${file.id}`}
          >
            <ShieldCheck size={14} weight="bold" />
            {validating ? "Close" : "Validate"}
          </button>
          <button
            onClick={() => {
              setExpanded((v) => !v);
              setValidating(false);
            }}
            className="label-eyebrow px-3 py-2 border border-border hover:bg-muted flex items-center gap-1"
            data-testid={`sample-toggle-${file.id}`}
          >
            {expanded ? <CaretUp size={12} weight="bold" /> : <CaretDown size={12} weight="bold" />}
            Preview
          </button>
          <button
            onClick={onDelete}
            className="border border-border p-2 hover:border-destructive hover:text-destructive"
            aria-label="Delete file"
            data-testid={`sample-delete-${file.id}`}
          >
            <Trash size={14} weight="bold" />
          </button>
        </div>
      </div>
      {expanded && <PreviewTable preview={file.preview} />}
      {validating && mapped && (
        <ValidationPanel file={file} template={mapped} />
      )}
    </div>
  );
}

const StatusIcon = ({ status }) => {
  if (status === "auto") return <CheckCircle size={16} weight="bold" className="text-[hsl(var(--success))]" />;
  if (status === "manual") return <CheckCircle size={16} weight="bold" className="text-primary" />;
  if (status === "manual_required") return <Warning size={16} weight="bold" className="text-[hsl(var(--warning-highlight))]" />;
  return <Question size={16} weight="bold" className="text-muted-foreground" />;
};

const StatusPill = ({ status }) => {
  const map = {
    auto: { label: "Auto-mapped", cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]" },
    manual: { label: "Manually mapped", cls: "border-primary text-primary" },
    manual_required: {
      label: "Needs manual mapping",
      cls: "border-[hsl(var(--warning-highlight))] text-[hsl(var(--warning-highlight))]",
    },
    unmapped: { label: "Unmapped", cls: "border-border text-muted-foreground" },
  };
  const cfg = map[status] || map.unmapped;
  return <span className={`label-eyebrow px-2 py-1 border ${cfg.cls}`}>{cfg.label}</span>;
};

function ValidationPanel({ file, template }) {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get(`/projects/${file.project_id}/files/${file.id}/validate`);
      setReport(data);
    } catch (e) {
      toast.error(formatApiErrorDetail(e.response?.data?.detail) || e.message);
    } finally {
      setLoading(false);
    }
  }, [file.project_id, file.id]);

  useEffect(() => {
    load();
  }, [load]);

  const recheck = async () => {
    await load();
    toast.success("Re-checked against the latest template");
  };

  const download = async () => {
    setDownloading(true);
    try {
      const resp = await api.get(
        `/projects/${file.project_id}/files/${file.id}/download-corrected`,
        { responseType: "blob" }
      );
      const blob = new Blob([resp.data], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const src = (file.filename || "file").replace(/\.[^.]+$/, "");
      a.href = url;
      a.download = `${src}_corrected.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      const truncated = resp.headers?.["x-truncated"] === "true";
      toast.success(truncated ? "Downloaded (first 50 rows only)" : "Corrected file downloaded");
    } catch (e) {
      toast.error(formatApiErrorDetail(e.response?.data?.detail) || e.message);
    } finally {
      setDownloading(false);
    }
  };

  if (loading && !report) {
    return (
      <div className="border-t border-border p-6 label-eyebrow animate-pulse" data-testid={`validation-loading-${file.id}`}>
        Analyzing…
      </div>
    );
  }
  if (!report) return null;

  const headerIssues = report.headers.issues || [];
  const cellIssues = report.cells.issues || [];
  // sample_col index -> best header issue for that column
  const badCols = {};
  for (const iss of headerIssues) {
    if (iss.sample_index != null) badCols[iss.sample_index] = iss;
  }
  const missingCols = headerIssues.filter((i) => i.kind === "missing");
  // (row, sample_col) -> issue
  const cellMap = new Map();
  for (const c of cellIssues) cellMap.set(`${c.row}:${c.sample_col}`, c);

  return (
    <div
      className="border-t border-border bg-[hsl(var(--muted))]/40"
      data-testid={`validation-panel-${file.id}`}
    >
      {/* Header bar */}
      <div className="flex items-center justify-between gap-4 flex-wrap px-6 py-4 border-b border-border bg-[hsl(var(--surface))]">
        <div className="flex items-center gap-4 flex-wrap">
          <div>
            <div className="label-eyebrow">Validation Report</div>
            <div className="font-bold tracking-tight text-lg mt-0.5">
              vs. <span className="text-primary">{report.template_name}</span>
            </div>
          </div>
          <ScoreBadge score={report.match_score} />
          <IssueBadge count={headerIssues.length} label="Header Issues" tone="red" />
          <IssueBadge count={cellIssues.length} label="Cell Issues" tone="yellow" />
          {report.resolved && (
            <span
              className="label-eyebrow px-3 py-1 border border-[hsl(var(--success))] text-[hsl(var(--success))] inline-flex items-center gap-1"
              data-testid={`validation-resolved-${file.id}`}
            >
              <CheckCircle size={14} weight="bold" /> All conflicts resolved
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={recheck}
            disabled={loading}
            className="label-eyebrow px-3 py-2 border border-border hover:bg-muted flex items-center gap-1 disabled:opacity-50"
            data-testid={`validation-recheck-${file.id}`}
          >
            <ArrowsClockwise size={14} weight="bold" />
            {loading ? "Checking…" : "Recheck"}
          </button>
          <button
            onClick={download}
            disabled={downloading}
            className="bg-primary text-primary-foreground px-4 py-2 font-bold uppercase tracking-tight text-sm border border-primary hover:bg-[hsl(var(--primary-hover))] flex items-center gap-2 disabled:opacity-50"
            data-testid={`validation-download-${file.id}`}
          >
            <DownloadSimple size={14} weight="bold" />
            {downloading ? "Preparing…" : "Download Corrected"}
          </button>
        </div>
      </div>

      {/* Truncation banner */}
      {report.truncated && (
        <div
          className="mx-6 mt-4 border border-[hsl(var(--warning-highlight))] bg-[hsl(var(--warning-bg))] px-4 py-3 text-sm flex items-start gap-2"
          data-testid={`validation-truncation-${file.id}`}
        >
          <Warning size={16} weight="bold" className="text-[hsl(var(--warning-highlight))] mt-0.5 flex-shrink-0" />
          <div>
            <div className="font-bold tracking-tight">Only first 50 rows available</div>
            <div className="text-muted-foreground mt-1">
              Original file contained <span className="font-mono font-bold text-foreground">{report.total_rows}</span> rows.
              The downloaded corrected file will include only the first 50 rows (system limit).
            </div>
          </div>
        </div>
      )}

      {/* Header issues */}
      {headerIssues.length > 0 && (
        <div className="p-6">
          <div className="label-eyebrow mb-3">Header Issues ({headerIssues.length})</div>
          <div className="space-y-px bg-border border border-border">
            {headerIssues.map((iss, i) => (
              <HeaderIssueRow key={i} issue={iss} testid={`validation-header-issue-${file.id}-${i}`} />
            ))}
          </div>
        </div>
      )}

      {/* Highlighted preview grid */}
      <div className="px-6 pb-6">
        <div className="label-eyebrow mb-3">Data Preview · issues highlighted</div>
        <div className="border border-border overflow-x-auto max-h-[420px]">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                <th className="grid-cell grid-header text-left">#</th>
                {(report.headers.sample || []).map((h, si) => {
                  const bad = badCols[si];
                  return (
                    <th
                      key={si}
                      className={`grid-cell grid-header text-left ${
                        bad ? "bg-[hsl(var(--error-bg))] text-[hsl(var(--error-highlight))]" : ""
                      }`}
                      title={bad?.suggestion || ""}
                      data-testid={
                        bad ? `validation-header-red-${file.id}-${si}` : undefined
                      }
                    >
                      <div className="flex items-center gap-1">
                        {bad && <XCircle size={12} weight="fill" />}
                        <span className="truncate">{h}</span>
                      </div>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {((file.preview && file.preview.rows) || []).map((row, ri) => (
                <tr key={ri} className="hover:bg-muted">
                  <td className="grid-cell text-muted-foreground">{ri + 1}</td>
                  {row.map((cell, ci) => {
                    const issue = cellMap.get(`${ri}:${ci}`);
                    return (
                      <td
                        key={ci}
                        className={`grid-cell ${
                          issue
                            ? "bg-[hsl(var(--warning-bg))] text-[hsl(var(--warning-highlight))] border-l-2 border-l-[hsl(var(--warning-highlight))]"
                            : ""
                        }`}
                        title={issue?.suggestion || ""}
                        data-testid={
                          issue ? `validation-cell-yellow-${file.id}-${ri}-${ci}` : undefined
                        }
                      >
                        <div className="flex items-center gap-1">
                          {issue && <Warning size={10} weight="fill" />}
                          <span className="truncate">{cell || <em className="text-muted-foreground">empty</em>}</span>
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Actionable suggestions sidebar (rendered as full section on wide layouts, stacked otherwise) */}
      {(missingCols.length > 0 || cellIssues.length > 0) && (
        <div className="border-t border-border p-6 bg-[hsl(var(--surface))]">
          <div className="label-eyebrow mb-3">Actionable Suggestions</div>
          <div className="grid gap-4 md:grid-cols-2">
            {missingCols.length > 0 && (
              <div>
                <div className="terminal-line font-bold mb-2 text-[hsl(var(--destructive))]">
                  Missing columns ({missingCols.length})
                </div>
                <ul className="space-y-1">
                  {missingCols.map((m, i) => (
                    <li key={i} className="terminal-line text-muted-foreground">
                      · {m.suggestion}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {cellIssues.length > 0 && (
              <div>
                <div className="terminal-line font-bold mb-2 text-[hsl(var(--warning-highlight))]">
                  Cell fixes ({cellIssues.length})
                </div>
                <ul className="space-y-1 max-h-[240px] overflow-y-auto pr-2">
                  {cellIssues.slice(0, 40).map((c, i) => (
                    <li key={i} className="terminal-line text-muted-foreground">
                      · Row {c.row + 1}, {c.column_name}: {c.suggestion}
                    </li>
                  ))}
                  {cellIssues.length > 40 && (
                    <li className="terminal-line text-muted-foreground">
                      … and {cellIssues.length - 40} more
                    </li>
                  )}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function HeaderIssueRow({ issue, testid }) {
  const map = {
    missing: { label: "MISSING", cls: "border-[hsl(var(--destructive))] text-[hsl(var(--destructive))]" },
    extra: { label: "EXTRA", cls: "border-[hsl(var(--warning-highlight))] text-[hsl(var(--warning-highlight))]" },
    rename: { label: "RENAME", cls: "border-primary text-primary" },
    order: { label: "ORDER", cls: "border-[hsl(var(--warning-highlight))] text-[hsl(var(--warning-highlight))]" },
  };
  const cfg = map[issue.kind] || { label: issue.kind.toUpperCase(), cls: "border-border" };
  return (
    <div className="bg-[hsl(var(--surface))] px-4 py-3 flex items-start gap-3" data-testid={testid}>
      <span className={`label-eyebrow px-2 py-0.5 border ${cfg.cls} shrink-0`}>{cfg.label}</span>
      <div className="text-sm">{issue.suggestion}</div>
    </div>
  );
}

function ScoreBadge({ score }) {
  const s = Math.round(Number(score) || 0);
  let cls = "border-[hsl(var(--destructive))] text-[hsl(var(--destructive))]";
  if (s >= 85) cls = "border-[hsl(var(--success))] text-[hsl(var(--success))]";
  else if (s >= 60) cls = "border-[hsl(var(--warning-highlight))] text-[hsl(var(--warning-highlight))]";
  return (
    <div className={`px-3 py-1.5 border-2 ${cls}`}>
      <div className="label-eyebrow leading-none">Match Score</div>
      <div className="font-mono font-black text-lg leading-tight">{s}%</div>
    </div>
  );
}

function IssueBadge({ count, label, tone }) {
  const cls =
    count === 0
      ? "border-[hsl(var(--success))] text-[hsl(var(--success))]"
      : tone === "red"
      ? "border-[hsl(var(--destructive))] text-[hsl(var(--destructive))]"
      : "border-[hsl(var(--warning-highlight))] text-[hsl(var(--warning-highlight))]";
  return (
    <div className={`px-3 py-1.5 border ${cls}`}>
      <div className="label-eyebrow leading-none">{label}</div>
      <div className="font-mono font-black text-lg leading-tight">{count}</div>
    </div>
  );
}

function PreviewTable({ preview }) {
  if (!preview?.headers?.length) return null;
  return (
    <div className="border-t border-border overflow-x-auto max-h-[360px]">
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className="grid-cell grid-header text-left">#</th>
            {preview.headers.map((h, i) => (
              <th key={i} className="grid-cell grid-header text-left">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {preview.rows.map((row, i) => (
            <tr key={i} className="hover:bg-muted">
              <td className="grid-cell text-muted-foreground">{i + 1}</td>
              {row.map((cell, j) => (
                <td key={j} className="grid-cell">{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TruncationModal({ count, onCancel, onConfirm }) {
  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div className="w-full max-w-lg border-2 border-[hsl(var(--warning-highlight))] bg-[hsl(var(--surface))]" data-testid="truncation-modal">
        <div className="border-b border-border px-6 py-4 flex items-center gap-3">
          <Warning size={22} weight="bold" className="text-[hsl(var(--warning-highlight))]" />
          <div>
            <div className="label-eyebrow">Row-Limit Guardrail</div>
            <h2 className="text-xl font-bold tracking-tight mt-1">Files may exceed 50 rows</h2>
          </div>
        </div>
        <div className="p-6 space-y-3 text-sm">
          <p>
            You&apos;re about to upload <span className="font-mono font-bold">{count}</span> file(s) that may contain more than 50 rows.
          </p>
          <p className="border-l-2 border-[hsl(var(--warning-highlight))] pl-4 bg-[hsl(var(--warning-bg))] py-3 font-mono">
            The system will only review the first 50 rows and discard the rest. Do you want to proceed?
          </p>
        </div>
        <div className="border-t border-border px-6 py-4 flex items-center justify-end gap-2">
          <button onClick={onCancel} data-testid="truncation-cancel" className="label-eyebrow px-4 py-2 border border-border hover:bg-muted">
            Cancel
          </button>
          <button
            onClick={onConfirm}
            data-testid="truncation-confirm"
            className="bg-[hsl(var(--warning-highlight))] text-black px-5 py-2 font-bold uppercase tracking-tight text-sm border border-[hsl(var(--warning-highlight))]"
          >
            Proceed
          </button>
        </div>
      </div>
    </div>
  );
}
