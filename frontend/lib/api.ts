// Empty by default so API requests use the same origin and Next.js can proxy
// them to FastAPI. An explicit API URL can still be set for deployments.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

export type Role = "CAMPUS_USER" | "STAFF" | "MAIN_ADMIN" | "SECONDARY_ADMIN";
export type CampusAffiliation = "STUDENT" | "FACULTY" | "HOUSEKEEPING" | "OTHER";
export type ReportType = "LOST" | "FOUND";
export type ReportStatus = "OPEN" | "UNDER_REVIEW" | "MATCHED" | "CLAIM_PENDING" | "CLAIMED" | "RETURNED" | "CLOSED";

export type FoundImageAnalysis = {
  item: string;
  category: string;
  color: string;
  brand: string;
  visible_text: string;
  characteristics: string;
  description: string;
  model: string;
  distinctive_features: string[];
  confidence: {
    item: number;
    category: number;
    color: number;
    brand: number;
    visible_text: number;
    characteristics: number;
    description: number;
    model: number;
    distinctive_features: number;
  };
  overall_confidence: number;
  status: "analyzed" | "low_confidence" | "no_detection";
  message: string;
  analysis_token?: string | null;
};

export type AITextField = { value: string | null; confidence: number };
export type AITextListField = { value: string[]; confidence: number };

export type ReportAIAnalysis = {
  id: number;
  report_id: number;
  item_type: AITextField;
  category: AITextField;
  color: AITextField;
  brand: AITextField;
  model: AITextField;
  visible_text: AITextListField;
  visual_description: AITextField;
  distinctive_features: AITextListField;
  overall_confidence: number;
  provider: string;
  analysis_status: "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";
  created_at: string;
  updated_at: string;
};

export type User = {
  id: number;
  name: string;
  email: string;
  role: Role;
  campus_affiliation: CampusAffiliation | null;
  profile_picture_url: string | null;
  created_at: string;
};

export type AdminUser = Omit<User, "email"> & {
  email: string | null;
  is_active: boolean;
  last_login_at: string | null;
};

export type AdminSummary = {
  total_users: number;
  campus_users: number;
  office_staff: number;
  total_lost_reports: number;
  total_found_reports: number;
  potential_matches: number;
  successful_returns: number;
  pending_claims: number;
  active_reports: number;
  recovery_rate: number;
  recent_activity: Activity[];
};

export type Activity = {
  id: number;
  actor_name: string | null;
  event_type: string;
  target_type: string | null;
  target_id: number | null;
  summary: string;
  created_at: string;
};

export type OwnershipClaim = {
  id: number;
  report_id: number;
  item_name: string;
  claimant_id: number;
  claimant_name: string;
  claimant_email: string | null;
  message: string;
  status: "PENDING" | "UNDER_REVIEW" | "APPROVED" | "REJECTED";
  review_note: string | null;
  evidence_request?: string | null;
  evidence_response?: string | null;
  ownership_details: string | null;
  verification_checks: string[];
  created_at: string;
  updated_at: string;
};

export type MyOwnershipClaim = {
  id: number;
  report_id: number;
  message: string;
  status: OwnershipClaim["status"];
  review_note: string | null;
  evidence_request: string | null;
  evidence_response: string | null;
  ownership_details: string | null;
  created_at: string;
  updated_at: string;
};

export type PotentialMatch = {
  lost_report_id: number;
  found_report_id: number;
  item_name: string;
  category: string | null;
  lost_color: string | null;
  found_color: string | null;
  lost_status: ReportStatus;
  found_status: ReportStatus;
  reason: string;
  status: "SUGGESTED" | "REVIEWED" | "DISMISSED";
  review_status: "POTENTIAL" | "CONFIRMED" | "DISMISSED";
  match_score: number;
  match_level: "VERY_STRONG" | "STRONG" | "POSSIBLE" | "WEAK";
  reasons: string[];
  matching_method: string;
  review_note: string | null;
  lost_report: MatchReportPreview;
  found_report: MatchReportPreview;
  created_at: string | null;
  updated_at: string | null;
};

export type MatchReportPreview = {
  id: number;
  item_name: string;
  category: string | null;
  brand: string | null;
  model: string | null;
  color: string | null;
  description: string | null;
  location: string;
  date_time: string | null;
  image_url: string | null;
  status: ReportStatus;
  created_at: string;
};

export type AdminSettings = {
  application_name: string;
  database: string;
  image_upload_limit_mb: number;
  accepted_image_types: string[];
  campus_registration_enabled: boolean;
};

export type AdminEmailStatus = {
  configured: boolean;
  available: boolean;
  sender_email: string | null;
  status: "READY" | "UNAVAILABLE" | "NOT_CONFIGURED";
  error_code: string | null;
  last_test_status: "SENT" | "FAILED" | null;
  last_test_at: string | null;
  delivery_logs: { id: number; email_type: string; recipient_hint: string; status: "SENT" | "FAILED"; summary: string; error_code: string | null; created_at: string }[];
};

export type Report = {
  id: number;
  user_id: number | null;
  type: ReportType;
  item_name: string;
  category: string | null;
  brand: string | null;
  model: string | null;
  color: string | null;
  description: string | null;
  location: string;
  latitude: number | null;
  longitude: number | null;
  location_accuracy_m: number | null;
  location_source: "DEVICE" | "MANUAL" | null;
  campus_landmark: string | null;
  date_time: string | null;
  image_url: string | null;
  status: ReportStatus;
  reporter_name: string | null;
  ai_analysis: ReportAIAnalysis | null;
  created_at: string;
  updated_at: string;
  can_edit: boolean;
};

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message);
    this.name = "ApiError";
  }
}

export function getAccessToken() {
  return typeof window === "undefined" ? null : window.sessionStorage.getItem("findly_access_token");
}

export function saveAccessToken(token: string) {
  window.sessionStorage.setItem("findly_access_token", token);
}

export function clearAccessToken() {
  window.sessionStorage.removeItem("findly_access_token");
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
  if (init.body && !isFormData && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(`${API_URL}${path}`, { ...init, headers, cache: "no-store" });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof result.detail === "string" ? result.detail : "The request could not be completed.";
    throw new ApiError(detail, response.status);
  }
  return result as T;
}
