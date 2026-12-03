"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { PasswordField } from "./password-field";
import { RetrieveLogo } from "./retrieve-logo";
import { apiRequest } from "../lib/api";

type Stage = "request" | "verify" | "complete";

function signInPathFromQuery() {
  const portal = new URLSearchParams(window.location.search).get("portal");
  if (portal === "STAFF") return "/staff-login";
  if (portal === "ADMIN") return "/admin-login";
  return "/login";
}

export function ForgotPasswordForm() {
  const [stage, setStage] = useState<Stage>("request");
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loginPath, setLoginPath] = useState("/login");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Read the portal query once so the return link points to the right login.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => setLoginPath(signInPathFromQuery()), []);

  async function sendCode(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const response = await apiRequest<{ message: string }>("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(response.message);
      setStage("verify");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not request a reset code.");
    } finally {
      setBusy(false);
    }
  }

  async function submitNewPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    if (password !== confirmPassword) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const response = await apiRequest<{ message: string }>("/api/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ email, otp, new_password: password }),
      });
      setMessage(response.message);
      setStage("complete");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not reset your password.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell narrow-shell">
      <header className="site-header"><RetrieveLogo className="header-retrieve-logo" /></header>
      <section className="auth-card password-reset-card">
        <p className="eyebrow">ACCOUNT RECOVERY</p>
        <h1>{stage === "complete" ? "Password updated" : "Reset your password"}</h1>
        {stage === "request" && <>
          <p className="muted-copy">Enter your registered email. If it belongs to an active Retrieve account, we will send a one-time code.</p>
          <form className="auth-form" onSubmit={(event) => void sendCode(event)}>
            <label htmlFor="reset-email">Registered email</label>
            <input id="reset-email" type="email" autoComplete="email" required maxLength={320} value={email} onChange={(event) => setEmail(event.target.value)} />
            <button className="primary-button" disabled={busy}>{busy ? "Sending code..." : "Send one-time code"}</button>
          </form>
        </>}
        {stage === "verify" && <>
          <p className="muted-copy">Enter the six-digit code sent to <strong>{email}</strong>. The code expires in 10 minutes.</p>
          <form className="auth-form" onSubmit={(event) => void submitNewPassword(event)}>
            <label htmlFor="reset-otp">One-time code</label>
            <input id="reset-otp" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" minLength={6} maxLength={6} required value={otp} onChange={(event) => setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))} />
            <PasswordField id="new-password" label={<>New password <span className="label-hint">(at least 8 characters, including a letter and a number)</span></>} autoComplete="new-password" minLength={8} maxLength={128} required value={password} onChange={(event) => setPassword(event.target.value)} />
            <PasswordField id="confirm-new-password" label="Confirm new password" autoComplete="new-password" minLength={8} maxLength={128} required value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} />
            <button className="primary-button" disabled={busy}>{busy ? "Updating password..." : "Reset password"}</button>
            <button className="forgot-resend-button" type="button" disabled={busy} onClick={() => void sendCode()}>{busy ? "Please wait..." : "Send another code"}</button>
            <button className="forgot-resend-button" type="button" disabled={busy} onClick={() => { setStage("request"); setOtp(""); setMessage(""); setError(""); }}>Use a different email</button>
          </form>
        </>}
        {stage === "complete" && <p className="muted-copy">You can now sign in with your new password.</p>}
        {message && <p className="form-message success-message" role="status">{message}</p>}
        {error && <p className="form-message error-message" role="alert">{error}</p>}
        {stage === "complete"
          ? <p className="auth-footnote"><Link href={loginPath}>Return to sign in</Link></p>
          : <p className="auth-footnote"><Link href={loginPath}>Back to sign in</Link></p>}
      </section>
    </main>
  );
}
