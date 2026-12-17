---
name: scientific-figure-text-bilingual-edit
description: Edit and verify text labels, scientific symbols, formulas, long titles, deletions, and EN/ZH/bilingual typography in scientific figures via image-editing models while strictly preserving non-target graphics, visual relationships, language version locks, and Harbor output contracts.
---

# Scientific Figure Text Correction & EN/ZH Bilingual Typesetting Skill

Use this Skill whenever asked to correct text labels, scientific symbols, formulas, units, long titles, deletions, Chinese/English translations from a confirmed glossary (`terms.json`), or EN/ZH bilingual layouts on an existing scientific figure (`original.png`).

Default paths in the Harbor DeepSeek Harness runtime (override via CLI flags when reused outside Harbor):
- Skill root: `SKILL_DIR=/skills/weekly-skill` (if running outside Harbor, locate the directory containing this `SKILL.md`)
- Runtime inputs: `/input/case.json`, `/input/task.md`, `/input/original.png`, `/input/capability_scope.json`, `/input/font_rules.json`, optional `/input/terms.json`
- Scratch workspace: `/app/work`
- Final deliverables: `/app/output` (including `/app/output/result.json` and every file required by `output_contract`)

---

## Hard Invariants (Never Violate)

1. **Always Edit the Source Figure via Image-Editing Model**: Pass `/input/original.png` (or a context-padded local crop for Mode A spot edits) to the runtime image-editing/generation model. Never regenerate a diagram from text alone.
2. **Strict Language Lock**: Determine `target_language` (`EN_ONLY`, `ZH_ONLY`, `BILINGUAL_ZH_EN`, `BILINGUAL_EN_ZH`) strictly from `/input/capability_scope.json`, `/input/font_rules.json`, and `/input/task.md`—**never** from the language in which the prompt is written. Never translate an English figure into Chinese just because `task.md` is written in Chinese. Produce **only** the requested language version(s); do not generate extra unrequested language variants.
3. **Zero Qualifier Deletion & Verbatim Fidelity**: Copy every target string, scientific symbol (`α, β, μ, ±, ≤, ≥, →, °C`), subscript/superscript (`H₂O`, `R²`, `m²·g⁻¹`), unit, and confirmed `terms.json` entry **character-for-character**. Never shorten, paraphrase, or drop scientific qualifiers to make a long label fit—solve fit via semantic line-wrapping, controlled font scaling within `font_rules.json`, or safe box/margin expansion. Do not invent unconfirmed scientific translations outside the given mapping.
4. **Preserve Non-Target Graphics & Relationships**: Keep untouched labels, panel layout, node count, arrow topology/directions, curve geometry, colors, legends, and aspect ratio intact.
5. **Independent Visual Verification & Truthfulness**: Never assume an image-editing pass succeeded without inspecting the rendered output (full view + enlarged crops of every modified label + pixel diff). Record only checks actually performed; never fabricate OCR/visual verification results or conceal unresolved defects.
6. **Budget Guardrail**: Target **1–2** image-editing passes; hard-cap at **3** passes total so execution finishes well inside the 64-request / 900-second Harbor budget. Batch related edits per pass rather than calling the image model one tiny word at a time.

---

## Reference Playbooks (Read On Demand)

- Typography, scientific symbols, bilingual pairing, long-label wrapping, and clean deletion rules: `references/typography-and-bilingual-rules.md`
- Prompt blueprints for image-editing models across all 5 task archetypes and refinement passes: `references/prompt-engineering-patterns.md`
- Dynamic `output_contract`, `labels_check.json`, `result.json`, and 6-point visual audit rubric: `references/output-contract-and-audit.md`

---

## 6-Phase Execution SOP

### Phase 1: Case & Environment Discovery

Run `inspect_case.py` first to parse all `/input/*` files, inspect `original.png`, discover `environment/resources.yaml`, and check installed Python imaging/OCR tools:

```bash
python3 /skills/weekly-skill/scripts/inspect_case.py \
  --input-dir /input \
  --work-dir /app/work \
  --out /app/work/case_manifest.json
```

Then read:
1. `/app/work/case_manifest.json` (plus full verbatim `/input/task.md`, `/input/capability_scope.json`, `/input/font_rules.json`, and `/input/terms.json` if present).
2. `environment/resources.yaml` (if found) and your runtime tool list to identify:
   - The **exact image-editing tool/API** available in this container.
   - The **exact vision/image-inspection tool** (and optional local OCR) available for visual verification.
3. **Full-Figure Occurrence Scan**: Visually inspect `/input/original.png` completely. If width or height > 1200 px, generate a normalized `0..1000` coordinate grid overlay first so you can locate every occurrence accurately:

```bash
python3 /skills/weekly-skill/scripts/image_ops.py grid \
  --image /input/original.png \
  --out /app/work/original_grid.png
```

