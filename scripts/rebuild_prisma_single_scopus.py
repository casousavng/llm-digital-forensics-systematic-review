#!/usr/bin/env python3
"""Rebuild the PRISMA database stream with a single, complete Scopus identification.

The preliminary Scopus export of December 7, 2026 inadvertently captured only the first
100 results and is superseded by the complete Scopus export of December 14, 2026 (665
records, English articles and conference papers). This script re-derives the unified
database-stream PRISMA counts (Crossref 691 + Scopus 665 + Web of Science 463 = 1,819
identified; 296 removed before screening; 1,523 screened) and the supplementary OpenAlex
counts against that unified database pool (1,444 hits -> 1,216 unique -> 162 duplicates of
the database stream -> 1,054 novel -> 591 Gate 1 -> 353 Gate 2 -> 322 excluded -> 31
included), keeping the validated N=240 corpus unchanged (209 database + 31 supplementary).

No screening decision is changed: every surviving record inherits the decision already
recorded for the same work (DOI or normalized title) in screening_log_1179.csv,
validation_screening_decisions.csv, scopus_uncapped_screening_log_392.csv, or the
supplementary screening logs.

Outputs (with --write):
  - data/orthogonal_coding_matrix_240.csv
  - data/screening_log_database_1523.csv
  - data/prisma_counts_240.json
  - data/bibliometric_stats_240.json

Requires: xlrd (for Web of Science .xls export).
"""

import csv
import json
import os
import re
import sys
import unicodedata
from collections import Counter

import xlrd

DATA = "data"
CR_RAW = os.path.join(DATA, "raw_crossref.json")
SC_PRELIM = os.path.join(
    DATA, "SCOPUS_export_acdbecc3-d041-4fef-9497-ebecea677f19_2026-12-07T185326.410202348.csv"
)
SC_FULL = os.path.join(
    DATA, "scopus_export_Dec 14-2026_fdb87201-90d1-489a-9f1a-b31ca05763e8.csv"
)
WOS_XLS = os.path.join(DATA, "WoS_savedrecsWoS.xls")


def norm_doi(d):
    if not d:
        return ""
    d = str(d).lower().strip()
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", d).strip()


def norm_title(t):
    if not t:
        return ""
    t = unicodedata.normalize("NFKD", str(t))
    t = re.sub(r"[\u2010-\u2015\u2212\xa0]", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"[^a-z0-9 ]", " ", t.lower())
    return " ".join(t.split())


class Index:
    """DOI/title lookup."""

    def __init__(self, rows, doi_key, title_key):
        self.d, self.t = {}, {}
        for r in rows:
            d, t = norm_doi(r.get(doi_key)), norm_title(r.get(title_key))
            if d:
                self.d.setdefault(d, r)
            if t:
                self.t.setdefault(t, r)

    def get(self, d, t):
        return (self.d.get(d) if d else None) or (self.t.get(t) if t else None)


