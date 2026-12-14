#!/usr/bin/env python
"""Reproduce the whole evidence bundle end to end.

Runs the skill on three fixed cases, renders the decks through WPS (the same
renderer used for the numbers in ab_record.md), measures everything with
tests/measure_deck.py, and rewrites ab_record.md, PER_PAGE_DEVIATION.md and
examples/sample-a|b|c. Exit code 0 means the bundle is reproducible on this
machine; any non-zero exit is a real failure.

Usage:  python tests/run_all.py
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)


def main():
    cmd = [sys.executable, os.path.join(HERE, "build_evidence.py")]
    proc = subprocess.run(cmd, cwd=PKG, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    # keep the submission tree free of __pycache__ (50-file limit)
    for base, dirs, _files in os.walk(PKG):
        for d in list(dirs):
            if d == "__pycache__":
                shutil.rmtree(os.path.join(base, d), ignore_errors=True)
                dirs.remove(d)
    if proc.returncode != 0:
        print("evidence build failed with exit", proc.returncode)
        return proc.returncode
    print("evidence build ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
