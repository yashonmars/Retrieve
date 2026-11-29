"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiRequest, AdminUser, Report, ReportStatus } from "../lib/api";
import { useFindlyUser } from "./auth";
import { AdminShell } from "./admin-shell";
import { ReportCard } from "./report-card";
import { PasswordField } from "./password-field";

export function AdminStaff() {
  const [staff, setStaff] = useState<AdminUser[]>([]);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  async function load() { setLoading(true); try { setStaff(await apiRequest<AdminUser[]>("/api/admin/users?role=STAFF")); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not load Staff accounts."); } finally { setLoading(false); } }
  // Load this screen's protected data after it mounts.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void load(); }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setMessage("");
    try { await apiRequest("/api/admin/staff", { method: "POST", body: JSON.stringify({ name, email, password }) }); setName(""); setEmail(""); setPassword(""); setMessage("Staff account created."); await load(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Could not create Staff account."); }
  }
  return <AdminShell title="Manage Office Staff" description="Only Admin can create Lost & Found Office Staff accounts. Staff credentials are set by Admin and can be changed through the account reset process later.">
    <section className="admin-panel"><h2>Create Staff account</h2><form className="auth-form" onSubmit={submit}><label>Name<input minLength={2} required value={name} onChange={(e) => setName(e.target.value)} /></label><label>Office email<input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label><PasswordField id="new-staff-password" label="Temporary password (12+ characters)" minLength={12} required value={password} onChange={(e) => setPassword(e.target.value)} /><button className="primary-button">Create Staff account</button></form>{message && <p className="notice">{message}</p>}</section>
    <section className="admin-panel"><h2>Office Staff accounts</h2>{loading ? <p className="empty-state">Loading Staff accounts…</p> : <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>Name</th><th>Email</th><th>State</th></tr></thead><tbody>{staff.map((user) => <tr key={user.id}><td>{user.name}</td><td>{user.email}</td><td>{user.is_active ? "Active" : "Deactivated"}</td></tr>)}</tbody></table></div>}</section>
  </AdminShell>;
}

export function AdminManagement() {
  const { user, loading } = useFindlyUser(["MAIN_ADMIN"]);
  const [secondary, setSecondary] = useState<AdminUser | null>(null);
  const [message, setMessage] = useState("");
  useEffect(() => { if (user) apiRequest<AdminUser[]>("/api/admin/admin-management").then((rows) => setSecondary(rows.find((row) => row.role === "SECONDARY_ADMIN") ?? null)).catch((error) => setMessage(error instanceof Error ? error.message : "Could not load Admin accounts.")); }, [user]);
  async function setActive(is_active: boolean) { try { const updated = await apiRequest<AdminUser>("/api/admin/admin-management/secondary", { method: "PATCH", body: JSON.stringify({ is_active }) }); setSecondary(updated); setMessage("Secondary Admin account updated."); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not update the account."); } }
  if (loading || !user) return <p className="empty-state">Checking Main Admin access…</p>;
  return <AdminShell title="Admin management" description="The Main Admin can manage the one Secondary Admin account. No other Admin can be created."><section className="admin-panel"><h2>Fixed platform administrators</h2><p>Main Admin identity and platform ownership cannot be changed from this screen.</p><p><strong>Main Admin:</strong> yashonmars@gmail.com</p>{secondary ? <><p><strong>Secondary Admin:</strong> {secondary.email} — {secondary.is_active ? "Active" : "Deactivated"}</p><button className="secondary-button" onClick={() => void setActive(!secondary.is_active)}>{secondary.is_active ? "Deactivate Secondary Admin" : "Activate Secondary Admin"}</button></> : <p>The Secondary Admin account has not been provisioned yet.</p>}{message && <p className="notice">{message}</p>}</section></AdminShell>;
}

export function AdminAllReports() {
  const [reports, setReports] = useState<Report[]>([]);
  const [busy, setBusy] = useState(true);
  const [message, setMessage] = useState("");
  async function load() { setBusy(true); try { setReports(await apiRequest<Report[]>("/api/admin/reports")); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not load reports."); } finally { setBusy(false); } }
  // Load this screen's protected data after it mounts.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void load(); }, []);
  async function changeStatus(id: number, status: ReportStatus) { try { await apiRequest(`/api/admin/reports/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) }); await load(); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not change report status."); } }
  return <AdminShell title="Manage all reports" description="Search and manage Lost and Found reports across the platform.">{message && <p className="notice error-notice">{message}</p>}{busy ? <p className="empty-state">Loading reports…</p> : <div className="admin-report-list">{reports.map((report) => <article className="admin-report-row" key={report.id}><ReportCard report={report} /><label className="status-control">Status<select value={report.status} onChange={(e) => void changeStatus(report.id, e.target.value as ReportStatus)}>{["OPEN", "UNDER_REVIEW", "MATCHED", "CLAIM_PENDING", "CLAIMED", "RETURNED", "CLOSED"].map((status) => <option key={status}>{status}</option>)}</select></label></article>)}</div>}</AdminShell>;
}

export function AdminNotifications() {
  const [rows, setRows] = useState<{ id: number; title: string; message: string; is_active: boolean }[]>([]);
  const [title, setTitle] = useState(""); const [body, setBody] = useState(""); const [message, setMessage] = useState("");
  async function load() { try { setRows(await apiRequest("/api/admin/notifications")); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not load notifications."); } }
  // Load this screen's protected data after it mounts.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void load(); }, []);
  async function create(event: FormEvent<HTMLFormElement>) { event.preventDefault(); try { await apiRequest("/api/admin/notifications", { method: "POST", body: JSON.stringify({ title, message: body }) }); setTitle(""); setBody(""); setMessage("Notification created."); await load(); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not create notification."); } }
  async function toggle(row: { id: number; is_active: boolean }) { try { await apiRequest(`/api/admin/notifications/${row.id}`, { method: "PATCH", body: JSON.stringify({ is_active: !row.is_active }) }); await load(); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not update notification."); } }
  return <AdminShell title="Platform notifications" description="Publish a campus notice or pause one. Only the Main Admin can manage these messages."><section className="admin-panel"><form className="auth-form" onSubmit={create}><label>Title<input required minLength={2} maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} /></label><label>Message<textarea required minLength={2} maxLength={1000} value={body} onChange={(e) => setBody(e.target.value)} /></label><button className="primary-button">Publish notice</button></form></section>{message && <p className="notice">{message}</p>}<section className="admin-panel"><h2>Notices</h2>{rows.map((row) => <article key={row.id} className="admin-activity-row"><div><strong>{row.title}</strong><p>{row.message}</p></div><button className="secondary-button small-button" onClick={() => void toggle(row)}>{row.is_active ? "Pause" : "Publish"}</button></article>)}</section></AdminShell>;
}
