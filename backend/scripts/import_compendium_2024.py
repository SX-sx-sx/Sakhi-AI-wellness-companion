#!/usr/bin/env python3
"""
Import the 2024 Adult Compendium of Physical Activities PDF into a local JSON dataset.

Why this exists
---------------
- The Compendium provides a large, realistic activity list with MET values.
- We use it to enrich the workout engine with research-backed MET intensity data.
- The extracted JSON is written to backend/data/ and is gitignored by default.

Output format (JSON list)
-------------------------
[
  {
    "major_heading": "Walking",
    "activity_code": "17170",
    "met": 3.0,
    "met_category": "moderate",
    "description": "Walking, 2.5 mph, firm, level surface"
  },
  ...
]
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List, Optional


def _met_category(met: float) -> str:
    if met < 3.0:
        return "light"
    if met <= 6.0:
        return "moderate"
    return "vigorous"


ROW_RE = re.compile(
    r"^(?P<head>.+?)\s+(?P<code>\d{5})\s+(?P<met>\d+(?:\.\d+)?)\s+(?P<desc>.+)$"
)


def parse_pdf(pdf_path: Path) -> List[Dict]:
    try:
        from pypdf import PdfReader  # type: ignore
    except Exception as e:  # pragma: no cover
        raise SystemExit(
            "ERROR: pypdf is not installed. Install it first:\n"
            "  python3 -m pip install -r backend/requirements.txt\n"
            "or:\n"
            "  python3 -m pip install --user pypdf\n"
        ) from e

    reader = PdfReader(str(pdf_path))
    out: List[Dict] = []
    seen = set()

    for page in reader.pages:
        text = page.extract_text() or ""
        for line in text.splitlines():
            line = (line or "").strip()
            if not line:
                continue
            if line.startswith("Major Heading") and "Activity Code" in line:
                continue
            m = ROW_RE.match(line)
            if not m:
                continue
            head = m.group("head").strip()
            code = m.group("code").strip()
            desc = m.group("desc").strip()
            try:
                met = float(m.group("met"))
            except Exception:
                continue

            key = (head, code)
            if key in seen:
                continue
            seen.add(key)

            out.append(
                {
                    "major_heading": head,
                    "activity_code": code,
                    "met": met,
                    "met_category": _met_category(met),
                    "description": desc,
                }
            )

    return out


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Import 2024 Adult Compendium PDF -> backend/data/compendium_2024.json")
    p.add_argument("--pdf", required=True, help="Path to Compendium PDF (e.g. 1_2024-adult-compendium_1_2024.pdf)")
    p.add_argument("--out", required=True, help="Output JSON path (recommended: backend/data/compendium_2024.json)")
    return p.parse_args()


def main() -> int:
    args = _parse_args()
    pdf_path = Path(args.pdf).expanduser().resolve()
    out_path = Path(args.out).expanduser().resolve()

    if not pdf_path.exists():
        raise SystemExit(f"ERROR: PDF not found: {pdf_path}")

    rows = parse_pdf(pdf_path)
    rows.sort(key=lambda r: (str(r.get("major_heading", "")), str(r.get("activity_code", ""))))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    heads = {}
    for r in rows:
        h = r.get("major_heading")
        if h:
            heads[h] = heads.get(h, 0) + 1

    print(f"Imported {len(rows)} rows from {pdf_path.name} -> {out_path}")
    print(f"Major headings: {len(heads)}")
    top = sorted(heads.items(), key=lambda x: x[1], reverse=True)[:12]
    for h, n in top:
        print(f"- {h}: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