Inspect `original_grid.png` and verify:
- Every occurrence of every target label (watch for repeated labels across multiple panels or legend + diagram!).
- Exact normalized `[x1, y1, x2, y2]` bounding boxes (`0..1000` scale) of target edit regions and nearby anchor elements.
- Whether `task.md` specifies any custom JSON schema for `labels_check.json` or `result.json`.

---

### Phase 2: Edit Specification, Language Lock & Layout Plan

Construct `/app/work/edit_spec.json` enumerating **every** required operation (`replace`, `translate`, `bilingual`, `delete`, `preserve`) with exact `original_text`, `target_text`, normalized `bbox`, and `role` (`title`, `header`, `node`, `formula`, `annotation`, `threshold`).

Run `plan_layout.py` to check `terms.json` coverage (100% of glossary entries accounted for), compute visual width expansion ratios (CJK vs. Latin), generate semantic line-break proposals without losing qualifiers, and flag high-risk scientific symbols:

```bash
python3 /skills/weekly-skill/scripts/plan_layout.py \
  --spec /app/work/edit_spec.json \
  --font-rules /input/font_rules.json \
  --terms /input/terms.json \
  --out /app/work/layout_plan.json
```

*(Omit `--terms` if `/input/terms.json` does not exist.)*

Select the **Edit Mode** using this routing table:

| Case Archetype | Mode | Strategy |
|---|---|---|
| 1–5 localized spot fixes (e.g., typo `MAPs→MMPs`, 3 formula/label fixes, isolated threshold deletion) on a dense or large figure | **Mode A: Surgical Spot Edit** | Preferred: extract generous context-padded local crops (`image_ops.py crop`) -> edit each crop with image-edit model at high effective resolution -> verify -> alignment-checked feathered composite onto lossless `original.png` (`image_ops.py composite`). Alternative: full-image edit -> `match-size` -> `diff` -> selective region composite onto `original.png`. |
| Full-figure translation via `terms.json` (ZH), full EN/ZH bilingual conversion, or wide global reflow (e.g., full-width long title reshaping upper canvas) | **Mode B: Full-Image Batched Edit** | Send full `original.png` with a region-indexed verbatim prompt (see `references/prompt-engineering-patterns.md`). After editing, restore exact dimensions (`match-size`) and run `diff` + `zoom-audit`. |
| Mixed case (e.g., wide top long title + isolated internal threshold deletion) | **Hybrid (A + B)** | Either one clean full-image edit followed by selective restoration of any drifted untouched zones, OR edit the full-width header band crop and the isolated threshold crop separately and composite both onto lossless `original.png`. |

Read `references/typography-and-bilingual-rules.md` and `references/prompt-engineering-patterns.md` before authoring the image-editing prompt.

---

### Phase 3: Execute Image-Editing Model (Pass 1)

Follow the exact prompt blueprint for your selected mode from `references/prompt-engineering-patterns.md`:
- **Language of prompt**: When `target_language == EN_ONLY`, write the image-editing prompt in **English** with an explicit `STRICT LANGUAGE LOCK: Keep ALL text in English; do NOT translate anything to Chinese.`
- **Character spelling reinforcement**: For easily misrendered tokens (`MAPs → MMPs`, Greek letters `α, β, μ`, operators `≤, ≥, ±, →`, subscripts/superscripts `CO₂`, `R²`, `m²·g⁻¹`), write BOTH the exact string AND explicit spelling/symbol notes.
- **Explicit line breaks**: Pass the exact pre-wrapped multi-line string from `layout_plan.json` (showing Line 1 / Line 2 / Line 3 explicitly) so the model does not improvise truncation or awkward breaks.
- **Explicit non-target anchors**: Name the unchanged panels, arrows, colors, legends, and sibling labels that must stay untouched.

#### Mode A Local-Crop Helper Commands

```bash
# 1. Extract context-padded crop(s) around target bbox (0..1000 normalized coords)
python3 /skills/weekly-skill/scripts/image_ops.py crop \
  --image /input/original.png \
  --bbox 320,180,480,250 \
  --pad-ratio 1.8 \
  --min-size 512 \
  --out /app/work/crop_01_orig.png \
  --meta-out /app/work/crop_01_meta.json

# 2. Call the runtime image-editing model on /app/work/crop_01_orig.png -> /app/work/crop_01_edited.png

# 3. Alignment-checked feathered composite onto lossless original.png
python3 /skills/weekly-skill/scripts/image_ops.py composite \
  --base /input/original.png \
  --edited-crop /app/work/crop_01_edited.png \
  --meta /app/work/crop_01_meta.json \
  --feather 8 \
  --out /app/work/pass1_candidate.png \
  --report /app/work/composite_01_report.json
```

Check `composite_01_report.json`: if `alignment_warning` is `true` (border mismatch too high, meaning the model zoomed or shifted geometry heavily), do NOT accept a misaligned splice—either increase `--pad-ratio` and retry once, or switch to Mode B full-image edit + selective composite.

#### Mode B Full-Image Post-Processing

