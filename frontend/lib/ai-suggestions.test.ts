// @ts-expect-error Bun exposes this built-in only when the test file is run with `bun test`.
import { describe, expect, test } from "bun:test";
import type { FoundImageAnalysis } from "./api";
import {
  applyAllSuitableSuggestions,
  applySingleSuggestion,
  buildAISuggestions,
  clearUnmodifiedAISuggestions,
  confidenceCategory,
  FormWithAIFields,
} from "./ai-suggestions";

const analysis: FoundImageAnalysis = {
  item: "Wireless earbuds",
  category: "Electronics",
  color: "Black",
  brand: "JBL",
  model: "Unknown",
  visible_text: "JBL",
  characteristics: "Charging case",
  description: "Black wireless earbuds in a small case",
  distinctive_features: ["Small case"],
  confidence: {
    item: 0.94,
    category: 0.98,
    color: 0.91,
    brand: 0.72,
    model: 0,
    visible_text: 0.8,
    characteristics: 0.7,
    description: 0.89,
    distinctive_features: 0.7,
  },
  overall_confidence: 0.89,
  status: "analyzed",
  message: "AI suggestions — please review before using.",
};

const emptyForm: FormWithAIFields = {
  item_name: "", category: "", brand: "", model: "", color: "", description: "",
};

describe("AI suggestions for the Found report form", () => {
  test("maps supported fields and ignores unknown model output", () => {
    const suggestions = buildAISuggestions(analysis);
    expect(suggestions.item_name?.value).toBe("Wireless earbuds");
    expect(suggestions.model).toBeUndefined();
    expect(suggestions.brand?.confidence).toBe(0.72);
  });

  test("Use All fills only empty fields with at least medium confidence", () => {
    const suggestions = buildAISuggestions(analysis);
    suggestions.brand = { value: "JBL", confidence: 0.59 };
    const current = { ...emptyForm, category: "My category", brand: "My brand" };
    const result = applyAllSuitableSuggestions(current, suggestions);
    expect(result.values.item_name).toBe("Wireless earbuds");
    expect(result.values.category).toBe("My category");
    expect(result.values.brand).toBe("My brand");
    expect(result.values.model).toBe("");
    expect(result.applied.brand).toBeUndefined();
  });

  test("an explicit Use action can replace a conflicting value", () => {
    const suggestions = buildAISuggestions(analysis);
    const current = { ...emptyForm, brand: "Samsung" };
    const updated = applySingleSuggestion(current, "brand", suggestions);
    expect(updated.brand).toBe("JBL");
    expect(current.brand).toBe("Samsung");
  });

  test("image replacement clears unchanged AI values but preserves user edits", () => {
    const current = { ...emptyForm, item_name: "Wireless earbuds", brand: "JBL Sports" };
    const cleared = clearUnmodifiedAISuggestions(current, { item_name: "Wireless earbuds", brand: "JBL" });
    expect(cleared.item_name).toBe("");
    expect(cleared.brand).toBe("JBL Sports");
  });

  test("confidence is labeled without suggesting certainty", () => {
    expect(confidenceCategory(0.9)).toBe("High");
    expect(confidenceCategory(0.6)).toBe("Medium");
    expect(confidenceCategory(0.59)).toBe("Low");
  });
});
