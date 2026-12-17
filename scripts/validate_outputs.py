#!/usr/bin/env python3
"""Phase 6 mechanical contract & truthfulness validator for Harbor G04 deliverables.

Pure Python 3.8+ standard library (automatically adds PIL non-blank checks when installed).
Exits 0 when all hard contract requirements pass; exits 1 with actionable JSON errors otherwise.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import struct
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_image_dims(path: Path) -> Optional[Tuple[str, int, int]]:
    data = path.read_bytes()
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        length, ctype = struct.unpack(">I4s", data[8:16])
        if ctype == b"IHDR" and length >= 13:
            w, h = struct.unpack(">II", data[16:24])
            return ("PNG", w, h)
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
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
                h, w = struct.unpack(">HH", data[i + 3 : i + 7])
                return ("JPEG", w, h)
            i += seg_len
    if importlib.util.find_spec("PIL") is not None:
        try:
            from PIL import Image  # type: ignore

            with Image.open(path) as img:
                return (img.format or "IMG", img.size[0], img.size[1])
        except Exception:
            return None
    return None


def check_image_not_blank(path: Path) -> Optional[bool]:
    if importlib.util.find_spec("PIL") is None:
        return None
    from PIL import Image  # type: ignore

    with Image.open(path) as img:
        extrema = img.convert("RGB").getextrema()
        return any(lo != hi for lo, hi in extrema)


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


def validate(case_path: Path, input_dir: Path, output_dir: Path, strict_terms: bool = True) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    checks: Dict[str, Any] = {}

    if not case_path.exists():
        return {"ok": False, "errors": [f"Missing case.json at {case_path}"], "warnings": [], "checks": {}}

    case_data = json.loads(case_path.read_text(encoding="utf-8"))
    expected_case_id = str(case_data.get("case_id", ""))
    output_contract = case_data.get("output_contract", {})
    checks["case_id"] = expected_case_id
    checks["output_contract_keys"] = list(output_contract.keys())

    # 1. Check result.json
    result_path = output_dir / "result.json"
    result_data: Optional[Dict[str, Any]] = None
    if not result_path.exists():
        errors.append(f"Missing required result metadata file: {result_path}")
    else:
        try:
            loaded = json.loads(result_path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict):
                errors.append("result.json must be a JSON object.")
            else:
                result_data = loaded
        except Exception as exc:
            errors.append(f"result.json is not valid UTF-8 JSON: {exc}")

    if result_data is not None:
        if expected_case_id and str(result_data.get("case_id", "")) != expected_case_id:
            errors.append(
                f"result.json case_id mismatch: expected '{expected_case_id}', got '{result_data.get('case_id')}'"
            )

    # 2. Check every output_contract field and delivered file
    orig_img_path = input_dir / "original.png"
    orig_dims = parse_image_dims(orig_img_path) if orig_img_path.exists() else None
    orig_sha = sha256_file(orig_img_path) if orig_img_path.exists() else None

    expected_output_files: List[str] = ["result.json"]
    labels_check_path: Optional[Path] = None
    figure_paths: List[Path] = []

    for key, spec in output_contract.items():
        required = bool(spec.get("required", True)) if isinstance(spec, dict) else True
        contract_type = str(spec.get("type", "path")) if isinstance(spec, dict) else "path"
        contract_val = spec.get("value") if isinstance(spec, dict) else spec

        if result_data is not None:
            if key not in result_data or result_data[key] in (None, ""):
                if required:
                    errors.append(f"result.json missing required output_contract field '{key}'")
            elif contract_val is not None:
                actual_val = str(result_data[key])
                # Allow exact relative match or matching basename under output_dir
                if actual_val != str(contract_val):
                    warnings.append(
                        f"result.json['{key}']='{actual_val}' differs from output_contract value '{contract_val}'; prefer exact contract value '{contract_val}'."
                    )

        if contract_type == "path" and contract_val:
            expected_output_files.append(str(contract_val))
            artifact_path = output_dir / str(contract_val)
            if not artifact_path.exists():
                if required:
                    errors.append(f"Missing required output file for '{key}': {artifact_path}")
                continue
            size = artifact_path.stat().st_size
            if size == 0:
                errors.append(f"Required output file '{artifact_path}' is empty (0 bytes).")
                continue

            if artifact_path.suffix.lower() in IMAGE_EXTS:
                figure_paths.append(artifact_path)
                dims = parse_image_dims(artifact_path)
                if dims is None:
                    errors.append(f"Output image '{artifact_path}' failed image header verification.")
                else:
                    fmt, w, h = dims
                    checks[f"image_{key}"] = {"format": fmt, "width": w, "height": h, "bytes": size}
                    if w < 64 or h < 64:
                        errors.append(f"Output image '{artifact_path}' dimensions too small: {w}x{h}")
                    if orig_dims is not None:
                        _, ow, oh = orig_dims
                        ar_orig = ow / max(oh, 1)
                        ar_new = w / max(h, 1)
                        ar_diff_pct = abs(ar_new - ar_orig) / max(ar_orig, 1e-6) * 100.0
                        checks[f"image_{key}"]["aspect_ratio_delta_pct"] = round(ar_diff_pct, 3)
                        if ar_diff_pct > 35.0:
                            errors.append(
                                f"Output image '{artifact_path}' aspect ratio severely distorted ({ar_diff_pct:.1f}% vs original {ow}x{oh})."
                            )
                        elif ar_diff_pct > 8.0:
                            warnings.append(
                                f"Output image '{artifact_path}' aspect ratio differs by {ar_diff_pct:.1f}% from original ({ow}x{oh})."
                            )
                    not_blank = check_image_not_blank(artifact_path)
                    if not_blank is False:
                        errors.append(f"Output image '{artifact_path}' is blank (single solid color).")
                    if orig_sha is not None and sha256_file(artifact_path) == orig_sha:
                        errors.append(
                            f"Output image '{artifact_path}' is byte-identical to original.png (no edit applied)."
                        )

            if "label" in key.lower() or artifact_path.name == "labels_check.json":
                labels_check_path = artifact_path

    # 3. Check for unrequested extra image files in output_dir (e.g., unwanted extra language variants)
    if output_dir.exists():
        expected_set = {Path(p).name for p in expected_output_files}
        extra_images = [
            p.name
            for p in output_dir.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS and p.name not in expected_set
        ]
        if extra_images:
            warnings.append(
                f"Unrequested extra image file(s) found in {output_dir}: {extra_images}. Deliver only the requested language version(s) declared in output_contract."
            )

    # 4. Validate labels_check.json structure, terms coverage & truthfulness consistency
    if labels_check_path and labels_check_path.exists():
        try:
            lc = json.loads(labels_check_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"labels_check.json is not valid UTF-8 JSON: {exc}")
            lc = None

        if isinstance(lc, dict):
            if expected_case_id and lc.get("case_id") and str(lc.get("case_id")) != expected_case_id:
                errors.append(f"labels_check.json case_id mismatch: got '{lc.get('case_id')}'")

            items = lc.get("items") or lc.get("labels") or lc.get("checks") or []
            if not isinstance(items, list) or len(items) == 0:
                errors.append("labels_check.json must contain a non-empty list of checked label items.")
            else:
                checks["labels_checked_count"] = len(items)
                failed_items = [
                    it
                    for it in items
                    if isinstance(it, dict)
                    and (str(it.get("status", "")).lower() == "failed" or it.get("exact_match") is False)
                ]
                checks["labels_failed_count"] = len(failed_items)

                # Truthfulness consistency between labels_check.json and result.json
                if failed_items and result_data is not None:
                    vs = result_data.get("verification_summary", {})
                    if isinstance(vs, dict) and vs.get("all_required_labels_passed") is True:
                        errors.append(
                            "Truthfulness conflict: labels_check.json records failed/mismatched items, yet result.json claims all_required_labels_passed=true."
                        )

            if lc.get("language_lock_passed") is False:
                warnings.append("labels_check.json indicates language_lock_passed=false.")

            # Check 100% coverage of /input/terms.json if present
            terms_path = input_dir / "terms.json"
            if terms_path.exists():
                try:
                    terms_raw = json.loads(terms_path.read_text(encoding="utf-8"))
                    term_list = normalize_terms_list(terms_raw)
                    lc_blob = json.dumps(lc, ensure_ascii=False).lower()
                    missing = []
                    for entry in term_list:
                        src = entry["source"]
                        tgt = entry["target"]
                        if (src and src.lower() not in lc_blob) or (tgt and tgt.lower() not in lc_blob):
                            missing.append(entry)
                    checks["terms_total"] = len(term_list)
                    checks["terms_missing_from_labels_check"] = len(missing)
                    if missing:
                        msg = f"{len(missing)}/{len(term_list)} terms.json entries are missing from labels_check.json (first missing: {missing[0]})."
                        if strict_terms:
                            errors.append(msg)
                        else:
                            warnings.append(msg)
                except Exception as exc:
                    warnings.append(f"Could not cross-check terms.json: {exc}")
        elif lc is not None:
            errors.append("labels_check.json root must be a JSON object.")

    return {
        "ok": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Harbor G04 output contract, image integrity, and labels_check completeness.")
    parser.add_argument("--case", default="/input/case.json", help="Path to case.json")
    parser.add_argument("--input-dir", default="/input", help="Path to case input directory")
    parser.add_argument("--output-dir", default="/app/output", help="Path to output directory")
    parser.add_argument("--report", default="", help="Optional path to save JSON validation report")
    parser.add_argument("--allow-partial-terms", action="store_true", help="Downgrade missing terms.json coverage to warning")
    args = parser.parse_args()

    result = validate(
        case_path=Path(args.case),
        input_dir=Path(args.input_dir),
        output_dir=Path(args.output_dir),
        strict_terms=not args.allow_partial_terms,
    )
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
