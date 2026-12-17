# Image-Editing Prompt Engineering Patterns

Use these structured templates during **Phase 3 (Pass 1)** and **Phase 4 (Refinement / Gated Inpaint)**. Replace every `{{PLACEHOLDER}}` with exact data from `/app/work/case_manifest.json` and `/app/work/layout_plan.json`.

---

## Core Prompting Principles for Scientific Figures

1. **Always pass the source image** (`original.png` or the context-padded local crop) as the image-editing input.
2. **Match prompt language to language lock**:
   - If `target_language == EN_ONLY`, write the entire prompt in **English**.
   - If `target_language == ZH_ONLY` or `BILINGUAL_*`, write crystal-clear structural instructions (English or bilingual instructions with verbatim quoted Chinese target strings so the model renders CJK glyphs cleanly without misinterpreting instructions as text to draw).
3. **Quote verbatim strings + spell tricky tokens**: Wrap exact replacement text in double quotes and add parenthetical character/symbol guidance for homoglyphs, Greek letters, formulas, and subscripts/superscripts.
4. **Separate `EDIT TARGETS` from `STRICT PRESERVATION ANCHORS`**: Image-editing models hallucinate far less when explicitly told *what must stay pixel-identical*.
5. **Specify exact line breaks**: Write `Line 1: "..." / Line 2: "..."` explicitly instead of hoping the model guesses safe line breaks.

---

## Template 1: Mode A — Surgical Spot Typo / Single-Label Replacement (English-Locked)

*Ideal for archetypes like `G04-R01` (e.g., `MAPs → MMPs` on a biomedical figure), applied to a generous context-padded local crop or full image.*

```text
TASK: Perform a precise, minimal text-only correction on the provided scientific figure image.

STRICT LANGUAGE LOCK:
- All text in this image MUST remain strictly in English. Do NOT translate any label into Chinese or any other language.

EXACT TEXT REPLACEMENT (1 change only):
- Target location: {{REGION_DESCRIPTION}} (center of the provided crop / region {{BBOX_DESC}}).
- Replace the exact text "{{ORIGINAL_TEXT}}" with "{{TARGET_TEXT}}" ({{SPELLING_NOTE}}, e.g., capital M, capital M, capital P, lowercase s — NOT MAPs).
- Match the original font family ({{FONT_FAMILY}}), font weight, font size, text color, alignment, and crisp anti-aliased rendering of the original label.

STRICT PRESERVATION RULES:
- Keep EVERY other pixel, word, symbol, arrow, cell/organ/diagram icon, line, box border, color, shading, and background texture completely unchanged.
- Do NOT move, resize, recolor, or restyle any graphic element or adjacent label (specifically preserve: {{ADJACENT_ANCHORS}}).
- Preserve exact image resolution and aspect ratio with crisp, publication-grade typography and zero blur or artifacts.
```

---

## Template 2: Mode A / B — Multi-Spot Text & Scientific Formula Correction

*Ideal for archetypes like `G04-R03` (horizontal flowchart with multiple text + mathematical/chemical formula corrections).*

```text
TASK: Apply ONLY the {{N}} exact text and scientific formula corrections listed below on the provided scientific flowchart.

STRICT LANGUAGE LOCK:
- Target language: {{TARGET_LANGUAGE_RULE}}. Do NOT alter the language of any label outside the explicit edits below.

EXACT NUMBERED EDITS:
1. [Location: {{LOC_1}}]
   - Current text: "{{ORIG_1}}"
   - Replace with exact text: "{{TARGET_1}}"
   - Symbol/character verification: {{SYMBOL_NOTE_1}} (render subscripts/superscripts, Greek letters, math operators, and units with exact scientific typography).
   - Wrapping & fit: {{WRAP_RULE_1}}.

2. [Location: {{LOC_2}}]
   - Current text: "{{ORIG_2}}"
   - Replace with exact text: "{{TARGET_2}}"
   - Symbol/character verification: {{SYMBOL_NOTE_2}}.
   - Wrapping & fit: {{WRAP_RULE_2}}.

3. [Location: {{LOC_3}}]
   - Current text: "{{ORIG_3}}"
   - Replace with exact text: "{{TARGET_3}}"
   - Symbol/character verification: {{SYMBOL_NOTE_3}}.
   - Wrapping & fit: {{WRAP_RULE_3}}.

TYPOGRAPHY & PRESERVATION RULES:
- Follow font style: {{FONT_RULES_SUMMARY}}.
- Maintain crisp rendering of all subscripts, superscripts, Greek letters, operators (≤, ≥, ±, ×, →), and units.
- Keep all boxes, horizontal flowchart layout, arrow directions, arrowheads, colors, borders, spacing, and ALL non-listed text labels 100% unchanged.
- No text overlap, no clipped characters, no blurry smudges.
```

