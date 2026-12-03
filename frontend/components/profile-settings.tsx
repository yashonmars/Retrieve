"use client";

import { FormEvent, useEffect, useState } from "react";
import { DashboardHeader, useFindlyUser } from "./auth";
import { apiRequest, saveAccessToken } from "../lib/api";
import { PasswordField } from "./password-field";
import { ProfilePicture } from "./profile-picture";

type Profile = { id: number; name: string; email: string; role: string; campus_affiliation: string | null; profile_picture_url: string | null; is_active: boolean; email_verified: boolean };
type Preferences = { in_app_matches: boolean; in_app_claims: boolean; in_app_handovers: boolean; in_app_recovery: boolean; email_matches: boolean; email_claims: boolean; email_handovers: boolean; email_recovery: boolean };
const defaultPreferences: Preferences = { in_app_matches: true, in_app_claims: true, in_app_handovers: true, in_app_recovery: true, email_matches: false, email_claims: false, email_handovers: false, email_recovery: false };

export function ProfileSettings() {
  const { user, loading, error } = useFindlyUser(["CAMPUS_USER"]);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [preferences, setPreferences] = useState<Preferences>(defaultPreferences);
  const [name, setName] = useState("");
  const [affiliation, setAffiliation] = useState<string | null>(null);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!user) return;
    Promise.all([
      apiRequest<Profile>("/api/profile"),
      apiRequest<Preferences>("/api/profile/notifications"),
    ]).then(([details, choices]) => { setProfile(details); setName(details.name); setAffiliation(details.campus_affiliation); setPreferences(choices); })
      .catch((reason: unknown) => setMessage(reason instanceof Error ? reason.message : "Could not load settings."));
  }, [user]);

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setMessage("");
    try { const updated = await apiRequest<Profile>("/api/profile", { method: "PATCH", body: JSON.stringify({ name, campus_affiliation: affiliation }) }); setProfile(updated); setMessage("Profile details saved."); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "Could not save profile."); }
    finally { setBusy(false); }
  }

  async function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setMessage("");
    if (newPassword !== confirmNewPassword) { setMessage("The new passwords do not match."); setBusy(false); return; }
    try { const session = await apiRequest<{ access_token: string }>("/api/profile/password", { method: "POST", body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) }); saveAccessToken(session.access_token); setCurrentPassword(""); setNewPassword(""); setConfirmNewPassword(""); setMessage("Password updated. Other signed-in sessions have been invalidated."); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "Could not change password."); }
    finally { setBusy(false); }
  }

  async function savePreferences(next: Preferences) {
    setPreferences(next);
    try { const saved = await apiRequest<Preferences>("/api/profile/notifications", { method: "PUT", body: JSON.stringify(next) }); setPreferences(saved); setMessage("Notification preferences saved."); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "Could not save preferences."); }
  }

  if (loading) return <main className="auth-shell"><DashboardHeader user={user} /><p className="empty-state">Checking your account…</p></main>;
  return <main className="auth-shell"><DashboardHeader user={user} />{error ? <p className="notice error-notice">{error}</p> : <section className="form-panel-v2 profile-settings">
    <p className="eyebrow">ACCOUNT SETTINGS</p><h1>Your profile</h1><p className="muted-copy">Manage your campus account and how Retrieve contacts you.</p>
    {profile && <p className="profile-account-state">{profile.campus_affiliation ?? "Campus member"} · Account {profile.is_active ? "active" : "inactive"} · Email {profile.email_verified ? "verified" : "not verified"}</p>}
    {profile && <ProfilePicture userId={profile.id} name={profile.name} pictureUrl={profile.profile_picture_url} showLabel />}
    <form className="report-form-v2" onSubmit={(event) => void saveProfile(event)}>
      <label>Name<input required minLength={2} maxLength={120} value={name} onChange={(event) => setName(event.target.value)} /></label>
      <label>Campus affiliation<select value={affiliation ?? "OTHER"} onChange={(event) => setAffiliation(event.target.value)}><option value="STUDENT">Student</option><option value="FACULTY">Faculty / academic staff</option><option value="HOUSEKEEPING">Housekeeping / facilities</option><option value="OTHER">Other campus member</option></select></label>
      <label>Email<input value={profile?.email ?? ""} readOnly /><small>Email changes require a separate re-verification flow.</small></label>
      <label>Account type<input value={profile?.role ?? ""} readOnly /></label>
      <button className="primary-button" disabled={busy}>Save profile</button>
    </form>
    <h2>Change password</h2><form className="report-form-v2" onSubmit={(event) => void savePassword(event)}>
      <label>Current password<input type="password" autoComplete="current-password" required value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} /></label>
      <PasswordField id="profile-new-password" label={<>New password <small>At least 8 characters, including a letter and a number.</small></>} autoComplete="new-password" minLength={8} maxLength={128} required value={newPassword} onChange={(event) => setNewPassword(event.target.value)} />
      <PasswordField id="profile-confirm-password" label="Confirm new password" autoComplete="new-password" minLength={8} maxLength={128} required value={confirmNewPassword} onChange={(event) => setConfirmNewPassword(event.target.value)} />
      <button className="secondary-button" disabled={busy}>Update password</button>
    </form>
    <h2>Notifications</h2><p>In-app messages stay enabled by default. Email updates are optional and contain no ownership evidence.</p>
    <div className="notification-preference-list">{(["matches", "claims", "handovers", "recovery"] as const).map((kind) => <div className="notification-preference-row" key={kind}><strong>{kind === "matches" ? "Potential matches" : kind === "claims" ? "Claim updates" : kind === "handovers" ? "Handover updates" : "Successful recovery"}</strong><label><input type="checkbox" checked={preferences[`in_app_${kind}`]} onChange={(event) => void savePreferences({ ...preferences, [`in_app_${kind}`]: event.target.checked })} /> In app</label><label><input type="checkbox" checked={preferences[`email_${kind}`]} onChange={(event) => void savePreferences({ ...preferences, [`email_${kind}`]: event.target.checked })} /> Email</label></div>)}</div>
    {message && <p className="notice" role="status">{message}</p>}
  </section>}<footer className="site-footer">Retrieve · Retrievers</footer></main>;
}
