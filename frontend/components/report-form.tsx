"use client";

import { FormEvent, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { FoundImagePicker } from "./found-image-picker";
import { FoundAISuggestions } from "./found-ai-suggestions";
import { apiRequest } from "../lib/api";
import type { FoundImageAnalysis, Report, ReportType } from "../lib/api";
import {
  buildAISuggestions,
  clearUnmodifiedAISuggestions,
  applyAllSuitableSuggestions,
  applySingleSuggestion,
} from "../lib/ai-suggestions";
import type { AISuggestions, AutoFillField, FormWithAIFields } from "../lib/ai-suggestions";

type ReportFormValues = FormWithAIFields & {
  location: string;
  date_time: string;
  image_url: string;
};

type AIFieldState = "applied" | "edited" | "kept";

const emptyForm: ReportFormValues = {
  item_name: "", category: "", brand: "", model: "", color: "", description: "",
  location: "", date_time: "", image_url: "",
};

export function ReportForm({ type }: { type: ReportType }) {
  const router = useRouter();
  const [form, setForm] = useState(emptyForm);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [foundImage, setFoundImage] = useState<File | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisStatus, setAnalysisStatus] = useState<"idle" | "success" | "failed">("idle");
  const [analysis, setAnalysis] = useState<FoundImageAnalysis | null>(null);
  const [suggestions, setSuggestions] = useState<AISuggestions>({});
  const [fieldStates, setFieldStates] = useState<Partial<Record<AutoFillField, AIFieldState>>>({});
  const [analysisError, setAnalysisError] = useState("");
  const [analysisConfirmation, setAnalysisConfirmation] = useState("");
  const appliedAIValues = useRef<Partial<Record<AutoFillField, string>>>({});
  const imageVersion = useRef(0);
  const isLost = type === "LOST";

  function handleImageChange(image: File | null) {
    imageVersion.current += 1;
    const previousAppliedValues = { ...appliedAIValues.current };
    setFoundImage(image);
    setAnalyzing(false);
    setAnalysis(null);
    setSuggestions({});
    setAnalysisStatus("idle");
    setAnalysisError("");
    setAnalysisConfirmation("");
    setFieldStates({});
    setForm((current) => clearUnmodifiedAISuggestions(current, previousAppliedValues));
    appliedAIValues.current = {};
  }

  async function analyzeImage() {
    if (!foundImage || isLost) return;
    const analyzedImageVersion = imageVersion.current;
    setAnalyzing(true);
    setAnalysis(null);
    setSuggestions({});
    setAnalysisStatus("idle");
    setAnalysisError("");
    setAnalysisConfirmation("");

    const body = new FormData();
    body.append("image", foundImage);
    try {
      const result = await apiRequest<FoundImageAnalysis>("/api/ai/analyze-found-item", {
        method: "POST",
        body,
      });
      if (imageVersion.current !== analyzedImageVersion) return;
      setAnalysis(result);
      setSuggestions(buildAISuggestions(result));
      setAnalysisStatus("success");
    } catch (error) {
      if (imageVersion.current !== analyzedImageVersion) return;
      setAnalysisStatus("failed");
      setAnalysisError(error instanceof Error
        ? error.message
        : "AI analysis is unavailable right now. You can enter the details manually.");
    } finally {
      if (imageVersion.current === analyzedImageVersion) setAnalyzing(false);
    }
  }

  function applySuggestion(field: AutoFillField) {
    const suggestion = suggestions[field];
    if (!suggestion) return;
    setForm((current) => applySingleSuggestion(current, field, suggestions));
    appliedAIValues.current = { ...appliedAIValues.current, [field]: suggestion.value };
    setFieldStates((current) => ({ ...current, [field]: "applied" }));
    setAnalysisConfirmation("AI suggestion added. Please review the details before submitting.");
  }

  function keepCurrentValue(field: AutoFillField) {
    const next = { ...appliedAIValues.current };
    delete next[field];
    appliedAIValues.current = next;
    setFieldStates((current) => ({ ...current, [field]: "kept" }));
  }

  function useAllSuitableSuggestions() {
    const result = applyAllSuitableSuggestions(form, suggestions);
    const fieldsApplied = Object.keys(result.applied) as AutoFillField[];
    if (fieldsApplied.length === 0) {
      setAnalysisConfirmation("No empty fields have medium- or high-confidence suggestions to add.");
      return;
    }
    setForm(result.values);
    appliedAIValues.current = { ...appliedAIValues.current, ...result.applied };
    setFieldStates((current) => ({ ...current, ...Object.fromEntries(fieldsApplied.map((field) => [field, "applied"])) }));
    setAnalysisConfirmation("AI suggestions added. Please review the details before submitting.");
  }

  async function saveReport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const fields = {
        item_name: form.item_name,
        category: form.category || "",
        brand: form.brand || "",
        model: form.model || "",
        color: form.color || "",
        description: form.description || "",
        location: form.location,
        date_time: form.date_time ? new Date(form.date_time).toISOString() : "",
      };
      const body = isLost
        ? JSON.stringify({ ...fields, date_time: form.date_time ? new Date(form.date_time).toISOString() : null, image_url: form.image_url || null })
        : (() => {
            const multipart = new FormData();
            Object.entries(fields).forEach(([key, value]) => {
              if (value !== "") multipart.append(key, value);
            });
            if (foundImage) multipart.append("image", foundImage);
            if (foundImage && analysis?.analysis_token) multipart.append("ai_analysis_token", analysis.analysis_token);
            return multipart;
          })();
      const saved = await apiRequest<Report>(`/api/reports/${type.toLowerCase()}`, {
        method: "POST",
        body,
      });
      router.push(isLost ? "/loster" : `/reports/${saved.id}`);
      router.refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save your report.");
    } finally {
      setBusy(false);
    }
  }

  function update(field: keyof ReportFormValues, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
    if (["item_name", "category", "brand", "model", "color", "description"].includes(field)) {
      const aiField = field as AutoFillField;
      const appliedValue = appliedAIValues.current[aiField];
      if (appliedValue !== undefined) {
        setFieldStates((current) => ({ ...current, [aiField]: value === appliedValue ? "applied" : "edited" }));
      }
    }
  }

  const aiFormValues: FormWithAIFields = {
    item_name: form.item_name,
    category: form.category,
    brand: form.brand,
    model: form.model,
    color: form.color,
    description: form.description,
  };

  function fieldHint(field: AutoFillField) {
    const state = fieldStates[field];
    if (!state) return null;
    return <small className="ai-field-state">{state === "applied" ? "AI suggestion applied" : state === "edited" ? "Edited by you" : "Your value kept"}</small>;
  }

  return (
    <section className="form-panel-v2">
      <p className="eyebrow">{isLost ? "LOST ITEM" : "FOUND ITEM"}</p>
      <h1>{isLost ? "Report a lost item" : "Report a found item"}</h1>
      <p className="muted-copy">Share clear details so the Lost &amp; Found Office can help.</p>
      <form className="report-form-v2" onSubmit={(event) => void saveReport(event)}>
        <label>Item name<input required minLength={2} maxLength={120} value={form.item_name} onChange={(event) => update("item_name", event.target.value)} placeholder="For example, blue water bottle" />{!isLost && fieldHint("item_name")}</label>
        <div className="form-two-columns"><label>Category<input maxLength={80} value={form.category} onChange={(event) => update("category", event.target.value)} placeholder="Electronics, books…" />{!isLost && fieldHint("category")}</label><label>Brand<input maxLength={120} value={form.brand} onChange={(event) => update("brand", event.target.value)} placeholder="If known" />{!isLost && fieldHint("brand")}</label></div>
        {!isLost && <label>Model <span className="label-hint">(optional)</span><input maxLength={120} value={form.model} onChange={(event) => update("model", event.target.value)} placeholder="If known" />{fieldHint("model")}</label>}
        <div className="form-two-columns"><label>Color<input maxLength={80} value={form.color} onChange={(event) => update("color", event.target.value)} placeholder="If known" />{!isLost && fieldHint("color")}</label><label>Date and time {isLost ? "lost" : "found"}<input type="datetime-local" value={form.date_time} onChange={(event) => update("date_time", event.target.value)} /></label></div>
        <label>Location {isLost ? "lost" : "found"}<input required minLength={2} maxLength={180} value={form.location} onChange={(event) => update("location", event.target.value)} placeholder="Building, floor, or campus landmark" /></label>
        <label>Description <span className="label-hint">(optional)</span><textarea rows={4} maxLength={2000} value={form.description} onChange={(event) => update("description", event.target.value)} placeholder="Any details that could help identify the item" />{!isLost && fieldHint("description")}</label>
        {isLost
          ? <label>Image URL <span className="label-hint">(optional)</span><input type="url" maxLength={2048} value={form.image_url} onChange={(event) => update("image_url", event.target.value)} placeholder="https://example.com/item-photo.jpg" /><small>Lost-item photo upload can be added in a later step.</small></label>
          : <>
              <FoundImagePicker onImageChange={handleImageChange} />
              <div className="ai-run-action">
                <p className="ai-note">AI is optional. Review any suggestions and enter the finding location and date yourself.</p>
                <button className="secondary-button" type="button" disabled={busy || analyzing || !foundImage} onClick={() => void analyzeImage()}>
                  {analyzing ? "Analyzing item image..." : analysisStatus === "success" ? "Analyze Image Again" : "Analyze Image with AI"}
                </button>
              </div>
              <FoundAISuggestions
                status={analysisStatus}
                analysis={analysis}
                suggestions={suggestions}
                formValues={aiFormValues}
                fieldStates={fieldStates}
                analyzing={analyzing}
                error={analysisError}
                confirmation={analysisConfirmation}
                onUse={applySuggestion}
                onKeep={keepCurrentValue}
                onUseAll={useAllSuitableSuggestions}
              />
            </>}
        {message && <p className="form-error" role="alert">{message}</p>}
        <button className="primary-button" disabled={busy || (!isLost && analyzing)}>{busy ? "Saving report…" : isLost ? "Submit lost report" : "Submit found report"}</button>
      </form>
    </section>
  );
}
