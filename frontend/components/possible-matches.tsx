"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiRequest, MatchReportPreview, PotentialMatch, Report } from "../lib/api";

function levelLabel(level: PotentialMatch["match_level"]) {
  return level.replaceAll("_", " ").toLowerCase();
}

function displayValue(value: string | null | undefined) {
  return value?.trim() || "Not provided";
}

function displayDate(value: string | null) {
  if (!value) return "Not provided";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Kolkata",
  }).format(date);
}

function ComparedReport({ title, report }: { title: string; report: Report | MatchReportPreview }) {
  return (
    <section className="match-compared-report" aria-label={title}>
      <h4>{title}</h4>
      <dl>
        <div><dt>Item</dt><dd>{report.item_name}</dd></div>
        <div><dt>Category</dt><dd>{displayValue(report.category)}</dd></div>
        <div><dt>Brand / model</dt><dd>{[report.brand, report.model].filter(Boolean).join(" · ") || "Not provided"}</dd></div>
        <div><dt>Color</dt><dd>{displayValue(report.color)}</dd></div>
        <div><dt>Location</dt><dd>{report.location}</dd></div>
        <div><dt>Date / time</dt><dd>{displayDate(report.date_time)}</dd></div>
        <div className="match-compared-description"><dt>Description</dt><dd>{displayValue(report.description)}</dd></div>
      </dl>
    </section>
  );
}

export function PossibleMatches({ report }: { report: Report }) {
  const [matches, setMatches] = useState<PotentialMatch[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [message, setMessage] = useState("");

  const generate = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setMessage("");
    try {
      const rows = await apiRequest<PotentialMatch[]>(`/api/reports/${report.id}/generate-matches`, { method: "POST" });
      setMatches(rows.filter((row) => row.status !== "DISMISSED"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Possible matches are unavailable right now.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [report.id]);

  // Create the report's initial comparison after the report becomes available.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void generate(); }, [generate]);

  const reportType = report.type;
  return (
    <section className="possible-matches-panel" aria-labelledby="possible-matches-title" aria-live="polite">
      <div className="reports-heading">
        <div><p className="eyebrow">REPORT COMPARISON</p><h2 id="possible-matches-title">Possible {reportType === "LOST" ? "Found reports" : "Lost reports"}</h2></div>
        <button className="secondary-button small-button" type="button" disabled={loading || refreshing} onClick={() => void generate(true)}>
          {refreshing ? "Checking reports…" : "Refresh matches"}
        </button>
      </div>
      <p className="possible-match-note">
        These suggestions compare report details. The score is a similarity rating out of 100, not the chance that someone owns an item. A possible match is not proof of ownership; Staff must verify ownership separately before handover.
      </p>
      {message && <p className="notice error-notice" role="alert">{message} You can keep using your report while matching is unavailable.</p>}
      {loading ? <p className="empty-state">Comparing active reports…</p> : matches.length === 0 ? <p className="empty-state">No possible matches found yet. Check again later as new reports are added.</p> : (
        <div className="possible-match-list">
          {matches.map((match) => {
            const candidate = reportType === "LOST" ? match.found_report : match.lost_report;
            const otherLabel = reportType === "LOST" ? "Possible Found report" : "Possible Lost report";
            return <article className="possible-match-card" key={`${match.lost_report_id}-${match.found_report_id}`}>
              <div className="possible-match-card-heading">
                <div><p className="eyebrow">{otherLabel}</p><h3><Link href={`/reports/${candidate.id}`}>{candidate.item_name}</Link></h3></div>
                <div className="possible-match-score" aria-label={`Similarity score ${match.match_score} out of 100`}>
                  <strong>{match.match_score}<small> / 100</small></strong>
                  <span>{levelLabel(match.match_level)} similarity</span>
                </div>
              </div>
              <div className="match-comparison-grid" aria-label="Compared report details">
                <ComparedReport title="Your report" report={report} />
                <ComparedReport title="Possible other report" report={candidate} />
              </div>
              <div className="possible-match-reasons">
                <strong>Details that contributed to this suggestion</strong>
                {match.reasons.length ? <ul>{match.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul> : <p>{match.reason}</p>}
              </div>
              <div className="possible-match-card-footer"><span className={`status-badge match-${match.status.toLowerCase()}`}>{match.status.toLowerCase()}</span><Link className="text-link" href={`/reports/${candidate.id}`}>View {reportType === "LOST" ? "Found" : "Lost"} report →</Link></div>
              <p className="match-safety-note">This is a computer-generated comparison aid. It does not identify an owner or approve a claim.</p>
            </article>;
          })}
        </div>
      )}
    </section>
  );
}
