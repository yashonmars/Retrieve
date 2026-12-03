"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { RetrieveLogo } from "./retrieve-logo";
import { ProfilePicture } from "./profile-picture";
import { ApiError, apiRequest, CampusAffiliation, clearAccessToken, getAccessToken, Role, User } from "../lib/api";

const homeByRole: Record<Role, string> = {
  CAMPUS_USER: "/campus/dashboard",
  STAFF: "/staff",
  MAIN_ADMIN: "/admin",
  SECONDARY_ADMIN: "/admin",
};

export function useFindlyUser(allowedRoles?: Role[]) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const roleKey = allowedRoles?.join(",") ?? "";
  const signInPath = allowedRoles?.includes("STAFF") ? "/staff-login"
    : allowedRoles?.some((role) => role === "MAIN_ADMIN" || role === "SECONDARY_ADMIN") ? "/admin-login" : "/login";

  useEffect(() => {
    let active = true;
    if (!getAccessToken()) {
      router.replace(signInPath);
      return () => { active = false; };
    }

    apiRequest<User>("/api/auth/me")
      .then((currentUser) => {
        if (!active) return;
        if (roleKey && !roleKey.split(",").includes(currentUser.role)) {
          router.replace(homeByRole[currentUser.role]);
          return;
        }
        setUser(currentUser);
      })
      .catch((requestError: unknown) => {
        if (!active) return;
        if (requestError instanceof ApiError && requestError.status === 401) {
          clearAccessToken();
          router.replace(signInPath);
        } else {
          setError(requestError instanceof Error ? requestError.message : "Could not check your account.");
        }
      })
      .finally(() => { if (active) setLoading(false); });

    return () => { active = false; };
  }, [roleKey, router, signInPath]);

  return { user, loading, error };
}

export function DashboardHeader({ user }: { user: User | null }) {
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);
  const affiliationLabels: Record<CampusAffiliation, string> = {
    STUDENT: "Student",
    FACULTY: "Faculty / Academic Staff",
    HOUSEKEEPING: "Housekeeping / Facilities",
    OTHER: "Campus Member",
  };

  const [unreadNotifications, setUnreadNotifications] = useState(0);
  useEffect(() => {
    if (!user) return;
    let active = true;
    const refresh = () => apiRequest<{ count: number }>("/api/notifications/unread-count").then((result) => {
      if (active) setUnreadNotifications(result.count);
    }).catch(() => undefined);
    const onUpdate = () => { void refresh(); };
    void refresh();
    window.addEventListener("findly-notifications-updated", onUpdate);
    return () => { active = false; window.removeEventListener("findly-notifications-updated", onUpdate); };
  }, [user]);

  function logout() {
    clearAccessToken();
    router.replace(user?.role === "MAIN_ADMIN" || user?.role === "SECONDARY_ADMIN" ? "/admin-login" : user?.role === "STAFF" ? "/staff-login" : "/login");
  }

  return (
    <header className="site-header">
      <RetrieveLogo className="dashboard-retrieve-logo" />
      {user?.role === "CAMPUS_USER" && <nav className="campus-portal-nav" aria-label="Campus report navigation">
        <button type="button" className="portal-menu-button" aria-expanded={menuOpen} aria-controls="campus-portal-links" onClick={() => setMenuOpen((open) => !open)}>Menu <span aria-hidden="true">{menuOpen ? "−" : "+"}</span></button>
        <div id="campus-portal-links" className={`campus-portal-links ${menuOpen ? "portal-links-open" : ""}`}>
          <Link href="/campus/dashboard" onClick={() => setMenuOpen(false)}>Overview</Link>
          <Link href="/loster" onClick={() => setMenuOpen(false)}>Lost items</Link>
          <Link href="/finder" onClick={() => setMenuOpen(false)}>Found items</Link>
          <Link href="/archive" onClick={() => setMenuOpen(false)}>Archive</Link>
          <Link href="/campus/discover" onClick={() => setMenuOpen(false)}>Find reports</Link>
          <Link href="/campus/profile" onClick={() => setMenuOpen(false)}>Profile &amp; settings</Link>
        </div>
      </nav>}
      <div className="header-user">
        {user && <Link className="notification-link" href="/notifications" aria-label={`Notifications${unreadNotifications ? `, ${unreadNotifications} unread` : ""}`}>
          <span aria-hidden="true">♢</span> Notifications{unreadNotifications > 0 && <span className="notification-count">{unreadNotifications > 99 ? "99+" : unreadNotifications}</span>}
        </Link>}
        {user && <ProfilePicture userId={user.id} name={user.name} pictureUrl={user.profile_picture_url} />}
        {user && <span>{user.name} - {user.role.endsWith("ADMIN") ? (user.role === "MAIN_ADMIN" ? "Main Admin" : "Secondary Admin") : user.role === "STAFF" ? "Lost & Found Staff" : affiliationLabels[user.campus_affiliation ?? "OTHER"]}</span>}
        <button className="secondary-button small-button" type="button" onClick={logout}>Log out</button>
      </div>
    </header>
  );
}
