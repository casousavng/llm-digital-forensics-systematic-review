#!/usr/bin/env python3
"""Record-level log of the screening-validation round and the revised PRISMA 2020 counts.

Inputs:  data/screening_log_1179.csv, data/prefilter_flagged_assessment.csv,
         data/supplementary_screening_pool.json, data/supplementary_candidates.csv,
         data/supplementary_openalex_raw.json, data/orthogonal_coding_matrix_<N>.csv
Outputs: data/validation_screening_decisions.csv, data/prisma_counts_<N>.json
"""

import csv
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(__file__))
from integrate_scopus_wos import norm_doi  # noqa: E402
from integrate_validation_additions import NEW_CODING, R1, R2, R3  # noqa: E402

DATA = "data"

# Pre-filter exclusions judged eligible by title/abstract but excluded at full eligibility
RESCREEN_EXCLUDED = {
    "10.1186/s42400-025-00481-3": "EC3: malware classification without a forensic or investigative component",
    "10.1109/ase63991.2025.00351": "EC3: malicious-payload localisation without a forensic or investigative component",
}
# 2027-dated WoS records published online in 2026 and reinstated for eligibility
ONLINE_FIRST = {
    "10.1007/978-981-92-2859-1_1", "10.1007/978-3-032-22542-9_23",
    "10.1007/978-3-032-34621-6_8", "10.1007/978-3-032-28160-0_32",
}
ONLINE_FIRST_EXCLUDED = {
    "10.1007/978-3-032-28160-0_32": "EC4: DOI not registered in Crossref or OpenAlex on 2026-12-11",
}
COMPANION = {
    "10.1016/j.fsidi.2026.302055": "Companion report of an included study (AutoDFBench); cited, not counted as a new study",
}

GREY = re.compile(r"zenodo|philpapers|researchgate|e-pubs|digital commons|ssrn|preprint|arxiv", re.I)
PHYSICAL = re.compile(r"ophthalm|veterinar|autops|ante-mortem|bloodstain|highway|coronary|post-mortem", re.I)
MEDIA = re.compile(r"deepfake|microphone|steganograph|computer-generated ?image|image detection|geolocation|audio", re.I)
SRE = re.compile(r"site reliability|\bSRE\b|mttr|cloud-native|devops|observability|self-healing|root cause|"
                 r"infrastructure|order-to-cash|accounting|runbook", re.I)
AUTHORSHIP = re.compile(r"authorship|authorial|ai-generated text|text detection|profile identification", re.I)
MALWARE = re.compile(r"malware|binar(y|ies)|reverse engineering|yara|decompil", re.I)
LM = re.compile(r"language model|\bllms?\b|\bgpt|bert|chatbot|retrieval-augmented|\brag\b|generative ai|genai|"
                r"agentic|ai agents?|llama|mistral|qwen|deepseek", re.I)
# Records that mention language-model vocabulary but use only classical ML, CNN/ViT or task-specific transformers
NON_LM_OVERRIDE = {
    "10.1016/j.iot.2022.100521", "10.1038/s41598-025-21848-z", "10.1038/s41598-026-79974-1",
    "10.1109/access.2025.3588232", "10.1109/tifs.2023.3330337", "10.1109/tifs.2024.3409083",
    "10.12913/22998624/204419", "10.14569/ijacsa.2025.01602111", "10.14569/ijacsa.2025.0160718",
    "10.17148/ijarcce.2026.15705", "10.18280/ijsse.160712", "10.30919/es1891", "10.32604/cmc.2025.071552",
    "10.32628/ijsrset2512607", "10.3390/app13127112", "10.3390/s23249881", "10.3390/systems13060403",
    "10.48175/ijarsct-41225", "10.5120/ijca460ca3b26d3b", "10.56975/ijvra.v4i10.711430",
    "10.5815/ijigsp.2026.04.02", "10.64771/ijesat.2026.v26.i04.2355", "10.65521/ijacte.v15i2s.2979",
}

