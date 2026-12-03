"use client";

import { ReactNode, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AdminSettings,
  AdminEmailStatus,
  AdminSummary,
  AdminUser,
  ApiError,
  apiRequest,
  OwnershipClaim,
  Report,
  ReportStatus,
} from "../lib/api";
import { DashboardCard } from "./dashboard-card";
import { ReportCard } from "./report-card";
import { AdminShell } from "./admin-shell";
import { MatchManagementContent } from "./match-management";
import { ClaimReviewCard } from "./claim-review-card";
import { useFindlyUser } from "./auth";

function ErrorNotice({ message }: { message: string }) {
  return message ? <p className="notice error-notice" role="alert">{message}</p> : null;
}

function EmptyOrLoading({ loading, empty, children }: { loading: boolean; empty: boolean; children?: ReactNode }) {
  if (loading) return <p className="empty-state">Loading owner data...</p>;
  if (empty) return <p className="empty-state">No records to show yet.</p>;
  return children ?? null;
}

function useAdminData<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshId, setRefreshId] = useState(0);
  useEffect(() => {
    let active = true;
    // Route changes should immediately show the loading state.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    apiRequest<T>(path)
      .then((result) => { if (active) { setData(result); setError(""); } })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load this section."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [path, refreshId]);
  return { data, loading, error, refresh: () => setRefreshId((value) => value + 1), setError };
}

function ActivityRows({ rows }: { rows: Activity[] }) {
  return rows.length ? <div className="admin-activity-list">{rows.map((activity) => <article className="admin-activity-row" key={activity.id}>
    <span className="activity-mark" aria-hidden="true">·</span>
    <div><strong>{activity.summary}</strong><p>{activity.actor_name ?? "System"} · {activity.event_type.replaceAll("_", " ").toLowerCase()}</p></div>
    <time>{new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }).format(new Date(activity.created_at))}</time>
  </article>)}</div> : <p className="empty-state">No activity has been recorded yet.</p>;
}

export function AdminOverview() {
  const { data, loading, error } = useAdminData<AdminSummary>("/api/admin/dashboard");
  const metricCards = data ? [
    ["Total users", data.total_users, "metric-open"],
    ["Lost reports", data.total_lost_reports, "metric-lost"],
    ["Found reports", data.total_found_reports, "metric-found"],
    ["Potential matches", data.potential_matches, "metric-matched"],
    ["Successful returns", data.successful_returns, "metric-returned"],
    ["Pending claims", data.pending_claims, "metric-open"],
    ["Active reports", data.active_reports, "metric-open"],
    ["Recovery rate", `${data.recovery_rate}%`, "metric-found"],
  ] as const : [];
  return <AdminShell title="Platform overview" description="A platform-wide view of Retrieve accounts, reports, and item recovery.">
    {error && <ErrorNotice message={error} />}
    {loading ? <p className="empty-state">Loading platform totals...</p> : data && <>
      <div className="admin-stats-grid">{metricCards.map(([label, value, tone]) => <DashboardCard key={label} label={label} value={value} tone={tone} />)}</div>
      <p className="admin-subcounts">Campus accounts: <strong>{data.campus_users}</strong><span>·</span> Office Staff accounts: <strong>{data.office_staff}</strong></p>
      <section className="admin-panel"><div className="reports-heading"><div><p className="eyebrow">PLATFORM ACTIVITY</p><h2>Recent activity</h2></div><a className="text-link" href="/admin/activity">View all logs</a></div><ActivityRows rows={data.recent_activity} /></section>
    </>}
  </AdminShell>;
}

