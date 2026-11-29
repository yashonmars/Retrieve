"use client";

import Link from "next/link";
import { ReactNode } from "react";
import { usePathname } from "next/navigation";
import type { User } from "../lib/api";
import { DashboardHeader } from "./auth";

const navigation = [
  ["/staff", "Overview"],
  ["/staff/reports", "Reports"],
  ["/staff/matches", "Potential matches"],
  ["/staff/claims", "Ownership claims"],
  ["/staff/handovers", "Handovers"],
  ["/staff/analytics", "Operational analytics"],
  ["/staff/activity", "Activity"],
] as const;

export function StaffShell({
  user,
  title,
  description,
  children,
}: {
  user: User;
  title: string;
  description: string;
  children: ReactNode;
}) {
  const pathname = usePathname();

  return (
    <main className="auth-shell admin-shell">
      <DashboardHeader user={user} />
      <div className="admin-layout">
        <aside className="admin-sidebar" aria-label="Lost and Found Office navigation">
          <p className="eyebrow">OFFICE WORKSPACE</p>
          <nav>
            {navigation.map(([href, label]) => {
              const active = href === "/staff" ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
              return <Link key={href} href={href} className={`admin-nav-link ${active ? "admin-nav-active" : ""}`}>{label}</Link>;
            })}
          </nav>
        </aside>
        <section className="admin-content">
          <header className="admin-page-heading">
            <p className="eyebrow">LOST &amp; FOUND OFFICE</p>
            <h1>{title}</h1>
            <p className="muted-copy">{description}</p>
          </header>
          {children}
        </section>
      </div>
      <footer className="site-footer">Retrieve · Bennett University Lost &amp; Found Office</footer>
    </main>
  );
}
