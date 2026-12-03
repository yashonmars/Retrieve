"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiRequest, CampusAffiliation } from "../../lib/api";
import { RetrieveLogo } from "../../components/retrieve-logo";
import { PasswordField } from "../../components/password-field";

export default function CampusRegisterPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [campusAffiliation, setCampusAffiliation] = useState<CampusAffiliation>("STUDENT");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    if (password !== confirmPassword) {
      setMessage("The passwords do not match. Please check them and try again.");
      setBusy(false);
      return;
    }
    try {
      const result = await apiRequest<{ message: string; verification_required: boolean; verification_delivery_failed: boolean }>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({ name, email, password, role: "CAMPUS_USER", campus_affiliation: campusAffiliation }),
      });
      const deliveryHint = result.verification_delivery_failed ? "&delivery=retry" : "";
      router.replace(result.verification_required === false ? "/login" : `/verify-email?email=${encodeURIComponent(email.trim())}&portal=CAMPUS_USER${deliveryHint}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not create your campus account.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell narrow-shell vintage-auth-page">
      <header className="site-header vintage-auth-header"><RetrieveLogo className="header-retrieve-logo" /><Link className="header-link" href="/login">Campus sign in</Link></header>
      <section className="auth-card vintage-auth-card register-auth-card">
        <p className="eyebrow">JOIN THE CAMPUS COMMUNITY</p>
        <h1>Create a campus account</h1>
        <p className="muted-copy">Students, faculty, and campus workers can report both lost and found items.</p>
        <form className="auth-form" onSubmit={submit}>
          <label>Your name<input autoComplete="name" required minLength={2} maxLength={120} value={name} onChange={(event) => setName(event.target.value)} /></label>
          <label>Email<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} /></label>
          <div className="register-password-grid">
            <PasswordField id="register-password" label={<>Create a new password <span className="label-hint">(at least 8 characters)</span></>} autoComplete="new-password" minLength={8} maxLength={128} required value={password} onChange={(event) => setPassword(event.target.value)} />
            <PasswordField id="confirm-register-password" label="Confirm password" autoComplete="new-password" minLength={8} maxLength={128} required value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} />
          </div>
          <label>Campus affiliation<select value={campusAffiliation} onChange={(event) => setCampusAffiliation(event.target.value as CampusAffiliation)}><option value="STUDENT">Student</option><option value="FACULTY">Faculty / academic staff</option><option value="HOUSEKEEPING">Housekeeping / facilities worker</option><option value="OTHER">Other campus member</option></select></label>
          <button className="primary-button" disabled={busy}>{busy ? "Creating account..." : "Create campus account"}</button>
          {message && <p className="form-message error-message" role="alert">{message}</p>}
        </form>
        <p className="auth-footnote">Already registered? <Link href="/login">Campus member sign in</Link></p>
      </section>
    </main>
  );
}

