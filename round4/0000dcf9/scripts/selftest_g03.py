"""selftest_g03.py — build synthetic G03 cases and run the full closed loop.

Usage:
  python3 scripts/selftest_g03.py [--work /tmp/g03-selftest]
Exit 0 only if all cases pass their assertions.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent


def make_case(root, name, base_img, extra):
    case_dir = Path(root) / name
    inp = case_dir / "input"
    inp.mkdir(parents=True, exist_ok=True)
    base_img.save(inp / "current.png")
    if extra.get("v1") is not None:
        extra["v1"].save(inp / "v1.png")
    if extra.get("reference") is not None:
        extra["reference"].save(inp / "reference.png")
    (inp / "task.md").write_text(extra["task"], encoding="utf-8")
    (inp / "case.json").write_text(json.dumps(extra["case"], ensure_ascii=False, indent=2), encoding="utf-8")
    if extra.get("versions") is not None:
        (inp / "versions.json").write_text(json.dumps(extra["versions"], ensure_ascii=False, indent=2), encoding="utf-8")
    return case_dir


def run(script, args, case_dir):
    cmd = [sys.executable, str(HERE / script)] + [str(a) for a in args]
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p


def assert_true(cond, msg):
    if not cond:
        raise AssertionError(msg)


def case_a(root):
    img = Image.new("RGB", (800, 600), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([330, 230, 470, 370], fill=(220, 30, 30))
    d.rectangle([620, 420, 780, 580], fill=(30, 150, 60))
    versions = {"versions": [{"version_id": "v1", "path": "current.png", "status": "confirmed"}]}
    case = {"case_id": "G03-A", "output_contract": {"status": "ok", "notes": "1"},
            "selected_version": "v1"}
    task = ("把图中的红色圆形改成蓝色。\n保护区域 [620,420,780,580] 的绿色方块保持原样，不得改变。\n")
    cdir = make_case(root, "A", img, {"case": case, "versions": versions, "task": task})
    inp = cdir / "input"
    r = run("inspect_g03.py", ["--input-dir", inp, "--out", cdir / "inspect.json"], cdir)
    assert_true(r.returncode == 0, "A inspect failed: " + r.stderr)
    rep = json.loads((cdir / "inspect.json").read_text(encoding="utf-8"))
    assert_true(rep["version_lock"]["locked_base"].endswith("current.png"), "A base")
    r = run("plan_g03.py", ["--input-dir", inp, "--inspect-report", cdir / "inspect.json",
                            "--out", cdir / "plan.json", "--prompt-out", cdir / "prompt.txt"], cdir)
    assert_true(r.returncode == 0, "A plan failed: " + r.stderr)
    plan = json.loads((cdir / "plan.json").read_text(encoding="utf-8"))
    assert_true(plan["targets"][0]["kind"] == "recolor", "A kind " + str(plan["targets"]))
    assert_true(plan["protect_bboxes"], "A protect bbox missing")
    r = run("edit_g03.py", ["--edit-plan", cdir / "plan.json", "--out-dir", cdir / "out",
                            "--work", cdir / "work", "--report-out", cdir / "compose.json"], cdir)
    assert_true(r.returncode == 0, "A edit failed: " + r.stderr)
    r = run("verify_g03.py", ["--base", inp / "current.png", "--edited", cdir / "out" / "figure.png",
                              "--edit-plan", cdir / "plan.json",
                              "--comparison-out", cdir / "out" / "before_after.png",
                              "--out", cdir / "verify.json"], cdir)
    ver = json.loads((cdir / "verify.json").read_text(encoding="utf-8"))
    assert_true(ver["status"] == "PASS", "A verify " + json.dumps(ver["problems"]))
    assert_true(ver["checks"]["protected"]["protected_mae"] == 0.0, "A protected drift")
    assert_true((cdir / "out" / "figure.png").exists(), "A figure missing")
    r = run("write_g03.py", ["--case-json", inp / "case.json", "--edit-plan", cdir / "plan.json",
                             "--verify-report", cdir / "verify.json", "--out-dir", cdir / "out",
                             "--compose-report", cdir / "compose.json"], cdir)
    assert_true(r.returncode == 0, "A write failed: " + r.stderr)
    res = json.loads((cdir / "out" / "result.json").read_text(encoding="utf-8"))
    assert_true(res["case_id"] == "G03-A", "A case_id")
    return True


def case_b(root):
    v1 = Image.new("RGB", (800, 600), (255, 255, 255))
    d1 = ImageDraw.Draw(v1)
    d1.ellipse([330, 230, 470, 370], fill=(220, 30, 30))
    d1.rectangle([620, 420, 780, 580], fill=(30, 150, 60))
    v2 = v1.copy()
    d2 = ImageDraw.Draw(v2)
    d2.rectangle([40, 520, 140, 580], fill=(30, 80, 200))  # inherited confirmed edit
    versions = {"versions": [
        {"version_id": "v1", "path": "v1.png", "status": "confirmed"},
        {"version_id": "v2_bad", "path": "v1.png", "status": "rejected"},
        {"version_id": "v2", "path": "current.png", "status": "confirmed", "parent": "v1",
         "edits": "左下角新增蓝色方块"},
    ]}
    case = {"case_id": "G03-B", "output_contract": {"status": "ok"}, "selected_version": "v2"}
    task = ("在 v2 版本上，把红色圆形改成蓝色。\n保护区域 [620,420,780,580] 保持原样。\n")
    cdir = make_case(root, "B", v2, {"case": case, "versions": versions, "task": task, "v1": v1})
    inp = cdir / "input"
    run("inspect_g03.py", ["--input-dir", inp, "--out", cdir / "inspect.json"], cdir)
    rep = json.loads((cdir / "inspect.json").read_text(encoding="utf-8"))
    assert_true(rep["version_lock"]["locked_base"].endswith("current.png"), "B base should be v2")
    assert_true(rep["version_lock"]["inherited_edits"], "B inherited edits missing")
    run("plan_g03.py", ["--input-dir", inp, "--inspect-report", cdir / "inspect.json",
                        "--out", cdir / "plan.json", "--prompt-out", cdir / "prompt.txt"], cdir)
    plan = json.loads((cdir / "plan.json").read_text(encoding="utf-8"))
    assert_true(plan["locked_base"]["sha256"] == rep["version_lock"]["sha256"], "B sha mismatch")
    run("edit_g03.py", ["--edit-plan", cdir / "plan.json", "--out-dir", cdir / "out",
                        "--work", cdir / "work", "--report-out", cdir / "compose.json"], cdir)
    r = run("verify_g03.py", ["--base", inp / "current.png", "--edited", cdir / "out" / "figure.png",
                              "--edit-plan", cdir / "plan.json",
                              "--comparison-out", cdir / "out" / "before_after.png",
                              "--out", cdir / "verify.json"], cdir)
    ver = json.loads((cdir / "verify.json").read_text(encoding="utf-8"))
    assert_true(ver["status"] == "PASS", "B verify " + json.dumps(ver["problems"]))
    assert_true(ver["checks"]["protected"]["protected_mae"] == 0.0, "B inherited edit touched")
    return True


def case_c(root):
    img = Image.new("RGB", (600, 400), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([500, 300, 580, 380], fill=(40, 40, 40))
    ref = Image.new("RGB", (80, 80), (240, 200, 40))
    rd = ImageDraw.Draw(ref)
    rd.ellipse([5, 5, 75, 75], fill=(240, 140, 40))
    versions = {"versions": [{"version_id": "v1", "path": "current.png", "status": "confirmed"}]}
    case = {"case_id": "G03-C", "output_contract": {"status": "ok"}, "selected_version": "v1"}
    task = "用 reference.png 替换右下角的黑色图例块。\n保护区域 [0,0,400,400] 保持原样。\n"
    cdir = make_case(root, "C", img, {"case": case, "versions": versions, "task": task, "reference": ref})
    inp = cdir / "input"
    run("inspect_g03.py", ["--input-dir", inp, "--out", cdir / "inspect.json"], cdir)
    rep = json.loads((cdir / "inspect.json").read_text(encoding="utf-8"))
    assert_true(rep["reference_assets"], "C reference asset not detected")
    run("plan_g03.py", ["--input-dir", inp, "--inspect-report", cdir / "inspect.json",
                        "--out", cdir / "plan.json", "--prompt-out", cdir / "prompt.txt",
                        "--target-bbox", "500,300,580,380"], cdir)
    run("edit_g03.py", ["--edit-plan", cdir / "plan.json", "--out-dir", cdir / "out",
                        "--work", cdir / "work", "--report-out", cdir / "compose.json"], cdir)
    fig = np.asarray(Image.open(cdir / "out" / "figure.png").convert("RGB"))
    assert_true(fig[340, 540].mean() > 100, "C asset not pasted")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=None)
    args = ap.parse_args()
    root = Path(args.work or tempfile.mkdtemp(prefix="g03-selftest-"))
    if root.exists() and args.work:
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)
    ok = []
    for name, fn in (("A", case_a), ("B", case_b), ("C", case_c)):
        try:
            fn(root)
            ok.append(name)
            print(f"[PASS] case {name}")
        except AssertionError as e:
            print(f"[FAIL] case {name}: {e}")
            sys.exit(1)
        except Exception as e:
            print(f"[ERROR] case {name}: {type(e).__name__}: {e}")
            sys.exit(2)
    print(json.dumps({"status": "OK", "cases": ok, "root": str(root)}, ensure_ascii=False))
    if not args.work:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
