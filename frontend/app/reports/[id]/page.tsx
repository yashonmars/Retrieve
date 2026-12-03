"use client";

import Image from "next/image";

import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { DashboardHeader, useFindlyUser } from "../../../components/auth";
import { ReportPhoto } from "../../../components/report-photo";
import { PossibleMatches } from "../../../components/possible-matches";
import { StatusBadge } from "../../../components/status-badge";
import { apiRequest, Report, ReportAIAnalysis, ReportStatus } from "../../../lib/api";

const statuses: ReportStatus[] = ["OPEN", "UNDER_REVIEW", "MATCHED", "CLAIM_PENDING", "CLAIMED", "RETURNED", "CLOSED"];

function formatDate(value: string | null) {
  if (!value) return "Not provided";
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }).format(new Date(value));
}

export default function ReportDetailsPage() {
  const { id } = useParams<{ id: string }>();
  const { user, loading: checkingUser, error: authError } = useFindlyUser();
  const [report, setReport] = useState<Report | null>(null);
  const [loadingReport, setLoadingReport] = useState(true);
  const [message, setMessage] = useState("");
  const [analysisMessage, setAnalysisMessage] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [claimMessage, setClaimMessage] = useState("");
  const [claimSubmitting, setClaimSubmitting] = useState(false);
  const [claimSubmitted, setClaimSubmitted] = useState(false);
  const [claimSummary, setClaimSummary] = useState("");
  const [ownershipDetails, setOwnershipDetails] = useState("");

  useEffect(() => {
    if (!user) return;
    // Reset claim-form state when the selected report changes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setClaimSubmitted(false);
    setClaimMessage("");
    if (!id || !/^\d+$/.test(id)) {
      setMessage("Report not found.");
      setLoadingReport(false);
      return;
    }
    let active = true;
    apiRequest<Report>(`/api/reports/${id}`)
      .then((item) => { if (active) setReport(item); })
      .catch((error: unknown) => { if (active) setMessage(error instanceof Error ? error.message : "Could not load this report."); })
      .finally(() => { if (active) setLoadingReport(false); });
    return () => { active = false; };
  }, [id, user]);

  async function changeStatus(status: ReportStatus) {
    if (!report) return;
    setMessage("");
    try {
      const updated = await apiRequest<Report>(`/api/staff/reports/${report.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      setReport(updated);
      setMessage("Report status updated.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not update the status.");
    }
  }

  async function analyzeImage() {
    if (!report) return;
    setAnalyzing(true);
    setAnalysisMessage("");
    try {
      const result = await apiRequest<ReportAIAnalysis>(`/api/reports/${report.id}/analyze-image`, { method: "POST" });
      setReport((current) => current ? { ...current, ai_analysis: result } : current);
    } catch (error) {
      setAnalysisMessage(error instanceof Error ? error.message : "AI analysis is temporarily unavailable. You can continue manually.");
      try {
        const latest = await apiRequest<Report>(`/api/reports/${report.id}`);
        setReport(latest);
      } catch {
        // Keep the current report visible if the follow-up read is unavailable.
      }
    } finally {
      setAnalyzing(false);
    }
  }

  async function submitClaim(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!report) return;
    setClaimSubmitting(true);
    setClaimMessage("");
    try {
      await apiRequest(`/api/claims`, {
        method: "POST",
        body: JSON.stringify({ report_id: report.id, message: claimSummary, ownership_details: ownershipDetails }),
      });
      setClaimMessage("Your ownership claim was sent to Lost & Found Office Staff for review.");
      setClaimSubmitted(true);
      setReport((current) => current ? { ...current, status: "CLAIM_PENDING" } : current);
      setClaimSummary("");
      setOwnershipDetails("");
    } catch (error) {
      setClaimMessage(error instanceof Error ? error.message : "Could not submit your claim.");
    } finally {
      setClaimSubmitting(false);
    }
  }

  function confidenceLevel(confidence: number) {
    if (confidence >= 0.9) return "High";
    if (confidence >= 0.6) return "Medium";
    return "Low";
  }

  const analysis = report?.ai_analysis;
  const analysisFields: [string, string, number][] = analysis ? [
    ["Item type", analysis.item_type.value ?? "Unknown", analysis.item_type.confidence],
    ["Category", analysis.category.value ?? "Unknown", analysis.category.confidence],
    ["Color", analysis.color.value ?? "Unknown", analysis.color.confidence],
    ["Brand or logo", analysis.brand.value ?? "Unknown", analysis.brand.confidence],
    ["Model", analysis.model.value ?? "Unknown", analysis.model.confidence],
    ["Visible text", analysis.visible_text.value.length ? analysis.visible_text.value.join(", ") : "Not detected", analysis.visible_text.confidence],
    ["Visual description", analysis.visual_description.value ?? "Unknown", analysis.visual_description.confidence],
    ["Distinctive features", analysis.distinctive_features.value.length ? analysis.distinctive_features.value.join(", ") : "Not detected", analysis.distinctive_features.confidence],
  ] : [];

  const dashboardPath = user?.role === "STAFF" ? "/staff" : user?.role === "MAIN_ADMIN" || user?.role === "SECONDARY_ADMIN"
    ? "/admin"
    : report?.type === "LOST" ? "/loster/reports" : report?.type === "FOUND" ? "/finder/reports" : "/campus/dashboard";
  const imageUrl = report?.image_url ?? null;

  return (
    <main className="auth-shell narrow-shell">
      <DashboardHeader user={user} />
      <div className="dashboard-actions back-actions"><Link className="text-link" href={dashboardPath}>← Back to dashboard</Link></div>
      {checkingUser || loadingReport ? <p className="empty-state">Loading report…</p> : authError ? <p className="notice error-notice" role="alert">{authError}</p> : message && !report ? <p className="notice error-notice" role="alert">{message}</p> : report && <article className="detail-card">
        {report.can_edit && <div className="dashboard-actions"><Link className="secondary-button" href={`/reports/${report.id}/edit`}>Edit report</Link></div>}
        <div className="report-card-top"><span className={`type-label type-${report.type.toLowerCase()}`}>{report.type}</span><StatusBadge status={report.status} /></div>
        <h1>{report.item_name}</h1>
        <p className="detail-description">{report.description || "No description provided."}</p>
        <dl className="detail-fields">
          <div><dt>Category</dt><dd>{report.category || "Not provided"}</dd></div>
          <div><dt>Brand</dt><dd>{report.brand || "Not provided"}</dd></div>
          {report.model && <div><dt>Model</dt><dd>{report.model}</dd></div>}
          <div><dt>Color</dt><dd>{report.color || "Not provided"}</dd></div>
          <div><dt>Location</dt><dd>{report.location}</dd></div>
          <div><dt>Date and time</dt><dd>{formatDate(report.date_time)}</dd></div>
          <div><dt>Reported</dt><dd>{formatDate(report.created_at)}</dd></div>
          <div><dt>Last updated</dt><dd>{formatDate(report.updated_at)}</dd></div>
          {report.reporter_name && <div><dt>Reported by</dt><dd>{report.reporter_name}</dd></div>}
          {imageUrl && <div className="report-photo-field"><dt>Item photo</dt><dd>{report.type === "FOUND" ? <ReportPhoto reportId={report.id} itemName={report.item_name} /> : <a href={imageUrl} target="_blank" rel="noreferrer"><Image unoptimized width={480} height={400} style={{ width: "auto", height: "auto" }} referrerPolicy="no-referrer" src={imageUrl} alt={`Photo of ${report.item_name}`} className="report-photo" /></a>}</dd></div>}
        </dl>
        {report.type === "FOUND" && imageUrl && <section className="ai-results report-ai-analysis" aria-live="polite" aria-labelledby="ai-analysis-title">
          <div className="ai-results-heading"><div><p className="eyebrow">COMPUTER VISION</p><h2 id="ai-analysis-title">AI item analysis</h2></div>
            {analysis?.analysis_status === "COMPLETED" && <span className="confidence-pill">Overall {Math.round(analysis.overall_confidence * 100)}%</span>}
          </div>
          <p className="ai-results-message">AI-generated suggestions — please review before using. The Finder and Lost &amp; Found Office remain responsible for the report and any ownership checks.</p>
          {analysis?.analysis_status === "COMPLETED" && <dl className="ai-results-list">
            {analysisFields.map(([label, value, confidence]) => <div key={label}>
              <dt>{label} <span>{confidenceLevel(confidence)} · {Math.round(confidence * 100)}% confidence</span></dt>
              <dd>{value}</dd>
            </div>)}
          </dl>}
          {analysis?.analysis_status === "FAILED" && <p className="notice error-notice">AI analysis is temporarily unavailable. You can continue using the manually entered report details.</p>}
          {analyzing && <p className="ai-loading" role="status">Analyzing item image...</p>}
          {analysisMessage && <p className="notice error-notice" role="alert">{analysisMessage}</p>}
          <button className="secondary-button" type="button" onClick={() => void analyzeImage()} disabled={analyzing}>
            {analyzing ? "Analyzing item image..." : analysis?.analysis_status === "COMPLETED" ? "Analyze Image Again" : analysis?.analysis_status === "FAILED" ? "Retry AI Analysis" : "Analyze Image with AI"}
          </button>
        </section>}
        {user?.role === "STAFF" && <label className="status-control detail-status">Change report status<select value={report.status} onChange={(event) => void changeStatus(event.target.value as ReportStatus)}>{statuses.map((status) => <option key={status} value={status}>{status.replaceAll("_", " ")}</option>)}</select></label>}
        {message && <p className="form-success" role="status">{message}</p>}
      </article>}
      {report && user?.role === "CAMPUS_USER" && <PossibleMatches report={report} />}
      {claimSubmitted && <p className="form-success" role="status">{claimMessage}</p>}
      {report && user?.role === "CAMPUS_USER" && report.type === "FOUND" && report.user_id !== user.id && !claimSubmitted && !["RETURNED", "CLOSED"].includes(report.status) && <section className="auth-card claim-submit-card">
        <p className="eyebrow">OWNERSHIP REVIEW</p><h2>Claim this found item</h2>
        <p>Tell the Lost &amp; Found Office why it belongs to you. Staff will verify your details in person before any handover.</p>
        <p className="muted-copy">Share a private clue only the owner would know. Do not include passwords, card numbers, government ID numbers, or upload copies of identity documents.</p>
        <form className="auth-form" onSubmit={submitClaim}>
          <label>Why do you believe this item is yours?<textarea required minLength={10} maxLength={2000} value={claimSummary} onChange={(event) => setClaimSummary(event.target.value)} /></label>
          <label>Private ownership details<textarea required minLength={10} maxLength={2000} value={ownershipDetails} onChange={(event) => setOwnershipDetails(event.target.value)} placeholder="Describe a hidden mark, contents, or another detail not shown in the public report." /></label>
          <button className="primary-button" disabled={claimSubmitting}>{claimSubmitting ? "Sending claim..." : "Submit ownership claim"}</button>
        </form>
        {claimMessage && <p className={claimMessage.startsWith("Your ownership") ? "form-success" : "notice error-notice"} role="status">{claimMessage}</p>}
      </section>}
      <footer className="site-footer">Retrieve</footer>
    </main>
  );
}
