"use client";

import { FormEvent, ReactNode, useEffect, useState } from "react";
import Link from "next/link";
import { apiRequest, OwnershipClaim } from "../lib/api";
import { useFindlyUser } from "./auth";
import { StaffShell } from "./staff-shell";

type HandoverStatus = "PENDING_HANDOVER" | "SCHEDULED" | "HANDED_OVER" | "RETURNED" | "CANCELLED" | "MISSED";
type Handover = { id: number; handover_reference: string | null; claim_id: number | null; report_id: number; item_name: string; claimant_id: number | null; claimant_name: string | null; staff_id: number; staff_name: string | null; recipient_name: string; scheduled_date: string | null; scheduled_time: string | null; location: string | null; status: HandoverStatus; internal_notes: string | null; identity_checked: boolean; created_at: string; updated_at: string; completed_at: string | null };
type Analytics = { totals: Record<string, number>; recovery_rate: number; average_resolution_days: number | null; reports_by_month: { month: string; lost: number; found: number; returned: number }[]; reports_by_category: { category: string; count: number }[]; category_recovery: { category: string; found: number; returned: number; recovery_rate: number }[]; claims_by_status: { status: string; count: number }[]; matches_by_status: { status: string; count: number }[]; handovers_by_status: { status: string; count: number }[] };

