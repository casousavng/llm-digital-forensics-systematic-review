#!/usr/bin/env python3
"""
build_screening_log.py
Record-level PRISMA 2020 screening log for all 1,179 screened records.

Replays the deterministic Stage 1 lexical/metadata pre-filter used in
harvest_and_screen.py (Crossref stream) and integrate_scopus_wos.py
(Scopus/WoS stream), attaches the Stage 2 eligibility outcome, and draws a
seeded stratified validation sample of Stage 1 exclusions.

Outputs:
- data/screening_log_1179.csv      (one row per screened record; no abstracts)
- data/prefilter_validation_sample.csv (stratified 10% sample of Stage 1 exclusions)
- data/screening_log_summary.json
"""

import csv
import json
import os
import random
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(__file__))
from integrate_scopus_wos import (  # noqa: E402
    NEW_56_CODING,
    SCOPUS_CSV,
    WOS_XLS,
    RAW_CROSSREF,
    norm_doi,
    norm_title,
)
import xlrd  # noqa: E402

DATA_DIR = "data"
SEED = 20261211
SAMPLE_FRACTION = 0.10

# ---------------------------------------------------------------------------
# Stage 1 vocabularies (verbatim from harvest_and_screen.py, Crossref stream)
# ---------------------------------------------------------------------------
CR_NON_DIGITAL = [
    "dental", "odontology", "skeletal", "post-mortem", "autopsy",
    "toxicology", "pathology", "radiology", "dna profiling", "asphyxia",
    "drowning", "forensic medicine", "bone", "cadaver", "taphonomy",
    "entomology", "clinical", "hospital", "patient", "nursing", "orthopedic",
]
CR_DF_TERMS = [
    "digital forensic", "computer forensic", "cyber forensic", "incident response",
    "memory forensic", "malware", "network forensic", "log analysis", "evidence",
    "chain of custody", "disk forensic", "anti-forensic", "investigation", "triage",
    "ediscovery", "forensic science international", "dfir", "artifact",
]
CR_GENAI_TERMS = [
    "large language model", "llm", "chatgpt", "gpt-4", "gpt-3.5", "gpt",
    "generative ai", "generative artificial intelligence", "foundation model",
    "prompt engineering", "prompt injection", "transformer", "llama", "copilot", "genai",
]

# ---------------------------------------------------------------------------
# Stage 1 vocabularies (verbatim from integrate_scopus_wos.py, Scopus/WoS stream)
# ---------------------------------------------------------------------------
SW_LLM_TERMS = [
    "large language model", "llm", "llms", "chatgpt", "gpt-4", "gpt-3", "gpt4", "gpt3",
    "generative ai", "generative artificial intelligence", "genai", "foundation model",
    "llama", "mistral", "gemini", "claude", "qwen", "deepseek", "prompt injection",
    "bert", "roberta", "codebert", "secbert", "membert",
]
SW_DF_TERMS = [
    "digital forensic", "computer forensic", "cyber forensic", "memory forensic",
    "forensic investigation", "forensic analysis", "digital evidence", "chain of custody",
    "email forensic", "forensic triage", "dfir", "incident response", "network forensic",
    "cloud forensic", "mobile forensic", "iot forensic", "disk forensic", "timeline analysis",
    "malware analysis", "anti-forensic", "forensic report", "forensic artifact", "volatility",
    "forensic examination", "cybercrime investigation", "log forensic", "forensic readiness",
]
SW_PHYS_TERMS = [
    "pathology", "toxicology", "odontology", "skeletal", "autopsy of", "postmortem", "post-mortem",
    "histopathology", "bitemark", "dental", "bloodstain", "entomology", "anthropology",
    "forensic medicine", "forensic psychiatry", "forensic nursing", "forensic genetics",
    "human dna", "short tandem repeat", "str typing", "radiology", "ct scan", "clinical forensic",
    "forensic biology", "forensic chemistry", "forensic linguistics", "forensic accounting",
    "forensic psychology", "medical examiner", "cause of death", "suicide", "homicide victim",
    "fingerprint recognition", "ballistics", "gunshot", "wound", "fracture", "age estimation",
    "sex estimation", "bone", "teeth", "tooth", "saliva", "semen", "hair shaft",
]
SW_INELIGIBLE_TYPES = {"book chapter", "book", "editorial material", "note", "erratum", "retracted", "letter"}
SW_DIGITAL_OVERRIDE = ["digital forensic", "computer forensic", "cyber forensic", "memory forensic",
                       "dfir", "incident response", "malware", "cybersecurity"]

# Stage 2 exclusions explicitly coded in integrate_scopus_wos.py
SW_STAGE2_EC4 = {"10.1145/3719027.3760737", "10.1007/978-3-032-09802-3_4", "10.1007/978-981-95-2196-8_18"}
SW_STAGE2_EC2 = {
    "10.1007/978-3-031-56583-0_20", "10.1038/s41598-026-69869-6", "10.1145/3712716.3712724",
    "10.1016/j.fsidi.2024.301795", "10.1016/j.fsidi.2026.302064", "10.1016/j.fsidi.2023.301621",
    "10.1016/j.hcc.2025.100299", "10.1111/1556-4029.15680",
}


