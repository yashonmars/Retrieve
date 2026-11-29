"use client";

import Link from "next/link";
import { useState } from "react";
import { BennettLockup } from "./bennett-lockup";

export function VintageHeader({ active = "" }: { active?: "" | "archive" | "home" }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const closeMenu = () => setMenuOpen(false);

  return (
    <header className="vintage-header">
      <BennettLockup className="header-bennett-lockup" />
      <button className="mobile-menu-button" type="button" aria-expanded={menuOpen} aria-controls="public-navigation" onClick={() => setMenuOpen((open) => !open)}>
        <span>{menuOpen ? "Close" : "Menu"}</span><span aria-hidden="true">{menuOpen ? "-" : "+"}</span>
      </button>
      <nav id="public-navigation" className={`vintage-navigation ${menuOpen ? "navigation-open" : ""}`} aria-label="Main navigation">
        <Link className={active === "home" ? "nav-current" : ""} href="/" onClick={closeMenu}><span className="nav-home-icon" aria-hidden="true">⌂</span> Home</Link>
        <Link className={active === "archive" ? "nav-current" : ""} href="/archive" onClick={closeMenu}>Browse Items</Link>
        <Link href="/loster/report" onClick={closeMenu}>Report Lost</Link>
        <Link href="/finder/report" onClick={closeMenu}>Report Found</Link>
        <Link href="/campus/dashboard" onClick={closeMenu}>My Reports</Link>
        <Link className="navigation-search" href="/archive#archive-search-input" aria-label="Search items" onClick={closeMenu}><svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.8" cy="8.8" r="5.5" /><path d="m13 13 4 4" /></svg></Link>
        <Link className="navigation-login" href="/login" onClick={closeMenu}>Login</Link>
        <Link className="navigation-signup" href="/register" onClick={closeMenu}>Sign Up</Link>
      </nav>
    </header>
  );
}