function StaffFrame({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  const { user, loading, error } = useFindlyUser(["STAFF"]);
  if (loading || !user) return <main className="auth-shell"><p className="empty-state">{error || "Checking Office Staff access..."}</p></main>;
  return <StaffShell user={user} title={title} description={description}>{children}</StaffShell>;
}

export function StaffHandovers() {
  const [rows, setRows] = useState<Handover[]>([]);
  const [claims, setClaims] = useState<OwnershipClaim[]>([]);
  const [claimId, setClaimId] = useState("");
  const [scheduledDate, setScheduledDate] = useState("");
  const [scheduledTime, setScheduledTime] = useState("");
  const [location, setLocation] = useState("Lost & Found Office");
  const [notes, setNotes] = useState("");
  const [filter, setFilter] = useState("ALL");
  const [identityChecked, setIdentityChecked] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const selected = claims.find((claim) => claim.id === Number(claimId));

  async function load() {
    try {
      const [handoverRows, claimRows] = await Promise.all([
        apiRequest<Handover[]>("/api/staff/handovers"),
        apiRequest<OwnershipClaim[]>("/api/staff/claims"),
      ]);
      setRows(handoverRows);
      const closedOrAbsentClaimIds = new Set(handoverRows.filter((row) => ["HANDED_OVER", "SCHEDULED"].includes(row.status)).map((row) => row.claim_id));
      setClaims(claimRows.filter((claim) => claim.status === "APPROVED" && !closedOrAbsentClaimIds.has(claim.id)));
      setError("");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load collection records."); }
  }

  // Reload the handover table after its filter changes.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void load(); }, [filter]);

  async function schedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    try {
      await apiRequest<Handover>("/api/staff/handovers", { method: "POST", body: JSON.stringify({ claim_id: selected.id, scheduled_date: scheduledDate, scheduled_time: scheduledTime, location, internal_notes: notes || null }) });
      setMessage(`Collection scheduled for ${selected.claimant_name}.`); setClaimId(""); setNotes(""); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not schedule collection."); }
  }

  async function act(row: Handover, action: "confirm" | "cancel" | "mark-missed") {
    if (action === "confirm" && !identityChecked) { setError("Confirm the recipient's identity before recording the handover."); return; }
    const prompt = action === "confirm" ? "Confirm that the item was physically handed to the verified claimant?" : action === "cancel" ? "Cancel this collection schedule?" : "Mark this past collection as missed?";
    if (!window.confirm(prompt)) return;
    try {
      await apiRequest(`/api/staff/handovers/${row.id}/${action}`, { method: "POST", body: JSON.stringify({ recipient_identity_checked: action === "confirm" ? identityChecked : false, internal_notes: null }) });
      setMessage(action === "confirm" ? "Handover recorded; the report is now returned." : action === "cancel" ? "Collection cancelled." : "Collection marked missed.");
      setIdentityChecked(false); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not update collection status."); }
  }

  async function reschedule(row: Handover) {
    const date = window.prompt("New collection date (YYYY-MM-DD)", row.scheduled_date || "");
    if (!date) return;
    const time = window.prompt("New collection time (24-hour, HH:MM)", row.scheduled_time?.slice(0, 5) || "");
    if (!time) return;
    const newLocation = window.prompt("Collection location", row.location || "Lost & Found Office");
    if (!newLocation) return;
    try {
      await apiRequest(`/api/staff/handovers/${row.id}`, { method: "PATCH", body: JSON.stringify({ scheduled_date: date, scheduled_time: time, location: newLocation }) });
      setMessage("Collection rescheduled. The claimant has been notified.");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not reschedule collection."); }
  }

  return <StaffFrame title="Collection handovers" description="Arrange an approved claimant's collection, track changes, and record the in-person handover.">
    {(error || message) && <p className={`notice${error ? " error-notice" : ""}`} role={error ? "alert" : "status"}>{error || message}</p>}
    <section className="admin-panel"><div className="reports-heading"><div><p className="eyebrow">APPROVED OWNERSHIP CLAIM</p><h2>Schedule a collection</h2></div></div>
      {claims.length === 0 ? <p className="empty-state">No approved claims need a collection schedule.</p> : <form className="handover-schedule-form" onSubmit={schedule}>
        <label>Approved claim<select required value={claimId} onChange={(event) => setClaimId(event.target.value)}><option value="">Select a claimant and item</option>{claims.map((claim) => <option key={claim.id} value={claim.id}>Claim #{claim.id} · {claim.item_name} · {claim.claimant_name}</option>)}</select></label>
        {selected && <p className="muted-copy">Recipient: <strong>{selected.claimant_name}</strong> · <Link href={`/reports/${selected.report_id}`}>Open Found report #{selected.report_id}</Link></p>}
        <div className="admin-filters"><label>Date<input type="date" required value={scheduledDate} onChange={(event) => setScheduledDate(event.target.value)} /></label><label>Time<input type="time" required value={scheduledTime} onChange={(event) => setScheduledTime(event.target.value)} /></label><label>Collection location<input required minLength={3} maxLength={180} value={location} onChange={(event) => setLocation(event.target.value)} /></label></div>
        <label>Internal Staff notes (optional)<textarea maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} /></label><button className="primary-button" disabled={!selected}>Schedule collection</button>
      </form>}
    </section>
    <section className="admin-panel"><div className="reports-heading"><div><p className="eyebrow">COLLECTION RECORDS</p><h2>Handover status</h2></div><label>Status<select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="ALL">All</option>{["SCHEDULED", "HANDED_OVER", "CANCELLED", "MISSED", "PENDING_HANDOVER"].map((status) => <option key={status}>{status}</option>)}</select></label></div>
      {rows.filter((row) => filter === "ALL" || row.status === filter).length === 0 ? <p className="empty-state">No collection records for this filter.</p> : <div className="handover-list">{rows.filter((row) => filter === "ALL" || row.status === filter).map((row) => <article className="handover-row" key={row.id}>
        <div className="handover-row-heading"><div><strong>{row.item_name}</strong><p>{row.handover_reference || `Collection #${row.id}`} · Recipient: {row.claimant_name || row.recipient_name}</p></div><span className={`handover-status handover-${row.status.toLowerCase()}`}>{row.status.replaceAll("_", " ")}</span></div>
        <p>{row.scheduled_date ? `${row.scheduled_date} at ${row.scheduled_time?.slice(0, 5) || "time pending"}` : "No schedule set"} · {row.location || "Office location pending"} · <Link href={`/reports/${row.report_id}`}>Found report #{row.report_id}</Link></p>
        {row.internal_notes && <p className="muted-copy">Staff notes: {row.internal_notes}</p>}
        {row.status === "SCHEDULED" && <div className="handover-actions"><label className="handover-identity-check"><input type="checkbox" checked={identityChecked} onChange={(event) => setIdentityChecked(event.target.checked)} />I checked the recipient in person against the approved claimant account.</label><button className="primary-button" onClick={() => void act(row, "confirm")}>Confirm handover</button><button className="secondary-button" onClick={() => void reschedule(row)}>Reschedule</button><button className="secondary-button" onClick={() => void act(row, "cancel")}>Cancel schedule</button><button className="secondary-button" onClick={() => void act(row, "mark-missed")}>Mark missed</button></div>}
        {(["CANCELLED", "MISSED"].includes(row.status)) && <div className="handover-actions"><button className="secondary-button" onClick={() => void reschedule(row)}>Schedule again</button></div>}
      </article>)}</div>}
    </section>
  </StaffFrame>;
}

export function StaffAnalytics() {
  const [data, setData] = useState<Analytics | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { apiRequest<Analytics>("/api/analytics/staff").then(setData).catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Could not load analytics.")); }, []);
  const totals = data?.totals;
  return <StaffFrame title="Operational analytics" description="A live summary of reports, claims, matches, and the collection work handled by the Office.">
    {error && <p className="notice error-notice" role="alert">{error}</p>}
    {!data ? <p className="empty-state">Loading operational metrics...</p> : <>
      <section className="admin-stats-grid" aria-label="Operational totals">{[["Lost reports", totals?.lost_reports], ["Found reports", totals?.found_reports], ["Active reports", totals?.active_reports], ["Possible matches", totals?.potential_matches], ["Pending claims", totals?.claims_pending], ["Pending recoveries", totals?.pending_recoveries], ["Items returned", totals?.returned_items], ["Scheduled collections", totals?.handovers_scheduled], ["Completed handovers", totals?.handovers_completed]].map(([label, value]) => <article className="admin-stat-card" key={label}><span>{label}</span><strong>{value ?? 0}</strong></article>)}</section>
      <section className="admin-panel"><h2>Work status</h2><div className="analytics-breakdown">{[...(data.claims_by_status.map((item) => ({ name: `Claims · ${item.status}`, count: item.count }))), ...(data.handovers_by_status.map((item) => ({ name: `Handovers · ${item.status}`, count: item.count })))].map((item) => <p key={item.name}><span>{item.name}</span><strong>{item.count}</strong></p>)}</div></section>
      <section className="admin-panel"><h2>Recovery by category</h2>{data.category_recovery.length === 0 ? <p className="empty-state">Category recovery appears when Found reports are added.</p> : <div className="analytics-breakdown">{data.category_recovery.map((item) => <p key={item.category}><span>{item.category} · {item.returned} of {item.found} returned ({item.recovery_rate}%)</span><strong>{item.found}</strong></p>)}</div>}</section>
      <section className="admin-panel"><h2>Monthly returns</h2>{data.reports_by_month.length === 0 ? <p className="empty-state">Monthly trends appear after reports and handovers are recorded.</p> : <div className="analytics-breakdown">{data.reports_by_month.map((item) => <p key={item.month}><span>{item.month} · {item.lost} lost · {item.found} found · {item.returned} returned</span><strong>{item.returned}</strong></p>)}</div>}</section>
      <p className="muted-copy">Reported recovery rate: {data.recovery_rate}%. It uses confirmed returned Found reports divided by all Found reports. {data.average_resolution_days === null ? "Average return time will appear after completed handovers." : `Average time from Found report to confirmed return: ${data.average_resolution_days} days.`} Verified returns support SDG 12 (reuse) and SDG 11 (campus community); environmental impact is not estimated.</p>
    </>}
  </StaffFrame>;
}
