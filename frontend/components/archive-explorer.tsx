"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { ArchiveItem, archiveItems } from "../lib/archive-data";
import { ArchiveItemArt } from "./archive-item-art";
import { VintageHeader } from "./vintage-header";

const categories = ["All items", "Electronics", "ID & Cards", "Personal items", "Books & stationery", "Drinkware", "Bags"];

function formatArchiveDate(value: string) {
  return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" }).format(new Date(`${value}T12:00:00+05:30`));
}

function ArchiveCard({ item, onOpen }: { item: ArchiveItem; onOpen: (item: ArchiveItem) => void }) {
  return (
    <article className="archive-item-card">
      <button className="archive-art-button" type="button" onClick={() => onOpen(item)} aria-label={`View details for ${item.name}`}><ArchiveItemArt kind={item.art} /></button>
      <div className="archive-item-copy">
        <div className="archive-card-overline"><span className={`archive-status archive-status-${item.type.toLowerCase()}`}>{item.type === "FOUND" ? "FOUND ITEM" : "LOST ITEM"}</span><span>{item.category}</span></div>
        <h2><button type="button" onClick={() => onOpen(item)}>{item.name}</button></h2>
        <p className="archive-item-location"><span aria-hidden="true">⌖</span> {item.location}</p>
        <div className="archive-item-bottom"><time dateTime={item.date}>{formatArchiveDate(item.date)}</time><button className="archive-details-link" type="button" onClick={() => onOpen(item)}>View details <span aria-hidden="true">↗</span></button></div>
      </div>
    </article>
  );
}

