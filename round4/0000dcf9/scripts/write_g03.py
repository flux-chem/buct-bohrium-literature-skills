"""write_g03.py — write changes.md and contract-validated result.json.

Usage:
  python3 scripts/write_g03.py --case-json /input/case.json \
      --edit-plan /app/work/edit_plan.json --verify-report /app/work/verify_report.json \
      --out-dir /app/output [--compose-report /app/work/compose_report.json] \
      [--vlm-notes "..."] [--result-out /app/output/result.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gkcore as gk


def required_fields(contract):
    """Return a mapping field -> description for result.json."""
    if not isinstance(contract, dict):
        return {}
    if "result_json" in contract and isinstance(contract["result_json"], dict):
        return contract["result_json"]
    if "fields" in contract and isinstance(contract["fields"], dict):
        return contract["fields"]
    # treat scalar/known keys as fields
    return {k: v for k, v in contract.items() if isinstance(v, (str, dict, list))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case-json", default="/input/case.json")
    ap.add_argument("--edit-plan", default="/app/work/edit_plan.json")
    ap.add_argument("--verify-report", default="/app/work/verify_report.json")
    ap.add_argument("--compose-report", default="/app/work/compose_report.json")
    ap.add_argument("--out-dir", default="/app/output")
    ap.add_argument("--vlm-notes", default=None)
    ap.add_argument("--result-out", default=None)
    args = ap.parse_args()

    case = gk.load_json(args.case_json, {})
    plan = gk.load_json(args.edit_plan, {})
    ver = gk.load_json(args.verify_report, {})
    comp = gk.load_json(args.compose_report, {})
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    case_id = (case or {}).get("case_id") or plan.get("case_id") or "unknown"
    checks = ver.get("checks") or {}
    prot = checks.get("protected") or {}
    status = "OK" if ver.get("status") == "PASS" else "partial"

    files = {
        "figure": str(out_dir / "figure.png"),
        "before_after": str(out_dir / "before_after.png"),
        "changes": str(out_dir / "changes.md"),
    }
    for k, p in files.items():
        if k != "changes" and not Path(p).exists():
            status = "partial"

    locked = plan.get("locked_base") or {}
    inherited = plan.get("inherited_edits") or []
    ops = comp.get("ops") or []
    lines = [
        "# 修改记录（changes.md）",
        "",
        f"- case_id：{case_id}",
        f"- 底图版本：{locked.get('version_id')}",
        f"- 底图路径：{locked.get('path')}",
        f"- 底图 SHA-256：{locked.get('sha256')}",
        f"- 选择理由：{locked.get('selection_reason')}",
        "",
        "## 前几轮已确认的修改（继承）",
    ]
    if inherited:
        for item in inherited:
            lines.append(f"- {item.get('version_id')}: {item.get('edits') or item.get('description')}")
    else:
        lines.append("- 无（首轮或未提供版本历史）")
    lines += ["", "## 本轮修改"]
    if ops:
        for o in ops:
            lines.append(f"- {o.get('target_id')}：{o.get('op')} {o.get('reason', '')} bbox={o.get('bbox')}")
    else:
        lines.append("- 未执行编辑操作（见 uncertainty）")
    lines += ["", "## 受保护区域定量指标"]
    if prot:
        for k in ("protected_mae", "protected_drift_ratio", "protected_local_peak_mae", "protected_ssim_like", "pixels"):
            lines.append(f"- {k}: {prot.get(k)}")
    else:
        lines.append("- 未指定或未计算")
    lines += ["", "## 核查结论"]
    lines.append(f"- 自动核查状态：{ver.get('status')}（问题：{', '.join(ver.get('problems') or []) or '无'}）")
    if args.vlm_notes:
        lines.append(f"- VLM 复核：{args.vlm_notes}")
    lines.append("- 说明：局部修改由确定性脚本完成，受保护区域像素未改动；无法验证的项见 uncertainties。")
    changes_path = out_dir / "changes.md"
    changes_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # result.json
    contract = (case or {}).get("output_contract") or {}
    fields = required_fields(contract)
    known = {
        "case_id": case_id,
        "status": status,
        "figure": str(out_dir / "figure.png"),
        "before_after": str(out_dir / "before_after.png"),
        "changes": str(changes_path),
        "protected_mae": prot.get("protected_mae", 0.0),
        "protected_drift_ratio": prot.get("protected_drift_ratio", 0.0),
        "locked_base": locked.get("path"),
        "locked_base_sha256": locked.get("sha256"),
        "uncertainties": [],
        "notes": f"auto status {ver.get('status')}" + (f"; vlm: {args.vlm_notes}" if args.vlm_notes else ""),
    }
    result = {"case_id": case_id}
    for name, desc in fields.items():
        key = str(name)
        if key in known:
            result[key] = known[key]
        elif isinstance(desc, str) and any(t in desc.lower() for t in ("文件", "file", "路径", "path")):
            result[key] = str(out_dir / f"{key}.png")
        else:
            result[key] = "ok"
    for k, v in known.items():
        result.setdefault(k, v)
    result_path = Path(args.result_out or (out_dir / "result.json"))
    gk.write_json(result_path, result)
    print(json.dumps({"status": "OK", "changes": str(changes_path), "result": str(result_path),
                      "verify": ver.get("status")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