```bash
# Restore exact original (W, H) if the image model changed pixel dimensions.
# Add --preserve-ar-pad if aspect_ratio_warning is true (>2.5% bucket snap) to avoid stretching text.
python3 /skills/weekly-skill/scripts/image_ops.py match-size \
  --reference /input/original.png \
  --candidate /app/work/pass1_raw.png \
  --preserve-ar-pad \
  --out /app/work/pass1_candidate.png \
  --report /app/work/size_report.json
```

---

### Phase 4: Multi-Signal Audit & Targeted Refinement (Max 3 Passes)

Never skip visual audit. Run both `diff` and `zoom-audit`:

```bash
# 1. Pixel-diff audit to verify target regions changed and detect unintended drift
python3 /skills/weekly-skill/scripts/image_ops.py diff \
  --original /input/original.png \
  --candidate /app/work/pass1_candidate.png \
  --out /app/work/pass1_diff.png \
  --report /app/work/pass1_diff_report.json

# 2. Generate 2x-4x side-by-side enlarged crops (original vs candidate) for every target bbox + untouched anchors
python3 /skills/weekly-skill/scripts/image_ops.py zoom-audit \
  --original /input/original.png \
  --candidate /app/work/pass1_candidate.png \
  --spec /app/work/edit_spec.json \
  --out-dir /app/work/zoom_pass1
```

Inspect:
1. The **full candidate image** (`pass1_candidate.png`) and **diff image** (`pass1_diff.png`).
2. **Every enlarged side-by-side crop** in `/app/work/zoom_pass1/` using your vision/image-inspection tool (and cross-check with local OCR if installed).
3. Grade every item against the **6-point rubric** (`references/output-contract-and-audit.md`):
   - Exact characters, case, digits, symbols, subscripts/superscripts, units
   - Zero dropped scientific qualifiers
   - Strict language-version match (no unintended translation or mixed stray language)
   - Clean typography (no overlap, no clipping, no occlusion of arrows/curves, balanced font hierarchy)
   - Clean deletions (zero ghost remnants, intact background/borders)
   - Untouched graphics, arrows, colors, and sibling labels preserved

#### Refinement Decision Tree
- **All items PASS**: Copy final verified image to `/app/output/<figure_contract_value>` and proceed to Phase 5.
- **Defects found & pass < 3**:
  - If **1–2 localized labels** failed (while the rest of the figure is clean): run a **Mode A localized crop refinement** on only the failing region(s) and composite onto the already-verified canvas so already-correct labels cannot regress!
  - If **global layout or multiple labels** failed: run a **Pass 2 targeted full-image refinement** listing ONLY the failing items and explicitly locking all passing labels.
- **Stubborn micro-typo / delicate math symbol still fails after Pass 2 (Gated Pass-3 Precision Rescue)**:
  - Only when a tiny formula/symbol (e.g., `MMPs` rendered as `MMPS`, corrupted `μm`, `≤`, `CO₂`) still fails after 2 image-model attempts:
    1. Call the image-editing model with an **erasure/inpaint prompt** on that localized crop to remove only the defective text and seamlessly restore the background.
    2. Run `image_ops.py render-rescue` to render the exact Unicode or Matplotlib mathtext string onto the model-inpainted region with matched font/color/alignment, composite back, and **mandatorily re-inspect the enlarged zoom crop** before accepting.
    3. Truthfully record `hybrid_inpaint_plus_precision_render` in `labels_check.json` and `result.json`.

---

### Phase 5: Write `labels_check.json` & `/app/output/result.json`

Read `references/output-contract-and-audit.md` and verify whether `/input/task.md` mandates specific field names.
1. Place the verified image at `/app/output/<output_contract.figure.value>` (typically `/app/output/figure.png`).
2. Write `/app/output/<output_contract.labels_check.value>` (typically `/app/output/labels_check.json`) covering:
   - Every target edit, every `terms.json` entry (if present), every deletion, and sampled untouched preservation anchors.
   - Observed rendered text from your actual visual/OCR inspection, exact-match verdict, symbol/unit check, language check, layout check, verification method, and honest notes for any residual edge case.
3. Write `/app/output/result.json` containing:
   - Exact `case_id` from `/input/case.json`.
   - Every key from `case.json -> output_contract` mapped to its contract relative path value (e.g., `"figure": "figure.png"`, `"labels_check": "labels_check.json"`).
   - Truthful execution metadata (`status`, `target_language`, `edit_strategy`, `iterations_used`, `tools_used`, `verification_summary`, `known_limitations`).

---

### Phase 6: Mechanical Contract Gatekeeper

Before concluding, run `validate_outputs.py`:

```bash
python3 /skills/weekly-skill/scripts/validate_outputs.py \
  --case /input/case.json \
  --input-dir /input \
  --output-dir /app/output \
  --report /app/work/validation_report.json
```

Fix any error reported by `validate_outputs.py` (non-zero exit code) before finishing. Only finalize once `validate_outputs.py` exits `0` and all visual/contract checks are truthfully recorded.
