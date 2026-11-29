"use client";

import type { FoundImageAnalysis } from "../lib/api";
import { confidenceCategory } from "../lib/ai-suggestions";
import type { AISuggestions, AutoFillField } from "../lib/ai-suggestions";

type FieldValues = Record<AutoFillField, string>;
type FieldState = "applied" | "edited" | "kept";

const labels: Record<AutoFillField, string> = {
  item_name: "Item type / name",
  category: "Category",
  brand: "Brand or logo",
  model: "Model",
  color: "Color",
  description: "Description",
};

export function FoundAISuggestions({
  status,
  analysis,
  suggestions,
  formValues,
  fieldStates,
  analyzing,
  error,
  confirmation,
  onUseAll,
  onUse,
  onKeep,
}: {
  status: "idle" | "success" | "failed";
  analysis: FoundImageAnalysis | null;
  suggestions: AISuggestions;
  formValues: FieldValues;
  fieldStates: Partial<Record<AutoFillField, FieldState>>;
  analyzing: boolean;
  error: string;
  confirmation: string;
  onUseAll: () => void;
  onUse: (field: AutoFillField) => void;
  onKeep: (field: AutoFillField) => void;
}) {
  const fields = Object.entries(suggestions) as [AutoFillField, NonNullable<AISuggestions[AutoFillField]>][];
  const hasAutoFillCandidate = fields.some(([field, suggestion]) => suggestion.confidence >= 0.6 && !formValues[field].trim());

  return (
    <section className="ai-suggestions-panel" aria-live="polite" aria-labelledby="found-ai-title">
      <div className="ai-results-heading">
        <div><p className="eyebrow">AI GENERATED</p><h2 id="found-ai-title">AI suggestions</h2></div>
        {analysis && <span className="confidence-pill">Overall {Math.round(analysis.overall_confidence * 100)}%</span>}
      </div>
      <p className="ai-results-message">Suggestions come from the image only. Please review them; you are responsible for the report details.</p>

      {analyzing && <p className="ai-loading" role="status">Analyzing item image...</p>}
      {!analyzing && status === "idle" && <p className="ai-empty-copy">Choose an image, then select “Analyze Image with AI”. You can still fill and submit the report manually.</p>}
      {!analyzing && status === "failed" && <p className="ai-error" role="alert">{error || "AI analysis is unavailable right now. You can enter the details manually."}</p>}

      {!analyzing && status === "success" && analysis && <>
        {fields.length > 0 ? <>
          <div className="ai-suggestion-grid">
            {fields.map(([field, suggestion]) => {
              const state = fieldStates[field];
              const conflict = Boolean(formValues[field].trim()) && formValues[field].trim() !== suggestion.value;
              const category = confidenceCategory(suggestion.confidence);
              return <article className="ai-suggestion-item" key={field}>
                <div className="ai-suggestion-heading"><strong>{labels[field]}</strong><span aria-label={`${category} confidence, ${Math.round(suggestion.confidence * 100)} percent`}>{category} · {Math.round(suggestion.confidence * 100)}% confidence</span></div>
                <p>{suggestion.value}</p>
                {category === "Low" && <small className="low-confidence-note">Low confidence — please verify. “Use all” skips low-confidence suggestions.</small>}
                {state === "applied" && <small className="ai-field-state">AI suggestion applied</small>}
                {state === "edited" && <small className="ai-field-state">Edited by you</small>}
                {state === "kept" && <small className="ai-field-state">Your value kept</small>}
                <div className="ai-suggestion-actions">
                  <button className="text-button" type="button" onClick={() => onUse(field)}>{conflict ? "Use suggestion instead" : state === "applied" ? "Use suggestion again" : "Use suggestion"}</button>
                  {conflict && <button className="text-button subdued" type="button" onClick={() => onKeep(field)}>Keep my value</button>}
                </div>
              </article>;
            })}
          </div>
          <button className="secondary-button" type="button" disabled={!hasAutoFillCandidate} onClick={onUseAll}>Use All Suitable Suggestions</button>
        </> : <p className="ai-empty-copy">The image did not provide usable field suggestions. Fill the report details manually.</p>}
        {analysis.visible_text && analysis.visible_text.toLocaleLowerCase() !== "not detected" && <div className="ai-visible-text"><strong>Text detected in image</strong><p>{analysis.visible_text}</p><small>This text is only an AI suggestion and is not verified information.</small></div>}
        {analysis.distinctive_features.length > 0 && <div className="ai-visible-text"><strong>Other visible features</strong><p>{analysis.distinctive_features.join(" · ")}</p></div>}
      </>}
      {confirmation && <p className="form-success" role="status">{confirmation}</p>}
    </section>
  );
}
