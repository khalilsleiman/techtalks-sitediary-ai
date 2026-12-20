import { useRef, useState } from "react";
import { ApiError, apiRequest } from "../lib/api";
import { useAuth } from "../contexts/auth-context";

type Suggestion = {
  id: string;
  observations: string;
  suggested_category: string | null;
  draft_description: string;
};

type ReviewedDraft = { id: string; description: string; status: string; version: number };

export type SuggestionControls = {
  version: number;
  onAccepted: (defect: ReviewedDraft) => void;
  onReload: () => Promise<void>;
};

export default function DefectSuggestions({ path, photos, version, onAccepted, onReload }: SuggestionControls & {
  path: string; photos: { id: string }[];
}) {
  const { csrfToken } = useAuth();
  const [photoId, setPhotoId] = useState(photos[0].id);
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null);
  const [draftText, setDraftText] = useState("");
  const [pending, setPending] = useState<"generate" | "accepted" | "rejected" | "reload" | null>(null);
  const busy = pending !== null;
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [notice, setNotice] = useState("");
  const submitting = useRef(false);
  const requestKey = useRef<string | null>(null);

  const invalid = !!suggestion && !draftText.trim();

  async function run(action: NonNullable<typeof pending>) {
    if (submitting.current || !csrfToken) return;
    if (action === "accepted" && (conflict || invalid)) return;
    submitting.current = true;
    setPending(action);
    setError("");
    setNotice("");
    try {
      if (action === "reload") {
        await onReload();
        setConflict(false);
        setSuggestion(null);
        setDraftText("");
        requestKey.current = null;
      } else if (action === "generate") {
        requestKey.current ??= crypto.randomUUID();
        const { data } = await apiRequest<Suggestion>(path, {
          method: "POST", csrfToken, requestId: requestKey.current,
          body: JSON.stringify({ photo_id: photoId, expected_version: version }),
        });
        setSuggestion(data);
        setDraftText(data.draft_description);
        requestKey.current = null;
      } else if (suggestion) {
        const { data } = await apiRequest<ReviewedDraft>(`${path}/${suggestion.id}`, {
          method: "PATCH", csrfToken, body: JSON.stringify(action === "accepted"
            ? { decision: action, description: draftText.trim() } : { decision: action }),
        });
        setSuggestion(null);
        setDraftText("");
        if (action === "accepted") {
          onAccepted(data);
        } else {
          setNotice("Suggestion discarded.");
          if (data.version !== version) {
            setConflict(true);
            await onReload();
            setConflict(false);
          }
        }
      }
    } catch (reason) {
      if (reason instanceof ApiError) {
        // A gateway timeout can hide a successful generation. Retry with the same ID.
        if (reason.status < 500 || reason.status === 503) requestKey.current = null;
        if (reason.status === 409) setConflict(true);
        setError(reason.status >= 500
          ? "AI observations are unavailable. Use Edit Draft to continue manually or try again later."
          : reason.message);
      } else {
        setError("Could not reach the server. Retry or continue using Edit Draft.");
      }
    } finally {
      submitting.current = false;
      setPending(null);
    }
  }

  return (
    <details className="mt-3 rounded-lg border border-slate-200 p-3">
      <summary className="cursor-pointer text-sm font-semibold">AI observations (optional)</summary>
      <div className="mt-3 grid min-w-0 gap-3 text-sm" aria-busy={busy}>
        {suggestion ? <>
          <div className="min-w-0 space-y-1 rounded-lg bg-slate-50 p-3 [overflow-wrap:anywhere]">
            <p className="font-semibold">AI observations · Photograph {photos.findIndex((photo) => photo.id === photoId) + 1}</p>
            <p className="whitespace-pre-wrap">{suggestion.observations}</p>
            {suggestion.suggested_category && <p>Suggested category · {suggestion.suggested_category}</p>}
          </div>
          <label className="min-w-0 font-semibold">Suggested draft description
            <textarea className="mt-1 block w-full rounded-lg border border-slate-300 p-2 font-normal"
              rows={3} maxLength={4000} required aria-invalid={invalid}
              disabled={busy} readOnly={conflict} value={draftText}
              onChange={(event) => setDraftText(event.target.value)} />
          </label>
          {invalid && <p role="alert" className="text-red-700">Enter a description before saving.</p>}
          <p>Check the wording against the photograph. Saving updates only the description and keeps this defect in Draft.</p>
          <div className="flex flex-wrap items-center gap-4">
            <button type="button" className="rounded-lg bg-slate-900 px-4 py-2 font-semibold text-white disabled:opacity-50"
              disabled={busy || conflict || !csrfToken || invalid} onClick={() => run("accepted")}>
              {pending === "accepted" ? "Saving…" : "Accept and save draft text"}
            </button>
            <button type="button" className="font-semibold underline disabled:opacity-50"
              disabled={busy || !csrfToken} onClick={() => run("rejected")}>
              {pending === "rejected" ? "Discarding…" : "Discard suggestion"}
            </button>
          </div>
        </> : <>
          <label className="flex flex-wrap items-center gap-2 font-semibold">Inspection photograph
            <select value={photoId} className="rounded border border-slate-300 p-1 font-normal" disabled={busy || conflict}
              onChange={(event) => { setPhotoId(event.target.value); requestKey.current = null; setError(""); setNotice(""); }}>
              {photos.map((photo, index) => <option key={photo.id} value={photo.id}>Photograph {index + 1}</option>)}
            </select>
          </label>
          <p>Generation sends the selected photograph and saved description to OpenAI. Check both for sensitive details first.</p>
          <button type="button" className="justify-self-start rounded-lg bg-slate-900 px-4 py-2 font-semibold text-white disabled:opacity-50"
            disabled={busy || conflict || !csrfToken} onClick={() => run("generate")}>
            {pending === "generate" ? "Generating…" : "Generate observations"}
          </button>
        </>}
        {error && <p role="alert" className="text-red-700">{error}</p>}
        {conflict && <div className="rounded-lg bg-amber-50 p-3 text-amber-950">
          {suggestion && <p className="mb-2">Copy any edits you want to keep. Reloading closes this suggestion.</p>}
          <button type="button" disabled={busy || !csrfToken} className="font-semibold underline" onClick={() => run("reload")}>
            {pending === "reload" ? "Reloading…" : "Reload latest defect"}
          </button>
        </div>}
        {notice && <p role="status">{notice}</p>}
      </div>
    </details>
  );
}
