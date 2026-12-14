#!/usr/bin/env python
"""Measure a deck (pptx + rendered pdf + optional result.json).

Used by tests and by the AB record. All numbers are measured, none are
asserted claims: pptx geometry is read from the file, the pdf numbers come
from the actual rendered file, and result.json numbers are read from the
produced result.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from pptx import Presentation
from pptx.util import Emu

try:
    import pymupdf
except ImportError:  # pragma: no cover
    pymupdf = None

EMU_PER_PT = 12700


def page_rect_pt(page):
    return fitz_rect(page)


def fitz_rect(page):
    r = page.rect
    return (r.x0, r.y0, r.x1, r.y1)


def analyse_pdf(pdf_path):
    out = {"pdf": os.path.basename(pdf_path), "pages": 0, "fonts": [], "per_page": []}
    if not pymupdf or not os.path.isfile(pdf_path):
        return out
    doc = pymupdf.open(pdf_path)
    out["pages"] = doc.page_count
    fonts = set()
    for pno in range(doc.page_count):
        page = doc[pno]
        x0, y0, x1, y1 = page.rect.x0, page.rect.y0, page.rect.x1, page.rect.y1
        blocks = [b for b in page.get_text("blocks") if b[4].strip()]
        for f in page.get_fonts():
            fonts.add(f[3])
        overflow = []
        for b in blocks:
            bx0, by0, bx1, by1 = b[:4]
            if bx0 < x0 - 2 or by0 < y0 - 2 or bx1 > x1 + 2 or by1 > y1 + 2:
                overflow.append(round(max(x0 - bx0, y0 - by0, bx1 - x1, by1 - y1), 1))
        overlap = 0
        for i in range(len(blocks)):
            for j in range(i + 1, len(blocks)):
                a, c = blocks[i], blocks[j]
                ax0, ay0, ax1, ay1 = a[:4]
                cx0, cy0, cx1, cy1 = c[:4]
                ix = max(0, min(ax1, cx1) - max(ax0, cx0))
                iy = max(0, min(ay1, cy1) - max(ay0, cy0))
                inter = ix * iy
                if inter <= 0:
                    continue
                amin = (ax1 - ax0) * (ay1 - ay0)
                cmin = (cx1 - cx0) * (cy1 - cy0)
                if inter / max(1e-6, min(amin, cmin)) > 0.12:
                    overlap += 1
        sizes = set()
        try:
            for span in page.get_text("dict")["blocks"]:
                for line in span.get("lines", []):
                    for s in line.get("spans", []):
                        if s.get("size"):
                            sizes.add(round(float(s["size"]), 1))
        except Exception:
            pass
        if blocks:
            bx0 = min(b[0] for b in blocks)
            by0 = min(b[1] for b in blocks)
            bx1 = max(b[2] for b in blocks)
            by1 = max(b[3] for b in blocks)
            margins = {"left": round(bx0 - x0, 1), "top": round(by0 - y0, 1),
                       "right": round(x1 - bx1, 1), "bottom": round(y1 - by1, 1)}
        else:
            margins = {"left": 0, "top": 0, "right": 0, "bottom": 0}
        out["per_page"].append({
            "page": pno + 1,
            "blocks": len(blocks),
            "chars": sum(len(b[4].strip()) for b in blocks),
            "overflow_blocks": len(overflow),
            "overflow_max_pt": max(overflow) if overflow else 0,
            "overlaps": overlap,
            "sizes": sorted(sizes),
            "margins": margins,
        })
    out["fonts"] = sorted(fonts)
    doc.close()
    return out


def analyse_pptx(pptx_path):
    out = {"slides": 0, "shape_out_of_bounds": 0, "fonts": [], "sizes": [],
           "notes_pages": 0, "per_page": []}
    prs = Presentation(pptx_path)
    W, H = prs.slide_width, prs.slide_height
    out["slides"] = len(prs.slides)
    sizes = set()
    fonts = set()
    for idx, slide in enumerate(prs.slides):
        pp = {"page": idx + 1, "shapes": len(slide.shapes), "notes_chars": 0,
              "oob": 0, "text_chars": 0, "fonts": [], "sizes": [],
              "images": 0, "area_ratio": 0.0, "margin_min_pt": 0.0}
        area = 0.0
        margins = []
        for sh in slide.shapes:
            try:
                if sh.left is not None and sh.top is not None and sh.width and sh.height:
                    area += float(sh.width) * float(sh.height)
                    margins.append(min(float(sh.left), float(sh.top),
                                       float(W) - (float(sh.left) + float(sh.width)),
                                       float(H) - (float(sh.top) + float(sh.height))))
                    if sh.left < 0 or sh.top < 0 or sh.left + sh.width > W + 3000 or sh.top + sh.height > H + 3000:
                        pp["oob"] += 1
            except Exception:
                pass
            try:
                if sh.shape_type == 13:  # PICTURE
                    pp["images"] += 1
            except Exception:
                pass
            if not sh.has_text_frame:
                continue
            for para in sh.text_frame.paragraphs:
                for run in para.runs:
                    if not run.text.strip():
                        continue
                    pp["text_chars"] += len(run.text)
                    if run.font.size:
                        sz = int(round(run.font.size.pt, 0))
                        pp["sizes"].append(sz)
                        sizes.add(sz)
                    if run.font.name:
                        fonts.add(run.font.name)
                        pp["fonts"].append(run.font.name)
        pp["sizes"] = sorted(set(pp["sizes"]))
        pp["area_ratio"] = round(area / (float(W) * float(H)), 3) if W and H else 0.0
        pp["margin_min_pt"] = round(min(margins) / EMU_PER_PT, 1) if margins else 0.0
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text if slide.notes_slide.notes_text_frame else ""
            pp["notes_chars"] = len(notes.strip())
            if pp["notes_chars"]:
                out["notes_pages"] += 1
        out["shape_out_of_bounds"] += pp["oob"]
        out["per_page"].append(pp)
    out["fonts"] = sorted(fonts)
    out["sizes"] = sorted(sizes)
    return out


def analyse_result(result_path):
    out = {"present": os.path.isfile(result_path), "status": None, "contract_missing": [],
           "evidence_pages": 0, "uncertainties": 0}
    if not out["present"]:
        return out
    with open(result_path, encoding="utf-8") as fh:
        res = json.load(fh)
    out["status"] = res.get("status")
    contract = res.get("contract") or {}
    required = contract.get("required_fields") or []
    for k in required:
        if k not in res:
            out["contract_missing"].append(k)
    pem = res.get("page_evidence_map") or res.get("slide_evidence_mapping") or []
    if isinstance(pem, list):
        out["evidence_pages"] = sum(1 for item in pem if item)
    unc = res.get("uncertainty") or res.get("uncertainties") or []
    out["uncertainties"] = len(unc) if isinstance(unc, list) else int(bool(unc))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx")
    ap.add_argument("--pdf")
    ap.add_argument("--result")
    ap.add_argument("--json")
    args = ap.parse_args()
    data = {}
    if args.pptx:
        data["pptx"] = analyse_pptx(args.pptx)
    if args.pdf:
        data["pdf"] = analyse_pdf(args.pdf)
    if args.result:
        data["result"] = analyse_result(args.result)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    print(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            fh.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
