import Link from "next/link";
import { Report } from "../lib/api";
import { StatusBadge } from "./status-badge";

function reportDate(report: Report) {
  const value = report.date_time ?? report.created_at;
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "Asia/Kolkata" }).format(new Date(value));
}

function createdDate(report: Report) {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "Asia/Kolkata" }).format(new Date(report.created_at));
}

export function ReportCard({ report, detailsBasePath }: { report: Report; detailsBasePath?: string }) {
  const detailsPath = detailsBasePath ? `${detailsBasePath}/${report.id}` : `/reports/${report.id}`;
  return (
    <article className="report-card-v2">
      <div className="report-card-top"><span className={`type-label type-${report.type.toLowerCase()}`}>{report.type}</span><StatusBadge status={report.status} /></div>
      <Link className="report-card-title" href={detailsPath}>{report.item_name}</Link>
      <p>{report.description || report.category || "Campus lost and found report"}</p>
      <div className="report-card-meta"><span>{report.location}</span><span>{reportDate(report)}</span></div>
      <p className="report-created-date">Reported {createdDate(report)}</p>
      <Link className="text-link" href={detailsPath}>View details <span aria-hidden="true">→</span></Link>
    </article>
  );
}
