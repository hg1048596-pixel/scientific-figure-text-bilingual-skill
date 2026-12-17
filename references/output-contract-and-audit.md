# Output Contract, Label Verification Schema & Audit Rubric

Use this reference during **Phase 4 (Visual Audit)**, **Phase 5 (Writing Deliverables)**, and **Phase 6 (Validation)**.

---

## 1. Dynamic `output_contract` Resolution

Always read `/input/case.json` dynamically—never hardcode filenames. Typical structure:

```json
{
  "case_id": "G04-R01",
  "topic_id": "G04",
  "title": "...",
  "output_root": "/app/output",
  "output_contract": {
    "figure": {
      "type": "path",
      "required": true,
      "value": "figure.png"
    },
    "labels_check": {
      "type": "path",
      "required": true,
      "value": "labels_check.json"
    }
  }
}
```

### Delivery Rules
1. For every entry `(key, spec)` in `output_contract`:
   - If `spec.type == "path"`, write the real artifact to `<output_root>/<spec.value>` (for example `/app/output/figure.png` and `/app/output/labels_check.json`).
   - Do **not** create extra unrequested language versions of the figure in `/app/output/`. Keep intermediate crops, grids, diffs, and raw passes inside `/app/work/`.
2. Write `/app/output/result.json` with:
   - `"case_id"`: exact string copied from `/input/case.json`.
   - Every key in `output_contract` mapped to its contract value (e.g., `"figure": "figure.png"`, `"labels_check": "labels_check.json"`).
   - If `/input/task.md` specifies additional mandatory keys for `result.json` or `labels_check.json`, include all of them verbatim.

---

## 2. Canonical `/app/output/labels_check.json` Schema

If `/input/task.md` specifies an explicit schema for `labels_check.json`, follow it first. Otherwise, write UTF-8 JSON matching this canonical schema:

```json
{
  "case_id": "G04-R01",
  "topic_id": "G04",
  "target_language": "EN_ONLY",
  "observed_language": "EN_ONLY",
  "language_lock_passed": true,
  "font_rules_applied": true,
  "edit_mode": "mode_a_surgical_spot",
  "iterations_used": 1,
  "summary": {
    "total_checked_items": 4,
    "required_edits_total": 1,
    "required_edits_passed": 1,
    "deletions_total": 0,
    "deletions_passed": 0,
    "preserved_anchors_checked": 3,
    "preserved_anchors_passed": 3,
    "terms_glossary_total": 0,
    "terms_glossary_matched": 0,
    "overall_pass": true
  },
  "items": [
    {
      "id": "E01",
      "action": "replace",
      "region": "center-right pathway label",
      "bbox_norm_1000": [540, 410, 625, 455],
      "original_text": "MAPs",
      "expected_text": "MMPs",
      "observed_text": "MMPs",
      "exact_match": true,
      "symbol_unit_verified": true,
      "qualifiers_preserved": true,
      "language_expected": "en",
      "language_observed": "en",
      "layout_ok": true,
      "verification_method": "vlm_zoom_crop_3x",
      "status": "passed",
      "notes": "Confirmed capital M, capital M, capital P, lowercase s at 3x zoom; adjacent arrows and labels unchanged."
    }
  ],
  "layout_audit": {
    "no_text_overlap": true,
    "no_graphic_or_arrow_occlusion": true,
    "no_border_or_canvas_clipping": true,
    "balanced_font_hierarchy": true,
    "crisp_readability_and_contrast": true,
    "clean_deletion_background": true
  },
  "preservation_audit": {
    "dimensions_matched_original": true,
    "aspect_ratio_preserved": true,
    "non_target_graphics_intact": true,
    "arrow_topology_preserved": true,
    "color_palette_preserved": true,
    "changed_pixel_ratio": 0.0042,
    "outside_target_drift_detected": false
  },
  "limitations": []
}
```

