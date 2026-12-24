"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import DefectApproval from "./defect-approval";
import DefectAssignment, { canAssign, CurrentAssignment, useContractors } from "./defect-assignment";
import InspectionPhotos from "./inspection-photos";
import RepairAttempts from "./repair-attempts";
import { useAuth } from "../contexts/auth-context";
import { ApiError, apiRequest } from "../lib/api";
import { getSiteAreas, type ProjectListItem, type SiteArea } from "../lib/projects";
import DefectHistory from "./defect-history";
import DefectReportButton from "./defect-report-button";

type Defect = {
  id: string;
  reference_code: string;
  project_id: string;
  area_id: string;
  created_at: string;
  description: string;
  category: string | null;
  status: string;
  version: number;
};

const maxFiles = 5;
const maxFileBytes = 10 * 1024 * 1024;

type Editor = { original: Defect | null; areaId: string; description: string };

function locationName(area: SiteArea) {
  return [area.building, area.floor, area.room, area.grid_line].filter(Boolean).join(" / ");
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Unable to reach the defect register.";
}

export default function ProjectDefects({ project, areas, onAreasLoaded, membersRevision }: {
  project: ProjectListItem;
  areas: SiteArea[];
  membersRevision: number;
  onAreasLoaded: (areas: SiteArea[]) => void;
}) {
  const { csrfToken } = useAuth();
  const path = `/projects/${encodeURIComponent(project.id)}/defects`;
  const [defects, setDefects] = useState<Defect[] | null>(null);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [reviewId, setReviewId] = useState<string | null>(null);
  const [loadingError, setLoadingError] = useState("");
  const [editError, setEditError] = useState("");
  const [revision, setRevision] = useState(0);
  const [files, setFiles] = useState<File[]>([]);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [stale, setStale] = useState(false);
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const pending = useRef<{ body: string; url: string; files: File[]; requestId: string } | null>(null);
  const savingRef = useRef(false);
  const writable = project.role === "engineer" && project.status === "active";
  const showAssignmentForms = writable && !editor && !reviewId && !loadingError;
  // Reviewing another draft temporarily hides forms, but does not invalidate
  // the contractor list for eligible defects that are still expanded.
  const needsContractors = writable && !loadingError && !!defects?.some(
    (item) => expanded.has(item.id) && canAssign(item.status),
  );
  const options = useContractors(project.id, csrfToken, needsContractors, membersRevision);
  const activeAreas = areas.filter((area) => area.active);

  useEffect(() => {
    const controller = new AbortController();
    apiRequest<Defect[]>(path, { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) {
          setDefects(data);
          setLoadingError("");
        }
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (project.role === "contractor" && error instanceof ApiError && error.status === 403) {
          setDefects([]);
          setLoadingError("");
        } else {
          setLoadingError(errorMessage(error));
        }
      });
    return () => controller.abort();
  }, [path, project.role, revision]);

  function open(defect: Defect | null) {
    setFiles([]);
    setStale(false);
    setNotice("");
    pending.current = null;
    setEditError("");
    setEditor({
      original: defect,
      areaId: defect?.area_id ?? activeAreas[0]?.id ?? "",
      description: defect?.description ?? "",
    });
  }

  function addFiles(chosen: File[]) {
    if (files.length + chosen.length > maxFiles) {
      setEditError("Select at most five photographs per save.");
      return;
    }
    for (const file of chosen) {
      if (file.size > maxFileBytes || file.size === 0) {
        setEditError(`${file.name} must be nonempty and 10 MiB or smaller.`);
        return;
      }
      if (file.type && !["image/jpeg", "image/png", "application/octet-stream"].includes(file.type)) {
        setEditError(`${file.name} must be a JPEG or PNG photograph.`);
        return;
      }
    }
    setFiles([...files, ...chosen]);
    setEditError("");
  }

  async function loadLatestDefect(id: string) {
    const [{ data }, latestAreas] = await Promise.all([
      apiRequest<Defect>(`${path}/${id}`),
      getSiteAreas(project.id),
    ]);
    onAreasLoaded(latestAreas);
    setDefects((current) => current?.map((item) => item.id === data.id ? data : item) ?? null);
    return data;
  }

  async function reloadDraft() {
    if (!editor?.original || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    try {
      const data = await loadLatestDefect(editor.original.id);
      if (data.status === "Draft") {
        setEditor({ original: data, areaId: data.area_id, description: data.description });
        setNotice(files.length
          ? "Latest draft loaded. Review your selected photographs before saving."
          : "Latest draft loaded. Review the details before saving.");
      } else {
        setEditor(null);
        setFiles([]);
        setNotice(`${data.reference_code} is now ${data.status}.`);
      }
      setStale(false);
      setEditError("");
      pending.current = null;
    } catch (error) {
      setEditError(errorMessage(error));
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editor || savingRef.current || stale || !csrfToken) return;
    const description = editor.description.trim();
    if (!editor.areaId || !description) {
      setEditError("Choose a site area and enter a description.");
      return;
    }
    const original = editor.original;
    if (!original && files.length === 0) {
      setEditError("Add at least one inspection photograph to register a defect.");
      return;
    }
    const url = original ? `${path}/${original.id}` : path;
    const fields = {
      description,
      ...(editor.areaId !== original?.area_id ? { area_id: editor.areaId } : {}),
      ...(original ? { expected_version: original.version } : {}),
    };
    const json = JSON.stringify(fields);
    if (pending.current?.body !== json || pending.current.url !== url || pending.current.files !== files) {
      pending.current = { body: json, url, files, requestId: crypto.randomUUID() };
    }
    savingRef.current = true;
    setSaving(true);
    setEditError("");
    try {
      let body: string | FormData = json;
      if (files.length > 0) {
        const form = new FormData();
        for (const [field, value] of Object.entries(fields)) form.append(field, String(value));
        for (const file of files) form.append("photos", file);
        body = form;
      }
      const { data } = await apiRequest<Defect>(url, {
        method: original ? "PATCH" : "POST", body, csrfToken, requestId: pending.current.requestId,
      });
      setDefects((previous) => original
        ? (previous ?? []).map((defect) => defect.id === data.id ? data : defect)
        : [data, ...(previous ?? []).filter((defect) => defect.id !== data.id)]);
      setEditor(null);
      setFiles([]);
      setNotice(`${data.reference_code} saved.`);
      pending.current = null;
    } catch (error) {
      setNotice("");
      setEditError(error instanceof TypeError
        ? "Could not confirm the save. Check your connection and retry without changing the fields or files."
        : errorMessage(error));
      if (original && error instanceof ApiError && error.status === 409 &&
        (error.detail === "The defect changed. Reload its details before editing."
          || error.detail === "Only Draft defects can be edited")) {
        // Refresh on reload or cancel. An eager list fetch can overwrite a newer reload.
        setStale(true);
      }
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  return (
    <section aria-labelledby="defect-register" className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="defect-register" className="text-2xl font-bold">Defect register</h2>
        {writable && !editor && !reviewId && defects && !loadingError && activeAreas.length > 0 && (
          <button onClick={() => open(null)} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white">
            Register defect
          </button>
        )}
      </div>
      {notice && <p role="status" className="mt-2 text-sm text-slate-700">{notice}</p>}
      {loadingError ? (
        <div role="alert">{loadingError} <button className="underline" onClick={() => setRevision((value) => value + 1)}>Retry</button></div>
      ) : defects === null ? <p role="status">Loading defects…</p> : (
        <>
          {writable && activeAreas.length === 0 && <p>Add an active site area to register a defect.</p>}
          {defects.length === 0 && <p className="mt-3 text-sm text-slate-600">{project.role === "contractor" ? "No defects assigned to you." : "No defects registered."}</p>}
          <ul className="mt-3 divide-y divide-slate-200">
            {defects.map((defect) => {
              const area = areas.find((item) => item.id === defect.area_id);
              return (
                <li key={defect.id} className="py-3">
                  <details onToggle={(event) => {
                    const isOpen = event.currentTarget.open;
                    setExpanded((current) => {
                      const next = new Set(current);
                      if (isOpen) next.add(defect.id); else next.delete(defect.id);
                      return next;
                    });
                  }}>
                    <summary className="cursor-pointer font-semibold">{defect.reference_code} · {defect.status}</summary>
                    <p className="mt-2 whitespace-pre-wrap break-words">{defect.description}</p>
                    {defect.category && <p className="break-words text-sm">Category · {defect.category}</p>}
                    <p className="my-2 text-sm text-slate-600">
                      {area ? locationName(area) : defect.area_id} · {new Date(defect.created_at).toLocaleDateString()}
                    </p>
                    {expanded.has(defect.id) && <InspectionPhotos key={`photos-${defect.id}-${defect.version}`}
                      path={`${path}/${defect.id}/photos`} reference={defect.reference_code}
                      suggestions={writable && defect.status === "Draft" && !editor && !reviewId ? {
                        path: `${path}/${defect.id}/suggestions`, version: defect.version,
                        onAccepted: (updated) => {
                          setDefects((current) => current?.map((item) => item.id === updated.id && updated.version >= item.version
                            ? { ...item, ...updated } : item) ?? null);
                          if (updated.version > defect.version) setNotice(`${defect.reference_code} draft description saved.`);
                        },
                        onReload: async () => {
                          const data = await loadLatestDefect(defect.id);
                          setNotice(`${data.reference_code} reloaded. Current status: ${data.status}.`);
                        },
                      } : undefined} />}
                    {expanded.has(defect.id) && <DefectHistory key={defect.version} defectId={defect.id} />}
                    {project.role === "engineer" && (
                      <DefectReportButton defectId={defect.id} reference={defect.reference_code} />
                    )}
                    {writable && defect.status === "Draft" && !editor && !reviewId && (
                      <div className="flex flex-wrap gap-4">
                        <button className="text-sm font-semibold underline" onClick={() => open(defect)}>Edit Draft</button>
                        <button className="text-sm font-semibold underline" onClick={() => {
                          setNotice("");
                          setReviewId(defect.id);
                        }}>Review for approval</button>
                      </div>
                    )}
                    {writable && reviewId === defect.id && defect.status === "Draft" && (
                      <DefectApproval key={`approval-${defect.id}-${defect.version}`} defect={defect} csrfToken={csrfToken}
                        onCancel={(staleReview) => {
                          setReviewId(null);
                          if (staleReview) {
                            setDefects(null);
                            setRevision((value) => value + 1);
                          }
                        }}
                        onReload={async () => {
                          const data = await loadLatestDefect(defect.id);
                          if (data.status !== "Draft" || data.version === defect.version) {
                            setReviewId(null);
                          }
                          setNotice(`${data.reference_code} reloaded. Current status: ${data.status}.`);
                        }}
                        onApproved={(result) => {
                          setDefects((current) => current?.map((item) => item.id === result.defect_id
                            ? { ...item, description: result.description, category: result.category,
                                version: result.version, status: result.status }
                            : item) ?? null);
                          setReviewId(null);
                          setNotice(`${defect.reference_code} approved and ready for contractor assignment.`);
                        }} />
                    )}
                    {expanded.has(defect.id) && ["Assigned", "Rejected", "Repair submitted"].includes(defect.status) && (
                      <CurrentAssignment key={`current-${defect.id}-${defect.version}`}
                        path={`${path}/${defect.id}/assignment`} />
                    )}
                    {showAssignmentForms && expanded.has(defect.id) && canAssign(defect.status) && (
                      <DefectAssignment key={`assignment-${defect.id}-${defect.version}`}
                        projectId={project.id} options={options} defect={defect} csrfToken={csrfToken}
                        onAssigned={(result) => {
                          setDefects((current) => current?.map((item) => item.id === result.defect_id
                            ? { ...item, status: result.status, version: result.version }
                            : item) ?? null);
                          setNotice(`${defect.reference_code} is now ${result.status}.`);
                        }}
                        onReload={async () => {
                          const data = await loadLatestDefect(defect.id);
                          setNotice(`${data.reference_code} reloaded. Current status: ${data.status}.`);
                        }} />
                    )}
                    {expanded.has(defect.id) && ["Repair submitted", "Rejected", "Closed"].includes(defect.status) && (
                      <RepairAttempts key={`repairs-${defect.id}-${defect.version}`}
                        defectId={defect.id} reference={defect.reference_code} version={defect.version}
                        canReview={writable && defect.status === "Repair submitted"}
                        onChanged={(result) => {
                          setDefects((current) => current?.map((item) => item.id === defect.id && result.version > item.version
                            ? { ...item, status: result.status, version: result.version }
                            : item) ?? null);
                          setNotice(`${defect.reference_code} is now ${result.status}.`);
                        }}
                        onReload={async () => {
                          const data = await loadLatestDefect(defect.id);
                          setNotice(`${data.reference_code} reloaded. Current status: ${data.status}.`);
                        }} />
                    )}
                  </details>
                </li>
              );
            })}
          </ul>
        </>
      )}
      {editor && writable && !loadingError && (
        <form className="mt-4 grid gap-3 border-t border-slate-200 pt-4" onSubmit={save}>
          <h3 className="font-semibold">{editor.original ? `Edit ${editor.original.reference_code}` : "Register a defect"}</h3>
          <div>
            <label htmlFor="defect-site-area">Site area</label>
            <select id="defect-site-area" required disabled={saving || stale} value={editor.areaId} className="block w-full rounded border p-2"
              onChange={(event) => setEditor({ ...editor, areaId: event.target.value })}>
              {areas.filter((area) => area.active || area.id === editor.original?.area_id).map((area) => (
                <option key={area.id} value={area.id}>{locationName(area)}{area.active ? "" : " (inactive)"}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="defect-description">Description</label>
            <textarea id="defect-description" required maxLength={4000} rows={3} readOnly={stale} disabled={saving} className="block w-full rounded border p-2"
              value={editor.description} onChange={(event) => setEditor({ ...editor, description: event.target.value })} />
          </div>
          <div>
            <label htmlFor="defect-photos">Inspection photographs</label>
            <p id="defect-photo-limits" className="text-sm text-slate-600">
              {!editor.original && "Add at least one photograph to register this defect. "}
              JPEG or PNG. Up to five per save, 10 MiB and 24 megapixels per photograph.
            </p>
            <input id="defect-photos" type="file" multiple accept="image/jpeg,image/png"
              aria-describedby="defect-photo-limits defect-photo-count" aria-required={!editor.original} disabled={saving || stale}
              className="peer sr-only"
              onChange={(event) => {
                addFiles(Array.from(event.target.files ?? []));
                event.target.value = "";
              }} />
            <label htmlFor="defect-photos"
              className="mt-2 inline-block cursor-pointer rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-semibold peer-disabled:cursor-default peer-disabled:opacity-50 peer-focus-visible:ring-2">
              Choose photographs
            </label>
            <span id="defect-photo-count" aria-live="polite" className="ml-3 text-sm text-slate-600">
              {files.length} of {maxFiles} selected
            </span>
            {files.length > 0 && <ul aria-label="Selected photographs" className="mt-2 space-y-1 text-sm">
              {files.map((file, index) => <li key={`${index}-${file.name}`} className="flex justify-between gap-2">
                <span className="break-all">{file.name}</span>
                <button type="button" disabled={saving} aria-label={`Remove ${file.name}`} className="underline"
                  onClick={() => { setFiles(files.filter((_, i) => i !== index)); if (!stale) setEditError(""); }}>Remove</button>
              </li>)}
            </ul>}
          </div>
          {editError && <p role="alert" className="text-red-700">{editError}</p>}
          {stale && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-950">
            Copy any unsaved text before reloading. Reload replaces the description and site area
            and refreshes saved photographs. Selected files stay pending if the defect is still a draft.
            Cancel discards all unsaved changes.
          </p>}
          <div className="flex gap-4">
            {stale && <button type="button" className="underline" disabled={saving} onClick={reloadDraft}>Reload latest draft</button>}
            <button disabled={saving || stale || !csrfToken} className="rounded-lg bg-slate-900 px-4 py-2 text-white disabled:opacity-50">
              {saving ? "Saving…" : "Save Draft"}
            </button>
            <button type="button" disabled={saving} onClick={() => {
              if (stale) { setDefects(null); setRevision((value) => value + 1); }
              setEditor(null);
              setFiles([]);
              setNotice("");
              pending.current = null;
            }}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
}