---

## Template 3: Mode B — Full-Figure Confirmed-Glossary Chinese Translation (`terms.json`)

*Ideal for archetypes like `G04-R02` (algorithm flowchart translated strictly into Chinese using `terms.json`).*

```text
TASK: Convert the text labels in the provided scientific flowchart into Simplified Chinese strictly following the confirmed terminology mapping table below, while keeping the entire diagram structure, boxes, arrows, colors, and math symbols unchanged.

STRICT LANGUAGE & TERMINOLOGY LOCK:
- Output language: Simplified Chinese (简体中文) ONLY, EXCEPT for technical abbreviations, variable symbols, numbers, units, and mathematical formulas explicitly marked KEEP AS-IS.
- Use the EXACT verbatim Chinese strings from the mapping table below. Do NOT paraphrase, invent synonyms, or drop any characters.
- Do NOT produce a bilingual version unless explicitly requested; replace English source labels cleanly with their confirmed Chinese targets.

EXACT REGION-INDEXED TERMINOLOGY MAPPING:
{{NUMBERED_TERM_MAPPINGS}}
(Format each line as:
  1. [{{REGION}}] "{{SOURCE_EN}}" -> "{{TARGET_ZH}}" (wrap: {{EXACT_LINE_BREAKS}})
  ...)

EXPLICIT KEEP-AS-IS TOKENS (DO NOT TRANSLATE):
- {{KEEP_AS_IS_LIST}} (e.g., math variables, formulas, numbers, units, retained acronyms)

TYPOGRAPHY & LAYOUT RULES:
- Chinese font style: {{CJK_FONT_STYLE}} (clean, crisp sans-serif CJK typography matching {{FONT_RULES_SUMMARY}}).
- Latin/math font style: {{LATIN_FONT_STYLE}} (clean sans-serif matching scientific publication style).
- Maintain consistent font size hierarchy across title, section headers, sibling flowchart blocks, and edge labels.
- Center text cleanly inside each existing box with comfortable padding. Use the exact line breaks specified above so zero text overflows box borders or collides with arrows.
- Keep the exact number of boxes, exact box positions/colors/borders, exact arrow connections and directions, and exact background style identical to the original image.
```

---

## Template 4: Mode B — Chinese-English Bilingual Stacked Layout

*Ideal for hidden bilingual test cases (`BILINGUAL_ZH_EN` or `BILINGUAL_EN_ZH`).*

```text
TASK: Convert the provided scientific figure into a clean Chinese-English bilingual publication figure using the exact confirmed bilingual pairs below.

STRICT BILINGUAL LAYOUT CONTRACT:
- Every mapped label MUST display BOTH languages stacked vertically in the EXACT same order across the entire figure:
  - Top line (Primary, 100% size): {{PRIMARY_LANG}}
  - Bottom line (Secondary, ~80% size, crisp and readable): {{SECONDARY_LANG}}
- Never mix language order between boxes. Never omit either language on any mapped label.
- Pure numeric ticks, standalone mathematical equations, and universal units/symbols ({{SINGLE_LINE_TOKENS}}) remain single-line.

EXACT BILINGUAL LABEL TABLE:
{{NUMBERED_BILINGUAL_MAPPINGS}}
(Format each entry with explicit lines:
  1. [{{REGION}}]
     Top: "{{PRIMARY_TEXT_WITH_EXACT_BREAKS}}"
     Bottom: "{{SECONDARY_TEXT_WITH_EXACT_BREAKS}}"
  ...)

TYPOGRAPHY & COLLISION PREVENTION:
- Font pairing: {{CJK_FONT_STYLE}} for Chinese + {{LATIN_FONT_STYLE}} for English/numbers ({{FONT_RULES_SUMMARY}}).
- Keep tight spacing inside each bilingual pair (line-height ~1.15) and generous separation from borders, arrows, and neighboring labels.
- Slightly expand box height vertically ONLY if needed to prevent clipping, keeping box widths, colors, alignment, and arrow topology intact.
- Preserve all non-text graphics, icons, curves, colors, and logical arrow connections identically.
```

