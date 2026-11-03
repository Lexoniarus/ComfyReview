import { describe, expect, it } from "vitest";

import {
  combinationPromptPatch,
  imagePromptState,
} from "../../static/js/playground/generator-prompt-projector.js";

describe("Image prompt projection", () => {
  it("keeps current selections and randomizes missing catalog groups", () => {
    const state = imagePromptState({
      availability: "catalog_adaptable",
      selections: [
        {
          kind: "character",
          component_uid: "character-a",
          revision_uid: "character-revision-a",
          position: 0,
        },
      ],
      loras: [
        {
          lora_uid: "lora-a",
          revision_uid: "lora-revision-a",
          provider_name: "style.safetensors",
          model_strength: 0.8,
          clip_strength: 0.7,
        },
      ],
    });

    expect(state.selections[0]).toEqual({
      kind: "character",
      mode: "fixed",
      component_uid: "character-a",
      revision_uid: "character-revision-a",
    });
    expect(
      state.selections.slice(1).every((item) => item.mode === "random"),
    ).toBe(true);
    expect(state.loras).toEqual([
      expect.objectContaining({
        lora_uid: "lora-a",
        revision_uid: "lora-revision-a",
      }),
    ]);
  });

  it("rejects images without an adaptable Character selection", () => {
    expect(() =>
      imagePromptState({ availability: "unavailable", selections: [] }),
    ).toThrow("keine kataloggebundene Character-Zuordnung");
  });
});

describe("Combination prompt projection", () => {
  it("projects only supplied kinds as fixed selections", () => {
    expect(
      combinationPromptPatch([
        { kind: "scene", component_uid: "scene-a" },
        {
          kind: "outfit",
          component_uid: "outfit-a",
          revision_uid: "outfit-revision-3",
        },
      ]),
    ).toEqual({
      loras: [],
      selections: [
        {
          kind: "scene",
          mode: "fixed",
          component_uid: "scene-a",
          revision_uid: null,
        },
        {
          kind: "outfit",
          mode: "fixed",
          component_uid: "outfit-a",
          revision_uid: "outfit-revision-3",
        },
      ],
    });
  });

  it("rejects duplicate kinds, unknown kinds, missing UIDs, and empty input", () => {
    expect(() =>
      combinationPromptPatch([
        { kind: "scene", component_uid: "scene-a" },
        { kind: "scene", component_uid: "scene-b" },
      ]),
    ).toThrow("Prompt-Rolle mehrfach vorhanden: scene");
    expect(() =>
      combinationPromptPatch([{ kind: "unknown", component_uid: "item-a" }]),
    ).toThrow("Unbekannte Prompt-Rolle: unknown");
    expect(() =>
      combinationPromptPatch([{ kind: "outfit", component_uid: " " }]),
    ).toThrow("Prompt-Rolle unvollständig: outfit");
    expect(() => combinationPromptPatch([])).toThrow(
      "Combination enthält keine Prompt-Auswahlen.",
    );
    expect(() => combinationPromptPatch("not-selections")).toThrow(
      "Combination enthält keine Prompt-Auswahlen.",
    );
  });
});
