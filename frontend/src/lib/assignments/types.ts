// Types that mirror the FastAPI response models in backend/app/schemas.py.

export type DefectStatus =
  | "Draft"
  | "Approved"
  | "Assigned"
  | "Repair submitted"
  | "Rejected"
  | "Closed";

export interface ProjectRef {
  id: string;
  name: string;
}

export interface AreaRef {
  id: string;
  label: string;
}

export interface AssignedDefectItem {
  defect_id: string;
  reference_code: string;
  description: string | null;
  status: DefectStatus;
  needs_action: boolean;
  action_label: string;
  due_date: string; // YYYY-MM-DD
  assigned_at: string; // ISO timestamp
  project: ProjectRef;
  area: AreaRef;
}

export interface DashboardCounts {
  total: number;
  needs_action: number;
  waiting_review: number;
  closed: number;
}

export interface AssignedDefectList {
  items: AssignedDefectItem[];
  counts: DashboardCounts;
}

export interface PhotoRef {
  id: string;
  url: string;
  uploaded_at: string;
}

export interface RepairAttempt {
  submission_id: string;
  attempt_no: number;
  submitted_at: string;
  decision: "Rejected" | "Verified" | null;
  reviewed_at: string | null;
  photos: PhotoRef[];
}

export interface HistoryEntry {
  sequence_no: number;
  previous_status: string | null;
  new_status: string;
  actor_name: string;
  changed_at: string;
}

export interface AssignedDefectDetail extends AssignedDefectItem {
  category: string | null;
  version: number;
  assigned_by_name: string;
  original_photos: PhotoRef[];
  repair_attempts: RepairAttempt[];
  history: HistoryEntry[];
}

export interface ContractorOption {
  user_id: string;
  full_name: string;
  email: string;
}

export interface AssignmentResult {
  assignment_id: string;
  defect_id: string;
  contractor_id: string;
  assigned_by: string;
  assigned_at: string;
  due_date: string;
  kind: "initial" | "reassignment";
  previous_assignment_id: string | null;
  status: DefectStatus;
  version: number;
}

export interface AssignDefectRequest {
  contractor_id: string;
  due_date: string;
  expected_version: number;
}
