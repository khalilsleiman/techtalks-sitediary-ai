"use client";

import DefectSuggestions, { type SuggestionControls } from "./defect-suggestions";
import Image from "next/image";
import { useEffect, useState } from "react";
import { apiRequest, apiUrl } from "../lib/api";

type Photo = { id: string; defect_id: string; uploaded_at: string };

export function PhotoPreview({ url, label }: { url: string; label: string }) {
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  if (failed) {
    return (
      <p role="alert" className="text-sm text-red-700">
        {label} could not be loaded.{" "}
        <button type="button" className="underline" onClick={() => {
          setAttempt((previous) => previous + 1);
          setFailed(false);
        }}>Retry preview</button>
      </p>
    );
  }

  return (
    <a href={url} target="_blank" rel="noreferrer" aria-label={`Open ${label} at full size`}>
      <Image unoptimized width={280} height={180} crossOrigin="use-credentials"
        src={attempt ? `${url}?retry=${attempt}` : url} alt={label}
        className="h-32 w-full rounded-lg border border-slate-200 bg-slate-50 object-contain"
        onError={() => setFailed(true)} />
    </a>
  );
}

export default function InspectionPhotos({ path, reference, suggestions }: { path: string; reference: string; suggestions?: SuggestionControls & { path: string } }) {
  const [photos, setPhotos] = useState<Photo[] | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    apiRequest<Photo[]>(path, { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) setPhotos(data);
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "Unable to load photographs.");
        }
      });
    return () => controller.abort();
  }, [path, attempt]);

  return (
    <section aria-label="Inspection photographs" className="my-4">
      <h4 className="mb-2 text-sm font-semibold">Inspection photographs</h4>
      {error ? <p role="alert" className="text-sm text-red-700">
        {error} <button type="button" className="underline" onClick={() => {
          setError(""); setAttempt((previous) => previous + 1);
        }}>Retry</button>
      </p> : photos === null ? <p role="status">Loading photographsâ€¦</p>
        : photos.length === 0 ? <p className="text-sm text-slate-600">No inspection photographs yet.</p>
        : <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {photos.map((photo, index) => (
            <li key={photo.id}>
              <PhotoPreview url={apiUrl(`/defects/${photo.defect_id}/photos/${photo.id}`)} label={`Inspection photograph ${index + 1} for ${reference}`} />
              <p className="mt-1 text-xs text-slate-600">{new Date(photo.uploaded_at).toLocaleDateString()}</p>
            </li>
          ))}
        </ul>}
      {suggestions && photos && photos.length > 0 && !error && <DefectSuggestions photos={photos} {...suggestions} />}
    </section>
  );
}
