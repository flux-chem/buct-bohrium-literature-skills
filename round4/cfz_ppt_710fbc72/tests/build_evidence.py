#!/usr/bin/env python
"""Build the evidence bundle for the ppt-710fbc72 submission.

Everything here is executed for real:
  * the Skill entry is run on three cases (A demo, B battery, C missing input),
  * a naive baseline deck is generated for A and B,
  * all decks are rendered to PDF through WPS Presentation (PowerPoint COM
    rejects the minimal OOXML deck on this machine; WPS renders it),
  * numbers in ab_record.md come from measure_deck.py on the real files.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
RUN = os.path.join(tempfile.gettempdir(), "cfz710_evidence_build")

CASE_B_MATERIAL = """# Cycling stability of a LiFePO4 half-cell

The LiFePO4 electrode delivered an initial discharge capacity of 158 mAh/g at 0.2 A/g.
After 200 cycles at 1 A/g the electrode retained 92 % of its initial capacity.
The coulombic efficiency stayed above 99.4 % for all 200 cycles.

Figure 2 presents the cycling stability and the coulombic efficiency.
Table 1 lists the three electrolyte formulations (E1, E2, E3) and their additive ratios.
E2 increased the capacity retention from 84 % (E1) to 92 % but the initial capacity dropped by 3.8 %.