REASON_OVERRIDE = {
    "10.1016/j.fsidi.2024.301821": "EC2: forensic analysis of Word revision identifiers; no language-model component",
    "10.57041/3jhct150": "EC3: broad AI/ML-in-forensics review in which LLMs are one of seven themes",
    "10.22214/ijraset.2025.70702": "EC3: victim-side cybercrime reporting classifier, not forensic examination",
    "10.1109/i-smac70384.2026.11747493": "EC3: cyber threat intelligence attribution review without forensic investigation scope",
    "10.17148/ijarcce.2025.14669": "EC3: end-user threat-lookup chatbot without forensic investigation scope",
    "10.1109/tdsc.2026.3731362": "EC3: multimedia, deepfake or signal forensics (out of scope)",
    "10.64388/irev9i10-1715859": "EC3: multimedia, deepfake or signal forensics (out of scope)",
    "10.28989/avitec.v8i2.3974": "EC3: IT-operations or SRE incident management, not security investigation",
    "10.52783/jisem.v11i1s.14265": "EC1: physical, medical or non-digital forensics",
    "10.46632/jeae/5/2/15": "EC1: physical, medical or non-digital forensics",
    "10.1093/micmic/ozad067.340": "EC1: physical, medical or non-digital forensics",
}


def supp_reason(r):
    d = norm_doi(r["doi"])
    if d in REASON_OVERRIDE:
        return REASON_OVERRIDE[d]
    text = f"{r['title']} {r.get('abstract') or ''}"
    venue = r.get("venue") or ""
    if not venue.strip() or GREY.search(venue):
        return "EC4: non-archival repository or no peer-reviewed venue"
    if PHYSICAL.search(text):
        return "EC1: physical, medical or non-digital forensics"
    if d in NON_LM_OVERRIDE or not LM.search(text):
        return "EC2: no language-model component (classical ML, CNN/ViT or non-LM transformer)"
    if MEDIA.search(text):
        return "EC3: multimedia, deepfake or signal forensics (out of scope)"
    if AUTHORSHIP.search(text):
        return "EC3: authorship attribution or AI-text detection without forensic investigation scope"
    if SRE.search(text):
        return "EC3: IT-operations or SRE incident management, not security investigation"
    if MALWARE.search(text):
        return "EC3: malware or binary analysis without a forensic or investigative component"
    return "EC3: generic AI-for-cybersecurity, SOC, CTI or education scope without forensic investigation"


