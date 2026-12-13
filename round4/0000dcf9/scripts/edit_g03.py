"""edit_g03.py — execute the locked local edit and auto-repair protected drift.

Modes:
  auto            : deterministic PIL edit + feathered composite (default)
  feather_composite: composite an already-edited image onto the locked base
  pil_local_edit  : deterministic local ops only, no compositing

Usage:
  python3 scripts/edit_g03.py --edit-plan /app/work/edit_plan.json \
      --out-dir /app/output --work /app/work [--edited /app/work/raw_model_edit.png] \
      [--bbox x0,y0,x1,y1 ...] [--feather 8] [--report-out /app/work/compose_report.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gkcore as gk


def color_mask(im, src_rgb, tol=0.10):
    h, s, v = gk._rgb_to_hsv(np.asarray(gk.to_rgb(im), dtype=np.float32))
    if src_rgb is None:
        return (s > 0.12) & (v > 0.12) & (v < 0.98)
    sh, ss, sv = [float(a[0, 0]) for a in gk._rgb_to_hsv(np.asarray([[src_rgb]], dtype=np.float32))]
    dh = np.minimum(np.abs(h - sh), 1.0 - np.abs(h - sh))
    return (dh < tol) & (np.abs(v - sv) < 0.28) & (s > 0.05)


def detect_region(im, target):
    """Find the bbox of the object to edit (color match or task bbox)."""
    w, h = im.size
    if target.get("bbox"):
        return tuple(target["bbox"])
    src = target.get("src_color")
    if src is not None:
        m = color_mask(im, src)
        if m.sum() >= 25:
            ys, xs = np.where(m)
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            # pad a little so edges/antialias go along
            pad = 4
            return (max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad))
    return None


def apply_edit(base, target, work_dir):
    kind = target.get("kind") or "none"
    bbox = detect_region(base, target)
    if kind == "none":
        return base, {"applied": False, "reason": "no edit op"}
    if kind in ("recolor", "color"):
        src = target.get("src_color")
        dst = target.get("dst_color")
        if dst is None:
            return base, {"applied": False, "reason": "no destination color"}
        if bbox is None:
            # recolor the dominant colored cluster
            m = color_mask(base, None)
            if m.sum() < 25:
                return base, {"applied": False, "reason": "no colored region found"}
            ys, xs = np.where(m)
            bbox = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        out = gk.recolor_region(base, bbox, tuple(dst), tuple(src) if src else None)
        return out, {"applied": True, "op": "recolor", "bbox": list(bbox)}
    if kind == "asset":
        asset = target.get("asset")
        if not asset or not Path(asset).exists():
            return base, {"applied": False, "reason": f"asset missing: {asset}"}
        if bbox is None:
            w, h = base.size
            bw, bh = int(w * 0.25), int(h * 0.25)
            bbox = (w // 2 - bw // 2, h // 2 - bh // 2, w // 2 + bw // 2, h // 2 + bh // 2)
        out = gk.paste_asset(base, bbox, asset)
        return out, {"applied": True, "op": "asset", "bbox": list(bbox), "asset": asset}
    if kind == "material":
        if bbox is None:
            w, h = base.size
            bbox = (w // 4, h // 4, w * 3 // 4, h * 3 // 4)
        out = gk.material_boost(base, bbox)
        return out, {"applied": True, "op": "material", "bbox": list(bbox)}
    return base, {"applied": False, "reason": f"unknown kind {kind}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edit-plan", default="/app/work/edit_plan.json")
    ap.add_argument("--out-dir", default="/app/output")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--edited", default=None)
    ap.add_argument("--mode", default="auto", choices=["auto", "feather_composite", "pil_local_edit"])
    ap.add_argument("--bbox", action="append", default=[])
    ap.add_argument("--feather", type=float, default=None)
    ap.add_argument("--protect-bbox", action="append", default=[])
    ap.add_argument("--report-out", default="/app/work/compose_report.json")
    args = ap.parse_args()

    plan = gk.load_json(args.edit_plan, {})
    if not plan or not plan.get("locked_base", {}).get("path"):
        sys.exit("edit_plan missing locked base")
    base_path = plan["locked_base"]["path"]
    base = Image.open(base_path)
    base_mode = base.mode
    base_alpha = base.getchannel("A") if "A" in base.getbands() else None
    base_rgb = gk.to_rgb(base)

    work = Path(args.work)
    out_dir = Path(args.out_dir)
    work.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    feather = args.feather if args.feather is not None else float(plan.get("feather") or 8)
    protect = [gk.parse_bbox(b, *base.size) for b in args.protect_bbox]
    protect = [b for b in protect if b] or [tuple(b) for b in (plan.get("protect_bboxes") or [])]
    cli_bboxes = [gk.parse_bbox(b, *base.size) for b in args.bbox]
    cli_bboxes = [b for b in cli_bboxes if b]

    ops = []
    raw = base_rgb
    if args.mode in ("auto", "pil_local_edit"):
        for i, target in enumerate(plan.get("targets") or []):
            if i < len(cli_bboxes):
                target = dict(target, bbox=cli_bboxes[i])
            raw, op = apply_edit(raw, target, work)
            ops.append({"target_id": target.get("target_id"), **op})
        raw.save(work / "raw_edited.png")
    elif args.edited:
        raw = gk.to_rgb(Image.open(args.edited))

    # build composite mask: union of applied target bboxes (feathered), minus protect
    target_rects = [tuple(o["bbox"]) for o in ops if o.get("applied") and o.get("bbox")]
    if not target_rects:
        w, h = base_rgb.size
        target_rects = [(0, 0, w, h)]
    mask = Image.new("L", base_rgb.size, 0)
    from PIL import ImageDraw as _ID
    d = _ID.Draw(mask)
    for b in target_rects:
        d.rectangle([b[0], b[1], b[2] - 1, b[3] - 1], fill=255)
    for pb in protect:
        d.rectangle([pb[0], pb[1], pb[2] - 1, pb[3] - 1], fill=0)
    if feather and feather > 0:
        from PIL import ImageFilter
        mask = mask.filter(ImageFilter.GaussianBlur(float(feather)))

    final_rgb = gk.composite(base_rgb, raw, mask)
    if base_alpha is not None:
        final = Image.merge("RGBA", (*final_rgb.split(), base_alpha))
    else:
        final = final_rgb
    fig_path = out_dir / "figure.png"
    final.save(fig_path)

    # diagnostics
    diff = gk.diff_metrics(base_rgb, final_rgb)
    prot_metrics = {}
    if protect:
        pm = Image.new("L", base_rgb.size, 0)
        pd = _ID.Draw(pm)
        for pb in protect:
            pd.rectangle([pb[0], pb[1], pb[2] - 1, pb[3] - 1], fill=255)
        prot_metrics = gk.protected_metrics(base_rgb, final_rgb, pm)
    report = {"mode": args.mode, "locked_base": base_path, "figure": str(fig_path),
              "ops": ops, "diff": diff, "protected": prot_metrics,
              "feather": feather, "protect_bboxes": [list(p) for p in protect]}
    gk.write_json(args.report_out, report)
    print(json.dumps({"status": "OK", "figure": str(fig_path), "ops": len(ops),
                      "diff": diff, "protected": prot_metrics}, ensure_ascii=False))


if __name__ == "__main__":
    main()