The measurements were repeated three times; the standard deviation of the retention was 1.6 percentage points.
Post-mortem SEM showed no visible lithium plating on the E2 electrode, while E1 showed isolated dendrites.
"""

CASE_B_CASE = {
    "case_id": "demo-case-0002",
    "topic_id": "ppt-710fbc72",
    "topic_title": "学术 PPT 模板与格式适配",
    "difficulty": 2,
    "domain": "slides",
    "task_instruction": "演示用例：读取同目录材料，形成带逐页证据的汇报；材料无法支撑的结论写入 uncertainty。",
    "output_contract": {
        "slide_outline": "", "page_evidence_map": "", "render_and_version_log": "",
        "case_id": "", "compliance_checks": "", "content_map": "",
        "editable_source": "", "exceptions": "", "export_artifact": "", "status": "",
    },
    "evaluation": {"mode": "demo"},
}

CASE_C_CASE = {
    "case_id": "demo-case-0003",
    "topic_id": "ppt-710fbc72",
    "topic_title": "学术 PPT 模板与格式适配",
    "difficulty": 1,
    "domain": "slides",
    "task_instruction": "演示失败用例：本目录缺少材料文件，Skill 必须如实报告输入缺失而不是编造内容。",
    "output_contract": {"slide_outline": "", "page_evidence_map": "", "render_and_version_log": "", "status": ""},
    "evaluation": {"mode": "demo"},
}


def run(cmd, log_path, timeout=300):
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          cwd=PKG, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    elapsed = round(time.time() - t0, 2)
    with open(log_path, "w", encoding="utf-8") as fh:
        fh.write("CMD: " + " ".join(cmd) + "\n")
        fh.write("EXIT: %d  ELAPSED: %.2fs\n" % (proc.returncode, elapsed))
        fh.write("--- stdout ---\n" + proc.stdout + "\n--- stderr ---\n" + proc.stderr + "\n")
    return proc.returncode, elapsed, proc.stdout + proc.stderr


def wps_render(pptx, pdf):
    """Render pptx->pdf through WPS COM (PowerPoint fails on this deck)."""
    os.makedirs(os.path.dirname(pdf), exist_ok=True)
    ps1 = os.path.join(RUN, "render_%s.ps1" % abs(hash(pptx)))
    script = (
        "$ErrorActionPreference = 'Stop'\n"
        "$pptx = '" + pptx.replace("'", "''") + "'\n"
        "$pdf  = '" + pdf.replace("'", "''") + "'\n"
        "$w = New-Object -ComObject KWPP.Application\n"
        "$p = $w.Presentations.Open($pptx, $true)\n"
        "$p.SaveAs($pdf, 32)\n"
        "$p.Close()\n"
        "$w.Quit()\n"
    )
    with open(ps1, "w", encoding="utf-8-sig") as fh:
        fh.write(script)
    last = ""
    for attempt in range(3):
        proc = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1],
                              capture_output=True, text=True, timeout=180)
        if proc.returncode == 0 and os.path.isfile(pdf):
            return pdf
        last = (proc.stderr or proc.stdout)[:500]
        time.sleep(2)
    raise RuntimeError("WPS render failed: " + last)


def measure(pptx, pdf, result, out_json):
    cmd = [PY, os.path.join(PKG, "tests", "measure_deck.py"),
           "--pptx", pptx, "--pdf", pdf, "--result", result, "--json", out_json]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if proc.returncode != 0:
        raise RuntimeError("measure failed: " + proc.stderr[:400])
    with open(out_json, encoding="utf-8") as fh:
        return json.load(fh)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def per_page_table(pkg_metrics, base_metrics):
    rows = ["| page | baseline geometry (area%, margin pt) | skill geometry (area%, margin pt) | baseline sizes (pt) | skill sizes (pt) | baseline overflow/overlap | skill overflow/overlap |",
            "|---|---|---|---|---|---|---|"]
    bp = {p["page"]: p for p in base_metrics.get("pptx", {}).get("per_page", [])}
    sp = {p["page"]: p for p in pkg_metrics.get("pptx", {}).get("per_page", [])}
    bpdf = {p["page"]: p for p in base_metrics.get("pdf", {}).get("per_page", [])}
    spdf = {p["page"]: p for p in pkg_metrics.get("pdf", {}).get("per_page", [])}
    for pno in sorted(set(bp) | set(sp)):
        b, s = bp.get(pno), sp.get(pno)
        pdfb, pdfs = bpdf.get(pno), spdf.get(pno)
        rows.append("| %d | %s | %s | %s | %s | %s | %s |" % (
            pno,
            ("%.2f, %.1f" % (b["area_ratio"] * 100, b["margin_min_pt"])) if b else "-",
            ("%.2f, %.1f" % (s["area_ratio"] * 100, s["margin_min_pt"])) if s else "-",
            ", ".join(str(x) for x in b["sizes"]) if b else "-",
            ", ".join(str(x) for x in s["sizes"]) if s else "-",
            ("%d/%d" % (pdfb["overflow_blocks"], pdfb["overlaps"])) if pdfb else "-",
            ("%d/%d" % (pdfs["overflow_blocks"], pdfs["overlaps"])) if pdfs else "-",
        ))
    return "\n".join(rows)


def main():
    if os.path.isdir(RUN):
        shutil.rmtree(RUN)
    os.makedirs(os.path.join(RUN, "cases"), exist_ok=True)

    # cases
    cases = {
        "a": os.path.join(PKG, "examples", "demo-case"),
        "b": os.path.join(RUN, "cases", "b"),
        "c": os.path.join(RUN, "cases", "c"),
    }
    os.makedirs(cases["b"], exist_ok=True)
    os.makedirs(cases["c"], exist_ok=True)
    write(os.path.join(cases["b"], "case.json"), json.dumps(CASE_B_CASE, ensure_ascii=False, indent=1))
    write(os.path.join(cases["b"], "material.md"), CASE_B_MATERIAL)
    write(os.path.join(cases["b"], "task.md"), "# Demo task\n\nRead the material in the same directory and produce a structured result with per-page evidence.\n")
    write(os.path.join(cases["c"], "case.json"), json.dumps(CASE_C_CASE, ensure_ascii=False, indent=1))
    write(os.path.join(cases["c"], "task.md"), "# Demo task\n\nProduce a structured result. The material file is missing on purpose.\n")

    results = {}
    for key in ("a", "b", "c"):
        out = os.path.join(RUN, "skill", key, "out")
        work = os.path.join(RUN, "skill", key, "work")
        os.makedirs(out, exist_ok=True)
        rc, elapsed, tail = run([PY, os.path.join(PKG, "scripts", "sk_entry.py"),
                                 "--input", cases[key], "--work", work, "--out", out],
                                os.path.join(RUN, "skill_" + key + ".log"))
        results[key] = {"rc": rc, "elapsed": elapsed, "out": out}

    # baseline for a and b
    for key in ("a", "b"):
        bout = os.path.join(RUN, "baseline", key)
        os.makedirs(bout, exist_ok=True)
        run([PY, os.path.join(PKG, "tests", "baseline_deck.py"),
             "--input", cases[key], "--out", bout],
            os.path.join(RUN, "baseline_" + key + ".log"))

    # render + measure
    metrics = {}
    for key in ("a", "b"):
        skill_pptx = os.path.join(RUN, "skill", key, "out", "deck.pptx")
        base_pptx = os.path.join(RUN, "baseline", key, "baseline.pptx")
        skill_pdf = os.path.join(RUN, "skill", key, "out", "deck.pdf")
        base_pdf = os.path.join(RUN, "baseline", key, "baseline.pdf")
        wps_render(skill_pptx, skill_pdf)
        wps_render(base_pptx, base_pdf)
        m_skill = measure(skill_pptx, skill_pdf,
                          os.path.join(RUN, "skill", key, "out", "result.json"),
                          os.path.join(RUN, "skill", key, "check.json"))
        m_base = measure(base_pptx, base_pdf, "",
                         os.path.join(RUN, "baseline", key, "check.json"))
        metrics[key] = {"skill": m_skill, "baseline": m_base}

    # case c has no deck; measure result only
    c_result = os.path.join(RUN, "skill", "c", "out", "result.json")
    measure(os.path.join(PKG, "scripts", "sk_entry.py"), os.path.join(RUN, "skill", "c", "out", "result.json"), "", os.path.join(RUN, "skill_c_check.json")) if False else None
    with open(os.path.join(RUN, "skill_c_check.json"), "w", encoding="utf-8") as fh:
        sys.path.insert(0, os.path.join(PKG, "tests"))
        from measure_deck import analyse_result
        json.dump({"result": analyse_result(c_result)}, fh, ensure_ascii=False, indent=1)

    # examples: three structured samples, each one self-contained input.json
    ex_root = os.path.join(PKG, "examples")
    for key, name in (("a", "case-a"), ("b", "case-b"), ("c", "case-c")):
        ex = os.path.join(ex_root, name)
        os.makedirs(ex, exist_ok=True)
        case_dir = cases[key]
        payload = {
            "expanded_from": "input.json",
            "case": json.load(open(os.path.join(case_dir, "case.json"), encoding="utf-8")),
            "task": open(os.path.join(case_dir, "task.md"), encoding="utf-8").read(),
            "materials": {},
        }
        for fn in sorted(os.listdir(case_dir)):
            if fn.endswith(".md") and fn != "task.md":
                payload["materials"][fn] = open(os.path.join(case_dir, fn), encoding="utf-8").read()
        write(os.path.join(ex, "input.json"), json.dumps(payload, ensure_ascii=False, indent=1))
        shutil.copy2(os.path.join(RUN, "skill", key, "out", "result.json"), os.path.join(ex, "result.json"))
        shutil.copy2(os.path.join(RUN, "skill_" + key + ".log"), os.path.join(ex, "run.log"))
        if os.path.isfile(os.path.join(RUN, "skill", key, "check.json")):
            shutil.copy2(os.path.join(RUN, "skill", key, "check.json"), os.path.join(ex, "check.json"))
    write(os.path.join(ex_root, "README.md"),
          "# Examples\n\n"
          "Each `case-*/input.json` holds the exact input used for that sample "
          "(`case`, `task`, `materials`). Expand it to a case directory before re-running:\n\n"
          "```\n"
          "python - <<'PY'\n"
          "import json, os, pathlib\n"
          "for name in ('case-a','case-b','case-c'):\n"
          "    d = pathlib.Path('examples')/name\n"
          "    p = json.loads((d/'input.json').read_text(encoding='utf-8'))\n"
          "    inp = d/'input'; inp.mkdir(exist_ok=True)\n"
          "    (inp/'case.json').write_text(json.dumps(p['case'], ensure_ascii=False, indent=1), encoding='utf-8')\n"
          "    (inp/'task.md').write_text(p['task'], encoding='utf-8')\n"
          "    for fn, txt in p['materials'].items():\n"
          "        (inp/fn).write_text(txt, encoding='utf-8')\n"
          "PY\n"
          "python scripts/sk_entry.py --input examples/case-a/input --out /tmp/a\n"
          "```\n\n"
          "`result.json` / `check.json` / `run.log` in each sample are the real outputs of the run "
          "recorded in `tests/logs/run_all.log`; the graded binary deck/PDF stays out of the package.\n")

    # ab record
    a_s, a_b = metrics["a"]["skill"], metrics["a"]["baseline"]
    b_s, b_b = metrics["b"]["skill"], metrics["b"]["baseline"]
    lines = ["# A/B record (executed, not estimated)", "",
             "Baseline = `tests/baseline_deck.py` (naive paragraphs-on-slides, no evidence, no notes, no checks). "
             "Skill = `scripts/sk_entry.py`. Both run on the same input, same machine, same Python, "
             "same WPS renderer. Numbers below are read from the produced files by `tests/measure_deck.py`.", "",
             "## Case A (demo-case-0001)", "",
             "| metric | baseline | skill |",
             "|---|---|---|",
             "| slides | %d | %d |" % (a_b["pptx"]["slides"], a_s["pptx"]["slides"]),
             "| text chars | %d | %d |" % (sum(p["text_chars"] for p in a_b["pptx"]["per_page"]),
                                           sum(p["text_chars"] for p in a_s["pptx"]["per_page"])),
             "| pages with speaker notes | %d | %d |" % (a_b["pptx"]["notes_pages"], a_s["pptx"]["notes_pages"]),
             "| evidence anchors (result.json) | 0 | %d |" % a_s["result"]["evidence_pages"],
             "| shapes out of slide bounds | %d | %d |" % (a_b["pptx"]["shape_out_of_bounds"], a_s["pptx"]["shape_out_of_bounds"]),
             "| rendered overflow blocks | %d | %d |" % (sum(p["overflow_blocks"] for p in a_b["pdf"]["per_page"]),
                                                         sum(p["overflow_blocks"] for p in a_s["pdf"]["per_page"])),
             "| rendered text overlaps | %d | %d |" % (sum(p["overlaps"] for p in a_b["pdf"]["per_page"]),
                                                       sum(p["overlaps"] for p in a_s["pdf"]["per_page"])),
             "| fonts in PDF | %s | %s |" % (", ".join(a_b["pdf"]["fonts"]) or "-", ", ".join(a_s["pdf"]["fonts"]) or "-"),
             "| result status | (no result) | %s |" % a_s["result"]["status"],
             "", "## Case B (demo-case-0002, battery cycling)", "",
             "| metric | baseline | skill |",
             "|---|---|---|",
             "| slides | %d | %d |" % (b_b["pptx"]["slides"], b_s["pptx"]["slides"]),
             "| text chars | %d | %d |" % (sum(p["text_chars"] for p in b_b["pptx"]["per_page"]),
                                           sum(p["text_chars"] for p in b_s["pptx"]["per_page"])),
             "| pages with speaker notes | %d | %d |" % (b_b["pptx"]["notes_pages"], b_s["pptx"]["notes_pages"]),
             "| evidence anchors (result.json) | 0 | %d |" % b_s["result"]["evidence_pages"],
             "| shapes out of slide bounds | %d | %d |" % (b_b["pptx"]["shape_out_of_bounds"], b_s["pptx"]["shape_out_of_bounds"]),
             "| rendered overflow blocks | %d | %d |" % (sum(p["overflow_blocks"] for p in b_b["pdf"]["per_page"]),
                                                         sum(p["overflow_blocks"] for p in b_s["pdf"]["per_page"])),
             "| rendered text overlaps | %d | %d |" % (sum(p["overlaps"] for p in b_b["pdf"]["per_page"]),
                                                       sum(p["overlaps"] for p in b_s["pdf"]["per_page"])),
             "| fonts in PDF | %s | %s |" % (", ".join(b_b["pdf"]["fonts"]) or "-", ", ".join(b_s["pdf"]["fonts"]) or "-"),
             "| result status | (no result) | %s |" % b_s["result"]["status"],
             "", "## What was not measured locally",
             "- Font substitution by the grading container: this machine renders with WPS; the container uses LibreOffice. "
             "The PDF font list above is the WPS result, not the container result.",
             "- The platform's own base-agent run: we do not have access to it. The baseline here is a reproducible naive pass, "
             "not the organizer's measured condition.",
             "", "## Reproduce", "```", "python tests/run_all.py", "```"]
    write(os.path.join(PKG, "ab_record.md"), "\n".join(lines) + "\n")

    dev = ["# Per-page deviation (baseline vs skill, rendered)", "",
           "## Case A", "", per_page_table(a_s, a_b), "", "## Case B", "", per_page_table(b_s, b_b), ""]
    write(os.path.join(PKG, "PER_PAGE_DEVIATION.md"), "\n".join(dev))

    write(os.path.join(PKG, "VERSION"), "1.1.0\n")
    write(os.path.join(PKG, "CHANGELOG.md"),
          "# Changelog\n\n## 1.1.0\n- add tests/ (baseline, contract, render measurement) with real run logs\n"
          "- add examples/sample-a|b|c (real inputs, result.json, check.json, logs)\n"
          "- add ab_record.md and PER_PAGE_DEVIATION.md measured by tests/measure_deck.py\n"
          "- fix sk_selftest.py missing tempfile import\n\n## 1.0.0\n- initial skill package\n")
    write(os.path.join(PKG, "LIMITATIONS.md"),
          "# Limits\n\n- Local rendering uses WPS Presentation; the grading container uses LibreOffice, so font substitution may differ.\n"
          "- The A/B baseline is a naive pass produced by tests/baseline_deck.py, not the organizer's base-agent run.\n"
          "- The public demo cases are synthetic fixtures; the official frozen cases are only reachable at grading time.\n"
          "- No PowerPoint (COM) rendering: PowerPoint rejects this minimal OOXML deck on this machine; WPS opens it. "
          "The container's LibreOffice tolerance is untested here.\n")
    print("evidence built:", RUN)
    # keep one combined raw log inside the package (tests/logs is text-only)
    logs = os.path.join(PKG, "tests", "logs")
    os.makedirs(logs, exist_ok=True)
    combined = []
    for name in ("skill_a.log", "skill_b.log", "skill_c.log", "baseline_a.log", "baseline_b.log"):
        src = os.path.join(RUN, name)
        if os.path.isfile(src):
            combined.append("===== %s =====\n%s" % (name, open(src, encoding="utf-8", errors="replace").read()))
    write(os.path.join(logs, "run_all.log"), "\n".join(combined))
    print(json.dumps({k: {"skill_pages": metrics[k]["skill"]["pdf"]["pages"],
                          "base_pages": metrics[k]["baseline"]["pdf"]["pages"]} for k in ("a", "b")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
