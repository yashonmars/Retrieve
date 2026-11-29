"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiRequest, PotentialMatch } from "../lib/api";

type ReviewDecision = { key: string; status: "REVIEWED" | "DISMISSED" } | null;

export function MatchManagementContent({ scope }: { scope: "staff" | "admin" }) {
  const [rows, setRows] = useState<PotentialMatch[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyPair, setBusyPair] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [decision, setDecision] = useState<ReviewDecision>(null);
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});
  const path = scope === "admin" ? "/api/admin/matches" : "/api/staff/matches";

  const load = useCallback(async () => {
    setMessage("");
    try {
      setRows(await apiRequest<PotentialMatch[]>(path));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not load possible matches.");
    } finally {
      setLoading(false);
    }
  }, [path]);

  // Reload the list when the Staff/Admin API scope changes.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void load(); }, [load]);

  async function setStatus(match: PotentialMatch, status: PotentialMatch["status"], reviewNote?: string) {
    const key = `${match.lost_report_id}-${match.found_report_id}`;
    setBusyPair(key);
    setMessage("");
    try {
      await apiRequest(`${path}/${match.lost_report_id}/${match.found_report_id}`, {
        method: "PATCH",
        body: JSON.stringify({ status, review_note: reviewNote?.trim() || undefined }),
      });
      setDecision(null);
      setNoteDrafts((current) => ({ ...current, [key]: "" }));
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not update this suggestion.");
    } finally {
      setBusyPair(null);
    }
  }

  return <>
    <p className="notice admin-info-notice">The score ranks how similar two reports are. It is not an ownership probability. Staff must verify ownership separately before any handover.</p>
    {message && <p className="notice error-notice" role="alert">{message}</p>}
    <section className="admin-panel">
      {loading ? <p className="empty-state">Comparing active Lost and Found reports…</p> : rows.length === 0 ? <p className="empty-state">No possible matches found yet. New reports may create suggestions later.</p> : (
        <div className="admin-table-wrap">
          <table className="admin-table match-management-table">
            <thead><tr><th>Lost report</th><th>Found report</th><th>Similarity</th><th>Details that matched</th><th>Review</th><th>Actions</th></tr></thead>
            <tbody>{rows.map((match) => {
              const key = `${match.lost_report_id}-${match.found_report_id}`;
              const decisionStatus = decision?.key === key ? decision.status : null;
              return <tr key={key}>
                <td><Link href={`/reports/${match.lost_report.id}`}>#{match.lost_report_id} · {match.lost_report.item_name}</Link><small>{match.lost_report.location}</small></td>
                <td><Link href={`/reports/${match.found_report.id}`}>#{match.found_report_id} · {match.found_report.item_name}</Link><small>{match.found_report.location}</small></td>
                <td><strong>{match.match_score} / 100</strong><small>{match.match_level.replaceAll("_", " ").toLowerCase()} similarity</small></td>
                <td>{match.reasons.length ? <ul className="match-reasons">{match.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul> : match.reason}<small>Method: {match.matching_method}</small></td>
                <td>
                  <span className={`status-badge match-${match.status.toLowerCase()}`}>{match.status.toLowerCase()}</span>
                  <small>{match.created_at ? new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "Asia/Kolkata" }).format(new Date(match.created_at)) : "Not saved yet"}</small>
                  {match.review_note && <p className="match-staff-note"><strong>Staff note:</strong> {match.review_note}</p>}
                </td>
                <td><div className="admin-actions match-review-actions">
                  {decisionStatus ? <div className="match-review-editor">
                    <label htmlFor={`match-note-${key}`}>{decisionStatus === "DISMISSED" ? "Why are you dismissing this suggestion?" : "What did you review?"} <span>(optional)</span></label>
                    <textarea id={`match-note-${key}`} maxLength={300} rows={3} value={noteDrafts[key] ?? ""} onChange={(event) => setNoteDrafts((current) => ({ ...current, [key]: event.target.value }))} placeholder="Example: checked report details; ask Finder for another detail." />
                    <small>Keep this note brief. Do not record private ownership evidence here.</small>
                    <button className="secondary-button small-button" disabled={busyPair === key} onClick={() => void setStatus(match, decisionStatus, noteDrafts[key] ?? "")}>{busyPair === key ? "Saving…" : decisionStatus === "DISMISSED" ? "Save dismissal" : "Save review"}</button>
                    <button className="text-link" disabled={busyPair === key} onClick={() => setDecision(null)}>Cancel</button>
                  </div> : <>
                    {match.status === "SUGGESTED" && <>
                      <button className="secondary-button small-button" disabled={busyPair === key} onClick={() => { setNoteDrafts((current) => ({ ...current, [key]: "" })); setDecision({ key, status: "REVIEWED" }); }}>Mark reviewed</button>
                      <button className="secondary-button small-button" disabled={busyPair === key} onClick={() => { setNoteDrafts((current) => ({ ...current, [key]: "" })); setDecision({ key, status: "DISMISSED" }); }}>Dismiss</button>
                    </>}
                    {match.status !== "SUGGESTED" && <button className="text-link" disabled={busyPair === key} onClick={() => void setStatus(match, "SUGGESTED")}>Return to suggested</button>}
                    {match.status !== "SUGGESTED" && <button className="text-link" disabled={busyPair === key} onClick={() => { setNoteDrafts((current) => ({ ...current, [key]: match.review_note ?? current[key] ?? "" })); setDecision({ key, status: match.status === "DISMISSED" ? "DISMISSED" : "REVIEWED" }); }}>Edit review note</button>}
                  </>}
                </div></td>
              </tr>;
            })}</tbody>
          </table>
        </div>
      )}
    </section>
  </>;
}
