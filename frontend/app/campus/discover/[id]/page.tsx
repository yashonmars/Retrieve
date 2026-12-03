"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { DashboardHeader, useFindlyUser } from "../../../../components/auth";
import { apiRequest } from "../../../../lib/api";

type SafeReport = { id: number; type: "LOST" | "FOUND"; item_name: string; category: string | null; color: string | null; campus_area: string; date: string | null; status: string };

export default function SafeDiscoveryDetailsPage() {
  const { id } = useParams<{ id: string }>();
  const { user, loading, error } = useFindlyUser(["CAMPUS_USER"]);
  const [report, setReport] = useState<SafeReport | null>(null);
  const [claimSummary, setClaimSummary] = useState("");
  const [privateClue, setPrivateClue] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!user || !/^\d+$/.test(id)) return;
    apiRequest<SafeReport>(`/api/archive/reports/${id}`).then(setReport).catch((reason: unknown) => setMessage(reason instanceof Error ? reason.message : "Active report not found."));
  }, [id, user]);

  async function submitClaim(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!report) return; setBusy(true); setMessage("");
    try {
      await apiRequest("/api/claims", { method: "POST", body: JSON.stringify({ report_id: report.id, message: claimSummary, ownership_details: privateClue }) });
      setMessage("Claim submitted to the Lost & Found Office. Staff will verify ownership before arranging any handover.");
      setClaimSummary(""); setPrivateClue("");
    } catch (reason) { setMessage(reason instanceof Error ? reason.message : "Could not submit the claim."); }
    finally { setBusy(false); }
  }

  return <main className="auth-shell narrow-shell"><DashboardHeader user={user} /><div className="dashboard-actions back-actions"><Link className="text-link" href="/campus/discover">← Back to discovery</Link></div>
    {loading ? <p className="empty-state">Checking your account…</p> : error ? <p role="alert" className="notice error-notice">{error}</p> : !report ? <p className="empty-state">{message || "Loading safe report details…"}</p> : <>
      <article className="detail-card safe-discovery-detail"><p className="eyebrow">CAMPUS DISCOVERY · {report.type}</p><h1>{report.item_name}</h1><dl className="detail-fields"><div><dt>Category</dt><dd>{report.category || "Not provided"}</dd></div><div><dt>Color</dt><dd>{report.color || "Not provided"}</dd></div><div><dt>General campus area</dt><dd>{report.campus_area}</dd></div><div><dt>Date</dt><dd>{report.date || "Not provided"}</dd></div><div><dt>Status</dt><dd>{report.status.replaceAll("_", " ")}</dd></div></dl><p className="muted-copy">Reporter identity, photo, exact location, description and private identification details are hidden in campus discovery.</p></article>
      {report.type === "FOUND" && <section className="auth-card claim-submit-card"><p className="eyebrow">OWNERSHIP REVIEW</p><h2>Think this item is yours?</h2><p>Submit a claim for Staff to review. AI or report similarity never approves a claim; Staff verifies ownership in person.</p><form className="auth-form" onSubmit={(event) => void submitClaim(event)}><label>Why do you believe this item is yours?<textarea required minLength={10} maxLength={2000} value={claimSummary} onChange={(event) => setClaimSummary(event.target.value)} /></label><label>Private ownership clue<textarea required minLength={10} maxLength={2000} value={privateClue} onChange={(event) => setPrivateClue(event.target.value)} placeholder="A detail that is not shown publicly. Do not include passwords or identity numbers." /></label><button className="primary-button" disabled={busy}>{busy ? "Submitting…" : "Submit claim for Staff review"}</button></form></section>}
      {message && <p className="notice" role="status">{message}</p>}
    </>}
    <footer className="site-footer">Retrieve · Retrievers</footer></main>;
}