def crossref_title_norm(title):
    t = (title or "").lower()
    t = re.sub(r"[^a-z0-9 ]", "", t)
    return " ".join(t.split())


def screen_crossref(cr_raw, included_44):
    rows = []
    removed_short = 0
    for it in cr_raw:
        title = (it.get("title") or [""])[0]
        if len(crossref_title_norm(title)) < 8:
            removed_short += 1
            continue
        doi = norm_doi(it.get("DOI"))
        abstract = re.sub(r"<[^>]+>", " ", it.get("abstract", "") or "")
        txt = f"{title} {abstract}".lower()
        year = (it.get("issued", {}).get("date-parts", [[None]])[0][0]
                or it.get("created", {}).get("date-parts", [[None]])[0][0])
        dtype = it.get("type", "")
        rec = {"source": "Crossref", "doi": doi, "title": " ".join(title.split()), "year": year or "",
               "doc_type": dtype, "has_abstract": "Yes" if abstract.strip() else "No"}

        if not year or not (2021 <= year <= 2026):
            s1, r1 = "Excluded", "EC4 (outside 2021-2026)"
        elif dtype in ["editorial", "peer-review", "posted-content", "dataset", "component"]:
            s1, r1 = "Excluded", "EC4 (ineligible document type)"
        elif any(t in txt for t in CR_NON_DIGITAL) and not ("digital forensic" in txt or "cyber forensic" in txt):
            s1, r1 = "Excluded", "EC1 (physical/medical forensics)"
        elif not any(t in txt for t in CR_DF_TERMS):
            s1, r1 = "Excluded", "EC3 (no DFIR term)"
        elif not any(t in txt for t in CR_GENAI_TERMS):
            s1, r1 = "Excluded", "EC2 (no GenAI/LLM term)"
        else:
            s1, r1 = "Passed", ""

        s2, r2 = "", ""
        if s1 == "Passed":
            if doi in included_44:
                s2 = "Included"
            elif dtype == "book-chapter" or not doi:
                s2, r2 = "Excluded", "EC4 (book chapter / no DOI)"
            else:
                s2, r2 = "Excluded", "EC3 (peripheral / non-core DFIR)"
        rec.update({"stage1": s1, "stage1_reason": r1, "stage2": s2, "stage2_reason": r2})
        rows.append(rec)
    return rows, removed_short


def load_scopus_wos():
    with open(SCOPUS_CSV, encoding="utf-8-sig") as f:
        sc_rows = list(csv.DictReader(f))
    wb = xlrd.open_workbook(WOS_XLS)
    sh = wb.sheet_by_index(0)
    hdr = sh.row_values(0)
    wos_rows = [dict(zip(hdr, sh.row_values(i))) for i in range(1, sh.nrows)]
    return sc_rows, wos_rows


def novel_scopus_wos(cr_raw, sc_rows, wos_rows):
    """Replicates the deduplication order of integrate_scopus_wos.py."""
    cr_dois = {norm_doi(it.get("DOI")) for it in cr_raw if norm_doi(it.get("DOI"))}
    cr_titles = {norm_title((it.get("title") or [""])[0]) for it in cr_raw if it.get("title")}
    seen_d, seen_t = set(cr_dois), set(cr_titles)
    sc_d, sc_t = set(), set()
    novel = []
    for r in sc_rows:
        d, t = norm_doi(r.get("DOI")), norm_title(r.get("Title"))
        if (d and d in cr_dois) or (t and t in cr_titles):
            continue
        if (d and d in seen_d) or (t and t in seen_t):
            continue
        if d:
            seen_d.add(d); sc_d.add(d)
        if t:
            seen_t.add(t); sc_t.add(t)
        yr = int(r.get("Year")) if str(r.get("Year", "")).isdigit() else 0
        novel.append({"source": "Scopus", "doi": d, "title": (r.get("Title") or "").strip(), "year": yr,
                      "doc_type": (r.get("Document Type") or "").strip(),
                      "lang": (r.get("Language of Original Document") or "English").strip(),
                      "abstract": (r.get("Abstract") or "").strip()})
    for r in wos_rows:
        d, t = norm_doi(r.get("DOI")), norm_title(r.get("Article Title"))
        if (d and d in cr_dois) or (t and t in cr_titles):
            continue
        if (d and d in sc_d) or (t and t in sc_t):
            for item in novel:
                if (d and item["doi"] == d) or (t and norm_title(item["title"]) == t):
                    item["source"] = "Scopus+WoS"
                    break
            continue
        if (d and d in seen_d) or (t and t in seen_t):
            continue
        if d:
            seen_d.add(d)
        if t:
            seen_t.add(t)
        yr_raw = r.get("Publication Year")
        yr = int(yr_raw) if isinstance(yr_raw, (int, float)) and yr_raw > 0 else (int(yr_raw) if str(yr_raw).isdigit() else 0)
        novel.append({"source": "WoS", "doi": d, "title": str(r.get("Article Title") or "").strip(), "year": yr,
                      "doc_type": str(r.get("Document Type") or "").strip(),
                      "lang": str(r.get("Language") or "English").strip(),
                      "abstract": str(r.get("Abstract") or "").strip()})
    return novel


