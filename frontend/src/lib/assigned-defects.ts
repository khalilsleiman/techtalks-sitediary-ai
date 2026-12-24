import type { HistoryEvent } from "../components/defect-history";
import { apiRequest } from "./api";

export type AssignedDefect = {
  defect_id: string;
  reference_code: string;
  description: string;
  category: string | null;
  status: string;
  needs_action: boolean;
  action_label: string;
  due_date: string;
  assigned_at: string;
  version: number;
  project: { id: string; name: string };
  area: { id: string; label: string };
};

export type AssignedDefectDetail = AssignedDefect & {
  assignment_id: string;
  contractor_id: string;
  history: HistoryEvent[];
};

export async function getAssignedDefects(signal?: AbortSignal): Promise<AssignedDefect[]> {
  const { data } = await apiRequest<AssignedDefect[]>("/me/assigned-defects", { signal });
  return data;
}

export async function getAssignedDefect(defectId: string, signal?: AbortSignal): Promise<AssignedDefectDetail> {
  const { data } = await apiRequest<AssignedDefectDetail>(
    `/me/assigned-defects/${encodeURIComponent(defectId)}`, { signal },
  );
  if (!Number.isInteger(data.version) || data.version < 1) {
    throw new Error("Unable to load the current defect version.");
  }
  return data;
}

/** "Repair submitted" is shown as "Ready for Inspection" (TDD 7.2). */
export function statusLabel(status: string): string {
  return status === "Repair submitted" ? "Ready for Inspection" : status;
}

export function formatDueDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString(undefined, {
    day: "numeric", month: "short", year: "numeric",
  });
}

export function isOverdue(defect: AssignedDefect): boolean {
  const now = new Date();
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  return defect.needs_action && defect.due_date < today;
}
