#!/usr/bin/env python3
"""
supplementary_search.py
Supplementary OpenAlex search closing the vocabulary gap between IC1 (which
admits transformer language models, agentic and RAG systems) and the original
LLM/ChatGPT/GenAI-only query vocabulary. Also re-types every screened
"book chapter" record via OpenAlex to detect Springer/IFIP conference papers
mislabelled as chapters.

Outputs:
- data/supplementary_openalex_raw.json   (all novel hits, deduplicated)
- data/supplementary_candidates.csv      (novel hits passing the AI x DFIR lexical gate)
- data/booktype_recheck.csv              (book-chapter records re-typed by OpenAlex)
"""

import csv
import json
import re
import sys
import time
from datetime import date, timedelta
import urllib.parse
import urllib.request
import urllib.error
import os

sys.path.insert(0, os.path.dirname(__file__))
from integrate_scopus_wos import norm_doi, norm_title  # noqa: E402

DATA_DIR = "data"
MAILTO = "casousa@ispgaya.pt"
UA = {"User-Agent": f"DFIR-SystematicReview/4.0 (mailto:{MAILTO})"}

FORENSIC_AXIS = ('("digital forensics" OR "computer forensics" OR "cyber forensics" OR "memory forensics" '
                 'OR "incident response" OR "forensic investigation" OR "forensic analysis" OR "digital evidence" '
                 'OR "chain of custody" OR "forensic triage" OR "mobile forensics" OR "network forensics" '
                 'OR "cloud forensics" OR "malware analysis" OR "attack investigation")')
GAP_AXES = [
    '("transformer" OR "BERT" OR "RoBERTa" OR "language model" OR "small language model")',
    '("AI agent" OR "AI agents" OR "agentic" OR "multi-agent" OR "LLM agent")',
    '("retrieval-augmented" OR "RAG" OR "GPT-4" OR "GPT" OR "chatbot" OR "vision-language" OR "Llama")',
]

AI_RX = re.compile(r"language model|\bllms?\b|chatgpt|\bgpt|generative|genai|chatbot|\brag\b|retrieval-augmented|"
                   r"transformer|\bbert|roberta|foundation model|prompt|copilot|llama|agentic|ai agent|vision-language")
DF_RX = re.compile(r"forensic|incident response|dfir|digital evidence|chain of custody|attack investigation|"
                   r"malware analysis|triage|timeline")


def get(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{e.code} {url}\n{e.read().decode()[:400]}") from None


def recon(inv):
    if not inv:
        return ""
    pos = {}
    for w, ps in inv.items():
        for p in ps:
            pos[p] = w
    return " ".join(pos[i] for i in sorted(pos))


def harvest(query, start=date(2021, 1, 1), end=date(2026, 12, 7)):
    """Single-page requests only (cursor paging needs an API key): split the
    publication-date window recursively until each window has <= 200 hits."""
    flt = (f"title_and_abstract.search:{query},from_publication_date:{start.isoformat()},"
           f"to_publication_date:{end.isoformat()},type:article|review")
    url = "https://api.openalex.org/works?filter=" + urllib.parse.quote(flt) + "&per-page=200"
    for attempt in range(6):
        try:
            d = get(url)
            break
        except Exception:
            time.sleep(3 * (attempt + 1))
    else:
        raise RuntimeError(f"OpenAlex failed for window {start}..{end}")
    time.sleep(1)
    if d["meta"]["count"] <= 200:
        return d["results"]
    mid = start + (end - start) / 2
    return harvest(query, start, mid) + harvest(query, mid + timedelta(days=1), end)


def main():
    with open(os.path.join(DATA_DIR, "screening_log_1179.csv"), encoding="utf-8") as f:
        log = list(csv.DictReader(f))
    seen_d = {r["doi"] for r in log if r["doi"]}
    seen_t = {norm_title(r["title"]) for r in log}

    hits = {}
    per_query = {}
    for gap in GAP_AXES:
        q = f"{FORENSIC_AXIS} AND {gap}"
        res = harvest(q)
        per_query[gap] = len(res)
        for w in res:
            key = norm_doi(w.get("doi")) or norm_title(w.get("title"))
            hits.setdefault(key, w)
    novel = [w for k, w in hits.items()
             if norm_doi(w.get("doi")) not in seen_d and norm_title(w.get("title")) not in seen_t]

    with open(os.path.join(DATA_DIR, "supplementary_openalex_raw.json"), "w", encoding="utf-8") as f:
        json.dump(novel, f, ensure_ascii=False)

    cands = []
    for w in novel:
        abs_ = recon(w.get("abstract_inverted_index"))
        txt = f"{w.get('title') or ''} {abs_}".lower()
        lang = (w.get("language") or "en")
        if lang != "en" or not norm_doi(w.get("doi")):
            continue
        if AI_RX.search(txt) and DF_RX.search(txt):
            src = ((w.get("primary_location") or {}).get("source") or {})
            cands.append({"doi": norm_doi(w["doi"]), "year": w.get("publication_year"),
                          "type": w.get("type"), "type_crossref": w.get("type_crossref"),
                          "venue": src.get("display_name") or "", "title": " ".join((w.get("title") or "").split()),
                          "abstract": abs_[:900]})
    with open(os.path.join(DATA_DIR, "supplementary_candidates.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(cands[0].keys()) if cands else ["doi"])
        wr.writeheader()
        wr.writerows(cands)

    # Re-type every chapter-labelled record that passed the AI x DFIR gate
    chap = [r for r in log if "chapter" in r["doc_type"].lower() and r["doi"]
            and AI_RX.search(r["title"].lower()) and DF_RX.search(r["title"].lower())]
    retyped = []
    for i in range(0, len(chap), 40):
        batch = chap[i:i + 40]
        flt = "|".join("https://doi.org/" + r["doi"] for r in batch)
        d = get("https://api.openalex.org/works?filter=" + urllib.parse.quote("doi:" + flt) +
                f"&per-page=50")
        by = {norm_doi(w["doi"]): w for w in d["results"]}
        for r in batch:
            w = by.get(r["doi"], {})
            src = ((w.get("primary_location") or {}).get("source") or {})
            retyped.append({"record_id": r["record_id"], "doi": r["doi"], "year": r["year"],
                            "screen_type": r["doc_type"], "openalex_type": w.get("type", ""),
                            "series": src.get("display_name", ""), "stage1": r["stage1_reason"] or r["stage2_reason"],
                            "title": r["title"]})
    with open(os.path.join(DATA_DIR, "booktype_recheck.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(retyped[0].keys()))
        wr.writeheader()
        wr.writerows(retyped)

    print(json.dumps({"per_query_hits": per_query, "unique_hits": len(hits), "novel_vs_screened": len(novel),
                      "lexical_candidates": len(cands), "chapter_records_retyped": len(retyped),
                      "retyped_as_conference": sum(1 for r in retyped if r["openalex_type"] != "book-chapter")},
                     indent=2))


if __name__ == "__main__":
    main()