export function AdminUsers() {
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("ALL");
  const [active, setActive] = useState("ALL");
  const query = new URLSearchParams();
  if (search.trim()) query.set("search", search.trim());
  if (role !== "ALL") query.set("role", role);
  if (active !== "ALL") query.set("active", active);
  const suffix = query.toString() ? `?${query}` : "";
  const { data, loading, error, refresh, setError } = useAdminData<AdminUser[]>(`/api/admin/users${suffix}`);

  async function update(user: AdminUser, changes: { role?: string; is_active?: boolean }) {
    setError("");
    try {
      await apiRequest(`/api/admin/users/${user.id}`, { method: "PATCH", body: JSON.stringify(changes) });
      refresh();
    } catch (reason) { setError(reason instanceof ApiError ? reason.message : "Could not update this account."); }
  }

  return <AdminShell title="Users & access" description="Search accounts, check recent sign-in activity, and manage campus or Office Staff access.">
    <div className="admin-filters"><label>Search<input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name or email" /></label><label>Role<select value={role} onChange={(event) => setRole(event.target.value)}><option value="ALL">All roles</option><option value="CAMPUS_USER">Campus user</option><option value="STAFF">Office Staff</option><option value="MAIN_ADMIN">Main Admin</option><option value="SECONDARY_ADMIN">Secondary Admin</option></select></label><label>Account status<select value={active} onChange={(event) => setActive(event.target.value)}><option value="ALL">All accounts</option><option value="true">Active</option><option value="false">Deactivated</option></select></label></div>
    <ErrorNotice message={error} />
    <section className="admin-panel"><div className="reports-heading"><div><p className="eyebrow">ACCOUNT DIRECTORY</p><h2>Retrieve users</h2></div><span className="muted-copy">{data?.length ?? 0} shown</span></div>
      <EmptyOrLoading loading={loading} empty={!data?.length}>{data?.length ? <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>User</th><th>Role</th><th>Last sign-in</th><th>Status</th><th>Actions</th></tr></thead><tbody>{data.map((user) => <tr key={user.id}>
        <td><strong>{user.name}</strong><small>{user.email ?? "No email on this legacy account"}<br />{user.campus_affiliation?.replaceAll("_", " ") ?? ""}</small></td>
        <td>{user.role === "MAIN_ADMIN" || user.role === "SECONDARY_ADMIN" ? "Admin / owner" : <select aria-label={`Role for ${user.name}`} value={user.role} onChange={(event) => void update(user, { role: event.target.value })}><option value="CAMPUS_USER">Campus user</option><option value="STAFF">Office Staff</option></select>}</td>
        <td>{user.last_login_at ? new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "Asia/Kolkata" }).format(new Date(user.last_login_at)) : "Not recorded"}</td>
        <td><span className={`account-state ${user.is_active ? "account-active" : "account-inactive"}`}>{user.is_active ? "Active" : "Deactivated"}</span></td>
        <td>{user.role === "MAIN_ADMIN" || user.role === "SECONDARY_ADMIN" ? <span className="muted-copy">Protected owner</span> : <button className="secondary-button small-button" type="button" onClick={() => void update(user, { is_active: !user.is_active })}>{user.is_active ? "Deactivate" : "Activate"}</button>}</td>
      </tr>)}</tbody></table></div> : null}</EmptyOrLoading>
    </section>
  </AdminShell>;
}

const reportStatuses: ReportStatus[] = ["OPEN", "UNDER_REVIEW", "MATCHED", "CLAIM_PENDING", "CLAIMED", "RETURNED", "CLOSED"];

