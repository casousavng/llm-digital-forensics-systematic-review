#!/usr/bin/env python3
"""Second automated gate of the supplementary OpenAlex branch.

The first gate (scripts/supplementary_search.py) keeps English, DOI-bearing records whose title and full
abstract match both the AI and the DFIR term families (1,079 -> 611). The second gate re-applies the same two
families to the title plus the abstract lead stored in data/supplementary_candidates.csv (first 900
characters), discarding records whose AI or forensic match occurs only deep in the abstract. Every record
that passes is read manually in scripts/build_validation_log.py.

Input:  data/supplementary_candidates.csv
Output: data/supplementary_screening_pool.json
"""

import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from supplementary_search import AI_RX, DF_RX  # noqa: E402

DATA = "data"


def main():
    with open(os.path.join(DATA, "supplementary_candidates.csv"), encoding="utf-8") as f:
        cands = list(csv.DictReader(f))
    pool = []
    for r in cands:
        lead = f"{r['title']} {r['abstract']}".lower()
        if AI_RX.search(lead) and DF_RX.search(lead):
            pool.append(r)
    with open(os.path.join(DATA, "supplementary_screening_pool.json"), "w", encoding="utf-8") as f:
        json.dump(pool, f, ensure_ascii=False, indent=1)
    print(f"first-gate candidates: {len(cands)}; second-gate pool: {len(pool)}")


if __name__ == "__main__":
    main()
