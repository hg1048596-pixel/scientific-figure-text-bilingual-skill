#!/usr/bin/env python3
"""Phase 2 helper: Deterministic layout width budgeting, semantic line-wrapping,
qualifier-preservation checks, and terms.json coverage verification.

Pure Python 3.8+ standard library (zero external dependencies).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# Atomic scientific tokens that must NEVER be split across line breaks
ATOMIC_SPAN_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*(?:mg/mL|μg/mL|ug/mL|mg·mL⁻¹|m²·g⁻¹|mol·L⁻¹|mol/L|mM|μM|uM|nm|μm|um|mm|cm|kPa|MPa|Hz|kHz|MHz|kV|eV|°C|%|h|min|s)\b)"
    r"|(?:\b[pPrRnN]\s*[<>≤≥=]\s*\d+(?:\.\d+)?)"
    r"|(?:\([^()]{1,18}\))"
    r"|(?:（[^（）]{1,12}）)"
    r"|(?:\b[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9α-ωΑ-Ωβ]+)+\b)"
    r"|(?:\b[A-Za-z0-9]+[₀-₉⁰-⁹⁺⁻]+[A-Za-z0-9₀-₉⁰-⁹⁺⁻·]*)"
)

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
SPECIAL_SYMBOL_RE = re.compile(r"[α-ωΑ-ΩμΔΩ±×÷≤≥≈≠∞∑∏∫∂∇→←↔⇌°Å₀-₉⁰-⁹⁺⁻·]")
THIN_CHARS = set("ilI1.,:;!|'\"()[] ")
SUB_SUP_CHARS = set("₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


def char_visual_width(ch: str) -> float:
    if ch in ("\n", "\r"):
        return 0.0
    if ch in SUB_SUP_CHARS:
        return 0.70
    if ch in THIN_CHARS:
        return 0.50
    eaw = unicodedata.east_asian_width(ch)
    if eaw in ("W", "F"):
        return 1.85
    if ch.isupper():
        return 1.12
    return 0.95


def visual_width(text: str) -> float:
    return sum(char_visual_width(ch) for ch in text)


def tokenize_semantic(text: str) -> List[str]:
    """Split text into wrappable semantic units while preserving atomic scientific spans."""
    text = text.strip()
    if not text:
        return []
    # Protect atomic spans first
    placeholders: Dict[str, str] = {}
    def _repl(match: re.Match) -> str:
        key = f"\x00ATOM{len(placeholders)}\x00"
        placeholders[key] = match.group(0)
        return key

    protected = ATOMIC_SPAN_RE.sub(_repl, text)
    raw_tokens: List[str] = []

    # Split preserving whitespace boundaries for Latin and clause/phrase boundaries for CJK
    segment_re = re.compile(r"\x00ATOM\d+\x00|\s+|[A-Za-z0-9_./+\-=<>≤≥±×÷α-ωΑ-Ω]+|[\u4e00-\u9fff]+|[^\s]")
    for seg in segment_re.findall(protected):
        if seg.isspace():
            continue
        if seg in placeholders:
            raw_tokens.append(placeholders[seg])
            continue
        if CJK_RE.search(seg) and len(seg) > 4:
            # Split long unbroken CJK runs gently at natural 2-4 char chunks (avoiding 1-char orphans)
            pos = 0
            n = len(seg)
            while pos < n:
                rem = n - pos
                if rem <= 4:
                    raw_tokens.append(seg[pos:])
                    break
                if rem == 5:
                    raw_tokens.append(seg[pos : pos + 2])
                    raw_tokens.append(seg[pos + 2 :])
                    break
                # Prefer cutting right after common Chinese linkers if present at offset 2 or 3
                cut = 3
                for offset in (2, 3):
                    if seg[pos + offset - 1] in "的与及和或在中对按由":
                        cut = offset
                        break
                raw_tokens.append(seg[pos : pos + cut])
                pos += cut
        else:
            raw_tokens.append(seg)

    # Attach standalone closing punctuation to preceding token so lines never start with punctuation
    merged: List[str] = []
    closing_punct = set(",.;:!?%)）】，。；：！？、》」』")
    for tok in raw_tokens:
        if merged and len(tok) == 1 and tok in closing_punct:
            merged[-1] = merged[-1] + tok
        else:
            merged.append(tok)
    return merged


def join_tokens(tokens: List[str]) -> str:
    """Join tokens with spaces only where Latin/alphanumeric boundaries require them."""
    if not tokens:
        return ""
    out = tokens[0]
    for tok in tokens[1:]:
        prev_ch = out[-1]
        next_ch = tok[0]
        prev_cjk = bool(CJK_RE.match(prev_ch)) or prev_ch in "（【《「『，。；：！？、"
        next_cjk = bool(CJK_RE.match(next_ch)) or next_ch in "）】》」』，。；：！？、"
        if prev_cjk and next_cjk:
            out += tok
        elif prev_ch in "([（/" or next_ch in ")]）,.;:!?%，。；：！？":
            out += tok
        else:
            out += " " + tok
    return out


def semantic_wrap(text: str, target_max_width: float, max_lines: int = 3) -> List[str]:
    """Compute balanced semantic line breaks with zero dropped characters."""
    if "\n" in text:
        explicit = [line.strip() for line in text.splitlines() if line.strip()]
        if explicit and all(visual_width(line) <= target_max_width * 1.15 for line in explicit):
            return explicit

    clean = " ".join(line.strip() for line in text.splitlines() if line.strip())
    if not clean:
        return []
    total_w = visual_width(clean)
    if total_w <= target_max_width or max_lines <= 1:
        return [clean]

    tokens = tokenize_semantic(clean)
    if len(tokens) <= 1:
        return [clean]

    # Choose optimal number of lines k in [2..max_lines]
    desired_lines = min(max_lines, max(2, int(math.ceil(total_w / max(target_max_width, 4.0)))))
    ideal_w = total_w / desired_lines

    # Dynamic programming over token indices for balanced k-line partition
    n = len(tokens)
    INF = 1e18
    dp = [[INF] * (n + 1) for _ in range(desired_lines + 1)]
    parent = [[-1] * (n + 1) for _ in range(desired_lines + 1)]
    dp[0][0] = 0.0

    line_cache: Dict[Tuple[int, int], Tuple[str, float]] = {}
    for i in range(n):
        for j in range(i + 1, n + 1):
            s = join_tokens(tokens[i:j])
            line_cache[(i, j)] = (s, visual_width(s))

    for k in range(1, desired_lines + 1):
        for j in range(k, n + 1):
            for i in range(k - 1, j):
                if dp[k - 1][i] >= INF:
                    continue
                s, w = line_cache[(i, j)]
                overflow_penalty = 0.0
                if w > target_max_width * 1.12:
                    overflow_penalty = ((w - target_max_width) ** 2) * 8.0
                orphan_penalty = 0.0
                if k == desired_lines and len(s.strip()) <= 2 and w < ideal_w * 0.35:
                    orphan_penalty = 120.0
                # Encourage breaking at commas / colons / prepositions
                break_bonus = 0.0
                if k < desired_lines and s and s[-1] in ",;:，；：":
                    break_bonus = -4.0
                cost = dp[k - 1][i] + (w - ideal_w) ** 2 + overflow_penalty + orphan_penalty + break_bonus
                if cost < dp[k][j]:
                    dp[k][j] = cost
                    parent[k][j] = i

    if dp[desired_lines][n] >= INF:
        return [clean]

    lines: List[str] = []
    cur = n
    for k in range(desired_lines, 0, -1):
        prev = parent[k][cur]
        lines.append(line_cache[(prev, cur)][0])
        cur = prev
    lines.reverse()
    return lines


def strip_ws(text: str) -> str:
    return re.sub(r"\s+", "", text)


def normalize_terms_list(raw: Any) -> List[Dict[str, str]]:
    entries: List[Dict[str, str]] = []
    container = raw
    if isinstance(raw, dict):
        for key in ("terms", "glossary", "mappings", "entries", "items", "pairs", "replacements", "labels"):
            if isinstance(raw.get(key), (list, dict)):
                container = raw[key]
                break
    if isinstance(container, list):
        for item in container:
            if isinstance(item, dict):
                src = str(
                    item.get("source")
                    or item.get("en")
                    or item.get("english")
                    or item.get("original")
                    or item.get("from")
                    or item.get("src")
                    or item.get("term")
                    or ""
                ).strip()
                tgt = str(
                    item.get("target")
                    or item.get("zh")
                    or item.get("chinese")
                    or item.get("replacement")
                    or item.get("to")
                    or item.get("dst")
                    or item.get("translation")
                    or ""
                ).strip()
                if src or tgt:
                    entries.append({"source": src, "target": tgt})
    elif isinstance(container, dict):
        for k, v in container.items():
            if isinstance(v, dict):
                src = str(v.get("source") or v.get("en") or k).strip()
                tgt = str(v.get("target") or v.get("zh") or v.get("translation") or "").strip()
                entries.append({"source": src, "target": tgt})
            else:
                entries.append({"source": str(k).strip(), "target": str(v).strip()})
    return entries


def plan_item(item: Dict[str, Any], min_font_pt: Optional[float]) -> Dict[str, Any]:
    action = str(item.get("action", "replace")).lower()
    orig = str(item.get("original_text", ""))
    target = str(item.get("target_text", item.get("expected_text", "")))
    role = str(item.get("role", "node")).lower()
    bbox = item.get("bbox_norm_1000") or item.get("bbox")

    if action == "delete":
        return {
            "id": item.get("id", ""),
            "action": "delete",
            "role": role,
            "original_text": orig,
            "target_text": "",
            "wrapped_lines": [],
            "fit_strategy": "clean_erase_inpaint",
            "font_scale_suggestion": None,
            "qualifier_integrity_ok": True,
            "special_symbols": sorted(set(SPECIAL_SYMBOL_RE.findall(orig))),
            "notes": "Erase target text cleanly and seamlessly restore underlying background/lines without disturbing adjacent elements.",
        }

    if action == "preserve":
        return {
            "id": item.get("id", ""),
            "action": "preserve",
            "role": role,
            "original_text": orig,
            "target_text": orig,
            "wrapped_lines": orig.splitlines() if orig else [],
            "fit_strategy": "lock_unchanged",
            "font_scale_suggestion": 1.0,
            "qualifier_integrity_ok": True,
            "special_symbols": sorted(set(SPECIAL_SYMBOL_RE.findall(orig))),
            "notes": "Explicit non-target anchor; keep pixel-identical.",
        }

    old_w = max(visual_width(orig), 6.0)
    # Bilingual text may arrive as top_text + bottom_text or newline-separated target_text
    if action == "bilingual" and (item.get("primary_text") or item.get("secondary_text")):
        primary = str(item.get("primary_text", "")).strip()
        secondary = str(item.get("secondary_text", "")).strip()
        budget_w = max(old_w * 1.15, 22.0 if role == "title" else 14.0)
        p_lines = semantic_wrap(primary, budget_w, max_lines=2)
        s_lines = semantic_wrap(secondary, budget_w * 1.2, max_lines=2)
        wrapped = p_lines + s_lines
        joined_orig = strip_ws(primary + secondary)
        joined_wrapped = strip_ws("".join(wrapped))
        integrity_ok = joined_orig == joined_wrapped
        max_line_w = max((visual_width(x) for x in wrapped), default=0.0)
        ratio = round(max_line_w / old_w, 3)
        return {
            "id": item.get("id", ""),
            "action": "bilingual",
            "role": role,
            "original_text": orig,
            "primary_lines": p_lines,
            "secondary_lines": s_lines,
            "wrapped_lines": wrapped,
            "old_visual_width": round(old_w, 2),
            "new_visual_width": round(max(visual_width(primary), visual_width(secondary) * 0.82), 2),
            "expansion_ratio": ratio,
            "fit_strategy": "bilingual_stacked_wrap_and_scale" if ratio > 1.25 or len(wrapped) > 2 else "bilingual_stacked_fit",
            "font_scale_suggestion": {"primary": 0.95 if ratio > 1.3 else 1.0, "secondary": 0.80},
            "min_font_pt_floor": min_font_pt,
            "qualifier_integrity_ok": integrity_ok,
            "special_symbols": sorted(set(SPECIAL_SYMBOL_RE.findall(primary + secondary))),
        }

    new_w = visual_width(target)
    ratio = round(new_w / old_w, 3)
    max_lines = 3 if role in ("title", "banner", "header") else 2

    if ratio <= 1.15 and "\n" not in target:
        wrapped = [target.strip()] if target.strip() else []
        strategy = "fit_direct"
        scale = 1.0
    elif ratio <= 2.15:
        budget = max(old_w * 1.15, 24.0 if role in ("title", "banner") else 12.0)
        wrapped = semantic_wrap(target, budget, max_lines=max_lines)
        strategy = "wrap_2_lines" if len(wrapped) >= 2 else "fit_direct"
        scale = 0.95 if len(wrapped) >= 2 else 1.0
    elif ratio <= 3.1:
        budget = max(old_w * 1.25, 28.0 if role in ("title", "banner") else 14.0)
        wrapped = semantic_wrap(target, budget, max_lines=max_lines)
        strategy = "wrap_and_scale"
        scale = 0.88
    else:
        budget = max(old_w * 1.35, 32.0 if role in ("title", "banner") else 16.0)
        wrapped = semantic_wrap(target, budget, max_lines=max_lines)
        strategy = "container_reflow_needed"
        scale = 0.85

    integrity_ok = strip_ws(target) == strip_ws("".join(wrapped))
    return {
        "id": item.get("id", ""),
        "action": action,
        "role": role,
        "bbox_norm_1000": bbox,
        "original_text": orig,
        "target_text": target,
        "wrapped_lines": wrapped,
        "old_visual_width": round(old_w, 2),
        "new_visual_width": round(new_w, 2),
        "expansion_ratio": ratio,
        "fit_strategy": strategy,
        "font_scale_suggestion": scale,
        "min_font_pt_floor": min_font_pt,
        "qualifier_integrity_ok": integrity_ok,
        "special_symbols": sorted(set(SPECIAL_SYMBOL_RE.findall(target))),
    }


def extract_min_font_pt(font_rules: Optional[Any]) -> Optional[float]:
    if not isinstance(font_rules, dict):
        return None
    for key in ("min_font_size", "min_font_pt", "min_size", "minimum_font_size"):
        val = font_rules.get(key)
        if isinstance(val, (int, float)):
            return float(val)
    for v in font_rules.values():
        if isinstance(v, dict):
            found = extract_min_font_pt(v)
            if found is not None:
                return found
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute semantic line-breaks, visual expansion budgets, and glossary coverage.")
    parser.add_argument("--spec", required=True, help="Path to edit_spec.json")
    parser.add_argument("--font-rules", default="", help="Optional path to /input/font_rules.json")
    parser.add_argument("--terms", default="", help="Optional path to /input/terms.json")
    parser.add_argument("--out", default="/app/work/layout_plan.json", help="Output layout_plan.json path")
    args = parser.parse_args()

    spec_path = Path(args.spec)
    spec_data = json.loads(spec_path.read_text(encoding="utf-8"))
    items = spec_data.get("items", spec_data if isinstance(spec_data, list) else [])

    font_rules = None
    if args.font_rules and Path(args.font_rules).exists():
        font_rules = json.loads(Path(args.font_rules).read_text(encoding="utf-8"))
    min_font_pt = extract_min_font_pt(font_rules)

    planned_items = [plan_item(it, min_font_pt) for it in items]
    integrity_failures = [p["id"] for p in planned_items if not p.get("qualifier_integrity_ok", True)]

    missing_terms: List[Dict[str, str]] = []
    terms_total = 0
    if args.terms and Path(args.terms).exists():
        terms_raw = json.loads(Path(args.terms).read_text(encoding="utf-8"))
        term_list = normalize_terms_list(terms_raw)
        terms_total = len(term_list)
        spec_blob = json.dumps(items, ensure_ascii=False).lower()
        for entry in term_list:
            src = entry["source"]
            tgt = entry["target"]
            src_hit = (not src) or (src.lower() in spec_blob)
            tgt_hit = (not tgt) or (tgt.lower() in spec_blob)
            if not (src_hit and tgt_hit):
                missing_terms.append(entry)

    plan = {
        "schema_version": "g04-layout-plan/v1",
        "case_id": spec_data.get("case_id", "") if isinstance(spec_data, dict) else "",
        "target_language": spec_data.get("target_language", "") if isinstance(spec_data, dict) else "",
        "font_rules_loaded": font_rules is not None,
        "min_font_pt_floor": min_font_pt,
        "total_items": len(planned_items),
        "qualifier_integrity_all_ok": len(integrity_failures) == 0,
        "qualifier_integrity_failures": integrity_failures,
        "terms_coverage": {
            "terms_file_checked": bool(args.terms and Path(args.terms).exists()),
            "terms_total": terms_total,
            "missing_count": len(missing_terms),
            "missing_terms": missing_terms,
        },
        "items": planned_items,
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "layout_plan_path": str(out_path),
                "total_items": len(planned_items),
                "qualifier_integrity_all_ok": plan["qualifier_integrity_all_ok"],
                "terms_total": terms_total,
                "missing_terms_count": len(missing_terms),
                "high_expansion_items": [
                    p["id"] for p in planned_items if p.get("fit_strategy") in ("wrap_and_scale", "container_reflow_needed")
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if (plan["qualifier_integrity_all_ok"] and len(missing_terms) == 0) else 2


if __name__ == "__main__":
    raise SystemExit(main())
