# Scientific Typography, Symbol Accuracy & EN/ZH Bilingual Layout Rules

Use this reference during **Phase 2 (Layout Planning)**, **Phase 3 (Prompt Authoring)**, and **Phase 4 (Visual Audit)**.

---

## 1. Text, Number, Unit & Scientific Symbol Accuracy

### 1.1 High-Risk Character Traps (Check Twice at 3× Zoom)
Image-editing models frequently introduce subtle single-character errors on scientific figures. Always spell-check these categories explicitly:
- **Near-identical acronyms / biological names**: `MAPs` vs. `MMPs`, `IL-1β` vs. `IL-1B`, `TNF-α` vs. `TNF-a`, `NF-κB` vs. `NF-kB`, `CD4⁺` vs. `CD4+`, `p53` vs. `P53`.
- **Confusable glyphs**: `O` (letter) vs. `0` (zero), `l` (lowercase L) vs. `I` (uppercase i) vs. `1` (one), `-` (hyphen) vs. `−` (minus sign U+2212) vs. `–` (en-dash).
- **Greek letters**: `α, β, γ, δ, Δ, ε, η, θ, κ, λ, μ, π, ρ, σ, Σ, τ, φ, ψ, ω, Ω` — never allow the model to substitute Latin lookalikes (`u` for `μ`, `a` for `α`, `B` for `β`, `A` for `Δ`) unless the input text itself uses ASCII.
- **Math & comparison operators**: `≤, ≥, ≠, ≈, ±, ×, ÷, ·, ∞, ∑, ∏, ∫, ∂, ∇, →, ←, ↔, ⇌`.
- **Subscripts & superscripts**: Chemical formulas (`H₂O`, `CO₂`, `O₂`, `Fe₃O₄`, `Ca²⁺`), statistical/math terms (`R²`, `r²`, `χ²`, `xᵢ`, `ŷ`, `10⁻³`, `10⁶`), compound SI units (`m²·g⁻¹`, `mg·mL⁻¹`, `mol·L⁻¹`, `cm⁻¹`).
- **Temperature & angle units**: `°C`, `°`, `Å` (do not turn `°C` into `oC` or `0C`).

### 1.2 Scientific Notation & Unit Conventions
- Keep **number + unit** coupled on the same line (e.g., `20 mg/mL`, `37 °C`, `50 μm`, `p < 0.05`, `n = 6`). Never wrap a line between a number and its unit or between a comparator (`<`, `=`, `≤`) and its threshold.
- Preserve **exact capitalization** of SI prefixes and units: `mL` (not `ml` if input uses `mL`), `kPa`, `MPa`, `mM`, `μM`, `nm`, `Hz`, `kV`, `eV`.
- Respect `/input/font_rules.json` for italic vs. upright styling (in standard scientific publishing, single-letter math/statistical variables such as *p*, *n*, *R*², *x*, *y* are italicized when requested, while units, chemical formulas, numbers, and abbreviations remain upright).

---

## 2. Strict Language Version Control

Resolve `target_language` strictly from `/input/capability_scope.json`, `/input/font_rules.json`, and `/input/task.md`:

### 2.1 `EN_ONLY` (Keep English)
- Triggered when the original figure is in English and the task requests targeted text/formula/title/deletion edits without translation (even if `task.md` instructions are written in Chinese!).
- **Hard rules**:
  - Write image-editing prompts in **English**.
  - Explicitly state: `Keep ALL labels, titles, axes, legends, and annotations strictly in English. Do NOT translate any English text into Chinese.`
  - Verify zero stray Chinese characters appear anywhere in the edited image.

### 2.2 `ZH_ONLY` (Convert to Chinese via Confirmed Glossary)
- Triggered when the task requests Chinese output using `/input/terms.json` or an inline confirmed mapping table in `task.md`.
- **Hard rules**:
  - Use **exact verbatim Chinese terms** from `terms.json` / `task.md`. Never substitute synonyms (e.g., do not change `特征提取` to `提取特征` or `损失函数` to `代价函数`).
  - **Preserve untranslated technical tokens** explicitly retained by the glossary or standard scientific convention: mathematical symbols/formulas (`L_total`, `x_t`, `θ`, `f(x)`), variable names, units, numbers, and acronyms marked as keep-in-English (e.g., `CNN`, `Transformer`, `ReLU`, `MLP`, `AUC`, `ROC`).
  - Do **not** leave stray untranslated English prose labels that are present in `terms.json`.
  - Follow Chinese font preferences in `/input/font_rules.json` (typically clean sans-serif such as Noto Sans CJK SC / Source Han Sans / SimHei / PingFang SC for diagrams, or serif SimSun / Noto Serif CJK SC only if explicitly mandated).