def load_csv(name):
    with open(os.path.join(DATA, name), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def code(reason):
    m = re.match(r"(EC\d)", reason or "")
    return m.group(1) if m else (reason or "")


def compute_structure(rows):
    n = len(rows)
    emp = [
        r for r in rows
        if r["Forensic_Direction"] == "LLMs_for_DFIR"
        and r["Study_Type"].startswith("Empirical")
    ]
    n_emp = len(emp)
    loc_c = Counter(r["Deployment_Locality"] for r in emp)
    loc_keys = [
        "Dedicated_Local_Offline_Lightweight",
        "Cross_Model_Incl_OpenWeights",
        "Explicit_Cloud_API",
        "Unspecified_Locality",
    ]
    return {
        "N": n,
        "n_emp_tools": n_emp,
        "share_2025_2026": round(100.0 * sum(1 for r in rows if int(r["Year"]) >= 2025) / n, 1),
        "axisB_pct": round(
            100.0 * sum(1 for r in rows if r["Forensic_Direction"] == "Forensics_of_LLM_Systems") / n, 1
        ),
        "agentic_pct": round(
            100.0 * sum(1 for r in rows if r["Agentic_Scope"] != "Non_Agentic") / n, 1
        ),
        "locality_pct": {k: round(100.0 * loc_c.get(k, 0) / n_emp, 1) for k in loc_keys},
        "locality_n": {k: loc_c.get(k, 0) for k in loc_keys},
    }


def main():
    cr_raw = json.load(open(CR_RAW, encoding="utf-8"))
    sc_full = list(csv.DictReader(open(SC_FULL, encoding="utf-8-sig")))
    sc_prelim = list(csv.DictReader(open(SC_PRELIM, encoding="utf-8-sig")))
    sh = xlrd.open_workbook(WOS_XLS).sheet_by_index(0)
    hdr = sh.row_values(0)
    wos = [dict(zip(hdr, sh.row_values(i))) for i in range(1, sh.nrows)]

    s1179 = load_csv("screening_log_1179.csv")
    val = load_csv("validation_screening_decisions.csv")
    log392 = load_csv("scopus_uncapped_screening_log_392.csv")
    matrix = load_csv("orthogonal_coding_matrix_240.csv")
    supp_cands = load_csv("supplementary_candidates.csv")
    supp_pool = json.load(open(os.path.join(DATA, "supplementary_screening_pool.json"), encoding="utf-8"))
    supp_raw = json.load(open(os.path.join(DATA, "supplementary_openalex_raw.json"), encoding="utf-8"))
    flagged = load_csv("prefilter_flagged_assessment.csv")
    rand_sample = load_csv("prefilter_validation_sample.csv")

    i1179 = Index(s1179, "doi", "title")
    ival = {}
    for v in val:
        if v["record_id"]:
            ival.setdefault(v["record_id"], []).append(v)
    isupp_val = Index([v for v in val if v["stream"].startswith("Supplementary")], "doi", "title")
    i392 = Index(log392, "doi", "title")
    imat = Index(matrix, "DOI", "Title")
    icands = Index(supp_cands, "doi", "title")
    ipool = Index(supp_pool, "doi", "title")
    isc_full = Index(sc_full, "DOI", "Title")

    # ---------------- Identification and deduplication ----------------
    recs = []
    seen_d, seen_t = set(), set()
    dup = Counter()

    def seen(d, t):
        return (d and d in seen_d) or (t and t in seen_t)

    def add(src, d, t, title, year, dtype):
        if d:
            seen_d.add(d)
        if t:
            seen_t.add(t)
        recs.append(dict(source=src, doi=d, ntitle=t, title=title, year=year, doc_type=dtype))

    cr_d, cr_t = set(), set()
    short = 0
    for it in cr_raw:
        title = (it.get("title") or [""])[0]
        d, t = norm_doi(it.get("DOI")), norm_title(title)
        cr_d.add(d)
        cr_t.add(t)
        if len(" ".join(re.sub(r"[^a-z0-9 ]", "", title.lower()).split())) < 8:
            short += 1
            if d:
                seen_d.add(d)
            if t:
                seen_t.add(t)
            continue
        yr = ((it.get("issued") or {}).get("date-parts") or [[None]])[0][0]
        add("Crossref", d, t, " ".join(title.split()), yr, it.get("type", ""))

    sc_d, sc_t = set(), set()
    sc_yr_by_key = {}
    for r in sc_full:
        d, t = norm_doi(r.get("DOI")), norm_title(r.get("Title"))
        if d:
            sc_yr_by_key[d] = str(r.get("Year", "")).strip()
        if t:
            sc_yr_by_key[t] = str(r.get("Year", "")).strip()
        if (d and d in cr_d) or (t and t in cr_t):
            dup["scopus_vs_crossref"] += 1
            continue
        if seen(d, t):
            dup["scopus_internal"] += 1
            continue
        sc_d.add(d)
        sc_t.add(t)
        add("Scopus", d, t, " ".join((r.get("Title") or "").split()), r.get("Year", ""), r.get("Document Type", ""))

    for r in wos:
        title = str(r.get("Article Title") or "")
        d, t = norm_doi(r.get("DOI")), norm_title(title)
        if (d and d in cr_d) or (t and t in cr_t):
            dup["wos_vs_crossref"] += 1
            continue
        if (d and d in sc_d) or (t and t in sc_t):
            dup["wos_vs_scopus"] += 1
            continue
        if seen(d, t):
            dup["wos_internal"] += 1
            continue
        yr = r.get("Publication Year")
        add("WoS", d, t, " ".join(title.split()), int(yr) if isinstance(yr, float) and yr else yr, str(r.get("Document Type") or ""))

    identified = len(cr_raw) + len(sc_full) + len(wos)
    removed_before = sum(dup.values()) + short
    assert identified - removed_before == len(recs)

    # ---------------- Update orthogonal matrix routes & provenance ----------------
    updated_matrix = []
    for row in matrix:
        r = dict(row)
        d, t = norm_doi(r["DOI"]), norm_title(r["Title"])
        in_sc_full = bool(isc_full.get(d, t))
        # Fix Source_DB if Scopus was only from preliminary export (chernyshev2026_large)
        if "Scopus" in r["Source_DB"] and not in_sc_full:
            parts = [p for p in r["Source_DB"].split("+") if p != "Scopus"]
            r["Source_DB"] = "+".join(parts)
        # Reclassify R4 studies that appear in full Scopus export into Database Stream (R0)
        if r["Inclusion_Route"] == "R4_Supplementary_OpenAlex" and in_sc_full:
            r["Inclusion_Route"] = "R0_Database_Stream"
            r["Source_DB"] = "Scopus"
        # Fold R5_Scopus_Uncapped into R0 (2021-2026) and R3 (2027 volume verified online-first 2026)
        elif r["Inclusion_Route"] == "R5_Scopus_Uncapped":
            sc_yr = sc_yr_by_key.get(d) or sc_yr_by_key.get(t) or ""
            r["Inclusion_Route"] = "R3_OnlineFirst_2026" if sc_yr == "2027" else "R0_Database_Stream"
        updated_matrix.append(r)

    imat_new = Index(updated_matrix, "DOI", "Title")

    # ---------------- Decision inheritance for database stream ----------------
    unresolved = []
    for rec in recs:
        d, t = rec["doi"], rec["ntitle"]
        m = imat_new.d.get(d) if d else None
        if not m and t in imat_new.t and (not d or not norm_doi(imat_new.t[t]["DOI"])):
            m = imat_new.t[t]
        rec["final_included"] = bool(m)
        rec["bibkey"] = m["BibKey"] if m else ""
        rec["route"] = m["Inclusion_Route"] if m else ""

        row = i1179.get(d, t)
        if row:
            rec["origin"] = "screening_log_1179"
            rec["record_id"] = row["record_id"]
            s1_excl = row["stage1"] == "Excluded"
            v = ival.get(row["record_id"], [])
            vdec = [x["decision"] for x in v]
            if s1_excl:
                if any(x == "Included" for x in vdec):
                    rec.update(stage="Stage2", decision="Included", reason=rec["route"],
                               s1_orig=code(row["stage1_reason"]), reinstated=True)
                elif any(x == "Excluded at eligibility" for x in vdec):
                    reason = next(x["reason"] for x in v if x["decision"] == "Excluded at eligibility")
                    rec.update(stage="Stage2", decision="Excluded", reason=code(reason),
                               s1_orig=code(row["stage1_reason"]), reinstated=True)
                else:
                    rec.update(stage="Stage1", decision="Excluded", reason=code(row["stage1_reason"]),
                               s1_orig=code(row["stage1_reason"]), reinstated=False)
            else:
                if row["stage2"] == "Included":
                    rec.update(stage="Stage2", decision="Included", reason=rec["route"])
                elif any(x == "Included" for x in vdec):
                    rec.update(stage="Stage2", decision="Included", reason=rec["route"],
                               reversed_stage2=True, s2_orig=code(row["stage2_reason"]))
                else:
                    rec.update(stage="Stage2", decision="Excluded", reason=code(row["stage2_reason"]))
            continue

        row = i392.get(d, t)
        if row:
            rec["origin"] = "scopus_log_392"
            if row["stage"] == "Stage1_Lexical":
                rec.update(stage="Stage1", decision="Excluded", reason="LEX",
                           s1_orig="LEX", reinstated=False)
            else:
                rec.update(stage="Stage2", decision=row["decision"],
                           reason=rec["route"] if row["decision"] == "Included" else code(row["reason"]))
            continue

        if icands.get(d, t):
            rec["origin"] = "supplementary_screening"
            if ipool.get(d, t):
                v = isupp_val.get(d, t)
                dec = "Included" if v and v["decision"] == "Included" else "Excluded"
                rec.update(stage="Stage2", decision=dec,
                           reason=(rec["route"] if dec == "Included" else code(v["reason"])))
            else:
                rec.update(stage="Stage1", decision="Excluded", reason="LEX",
                           s1_orig="LEX", reinstated=False)
            continue

        rec["origin"] = "UNRESOLVED"
        unresolved.append(rec)

    mismatch = [r for r in recs if (r.get("decision") == "Included") != r["final_included"]]
    assert len(unresolved) == 0, f"Unresolved records: {len(unresolved)}"
    assert len(mismatch) == 0, f"Decision/matrix mismatches: {len(mismatch)}"

    s1 = [r for r in recs if r["stage"] == "Stage1"]
    s2 = [r for r in recs if r["stage"] == "Stage2"]
    s2_excl = [r for r in s2 if r["decision"] == "Excluded"]
    db_inc = [r for r in s2 if r["decision"] == "Included"]
    reinstated = [r for r in recs if r.get("reinstated")]

    # ---------------- Supplementary stream against unified database pool ----------------
    db_d = {r["doi"] for r in recs if r["doi"]} | cr_d | sc_d
    db_t = {r["ntitle"] for r in recs if r["ntitle"]} | cr_t | sc_t
    for r in wos:
        db_d.add(norm_doi(r.get("DOI")))
        db_t.add(norm_title(r.get("Article Title")))
    db_d.discard("")
    db_t.discard("")

    supp_novel = []
    for w in supp_raw:
        d = norm_doi(w.get("doi"))
        t = norm_title(w.get("title") or w.get("display_name"))
        if (d and d in db_d) or (t and t in db_t):
            continue
        supp_novel.append((d, t, w))

    g1 = [x for x in supp_novel if icands.get(x[0], x[1])]
    g2 = [x for x in g1 if ipool.get(x[0], x[1])]
    supp_inc, supp_excl = [], Counter()
    for d, t, w in g2:
        v = isupp_val.get(d, t)
        if v and v["decision"] == "Included":
            supp_inc.append(v)
        else:
            key = "Companion" if v and "companion" in v["decision"].lower() else code(v["reason"])
            supp_excl[key] += 1

    newly_db_dup = len(supp_raw) - len(supp_novel)  # 25
    total_supp_db_dup = 137 + newly_db_dup  # 162
    assert len(db_inc) + len(supp_inc) == 240, f"{len(db_inc)} + {len(supp_inc)} != 240"

    # Retained validation sample counts
    retained_ids = {r.get("record_id") for r in recs if r.get("record_id")}
    fl_ret = [r for r in flagged if r["record_id"] in retained_ids]
    rs_ret = [r for r in rand_sample if r["record_id"] in retained_ids]

    prisma = {
        "database_stream": {
            "identified": identified,
            "identified_by_source": {
                "Crossref_2026_11_10": len(cr_raw),
                "Scopus_2026_12_14": len(sc_full),
                "Web_of_Science_2026_12_07": len(wos),
            },
            "removed_before_screening": removed_before,
            "removed_breakdown": {
                "duplicates_scopus_vs_crossref": dup["scopus_vs_crossref"],
                "duplicates_wos_vs_crossref": dup["wos_vs_crossref"],
                "duplicates_wos_vs_scopus": dup["wos_vs_scopus"],
                "duplicates_internal": dup["scopus_internal"] + dup["wos_internal"],
                "invalid_short_crossref_titles": short,
            },
            "screened": len(recs),
            "screened_by_priority_source": dict(Counter(r["source"] for r in recs)),
            "stage1_excluded_pre_validation": len(s1) + len(reinstated),
            "stage1_reinstated_by_validation": len(reinstated),
            "stage1_reinstated_by_original_reason": dict(Counter(r["s1_orig"] for r in reinstated)),
            "stage1_excluded_final": len(s1),
            "stage1_excluded_by_reason": dict(Counter(r["reason"] for r in s1)),
            "assessed_eligibility": len(s2),
            "stage2_excluded_final": len(s2_excl),
            "stage2_excluded_by_reason": dict(Counter(r["reason"] for r in s2_excl)),
            "included": len(db_inc),
            "included_breakdown": dict(Counter(r["route"] for r in db_inc)),
            "preliminary_scopus_note": (
                "A preliminary Scopus export on December 7, 2026 inadvertently captured only "
                "the first 100 results and was superseded by the full December 14, 2026 export "
                "(665 English peer-reviewed articles and conference papers); all 16 studies it "
                "contributed are retained via the full export or Crossref/Web of Science."
            ),
        },
        "other_methods_openalex": {
            "search_date": "2026-12-11",
            "cutoff_date": "2026-12-07",
            "queries": 3,
            "hits_per_query": [686, 588, 170],
            "raw_hits_total": 1444,
            "overlap_between_queries": 228,
            "unique_records": 1216,
            "duplicates_of_database_stream": total_supp_db_dup,
            "removed_before_screening": 228 + total_supp_db_dup,
            "novel_records_screened": len(supp_novel),
            "gate1_excluded": len(supp_novel) - len(g1),
            "gate1_passed": len(g1),
            "gate2_excluded": len(g1) - len(g2),
            "excluded_by_gates_total": len(supp_novel) - len(g2),
            "assessed_title_abstract": len(g2),
            "excluded": sum(supp_excl.values()),
            "excluded_by_reason": dict(supp_excl),
            "included": len(supp_inc),
        },
        "total_included": 240,
        "prefilter_validation": {
            "scope_note": (
                "Conducted on pre-update Stage-1 automated exclusions (Crossref, Web of Science, "
                "and preliminary Scopus export); retained counts show records remaining in the "
                "unified database stream after superseding the preliminary Scopus export."
            ),
            "flagged_records_read_original": len(flagged),
            "flagged_records_retained": len(fl_ret),
            "flagged_retained_counts": dict(Counter(r["preliminary_assessment"] for r in fl_ret)),
            "random_sample_n_original": len(rand_sample),
            "random_sample_seed": 20261211,
            "random_sample_retained_n": len(rs_ret),
            "random_sample_retained_strata": dict(Counter(r["stage1_reason"].split()[0] for r in rs_ret)),
            "random_sample_eligible_fn": sum(1 for r in rs_ret if r["validator_eligible"] == "Eligible"),
            "random_sample_borderline_retained": sum(1 for r in rs_ret if r["validator_eligible"] == "Borderline"),
            "random_sample_not_eligible_retained": sum(1 for r in rs_ret if r["validator_eligible"] == "Not eligible"),
            "random_sample_fn_rate_original_decisive": round(4 / 85, 4),
            "random_sample_fn_rate_retained_decisive": round(4 / 78, 4),
            "random_sample_fn_rate_retained_with_borderline": round(5 / 79, 4),
            "random_sample_note": "All 4 FNs already recovered by flagged re-screen or 2027-volume date check.",
        },
    }

    print(json.dumps(prisma, indent=2))
    print("Updated matrix routes:", Counter(r["Inclusion_Route"] for r in updated_matrix))
    print("Updated matrix Source_DB:", Counter(r["Source_DB"] for r in updated_matrix))

    if "--write" not in sys.argv:
        return

    # 1. Write orthogonal_coding_matrix_240.csv
    mat_path = os.path.join(DATA, "orthogonal_coding_matrix_240.csv")
    with open(mat_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(updated_matrix[0].keys()))
        w.writeheader()
        w.writerows(updated_matrix)

    # 2. Write screening_log_database_1523.csv
    log_path = os.path.join(DATA, f"screening_log_database_{len(recs)}.csv")
    with open(log_path, "w", newline="", encoding="utf-8") as f:
        fields = ["record_id", "source", "doi", "title", "year", "doc_type", "stage", "decision", "reason", "bibkey"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for i, r in enumerate(recs, 1):
            w.writerow({
                "record_id": f"DB{i:04d}",
                "source": r["source"],
                "doi": r["doi"],
                "title": r["title"],
                "year": r["year"],
                "doc_type": r["doc_type"],
                "stage": r["stage"],
                "decision": r["decision"],
                "reason": r["reason"],
                "bibkey": r["bibkey"],
            })

    # 3. Write prisma_counts_240.json
    with open(os.path.join(DATA, "prisma_counts_240.json"), "w", encoding="utf-8") as f:
        json.dump(prisma, f, indent=2)

    # 4. Update bibliometric_stats_240.json
    stats_path = os.path.join(DATA, "bibliometric_stats_240.json")
    stats = json.load(open(stats_path, encoding="utf-8"))
    stats["routes"] = dict(Counter(r["Inclusion_Route"] for r in updated_matrix))
    stats["source_db"] = dict(Counter(r["Source_DB"] for r in updated_matrix))
    stats["subdomain_by_route"] = dict(
        Counter(f"{r['Subdomain']}|{r['Inclusion_Route']}" for r in updated_matrix)
    )
    db_only_rows = [r for r in updated_matrix if r["Inclusion_Route"] != "R4_Supplementary_OpenAlex"]
    stats["structure_database_stream_only"] = compute_structure(db_only_rows)
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print("WROTE:", mat_path, log_path, "data/prisma_counts_240.json", stats_path)


if __name__ == "__main__":
    main()
