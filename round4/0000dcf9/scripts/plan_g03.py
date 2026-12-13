"""plan_g03.py — build the locked edit plan and a precision prompt.

Usage:
  python3 scripts/plan_g03.py --input-dir /input --inspect-report /app/work/inspect_report.json \
      --out /app/work/edit_plan.json --prompt-out /app/work/local_edit_prompt.txt \
      [--base-version v2] [--target-bbox x0,y0,x1,y1 ...] [--edits-json /app/work/edits.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gkcore as gk


def collect_task_edits(task_info, images, reference_assets, case):
    edits = []
    colors = task_info.get("colors") or []
    bboxes = list(task_info.get("bboxes") or [])
    color_by_word = {c["word"]: c["rgb"] for c in colors}
    # explicit edit records in case.json win
    for key in ("edits", "edit", "modifications", "changes"):
        if isinstance(case, dict) and isinstance(case.get(key), list):
            for i, item in enumerate(case[key]):
                if not isinstance(item, dict):
                    continue
                bbox = gk.parse_bbox(item.get("bbox") or item.get("region") or item.get("target_bbox"))
                edits.append({
                    "target_id": item.get("id") or f"case-{i}",
                    "kind": "recolor" if item.get("color") or item.get("to_color") else (
                        "asset" if item.get("asset") or item.get("reference") else "material"),
                    "bbox": bbox,
                    "src_color": item.get("from_color"),
                    "dst_color": item.get("to_color") or item.get("color"),
                    "asset": item.get("asset") or item.get("reference"),
                    "description": item.get("description") or item.get("instruction") or "",
                })
    if edits:
        return edits
    # infer from task.md
    bbox_iter = iter(bboxes)
    task_text = task_info.get("task_md") or ""
    asset_intent = bool(reference_assets) and bool(re.search(r"替换|replace|素材|图例|asset", task_text, re.I))
    if asset_intent:
        edits.append({"target_id": "target-1", "kind": "asset", "bbox": None,
                      "asset": reference_assets[0], "description": "replace with reference asset"})
    elif len(colors) >= 2:
        edits.append({"target_id": "target-1", "kind": "recolor", "bbox": None,
                      "src_color": colors[0]["rgb"], "dst_color": colors[-1]["rgb"],
                      "description": f"{colors[0]['word']} -> {colors[-1]['word']}"})
    elif len(colors) == 1:
        edits.append({"target_id": "target-1", "kind": "recolor", "bbox": None,
                      "src_color": None, "dst_color": colors[0]["rgb"],
                      "description": f"recolor to {colors[0]['word']}"})
    if not edits and re.search(r"材质|material", task_text):
        edits.append({"target_id": "target-1", "kind": "material", "bbox": None,
                      "description": "material change"})
    if not edits:
        edits.append({"target_id": "target-1", "kind": "none", "bbox": None,
                      "description": "no explicit edit inferred"})
    if bboxes:
        edit = edits[0]
        if edit.get("bbox") is None:
            edit["bbox"] = next(bbox_iter, None)
    return edits


def choose_region(edit, base_info, task_info):
    """Resolve a bbox for an edit, or return None meaning: detect from color."""
    if edit.get("bbox"):
        return tuple(edit["bbox"])
    bboxes = task_info.get("bboxes") or []
    if bboxes:
        return tuple(bboxes[0])
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--inspect-report", default="/app/work/inspect_report.json")
    ap.add_argument("--out", default="/app/work/edit_plan.json")
    ap.add_argument("--prompt-out", default="/app/work/local_edit_prompt.txt")
    ap.add_argument("--base-version", default=None)
    ap.add_argument("--target-bbox", action="append", default=[])
    ap.add_argument("--edits-json", default=None)
    args = ap.parse_args()

    rep = gk.load_json(args.inspect_report, {})
    if not rep:
        sys.exit("inspect_report missing; run inspect_g03.py first")
    input_dir = Path(args.input_dir)
    case = gk.load_json(input_dir / "case.json", {})
    task_info = rep.get("task_info") or gk.parse_task_text(rep.get("task_md") or "")
    if not isinstance(task_info, dict):
        task_info = {}
    task_info["task_md"] = rep.get("task_md") or ""

    locked = rep.get("version_lock", {})
    if args.base_version and rep.get("versions"):
        for v in rep["versions"]:
            if str(v.get("version_id")) == str(args.base_version) or v.get("path") == args.base_version:
                p = Path(input_dir) / str(v.get("path"))
                if p.exists():
                    locked = dict(locked, locked_base=str(p), version_id=v.get("version_id"),
                                  sha256=gk.sha256_file(p), selection_reason="cli --base-version")
                    break

    # edits overlay
    edits = None
    if args.edits_json:
        data = gk.load_json(args.edits_json, {})
        if isinstance(data, dict) and isinstance(data.get("edits"), list):
            edits = data["edits"]
    if not edits:
        edits = collect_task_edits(task_info, rep.get("images") or [], rep.get("reference_assets") or [], case)

    targets = []
    explicit_bboxes = [gk.parse_bbox(b) for b in args.target_bbox]
    explicit_bboxes = [b for b in explicit_bboxes if b]
    for i, edit in enumerate(edits):
        if i < len(explicit_bboxes):
            edit["bbox"] = explicit_bboxes[i]
        bbox = choose_region(edit, rep.get("base_info"), task_info)
        targets.append({
            "target_id": edit.get("target_id") or f"target-{i+1}",
            "kind": edit.get("kind") or "none",
            "bbox": bbox,
            "src_color": edit.get("src_color"),
            "dst_color": edit.get("dst_color"),
            "asset": edit.get("asset"),
            "description": edit.get("description", ""),
        })

    protect = []
    for key in ("protected_regions", "protect", "protected_bboxes"):
        if isinstance(case, dict):
            for b in case.get(key) or []:
                bb = gk.parse_bbox(b)
                if bb:
                    protect.append(bb)
    for b in task_info.get("protect_bboxes") or []:
        protect.append(b)
    # case-level exclusive target list: everything outside targets is protected
    implicit_protect = bool(locked.get("inherited_edits"))

    prompt_lines = [
        "Local scientific-figure edit.",
        f"Locked base image: {locked.get('locked_base')} (sha256 {locked.get('sha256')}).",
        "Edit ONLY the target regions listed below. Every other pixel must remain bit-identical to the locked base.",
    ]
    for t in targets:
        prompt_lines.append(
            f"- {t['target_id']}: {t['kind']} {t['description']}; bbox={t['bbox']}; "
            f"from={t['src_color']} to={t['dst_color']}.")
    if protect:
        prompt_lines.append(f"Protected regions (hard lock): {protect}.")
    prompt_lines.append("Keep the original resolution, aspect ratio and edge pixels unchanged.")

    plan = {
        "case_id": rep.get("case_id"),
        "locked_base": {
            "path": locked.get("locked_base"),
            "sha256": locked.get("sha256"),
            "version_id": locked.get("version_id"),
            "selection_reason": locked.get("selection_reason"),
        },
        "targets": targets,
        "protect_bboxes": protect,
        "feather": 8,
        "implicit_protect_outside_targets": implicit_protect,
        "inherited_edits": locked.get("inherited_edits") or [],
        "resource_tools": rep.get("resource_tools") or [],
        "prompt": "\n".join(prompt_lines),
        "warnings": [],
    }
    if not locked.get("locked_base"):
        plan["warnings"].append("no base image resolved")
    if all(t["kind"] == "none" for t in targets):
        plan["warnings"].append("no concrete edit op inferred from task.md")
    gk.write_json(args.out, plan)
    Path(args.prompt_out).write_text(plan["prompt"], encoding="utf-8")
    print(json.dumps({"status": "OK", "plan": args.out, "targets": len(targets),
                      "locked_base": plan["locked_base"]["path"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
