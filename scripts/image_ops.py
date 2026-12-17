#!/usr/bin/env python3
"""Phase 1/3/4 image helper for scientific figure text editing & verification.

Subcommands:
  grid           Overlay normalized 0..1000 coordinate grid on original figure.
  crop           Extract context-padded high-res crop around a target bbox (+ metadata JSON).
  match-size     Restore candidate image to exact original (W, H) with aspect-ratio check.
  diff           Compute pixel-diff stats, changed regions, and visual diff highlight image.
  composite      Alignment-checked feathered compositing (crop->base OR selective full-image).
  zoom-audit     Generate 2x-4x side-by-side comparison crops + batched contact sheets.
  render-rescue  Strictly gated Pass-3 precision text/mathtext render onto model-inpainted bg.

Degrades gracefully with clear structured JSON diagnostics if Pillow / NumPy / Matplotlib
are absent in the runtime environment.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


def require_pil() -> Any:
    if importlib.util.find_spec("PIL") is None:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "Pillow (PIL) is not installed in this Python runtime.",
                    "fallback": "Use the harness built-in image tools or install/switch to the container Python environment that includes Pillow.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        raise SystemExit(2)
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont  # type: ignore

    return Image, ImageChops, ImageDraw, ImageFilter, ImageFont


def try_import_numpy() -> Optional[Any]:
    if importlib.util.find_spec("numpy") is None:
        return None
    import numpy as np  # type: ignore

    return np


def parse_bbox_str(s: str) -> Tuple[float, float, float, float]:
    parts = [float(x.strip()) for x in s.split(",")]
    if len(parts) != 4:
        raise ValueError(f"Expected 4 comma-separated numbers for bbox, got: {s}")
    x1, y1, x2, y2 = parts
    if x2 <= x1 or y2 <= y1:
        raise ValueError(f"Invalid bbox (must satisfy x2>x1 and y2>y1): {s}")
    return x1, y1, x2, y2


def norm_to_px(
    bbox: Sequence[float], width: int, height: int, pixel_coords: bool = False
) -> Tuple[int, int, int, int]:
    x1, y1, x2, y2 = bbox
    if not pixel_coords:
        x1 = x1 * width / 1000.0
        y1 = y1 * height / 1000.0
        x2 = x2 * width / 1000.0
        y2 = y2 * height / 1000.0
    ix1 = max(0, min(width - 1, int(round(x1))))
    iy1 = max(0, min(height - 1, int(round(y1))))
    ix2 = max(ix1 + 1, min(width, int(round(x2))))
    iy2 = max(iy1 + 1, min(height, int(round(y2))))
    return ix1, iy1, ix2, iy2


def px_to_norm(box: Tuple[int, int, int, int], width: int, height: int) -> List[int]:
    x1, y1, x2, y2 = box
    return [
        int(round(x1 * 1000.0 / max(width, 1))),
        int(round(y1 * 1000.0 / max(height, 1))),
        int(round(x2 * 1000.0 / max(width, 1))),
        int(round(y2 * 1000.0 / max(height, 1))),
    ]


def find_system_font(prefer_cjk: bool = False, prefer_serif: bool = False) -> Optional[str]:
    candidates: List[str] = []
    if prefer_cjk:
        if prefer_serif:
            patterns = ("noto serif cjk", "source han serif", "simsun", "songti", "stsong")
        else:
            patterns = ("noto sans cjk", "source han sans", "wqy-zenhei", "wqy-microhei", "simhei", "pingfang", "yahei", "hiragino", "heiti")
    else:
        if prefer_serif:
            patterns = ("dejavu serif", "liberation serif", "times", "georgia", "noto serif")
        else:
            patterns = ("dejavu sans", "liberation sans", "arial", "helvetica", "noto sans", "roboto")

    fc_list = shutil.which("fc-list")
    if fc_list:
        try:
            proc = subprocess.run([fc_list, ":", "file", "family"], capture_output=True, text=True, timeout=5, check=False)
            for pat in patterns:
                for line in proc.stdout.splitlines():
                    low = line.lower()
                    if pat in low:
                        fpath = line.split(":", 1)[0].strip()
                        if Path(fpath).exists():
                            return fpath
        except Exception:
            pass

    roots = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path("/System/Library/Fonts"), Path("/Library/Fonts")]
    for root in roots:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if p.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            low = p.name.lower()
            for pat in patterns:
                key = pat.replace(" ", "")
                if key in low.replace(" ", "").replace("-", "").replace("_", ""):
                    candidates.append(str(p))
                    break
    return candidates[0] if candidates else None


def load_font(ImageFont: Any, size: int, prefer_cjk: bool = False, explicit_font: str = "", prefer_serif: bool = False) -> Tuple[Any, str]:
    size = max(8, int(size))
    if explicit_font and Path(explicit_font).exists():
        try:
            return ImageFont.truetype(explicit_font, size=size), explicit_font
        except Exception:
            pass
    found = find_system_font(prefer_cjk=prefer_cjk, prefer_serif=prefer_serif)
    if found:
        try:
            return ImageFont.truetype(found, size=size), found
        except Exception:
            pass
    return ImageFont.load_default(), "PIL_default"


def cmd_grid(args: argparse.Namespace) -> int:
    Image, _, ImageDraw, _, ImageFont = require_pil()
    img = Image.open(args.image).convert("RGBA")
    w, h = img.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font_sz = max(12, min(26, int(min(w, h) * 0.018)))
    font, _ = load_font(ImageFont, font_sz, prefer_cjk=False)

    step = int(args.step)
    minor = step // 2
    for v in range(minor, 1000, minor):
        x = int(round(v * w / 1000.0))
        y = int(round(v * h / 1000.0))
        is_major = (v % step == 0)
        color = (220, 40, 40, 145) if is_major else (40, 110, 220, 75)
        lw = 2 if is_major else 1
        draw.line([(x, 0), (x, h)], fill=color, width=lw)
        draw.line([(0, y), (w, y)], fill=color, width=lw)
        if is_major:
            # Top & bottom X labels
            label_x = str(v)
            draw.rectangle([x + 2, 2, x + 44, 2 + font_sz + 6], fill=(255, 255, 255, 210))
            draw.text((x + 4, 4), label_x, fill=(190, 20, 20, 255), font=font)
            # Left Y labels
            draw.rectangle([2, y + 2, 46, y + font_sz + 8], fill=(255, 255, 255, 210))
            draw.text((4, y + 4), label_x, fill=(190, 20, 20, 255), font=font)

    out_img = Image.alpha_composite(img, overlay).convert("RGB")
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_img.save(out_path)
    print(json.dumps({"ok": True, "out": str(out_path), "width": w, "height": h, "scale": "0..1000"}, indent=2))
    return 0


def cmd_crop(args: argparse.Namespace) -> int:
    Image, _, _, _, _ = require_pil()
    img = Image.open(args.image)
    w, h = img.size
    raw_bbox = parse_bbox_str(args.bbox)
    tx1, ty1, tx2, ty2 = norm_to_px(raw_bbox, w, h, pixel_coords=args.pixel_coords)
    tw = tx2 - tx1
    th = ty2 - ty1

    pad_x = max(int(round(tw * args.pad_ratio)), int(args.min_pad))
    pad_y = max(int(round(th * args.pad_ratio)), int(args.min_pad))

    cx1 = max(0, tx1 - pad_x)
    cy1 = max(0, ty1 - pad_y)
    cx2 = min(w, tx2 + pad_x)
    cy2 = min(h, ty2 + pad_y)

    # Enforce min crop size if possible within image bounds
    min_sz = int(args.min_size)
    if (cx2 - cx1) < min_sz and w >= min_sz:
        need = min_sz - (cx2 - cx1)
        cx1 = max(0, cx1 - need // 2)
        cx2 = min(w, cx1 + min_sz)
        cx1 = max(0, cx2 - min_sz)
    if (cy2 - cy1) < min_sz and h >= min_sz:
        need = min_sz - (cy2 - cy1)
        cy1 = max(0, cy1 - need // 2)
        cy2 = min(h, cy1 + min_sz)
        cy1 = max(0, cy2 - min_sz)

    # Guard against extreme aspect ratios (keep within 0.45..2.2 when feasible)
    cw, ch = cx2 - cx1, cy2 - cy1
    if args.aspect_guard and cw > 0 and ch > 0:
        if cw / ch > 2.2:
            target_h = min(h, int(round(cw / 2.0)))
            extra = target_h - ch
            cy1 = max(0, cy1 - extra // 2)
            cy2 = min(h, cy1 + target_h)
            cy1 = max(0, cy2 - target_h)
        elif ch / cw > 2.2:
            target_w = min(w, int(round(ch / 2.0)))
            extra = target_w - cw
            cx1 = max(0, cx1 - extra // 2)
            cx2 = min(w, cx1 + target_w)
            cx1 = max(0, cx2 - target_w)

    cropped = img.crop((cx1, cy1, cx2, cy2))
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(out_path)

    meta = {
        "schema_version": "g04-crop-meta/v1",
        "source_image": str(args.image),
        "crop_image": str(out_path),
        "orig_size": [w, h],
        "crop_box_px": [cx1, cy1, cx2, cy2],
        "crop_size": [cx2 - cx1, cy2 - cy1],
        "target_box_px": [tx1, ty1, tx2, ty2],
        "target_box_norm_1000": px_to_norm((tx1, ty1, tx2, ty2), w, h),
        "target_in_crop_px": [tx1 - cx1, ty1 - cy1, tx2 - cx1, ty2 - cy1],
        "target_in_crop_norm_1000": px_to_norm((tx1 - cx1, ty1 - cy1, tx2 - cx1, ty2 - cy1), cx2 - cx1, cy2 - cy1),
    }
    meta_path = Path(args.meta_out)
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "crop_out": str(out_path), "meta_out": str(meta_path), "crop_size": meta["crop_size"]}, indent=2))
    return 0


def cmd_match_size(args: argparse.Namespace) -> int:
    Image, _, _, _, _ = require_pil()
    np = try_import_numpy()
    ref = Image.open(args.reference)
    cand = Image.open(args.candidate).convert("RGB")
    rw, rh = ref.size
    cw, ch = cand.size
    r_ar = rw / max(rh, 1)
    c_ar = cw / max(ch, 1)
    ar_delta_pct = abs(c_ar - r_ar) / max(r_ar, 1e-6) * 100.0
    resized = False
    resize_method = "exact_match"
    resampler = getattr(Image, "Resampling", Image).LANCZOS
    if (cw, ch) != (rw, rh):
        resized = True
        if args.preserve_ar_pad and ar_delta_pct > 2.5:
            # Uniformly fit inside (rw, rh) without stretching glyphs; pad with sampled border bg
            scale = min(rw / max(cw, 1), rh / max(ch, 1))
            nw = max(1, int(round(cw * scale)))
            nh = max(1, int(round(ch * scale)))
            scaled = cand.resize((nw, nh), resampler)
            bg_rgb = (255, 255, 255)
            if np is not None:
                arr = np.asarray(cand, dtype=np.float32)
                border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]], axis=0)
                med = np.median(border, axis=0)
                bg_rgb = (int(round(med[0])), int(round(med[1])), int(round(med[2])))
            canvas = Image.new("RGB", (rw, rh), bg_rgb)
            canvas.paste(scaled, ((rw - nw) // 2, (rh - nh) // 2))
            cand = canvas
            resize_method = "uniform_fit_with_sampled_border_pad"
        else:
            cand = cand.resize((rw, rh), resampler)
            resize_method = "direct_lanczos_resize"
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cand.save(out_path)
    report = {
        "ok": True,
        "reference_size": [rw, rh],
        "candidate_input_size": [cw, ch],
        "output_size": [rw, rh],
        "resized": resized,
        "resize_method": resize_method,
        "aspect_ratio_delta_pct": round(ar_delta_pct, 3),
        "aspect_ratio_warning": ar_delta_pct > 3.0,
        "out": str(out_path),
    }
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    Image, ImageChops, ImageDraw, _, _ = require_pil()
    np = try_import_numpy()
    orig = Image.open(args.original).convert("RGB")
    cand = Image.open(args.candidate).convert("RGB")
    w, h = orig.size
    resized_for_diff = False
    if cand.size != orig.size:
        resampler = getattr(Image, "Resampling", Image).LANCZOS
        cand = cand.resize(orig.size, resampler)
        resized_for_diff = True

    threshold = int(args.threshold)
    target_boxes_px: List[Tuple[int, int, int, int]] = []
    if args.spec and Path(args.spec).exists():
        spec_data = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        items = spec_data.get("items", spec_data if isinstance(spec_data, list) else [])
        for it in items:
            if str(it.get("action", "")).lower() == "preserve":
                continue
            bb = it.get("bbox_norm_1000") or it.get("bbox")
            if isinstance(bb, list) and len(bb) == 4:
                px = norm_to_px(bb, w, h, pixel_coords=False)
                # Slightly expand box by 2% for local layout/wrap tolerance
                mx = int(round(w * 0.02))
                my = int(round(h * 0.02))
                target_boxes_px.append((max(0, px[0] - mx), max(0, px[1] - my), min(w, px[2] + mx), min(h, px[3] + my)))

    if np is not None:
        a = np.asarray(orig, dtype=np.int16)
        b = np.asarray(cand, dtype=np.int16)
        max_diff = np.max(np.abs(a - b), axis=2)
        changed_mask = max_diff > threshold
        total_px = w * h
        changed_px = int(np.sum(changed_mask))
        changed_ratio = changed_px / max(total_px, 1)
        mean_abs_diff = float(np.mean(max_diff))

        inside_ratio = None
        outside_ratio = None
        outside_drift = False
        if target_boxes_px:
            tmask = np.zeros((h, w), dtype=bool)
            for bx1, by1, bx2, by2 in target_boxes_px:
                tmask[by1:by2, bx1:bx2] = True
            t_area = int(np.sum(tmask))
            o_area = total_px - t_area
            inside_ratio = round(int(np.sum(changed_mask & tmask)) / max(t_area, 1), 5)
            outside_ratio = round(int(np.sum(changed_mask & (~tmask))) / max(o_area, 1), 5)
            outside_drift = outside_ratio > 0.015

        # Find changed bounding box in 1000-norm coordinates
        ys, xs = np.where(changed_mask)
        changed_bbox_norm = (
            px_to_norm((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1), w, h)
            if len(xs) > 0
            else None
        )

        # Render highlighted diff image: faded original + bright red on changed pixels
        vis = (a.astype(np.float32) * 0.45 + 140.0).clip(0, 255).astype(np.uint8)
        vis[changed_mask] = np.array([235, 35, 35], dtype=np.uint8)
        vis_img = Image.fromarray(vis)
    else:
        diff_img = ImageChops.difference(orig, cand).convert("L")
        hist = diff_img.histogram()
        total_px = w * h
        changed_px = sum(hist[threshold + 1 :])
        changed_ratio = changed_px / max(total_px, 1)
        mean_abs_diff = sum(i * c for i, c in enumerate(hist)) / max(total_px, 1)
        inside_ratio = None
        outside_ratio = None
        outside_drift = False
        bbox = diff_img.point(lambda p: 255 if p > threshold else 0).getbbox()
        changed_bbox_norm = px_to_norm(bbox, w, h) if bbox else None
        vis_img = Image.blend(orig, diff_img.convert("RGB"), 0.55)

    draw = ImageDraw.Draw(vis_img)
    for bx1, by1, bx2, by2 in target_boxes_px:
        draw.rectangle([bx1, by1, bx2, by2], outline=(0, 180, 60), width=3)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    vis_img.save(out_path)

    report = {
        "ok": True,
        "width": w,
        "height": h,
        "resized_for_diff": resized_for_diff,
        "threshold": threshold,
        "changed_pixels": changed_px,
        "changed_pixel_ratio": round(changed_ratio, 5),
        "mean_abs_channel_diff": round(mean_abs_diff, 3),
        "changed_overall_bbox_norm_1000": changed_bbox_norm,
        "inside_targets_changed_ratio": inside_ratio,
        "outside_targets_changed_ratio": outside_ratio,
        "outside_target_drift_detected": outside_drift,
        "diff_image": str(out_path),
    }
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def make_feathered_mask(
    Image: Any, ImageDraw: Any, ImageFilter: Any, size: Tuple[int, int], box: Tuple[int, int, int, int], feather: int
) -> Any:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    x1, y1, x2, y2 = box
    draw.rectangle([x1, y1, x2, y2], fill=255)
    if feather > 0:
        mask = mask.filter(ImageFilter.GaussianBlur(radius=feather))
    return mask


def align_crop_by_border(
    orig_crop: Any, edited_crop: Any, inner_box: Tuple[int, int, int, int], max_shift: int
) -> Tuple[Any, Dict[str, Any]]:
    """Align edited_crop to orig_crop using untouched outer border pixels (coarse-to-fine)."""
    np = try_import_numpy()
    cw, ch = orig_crop.size
    if np is None or max_shift <= 0:
        return edited_crop, {"alignment_method": "none", "best_shift": [0, 0], "border_mae_before": None, "border_mae_after": None, "alignment_warning": False}

    a = np.asarray(orig_crop.convert("RGB"), dtype=np.float32)
    b = np.asarray(edited_crop.convert("RGB"), dtype=np.float32)

    tx1, ty1, tx2, ty2 = inner_box
    guard = 12
    ring = np.ones((ch, cw), dtype=bool)
    ring[max(0, ty1 - guard) : min(ch, ty2 + guard), max(0, tx1 - guard) : min(cw, tx2 + guard)] = False

    ms = min(max_shift, cw // 8, ch // 8)
    if ms < 2:
        mae = float(np.mean(np.abs(a[ring] - b[ring]))) if np.any(ring) else 0.0
        return edited_crop, {
            "alignment_method": "border_check_only",
            "best_shift": [0, 0],
            "border_mae_before": round(mae, 3),
            "border_mae_after": round(mae, 3),
            "alignment_warning": mae > 18.0,
        }

    # Restrict ring to interior [ms : h-ms, ms : w-ms] so every shift stays strictly in-bounds
    valid_ring = ring[ms : ch - ms, ms : cw - ms]
    if int(np.sum(valid_ring)) < 200:
        mae = float(np.mean(np.abs(a[ring] - b[ring]))) if np.any(ring) else 0.0
        return edited_crop, {
            "alignment_method": "insufficient_border_ring",
            "best_shift": [0, 0],
            "border_mae_before": round(mae, 3),
            "border_mae_after": round(mae, 3),
            "alignment_warning": mae > 18.0,
        }

    a_ref = a[ms : ch - ms, ms : cw - ms][valid_ring]

    def eval_shift(dx: int, dy: int) -> float:
        # Shifting edited image by (+dx, +dy) means pixel (x,y) samples b at (x-dx, y-dy)
        sub = b[ms - dy : ch - ms - dy, ms - dx : cw - ms - dx][valid_ring]
        return float(np.mean(np.abs(a_ref - sub)))

    mae_before = eval_shift(0, 0)
    best_dx, best_dy, best_mae = 0, 0, mae_before

    # Stage 1: coarse search stride 4
    stride = 4 if ms >= 8 else 2
    for dy in range(-ms, ms + 1, stride):
        for dx in range(-ms, ms + 1, stride):
            val = eval_shift(dx, dy)
            if val < best_mae:
                best_mae, best_dx, best_dy = val, dx, dy

    # Stage 2: fine search stride 1 around coarse optimum
    cdx, cdy = best_dx, best_dy
    for dy in range(max(-ms, cdy - stride), min(ms, cdy + stride) + 1):
        for dx in range(max(-ms, cdx - stride), min(ms, cdx + stride) + 1):
            val = eval_shift(dx, dy)
            if val < best_mae:
                best_mae, best_dx, best_dy = val, dx, dy

    # Apply shift only if it genuinely improves alignment
    from PIL import Image  # type: ignore

    if (best_dx != 0 or best_dy != 0) and best_mae < mae_before - 0.5:
        shifted = orig_crop.copy()
        shifted.paste(edited_crop, (best_dx, best_dy))
        out_crop = shifted
    else:
        best_dx, best_dy, best_mae = 0, 0, mae_before
        out_crop = edited_crop

    return out_crop, {
        "alignment_method": "border_ring_coarse_to_fine_mae",
        "best_shift": [best_dx, best_dy],
        "border_mae_before": round(mae_before, 3),
        "border_mae_after": round(best_mae, 3),
        "alignment_warning": best_mae > 18.0,
    }


def cmd_composite(args: argparse.Namespace) -> int:
    Image, _, ImageDraw, ImageFilter, _ = require_pil()
    base = Image.open(args.base).convert("RGBA")
    bw, bh = base.size
    feather = int(args.feather)
    expand_px = int(args.expand_px)

    report: Dict[str, Any] = {"ok": True, "mode": "", "base_size": [bw, bh], "feather": feather}

    if args.edited_crop:
        if not args.meta:
            raise ValueError("--meta is required when using --edited-crop")
        meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
        cx1, cy1, cx2, cy2 = meta["crop_box_px"]
        cw, ch = cx2 - cx1, cy2 - cy1
        itx1, ity1, itx2, ity2 = meta["target_in_crop_px"]

        edited_crop = Image.open(args.edited_crop).convert("RGBA")
        if edited_crop.size != (cw, ch):
            resampler = getattr(Image, "Resampling", Image).LANCZOS
            edited_crop = edited_crop.resize((cw, ch), resampler)

        orig_crop = base.crop((cx1, cy1, cx2, cy2))
        aligned_crop, align_info = align_crop_by_border(
            orig_crop, edited_crop, (itx1, ity1, itx2, ity2), max_shift=int(args.max_shift)
        )

        # Compute inner paste rectangle clamped strictly away from crop edge by feather margin
        edge_safe = max(2, feather)
        px1 = max(edge_safe, itx1 - expand_px)
        py1 = max(edge_safe, ity1 - expand_px)
        px2 = min(cw - edge_safe, itx2 + expand_px)
        py2 = min(ch - edge_safe, ity2 + expand_px)
        if px2 <= px1 or py2 <= py1:
            px1, py1, px2, py2 = itx1, ity1, itx2, ity2

        mask = make_feathered_mask(Image, ImageDraw, ImageFilter, (cw, ch), (px1, py1, px2, py2), feather=feather)
        blended_crop = Image.composite(aligned_crop, orig_crop, mask)
        result = base.copy()
        result.paste(blended_crop, (cx1, cy1))
        report["mode"] = "crop_onto_base"
        report["alignment"] = align_info
        report["alignment_warning"] = align_info.get("alignment_warning", False)
        report["pasted_box_in_crop_px"] = [px1, py1, px2, py2]
    elif args.edited_full:
        edited_full = Image.open(args.edited_full).convert("RGBA")
        if edited_full.size != (bw, bh):
            resampler = getattr(Image, "Resampling", Image).LANCZOS
            edited_full = edited_full.resize((bw, bh), resampler)

        if args.restore_regions:
            # Start from edited_full and restore specified untouched boxes from base
            result = edited_full.copy()
            boxes = [parse_bbox_str(seg) for seg in args.restore_regions.split(";") if seg.strip()]
            mask = Image.new("L", (bw, bh), 0)
            draw = ImageDraw.Draw(mask)
            for bb in boxes:
                x1, y1, x2, y2 = norm_to_px(bb, bw, bh, pixel_coords=args.pixel_coords)
                draw.rectangle([x1, y1, x2, y2], fill=255)
            if feather > 0:
                mask = mask.filter(ImageFilter.GaussianBlur(radius=feather))
            result = Image.composite(base, result, mask)
            report["mode"] = "restore_untouched_from_base"
            report["regions_count"] = len(boxes)
        elif args.regions:
            # Start from lossless base and paste ONLY specified verified edited boxes
            boxes = [parse_bbox_str(seg) for seg in args.regions.split(";") if seg.strip()]
            mask = Image.new("L", (bw, bh), 0)
            draw = ImageDraw.Draw(mask)
            for bb in boxes:
                x1, y1, x2, y2 = norm_to_px(bb, bw, bh, pixel_coords=args.pixel_coords)
                draw.rectangle(
                    [max(0, x1 - expand_px), max(0, y1 - expand_px), min(bw, x2 + expand_px), min(bh, y2 + expand_px)],
                    fill=255,
                )
            if feather > 0:
                mask = mask.filter(ImageFilter.GaussianBlur(radius=feather))
            result = Image.composite(edited_full, base, mask)
            report["mode"] = "selective_edited_onto_base"
            report["regions_count"] = len(boxes)
        else:
            raise ValueError("With --edited-full, specify either --regions or --restore-regions")
    else:
        raise ValueError("Provide either --edited-crop or --edited-full")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Preserve RGB if base had no meaningful alpha
    result.convert("RGB").save(out_path)
    report["out"] = str(out_path)
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_zoom_audit(args: argparse.Namespace) -> int:
    Image, ImageChops, ImageDraw, _, ImageFont = require_pil()
    np = try_import_numpy()
    orig = Image.open(args.original).convert("RGB")
    cand = Image.open(args.candidate).convert("RGB")
    w, h = orig.size
    if cand.size != orig.size:
        resampler = getattr(Image, "Resampling", Image).LANCZOS
        cand = cand.resize(orig.size, resampler)

    spec_data = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    items = spec_data.get("items", spec_data if isinstance(spec_data, list) else [])
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    scale = float(args.scale)
    pad_px = int(args.pad_px)
    font, _ = load_font(ImageFont, 18, prefer_cjk=True)
    resampler = getattr(Image, "Resampling", Image).LANCZOS

    panels: List[Tuple[str, Any]] = []
    audit_entries: List[Dict[str, Any]] = []

    for idx, it in enumerate(items, start=1):
        bb = it.get("bbox_norm_1000") or it.get("bbox")
        if not (isinstance(bb, list) and len(bb) == 4):
            continue
        item_id = str(it.get("id") or f"ITEM_{idx:02d}")
        action = str(it.get("action", "replace")).lower()
        tx1, ty1, tx2, ty2 = norm_to_px(bb, w, h, pixel_coords=False)
        x1 = max(0, tx1 - pad_px)
        y1 = max(0, ty1 - pad_px)
        x2 = min(w, tx2 + pad_px)
        y2 = min(h, ty2 + pad_px)

        o_crop = orig.crop((x1, y1, x2, y2))
        c_crop = cand.crop((x1, y1, x2, y2))

        # Measure change specifically inside target box
        o_in = orig.crop((tx1, ty1, tx2, ty2))
        c_in = cand.crop((tx1, ty1, tx2, ty2))
        if np is not None:
            d = np.max(np.abs(np.asarray(o_in, dtype=np.int16) - np.asarray(c_in, dtype=np.int16)), axis=2)
            bbox_changed_ratio = float(np.mean(d > 15))
        else:
            diff_l = ImageChops.difference(o_in, c_in).convert("L")
            hist = diff_l.histogram()
            bbox_changed_ratio = sum(hist[16:]) / max(o_in.size[0] * o_in.size[1], 1)

        flag = None
        if action != "preserve" and bbox_changed_ratio < 0.002:
            flag = "suspicious_unchanged_target"
        elif action == "preserve" and bbox_changed_ratio > 0.02:
            flag = "preserve_anchor_drifted"

        # Upscale for crisp inspection (cap width at 600px per half)
        cw, ch = o_crop.size
        eff_scale = min(scale, 600.0 / max(cw, 1), 360.0 / max(ch, 1))
        eff_scale = max(1.0, eff_scale)
        nw, nh = int(round(cw * eff_scale)), int(round(ch * eff_scale))
        o_big = o_crop.resize((nw, nh), resampler)
        c_big = c_crop.resize((nw, nh), resampler)

        header_h = 34
        gap = 10
        panel = Image.new("RGB", (nw * 2 + gap, nh + header_h), (245, 247, 250))
        panel.paste(o_big, (0, header_h))
        panel.paste(c_big, (nw + gap, header_h))
        draw = ImageDraw.Draw(panel)
        draw.line([(nw + gap // 2, header_h), (nw + gap // 2, nh + header_h)], fill=(180, 180, 190), width=2)
        exp = str(it.get("target_text", it.get("expected_text", "")))
        header = f"{item_id} [{action}] -> {exp[:42]}"
        draw.text((8, 6), header, fill=(20, 30, 50), font=font)
        draw.text((8, header_h + 4), "ORIG", fill=(200, 30, 30), font=font)
        draw.text((nw + gap + 8, header_h + 4), "EDITED", fill=(15, 130, 45), font=font)

        indiv_path = out_dir / f"{item_id}_compare.png"
        panel.save(indiv_path)
        panels.append((item_id, panel))
        audit_entries.append(
            {
                "id": item_id,
                "action": action,
                "bbox_changed_ratio": round(bbox_changed_ratio, 5),
                "flag": flag,
                "compare_image": str(indiv_path),
            }
        )

    # Assemble compact contact sheets (up to 6 panels per sheet) to conserve VLM calls
    sheet_paths: List[str] = []
    per_sheet = int(args.per_sheet)
    for s_idx in range(0, len(panels), per_sheet):
        chunk = panels[s_idx : s_idx + per_sheet]
        max_w = max(p.size[0] for _, p in chunk)
        total_h = sum(p.size[1] + 12 for _, p in chunk) + 12
        sheet = Image.new("RGB", (max_w + 24, total_h), (255, 255, 255))
        y = 12
        for _, p in chunk:
            sheet.paste(p, (12, y))
            y += p.size[1] + 12
        sp = out_dir / f"audit_sheet_{s_idx // per_sheet + 1:02d}.png"
        sheet.save(sp)
        sheet_paths.append(str(sp))

    summary = {
        "ok": True,
        "audited_count": len(audit_entries),
        "contact_sheets": sheet_paths,
        "flagged_items": [e for e in audit_entries if e["flag"] is not None],
        "items": audit_entries,
    }
    (out_dir / "zoom_audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def sample_text_color(orig_img: Any, box: Tuple[int, int, int, int]) -> Tuple[int, int, int]:
    """Sample dominant foreground text color (furthest from border background color)."""
    np = try_import_numpy()
    crop = orig_img.convert("RGB").crop(box)
    if np is None:
        return (20, 20, 20)
    arr = np.asarray(crop, dtype=np.float32)
    h, w, _ = arr.shape
    if h < 4 or w < 4:
        return (20, 20, 20)
    border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]], axis=0)
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(arr - bg, axis=2)
    thresh = float(np.percentile(dist, 92))
    fg = arr[dist >= max(thresh, 25.0)]
    if len(fg) == 0:
        return (20, 20, 20)
    med = np.median(fg, axis=0)
    return (int(round(med[0])), int(round(med[1])), int(round(med[2])))


def parse_hex_color(color_str: str) -> Tuple[int, int, int]:
    c = color_str.strip().lstrip("#")
    if len(c) == 6:
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
    raise ValueError(f"Expected hex color like #112233, got: {color_str}")


def cmd_render_rescue(args: argparse.Namespace) -> int:
    """Strictly gated Pass-3 rescue: render exact Unicode or Matplotlib mathtext onto model-inpainted bg."""
    Image, _, ImageDraw, _, ImageFont = require_pil()
    base = Image.open(args.base).convert("RGBA")
    w, h = base.size
    bb = parse_bbox_str(args.bbox)
    x1, y1, x2, y2 = norm_to_px(bb, w, h, pixel_coords=args.pixel_coords)
    bw, bh = x2 - x1, y2 - y1

    if args.color.lower() == "auto":
        if args.sample_from and Path(args.sample_from).exists():
            rgb = sample_text_color(Image.open(args.sample_from), (x1, y1, x2, y2))
        else:
            rgb = (20, 20, 20)
    else:
        rgb = parse_hex_color(args.color)

    text = args.text.replace("\\n", "\n")
    used_engine = "PIL"
    used_font = ""

    if args.mathtext and importlib.util.find_spec("matplotlib") is not None:
        import io
        import matplotlib  # type: ignore

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt  # type: ignore

        dpi = 300
        fig_w = max(bw / dpi * 1.4, 0.8)
        fig_h = max(bh / dpi * 1.4, 0.4)
        fig = plt.figure(figsize=(fig_w, fig_h), dpi=dpi)
        fig.patch.set_alpha(0.0)
        hex_c = "#{:02x}{:02x}{:02x}".format(*rgb)
        pt = float(args.font_size) if args.font_size > 0 else max(8.0, bh * 72.0 / dpi * 0.72)
        fig.text(
            0.5,
            0.5,
            text,
            ha="center",
            va="center",
            color=hex_c,
            fontsize=pt,
            fontweight="bold" if args.bold else "normal",
        )
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=dpi, transparent=True, bbox_inches="tight", pad_inches=0.02)
        plt.close(fig)
        buf.seek(0)
        rendered = Image.open(buf).convert("RGBA")
        # Fit strictly inside target bbox while preserving aspect ratio
        scale = min(bw / max(rendered.size[0], 1), bh / max(rendered.size[1], 1), 1.0)
        if scale < 1.0:
            resampler = getattr(Image, "Resampling", Image).LANCZOS
            rendered = rendered.resize(
                (max(1, int(round(rendered.size[0] * scale))), max(1, int(round(rendered.size[1] * scale)))),
                resampler,
            )
        px = x1 + (bw - rendered.size[0]) // 2
        py = y1 + (bh - rendered.size[1]) // 2
        base.alpha_composite(rendered, (px, py))
        used_engine = "matplotlib_mathtext"
        used_font = "matplotlib_stix_dejavu"
    else:
        has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in text)
        lines = text.splitlines() or [text]
        init_size = int(args.font_size) if args.font_size > 0 else max(12, int(bh / max(len(lines), 1) * 0.78))
        font, used_font = load_font(
            ImageFont, init_size, prefer_cjk=has_cjk, explicit_font=args.font, prefer_serif=args.serif
        )
        draw = ImageDraw.Draw(base)
        # Step down font size if text exceeds bbox width/height
        sz = init_size
        while sz >= 10:
            font, used_font = load_font(
                ImageFont, sz, prefer_cjk=has_cjk, explicit_font=args.font, prefer_serif=args.serif
            )
            tb = draw.multiline_textbbox((0, 0), text, font=font, align=args.align, spacing=max(4, sz // 5))
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            if tw <= bw * 1.02 and th <= bh * 1.04:
                break
            sz -= 2

        tb = draw.multiline_textbbox((0, 0), text, font=font, align=args.align, spacing=max(4, sz // 5))
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        if args.align == "left":
            tx = x1
        elif args.align == "right":
            tx = x2 - tw
        else:
            tx = x1 + (bw - tw) // 2
        ty = y1 + (bh - th) // 2 - tb[1]
        draw.multiline_text((tx, ty), text, fill=(rgb[0], rgb[1], rgb[2], 255), font=font, align=args.align, spacing=max(4, sz // 5))

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_path)
    print(
        json.dumps(
            {
                "ok": True,
                "out": str(out_path),
                "engine": used_engine,
                "font_used": used_font,
                "color_rgb": list(rgb),
                "target_box_px": [x1, y1, x2, y2],
                "reminder": "MANDATORY: Visually inspect a 3x zoom crop before accepting this rescue render.",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Scientific figure image operations helper.")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("grid", help="Draw 0..1000 normalized coordinate grid overlay.")
    g.add_argument("--image", required=True)
    g.add_argument("--out", required=True)
    g.add_argument("--step", type=int, default=100)
    g.set_defaults(func=cmd_grid)

    c = sub.add_parser("crop", help="Extract context-padded crop around target bbox.")
    c.add_argument("--image", required=True)
    c.add_argument("--bbox", required=True, help="x1,y1,x2,y2 (0..1000 norm by default)")
    c.add_argument("--pixel-coords", action="store_true")
    c.add_argument("--pad-ratio", type=float, default=1.8)
    c.add_argument("--min-pad", type=int, default=64)
    c.add_argument("--min-size", type=int, default=512)
    c.add_argument("--aspect-guard", action="store_true", default=True)
    c.add_argument("--out", required=True)
    c.add_argument("--meta-out", required=True)
    c.set_defaults(func=cmd_crop)

    m = sub.add_parser("match-size", help="Restore candidate image to exact original dimensions.")
    m.add_argument("--reference", required=True)
    m.add_argument("--candidate", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--report", default="")
    m.add_argument("--preserve-ar-pad", action="store_true", help="Use uniform scaling + sampled border padding if aspect ratio snapped > 2.5%")
    m.set_defaults(func=cmd_match_size)

    d = sub.add_parser("diff", help="Compute pixel diff and visual drift heatmap.")
    d.add_argument("--original", required=True)
    d.add_argument("--candidate", required=True)
    d.add_argument("--spec", default="", help="Optional edit_spec.json for inside/outside target drift check")
    d.add_argument("--threshold", type=int, default=15)
    d.add_argument("--out", required=True)
    d.add_argument("--report", default="")
    d.set_defaults(func=cmd_diff)

    comp = sub.add_parser("composite", help="Alignment-checked feathered compositing.")
    comp.add_argument("--base", required=True, help="Lossless original image")
    comp.add_argument("--edited-crop", default="", help="Edited local crop image")
    comp.add_argument("--meta", default="", help="crop metadata JSON from crop subcommand")
    comp.add_argument("--edited-full", default="", help="Edited full-canvas image")
    comp.add_argument("--regions", default="", help="Semicolon-separated bboxes to paste from edited-full onto base")
    comp.add_argument("--restore-regions", default="", help="Semicolon-separated bboxes to restore from base onto edited-full")
    comp.add_argument("--pixel-coords", action="store_true")
    comp.add_argument("--feather", type=int, default=8)
    comp.add_argument("--expand-px", type=int, default=10)
    comp.add_argument("--max-shift", type=int, default=24)
    comp.add_argument("--out", required=True)
    comp.add_argument("--report", default="")
    comp.set_defaults(func=cmd_composite)

    z = sub.add_parser("zoom-audit", help="Generate enlarged side-by-side crops + contact sheets.")
    z.add_argument("--original", required=True)
    z.add_argument("--candidate", required=True)
    z.add_argument("--spec", required=True)
    z.add_argument("--out-dir", required=True)
    z.add_argument("--scale", type=float, default=3.0)
    z.add_argument("--pad-px", type=int, default=40)
    z.add_argument("--per-sheet", type=int, default=6)
    z.set_defaults(func=cmd_zoom_audit)

    r = sub.add_parser("render-rescue", help="Gated Pass-3 precision text/mathtext render onto model-inpainted bg.")
    r.add_argument("--base", required=True, help="Model-inpainted clean background image")
    r.add_argument("--bbox", required=True, help="Target bbox x1,y1,x2,y2 (0..1000 norm by default)")
    r.add_argument("--pixel-coords", action="store_true")
    r.add_argument("--text", required=True)
    r.add_argument("--mathtext", action="store_true", help="Render via matplotlib mathtext (for delicate formulas)")
    r.add_argument("--color", default="auto", help="Hex color (#112233) or 'auto'")
    r.add_argument("--sample-from", default="", help="Original image to auto-sample foreground text color from")
    r.add_argument("--font", default="", help="Optional explicit TTF/OTF font path")
    r.add_argument("--font-size", type=float, default=0, help="Explicit font size (0 = auto-fit)")
    r.add_argument("--align", choices=["left", "center", "right"], default="center")
    r.add_argument("--serif", action="store_true")
    r.add_argument("--bold", action="store_true")
    r.add_argument("--out", required=True)
    r.set_defaults(func=cmd_render_rescue)
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return int(args.func(args))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
