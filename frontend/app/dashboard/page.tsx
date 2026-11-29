"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useFindlyUser } from "../../components/auth";

export default function DashboardRedirectPage() {
  const router = useRouter();
  const { user, loading, error } = useFindlyUser();

  useEffect(() => {
    if (!user) return;
    const dashboard = user.role === "CAMPUS_USER" ? "/campus/dashboard" : user.role === "STAFF" ? "/staff" : "/admin";
    router.replace(dashboard);
  }, [router, user]);

  return <main className="auth-shell narrow-shell">{error ? <p className="notice error-notice">{error}</p> : <p className="empty-state">{loading ? "Checking your account…" : "Opening your dashboard…"}</p>}</main>;
}