def main():
    log = list(csv.DictReader(open(os.path.join(DATA, "screening_log_1179.csv"), encoding="utf-8")))
    by_doi = {norm_doi(r["doi"]): r for r in log if r["doi"]}
    flagged = list(csv.DictReader(open(os.path.join(DATA, "prefilter_flagged_assessment.csv"), encoding="utf-8")))
    pool = json.load(open(os.path.join(DATA, "supplementary_screening_pool.json"), encoding="utf-8"))
    n_total = 100 + len(NEW_CODING)
    matrix = list(csv.DictReader(open(os.path.join(DATA, f"orthogonal_coding_matrix_{n_total}.csv"), encoding="utf-8")))
    included = {norm_doi(r["DOI"]): r["BibKey"] for r in matrix}

    rows = []
    reinstated_reasons = Counter()

    # Route R1: lexical pre-filter exclusions re-read in the validation round
    for f in flagged:
        d = norm_doi(f["doi"])
        rec = by_doi.get(d, {})
        if d in included and NEW_CODING.get(d, (None,) * 6)[5] == R1:
            dec, why = "Included", "Stage-1 lexical false negative; eligible on title/abstract and full record"
        elif d in RESCREEN_EXCLUDED:
            dec, why = "Excluded at eligibility", RESCREEN_EXCLUDED[d]
        else:
            dec, why = "Exclusion confirmed", f["preliminary_assessment"] + (f": {f['note']}" if f.get("note") else "")
        if dec != "Exclusion confirmed":
            reinstated_reasons[rec.get("stage1_reason", "?")[:3]] += 1
        rows.append({"stream": "Validation re-screen (Stage-1 exclusions)", "record_id": f.get("record_id", rec.get("record_id", "")),
                     "doi": d, "title": f["title"], "decision": dec, "reason": why,
                     "bibkey": included.get(d, "")})

    # Route R2: Crossref "book-chapter" records excluded at Stage 2
    for d, code in NEW_CODING.items():
        if code[5] == R2:
            rec = by_doi.get(d, {})
            rows.append({"stream": "Validation re-screen (Stage-2 book-chapter typing)", "record_id": rec.get("record_id", ""),
                         "doi": d, "title": rec.get("title", ""), "decision": "Included",
                         "reason": "Conference paper in IFIP/LNICST/LNEE proceedings typed as book-chapter by Crossref",
                         "bibkey": included[d]})

    # Route R3: 2027-dated records published online in 2026
    for d in sorted(ONLINE_FIRST):
        rec = by_doi.get(d, {})
        if d in ONLINE_FIRST_EXCLUDED:
            dec, why = "Excluded at eligibility", ONLINE_FIRST_EXCLUDED[d]
        else:
            dec, why = "Included", "Online publication in 2026 (2027 volume year); eligible on WoS abstract"
        reinstated_reasons[rec.get("stage1_reason", "EC4")[:3]] += 1
        rows.append({"stream": "Validation re-screen (online-first date rule)", "record_id": rec.get("record_id", ""),
                     "doi": d, "title": rec.get("title", ""), "decision": dec, "reason": why, "bibkey": included.get(d, "")})

    # Route R4: supplementary OpenAlex search, second-gate pool read manually
    supp_included = {norm_doi(d) for d, c in NEW_CODING.items() if c[5] not in (R1, R2, R3)}
    assert supp_included <= {norm_doi(r["doi"]) for r in pool}, "R4 inclusion outside the second-gate pool"
    supp_reasons = Counter()
    for i, r in enumerate(pool):
        d = norm_doi(r["doi"])
        if d in supp_included:
            dec, why = "Included", "Eligible on title/abstract (IC1-IC4)"
        elif d in COMPANION:
            dec, why = "Excluded (companion report)", COMPANION[d]
        else:
            dec, why = "Excluded", supp_reason(r)
        if dec != "Included":
            supp_reasons[why.split(":")[0] if dec == "Excluded" else "Companion"] += 1
        rows.append({"stream": "Supplementary OpenAlex search", "record_id": f"S{i:03d}", "doi": d,
                     "title": r["title"], "decision": dec, "reason": why, "bibkey": included.get(d, "")})

    with open(os.path.join(DATA, "validation_screening_decisions.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["stream", "record_id", "doi", "title", "decision", "reason", "bibkey"])
        w.writeheader()
        w.writerows(rows)

    raw = json.load(open(os.path.join(DATA, "supplementary_openalex_raw.json"), encoding="utf-8"))
    cands = list(csv.DictReader(open(os.path.join(DATA, "supplementary_candidates.csv"), encoding="utf-8")))

    n_reinstated = sum(1 for r in rows if r["stream"].startswith("Validation re-screen (Stage-1")
                       and r["decision"] != "Exclusion confirmed") + len(ONLINE_FIRST)
    n_r2 = sum(1 for c in NEW_CODING.values() if c[5] == R2)
    n_r1 = sum(1 for c in NEW_CODING.values() if c[5] == R1)
    n_r3 = sum(1 for c in NEW_CODING.values() if c[5] == R3)
    n_r4 = len(supp_included)
    prisma = {
        "database_stream": {
            "identified": 1254, "removed_before_screening": 75, "screened": 1179,
            "stage1_excluded_original": 871, "stage1_reinstated_by_validation": n_reinstated,
            "stage1_reinstated_by_original_reason": dict(reinstated_reasons),
            "stage1_excluded_final": 871 - n_reinstated,
            "assessed_eligibility": 308 + n_reinstated,
            "stage2_excluded_original": 208, "stage2_reversed_book_chapter": n_r2,
            "stage2_excluded_final": 208 - n_r2 + (n_reinstated - n_r1 - n_r3),
            "included": 100 + n_r1 + n_r2 + n_r3,
            "included_breakdown": {"original": 100, "R1": n_r1, "R2": n_r2, "R3": n_r3},
        },
        "other_methods_openalex": {
            "search_date": "2026-12-11",
            "queries": 3,
            "hits_per_query": [686, 588, 170],
            "unique_records": 1216,
            "duplicates_of_database_stream": 1216 - len(raw),
            "novel_records_screened": len(raw),
            "lexical_candidates": len(cands),
            "assessed_title_abstract": len(pool),
            "excluded": len(pool) - n_r4,
            "excluded_by_reason": dict(supp_reasons),
            "included": n_r4,
        },
        "total_included": len(matrix),
        "prefilter_validation": {
            "flagged_records_read": len(flagged),
            "assessment_counts": dict(Counter(f["preliminary_assessment"] for f in flagged)),
        },
    }
    with open(os.path.join(DATA, f"prisma_counts_{n_total}.json"), "w", encoding="utf-8") as f:
        json.dump(prisma, f, indent=2, ensure_ascii=False)
    print(json.dumps(prisma, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
