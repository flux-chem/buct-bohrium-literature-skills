"""verify_g03.py — quantitative audit + before/after 3-panel comparison.

Checks: locked-base sha256, size/aspect, per-target change, protected-region
drift (explicit or implicit), border integrity. Renders /app/output/before_after.png.

Usage:
  python3 scripts/verify_g03.py --base <locked> --edited /app/output/figure.png \
      --edit-plan /app/work/edit_plan.json --comparison-out /app/output/before_after.png \
      --out /app/work/verify_report.json [--protected-tools-free]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gkcore as gk

THRESH = {
    "protected_mae": 1.5,
    "protected_drift_ratio": 0.005,
    "protected_local_peak_mae": 12.0,
    "target_min_changed": 0.005,
    "border_mae": 2.0,
    "aspect_tol": 0.005,
}


def complement_mask(size, target_bboxes, pad=2):
    m = Image.new("L", size, 255)
    d = ImageDraw.Draw(m)
    for b in target_bboxes:
        d.rectangle([max(0, b[0] - pad), max(0, b[1] - pad), min(size[0] - 1, b[2] + pad), min(size[1] - 1, b[3] + pad)], fill=0)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--edited", default="/app/output/figure.png")
    ap.add_argument("--edit-plan", default="/app/work/edit_plan.json")
    ap.add_argument("--comparison-out", default="/app/output/before_after.png")
    ap.add_argument("--out", default="/app/work/verify_report.json")
    ap.add_argument("--target-bbox", action="append", default=[])
    ap.add_argument("--protect-bbox", action="append", default=[])
    args = ap.parse_args()

    plan = gk.load_json(args.edit_plan, {})
    base_path = args.base
    out_path = args.edited
    base = Image.open(base_path)
    out = Image.open(out_path)
    bw, bh = base.size
    ow, oh = out.size
    problems = []
    checks = {}

    # 0) locked base
    locked = plan.get("locked_base") or {}
    if locked.get("sha256"):
        checks["base_sha256"] = gk.sha256_file(base_path) == locked.get("sha256")
        if not checks["base_sha256"]:
            problems.append("base_sha256_mismatch")
    # 1) size / aspect
    checks["same_size"] = (bw, bh) == (ow, oh)
    if not checks["same_size"]:
        problems.append("size_mismatch")
    aspect_tol = THRESH["aspect_tol"]
    checks["aspect_ok"] = abs((bw / max(1, bh)) - (ow / max(1, oh))) <= aspect_tol
    if not checks["aspect_ok"]:
        problems.append("aspect_ratio_changed")

    base_rgb, out_rgb = gk.to_rgb(base), gk.to_rgb(out)
    targets = [dict(t) for t in (plan.get("targets") or [])]
    cli = [gk.parse_bbox(b, bw, bh) for b in args.target_bbox]
    cli = [b for b in cli if b]
    for i, t in enumerate(targets):
        if i < len(cli):
            t["bbox"] = cli[i]
    results = []
    target_rects = []
    for t in targets:
        bbox = t.get("bbox")
        if not bbox:
            continue
        bbox = tuple(int(v) for v in bbox)
        target_rects.append(bbox)
        m = gk.diff_metrics(base_rgb, out_rgb, bbox)
        ok = m["changed_ratio"] >= THRESH["target_min_changed"]
        if t.get("kind") not in (None, "none") and not ok:
            problems.append(f"target_not_changed:{t.get('target_id')}")
        results.append({"target_id": t.get("target_id"), "kind": t.get("kind"),
                        "bbox": list(bbox), "diff": m, "changed_ok": ok})

    # 2) protected region
    protect = [gk.parse_bbox(b, bw, bh) for b in args.protect_bbox]
    protect = [b for b in protect if b] or [tuple(b) for b in (plan.get("protect_bboxes") or [])]
    if protect:
        pm = Image.new("L", (bw, bh), 0)
        pd = ImageDraw.Draw(pm)
        for pb in protect:
            pd.rectangle([pb[0], pb[1], pb[2] - 1, pb[3] - 1], fill=255)
        prot = gk.protected_metrics(base_rgb, out_rgb, pm)
        mode = "explicit"
    elif target_rects:
        pm = complement_mask((bw, bh), target_rects, pad=2)
        prot = gk.protected_metrics(base_rgb, out_rgb, pm)
        mode = "implicit-outside-targets"
    else:
        prot = gk.protected_metrics(base_rgb, out_rgb, Image.new("L", (bw, bh), 255))
        mode = "full-image"
    checks["protected"] = prot
    checks["protected_mode"] = mode
    if prot["pixels"] > 0:
        if prot["protected_mae"] > THRESH["protected_mae"]:
            problems.append("protected_mae_exceeded")
        if prot["protected_drift_ratio"] > THRESH["protected_drift_ratio"]:
            problems.append("protected_region_drift_detected")
        if prot["protected_local_peak_mae"] > THRESH["protected_local_peak_mae"]:
            problems.append("protected_local_peak_drift_detected")

    # 3) borders
    checks["border_mae"] = round(gk.border_edges_equal(base_rgb, out_rgb, 2), 4)
    if checks["border_mae"] > THRESH["border_mae"]:
        problems.append("border_changed")

    status = "PASS" if not problems else "FAIL"

    # 4) before/after render
    try:
        gk.make_before_after(base_rgb, out_rgb, args.comparison_out, target_rects, protect,
                             base_label=f"Before", after_label="After (modified)")
        checks["comparison"] = args.comparison_out
    except Exception as e:
        checks["comparison"] = f"error: {e}"

    report = {"status": status, "problems": problems, "checks": checks,
              "target_results": results, "base": base_path, "edited": out_path,
              "comparison": args.comparison_out}
    gk.write_json(args.out, report)
    print(json.dumps(report, ensure_ascii=False)[:1200])
    sys.exit(0 if status == "PASS" else 2)


if __name__ == "__main__":
    main()
