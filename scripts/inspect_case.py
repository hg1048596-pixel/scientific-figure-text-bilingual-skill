#!/usr/bin/env python3
"""Phase 1 helper: Inspect Harbor case inputs, original figure, and runtime environment.

Pure Python 3.8+ standard library (automatically enriches metadata when Pillow is present).
Never prints credential values—only non-secret environment variable names and resource declarations.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


GREEK_AND_SCI_RE = re.compile(
    r"[α-ωΑ-ΩμΔΩ±×÷≤≥≈≠∞∑∏∫∂∇→←↔⇌°Å₀-₉⁰-⁹⁺⁻·]"
)
UNIT_OR_FORMULA_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*(?:mg/mL|μg/mL|ug/mL|mg·mL⁻¹|m²·g⁻¹|mol/L|mM|μM|uM|nm|μm|um|mm|cm|kPa|MPa|Hz|kHz|MHz|kV|eV|°C|%|h|min|s)\b)"
    r"|(?:\b[pPrRnN]\s*[<>≤≥=]\s*\d+(?:\.\d+)?)"
    r"|(?:\b[A-Z][a-z]?[₀-₉0-9]+(?:[A-Z][a-z]?[₀-₉0-9]*)*\b)"
    r"|(?:\b[A-Za-z]{2,8}\s*(?:→|->|=>)\s*[A-Za-z]{2,8}\b)"
)
SECRET_VALUE_RE = re.compile(
    r"(?:sk-[A-Za-z0-9_\-]{12,}|asp_[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_\-]{20,}|Bearer\s+[A-Za-z0-9._\-]{16,})"
)
ENV_KEY_INTEREST_RE = re.compile(
    r"(?:IMAGE|IMG|VLM|VISION|OCR|MODEL|API_BASE|BASE_URL|ENDPOINT|GEMINI|OPENAI|DEEPSEEK|DASHSCOPE|QWEN|SEEDREAM|FLUX|VOLC|BOHRIUM|HARBOR|PLAYGROUND|MCP)",
    re.IGNORECASE,
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_png_header(path: Path) -> Optional[Dict[str, Any]]:
    data = path.read_bytes()
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    length, ctype = struct.unpack(">I4s", data[8:16])
    if ctype != b"IHDR" or length < 13:
        return None
    width, height, bit_depth, color_type = struct.unpack(">IIBB", data[16:26])
    color_map = {0: "L", 2: "RGB", 3: "P", 4: "LA", 6: "RGBA"}
    dpi = None
    offset = 8
    while offset + 8 <= len(data):
        clen, chunk_type = struct.unpack(">I4s", data[offset : offset + 8])
        chunk_start = offset + 8
        chunk_end = chunk_start + clen
        if chunk_end > len(data):
            break
        if chunk_type == b"pHYs" and clen == 9:
            ppux, ppuy, unit = struct.unpack(">IIB", data[chunk_start:chunk_end])
            if unit == 1:
                dpi = [round(ppux * 0.0254, 1), round(ppuy * 0.0254, 1)]
            break
        if chunk_type == b"IEND":
            break
        offset = chunk_end + 4
    return {
        "format": "PNG",
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "mode": color_map.get(color_type, f"PNG_color_{color_type}"),
        "dpi": dpi,
    }


def parse_jpeg_header(path: Path) -> Optional[Dict[str, Any]]:
    data = path.read_bytes()
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 4 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        while i < len(data) and data[i] == 0xFF:
            i += 1
        if i >= len(data):
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0xD9):
            continue
        if i + 2 > len(data):
            break
        seg_len = struct.unpack(">H", data[i : i + 2])[0]
        if marker in (0xC0, 0xC1, 0xC2) and i + 7 <= len(data):
            height, width = struct.unpack(">HH", data[i + 3 : i + 7])
            return {"format": "JPEG", "width": width, "height": height, "mode": "RGB", "dpi": None}
        i += seg_len
    return None


def inspect_image(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"exists": False, "path": str(path)}
    info: Dict[str, Any] = {
        "exists": True,
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }
    parsed = parse_png_header(path) or parse_jpeg_header(path)
    if parsed:
        info.update(parsed)
    if importlib.util.find_spec("PIL") is not None:
        try:
            from PIL import Image  # type: ignore

            with Image.open(path) as img:
                info["format"] = img.format or info.get("format")
                info["width"], info["height"] = img.size
                info["mode"] = img.mode
                if "dpi" in img.info and isinstance(img.info["dpi"], (tuple, list)):
                    info["dpi"] = [round(float(x), 1) for x in img.info["dpi"][:2]]
        except Exception as exc:
            info["pil_error"] = str(exc)
    w = info.get("width")
    h = info.get("height")
    if isinstance(w, int) and isinstance(h, int) and h > 0:
        info["aspect_ratio"] = round(w / h, 4)
        info["orientation"] = "landscape" if w > h * 1.1 else ("portrait" if h > w * 1.1 else "square")
        info["needs_grid_or_zoom"] = max(w, h) >= 1000
    return info


def normalize_terms_data(raw: Any) -> List[Dict[str, Any]]:
    """Normalize diverse terms.json formats into a consistent entry list."""
    entries: List[Dict[str, Any]] = []
    container: Any = raw
    if isinstance(raw, dict):
        for key in ("terms", "glossary", "mappings", "entries", "items", "pairs", "replacements", "labels"):
            if isinstance(raw.get(key), (list, dict)):
                container = raw[key]
                break

    def extract_item(idx: int, item: Any) -> Dict[str, Any]:
        if isinstance(item, dict):
            src = (
                item.get("source")
                or item.get("en")
                or item.get("english")
                or item.get("original")
                or item.get("from")
                or item.get("src")
                or item.get("source_text")
                or item.get("term")
                or item.get("key")
                or ""
            )
            tgt = (
                item.get("target")
                or item.get("zh")
                or item.get("chinese")
                or item.get("replacement")
                or item.get("to")
                or item.get("dst")
                or item.get("target_text")
                or item.get("translation")
                or item.get("value")
                or ""
            )
            keep = bool(
                item.get("keep_as_is")
                or item.get("preserve")
                or (isinstance(item.get("action"), str) and item["action"].lower() in ("keep", "preserve"))
                or (src and tgt and str(src).strip() == str(tgt).strip())
            )
            return {
                "index": idx,
                "source": str(src),
                "target": str(tgt),
                "keep_as_is": keep,
                "raw": item,
            }
        return {"index": idx, "source": str(item), "target": "", "keep_as_is": False, "raw": item}

    if isinstance(container, list):
        for idx, item in enumerate(container, start=1):
            entries.append(extract_item(idx, item))
    elif isinstance(container, dict):
        for idx, (k, v) in enumerate(container.items(), start=1):
            if isinstance(v, dict):
                entry = extract_item(idx, v)
                if not entry["source"]:
                    entry["source"] = str(k)
                entries.append(entry)
            else:
                src_s = str(k)
                tgt_s = str(v)
                entries.append(
                    {
                        "index": idx,
                        "source": src_s,
                        "target": tgt_s,
                        "keep_as_is": src_s.strip() == tgt_s.strip(),
                        "raw": {src_s: v},
                    }
                )
    return entries


def read_json_safe(path: Path) -> Tuple[Optional[Any], Optional[str]]:
    if not path.exists():
        return None, None
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except Exception as exc:
        return None, str(exc)


def discover_resources_yaml(explicit_path: Optional[str], input_dir: Path) -> Dict[str, Any]:
    candidates: List[Path] = []
    if explicit_path:
        candidates.append(Path(explicit_path))
    candidates.extend(
        [
            Path("/app/environment/resources.yaml"),
            Path("/app/environment/resources.yml"),
            Path("/environment/resources.yaml"),
            Path("/environment/resources.yml"),
            input_dir / "environment" / "resources.yaml",
            Path.cwd() / "environment" / "resources.yaml",
            Path.cwd() / "environment" / "resources.yml",
        ]
    )
    for cand in candidates:
        if cand.exists() and cand.is_file():
            text = cand.read_text(encoding="utf-8", errors="replace")
            redacted = SECRET_VALUE_RE.sub("[REDACTED_SECRET_PATTERN]", text)
            return {
                "found": True,
                "path": str(cand),
                "content": redacted[:12000],
            }
    return {"found": False, "searched": [str(c) for c in candidates]}


def discover_fonts() -> Dict[str, List[str]]:
    cjk_fonts: List[str] = []
    latin_fonts: List[str] = []
    fc_list = shutil.which("fc-list")
    if fc_list:
        try:
            proc = subprocess.run(
                [fc_list, ":", "file", "family"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            for line in proc.stdout.splitlines():
                lower = line.lower()
                if any(k in lower for k in ("noto sans cjk", "source han", "simhei", "simsun", "yahei", "pingfang", "wqy", "droid sans fallback", "songti", "heiti", "cjk")):
                    if len(cjk_fonts) < 15:
                        cjk_fonts.append(line.strip())
                elif any(k in lower for k in ("dejavu sans", "liberation sans", "arial", "helvetica", "noto sans", "roboto", "inter")):
                    if len(latin_fonts) < 15:
                        latin_fonts.append(line.strip())
        except Exception:
            pass
    if not cjk_fonts and not latin_fonts:
        font_roots = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path("/System/Library/Fonts"), Path("/Library/Fonts")]
        for root in font_roots:
            if not root.exists():
                continue
            for p in root.rglob("*"):
                if p.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                    continue
                low = p.name.lower()
                if any(k in low for k in ("cjk", "han", "pingfang", "hei", "song", "yahei", "wqy", "hiragino", "stheit")):
                    if len(cjk_fonts) < 15:
                        cjk_fonts.append(str(p))
                elif any(k in low for k in ("dejavu", "liberation", "arial", "helvetica", "noto", "roboto")):
                    if len(latin_fonts) < 15:
                        latin_fonts.append(str(p))
    return {"cjk_candidates": cjk_fonts, "latin_candidates": latin_fonts}


def has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def scan_environment() -> Dict[str, Any]:
    py_mods = [
        "PIL",
        "numpy",
        "cv2",
        "matplotlib",
        "cairosvg",
        "yaml",
        "rapidocr_onnxruntime",
        "paddleocr",
        "easyocr",
        "pytesseract",
        "openai",
        "google.genai",
        "anthropic",
        "requests",
        "httpx",
    ]
    modules_status = {m: has_module(m) for m in py_mods}
    bins = ["tesseract", "convert", "magick", "gs", "fc-list", "curl", "python3"]
    binaries_status = {b: shutil.which(b) is not None for b in bins}
    relevant_env_names = sorted(
        k for k in os.environ.keys() if ENV_KEY_INTEREST_RE.search(k)
    )
    return {
        "python_version": sys.version.split()[0],
        "python_modules": modules_status,
        "cli_binaries": binaries_status,
        "relevant_env_var_names_only": relevant_env_names,
        "fonts": discover_fonts(),
    }


def extract_high_risk_tokens(texts: List[str]) -> Dict[str, List[str]]:
    sci_chars = sorted({m.group(0) for t in texts for m in GREEK_AND_SCI_RE.finditer(t)})
    patterns = sorted({m.group(0).strip() for t in texts for m in UNIT_OR_FORMULA_RE.finditer(t)})
    return {
        "special_symbols_found": sci_chars,
        "formula_unit_or_arrow_tokens": patterns[:80],
    }


def _extract_explicit_lang_value(obj: Any) -> Optional[str]:
    if not isinstance(obj, dict):
        return None
    for key in ("target_language", "output_language", "language_version", "target_lang", "language", "lang"):
        val = obj.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip().lower()
    for v in obj.values():
        if isinstance(v, dict):
            found = _extract_explicit_lang_value(v)
            if found:
                return found
    return None


def _map_lang_token(val: str) -> Optional[str]:
    v = val.strip().lower().replace("-", "_")
    if any(k in v for k in ("bilingual", "zh_en", "en_zh", "双语")):
        if any(k in v for k in ("en_zh", "en_over_zh", "英上中下")):
            return "BILINGUAL_EN_ZH"
        return "BILINGUAL_ZH_EN"
    if v in ("zh", "zh_cn", "zh_only", "cn", "chinese", "中文", "简体中文", "中文版"):
        return "ZH_ONLY"
    if v in ("en", "en_us", "en_only", "english", "英文", "英文版"):
        return "EN_ONLY"
    return None


def infer_language_and_mode(
    case_data: Dict[str, Any],
    task_text: str,
    cap_scope: Optional[Any],
    font_rules: Optional[Any],
    terms_entries: List[Dict[str, Any]],
) -> Dict[str, Any]:
    title_and_task = f"{case_data.get('title', '')}\n{task_text}"
    low_task = title_and_task.lower()
    # Strip negated bilingual mentions so phrases like "无需双语" / "not bilingual" never false-trigger
    low_task_non_neg = re.sub(
        r"(?:不|非|无需|不要|勿|并非)\s*(?:生成|输出|转为|改为|做)?\s*(?:中英)?双语|not\s+bilingual|non-bilingual|no\s+bilingual",
        "",
        low_task,
    )

    # Priority 1: explicit structured language field in capability_scope.json or case.json
    lang: Optional[str] = None
    lang_reason = ""
    for src_name, obj in (("capability_scope.json", cap_scope), ("case.json", case_data)):
        raw_val = _extract_explicit_lang_value(obj)
        if raw_val:
            mapped = _map_lang_token(raw_val)
            if mapped:
                lang = mapped
                lang_reason = f"Explicit structured language field '{raw_val}' in {src_name}."
                break

    # Priority 2: explicit cues in title / task.md (ignoring font_rules schema key names)
    if lang is None:
        if any(k in low_task_non_neg for k in ("中英双语", "双语版", "bilingual", "en/zh", "zh/en")):
            if any(k in low_task_non_neg for k in ("英上中下", "en_zh", "english above", "英文在上")):
                lang = "BILINGUAL_EN_ZH"
            else:
                lang = "BILINGUAL_ZH_EN"
            lang_reason = "Explicit bilingual instruction found in title/task.md."
        elif any(k in low_task for k in ("保持英文", "english only", "en_only", "keep english", "不得翻译成中文", "英文版")):
            lang = "EN_ONLY"
            lang_reason = "Explicit English preservation lock found in title/task.md."
        elif terms_entries or any(k in low_task for k in ("转中文", "转为中文", "中文版", "改为中文", "简体中文")):
            lang = "ZH_ONLY"
            lang_reason = "Confirmed Chinese glossary (terms.json) or explicit Chinese target-version cue found."
        else:
            lang = "VERIFY_FROM_TASK_AND_SCOPE"
            lang_reason = "No single unambiguous keyword matched; read capability_scope.json and task.md verbatim before choosing language lock."

    has_deletion = any(k in low_task for k in ("删除", "去掉", "移除", "阈值删除", "delete", "remove threshold", "erase"))
    has_long_title = any(k in low_task for k in ("长标题", "长标签", "换行", "long title", "long label", "reflow"))
    has_formula = bool(GREEK_AND_SCI_RE.search(task_text) or any(k in low_task for k in ("公式", "上下标", "符号", "formula", "subscript", "superscript")))

    if len(terms_entries) >= 5 or lang.startswith("BILINGUAL"):
        edit_mode = "mode_b_full_image"
        mode_reason = "Full-figure glossary conversion or bilingual layout requires coordinated full-canvas typography."
    elif has_long_title and has_deletion:
        edit_mode = "hybrid_a_b"
        mode_reason = "Long title reflow combined with localized deletion benefits from full/header reflow plus localized deletion precision."
    elif len(terms_entries) == 0:
        edit_mode = "mode_a_surgical_spot"
        mode_reason = "Targeted spot/formula/deletion edits without full glossary are best served by padded local crops or selective compositing to guarantee 100% non-target preservation."
    else:
        edit_mode = "hybrid_a_b"
        mode_reason = "Moderate edit count; evaluate bounding-box spread on original_grid.png before finalizing Mode A vs Mode B."

    return {
        "inferred_target_language": lang,
        "language_inference_reason": lang_reason,
        "recommended_edit_mode": edit_mode,
        "mode_recommendation_reason": mode_reason,
        "detected_features": {
            "has_terms_glossary": len(terms_entries) > 0,
            "terms_count": len(terms_entries),
            "has_deletion_cue": has_deletion,
            "has_long_title_cue": has_long_title,
            "has_formula_or_symbol_cue": has_formula,
        },
        "mandatory_agent_check": "Always confirm final target_language and exact edit list directly from verbatim /input/capability_scope.json, /input/font_rules.json, and /input/task.md.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect Harbor scientific-figure editing case inputs and runtime capabilities.")
    parser.add_argument("--input-dir", default="/input", help="Case input directory (default: /input)")
    parser.add_argument("--work-dir", default="/app/work", help="Scratch work directory (default: /app/work)")
    parser.add_argument("--out", default="", help="Output manifest JSON path (default: <work-dir>/case_manifest.json)")
    parser.add_argument("--env-resources", default="", help="Optional explicit path to environment/resources.yaml")
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    work_dir = Path(args.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_path = Path(args.out) if args.out else work_dir / "case_manifest.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    case_path = input_dir / "case.json"
    case_data, case_err = read_json_safe(case_path)
    if case_data is None:
        case_data = {}

    task_path = input_dir / "task.md"
    task_text = task_path.read_text(encoding="utf-8", errors="replace") if task_path.exists() else ""

    cap_path = input_dir / "capability_scope.json"
    cap_scope, cap_err = read_json_safe(cap_path)

    font_path = input_dir / "font_rules.json"
    font_rules, font_err = read_json_safe(font_path)

    terms_path = input_dir / "terms.json"
    terms_raw, terms_err = read_json_safe(terms_path)
    terms_entries = normalize_terms_data(terms_raw) if terms_raw is not None else []

    # Locate primary image (original.png or first image in input_dir / case.json)
    orig_img_path = input_dir / "original.png"
    if not orig_img_path.exists():
        for ext in ("*.png", "*.jpg", "*.jpeg", "*.webp"):
            matches = sorted(input_dir.glob(ext))
            if matches:
                orig_img_path = matches[0]
                break
    image_info = inspect_image(orig_img_path)

    # Enumerate all files actually present in input_dir
    discovered_inputs = sorted(str(p.relative_to(input_dir)) for p in input_dir.rglob("*") if p.is_file()) if input_dir.exists() else []

    texts_for_scan = [task_text] + [f"{e['source']} {e['target']}" for e in terms_entries]
    high_risk = extract_high_risk_tokens(texts_for_scan)
    routing = infer_language_and_mode(case_data, task_text, cap_scope, font_rules, terms_entries)

    manifest: Dict[str, Any] = {
        "schema_version": "g04-case-manifest/v1",
        "case_id": case_data.get("case_id", ""),
        "topic_id": case_data.get("topic_id", ""),
        "title": case_data.get("title", ""),
        "output_root": case_data.get("output_root", "/app/output"),
        "output_contract": case_data.get("output_contract", {}),
        "input_dir": str(input_dir),
        "discovered_input_files": discovered_inputs,
        "parse_errors": {
            k: v
            for k, v in {
                "case.json": case_err,
                "capability_scope.json": cap_err,
                "font_rules.json": font_err,
                "terms.json": terms_err,
            }.items()
            if v is not None
        },
        "original_image": image_info,
        "capability_scope": cap_scope,
        "font_rules": font_rules,
        "terms_summary": {
            "present": terms_raw is not None,
            "count": len(terms_entries),
            "keep_as_is_count": sum(1 for e in terms_entries if e["keep_as_is"]),
            "entries": terms_entries,
        },
        "task_md_preview_chars": len(task_text),
        "high_risk_tokens": high_risk,
        "routing_recommendation": routing,
        "environment_resources": discover_resources_yaml(args.env_resources or None, input_dir),
        "runtime_capabilities": scan_environment(),
    }

    out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "manifest_path": str(out_path),
        "case_id": manifest["case_id"],
        "title": manifest["title"],
        "original_image": {
            "exists": image_info.get("exists"),
            "width": image_info.get("width"),
            "height": image_info.get("height"),
            "format": image_info.get("format"),
        },
        "output_contract_keys": list(manifest["output_contract"].keys()),
        "inferred_target_language": routing["inferred_target_language"],
        "recommended_edit_mode": routing["recommended_edit_mode"],
        "terms_count": len(terms_entries),
        "special_symbols_count": len(high_risk["special_symbols_found"]),
        "has_PIL": manifest["runtime_capabilities"]["python_modules"]["PIL"],
        "has_numpy": manifest["runtime_capabilities"]["python_modules"]["numpy"],
        "has_matplotlib": manifest["runtime_capabilities"]["python_modules"]["matplotlib"],
        "resources_yaml_found": manifest["environment_resources"]["found"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
