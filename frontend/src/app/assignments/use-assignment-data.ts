import { useEffect, useState } from "react";
import { ApiError } from "../../lib/api";
import { useAuth } from "../../contexts/auth-context";

// Revalidate previously visible assignments when returning from another tab.
export function useAssignmentData<T>(load: (signal: AbortSignal) => Promise<T>, preserveDraft = false) {
  const { user } = useAuth();
  const userId = user?.id;
  const [result, setResult] = useState<{ userId: string; revision: number; data?: T; error?: Error }>();
  const [revision, setRevision] = useState(0);

  function retry() {
    if (!preserveDraft) setResult(undefined);
    setRevision((n) => n + 1);
  }

  useEffect(() => {
    if (!userId) return;
    const controller = new AbortController();
    const { signal } = controller;
    const timer = setTimeout(() => {
      load(signal)
        .then((data) => { if (!signal.aborted) setResult({ userId, revision, data }); })
        .catch((error: unknown) => {
          if (signal.aborted) return;
          const transient = !(error instanceof ApiError) || error.status >= 500 || error.status === 429;
          setResult((previous) => ({
            userId, revision,
            data: preserveDraft && transient && previous?.userId === userId ? previous.data : undefined,
            error: error instanceof Error ? error : new Error("Unable to load assignments."),
          }));
        });
    }, 0);
    function onVisibility() {
      if (document.visibilityState === "visible") {
        controller.abort();
        if (!preserveDraft) setResult(undefined);
        setRevision((n) => n + 1);
      }
    }
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      clearTimeout(timer);
      controller.abort();
    };
  }, [load, revision, userId, preserveDraft]);

  const current = userId && result?.userId === userId ? result : undefined;
  return {
    ...current, retry, refreshing: current?.revision !== revision,
    clear: () => { setResult(undefined); setRevision((n) => n + 1); },
  };
}
