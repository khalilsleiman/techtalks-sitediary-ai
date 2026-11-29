"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, request, errorMessage } from "./api";
import type { Area, User, Project, ProjectDetail } from "./api";

function Login({ onSuccess }: { onSuccess: (user: User) => void }) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      onSuccess(
        await request<User>("/auth/login", {
          email: String(fields.get("email")),
          password: String(fields.get("password")),
        }),
      );
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login panel">
      <h1>Sign in</h1>
      <p>Access your construction projects and site areas.</p>
      <form onSubmit={submit}>
        <label>
          Email
          <input name="email" type="email" autoComplete="username" required />
        </label>
        <label>
          Password
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            required
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <button disabled={busy}>Sign in</button>
      </form>
    </main>
  );
}

function CreateForm({
  projectId,
  onProject,
  onArea,
  onCancel,
}: {
  projectId?: string;
  onProject?: (p: Project) => void;
  onArea?: (a: Area) => void;
  onCancel: () => void;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const key = useRef<string | null>(null);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data: Record<string, string> = {};
    for (const [name, value] of new FormData(event.currentTarget)) {
      const text = String(value).trim();
      if (text) data[name] = text;
    }
    const required = projectId ? "building" : "name";
    if (!data[required]) {
      setError(projectId ? "Enter a building name." : "Enter a project name.");
      return;
    }
    setBusy(true);
    setError("");
    key.current ??= crypto.randomUUID();
    try {
      if (projectId)
        onArea?.(
          await request<Area>(
            "/projects/" + projectId + "/areas",
            data,
            key.current,
          ),
        );
      else onProject?.(await request<Project>("/projects", data, key.current));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      className="entry"
      onSubmit={submit}
      onChange={() => {
        key.current = null;
        setError("");
      }}
    >
      <h3>{projectId ? "New site area" : "New project"}</h3>
      <fieldset disabled={busy}>
        {(projectId
          ? [
              ["building", "Building"],
              ["floor", "Floor (optional)"],
              ["room", "Room (optional)"],
              ["grid_line", "Grid line (optional)"],
            ]
          : [["name", "Project name"]]
        ).map(([name, title], i) => (
          <label key={name}>
            {title}
            <input name={name} required={i === 0} />
          </label>
        ))}
      </fieldset>
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button disabled={busy}>
          {projectId ? "Save area" : "Save project"}
        </button>
        <button
          type="button"
          className="secondary"
          onClick={onCancel}
          disabled={busy}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}

function ProjectView({ project }: { project: Project }) {
  const [detail, setDetail] = useState<ProjectDetail | null>(null),
    [error, setError] = useState(""),
    [adding, setAdding] = useState(false);
  useEffect(() => {
    let active = true;
    request<ProjectDetail>("/projects/" + project.id)
      .then((p) => {
        if (active) setDetail(p);
      })
      .catch((e) => {
        if (active) setError(errorMessage(e));
      });
    return () => {
      active = false;
    };
  }, [project.id]);
  if (error)
    return (
      <section className="panel" role="alert">
        {error}
      </section>
    );
  if (!detail)
    return (
      <section className="panel" role="status">
        Loading project…
      </section>
    );
  return (
    <section className="panel">
      <div className="heading">
        <h2>{detail.name}</h2>
        <span className="status">{detail.status}</span>
      </div>
      <p>
        Created{" "}
        {new Date(detail.created_at).toLocaleDateString(undefined, {
          dateStyle: "medium",
        })}{" "}
        · Your role: {detail.role}
      </p>
      <div className="heading separated">
        <h3>Site areas</h3>
        {detail.role === "engineer" &&
          detail.status === "active" &&
          !adding && (
            <button onClick={() => setAdding(true)}>Add site area</button>
          )}
      </div>
      {adding && (
        <CreateForm
          projectId={detail.id}
          onArea={(area) => {
            setDetail({
              ...detail,
              areas: [...detail.areas, area].sort((a, b) =>
                a.label.localeCompare(b.label),
              ),
            });
            setAdding(false);
          }}
          onCancel={() => setAdding(false)}
        />
      )}
      {detail.areas.length ? (
        <ul className="areas">
          {detail.areas.map((area) => (
            <li key={area.id}>{area.label}</li>
          ))}
        </ul>
      ) : (
        <p>No site areas have been added.</p>
      )}
    </section>
  );
}

function Workspace({ user }: { user: User }) {
  const [projects, setProjects] = useState<Project[] | null>(null),
    [selected, setSelected] = useState(""),
    [error, setError] = useState(""),
    [adding, setAdding] = useState(false);
  useEffect(() => {
    let active = true;
    request<Project[]>("/projects")
      .then((list) => {
        if (active) {
          setProjects(list);
          setSelected(list[0]?.id || "");
        }
      })
      .catch((e) => {
        if (active) setError(errorMessage(e));
      });
    return () => {
      active = false;
    };
  }, []);
  const project = projects?.find((p) => p.id === selected);
  return (
    <main className="workspace">
      <div className="heading title">
        <h1>Projects</h1>
        {projects && user.can_create_projects && !adding && (
          <button onClick={() => setAdding(true)}>Create project</button>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      {adding && (
        <div className="panel">
          <CreateForm
            onProject={(item) => {
              setProjects((current) =>
                [...(current || []), item].sort((a, b) =>
                  a.name.localeCompare(b.name),
                ),
              );
              setSelected(item.id);
              setAdding(false);
            }}
            onCancel={() => setAdding(false)}
          />
        </div>
      )}
      {!projects && !error && <p role="status">Loading projects…</p>}
      {projects?.length === 0 && (
        <p className="panel">You have no projects yet.</p>
      )}
      {projects && projects.length > 0 && (
        <div className="grid">
          <nav className="panel" aria-label="Your projects">
            <h3>Your projects</h3>
            {projects.map((p) => (
              <button
                className="project-link"
                key={p.id}
                aria-current={selected === p.id ? "page" : undefined}
                onClick={() => setSelected(p.id)}
              >
                {p.name}
              </button>
            ))}
          </nav>
          {project && <ProjectView key={project.id} project={project} />}
        </div>
      )}
    </main>
  );
}

export default function Page() {
  const [user, setUser] = useState<User | null | undefined>(undefined),
    [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    request<User>("/auth/session")
      .then((u) => {
        if (active) setUser(u);
      })
      .catch((e) => {
        if (!active) return;
        if (e instanceof ApiError && e.status === 401) setUser(null);
        else setError(errorMessage(e));
      });
    const expire = () => setUser(null);
    window.addEventListener("projects-session-expired", expire);
    return () => {
      active = false;
      window.removeEventListener("projects-session-expired", expire);
    };
  }, []);
  async function logout() {
    try {
      await request("/auth/logout", {});
      setUser(null);
      setError("");
    } catch (e) {
      setError(errorMessage(e));
    }
  }
  return (
    <>
      <header>
        <div className="top">
          <strong>SiteDiary AI</strong>
          {user && (
            <div>
              {user.full_name}{" "}
              <button className="signout" onClick={logout}>
                Sign out
              </button>
            </div>
          )}
        </div>
      </header>
      {error && (
        <p className="workspace" role="alert">
          {error}
        </p>
      )}
      {user ? (
        <Workspace user={user} />
      ) : user === null ? (
        <Login
          onSuccess={(u) => {
            setError("");
            setUser(u);
          }}
        />
      ) : (
        !error && (
          <p role="status" className="workspace">
            Loading…
          </p>
        )
      )}
    </>
  );
}
