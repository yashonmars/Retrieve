"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { apiRequest } from "../lib/api";
import { RetrieveLogo } from "./retrieve-logo";

function signInPath(portal: string | null) {
  if (portal === "STAFF") return "/staff-login";
  if (portal === "ADMIN") return "/admin-login";
  return "/login";
}

export function VerifyEmailForm() {
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [loginPath, setLoginPath] = useState("/login");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [verified, setVerified] = useState(false);
  const [deliveryRetryHint, setDeliveryRetryHint] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    // Seed the form from the verification link's query parameters.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setEmail(query.get("email") ?? "");
    setLoginPath(signInPath(query.get("portal")));
    setDeliveryRetryHint(query.get("delivery") === "retry");
  }, []);

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const response = await apiRequest<{ message: string }>("/api/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ email, otp }),
      });
      setMessage(response.message);
      setVerified(true);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not verify this email address.");
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const response = await apiRequest<{ message: string }>("/api/auth/resend-verification", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(response.message);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not request another code.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell narrow-shell">
      <header className="site-header"><RetrieveLogo className="header-retrieve-logo" /></header>
      <section className="auth-card password-reset-card">
        <p className="eyebrow">EMAIL VERIFICATION</p>
        <h1>{verified ? "Email verified" : "Verify your email"}</h1>
        <p className="muted-copy">Enter the six-digit code sent to your registered email. The code expires in 10 minutes.</p>
        {deliveryRetryHint && !verified && <p className="form-message error-message" role="status">The first email could not be delivered. You can request another code below; please wait 60 seconds between requests.</p>}
        {!verified && <form className="auth-form" onSubmit={(event) => void verify(event)}>
          <label htmlFor="verification-email">Registered email</label>
          <input id="verification-email" type="email" autoComplete="email" required maxLength={320} value={email} onChange={(event) => setEmail(event.target.value)} />
          <label htmlFor="verification-otp">One-time code</label>
          <input id="verification-otp" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" minLength={6} maxLength={6} required value={otp} onChange={(event) => setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))} />
          <button className="primary-button" disabled={busy}>{busy ? "Verifying..." : "Verify email"}</button>
          <button className="forgot-resend-button" type="button" disabled={busy || !email} onClick={() => void resend()}>{busy ? "Please wait..." : "Send another code"}</button>
        </form>}
        {message && <p className="form-message success-message" role="status">{message}</p>}
        {error && <p className="form-message error-message" role="alert">{error}</p>}
        {verified
          ? <p className="auth-footnote"><Link href={loginPath}>Continue to sign in</Link></p>
          : <p className="auth-footnote"><Link href={loginPath}>Back to sign in</Link></p>}
      </section>
    </main>
  );
}
