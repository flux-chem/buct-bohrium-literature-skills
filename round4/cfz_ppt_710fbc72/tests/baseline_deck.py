#!/usr/bin/env python
"""Naive baseline generator used only by the test/AB harness.

It emulates the "paste paragraphs onto slides" pass: a title page and one
bullet page per paragraph group, with no evidence anchors, no speaker notes,
no figure registry and no structural self-check. Everything is measured by
the same scripts used for the Skill output.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

from pptx import Presentation
from pptx.util import Inches, Pt


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def paragraphs(path):
    text = read_text(path)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    out = []
    for b in blocks:
        if b.startswith("#"):
            continue
        out.append(b)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    candidates = []
    for name in ("material.md", "material.txt", "paper.md"):
        p = os.path.join(args.input, name)
        if os.path.isfile(p):
            candidates.append(p)
    if not candidates:
        raise SystemExit("no material file in input")
    paras = paragraphs(candidates[0])

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    title = prs.slides.add_slide(blank)
    box = title.shapes.add_textbox(Inches(0.8), Inches(2.4), Inches(11.7), Inches(1.4))
    tf = box.text_frame
    tf.text = "研究汇报"
    tf.paragraphs[0].runs[0].font.size = Pt(34)

    chunk = 3
    for i in range(0, len(paras), chunk):
        group = paras[i:i + chunk]
        s = prs.slides.add_slide(blank)
        b = s.shapes.add_textbox(Inches(0.8), Inches(0.8), Inches(11.7), Inches(5.8))
        frame = b.text_frame
        frame.word_wrap = True
        for j, para in enumerate(group):
            p = frame.paragraphs[0] if j == 0 else frame.add_paragraph()
            run = p.add_run()
            run.text = re.sub(r"\s+", " ", para)[:400]
            run.font.size = Pt(18)

    out = os.path.join(args.out, "baseline.pptx")
    prs.save(out)
    with open(os.path.join(args.out, "baseline_meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"slides": len(prs.slides), "paragraphs": len(paras)}, fh, ensure_ascii=False)
    print("baseline ->", out)


if __name__ == "__main__":
    sys.exit(main())
