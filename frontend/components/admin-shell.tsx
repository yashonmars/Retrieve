"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode } from "react";
import { DashboardHeader, useFindlyUser } from "./auth";

const navigation = [
  ["/admin", "Overview"],
  ["/admin/users", "Users & access"],
  ["/admin/reports", "All reports"],
  ["/admin/reports/lost", "Lost reports"],
  ["/admin/reports/found", "Found reports"],
  ["/admin/matches", "Potential matches"],
  ["/admin/claims", "Ownership claims"],
  ["/admin/analytics", "Recovery analytics"],
  ["/admin/activity", "Activity logs"],
  ["/admin/settings", "System settings"],
  ["/admin/staff", "Manage Staff"],
  ["/admin/admin-management", "Admin management"],
  ["/admin/notifications", "Notifications"],
] as const;

export function AdminShell({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  const pathname = usePathname();
  const { user, loading, error } = useFindlyUser(["MAIN_ADMIN", "SECONDARY_ADMIN"]);

  if (loading || !user) {
    return <main className="auth-shell admin-shell"><p className="empty-state">{error || "Checking owner access..."}</p></main>;
  }

  return (
    <main className="auth-shell admin-shell">
      <DashboardHeader user={user} />
      <div className="admin-layout">
        <aside className="admin-sidebar" aria-label="Owner dashboard navigation">
          <p className="eyebrow">{user.role === "MAIN_ADMIN" ? "MAIN ADMIN" : "SECONDARY ADMIN"}</p>
          <nav>{navigation.filter(([href]) => user.role === "MAIN_ADMIN" || (href !== "/admin/admin-management" && href !== "/admin/notifications")).map(([href, label]) => {
            const active = href === "/admin" ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
            return <Link key={href} href={href} className={`admin-nav-link ${active ? "admin-nav-active" : ""}`}>{label}</Link>;
          })}</nav>
        </aside>
        <section className="admin-content">
          <header className="admin-page-heading"><p className="eyebrow">RETRIEVE OWNER CONSOLE</p><h1>{title}</h1><p className="muted-copy">{description}</p></header>
          {children}
        </section>
      </div>
      <footer className="site-footer">Retrieve · Platform owner console</footer>
    </main>
  );
}
