# A/B record (executed, not estimated)

Baseline = `tests/baseline_deck.py` (naive paragraphs-on-slides, no evidence, no notes, no checks). Skill = `scripts/sk_entry.py`. Both run on the same input, same machine, same Python, same WPS renderer. Numbers below are read from the produced files by `tests/measure_deck.py`.

## Case A (demo-case-0001)

| metric | baseline | skill |
|---|---|---|
| slides | 2 | 3 |
| text chars | 346 | 793 |
| pages with speaker notes | 0 | 3 |
| evidence anchors (result.json) | 0 | 3 |
| shapes out of slide bounds | 0 | 0 |
| rendered overflow blocks | 0 | 0 |
| rendered text overlaps | 0 | 0 |
| fonts in PDF | LNUHNF+SimSun, ZLXSHE+Calibri | CWLLTB+Arial-BoldMT, VMBCQV+ArialMT, YMVEVT+MicrosoftYaHei, YWSWBG+MicrosoftYaHei-Bold |
| result status | (no result) | answered |

## Case B (demo-case-0002, battery cycling)

| metric | baseline | skill |
|---|---|---|
| slides | 2 | 3 |
| text chars | 711 | 1029 |
| pages with speaker notes | 0 | 3 |
| evidence anchors (result.json) | 0 | 3 |
| shapes out of slide bounds | 0 | 0 |
| rendered overflow blocks | 0 | 0 |
| rendered text overlaps | 0 | 0 |
| fonts in PDF | LNUHNF+SimSun, ZLXSHE+Calibri | CWLLTB+Arial-BoldMT, VMBCQV+ArialMT, YMVEVT+MicrosoftYaHei, YWSWBG+MicrosoftYaHei-Bold |
| result status | (no result) | answered |

## What was not measured locally
- Font substitution by the grading container: this machine renders with WPS; the container uses LibreOffice. The PDF font list above is the WPS result, not the container result.
- The platform's own base-agent run: we do not have access to it. The baseline here is a reproducible naive pass, not the organizer's measured condition.

## Reproduce
```
python tests/run_all.py
```
