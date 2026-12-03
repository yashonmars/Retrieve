"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { DashboardHeader, useFindlyUser } from "./auth";
import { apiRequest } from "../lib/api";

type ArchiveItem = { id: number; type: "LOST" | "FOUND"; item_name: string; category: string | null; color: string | null; campus_area: string; date: string | null; status: string };
type SearchResult = { items: ArchiveItem[]; total: number; page: number; page_size: number };

export function CampusDiscovery() {
  const { user, loading: checking, error } = useFindlyUser(["CAMPUS_USER"]);
  const [query, setQuery] = useState("");
  const [type, setType] = useState("");
  const [category, setCategory] = useState("");
  const [location, setLocation] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<SearchResult>({ items: [], total: 0, page: 1, page_size: 20 });
  const [busy, setBusy] = useState(true);
  const [message, setMessage] = useState("");

  async function search(event?: FormEvent<HTMLFormElement>, nextPage = 1) {
    event?.preventDefault(); setBusy(true); setMessage("");
    const params = new URLSearchParams({ page: String(nextPage), page_size: "20" });
    if (query.trim()) params.set("q", query.trim());
    if (type) params.set("type", type);
    if (category.trim()) params.set("category", category.trim());
    if (location.trim()) params.set("location", location.trim());
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    try { setResult(await apiRequest<SearchResult>(`/api/archive/reports?${params.toString()}`)); setPage(nextPage); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "Could not search active reports."); }
    finally { setBusy(false); }
  }

  useEffect(() => {
    if (!user) return;
    let active = true;
    apiRequest<SearchResult>("/api/archive/reports?page=1&page_size=20")
      .then((data) => { if (active) setResult(data); })
      .catch((reason: unknown) => { if (active) setMessage(reason instanceof Error ? reason.message : "Could not search active reports."); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [user]);
  if (checking) return <main className="vintage-page-shell"><DashboardHeader user={user} /><p className="empty-state">Checking your account…</p></main>;
  return <main className="vintage-page-shell live-discovery"><DashboardHeader user={user} />{error ? <p role="alert">{error}</p> : <>
    <header className="archive-page-intro"><p className="archive-kicker">RETRIEVE · CAMPUS DISCOVERY</p><div className="archive-title-row"><div><h1>Find an item</h1><p>Search active campus reports shared by the community.</p></div></div><p className="sample-listing-note">Reporter details, photos, exact locations and private ownership clues are hidden here.</p></header>
    <form className="live-discovery-controls" onSubmit={(event) => void search(event)}>
      <label>Search<input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Item name, category, color" maxLength={120} /></label>
      <label>Report type<select value={type} onChange={(event) => setType(event.target.value)}><option value="">Lost and found</option><option value="LOST">Lost</option><option value="FOUND">Found</option></select></label>
      <label>Category<input value={category} onChange={(event) => setCategory(event.target.value)} placeholder="Electronics" maxLength={80} /></label>
      <label>Campus area<select value={location} onChange={(event) => setLocation(event.target.value)}><option value="">Any area</option>{["Academic Block", "Library", "Hostel", "Cafeteria", "Sports Complex", "Auditorium", "Parking Area"].map((area) => <option key={area}>{area}</option>)}</select></label>
      <label>From date<input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} /></label><label>To date<input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} /></label>
      <button className="archive-button archive-button-primary" disabled={busy}>{busy ? "Searching…" : "Search reports"}</button>
    </form>
    <div className="archive-results-bar"><p><strong>{result.total}</strong> active reports</p><p>Page {result.page}</p></div>
    {message && <p className="notice error-notice" role="alert">{message}</p>}
    {busy && <p className="empty-state">Loading reports…</p>}
    {!busy && result.items.length === 0 && <p className="empty-state">No active reports match those filters. Try a broader search.</p>}
    <section className="live-discovery-grid" aria-label="Active reports">{result.items.map((item) => <article className="live-discovery-card" key={item.id}><span className={`archive-status archive-status-${item.type.toLowerCase()}`}>{item.type}</span><h2>{item.item_name}</h2><p>{[item.category, item.color].filter(Boolean).join(" · ") || "Details available from the report owner or Lost & Found Office"}</p><p>{item.campus_area}{item.date ? ` · ${item.date}` : ""}</p><Link className="archive-text-link" href={`/campus/discover/${item.id}`}>View safe details →</Link></article>)}</section>
    <nav className="live-discovery-pagination" aria-label="Search result pages"><button className="archive-button archive-button-quiet" disabled={page <= 1 || busy} onClick={() => void search(undefined, page - 1)}>Previous</button><button className="archive-button archive-button-quiet" disabled={page * result.page_size >= result.total || busy} onClick={() => void search(undefined, page + 1)}>Next</button></nav>
  </>}</main>;
}
