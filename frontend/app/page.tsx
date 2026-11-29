"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { ArchiveItemArt } from "../components/archive-item-art";
import { BennettLockup } from "../components/bennett-lockup";
import { CampusPhoto } from "../components/campus-photo";
import { VintageHeader } from "../components/vintage-header";
import { API_URL, getAccessToken } from "../lib/api";
import { archiveItems } from "../lib/archive-data";

export default function HomePage() {
  const router = useRouter();
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");

  useEffect(() => {
    if (getAccessToken()) {
      window.location.replace("/dashboard");
      return;
    }
    let active = true;
    fetch(`${API_URL}/api/health`, { cache: "no-store" })
      .then((response) => { if (active) setBackendOnline(response.ok); })
      .catch(() => { if (active) setBackendOnline(false); });
    fetch(`${API_URL}/api/notifications/active`, { cache: "no-store" })
      .then((response) => response.ok ? response.json() : [])
      .then((items: Array<{ message?: string; title?: string }>) => {
        if (active && Array.isArray(items) && items.length) setNotice(items.map((item) => item.title || item.message).filter(Boolean).join(" · "));
      })
      .catch(() => undefined);
    return () => { active = false; };
  }, []);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    router.push(`/archive${search.trim() ? `?q=${encodeURIComponent(search.trim())}` : ""}`);
  }

  const recentItems = archiveItems.slice(0, 4);

  return (
    <main className="vintage-home reference-home">
      <div className="vintage-page-shell">
        <VintageHeader active="home" />
        <div className="reference-service-row">
          <span className={`archive-service-status ${backendOnline === true ? "service-online" : backendOnline === false ? "service-offline" : ""}`}>
            <span aria-hidden="true" />{backendOnline === null ? "CONNECTING TO RETRIEVE" : backendOnline ? "RETRIEVE SERVICES ONLINE" : "REPORTING SERVICE OFFLINE"}
          </span>
          {notice && <p className="reference-public-notice">{notice}</p>}
        </div>

        <section className="reference-hero" aria-labelledby="hero-title">
          <div className="reference-hero-copy">
            <p className="archive-kicker">BENNETT UNIVERSITY · CAMPUS LOST &amp; FOUND</p>
            <h1 id="hero-title">Lost something<br />on campus?</h1>
            <span className="reference-hero-underline" aria-hidden="true" />
            <p className="hero-subtitle">A little help from your Bennett community can bring it back home.</p>
            <div className="hero-actions">
              <Link className="archive-button archive-button-primary" href="/archive"><span aria-hidden="true">⌕</span> Find an Item <span aria-hidden="true">→</span></Link>
              <Link className="archive-button archive-button-quiet" href="/login"><span aria-hidden="true">✎</span> Report an Item <span aria-hidden="true">→</span></Link>
            </div>
            <form className="reference-search" onSubmit={submitSearch} role="search">
              <label className="sr-only" htmlFor="home-item-search">Search for items</label>
              <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5" /><path d="m12.5 12.5 4 4" /></svg>
              <input id="home-item-search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search for items..." />
              <button type="submit" aria-label="Search">→</button>
            </form>
            <p className="reference-search-note">SEARCH THE CAMPUS ARCHIVE</p>
          </div>

          <div className="reference-hero-visual">
            <CampusPhoto />
            <p className="reference-hand-note">Together<br />Stronger<span aria-hidden="true" /></p>
            <section className="reference-recent" aria-labelledby="recent-title">
              <div className="reference-recent-heading"><h2 id="recent-title">Recently Reported</h2><Link href="/archive">View all <span aria-hidden="true">→</span></Link></div>
              <div className="reference-recent-grid">
                {recentItems.map((item) => <Link href="/archive" className="reference-recent-item" key={item.id} aria-label={`Browse sample listing: ${item.name}`}><ArchiveItemArt kind={item.art} /><span className={`archive-status archive-status-${item.type.toLowerCase()}`}>{item.type === "FOUND" ? "Found" : "Lost"}</span></Link>)}
              </div>
              <p className="reference-sample-caption">Sample preview items · not live listings</p>
            </section>
          </div>

          <section className="reference-stats" aria-label="Retrieve sample preview statistics">
            <div className="reference-stat"><span className="reference-stat-icon" aria-hidden="true">♧</span><strong>1,248</strong><span>Total items<br />reported</span></div>
            <div className="reference-stat"><span className="reference-stat-icon" aria-hidden="true">◉</span><strong>986</strong><span>Items recovered</span></div>
            <div className="reference-stat"><span className="reference-stat-icon" aria-hidden="true">◷</span><strong>262</strong><span>Active lost<br />reports</span></div>
            <p>ILLUSTRATIVE PREVIEW COUNTS · NOT LIVE DATA</p>
          </section>
        </section>

        <section className="reference-next-steps" aria-label="Get started">
          <div><p className="archive-kicker">A COMMUNITY THAT LOOKS OUT FOR ONE ANOTHER</p><h2>Lost &amp; found, together.</h2><p>Browse the sample archive, or sign in to create and track your own report.</p></div>
          <div className="reference-next-actions"><Link className="archive-text-link" href="/archive">Explore the archive →</Link><Link className="archive-button archive-button-primary" href="/login">Sign in to Retrieve <span aria-hidden="true">→</span></Link></div>
        </section>
        <footer className="reference-footer"><BennettLockup className="footer-bennett-lockup" /><span>Made for the Bennett University community</span><Link href="/register">Create an account</Link></footer>
      </div>
    </main>
  );
}
