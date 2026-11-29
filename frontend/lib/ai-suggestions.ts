import type { FoundImageAnalysis } from "./api";

export type AutoFillField = "item_name" | "category" | "brand" | "model" | "color" | "description";
export type FormWithAIFields = Record<AutoFillField, string>;
export type AISuggestion = { value: string; confidence: number };
export type AISuggestions = Partial<Record<AutoFillField, AISuggestion>>;

const mappings: { field: AutoFillField; value: (analysis: FoundImageAnalysis) => string; confidence: (analysis: FoundImageAnalysis) => number }[] = [
  { field: "item_name", value: (analysis) => analysis.item, confidence: (analysis) => analysis.confidence.item },
  { field: "category", value: (analysis) => analysis.category, confidence: (analysis) => analysis.confidence.category },
  { field: "brand", value: (analysis) => analysis.brand, confidence: (analysis) => analysis.confidence.brand },
  { field: "model", value: (analysis) => analysis.model, confidence: (analysis) => analysis.confidence.model },
  { field: "color", value: (analysis) => analysis.color, confidence: (analysis) => analysis.confidence.color },
  { field: "description", value: (analysis) => analysis.description, confidence: (analysis) => analysis.confidence.description },
];

export function buildAISuggestions(analysis: FoundImageAnalysis): AISuggestions {
  const suggestions: AISuggestions = {};
  for (const mapping of mappings) {
    const value = mapping.value(analysis).trim();
    if (!value || ["unknown", "not detected", "none", "null"].includes(value.toLocaleLowerCase())) continue;
    suggestions[mapping.field] = { value, confidence: mapping.confidence(analysis) };
  }
  return suggestions;
}

export function applyAllSuitableSuggestions<T extends FormWithAIFields>(
  form: T,
  suggestions: AISuggestions,
): { values: T; applied: Partial<Record<AutoFillField, string>> } {
  const values = { ...form };
  const applied: Partial<Record<AutoFillField, string>> = {};
  for (const [field, suggestion] of Object.entries(suggestions) as [AutoFillField, AISuggestion][]) {
    if (!suggestion || suggestion.confidence < 0.6 || values[field].trim()) continue;
    values[field] = suggestion.value;
    applied[field] = suggestion.value;
  }
  return { values, applied };
}

export function applySingleSuggestion<T extends FormWithAIFields>(
  form: T,
  field: AutoFillField,
  suggestions: AISuggestions,
): T {
  const suggestion = suggestions[field];
  return suggestion ? { ...form, [field]: suggestion.value } : form;
}

export function clearUnmodifiedAISuggestions<T extends FormWithAIFields>(form: T, applied: Partial<Record<AutoFillField, string>>): T {
  const values = { ...form };
  for (const [field, aiValue] of Object.entries(applied) as [AutoFillField, string][]) {
    if (values[field] === aiValue) values[field] = "";
  }
  return values;
}

export function confidenceCategory(confidence: number): "High" | "Medium" | "Low" {
  if (confidence >= 0.9) return "High";
  if (confidence >= 0.6) return "Medium";
  return "Low";
}
