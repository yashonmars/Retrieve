"use client";

import Link from "next/link";
import { DashboardHeader, useFindlyUser } from "./auth";
import { ReportForm } from "./report-form";
import { ReportType } from "../lib/api";

export function ReportEntryPage({ type }: { type: ReportType }) {
  const { user, loading, error } = useFindlyUser(["CAMPUS_USER"]);
  const dashboardPath = type === "LOST" ? "/loster" : "/finder";

  return (
    <main className="auth-shell narrow-shell">
      <DashboardHeader user={user} />
      {loading ? <p className="empty-state">Checking your account…</p> : error ? <p className="notice error-notice" role="alert">{error}</p> : user && <>
        <div className="dashboard-actions back-actions"><Link className="text-link" href={dashboardPath}>← Back to dashboard</Link></div>
        <ReportForm type={type} />
      </>}
      <footer className="site-footer">Retrieve · Bennett University Lost &amp; Found</footer>
    </main>
  );
}
