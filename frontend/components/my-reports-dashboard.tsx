"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DashboardHeader, useFindlyUser } from "./auth";
import { DashboardCard } from "./dashboard-card";
import { ReportCard } from "./report-card";
import { StatusBadge } from "./status-badge";
import { apiRequest, MyOwnershipClaim, Report, ReportStatus, ReportType } from "../lib/api";

type DashboardView = "dashboard" | "reports";
type RecognitionBadge = { badge_key: "HELPFUL_FINDER" | "CAMPUS_CONTRIBUTOR"; title: string; description: string; awarded_at: string };
type BadgeDefinition = { badge_key: RecognitionBadge["badge_key"]; name: string; description: string };

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "Asia/Kolkata" }).format(new Date(value));
}

export function MyReportsDashboard({ type, view = "dashboard" }: { type?: ReportType; view?: DashboardView }) {
  const { user, loading: checkingUser, error: authError } = useFindlyUser(["CAMPUS_USER"]);
  const [reports, setReports] = useState<Report[]>([]);
  const [loadingReports, setLoadingReports] = useState(true);
  const [message, setMessage] = useState("");
  const [claims, setClaims] = useState<MyOwnershipClaim[]>([]);
  const [evidenceDrafts, setEvidenceDrafts] = useState<Record<number, string>>({});
  const [recognition, setRecognition] = useState<RecognitionBadge[]>([]);
  const [badgeDefinitions, setBadgeDefinitions] = useState<BadgeDefinition[]>([]);
  const reportLabel = type === "LOST" ? "Lost" : type === "FOUND" ? "Found" : "Campus";
  const formPath = type === "LOST" ? "/loster/report" : type === "FOUND" ? "/finder/report" : "/loster/report";
  const listPath = type === "LOST" ? "/loster/reports" : type === "FOUND" ? "/finder/reports" : "/campus/dashboard";
  const detailBasePath = type === "LOST" ? "/loster/reports" : type === "FOUND" ? "/finder/reports" : undefined;
  const headline = view === "reports" ? `My ${reportLabel.toLowerCase()} reports` : type ? `${reportLabel} item dashboard` : "Campus dashboard";
  const openStatuses: ReportStatus[] = ["OPEN", "UNDER_REVIEW"];
  const openReports = reports.filter((report) => openStatuses.includes(report.status)).length;
  const matchedReports = reports.filter((report) => report.status === "MATCHED").length;
  const recentReports = [...reports].sort((first, second) => new Date(second.updated_at).getTime() - new Date(first.updated_at).getTime()).slice(0, 5);

  useEffect(() => {
    if (!user) return;
    let active = true;
    const filter = type ? `?type=${type}` : "";
    apiRequest<Report[]>(`/api/reports/my${filter}`)
      .then((items) => { if (active) setReports(items); })
      .catch((error: unknown) => { if (active) setMessage(error instanceof Error ? error.message : "Could not load reports."); })
      .finally(() => { if (active) setLoadingReports(false); });
    return () => { active = false; };
  }, [type, user]);

  useEffect(() => {
    if (!user || type || view !== "dashboard") return;
    let active = true;
    apiRequest<MyOwnershipClaim[]>("/api/claims/my").then((items) => { if (active) setClaims(items); }).catch(() => undefined);
    apiRequest<RecognitionBadge[]>("/api/recognition/me").then((items) => { if (active) setRecognition(items); }).catch(() => undefined);
    apiRequest<BadgeDefinition[]>("/api/recognition/badges").then((items) => { if (active) setBadgeDefinitions(items); }).catch(() => undefined);
    return () => { active = false; };
  }, [type, user, view]);

  async function submitEvidence(claim: MyOwnershipClaim) {
    const evidence_response = evidenceDrafts[claim.id]?.trim();
    if (!evidence_response) return;
    try {
      await apiRequest(`/api/claims/${claim.id}/evidence`, { method: "PATCH", body: JSON.stringify({ evidence_response }) });
      setClaims((rows) => rows.map((row) => row.id === claim.id ? { ...row, evidence_response, status: "UNDER_REVIEW" } : row));
      setMessage("Additional evidence sent to Lost & Found Office Staff.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not send claim evidence."); }
  }

  return (
    <main className="auth-shell dashboard-shell">
      <DashboardHeader user={user} />
      <section className="dashboard-intro">
        <p className="eyebrow">BENNETT UNIVERSITY · CAMPUS SERVICES</p>
        <h1>{view === "dashboard" && user ? `Welcome, ${user.name}` : headline}</h1>
        {view === "dashboard" && user && <h2 className="dashboard-subtitle">{headline}</h2>}
        <p className="lead">{type === "LOST" ? "Report a missing item and follow its status from your dashboard." : type === "FOUND" ? "Share a found item with the Lost & Found Office and track its progress." : "Use the same campus account to report something you lost or something you found."}</p>
      </section>
      <div className="dashboard-actions">
        <span>{user ? `Signed in as ${user.name}` : "Checking your account..."}</span>
        {type && <div className="dashboard-action-links">
          <Link className="primary-link" href={formPath}>Report {type === "LOST" ? "lost" : "found"} item</Link>
          {view === "dashboard" && <Link className="secondary-link" href={listPath}>My {type === "LOST" ? "lost" : "found"} reports</Link>}
        </div>}
        {!type && <div className="dashboard-action-links">
          <Link className="primary-link" href="/loster/report">Report lost item</Link>
          <Link className="secondary-link" href="/finder/report">Report found item</Link>
        </div>}
      </div>
      {(authError || message) && <p className="notice error-notice" role="alert">{authError || message}</p>}
      {!checkingUser && user && <section className="user-summary-grid" aria-label="Report summary">
        {type ? <>
          <DashboardCard label="Open reports" value={openReports} tone="metric-open" />
          <DashboardCard label="Matched reports" value={matchedReports} tone="metric-matched" />
        </> : <>
          <DashboardCard label="Lost reports" value={reports.filter((report) => report.type === "LOST").length} tone="metric-lost" />
          <DashboardCard label="Found reports" value={reports.filter((report) => report.type === "FOUND").length} tone="metric-found" />
          <DashboardCard label="Open reports" value={reports.filter((report) => openStatuses.includes(report.status)).length} tone="metric-open" />
          <DashboardCard label="Matched reports" value={matchedReports} tone="metric-matched" />
        </>}
      </section>}
      {!checkingUser && user && !type && view === "dashboard" && <section className="auth-card recognition-panel"><div className="reports-heading"><div><p className="eyebrow">CAMPUS CONTRIBUTION</p><h2>Finder recognition</h2></div></div><p className="muted-copy">Badges recognize Found reports that Staff confirmed were returned. They do not affect claim decisions.</p>{recognition.length ? <div className="recognition-badges">{recognition.map((badge) => <article key={badge.badge_key}><span aria-hidden="true">✦</span><div><strong>{badge.title}</strong><p>{badge.description}</p><time dateTime={badge.awarded_at}>{formatDate(badge.awarded_at)}</time></div></article>)}</div> : <p className="empty-state">No badges earned yet. A contribution can be recognized after a Staff-confirmed return.</p>}{badgeDefinitions.length > 0 && <details className="badge-guide"><summary>How badges are earned</summary><ul>{badgeDefinitions.map((badge) => <li key={badge.badge_key}><strong>{badge.name}:</strong> {badge.description}</li>)}</ul></details>}</section>}
      {!checkingUser && user && view === "dashboard" && <section className="user-activity-panel">
        <div className="reports-heading"><div><p className="eyebrow">YOUR LATEST REPORTS</p><h2>Recent activity</h2></div>{type && <Link className="text-link" href={listPath}>View all</Link>}</div>
        {loadingReports ? <p className="empty-state">Loading your reports...</p> : recentReports.length === 0 ? <p className="empty-state">No reports yet. Use an action above to create your first report.</p> : <div className="user-activity-list">{recentReports.map((report) => <article className="user-activity-row" key={report.id}>
          <div><Link href={detailBasePath ? `${detailBasePath}/${report.id}` : `/reports/${report.id}`}><strong>{report.item_name}</strong></Link><p>{report.type} report · {report.location}</p></div>
          <div className="user-activity-meta"><span className={`type-label type-${report.type.toLowerCase()}`}>{report.type}</span><StatusBadge status={report.status} /><time dateTime={report.updated_at}>Updated {formatDate(report.updated_at)}</time></div>
        </article>)}</div>}
      </section>}
      {claims.length > 0 && !type && <section className="auth-card staff-reports-panel"><div className="reports-heading"><div><p className="eyebrow">OWNERSHIP CLAIMS</p><h2>My claims</h2></div></div>{claims.map((claim) => <article className="admin-activity-row" key={claim.id}><div><strong>Found report #{claim.report_id} · {claim.status.replaceAll("_", " ")}</strong><p>{claim.review_note || claim.message}</p><p><strong>Your private ownership details:</strong> {claim.ownership_details || "Not provided"}</p>{claim.evidence_request && <><p><strong>Additional information requested:</strong> {claim.evidence_request}</p>{claim.evidence_response ? <p><strong>Your response:</strong> {claim.evidence_response}</p> : <label>Evidence response<textarea minLength={5} maxLength={2000} value={evidenceDrafts[claim.id] ?? ""} onChange={(event) => setEvidenceDrafts((current) => ({ ...current, [claim.id]: event.target.value }))} /><button className="secondary-button small-button" type="button" onClick={() => void submitEvidence(claim)}>Send evidence</button></label>}</>}</div></article>)}</section>}
      {!authError && view === "reports" && user && (checkingUser || loadingReports ? <p className="empty-state">Loading reports...</p> : reports.length === 0 ? <p className="empty-state large-empty">No {reportLabel.toLowerCase()} reports yet. Use the button above to add your first report.</p> : <section className="report-grid" aria-label={`My ${reportLabel.toLowerCase()} reports`}>{reports.map((report) => <ReportCard key={report.id} report={report} detailsBasePath={detailBasePath} />)}</section>)}
      <footer className="site-footer">Retrieve - Bennett University Lost &amp; Found</footer>
    </main>
  );
}
