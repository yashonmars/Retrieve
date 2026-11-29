import { ReportStatus } from "../lib/api";

const labelByStatus: Record<ReportStatus, string> = {
  OPEN: "Open",
  UNDER_REVIEW: "Under review",
  MATCHED: "Matched",
  CLAIM_PENDING: "Claim pending",
  CLAIMED: "Claimed",
  RETURNED: "Returned",
  CLOSED: "Closed",
};

export function StatusBadge({ status }: { status: ReportStatus }) {
  return <span className={`status-badge status-${status.toLowerCase()}`}>{labelByStatus[status]}</span>;
}