def screen_scopus_wos(novel):
    rows = []
    for it in novel:
        dt, yr, lang = it["doc_type"].lower(), it["year"], it["lang"].lower()
        txt = (it["title"] + " " + it["abstract"]).lower()
        bad_type = any(bt == dt for bt in SW_INELIGIBLE_TYPES) or ("book chapter" in dt)
        if yr < 2021 or yr > 2026 or (lang and "english" not in lang) or bad_type:
            s1, r1 = "Excluded", "EC4 (window / language / document type)"
        elif any(p in txt for p in SW_PHYS_TERMS) and not any(d in txt for d in SW_DIGITAL_OVERRIDE):
            s1, r1 = "Excluded", "EC1 (physical/medical forensics)"
        elif not any(re.search(r"\b" + re.escape(t), txt) for t in SW_LLM_TERMS):
            s1, r1 = "Excluded", "EC2 (no GenAI/LLM term)"
        elif not any(d in txt for d in SW_DF_TERMS):
            s1, r1 = "Excluded", "EC3 (no DFIR term)"
        else:
            s1, r1 = "Passed", ""
        s2, r2 = "", ""
        if s1 == "Passed":
            d = it["doi"]
            if d in NEW_56_CODING:
                s2 = "Included"
            elif not d or d in SW_STAGE2_EC4:
                s2, r2 = "Excluded", "EC4 (book chapter / poster / no DOI)"
            elif d in SW_STAGE2_EC2:
                s2, r2 = "Excluded", "EC2 (non-LLM classical ML)"
            else:
                s2, r2 = "Excluded", "EC3 (peripheral / non-core DFIR)"
        rows.append({"source": it["source"], "doi": it["doi"], "title": " ".join(it["title"].split()),
                     "year": yr, "doc_type": it["doc_type"], "has_abstract": "Yes" if it["abstract"] else "No",
                     "stage1": s1, "stage1_reason": r1, "stage2": s2, "stage2_reason": r2})
    return rows


def main():
    with open(RAW_CROSSREF, encoding="utf-8") as f:
        cr_raw = json.load(f)
    with open(os.path.join(DATA_DIR, "orthogonal_coding_matrix_44.csv"), encoding="utf-8") as f:
        inc44 = {norm_doi(r["DOI"]) for r in csv.DictReader(f)}

    cr_rows, removed_short = screen_crossref(cr_raw, inc44)
    sc_rows, wos_rows = load_scopus_wos()
    sw_rows = screen_scopus_wos(novel_scopus_wos(cr_raw, sc_rows, wos_rows))
    log = cr_rows + sw_rows
    for i, r in enumerate(log, 1):
        r["record_id"] = f"R{i:04d}"

    fields = ["record_id", "source", "doi", "title", "year", "doc_type", "has_abstract",
              "stage1", "stage1_reason", "stage2", "stage2_reason"]
    with open(os.path.join(DATA_DIR, "screening_log_1179.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(log)

    # Seeded stratified 10% validation sample of Stage 1 exclusions
    rng = random.Random(SEED)
    excluded = [r for r in log if r["stage1"] == "Excluded"]
    strata = {}
    for r in excluded:
        strata.setdefault(r["stage1_reason"].split(" ")[0], []).append(r)
    sample = []
    for key in sorted(strata):
        pool = sorted(strata[key], key=lambda x: x["record_id"])
        k = max(1, round(len(pool) * SAMPLE_FRACTION))
        sample.extend(rng.sample(pool, k))
    with open(os.path.join(DATA_DIR, "prefilter_validation_sample.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields + ["validator_eligible", "validator_note"])
        w.writeheader()
        for r in sorted(sample, key=lambda x: x["record_id"]):
            w.writerow({**r, "validator_eligible": "", "validator_note": ""})

    summary = {
        "crossref_unique": len(cr_raw),
        "crossref_short_titles_removed": removed_short,
        "screened_total": len(log),
        "screened_by_source": dict(Counter(r["source"] for r in log)),
        "stage1_excluded": len(excluded),
        "stage1_by_reason_code": dict(Counter(r["stage1_reason"].split(" ")[0] for r in excluded)),
        "stage1_passed": sum(1 for r in log if r["stage1"] == "Passed"),
        "stage2_included": sum(1 for r in log if r["stage2"] == "Included"),
        "stage2_by_reason_code": dict(Counter(r["stage2_reason"].split(" ")[0] for r in log if r["stage2"] == "Excluded")),
        "validation_sample_n": len(sample),
        "validation_sample_by_stratum": dict(Counter(r["stage1_reason"].split(" ")[0] for r in sample)),
        "seed": SEED,
    }
    with open(os.path.join(DATA_DIR, "screening_log_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