export function AdminReports({ type }: { type: "LOST" | "FOUND" }) {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const query = new URLSearchParams({ type });
  if (search.trim()) query.set("search", search.trim());
  if (statusFilter !== "ALL") query.set("status", statusFilter);
  const { data, loading, error, refresh, setError } = useAdminData<Report[]>(`/api/admin/reports?${query}`);
  async function changeStatus(report: Report, status: ReportStatus) {
    setError("");
    try {
      await apiRequest(`/api/admin/reports/${report.id}/status`, { method: "PATCH", body: JSON.stringify({ status }) });
      refresh();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not update this report."); }
  }
  const title = type === "LOST" ? "Manage Lost reports" : "Manage Found reports";
  return <AdminShell title={title} description="Review platform reports and update their status from the owner console.">
    <div className="admin-toolbar"><label>Search<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Item, category, brand, or location" /></label><label>Status filter<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="ALL">All statuses</option>{reportStatuses.map((status) => <option key={status} value={status}>{status.replaceAll("_", " ")}</option>)}</select></label><span>{data?.length ?? 0} reports</span></div>
    <ErrorNotice message={error} />
    <EmptyOrLoading loading={loading} empty={!data?.length}>{data?.length ? <div className="admin-report-list">{data.map((report) => <article className="admin-report-row" key={report.id}><ReportCard report={report} /><label className="status-control">Report status<select value={report.status} onChange={(event) => void changeStatus(report, event.target.value as ReportStatus)}>{reportStatuses.map((status) => <option key={status} value={status}>{status.replaceAll("_", " ")}</option>)}</select></label></article>)}</div> : null}</EmptyOrLoading>
  </AdminShell>;
}

export function AdminMatches() {
  return <AdminShell title="Potential matches" description="Review ranked Lost and Found suggestions. A score is not proof of ownership.">
    <MatchManagementContent scope="admin" />
  </AdminShell>;
}
export function AdminClaims() {
  const [filter, setFilter] = useState("ALL");
  const { data, loading, error, refresh } = useAdminData<OwnershipClaim[]>(`/api/admin/claims${filter === "ALL" ? "" : `?status=${filter}`}`);
  return <AdminShell title="Ownership claims" description="Review private claimant details, record human verification checks, and document the decision.">
    <div className="admin-toolbar"><label>Claim state<select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="ALL">All claims</option><option value="PENDING">Pending</option><option value="UNDER_REVIEW">Under review</option><option value="APPROVED">Approved</option><option value="REJECTED">Rejected</option></select></label><span>{data?.length ?? 0} claims</span></div>
    <ErrorNotice message={error} />
    <EmptyOrLoading loading={loading} empty={!data?.length}>{data?.length ? <div className="admin-claim-list">{data.map((claim) => <ClaimReviewCard key={claim.id} claim={claim} apiBase="/api/admin" onUpdated={refresh} />)}</div> : null}</EmptyOrLoading>
  </AdminShell>;
}

type MonthCounts = { month: string; lost: number; found: number; returned: number };
type AnalyticsData = { totals: Record<string, number>; recovery_rate: number; average_resolution_days: number | null; reports_by_month: MonthCounts[]; reports_by_category: { category: string; count: number }[]; category_recovery: { category: string; found: number; returned: number; recovery_rate: number }[]; claims_by_status: { status: string; count: number }[]; matches_by_status: { status: string; count: number }[]; handovers_by_status: { status: string; count: number }[] };

export function AdminAnalytics() {
  const { data, loading, error } = useAdminData<AnalyticsData>("/api/analytics/admin");
  const maxCount = useMemo(() => Math.max(1, ...(data?.reports_by_month.map((month) => Math.max(month.lost, month.found, month.returned)) ?? [1])), [data]);
  return <AdminShell title="Sustainability & recovery" description="Review live platform totals, collection outcomes, and report trends from Retrieve records.">
    <ErrorNotice message={error} />
    {data && <section className="admin-stats-grid" aria-label="Platform metrics">{[["Campus users", data.totals.users], ["Office Staff", data.totals.staff], ["Lost reports", data.totals.lost_reports], ["Found reports", data.totals.found_reports], ["Active reports", data.totals.active_reports], ["Potential matches", data.totals.potential_matches], ["Pending claims", data.totals.claims_pending], ["Pending recoveries", data.totals.pending_recoveries], ["Successful returns", data.totals.returned_items]].map(([label, value]) => <article className="admin-stat-card" key={label}><span>{label}</span><strong>{value}</strong></article>)}</section>}
    {data && <p className="muted-copy admin-definition">Recovery rate: <strong>{data.recovery_rate}%</strong>. {data.average_resolution_days === null ? "Average resolution time will appear after completed returns." : `Average time from Found report to confirmed return: ${data.average_resolution_days} days.`}</p>}
    <section className="admin-panel"><div className="reports-heading"><div><p className="eyebrow">MONTHLY REPORTS</p><h2>Lost, found, and returned items</h2></div></div>
      {loading ? <p className="empty-state">Loading monthly activity...</p> : !data?.reports_by_month.length ? <p className="empty-state">Monthly charts will appear when reports are added.</p> : <div className="admin-chart" role="img" aria-label="Monthly lost, found and returned item counts">{data.reports_by_month.map((month) => <div className="admin-chart-month" key={month.month}>
        <div className="chart-bars"><span className="chart-bar chart-lost" style={{ height: month.lost ? `${Math.max(4, (month.lost / maxCount) * 100)}%` : "0%" }} title={`${month.lost} lost`} /><span className="chart-bar chart-found" style={{ height: month.found ? `${Math.max(4, (month.found / maxCount) * 100)}%` : "0%" }} title={`${month.found} found`} /><span className="chart-bar chart-returned" style={{ height: month.returned ? `${Math.max(4, (month.returned / maxCount) * 100)}%` : "0%" }} title={`${month.returned} returned`} /></div><small>{month.month}</small><span className="chart-values">L {month.lost} · F {month.found} · R {month.returned}</span>
      </div>)}</div>}
      <div className="chart-legend"><span><i className="chart-lost" /> Lost</span><span><i className="chart-found" /> Found</span><span><i className="chart-returned" /> Returned</span></div>
    </section>
    <section className="admin-panel"><h2>Recovery by category</h2>{loading ? <p className="empty-state">Loading category outcomes…</p> : !data?.category_recovery.length ? <p className="empty-state">Category recovery appears when Found reports are added.</p> : <div className="analytics-breakdown">{data.category_recovery.map((item) => <p key={item.category}><span>{item.category} · {item.returned} of {item.found} returned ({item.recovery_rate}%)</span><strong>{item.found}</strong></p>)}</div>}</section>
    <p className="muted-copy admin-definition">Recovery rate is returned Found reports divided by all Found reports. It is a simple tracking measure, not a claim that every unreturned item is unrecovered.</p>
  </AdminShell>;
}

export function AdminActivity() {
  const [limit, setLimit] = useState(100);
  const { data, loading, error } = useAdminData<Activity[]>(`/api/admin/activity?limit=${limit}`);
  return <AdminShell title="Activity & audit logs" description="Review sign-ins, report activity, user access changes, and claim decisions recorded by Retrieve.">
    <div className="admin-toolbar"><span>Recent events</span><label>Show<select value={limit} onChange={(event) => setLimit(Number(event.target.value))}><option value={50}>50 events</option><option value={100}>100 events</option><option value={250}>250 events</option></select></label></div>
    <ErrorNotice message={error} /><section className="admin-panel"><EmptyOrLoading loading={loading} empty={!data?.length}>{data?.length ? <ActivityRows rows={data} /> : null}</EmptyOrLoading></section>
  </AdminShell>;
}

export function AdminSystemSettings() {
  const { data, loading, error, refresh, setError } = useAdminData<AdminSettings>("/api/admin/settings");
  const { data: emailStatus, loading: emailLoading, error: emailError, refresh: refreshEmail } = useAdminData<AdminEmailStatus>("/api/admin/email/status");
  const { user } = useFindlyUser(["MAIN_ADMIN", "SECONDARY_ADMIN"]);
  const [emailBusy, setEmailBusy] = useState(false);
  const [emailMessage, setEmailMessage] = useState("");
  async function toggleRegistration() {
    if (!data) return;
    try { await apiRequest("/api/admin/settings", { method: "PATCH", body: JSON.stringify({ campus_registration_enabled: !data.campus_registration_enabled }) }); refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not update platform settings."); }
  }
  async function sendEmailTest() {
    setEmailBusy(true);
    setEmailMessage("");
    try {
      const result = await apiRequest<{ message: string }>("/api/admin/email/test", { method: "POST" });
      setEmailMessage(result.message);
      refreshEmail();
    } catch (reason) {
      setEmailMessage(reason instanceof Error ? reason.message : "The SMTP test email could not be sent.");
      refreshEmail();
    } finally {
      setEmailBusy(false);
    }
  }
  return <AdminShell title="System settings" description="A safe summary of active Retrieve configuration. Secret values stay in backend environment variables.">
    <ErrorNotice message={error} />
    <section className="admin-panel"><div className="reports-heading"><div><p className="eyebrow">CURRENT CONFIGURATION</p><h2>Runtime details</h2></div></div>
      {loading ? <p className="empty-state">Loading system details...</p> : data && <dl className="admin-settings-list"><div><dt>Application</dt><dd>{data.application_name}</dd></div><div><dt>Database</dt><dd>{data.database}</dd></div><div><dt>Found-item image limit</dt><dd>{data.image_upload_limit_mb} MB</dd></div><div><dt>Accepted image formats</dt><dd>{data.accepted_image_types.join(", ")}</dd></div><div><dt>Campus account registration</dt><dd>{data.campus_registration_enabled ? "Open" : "Closed"} {user?.role === "MAIN_ADMIN" && <button className="secondary-button small-button" onClick={() => void toggleRegistration()}>{data.campus_registration_enabled ? "Close sign-up" : "Open sign-up"}</button>}</dd></div></dl>}
    </section>
    <section className="admin-panel email-admin-panel"><div className="reports-heading"><div><p className="eyebrow">ACCOUNT EMAIL</p><h2>SMTP delivery</h2><p className="muted-copy">Status checks connect securely. A test message goes only to your own verified Admin email.</p></div></div>
      <ErrorNotice message={emailError} />
      {emailLoading ? <p className="empty-state">Checking email configuration...</p> : emailStatus && <>
        <dl className="admin-settings-list">
          <div><dt>Configuration</dt><dd>{emailStatus.configured ? "Configured" : "Not configured"}</dd></div>
          <div><dt>Service availability</dt><dd>{emailStatus.available ? "Available" : emailStatus.status === "NOT_CONFIGURED" ? "Not configured" : `Unavailable${emailStatus.error_code ? ` (${emailStatus.error_code})` : ""}`}</dd></div>
          <div><dt>Sender address</dt><dd>{emailStatus.sender_email ?? "Not set"}</dd></div>
          <div><dt>Last test email</dt><dd>{emailStatus.last_test_status ?? "Not tested"}{emailStatus.last_test_at ? ` · ${new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }).format(new Date(emailStatus.last_test_at))}` : ""}</dd></div>
        </dl>
        <button className="secondary-button small-button" disabled={emailBusy || !user?.email} onClick={() => void sendEmailTest()}>{emailBusy ? "Sending test..." : "Send test email to my verified Admin address"}</button>
        {emailMessage && <p className="form-message" role="status">{emailMessage}</p>}
        <div className="email-delivery-log"><h3>Recent sanitized email delivery log</h3>{emailStatus.delivery_logs.length ? <ul>{emailStatus.delivery_logs.map((entry) => <li key={entry.id}><strong>{entry.status}</strong> · {entry.email_type.replaceAll("_", " ")} · {entry.recipient_hint}{entry.error_code ? ` · ${entry.error_code}` : ""} · {new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }).format(new Date(entry.created_at))}</li>)}</ul> : <p className="muted-copy">No email delivery attempts recorded.</p>}</div>
      </>}
    </section>
    <p className="muted-copy admin-definition">JWT keys and passwords are never shown here. The Main Admin alone can close or reopen campus sign-up.</p>
  </AdminShell>;
}

