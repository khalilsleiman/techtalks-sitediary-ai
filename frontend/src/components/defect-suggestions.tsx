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
  onReviewed: (defect: ReviewedDraft) => void;
  onReload: () => void;
};

export default function DefectSuggestions({ path, photos, version, onReviewed, onReload }: SuggestionControls & {
  path: string; photos: { id: string }[];
}) {
  const { csrfToken } = useAuth();
  const [photoId, setPhotoId] = useState(photos[0].id);
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null);
  const [draftText, setDraftText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [notice, setNotice] = useState("");
  const submitting = useRef(false);
  const requestKey = useRef<string | null>(null);

  async function run(action: "generate" | "accepted" | "rejected") {
    if (!csrfToken || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (action === "generate") {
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
        setNotice(action === "rejected" ? "Suggestion discarded." : "Draft description saved.");
        onReviewed(data);
      }
    } catch (reason) {
      if (reason instanceof ApiError) {
        requestKey.current = null;
        setConflict(reason.status === 409);
        setError(reason.message);
      } else {
        setError("Could not reach the server. Retry or continue using Edit Draft.");
      }
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return (
    <details className="mt-3 rounded-lg border border-slate-200 p-3">
      <summary className="cursor-pointer text-sm font-semibold">AI observations (optional)</summary>
      <div className="mt-3 grid gap-3 text-sm" aria-busy={busy}>
        {suggestion ? <>
          <p><strong>AI observations</strong> · {suggestion.observations}</p>
          {suggestion.suggested_category && <p>Suggested category · {suggestion.suggested_category}</p>}
          <label>Suggested draft description
            <textarea className="mt-1 block w-full rounded border p-2" rows={3} maxLength={4000}
              disabled={busy} value={draftText} onChange={(event) => setDraftText(event.target.value)} />
          </label>
          <p>Review the wording before saving. The defect will stay in Draft.</p>
          <div className="flex gap-4">
            <button type="button" className="font-semibold underline" disabled={busy || conflict || !csrfToken || !draftText.trim()}
              onClick={() => run("accepted")}>Accept and save draft text</button>
            <button type="button" disabled={busy || !csrfToken} onClick={() => run("rejected")}>Discard suggestion</button>
          </div>
        </> : <>
          <label>Inspection photograph
            <select value={photoId} className="ml-2 rounded border p-1" disabled={busy}
              onChange={(event) => { setPhotoId(event.target.value); requestKey.current = null; }}>
              {photos.map((photo, index) => <option key={photo.id} value={photo.id}>Photograph {index + 1}</option>)}
            </select>
          </label>
          <p>Generate observations by sending the selected photo and saved description to OpenAI.</p>
          <button type="button" className="justify-self-start font-semibold underline" disabled={busy || conflict || !csrfToken}
            onClick={() => run("generate")}>{busy ? "Generating…" : "Generate observations"}</button>
        </>}
        {error && <p role="alert" className="text-red-700">{error}</p>}
        {conflict && <button type="button" className="justify-self-start underline" onClick={() => {
          setConflict(false); setSuggestion(null); setError(""); onReload();
        }}>Reload defect</button>}
        {notice && <p role="status">{notice}</p>}
      </div>
    </details>
  );
}
