"""inspect_g03.py — read every input, lock the base version, and report.

Usage:
  python3 scripts/inspect_g03.py --input-dir /input --out /app/work/inspect_report.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gkcore as gk


def read_text(path):
    p = Path(path)
    if not p.exists():
        return ""
    try:
        return p.read_text(encoding="utf-8-sig", errors="replace")
    except Exception:
        return ""


def classify_inputs(input_dir):
    files = []
    for p in sorted(Path(input_dir).rglob("*")):
        if p.is_file():
            files.append(p)
    images = [p for p in files if gk.is_image(p)]
    return [str(p) for p in files], [str(p) for p in images]


def parse_versions(versions):
    """Return list of dicts: version_id, path, status, parent, edits, description."""
    entries = []
    if not versions:
        return entries
    if isinstance(versions, list):
        raw_list = versions
    elif isinstance(versions, dict):
        raw_list = None
        for key in ("versions", "history", "rounds", "chain", "items"):
            if isinstance(versions.get(key), list):
                raw_list = versions[key]
                break
        if raw_list is None:
            raw_list = [versions]
    else:
        return entries
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        vid = item.get("version_id") or item.get("id") or item.get("name") or item.get("version")
        path = item.get("path") or item.get("file") or item.get("image") or item.get("image_path") or item.get("filename")
        status = str(item.get("status") or item.get("state") or "unknown").lower()
        parent = item.get("parent") or item.get("parent_version") or item.get("parent_id")
        edits = item.get("edits") or item.get("changes") or item.get("confirmed_edits") or item.get("inherited_edits")
        desc = item.get("description") or item.get("note") or item.get("summary") or ""
        entries.append({"version_id": vid, "path": path, "status": status, "parent": parent,
                        "edits": edits, "description": desc, "raw": item})
    return entries


def is_reference_asset(p, task_text):
    name = Path(p).name.lower()
    if any(k in name for k in ("reference", "ref_", "替换", "素材", "legend_asset")):
        return True
    return False


def resolve_image(input_dir, rel_or_name, images):
    if not rel_or_name:
        return None
    cand = Path(input_dir) / rel_or_name
    if cand.exists():
        return str(cand)
    for im in images:
        if Path(im).name == Path(rel_or_name).name:
            return im
    return None


def pick_base(versions, case, task_info, input_dir, images, task_text):
    """Return (path, version_id, source, inherited_edits)."""
    # 1) explicit pointers
    ptr_fields = ("selected_version", "base_version", "target_base", "active_version",
                  "base_image", "current_version", "source_version")
    pointers = {}
    if isinstance(case, dict):
        for f in ptr_fields:
            if f in case and case[f]:
                pointers[f] = case[f]
    explicit = None
    for e in versions:
        for f in ptr_fields:
            if pointers.get(f) in (e.get("version_id"), e.get("path")):
                explicit = e
                break
        if explicit:
            break
    # 2) task.md explicitly names a version
    if explicit is None and task_info.get("versions"):
        wanted = set(task_info["versions"])
        for e in versions:
            if str(e.get("version_id")) in wanted or str(e.get("path")) in wanted:
                explicit = e
                break
    # 3) last confirmed version (list is expected in chronological order)
    if explicit is None:
        confirmed = [e for e in versions if e.get("status") in ("confirmed", "approved", "active", "current")]
        if confirmed:
            explicit = confirmed[-1]
    # 4) file-level fallback
    path = None
    version_id = None
    source = "fallback"
    if explicit:
        path = resolve_image(input_dir, explicit.get("path"), images)
        version_id = explicit.get("version_id")
        source = "versions.json"
    if not path:
        for name in ("current.png", "current.tif", "current.tiff", "base.png", "base.tif", "source.png"):
            p = resolve_image(input_dir, name, images)
            if p and not is_reference_asset(p, task_text):
                path = p
                version_id = name
                source = "filename"
                break
    if not path:
        for im in images:
            if not is_reference_asset(im, task_text):
                path = im
                version_id = Path(im).stem
                source = "first-image"
                break
    inherited = []
    if explicit:
        by_id = {str(e.get("version_id")): e for e in versions}
        cur = explicit
        seen = set()
        while cur and str(cur.get("version_id")) not in seen:
            seen.add(str(cur.get("version_id")))
            if cur.get("edits"):
                inherited.append({"version_id": cur.get("version_id"), "edits": cur.get("edits")})
            elif cur.get("description"):
                inherited.append({"version_id": cur.get("version_id"), "description": cur.get("description")})
            parent = by_id.get(str(cur.get("parent")))
            cur = parent if parent and parent.get("status") in ("confirmed", "approved", "active", "current") else None
    return path, version_id, source, inherited


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--out", default="/app/work/inspect_report.json")
    args = ap.parse_args()

    input_dir = Path(args.input_dir)
    case_path = input_dir / "case.json"
    task_path = input_dir / "task.md"
    versions_path = input_dir / "versions.json"
    scope_path = input_dir / "capability_scope.json"

    case = gk.load_json(case_path, {})
    versions = gk.load_json(versions_path, None)
    scope = gk.load_json(scope_path, {})
    task_text = read_text(task_path)
    task_info = gk.parse_task_text(task_text)

    all_files, images = classify_inputs(input_dir)
    entries = parse_versions(versions)
    base_path, base_version, base_source, inherited = pick_base(entries, case, task_info, input_dir, images, task_text)

    resources = {}
    for cand in (input_dir.parent / "environment" / "resources.yaml", input_dir / "resources.yaml",
                 Path("/app/environment/resources.yaml"), Path("environment/resources.yaml")):
        if cand.exists():
            resources = gk.load_simple_yaml(cand)
            resources["__source__"] = str(cand)
            break

    base_info = gk.image_info(base_path) if base_path else None
    base_sha = gk.sha256_file(base_path) if base_path else None

    # resource tools: flatten keys that look like image/edit/vlm tools
    tools = []
    def walk(node, prefix=""):
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, (dict, list)):
                    walk(v, f"{prefix}.{k}" if prefix else k)
                elif isinstance(v, str) and any(t in (k + " " + v).lower() for t in ("image", "edit", "vlm", "vision")):
                    tools.append({"key": f"{prefix}.{k}" if prefix else k, "value": v})
    walk(resources)

    report = {
        "case_id": (case or {}).get("case_id"),
        "input_files": all_files,
        "images": images,
        "task_md": task_text[:4000],
        "task_info": task_info,
        "versions": [{k: v for k, v in e.items() if k != "raw"} for e in entries],
        "version_lock": {
            "locked_base": base_path,
            "version_id": base_version,
            "sha256": base_sha,
            "selection_reason": base_source,
            "inherited_edits": inherited,
            "candidates": [e.get("path") for e in entries if e.get("path")],
        },
        "base_info": base_info,
        "reference_assets": [p for p in images if is_reference_asset(p, task_text)],
        "capability_scope": scope,
        "resources": resources,
        "resource_tools": tools,
    }
    gk.write_json(args.out, report)
    print(json.dumps({"status": "OK", "base": base_path, "sha256": base_sha,
                      "version": base_version, "images": len(images),
                      "report": args.out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
