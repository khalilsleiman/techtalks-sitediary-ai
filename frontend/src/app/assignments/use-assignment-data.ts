import { useEffect, useState } from "react";
import { useAuth } from "../../contexts/auth-context";

// Revalidate previously visible assignments when returning from another tab.
export function useAssignmentData<T>(load: (signal: AbortSignal) => Promise<T>) {
  const { user } = useAuth();
  const userId = user?.id;
  const [result, setResult] = useState<{ userId: string; data?: T; error?: Error }>();
  const [revision, setRevision] = useState(0);

  function retry() {
    setResult(undefined);
    setRevision((n) => n + 1);
  }

  useEffect(() => {
    if (!userId) return;
    const controller = new AbortController();
    const { signal } = controller;
    const timer = setTimeout(() => {
      load(signal)
        .then((data) => { if (!signal.aborted) setResult({ userId, data }); })
        .catch((error: unknown) => {
          if (!signal.aborted) setResult({ userId, error: error instanceof Error ? error : new Error("Unable to load assignments.") });
        });
    }, 0);
    function onVisibility() {
      if (document.visibilityState === "visible") retry();
    }
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      clearTimeout(timer);
      controller.abort();
    };
  }, [load, revision, userId]);

  return { ...(result?.userId === userId ? result : undefined), retry };
}
