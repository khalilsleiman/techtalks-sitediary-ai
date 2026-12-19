"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useAuth } from "../contexts/auth-context";
import { ApiError, apiRequest } from "../lib/api";
import type { ProjectListItem, SiteArea } from "../lib/projects";

type Defect = {
  id: string;
  reference_code: string;
  project_id: string;
  area_id: string;
  created_at: string;
  description: string;
  status: string;
  version: number;
};

type Editor = { original: Defect | null; areaId: string; description: string };

function locationName(area: SiteArea) {
  return [area.building, area.floor, area.room, area.grid_line].filter(Boolean).join(" / ");
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Unable to reach the defect register.";
}

export default function ProjectDefects({ project, areas }: { project: ProjectListItem; areas: SiteArea[] }) {
  const { csrfToken } = useAuth();
  const path = `/projects/${encodeURIComponent(project.id)}/defects`;
  const [defects, setDefects] = useState<Defect[] | null>(null);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [loadingError, setLoadingError] = useState("");
  const [editError, setEditError] = useState("");
  const [revision, setRevision] = useState(0);
  const [saving, setSaving] = useState(false);
  const pending = useRef<{ body: string; url: string; requestId: string } | null>(null);
  const savingRef = useRef(false);
  const writable = project.status === "active";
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
        if (!controller.signal.aborted) setLoadingError(errorMessage(error));
      });
    return () => controller.abort();
  }, [path, revision]);

  function open(defect: Defect | null) {
    pending.current = null;
    setEditError("");
    setEditor({
      original: defect,
      areaId: defect?.area_id ?? activeAreas[0]?.id ?? "",
      description: defect?.description ?? "",
    });
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editor || savingRef.current || !csrfToken) return;
    const description = editor.description.trim();
    if (!editor.areaId || !description) {
      setEditError("Choose a site area and enter a description.");
      return;
    }
    const original = editor.original;
    const url = original ? `${path}/${original.id}` : path;
    const body = JSON.stringify({
      description,
      ...(editor.areaId !== original?.area_id ? { area_id: editor.areaId } : {}),
      ...(original ? { expected_version: original.version } : {}),
    });
    if (pending.current?.body !== body || pending.current.url !== url) {
      pending.current = { body, url, requestId: crypto.randomUUID() };
    }
    savingRef.current = true;
    setSaving(true);
    setEditError("");
    try {
      const { data } = await apiRequest<Defect>(url, {
        method: original ? "PATCH" : "POST", body, csrfToken, requestId: pending.current.requestId,
      });
      setDefects((previous) => original
        ? (previous ?? []).map((defect) => defect.id === data.id ? data : defect)
        : [data, ...(previous ?? []).filter((defect) => defect.id !== data.id)]);
      setEditor(null);
      pending.current = null;
    } catch (error) {
      setEditError(errorMessage(error));
      if (error instanceof ApiError && error.status === 409) {
        setRevision((value) => value + 1);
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
        {writable && !editor && defects && !loadingError && activeAreas.length > 0 && (
          <button onClick={() => open(null)} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white">
            Register defect
          </button>
        )}
      </div>
      {loadingError ? (
        <div role="alert">{loadingError} <button className="underline" onClick={() => setRevision((value) => value + 1)}>Retry</button></div>
      ) : defects === null ? <p role="status">Loading defects…</p> : (
        <>
          {writable && activeAreas.length === 0 && <p>Add an active site area to register a defect.</p>}
          {defects.length === 0 && <p className="mt-3 text-sm text-slate-600">No defects registered.</p>}
          <ul className="mt-3 divide-y divide-slate-200">
            {defects.map((defect) => {
              const area = areas.find((item) => item.id === defect.area_id);
              return (
                <li key={defect.id} className="py-3">
                  <details>
                    <summary className="cursor-pointer font-semibold">{defect.reference_code} · {defect.status}</summary>
                    <p className="mt-2 whitespace-pre-wrap break-words">{defect.description}</p>
                    <p className="my-2 text-sm text-slate-600">
                      {area ? locationName(area) : defect.area_id} · {new Date(defect.created_at).toLocaleDateString()}
                    </p>
                    {writable && defect.status === "Draft" && !editor && (
                      <button className="text-sm font-semibold underline" onClick={() => open(defect)}>Edit Draft</button>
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
            <select id="defect-site-area" required disabled={saving} value={editor.areaId} className="block w-full rounded border p-2"
              onChange={(event) => setEditor({ ...editor, areaId: event.target.value })}>
              {areas.filter((area) => area.active || area.id === editor.original?.area_id).map((area) => (
                <option key={area.id} value={area.id}>{locationName(area)}{area.active ? "" : " (inactive)"}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="defect-description">Description</label>
            <textarea id="defect-description" required maxLength={4000} rows={3} disabled={saving} className="block w-full rounded border p-2"
              value={editor.description} onChange={(event) => setEditor({ ...editor, description: event.target.value })} />
          </div>
          {editError && <p role="alert" className="text-red-700">{editError}</p>}
          <div className="flex gap-4">
            <button disabled={saving || !csrfToken} className="rounded-lg bg-slate-900 px-4 py-2 text-white disabled:opacity-50">
              {saving ? "Saving…" : "Save Draft"}
            </button>
            <button type="button" disabled={saving} onClick={() => setEditor(null)}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
}