---

## Template 5: Mode A / B / Hybrid — Long-Title Reflow + Clean Threshold Deletion

*Ideal for archetypes like `G04-R04` (technical roadmap with short→long title replacement and threshold deletion).*

```text
TASK: Apply the following exact long-title replacement and clean text deletion on the provided scientific technical roadmap figure.

STRICT LANGUAGE LOCK:
- {{TARGET_LANGUAGE_RULE}}.

EDIT 1 — LONG TITLE REPLACEMENT (ZERO QUALIFIER DELETION):
- Location: {{TITLE_LOCATION}}
- Replace "{{OLD_TITLE}}" with the COMPLETE verbatim title below (do NOT shorten, abbreviate, or omit ANY scientific word or qualifier):
  Line 1: "{{NEW_TITLE_LINE_1}}"
  Line 2: "{{NEW_TITLE_LINE_2}}"
  {{OPTIONAL_LINE_3}}
- Typography: {{TITLE_FONT_RULE}}. Slightly reduce title font size only if needed (while keeping it clearly larger than all section/node headings) and center cleanly inside the header area with balanced margins. Do NOT let the title touch or overlap the diagram boxes or arrows below.

EDIT 2 — CLEAN THRESHOLD DELETION:
- Location: {{DELETION_LOCATION}}
- COMPLETELY REMOVE the text "{{TEXT_TO_DELETE}}" (and any attached orphan parentheses/separator belonging solely to it).
- Seamlessly reconstruct the underlying background fill, border, or continuous line behind the deleted text so there are zero ghost letters, gray smudges, or broken strokes.
- Keep the surrounding box, arrow, and adjacent label "{{ADJACENT_LABEL_TO_KEEP}}" completely intact and sharp.

STRICT PRESERVATION RULES:
- Keep ALL other boxes, workflow steps, arrows, icons, colors, and text labels across the technical roadmap 100% unchanged.
```

---

## Template 6: Targeted Refinement Pass (Pass 2 / Pass 3)

*Use ONLY after auditing Pass 1 zoom crops. Prefer Mode A localized crop editing when only 1–2 spots failed.*

```text
TASK: Fix ONLY the {{K}} specific rendering defect(s) listed below on the provided figure image. All other labels and graphics are already verified correct and MUST NOT change.

DEFECTS TO FIX:
{{NUMBERED_DEFECT_LIST}}
(Example:
  1. [Location: {{LOC}}] Currently misrendered as "{{OBSERVED_WRONG}}". Fix to exact verbatim string "{{EXPECTED_EXACT}}" ({{CHAR_BY_CHAR_NOTE}}).
  2. [Location: {{LOC}}] Text slightly touches the right box border. Wrap cleanly as Line 1: "..." / Line 2: "..." and center inside the box with clean padding.)

STRICT LOCKS:
- Do NOT alter any already-correct label (specifically lock: {{VERIFIED_CORRECT_LABELS}}).
- Keep original resolution, aspect ratio, colors, arrows, boxes, and background completely unchanged.
```

---

## Template 7: Clean Erasure / Inpaint Prompt (For Deletions or Gated Pass-3 Rescue)

```text
TASK: Cleanly erase ONLY the text "{{TEXT_TO_ERASE}}" located at {{LOCATION_IN_CROP}} in the provided image crop.

INSTRUCTIONS:
- Remove every pixel of the letters/symbols "{{TEXT_TO_ERASE}}".
- Seamlessly fill the erased space with the exact surrounding background color, gradient, texture, or continuous grid/border line.
- Do NOT add any new text or symbols in its place.
- Keep every other graphic, border, arrow, and neighboring label ({{NEIGHBORS}}) 100% pixel-identical.
```
