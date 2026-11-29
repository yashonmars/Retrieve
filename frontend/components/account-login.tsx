"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest, clearAccessToken, Role, saveAccessToken, User } from "../lib/api";
import { BennettLockup } from "./bennett-lockup";
import { PasswordField } from "./password-field";

type LoginResponse = { access_token: string; token_type: string; user: User };

export function AccountLogin({ role }: { role: Role | "ADMIN" }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [showVerifyLink, setShowVerifyLink] = useState(false);
  const [busy, setBusy] = useState(false);
  const isStaff = role === "STAFF";
  const isAdmin = role === "ADMIN";
  const title = isAdmin ? "Platform owner sign in" : isStaff ? "Lost & Found Office Staff sign in" : "Campus member sign in";
  const registerPath = isAdmin || isStaff ? null : "/register";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setShowVerifyLink(false);
    clearAccessToken();
    try {
      const result = await apiRequest<LoginResponse>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password, account_type: role }),
      });
      const roleMatches = isAdmin
        ? result.user.role === "MAIN_ADMIN" || result.user.role === "SECONDARY_ADMIN"
        : result.user.role === role;
      if (!roleMatches) {
        throw new Error(isStaff ? "This account is not a Lost & Found Office Staff account." : isAdmin ? "This account is not an Admin account." : "This account uses a separate sign-in area.");
      }
      saveAccessToken(result.access_token);
      router.replace("/dashboard");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not sign in.");
      setShowVerifyLink(error instanceof ApiError && error.status === 403 && error.message === "Verify your email address before signing in.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell narrow-shell vintage-auth-page">
      <header className="site-header vintage-auth-header"><BennettLockup className="header-bennett-lockup" />{registerPath && <Link className="header-link" href={registerPath}>Create account</Link>}</header>
      <section className="auth-card vintage-auth-card">
        <p className="eyebrow">{isAdmin ? "OWNER ACCESS" : isStaff ? "OFFICE ACCESS" : "CAMPUS COMMUNITY"}</p>
        <h1>{title}</h1>
        <p className="muted-copy">{isAdmin ? "Use the owner account provisioned for this Retrieve installation." : isStaff ? "Sign in with your Lost & Found Office Staff account." : "Students, faculty, and campus workers can report items they lost or found."}</p>
        <form className="auth-form" onSubmit={submit}>
          <label>Email<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} /></label>
          <PasswordField id="login-password" label="Password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} />
          <p className="forgot-password-link"><Link href={`/forgot-password?portal=${encodeURIComponent(role)}`}>Forgot password?</Link></p>
          <button className="primary-button" disabled={busy}>{busy ? "Signing in..." : "Sign in"}</button>
          {message && <p className="form-message error-message" role="alert">{message}</p>}
          {showVerifyLink && <p className="form-message"><Link href={`/verify-email?email=${encodeURIComponent(email.trim())}&portal=${encodeURIComponent(role)}`}>Verify your email address</Link></p>}
        </form>
        {isStaff && <p className="auth-footnote">Staff accounts are created by a Retrieve Admin.</p>}
        {registerPath ? <p className="auth-footnote">New to Retrieve? <Link href={registerPath}>Create an account</Link></p> : isAdmin && <p className="auth-footnote">Admin accounts are provisioned separately.</p>}
      </section>
    </main>
  );
}
