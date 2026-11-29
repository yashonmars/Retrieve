"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DashboardCard } from "../../../components/dashboard-card";
import { StaffShell } from "../../../components/staff-shell";
import { useFindlyUser } from "../../../components/auth";
import { Activity, apiRequest, Report } from "../../../lib/api";

type StaffSummary = {
  lost_reports: number;
  found_reports: number;
  open_reports: number;
  potential_matches: number;
  pending_claims: number;
  returned_items: number;
};

function formattedDate(value: string) {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "Asia/Kolkata" }).format(new Date(value));
}

export default function StaffDashboardPage() {
  const { user, loading: checkingUser, error: authError } = useFindlyUser(["STAFF"]);
  const [summary, setSummary] = useState<StaffSummary | null>(null);
  const [reports, setReports] = useState<Report[]>([]);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [loadingDashboard, setLoadingDashboard] = useState(true);
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!user) return;
    let active = true;
    Promise.all([
      apiRequest<StaffSummary>("/api/staff/dashboard").then((data) => { if (active) setSummary(data); }),
      apiRequest<Report[]>("/api/staff/reports").then((data) => { if (active) setReports(data); }),
      apiRequest<Activity[]>("/api/staff/activity").then((data) => { if (active) setActivity(data); }),
    ])
      .catch((error: unknown) => {
        if (active) setMessage(error instanceof Error ? error.message : "Some Office dashboard information could not be loaded.");
      })
      .finally(() => { if (active) setLoadingDashboard(false); });
    return () => { active = false; };
  }, [user]);

  if (checkingUser || !user) {
    return <main className="auth-shell"><p className="empty-state">{authError || "Checking Office Staff access…"}</p></main>;
  }

  const cards = summary ? [
    ["Lost reports", summary.lost_reports, "metric-lost"],
    ["Found reports", summary.found_reports, "metric-found"],
    ["Open reports", summary.open_reports, "metric-open"],
    ["Items returned", summary.returned_items, "metric-returned"],
  ] as const : [];

  return (
    <StaffShell user={user} title="Office overview" description="See what needs attention and open the right work area.">
      {message && <p className="notice error-notice" role="alert">{message}</p>}

      <section className="admin-stats-grid" aria-label="Lost and Found report totals">
        {loadingDashboard && !summary
          ? <p className="empty-state">Loading Office totals…</p>
          : cards.map(([label, value, tone]) => <DashboardCard key={label} label={label} value={value} tone={tone} />)}
      </section>

      <section className="admin-panel">
        <div className="reports-heading">
          <div><p className="eyebrow">YOUR WORK QUEUE</p><h2>Choose what to review</h2></div>
          <p className="muted-copy">Open the section for the task you need to handle.</p>
        </div>
        <div className="staff-queue-grid">
          <Link className="staff-queue-card" href="/staff/reports">
            <span>Open reports</span><strong>{summary?.open_reports ?? 0}</strong>
            <small>Find reports that have not moved past the Open status.</small>
            <span className="staff-queue-action">Open reports →</span>
          </Link>
          <Link className="staff-queue-card" href="/staff/matches">
            <span>Suggested report pairs</span><strong>{summary?.potential_matches ?? 0}</strong>
            <small>Review suggested Lost and Found report pairs. Confirm them only after checking.</small>
            <span className="staff-queue-action">Review matches →</span>
          </Link>
          <Link className="staff-queue-card" href="/staff/claims">
            <span>Claims in progress</span><strong>{summary?.pending_claims ?? 0}</strong>
            <small>Check the claimant&apos;s information and request evidence when needed.</small>
            <span className="staff-queue-action">Review claims →</span>
          </Link>
          <Link className="staff-queue-card" href="/staff/handovers">
            <span>Item handover</span><strong>›</strong>
            <small>Record an item handover after an ownership claim is approved.</small>
            <span className="staff-queue-action">Open handover →</span>
          </Link>
        </div>
      </section>

      <section className="admin-panel">
        <div className="reports-heading">
          <div><p className="eyebrow">LATEST SUBMISSIONS</p><h2>Recent reports</h2></div>
          <Link className="text-link" href="/staff/reports">View all reports</Link>
        </div>
        {loadingDashboard && reports.length === 0 ? <p className="empty-state">Loading reports…</p> : reports.length === 0 ? <p className="empty-state">No reports have been submitted yet.</p> : (
          <div className="admin-table-wrap">
            <table className="admin-table staff-overview-table">
              <thead><tr><th>Item</th><th>Report type</th><th>Location</th><th>Status</th><th>Submitted</th><th></th></tr></thead>
              <tbody>{reports.slice(0, 6).map((report) => <tr key={report.id}>
                <td><strong>{report.item_name}</strong><small>Report #{report.id}</small></td>
                <td>{report.type === "LOST" ? "Lost" : "Found"}</td>
                <td>{report.location}</td>
                <td><span className={`status-badge status-${report.status.toLowerCase()}`}>{report.status.replaceAll("_", " ")}</span></td>
                <td>{formattedDate(report.created_at)}</td>
                <td><Link className="text-link" href={`/reports/${report.id}`}>Open</Link></td>
              </tr>)}</tbody>
            </table>
          </div>
        )}
      </section>

      <section className="admin-panel">
        <div className="reports-heading">
          <div><p className="eyebrow">OFFICE HISTORY</p><h2>Recent activity</h2></div>
          <Link className="text-link" href="/staff/activity">View activity</Link>
        </div>
        {activity.length === 0 ? <p className="empty-state">{loadingDashboard ? "Loading activity…" : "No Office activity has been recorded yet."}</p> : (
          <div className="admin-activity-list">{activity.slice(0, 5).map((event) => <article className="admin-activity-row" key={event.id}>
            <span className="activity-mark" aria-hidden="true">·</span>
            <div><strong>{event.summary}</strong><p>{event.actor_name ?? "Office staff"} · {event.event_type.replaceAll("_", " ").toLowerCase()}</p></div>
            <time>{formattedDate(event.created_at)}</time>
          </article>)}</div>
        )}
      </section>
    </StaffShell>
  );
}
