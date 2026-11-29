"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DashboardHeader, useFindlyUser } from "./auth";
import { apiRequest } from "../lib/api";

type Notice = {
  id: number;
  title: string;
  message: string;
  notification_type: string;
  related_report_id: number | null;
  related_claim_id: number | null;
  related_handover_id: number | null;
  is_read: boolean;
  created_at: string;
  read_at: string | null;
};

export function NotificationCenter() {
  const { user, loading, error } = useFindlyUser();
  const [items, setItems] = useState<Notice[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!user) return;
    let active = true;
    apiRequest<Notice[]>("/api/notifications").then((result) => { if (active) setItems(result); })
      .catch((reason: unknown) => { if (active) setMessage(reason instanceof Error ? reason.message : "Could not load notifications."); });
    return () => { active = false; };
  }, [user]);

  async function markOneRead(item: Notice) {
    if (item.is_read) return;
    try {
      const updated = await apiRequest<Notice>(`/api/notifications/${item.id}/read`, { method: "PATCH" });
      setItems((current) => current.map((row) => row.id === updated.id ? updated : row));
      window.dispatchEvent(new Event("findly-notifications-updated"));
    } catch (reason) { setMessage(reason instanceof Error ? reason.message : "Could not update notification."); }
  }

  async function markAllRead() {
    setBusy(true);
    try {
      await apiRequest("/api/notifications/read-all", { method: "POST" });
      setItems((current) => current.map((row) => ({ ...row, is_read: true })));
      window.dispatchEvent(new Event("findly-notifications-updated"));
    } catch (reason) { setMessage(reason instanceof Error ? reason.message : "Could not update notifications."); }
    finally { setBusy(false); }
  }

  return <main className="auth-shell dashboard-shell">
    <DashboardHeader user={user} />
    <section className="dashboard-intro"><p className="eyebrow">YOUR ACCOUNT</p><h1>Notifications</h1><p className="lead">Updates about possible matches, ownership claims, collection schedules, and returned items.</p></section>
    <section className="auth-card notification-center">
      <div className="reports-heading"><div><p className="eyebrow">INBOX</p><h2>Your updates</h2></div><button className="secondary-button small-button" disabled={busy || !items.some((item) => !item.is_read)} onClick={() => void markAllRead()}>Mark all as read</button></div>
      {(error || message) && <p className="notice error-notice" role="alert">{error || message}</p>}
      {loading ? <p className="empty-state">Checking your account...</p> : items.length === 0 ? <p className="empty-state">No notifications yet. Updates will appear here when something changes.</p> : <div className="notification-list">{items.map((item) => <article className={`notification-row${item.is_read ? " notification-read" : " notification-unread"}`} key={item.id}>
        <div><div className="notification-title-line"><h3>{item.title}</h3>{!item.is_read && <span className="notification-dot" aria-label="Unread" />}</div><p>{item.message}</p><time dateTime={item.created_at}>{new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }).format(new Date(item.created_at))}</time></div>
        <div className="notification-actions">{item.related_report_id && <Link className="text-link" href={`/reports/${item.related_report_id}`} onClick={() => void markOneRead(item)}>View report</Link>}{item.related_claim_id && <Link className="text-link" href="/campus/dashboard" onClick={() => void markOneRead(item)}>View my claims</Link>}{!item.is_read && <button className="text-button" onClick={() => void markOneRead(item)}>Mark read</button>}</div>
      </article>)}</div>}
    </section>
    <footer className="site-footer">Retrieve · Bennett University Lost &amp; Found</footer>
  </main>;
}
