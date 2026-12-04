"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { DashboardHeader, useFindlyUser } from "../../../../components/auth";
import { apiRequest, Report } from "../../../../lib/api";

function localDateTime(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

export default function EditReportPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { user, loading, error } = useFindlyUser(["CAMPUS_USER"]);
  const [report, setReport] = useState<Report | null>(null);
  const [values, setValues] = useState({ item_name: "", category: "", brand: "", model: "", color: "", description: "", location: "", date_time: "", campus_landmark: "" });
  const [image, setImage] = useState<File | null>(null);
  const [removeImage, setRemoveImage] = useState(false);
  const [coordinates, setCoordinates] = useState<{ latitude: number; longitude: number; accuracy: number } | null>(null);
  const [clearCoordinates, setClearCoordinates] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!user || !/^\d+$/.test(id)) return;
    let active = true;
    apiRequest<Report>(`/api/reports/${id}`).then((item) => {
      if (!active) return;
      setReport(item);
      setValues({ item_name: item.item_name, category: item.category ?? "", brand: item.brand ?? "", model: item.model ?? "", color: item.color ?? "", description: item.description ?? "", location: item.location, date_time: localDateTime(item.date_time), campus_landmark: item.campus_landmark ?? "" });
      if (item.latitude !== null && item.longitude !== null) setCoordinates({ latitude: item.latitude, longitude: item.longitude, accuracy: item.location_accuracy_m ?? 0 });
    }).catch((reason: unknown) => setMessage(reason instanceof Error ? reason.message : "Could not load this report."));
    return () => { active = false; };
  }, [id, user]);

  function update(field: keyof typeof values, value: string) { setValues((current) => ({ ...current, [field]: value })); }
  function captureLocation() {
    if (!navigator.geolocation) { setMessage("This browser does not support location. You can still edit the text location."); return; }
    navigator.geolocation.getCurrentPosition((position) => { setCoordinates({ latitude: position.coords.latitude, longitude: position.coords.longitude, accuracy: position.coords.accuracy }); setClearCoordinates(false); setMessage("Current device location added. It is supporting information, not proof."); }, () => setMessage("Location permission was unavailable. Your report can still be edited manually."), { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!report) return; setBusy(true); setMessage("");
    const date = values.date_time ? new Date(values.date_time).toISOString() : "";
    try {
      let body: BodyInit;
      let path = `/api/reports/${report.id}`;
      if (report.type === "LOST") {
        body = JSON.stringify({ ...values, date_time: date || null, image_url: undefined, latitude: coordinates?.latitude ?? null, longitude: coordinates?.longitude ?? null, location_accuracy_m: coordinates?.accuracy ?? null, location_source: coordinates ? "DEVICE" : "MANUAL" });
      } else {
        path += "/found";
        const form = new FormData();
        Object.entries({ ...values, latitude: coordinates?.latitude, longitude: coordinates?.longitude, location_accuracy_m: coordinates?.accuracy, location_source: coordinates ? "DEVICE" : "MANUAL" }).forEach(([key, value]) => { if (value !== undefined && value !== null) form.append(key, String(value)); });
        if (date) form.append("date_time", date); else form.append("clear_date_time", "true");
        if (coordinates) form.append("location_accuracy_m", String(coordinates.accuracy));
        if (clearCoordinates) form.append("clear_coordinates", "true");
        if (image) form.append("image", image);
        if (removeImage) form.append("remove_image", "true");
        body = form;
      }
      const updated = await apiRequest<Report>(path, { method: "PATCH", body });
      setReport(updated); setMessage("Report updated. Any old photo analysis was cleared when the image changed.");
      router.replace(`/reports/${updated.id}`); router.refresh();
    } catch (reason) { setMessage(reason instanceof Error ? reason.message : "Could not update this report."); }
    finally { setBusy(false); }
  }

  return <main className="auth-shell narrow-shell"><DashboardHeader user={user} /><div className="dashboard-actions back-actions"><Link className="text-link" href={id ? `/reports/${id}` : "/campus/dashboard"}>← Back to report</Link></div>
    {loading ? <p className="empty-state">Checking your account…</p> : error ? <p className="notice error-notice">{error}</p> : message && !report ? <p className="notice error-notice">{message}</p> : report && <section className="form-panel-v2 profile-settings"><p className="eyebrow">EDIT {report.type} REPORT</p><h1>Update item details</h1>{!report.can_edit && <p className="notice error-notice">This report is locked because it has entered a claim or handover process, or is closed.</p>}
      <form className="report-form-v2" onSubmit={(event) => void save(event)}>
        <label>Item name<input required minLength={2} maxLength={120} disabled={!report.can_edit} value={values.item_name} onChange={(event) => update("item_name", event.target.value)} /></label>
        <div className="form-two-columns"><label>Category<input maxLength={80} disabled={!report.can_edit} value={values.category} onChange={(event) => update("category", event.target.value)} /></label><label>Brand<input maxLength={120} disabled={!report.can_edit} value={values.brand} onChange={(event) => update("brand", event.target.value)} /></label></div>
        {report.type === "FOUND" && <label>Model<input maxLength={120} disabled={!report.can_edit} value={values.model} onChange={(event) => update("model", event.target.value)} /></label>}
        <div className="form-two-columns"><label>Color<input maxLength={80} disabled={!report.can_edit} value={values.color} onChange={(event) => update("color", event.target.value)} /></label><label>Date and time<input type="datetime-local" disabled={!report.can_edit} value={values.date_time} onChange={(event) => update("date_time", event.target.value)} /></label></div>
        <label>Location<input required minLength={2} maxLength={180} disabled={!report.can_edit} value={values.location} onChange={(event) => update("location", event.target.value)} /></label>
        <label>Campus landmark<select disabled={!report.can_edit} value={values.campus_landmark} onChange={(event) => update("campus_landmark", event.target.value)}><option value="">Not specified</option>{["Academic Block", "Library", "Hostel", "Cafeteria", "Sports Complex", "Auditorium", "Parking Area", "Other campus area"].map((area) => <option key={area}>{area}</option>)}</select></label>
        <label>Description<textarea rows={4} maxLength={2000} disabled={!report.can_edit} value={values.description} onChange={(event) => update("description", event.target.value)} /></label>
        <div className="location-helper"><button type="button" className="secondary-button" disabled={!report.can_edit} onClick={captureLocation}>Use current location</button><button type="button" className="text-link" disabled={!report.can_edit} onClick={() => { setCoordinates(null); setClearCoordinates(true); }}>Remove coordinates</button><small>{coordinates ? `Device coordinates saved with approx. ±${Math.round(coordinates.accuracy)} m accuracy. Not shown in discovery.` : "No device coordinates saved. Typed campus location is still used."}</small></div>
        {report.type === "FOUND" && <div className="edit-image-fields"><label>Replace item photo (optional)<input type="file" accept="image/jpeg,image/png,image/webp" disabled={!report.can_edit} onChange={(event) => setImage(event.target.files?.[0] ?? null)} /><small>Maximum 4 MB. Replacing or removing the photo clears its old AI analysis.</small></label>{report.image_url && <label className="checkbox-label"><input type="checkbox" disabled={!report.can_edit} checked={removeImage} onChange={(event) => setRemoveImage(event.target.checked)} /> Remove current photo</label>}</div>}
        <button className="primary-button" disabled={!report.can_edit || busy}>{busy ? "Saving changes…" : "Save changes"}</button>
      </form>{message && <p className="notice" role="status">{message}</p>}
    </section>}
    <footer className="site-footer">Retrieve · Retrievers</footer></main>;
}