### 2.3 `BILINGUAL_ZH_EN` / `BILINGUAL_EN_ZH` (Chinese-English Bilingual)
- Triggered when the task explicitly asks for a bilingual figure.
- **Hard rules**:
  - **Unified vertical stacking order**: Pick ONE consistent order across the ENTIRE figure according to `task.md` / `font_rules.json` (default when unspecified: Primary language on Line 1, Secondary language on Line 2; never mix ZH-over-EN in one box and EN-over-ZH in a sibling box).
  - **Visual hierarchy**:
    - Primary line: 100% weight/size (regular or semi-bold matching original node hierarchy).
    - Secondary line: 78%–85% of primary font size (never below the minimum readable size in `font_rules.json`), slightly lighter weight or same color with tight, crisp inter-line spacing (`1.12–1.22×`), and clearly separated from sibling labels (`≥ 1.5×` pair-gap).
  - **Paired wrapping**: If a long label wraps, keep all lines of Language A grouped together above all lines of Language B (never interleave Line 1 ZH / Line 1 EN / Line 2 ZH / Line 2 EN).
  - **Font pairing**: Match clean geometric/humanist sans-serif Latin (Arial / Helvetica / DejaVu Sans / Liberation Sans) with clean sans-serif CJK (Noto Sans CJK / Source Han Sans / Microsoft YaHei / SimHei), respecting `font_rules.json` first.
  - **Single-language exceptions**: Pure formulas (`y = Wx + b`), standalone numeric tick labels (`0, 20, 40`), and universal chemical/SI symbols (`H₂O`, `μm`) stay single-line rather than duplicated identically on two lines unless the task explicitly asks otherwise.

---

## 3. Long Labels, Wrapping & Layout Reflow

When replacing a short label/title with a longer one (or expanding to bilingual):

### 3.1 Absolute Rule: Preserve 100% of Scientific Qualifiers
- **Never** delete adjectives, conditions, concentrations, time points, populations, statistical caveats, or scope qualifiers (e.g., `"in vitro"`, `"post-treatment"`, `"多尺度注意力机制下的"`, `"基于非靶向代谢组学的"`) just to fit a narrow box.

### 3.2 Three-Tier Fit Resolution Hierarchy
Apply adjustments in strict priority order (stop as soon as fit is clean and readable):

1. **Tier 1 — Semantic Multi-Line Wrapping** (preferred; zero geometry disturbance):
   - Balance line widths so Line 1 and Line 2 have similar visual lengths (avoid 90% / 10% lopsided splits and avoid 1–2 character orphan widows).
   - Break at natural semantic boundaries:
     - English: after punctuation (`,`, `:`, `;`), before prepositions/conjunctions (`of`, `for`, `with`, `via`, `and`, `in`, `under`), or before a parenthetical abbreviation `(...)`.
     - Chinese: between semantic phrases/clauses, after `的/与/及/和/基于/面向` boundaries (never splitting a 2–4 character technical noun compound such as `类风湿关节炎` or `卷积神经网络`).
   - Never break inside an atomic token (`20 mg/mL`, `p < 0.05`, `MMP-9`, `CO₂`, `(G04)`).
   - Keep max lines ≤ 2 for small flowchart nodes and ≤ 2–3 for top titles/banners.

2. **Tier 2 — Controlled Font-Size Stepping** (respecting `font_rules.json` floor):
   - Scale down gently by 5%–15% (staying above the minimum size in `font_rules.json`).
   - **Preserve hierarchy**: `Main Title > Panel/Section Header > Node Label > Edge/Axis Annotation > Footnote`.
   - Maintain **sibling parity**: if one node in a row scales down noticeably (e.g. > 15%), harmonize sibling node font sizes slightly if doing so prevents visual imbalance, without shrinking already small text below legibility.

3. **Tier 3 — Safe Container / Margin Adaptation** (only when Tier 1 + Tier 2 still risk overflow or occlusion):
   - Expand the containing box vertically (preferred in horizontal flowcharts) or slightly horizontally into empty whitespace, preserving exact box border style, corner radius, fill color, and alignment with adjacent boxes.
   - For a long top title (`G04-R04` archetype): extend/center across the upper header margin using 2 balanced lines; if needed, add minimal breathing room at the top margin while keeping the entire diagram body below unchanged.
   - For external callout labels: nudge slightly along the existing alignment axis into nearby whitespace and keep the pointer/leader line cleanly aimed at the exact target graphic without crossing arrows or curves.

---

## 4. Clean Text & Threshold Deletion Playbook

When a task instructs deleting specific text (e.g., removing a threshold value such as `> 0.5`, `p < 0.01`, `阈值 ≥ ...`, or an unwanted sub-label):
1. **Define exact deletion scope**: Identify the exact characters to remove, plus any attached orphan parentheses, separators (`|`, `/`, `,`, `:`), or tiny standalone pill/badge that exists *solely* to hold the deleted threshold.
2. **Define exact protection boundary**: Explicitly preserve the main node title, box border, connecting arrow shaft/arrowhead, axis ticks, data curves, and nearby non-target annotations.
3. **Seamless background reconstruction**: Instruct the image-editing model to reconstruct the underlying fill color, subtle gradient, grid line, or continuous line segment behind the removed text with zero blurry smudges, gray ghosts, or broken strokes.
4. **Re-centering (when applicable)**: If removing a secondary line inside a centered box leaves awkward empty space at the bottom of the box, gently vertically re-center the remaining title inside that box—only if it does not disturb surrounding arrows or layout geometry.
5. **Post-edit verification**: Inspect a 3× zoom crop of the deletion zone and confirm in `labels_check.json` that `observed_text == ""` (absent), background is clean, and adjacent anchors are completely intact.
