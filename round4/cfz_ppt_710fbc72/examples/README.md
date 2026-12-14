# Examples

Each `case-*/input.json` holds the exact input used for that sample (`case`, `task`, `materials`). Expand it to a case directory before re-running:

```
python - <<'PY'
import json, os, pathlib
for name in ('case-a','case-b','case-c'):
    d = pathlib.Path('examples')/name
    p = json.loads((d/'input.json').read_text(encoding='utf-8'))
    inp = d/'input'; inp.mkdir(exist_ok=True)
    (inp/'case.json').write_text(json.dumps(p['case'], ensure_ascii=False, indent=1), encoding='utf-8')
    (inp/'task.md').write_text(p['task'], encoding='utf-8')
    for fn, txt in p['materials'].items():
        (inp/fn).write_text(txt, encoding='utf-8')
PY
python scripts/sk_entry.py --input examples/case-a/input --out /tmp/a
```

`result.json` / `check.json` / `run.log` in each sample are the real outputs of the run recorded in `tests/logs/run_all.log`; the graded binary deck/PDF stays out of the package.
