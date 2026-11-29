"use client";

import { useState } from "react";
import { apiRequest, OwnershipClaim } from "../lib/api";

const reviewChecks = [
  ["ITEM_SPECIFIC_DETAILS_MATCH", "The private item details match the item."],
  ["SUPPORTING_EVIDENCE_REVIEWED", "I reviewed appropriate supporting evidence."],
  ["IN_PERSON_CHECK_COMPLETED", "I completed an in-person check with the claimant."],
] as const;

export function ClaimReviewCard({ claim, apiBase, onUpdated }: { claim: OwnershipClaim; apiBase: "/api/staff" | "/api/admin"; onUpdated: () => void }) {
  const [checks, setChecks] = useState<string[]>(claim.verification_checks ?? []);
  const [note, setNote] = useState(claim.review_note ?? "");
  const [evidenceRequest, setEvidenceRequest] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const isActive = claim.status === "PENDING" || claim.status === "UNDER_REVIEW";
  const ready = checks.includes("ITEM_SPECIFIC_DETAILS_MATCH") && checks.some((check) => check === "SUPPORTING_EVIDENCE_REVIEWED" || check === "IN_PERSON_CHECK_COMPLETED") && note.trim().length >= 10 && Boolean(claim.ownership_details || claim.evidence_response);

  async function review(status: "APPROVED" | "REJECTED" | "UNDER_REVIEW") {
    setBusy(true); setMessage("");
    try {
      await apiRequest(`${apiBase}/claims/${claim.id}`, { method: "PATCH", body: JSON.stringify({ status, review_note: note, verification_checks: checks }) });
      onUpdated();
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not update this claim."); }
    finally { setBusy(false); }
  }

  async function requestEvidence() {
    setBusy(true); setMessage("");
    try {
      await apiRequest(`${apiBase}/claims/${claim.id}/request-evidence`, { method: "POST", body: JSON.stringify({ request: evidenceRequest }) });
      onUpdated();
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not request additional information."); }
    finally { setBusy(false); }
  }

  return <article className="admin-panel admin-claim-card">
    <div className="reports-heading"><div><p className="eyebrow">CLAIM #{claim.id} · FOUND REPORT #{claim.report_id}</p><h2>{claim.item_name}</h2></div><span className={`status-badge status-${claim.status.toLowerCase()}`}>{claim.status.replaceAll("_", " ")}</span></div>
    <p><strong>{claim.claimant_name}</strong>{claim.claimant_email ? ` · ${claim.claimant_email}` : ""}</p>
    <p className="claim-message">Claimant&apos;s explanation: {claim.message}</p>
    <section className="claim-private-details"><h3>Private ownership details</h3><p>{claim.ownership_details || "No private details submitted yet. Request more information before deciding."}</p></section>
    {claim.evidence_request && <p><strong>Requested:</strong> {claim.evidence_request}</p>}
    {claim.evidence_response && <p><strong>Claimant&apos;s response:</strong> {claim.evidence_response}</p>}
    {isActive ? <>
      <fieldset className="claim-checklist"><legend>Human verification checklist</legend><p>Do not use possible-match scores or AI suggestions as proof of ownership.</p>{reviewChecks.map(([value, label]) => <label key={value}><input type="checkbox" checked={checks.includes(value)} onChange={(event) => setChecks((current) => event.target.checked ? [...current, value] : current.filter((item) => item !== value))} />{label}</label>)}</fieldset>
      <label className="claim-note">Decision note<textarea required minLength={10} value={note} onChange={(event) => setNote(event.target.value)} rows={2} maxLength={2000} placeholder="Record what was checked and why the decision was made." /></label>
      <div className="admin-actions"><button className="secondary-button small-button" disabled={busy} onClick={() => void review("UNDER_REVIEW")}>Keep under review</button><button className="primary-button small-button" disabled={busy || !ready} onClick={() => void review("APPROVED")}>Approve after checks</button><button className="secondary-button small-button" disabled={busy || note.trim().length < 10} onClick={() => void review("REJECTED")}>Reject with note</button></div>
      <div className="claim-evidence-request"><label>Ask the claimant for more information<textarea value={evidenceRequest} onChange={(event) => setEvidenceRequest(event.target.value)} minLength={5} maxLength={2000} rows={2} /></label><button className="secondary-button small-button" disabled={busy || evidenceRequest.trim().length < 5} onClick={() => void requestEvidence()}>Request information</button></div>
    </> : <p className="muted-copy">A reviewer recorded this decision. Contact the Lost &amp; Found Office if it needs follow-up.</p>}
    {message && <p className="notice error-notice" role="alert">{message}</p>}
  </article>;
}
