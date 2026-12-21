"use client";

import { useRef, useState, type FormEvent } from "react";
import { useAuth } from "../contexts/auth-context";
import { apiRequest, ApiError } from "../lib/api";
import type { ProjectListItem, ProjectRole } from "../lib/projects";

type Member = {
  user_id: string;
  full_name: string;
  role: ProjectRole;
  active: boolean;
  version: number;
};

type Action = { kind: "add" } | { kind: "role" | "deactivate"; member: Member };

const button = "rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50";
const primary = "rounded-lg bg-amber-400 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-amber-500 disabled:opacity-50";
const field = "mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 font-normal";

export default function ProjectMembers({ project, refresh, onMembersLoaded }: {
  project: ProjectListItem;
  refresh: () => void;
  onMembersLoaded: () => void;
}) {
  const { user, csrfToken } = useAuth();
  const [members, setMembers] = useState<Member[] | null>(null);
  const [open, setOpen] = useState(false);
  const [action, setAction] = useState<Action | null>(null);
  const [role, setRole] = useState<ProjectRole>("contractor");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const retry = useRef<{ key: string; id: string } | null>(null);
  const path = "/projects/" + encodeURIComponent(project.id) + "/members";
  const writable = project.status === "active";

  function failure(err: unknown) {
    if (err instanceof ApiError) {
      if (err.status === 401) {
        // Re-run session restoration so the auth provider clears stale credentials.
        window.location.reload();
        return;
      }
      if (err.status === 403 || (err.status === 404 && err.message === "Project not found")) {
        setMembers(null);
        refresh();
        return;
      }
      setError(err.status === 422 ? "Check the email address and role." : err.message);
    } else {
      setError("Connection interrupted. Retry the same request or refresh the list.");
    }
  }

  function start(next: Action | null) {
    setAction(next);
    setError("");
    setNotice("");
    retry.current = null;
    setRole(next && next.kind !== "add" && next.member.role === "contractor" ? "engineer" : "contractor");
  }

  async function load() {
    setBusy(true);
    setOpen(true);
    start(null);
    try {
      onMembersLoaded();
      setMembers((await apiRequest<Member[]>(path)).data);
    } catch (err) {
      setMembers(null);
      failure(err);
    } finally {
      setBusy(false);
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!action || busy || !csrfToken) return;
    const adding = action.kind === "add";
    const url = adding ? path : path + "/" + action.member.user_id;
    const body = JSON.stringify(adding
      ? { email: String(new FormData(event.currentTarget).get("email")).trim(), role }
      : { expected_version: action.member.version, ...(action.kind === "role" ? { role } : { active: false }) });
    const key = url + body;
    if (retry.current?.key !== key) retry.current = { key, id: crypto.randomUUID() };
    setBusy(true);
    setError("");
    try {
      const { data } = await apiRequest<Member>(url, {
        method: adding ? "POST" : "PATCH", body, csrfToken, requestId: retry.current.id,
      });
      onMembersLoaded();
      start(null);
      setNotice(data.full_name + (data.active ? " now has the " + data.role + " role." : " no longer has project access."));
      setMembers(null);
      setMembers((await apiRequest<Member[]>(path)).data);
    } catch (err) {
      failure(err);
    } finally {
      setBusy(false);
    }
  }

  if (project.role !== "engineer") return null;
  return (
    <section aria-labelledby="members-title" aria-busy={busy}
      className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 text-slate-900 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="members-title" className="text-xl font-bold">Project members</h2>
          <p className="mt-1 text-sm text-slate-600">{writable ? "Manage access to this project." : "Archived project · Read only"}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {open && members && writable && !action && <button className={primary} disabled={busy} onClick={() => start({ kind: "add" })}>Add member</button>}
          <button className={button} disabled={busy} onClick={load}>{open ? "Refresh list" : "View members"}</button>
          {open && <button className={button} disabled={busy} onClick={() => { setOpen(false); setMembers(null); start(null); }}>Hide</button>}
        </div>
      </div>
      {busy && <p role="status">Updating members…</p>}
      {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</p>}
      {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {action && writable && (
        <form onSubmit={save} className="space-y-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <h3 className="font-semibold">{action.kind === "add" ? "Add or restore a member" :
            action.kind === "role" ? "Change role for " + action.member.full_name : "Deactivate " + action.member.full_name + "?"}</h3>
          {action.kind === "deactivate" ?
            <p className="text-sm">This removes project access. Reassign open defects first. Existing evidence and history will remain.</p> :
            <div className="grid gap-4 sm:grid-cols-2">
              {action.kind === "add" ? <label className="text-sm font-medium">Existing account email
                <input className={field} required type="email" name="email" autoComplete="off" disabled={busy} />
              </label> : <p className="text-sm">Current role <strong className="block capitalize">{action.member.role}</strong></p>}
              <label className="text-sm font-medium">Project role
                <select className={field} disabled={busy} value={role} onChange={e => setRole(e.target.value as ProjectRole)}>
                  <option value="contractor">Contractor</option><option value="engineer">Engineer</option>
                </select>
              </label>
            </div>}
          {action.kind !== "deactivate" && <p className="text-sm">{role === "engineer" ?
            "Engineers can manage members, edit drafts and approve defects." : "Contractors can see only their currently assigned defects."}</p>}
          <div className="flex flex-wrap gap-2">
            <button disabled={busy || !csrfToken || (action.kind === "role" && role === action.member.role)}
              className={action.kind === "deactivate" ? "rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white" : primary}>
              {action.kind === "add" ? "Confirm membership" : action.kind === "role" ? "Confirm role change" : "Confirm deactivation"}
            </button>
            <button type="button" disabled={busy} className={button} onClick={() => start(null)}>Cancel</button>
          </div>
        </form>
      )}
      {members && <ul className="divide-y divide-slate-200 border-t border-slate-200">
        {members.map(m => (
          <li key={m.user_id} className="flex flex-wrap items-center gap-3 py-4 last:pb-0">
            <div className="min-w-0 flex-1 basis-40">
              <p className="break-words font-semibold">{m.full_name}{m.user_id === user?.id && " (you)"}</p>
              <p className="text-sm capitalize text-slate-600">{m.role}</p>
            </div>
            <span className={"rounded-full px-3 py-1 text-xs font-semibold " + (m.active ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-600")}>
              {m.active ? "Active" : "Inactive"}
            </span>
            {writable && m.active && m.user_id !== user?.id && <div className="flex flex-wrap gap-2">
              <button className={button} disabled={busy || !!action} onClick={() => start({ kind: "role", member: m })}>Change role</button>
              <button className={button + " text-red-700"} disabled={busy || !!action} onClick={() => start({ kind: "deactivate", member: m })}>Deactivate</button>
            </div>}
          </li>
        ))}
      </ul>}
    </section>
  );
}