### Field Discipline
- **`action` values**: `"replace"`, `"formula_fix"`, `"translate"`, `"bilingual"`, `"long_label_reflow"`, `"delete"`, `"preserve"`.
- **For `delete` items**: Set `expected_text: ""`, confirm `observed_text: ""` at 3× zoom, set `exact_match: true` only when zero ghost remnants remain, and note background restoration quality.
- **For `terms.json` cases**: Include **every** term entry from `terms.json` (both translated terms and keep-as-is terms) in `items[]` so coverage is 100% auditable.
- **For `preserve` anchors**: Include at least 2–5 sampled untouched critical labels/structures across different quadrants of the figure to document non-target preservation.
- **For failed/uncertain items**: Never mark `exact_match: true` or `status: "passed"` if the visual/OCR check showed an error or could not verify legibility! Record the real `observed_text`, set `status: "failed"` or `"warning"`, and explain honestly in `limitations`.

---

## 3. Canonical `/app/output/result.json` Schema

```json
{
  "case_id": "G04-R01",
  "topic_id": "G04",
  "status": "completed",
  "figure": "figure.png",
  "labels_check": "labels_check.json",
  "target_language": "EN_ONLY",
  "edit_strategy": "mode_a_surgical_spot_with_feathered_composite",
  "iterations_used": 1,
  "tools_used": {
    "image_edit_tool": "<actual runtime tool or API used>",
    "visual_inspection_tool": "<actual VLM/vision tool or OCR used>",
    "helper_scripts": [
      "inspect_case.py",
      "plan_layout.py",
      "image_ops.py",
      "validate_outputs.py"
    ]
  },
  "verification_summary": {
    "contract_validated": true,
    "all_required_labels_passed": true,
    "language_lock_passed": true,
    "layout_audit_passed": true,
    "non_target_preservation_passed": true
  },
  "known_limitations": []
}
```

---

## 4. Six-Point Visual Audit Rubric (Phase 4)

Inspect BOTH the full candidate image AND every 2×–4× side-by-side zoom crop (`zoom_passK/`) against all six criteria:

| # | Check | Pass Criteria | Fail Action |
|---|---|---|---|
| 1 | **Verbatim Character & Symbol Fidelity** | Every letter, case, digit, Greek symbol, operator, subscript/superscript, unit, and term matches expected text 100%. Zero dropped qualifiers. | Targeted refinement pass (or gated Pass-3 inpaint + precision render if still misrendered). |
| 2 | **Language Version Lock** | Strict match to `EN_ONLY`, `ZH_ONLY`, or `BILINGUAL_*`. Zero unrequested translations, zero stray wrong-language labels, consistent bilingual top/bottom order. | Re-prompt with stronger explicit language lock + region-specific fix. |
| 3 | **Overlap & Occlusion Free** | Zero text-on-text overlap; zero text covering arrows, arrowheads, data curves, icons, or box borders. | Adjust semantic line-breaks / font step-down / slight vertical box expansion. |
| 4 | **Typography & Hierarchy Balance** | Matches `font_rules.json`; clear title > header > node > annotation hierarchy; sibling boxes look visually harmonious; no microscopic illegible text. | Specify explicit relative size anchors against sibling boxes in Pass 2 prompt. |
| 5 | **Clean Deletions** | Deleted thresholds/tags are 100% gone with seamless background/line fill and intact adjacent text/borders. | Re-run localized clean-erasure inpaint prompt on cropped zone and composite. |
| 6 | **Non-Target Structure Preservation** | Same panel count, box count, arrow directions, colors, legends, dimensions, and untouched labels. Diff heatmap shows no unexpected drift outside edited regions. | Use `image_ops.py composite` to preserve lossless untouched regions from `original.png`, or tighten preservation anchors in Pass 2. |

---

## 5. Truthfulness Requirements

- Never report `"all_required_labels_passed": true` if any check failed or could not be visually inspected.
- Never claim OCR or VLM inspection was performed if the corresponding tool was unavailable in the runtime environment—state the exact tool(s) actually used.
- If the runtime environment lacks an image-editing tool or fails due to API outage/quota, set `"status": "blocked_or_partial"` in `result.json`, record the exact error factually in `known_limitations`, and never fabricate a fake edited image or fake pass check.
