"use client";

import Link from "next/link";
import { FormEvent, ReactNode, useEffect, useState } from "react";
import { Activity, apiRequest, OwnershipClaim, Report } from "../lib/api";
import { useFindlyUser } from "./auth";
import { StaffShell } from "./staff-shell";
import { MatchManagementContent } from "./match-management";
import { ClaimReviewCard } from "./claim-review-card";

function StaffPage({ title, children }: { title: string; children: ReactNode }) {
  const { user, loading, error } = useFindlyUser(["STAFF"]);
  if (loading || !user) return <main className="auth-shell"><p className="empty-state">{error || "Checking Office Staff accessâ€¦"}</p></main>;
  return <StaffShell user={user} title={title} description="Review and handle campus Lost & Found work.">{children}</StaffShell>;
}

export function StaffMatches() {
  return <StaffPage title="Potential matches"><MatchManagementContent scope="staff" /></StaffPage>;
}
export function StaffClaims() {
  const [rows, setRows] = useState<OwnershipClaim[]>([]);
  const [message, setMessage] = useState("");
  async function load() { try { setRows(await apiRequest<OwnershipClaim[]>("/api/staff/claims")); setMessage(""); } catch (e) { setMessage(e instanceof Error ? e.message : "Could not load claims."); } }
  // Load the queue after the protected page mounts.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void load(); }, []);
  return <StaffPage title="Review ownership claims">
    {message && <p className="notice error-notice" role="alert">{message}</p>}
    {rows.length === 0 && !message && <p className="empty-state">No ownership claims are waiting for review.</p>}
    <div className="admin-claim-list">{rows.map((claim) => <ClaimReviewCard key={claim.id} claim={claim} apiBase="/api/staff" onUpdated={() => void load()} />)}</div>
  </StaffPage>;
}
export function StaffItems() {
  const [items, setItems] = useState<Report[]>([]);
  const [claims, setClaims] = useState<OwnershipClaim[]>([]);
  const [claimId, setClaimId] = useState("");
  const [notes, setNotes] = useState("");
  const [identityChecked, setIdentityChecked] = useState(false);
  const [message, setMessage] = useState("");
  const selectedClaim = claims.find((claim) => claim.id === Number(claimId));
  async function load() {
    try {
      const [reportRows, claimRows] = await Promise.all([
        apiRequest<Report[]>("/api/staff/items"),
        apiRequest<OwnershipClaim[]>("/api/staff/claims"),
      ]);
      setItems(reportRows);
      setClaims(claimRows.filter((claim) => claim.status === "APPROVED"));
      setMessage("");
    } catch (e) { setMessage(e instanceof Error ? e.message : "Could not load handover information."); }
  }
  // Load the handover queue after the protected page mounts.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void load(); }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedClaim || !identityChecked) return;
    try {
      await apiRequest("/api/staff/items/handover", { method: "POST", body: JSON.stringify({ report_id: selectedClaim.report_id, claim_id: selectedClaim.id, recipient_name: selectedClaim.claimant_name, recipient_identity_checked: identityChecked, notes }) });
      setMessage("Handover recorded and item marked returned.");
      setClaimId(""); setNotes(""); setIdentityChecked(false);
      await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : "Could not record handover."); }
  }
  return <StaffPage title="Item handover">
    <section className="admin-panel"><h2>Record a handover</h2>
      <form className="auth-form" onSubmit={submit}>
        <label>Approved claim<select required value={claimId} onChange={(event) => { setClaimId(event.target.value); setIdentityChecked(false); }}><option value="">Choose an approved claim</option>{claims.map((claim) => <option key={claim.id} value={claim.id}>Claim #{claim.id} · {claim.item_name} · {claim.claimant_name}</option>)}</select></label>
        {selectedClaim && <div className="claim-private-details"><p>Found report: #{selectedClaim.report_id}</p><p>Recipient: <strong>{selectedClaim.claimant_name}</strong></p></div>}
        <label>Handover notes<input value={notes} onChange={(event) => setNotes(event.target.value)} maxLength={2000} /></label>
        <label className="handover-identity-check"><input type="checkbox" required checked={identityChecked} onChange={(event) => setIdentityChecked(event.target.checked)} />I checked the recipient in person against the approved claimant account. I did not copy or store an ID number.</label>
        <button className="primary-button" disabled={!selectedClaim || !identityChecked}>Record handover</button>
      </form>
      {message && <p className="notice" role="status">{message}</p>}
      <p className="muted-copy">Handover is available only after a human reviewer approves the claim. The recipient name is taken from the claimant account.</p>
    </section>
    <section className="admin-panel"><h2>Claimed or returned items</h2>{items.map((item) => <p key={item.id}><Link href={`/reports/${item.id}`}>#{item.id} · {item.item_name}</Link> — {item.status}</p>)}</section>
  </StaffPage>;
}
export function StaffActivity() {
  const [events, setEvents] = useState<Activity[]>([]); const [message, setMessage] = useState("");
  useEffect(() => { apiRequest<Activity[]>("/api/staff/activity").then(setEvents).catch((e) => setMessage(e instanceof Error ? e.message : "Could not load activity.")); }, []);
  return <StaffPage title="Lost & Found activity">{message && <p className="notice error-notice">{message}</p>}<section className="admin-panel">{events.map((row) => <p key={row.id}><strong>{row.summary}</strong> Â· {row.event_type.replaceAll("_", " ")}</p>)}</section></StaffPage>;
}