export function ArchiveExplorer() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("All items");
  const [type, setType] = useState<"ALL" | "LOST" | "FOUND">("ALL");
  const [sort, setSort] = useState("newest");
  const [selected, setSelected] = useState<ArchiveItem | null>(null);
  const [toast, setToast] = useState("");

  useEffect(() => {
    // Read the optional search query submitted from the landing page.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSearch(new URLSearchParams(window.location.search).get("q") ?? "");
  }, []);

  useEffect(() => {
    if (!selected) return;
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === "Escape") setSelected(null); };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [selected]);

  useEffect(() => {
    if (!toast) return;
    const timeout = window.setTimeout(() => setToast(""), 3500);
    return () => window.clearTimeout(timeout);
  }, [toast]);

  const visibleItems = useMemo(() => {
    const query = search.trim().toLowerCase();
    return archiveItems.filter((item) => {
      const matchesType = type === "ALL" || item.type === type;
      const matchesCategory = category === "All items" || item.category === category;
      const matchesSearch = !query || [item.name, item.category, item.location, item.description].some((value) => value.toLowerCase().includes(query));
      return matchesType && matchesCategory && matchesSearch;
    }).sort((left, right) => {
      if (sort === "oldest") return left.date.localeCompare(right.date);
      if (sort === "name") return left.name.localeCompare(right.name);
      return right.date.localeCompare(left.date);
    });
  }, [category, search, sort, type]);

  function searchSubmit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); }

  return (
    <main className="archive-page">
      <div className="archive-page-shell">
        <VintageHeader active="archive" />
        <section className="archive-page-intro">
          <p className="archive-kicker">THE BENNETT UNIVERSITY COLLECTION · VOL. 01</p>
          <div className="archive-title-row"><div><h1>The Lost &amp; Found Archive</h1><p>A careful look through what has gone missing — and what has been found.</p></div><span className="archive-stamp" aria-hidden="true">CAMPUS<br />ARCHIVE<br /><b>2026</b></span></div>
          <p className="sample-listing-note"><span aria-hidden="true">✳</span> These are sample listings to preview the archive design. Real public item browsing is not connected yet.</p>
        </section>

        <section className="archive-controls" aria-label="Search and filter sample listings">
          <form className="archive-search" onSubmit={searchSubmit} role="search">
            <label className="sr-only" htmlFor="archive-search-input">Search items, categories, or locations</label>
            <span className="search-doodle" aria-hidden="true">⌕</span>
            <input id="archive-search-input" type="search" placeholder="Search an item, place, or clue…" value={search} onChange={(event) => setSearch(event.target.value)} />
            {search && <button type="button" className="clear-search-button" onClick={() => setSearch("")}>Clear</button>}
          </form>
          <div className="archive-type-sort">
            <div className="archive-segment" role="group" aria-label="Filter by lost or found">
              {(["ALL", "LOST", "FOUND"] as const).map((value) => <button key={value} type="button" aria-pressed={type === value} className={type === value ? "segment-active" : ""} onClick={() => setType(value)}>{value === "ALL" ? "Everything" : value === "LOST" ? "Lost" : "Found"}</button>)}
            </div>
            <label className="archive-sort-label">Sort <select aria-label="Sort listings" value={sort} onChange={(event) => setSort(event.target.value)}><option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="name">Name A–Z</option></select></label>
          </div>
          <div className="archive-category-list" aria-label="Filter by category">
            {categories.map((value) => <button type="button" key={value} className={`archive-category-chip ${category === value ? "category-selected" : ""}`} aria-pressed={category === value} onClick={() => setCategory(value)}>{value}</button>)}
          </div>
        </section>

        <div className="archive-results-bar"><p><strong>{visibleItems.length}</strong> sample {visibleItems.length === 1 ? "listing" : "listings"}</p><span>Updated examples · Not connected to live campus reports</span></div>
        {visibleItems.length ? <section className="archive-card-grid" aria-label="Sample archive listings">{visibleItems.map((item) => <ArchiveCard key={item.id} item={item} onOpen={setSelected} />)}</section> : <section className="archive-empty"><span aria-hidden="true">⌕</span><h2>No entries in this shelf</h2><p>Try another word or clear one of the filters.</p><button type="button" className="archive-reset-button" onClick={() => { setSearch(""); setCategory("All items"); setType("ALL"); }}>Clear filters</button></section>}

        <section className="archive-bottom-note"><span className="archive-note-rule" /><p>Recognize something? Sign in to submit a report or follow up with the Lost &amp; Found Office.</p><Link className="archive-report-button" href="/login">Report an item <span aria-hidden="true">↗</span></Link></section>
        <footer className="archive-footer"><span>FOUND / LOST · BENNETT UNIVERSITY</span><Link href="/login">Campus member sign in</Link><span>KEEP KIND THINGS IN CIRCULATION</span></footer>
      </div>

      {selected && <div className="archive-modal-scrim">
        <button className="archive-modal-backdrop" type="button" aria-label="Close item details" onClick={() => setSelected(null)} />
        <section className="archive-item-modal" role="dialog" aria-modal="true" aria-labelledby="archive-modal-title">
          <button className="archive-modal-close" type="button" aria-label="Close details" onClick={() => setSelected(null)}>×</button>
          <ArchiveItemArt kind={selected.art} />
          <div className="archive-item-copy">
            <div className="archive-card-overline"><span className={`archive-status archive-status-${selected.type.toLowerCase()}`}>{selected.type === "FOUND" ? "FOUND ITEM" : "LOST ITEM"}</span><span>{selected.category}</span></div>
            <h2 id="archive-modal-title">{selected.name}</h2><p>{selected.description}</p>
            <dl className="archive-detail-list"><div><dt>Last seen / found</dt><dd>{selected.location}</dd></div><div><dt>Date reported</dt><dd>{formatArchiveDate(selected.date)}</dd></div><div><dt>Sample status</dt><dd>{selected.status}</dd></div></dl>
            <button className="archive-report-button" type="button" onClick={() => setToast("This is a sample listing. Sign in to report a real item or contact the Lost & Found Office.")}>Contact the reporter <span aria-hidden="true">↗</span></button>
          </div>
        </section>
      </div>}
      {toast && <div className="archive-toast" role="status" aria-live="polite">{toast}<button type="button" aria-label="Dismiss message" onClick={() => setToast("")}>×</button></div>}
    </main>
  );
}
