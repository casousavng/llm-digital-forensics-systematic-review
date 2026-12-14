#!/usr/bin/env python3
"""Integrate the uncapped Scopus export (December 14, 2026; 665 records) into the N=160 corpus.

Adds Route R5_Scopus_Uncapped (80 newly included peer-reviewed studies: 77 stamped 2021-2026
plus 3 Springer 2027-volume conference papers verified online-first in 2026 via Crossref),
yielding N=240 validated studies, and updates Source_DB provenance for existing studies now
confirmed in the uncapped Scopus export.

Outputs (data/):
  - orthogonal_coding_matrix_240.csv
  - openalex_enrichment_240.json
  - bibliometric_stats_240.json
  - keyword_cooccurrence_240.json
  - prisma_counts_240.json
  - scopus_uncapped_bib_entries.bib
  - scopus_uncapped_screening_log_392.csv
"""

import csv
import json
import math
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

FSIDI = "Forensic Science International: Digital Investigation"
_VENUE_CANON = {}


def norm_doi(d):
    if not d:
        return ""
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", str(d).strip().lower()).strip()


def norm_venue(v):
    v = re.sub(r"\s+", " ", (v or "").strip())
    if re.fullmatch(r"Forensic Science International:? Digital Investigation", v, re.I):
        return FSIDI
    return _VENUE_CANON.setdefault(v.lower(), v)


def recon_abstract(inv):
    if not inv:
        return ""
    pos = {}
    for w, ps in inv.items():
        for p in ps:
            pos[p] = w
    return " ".join(pos[i] for i in sorted(pos))


def fisher_two_sided(a, b, c, d):
    n1, n2, k, n = a + b, c + d, a + c, a + b + c + d
    def p(x):
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(n, k)
    p0 = p(a)
    lo, hi = max(0, k - n2), min(k, n1)
    return min(1.0, sum(p(x) for x in range(lo, hi + 1) if p(x) <= p0 * (1 + 1e-7)))


def odds_ratio(a, b, c, d):
    return (a * d) / (b * c) if b * c else float("inf")


def holm(pvals):
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    adj, running = [0.0] * len(pvals), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvals) - rank) * pvals[i]))
        adj[i] = running
    return adj


def make_bibkey(first_author, year, title, used):
    fa = unicodedata.normalize("NFKD", first_author or "anon").encode("ascii", "ignore").decode()
    fa = re.sub(r"[^a-z]", "", fa.lower().split()[0] if fa.split() else "anon") or "anon"
    stop = {"a", "an", "the", "of", "for", "in", "on", "to", "and", "with", "using", "from", "via", "towards", "toward", "based"}
    words = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in (title or "").split()]
    fw = next((w for w in words if len(w) > 2 and w not in stop), (words[0] if words else "study"))
    base = f"{fa}{year}_{fw}"
    key = base
    suf = ord("b")
    while key in used:
        key = f"{base}{chr(suf)}"
        suf += 1
    return key


KEYWORD_VOCAB = {
    "df": ("Digital Forensics", r"digital forensic|forensic (investigat|analys|examin|artifact|artefact|tool|workflow|practitioner|triage|report)|digital evidence|forensics\b"),
    "tr": ("Triage / Reports / Datasets", r"triage|report generation|forensic report|investigative report|dataset|benchmark|summari[sz]"),
    "ir": ("Incident Response & Logs", r"incident response|incident (analysis|investigation)|attack investigation|security operations? cent|\bSOCs?\b|\blogs?\b|SIEM|threat hunting|provenance graph"),
    "loc": ("Local / Fine-Tuned", r"\blocal(ly)?[- ](deploy|host|run|model|llm|inference)|on-device|on-premise|offline|open[- ]weight|open[- ]source (llm|model|large)|fine-tun|\blora\b|qlora|quantiz|small language model|air-gapped"),
    "agt": ("Agentic / MCP", r"\bagents?\b|agentic|multi-agent|model context protocol|\bmcp\b|tool[- ]call"),
    "leg": ("Legal / XAI / Custody", r"admissib|chain of custody|\blegal\b|\bcourts?\b|explainab|\bxai\b|daubert|reproducib|accountab|evidential (integrity|value|safety)"),
    "adv": ("Adversarial / Prompt Inj.", r"prompt injection|adversarial|jailbreak|anti-forensic|evasion|poisoning"),
    "mal": ("Malware & RE", r"malware|reverse engineer|stripped binar|binary analysis|ransomware|bootkit|decompil"),
    "mem": ("Memory", r"memory forensic|volatile memory|\bram\b|memory (dump|image|snapshot|analysis)|volatility|heap snapshot"),
}

DATA = "data"
LATEX = "latex"
ENRICHMENT_DATE = "2026-12-14"
UA = "DFIR-SystematicReview/5.0 (mailto:carlos@ispgaya.pt)"
NEW_SCOPUS_CSV = os.path.join(
    DATA, "scopus_export_Dec 14-2026_fdb87201-90d1-489a-9f1a-b31ca05763e8.csv"
)
CANDS_JSON = (
    "/Users/andresousa/.gemini/antigravity-cli/brain/"
    "58425945-945c-4485-987b-04d7fcd9953b/scratch/scopus_novel_candidates.json"
)

D, F = "LLMs_for_DFIR", "Forensics_of_LLM_Systems"
EMP, SUR = "Empirical_System_Benchmark", "Survey_Roadmap"
TRI = "Evidence Triage, Reporting & Datasets"
IR = "Incident Response, Logs & Agentic SOC"
FLS = "Forensics of LLM & Agentic Systems"
MAL = "Malware Analysis & Reverse Engineering"
ADM = "Admissibility, Explainability & Covert Artifacts"
MEM = "Volatile Memory Forensics (LLM-Assisted)"
LOC, CRS, CLD, UNS, NA = (
    "Dedicated_Local_Offline_Lightweight",
    "Cross_Model_Incl_OpenWeights",
    "Explicit_Cloud_API",
    "Unspecified_Locality",
    "N/A_Survey_Or_Subject",
)
NON, TOOL, TGT = "Non_Agentic", "Multi_Agent_DFIR_Tool", "Agentic_Forensic_Target"
R4 = "R4_Supplementary_OpenAlex"
R5 = "R5_Scopus_Uncapped"

# 0-based index in scopus_novel_candidates.json -> (Direction, StudyType, Subdomain, Locality, Agentic, YearOverride, Flag)
# Note: Axis B (F) and Survey_Roadmap (SUR) strictly use Locality = NA per orthogonal coding schema.
NEW_80_CODING = {
    # Part 1 (41 + 1 online-first 2026 [3])
    1:   (F, EMP, FLS, NA,  TGT,  None, ""),
    3:   (D, EMP, IR,  UNS, TOOL, 2026, ""),  # 2027 vol, online-first 2026-10-08
    6:   (F, EMP, FLS, NA,  TGT,  None, ""),
    9:   (D, EMP, TRI, UNS, NON,  None, "domain_adjacent"),
    11:  (D, EMP, IR,  CRS, TOOL, None, ""),
    16:  (D, EMP, IR,  UNS, TOOL, None, ""),
    20:  (D, SUR, ADM, NA,  NON,  None, ""),
    21:  (D, EMP, TRI, LOC, NON,  None, ""),
    23:  (F, EMP, FLS, NA,  TGT,  None, ""),
    24:  (D, EMP, IR,  UNS, TOOL, None, ""),
    25:  (D, EMP, TRI, LOC, TOOL, None, ""),
    26:  (D, EMP, TRI, UNS, NON,  None, ""),
    27:  (D, EMP, IR,  CRS, NON,  None, ""),
    28:  (D, EMP, IR,  LOC, NON,  None, ""),
    37:  (D, EMP, IR,  UNS, TOOL, None, ""),
    43:  (D, EMP, IR,  UNS, NON,  None, ""),
    47:  (D, EMP, IR,  UNS, TOOL, None, ""),
    50:  (D, EMP, IR,  LOC, NON,  None, ""),
    51:  (D, EMP, TRI, CRS, NON,  None, ""),
    55:  (F, EMP, FLS, NA,  TGT,  None, ""),
    58:  (D, EMP, IR,  LOC, TOOL, None, ""),
    59:  (D, EMP, IR,  LOC, NON,  None, ""),
    60:  (D, EMP, TRI, UNS, NON,  None, ""),
    64:  (D, EMP, IR,  UNS, TOOL, None, ""),
    68:  (D, EMP, TRI, UNS, TOOL, None, ""),
    69:  (D, EMP, MAL, UNS, NON,  None, ""),
    76:  (D, EMP, MEM, UNS, NON,  None, ""),
    89:  (D, EMP, TRI, UNS, TOOL, None, ""),
    97:  (D, EMP, IR,  UNS, NON,  None, ""),
    98:  (F, EMP, FLS, NA,  TGT,  None, ""),
    105: (F, EMP, FLS, NA,  TGT,  None, ""),
    107: (D, EMP, TRI, UNS, TOOL, None, ""),
    109: (D, EMP, IR,  UNS, TOOL, None, ""),
    113: (D, EMP, IR,  UNS, NON,  None, ""),
    115: (D, EMP, IR,  UNS, NON,  None, ""),
    120: (F, EMP, FLS, NA,  TGT,  None, ""),
    123: (F, EMP, FLS, NA,  TGT,  None, ""),
    124: (D, EMP, MAL, UNS, TOOL, None, ""),
    127: (D, EMP, IR,  UNS, TOOL, None, ""),
    130: (D, EMP, IR,  UNS, TOOL, None, ""),
    137: (D, SUR, ADM, NA,  NON,  None, ""),
    138: (D, EMP, IR,  UNS, NON,  None, ""),
    # Part 2 (36 + 2 online-first 2026 [150, 201])
    148: (D, EMP, TRI, LOC, NON,  None, ""),
    150: (D, EMP, MAL, UNS, NON,  2026, ""),  # 2027 vol, online-first 2026-08-02
    151: (D, EMP, TRI, UNS, NON,  None, ""),
    153: (D, EMP, IR,  CLD, TOOL, None, ""),
    156: (D, EMP, IR,  LOC, TOOL, None, ""),
    160: (D, EMP, TRI, LOC, NON,  None, ""),
    164: (F, EMP, FLS, NA,  TGT,  None, ""),
    171: (D, EMP, MAL, UNS, NON,  None, ""),
    175: (F, EMP, FLS, NA,  TGT,  None, "domain_adjacent"),
    176: (D, EMP, IR,  LOC, TOOL, None, ""),
    182: (D, EMP, IR,  LOC, NON,  None, ""),
    185: (D, EMP, IR,  UNS, TOOL, None, ""),
    187: (D, EMP, IR,  UNS, NON,  None, ""),
    195: (D, EMP, IR,  UNS, NON,  None, ""),
    199: (D, EMP, IR,  UNS, NON,  None, ""),
    201: (D, EMP, IR,  UNS, TOOL, 2026, ""),  # 2027 vol, online-first 2026-10-13
    205: (D, EMP, MAL, CLD, TOOL, None, ""),
    206: (D, EMP, IR,  UNS, NON,  None, ""),
    210: (D, SUR, IR,  NA,  NON,  None, ""),
    212: (D, EMP, TRI, UNS, NON,  None, ""),
    223: (D, EMP, IR,  UNS, NON,  None, ""),
    226: (D, EMP, IR,  UNS, TOOL, None, ""),
    230: (D, EMP, IR,  LOC, TOOL, None, ""),
    234: (D, EMP, MEM, CLD, NON,  None, ""),
    235: (D, EMP, IR,  CLD, NON,  None, ""),
    237: (D, EMP, IR,  UNS, NON,  None, ""),
    240: (D, EMP, TRI, CLD, NON,  None, ""),
    244: (F, EMP, FLS, NA,  NON,  None, ""),
    247: (D, EMP, IR,  CLD, NON,  None, ""),
    248: (D, SUR, TRI, NA,  NON,  None, ""),
    249: (D, EMP, TRI, CLD, NON,  None, ""),
    255: (D, EMP, TRI, CRS, NON,  None, ""),
    258: (F, EMP, FLS, NA,  NON,  None, ""),
    264: (D, EMP, IR,  UNS, NON,  None, ""),
    268: (D, EMP, TRI, LOC, NON,  None, ""),
    272: (D, SUR, ADM, NA,  NON,  None, ""),
    276: (D, EMP, TRI, CLD, NON,  None, ""),
    278: (D, EMP, TRI, LOC, TOOL, None, ""),
}

# Exclusion reason lookup for the 202 excluded out of 282 candidates (for audit log)
EXCL_EC1 = {0,18,31,40,80,91,111,116,134, 142,152,158,170,183,217,225,239,242,252,259,260,265,273}
EXCL_EC2 = {5,14,29,32,33,34,35,36,38,39,42,45,48,49,53,54,56,61,62,63,65,66,73,75,78,79,81,82,83,84,85,86,87,90,92,93,94,96,99,101,102,104,106,110,112,118,119,121,122,128,129,131,136,139,140,
            141,143,144,146,147,155,159,162,163,169,177,180,181,184,186,188,190,192,193,196,198,200,202,208,209,211,214,216,219,222,228,229,231,232,238,241,243,245,250,253,254,257,261,263,270,275,277,279,280,
            22, 72, 271}
EXCL_EC4 = {197, 125}
# Remaining excluded in 0..281 are EC3 (including borderline 7, 46, 126, 135, 165, 207, 215)


def norm_title(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def http_json(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def fetch_openalex(doi, title):
    if doi:
        w = http_json(f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi)}")
        if w and w.get("id"):
            return w
    q = urllib.parse.quote(title[:140])
    res = http_json(f"https://api.openalex.org/works?search={q}&per-page=3")
    if res and res.get("results"):
        nt = norm_title(title)
        for cand in res["results"]:
            ct = norm_title(cand.get("title", ""))
            if ct and (ct == nt or (len(nt) > 20 and (nt in ct or ct in nt))):
                return cand
    return None


def fetch_crossref_cites(doi):
    if not doi:
        return 0
    d = http_json(f"https://api.crossref.org/works/{urllib.parse.quote(doi)}")
    if d and d.get("message"):
        return int(d["message"].get("is-referenced-by-count", 0) or 0)
    return 0


def scopus_authors_to_bibtex(auth_str):
    # Scopus format: "Smith J.; Doe A.B." or "Smith, J., Doe, A."
    if not auth_str:
        return "Unknown"
    parts = [p.strip() for p in re.split(r";", auth_str) if p.strip()]
    if len(parts) == 1 and "," in parts[0]:
        # Sometimes comma-separated full names
        parts = [p.strip() for p in re.split(r",\s*(?=[A-Z][a-z]+)", auth_str) if p.strip()]
    return " and ".join(parts)


def bib_escape(s):
    if not s:
        return ""
    return (
        s.replace("\\", "")
        .replace("&", r"\&")
        .replace("%", r"\%")
        .replace("_", r"\_")
        .replace("#", r"\#")
        .replace("{", "")
        .replace("}", "")
    )


def merge_source_db(existing, add="Scopus"):
    order = ["Crossref", "Scopus", "WoS", "OpenAlex"]
    parts = set(p.strip() for p in (existing or "").split("+") if p.strip())
    parts.add(add)
    return "+".join([p for p in order if p in parts] + sorted(parts - set(order)))


def main():
    assert len(NEW_80_CODING) == 80, f"Expected 80, got {len(NEW_80_CODING)}"

    with open(os.path.join(DATA, "orthogonal_coding_matrix_160.csv"), encoding="utf-8-sig") as f:
        old_rows = list(csv.DictReader(f))
    with open(os.path.join(DATA, "openalex_enrichment_160.json"), encoding="utf-8") as f:
        oa_snap = json.load(f)
    oa = {}
    if isinstance(oa_snap, dict) and "works" in oa_snap:
        for w in oa_snap["works"]:
            d_w = norm_doi(w.get("doi", ""))
            if d_w:
                oa[d_w] = w
            elif w.get("title"):
                oa[f"title:{norm_title(w['title'])}"] = w
    elif isinstance(oa_snap, dict):
        oa = oa_snap
    with open(NEW_SCOPUS_CSV, encoding="utf-8-sig") as f:
        scopus_rows = list(csv.DictReader(f))
    with open(CANDS_JSON, encoding="utf-8") as f:
        cands = json.load(f)

    # Index full Scopus rows by (doi, norm_title)
    scopus_by_doi = {}
    scopus_by_title = {}
    scopus_abs = {}
    for sr in scopus_rows:
        d = norm_doi(sr.get("DOI", ""))
        t = norm_title(sr.get("Title", ""))
        if d:
            scopus_by_doi[d] = sr
            if sr.get("Abstract"):
                scopus_abs[d] = sr["Abstract"]
        if t:
            scopus_by_title[t] = sr

    # Update Source_DB on existing 160 rows if present in uncapped Scopus
    updated_src = 0
    for r in old_rows:
        d = norm_doi(r.get("DOI", ""))
        t = norm_title(r.get("Title", ""))
        if (d and d in scopus_by_doi) or (t and t in scopus_by_title):
            new_src = merge_source_db(r["Source_DB"], "Scopus")
            if new_src != r["Source_DB"]:
                r["Source_DB"] = new_src
                updated_src += 1
    print(f"Updated Source_DB (+Scopus) on {updated_src} existing N=160 rows.")

    # Existing bibkeys to prevent collisions
    existing_keys = {r["BibKey"] for r in old_rows}
    bib_text = open(os.path.join(LATEX, "references.bib"), encoding="utf-8").read()
    for m in re.finditer(r"@\w+\{([^,]+),", bib_text):
        existing_keys.add(m.group(1).strip())

    # Enrich and build the 80 new rows
    new_rows = []
    bib_entries = []
    oa_matched_new = 0
    for idx_in_cands, (direction, stype, subdomain, locality, agentic, yr_ovr, flag) in sorted(NEW_80_CODING.items()):
        c = cands[idx_in_cands]
        d = norm_doi(c.get("doi", ""))
        t = c.get("title", "").strip()
        sr = scopus_by_doi.get(d) or scopus_by_title.get(norm_title(t)) or {}
        year = str(yr_ovr if yr_ovr else c.get("year", sr.get("Year", "")))
        doc_type = sr.get("Document Type", c.get("doc_type", ""))
        pub_type = "journal-article" if "article" in doc_type.lower() else "proceedings-article"
        venue = norm_venue(sr.get("Source title", c.get("source", "")))
        authors_raw = sr.get("Authors", c.get("authors", ""))
        first_author = authors_raw.split(";")[0].split(",")[0].strip() if authors_raw else "unknown"

        # Enrich OpenAlex & Crossref
        w = fetch_openalex(d, t)
        if w:
            oa_matched_new += 1
            if not d and w.get("doi"):
                d = norm_doi(w["doi"])
            key_oa = d if d else f"title:{norm_title(t)}"
            oa[key_oa] = w
        cr_cites = fetch_crossref_cites(d) if d else 0
        oa_cites = int((w or {}).get("cited_by_count", 0) or 0)
        scopus_cites = int(sr.get("Cited by") or 0)
        if oa_cites == 0 and scopus_cites > 0 and not w:
            oa_cites = scopus_cites

        # Extract countries & institutions from OpenAlex
        countries, insts = set(), set()
        if w and w.get("authorships"):
            for au in w["authorships"]:
                for cc in au.get("countries") or []:
                    if cc:
                        countries.add(cc)
                for ins in au.get("institutions") or []:
                    if ins.get("display_name"):
                        insts.add(ins["display_name"])

        # Generate unique BibKey
        base_key = make_bibkey(first_author, year, t, existing_keys)
        existing_keys.add(base_key)

        new_rows.append({
            "BibKey": base_key,
            "Year": year,
            "Pub_Type": pub_type,
            "Title": t,
            "Venue": venue,
            "DOI": d,
            "Forensic_Direction": direction,
            "Study_Type": stype,
            "Subdomain": subdomain,
            "Deployment_Locality": locality,
            "Agentic_Scope": agentic,
            "Crossref_Citations": str(cr_cites),
            "OpenAlex_Citations": str(oa_cites),
            "OpenAlex_Countries": ";".join(sorted(countries)),
            "OpenAlex_Institutions": ";".join(sorted(insts)),
            "Abstract_Source": "Scopus",
            "Source_DB": "Scopus",
            "Inclusion_Route": R5,
            "Sensitivity_Flag": flag,
        })

        # Build BibTeX entry
        btype = "article" if pub_type == "journal-article" else "inproceedings"
        vfield = "journal" if btype == "article" else "booktitle"
        pages = ""
        if sr.get("Page start") and sr.get("Page end"):
            pages = f"  pages = {{{sr['Page start']}--{sr['Page end']}}},\n"
        doi_line = f"  doi = {{{d}}},\n" if d else ""
        vol_line = f"  volume = {{{sr['Volume']}}},\n" if sr.get("Volume") else ""
        bib_entries.append(
            f"@{btype}{{{base_key},\n"
            f"  author = {{{bib_escape(scopus_authors_to_bibtex(authors_raw))}}},\n"
            f"  title = {{{{{bib_escape(t)}}}}},\n"
            f"  {vfield} = {{{bib_escape(venue)}}},\n"
            f"  year = {{{year}}},\n"
            f"{vol_line}{pages}{doi_line}"
            f"}}\n"
        )
        time.sleep(0.05)

    print(f"Enriched 80 new studies: OpenAlex matched {oa_matched_new}/80.")

    allrows = list(old_rows) + new_rows
    allrows.sort(key=lambda r: (int(r["Year"]), r["BibKey"]))
    N = len(allrows)
    assert N == 240, f"Expected N=240, got {N}"

    # Save matrix, OpenAlex cache, and BibTeX
    fn = list(allrows[0].keys())
    with open(os.path.join(DATA, f"orthogonal_coding_matrix_{N}.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=fn)
        wr.writeheader()
        wr.writerows(allrows)
    with open(os.path.join(DATA, f"openalex_enrichment_{N}.json"), "w", encoding="utf-8") as f:
        json.dump({"enrichment_date": ENRICHMENT_DATE, "works": list(oa.values())}, f, ensure_ascii=False)
    with open(os.path.join(DATA, "scopus_uncapped_bib_entries.bib"), "w", encoding="utf-8") as f:
        f.write(f"% {len(bib_entries)} studies added from uncapped Scopus export ({ENRICHMENT_DATE});\n")
        f.write("% Route R5_Scopus_Uncapped (77 stamped 2021-2026 + 3 online-first 2026 in 2027 volumes).\n\n")
        f.write("\n".join(bib_entries))

    # Append to latex/references.bib idempotently
    marker = "% === R5_Scopus_Uncapped (2026-12-14) ==="
    if marker not in bib_text:
        with open(os.path.join(LATEX, "references.bib"), "a", encoding="utf-8") as f:
            f.write(f"\n\n{marker}\n")
            f.write("\n".join(bib_entries))
        print("Appended 80 entries to latex/references.bib.")
    else:
        print("R5 entries already present in latex/references.bib.")

    # Write 392-record screening audit log for novel uncapped Scopus records
    with open(os.path.join(DATA, "screening_log_1179.csv"), encoding="utf-8-sig") as f:
        s1179 = list(csv.DictReader(f))
    with open(os.path.join(DATA, "supplementary_candidates.csv"), encoding="utf-8-sig") as f:
        supp = list(csv.DictReader(f))
    m160_dois = {norm_doi(r["DOI"]) for r in old_rows if norm_doi(r["DOI"])}
    m160_titles = {norm_title(r["Title"]) for r in old_rows if norm_title(r["Title"])}
    s1179_dois = {norm_doi(r["doi"]) for r in s1179 if norm_doi(r["doi"])}
    s1179_titles = {norm_title(r["title"]) for r in s1179 if norm_title(r["title"])}
    supp_dois = {norm_doi(r["doi"]) for r in supp if norm_doi(r["doi"])}
    supp_titles = {norm_title(r["title"]) for r in supp if norm_title(r["title"])}

    cand_by_idx = {c["idx"]: i for i, c in enumerate(cands)}
    log392 = []
    novel_idx = 0
    for sr in scopus_rows:
        d = norm_doi(sr.get("DOI", ""))
        t = norm_title(sr.get("Title", ""))
        if (d and (d in m160_dois or d in s1179_dois or d in supp_dois)) or (
            t and (t in m160_titles or t in s1179_titles or t in supp_titles)
        ):
            continue
        novel_idx += 1
        if novel_idx not in cand_by_idx:
            stage, dec, reason = "Stage1_Lexical", "Excluded", "EC2_or_EC3_No_DF_LLM_Intersection"
        else:
            ci = cand_by_idx[novel_idx]
            if ci in NEW_80_CODING:
                stage, dec, reason = "Stage2_TitleAbstract", "Included", R5
            elif ci in EXCL_EC1:
                stage, dec, reason = "Stage2_TitleAbstract", "Excluded", "EC1"
            elif ci in EXCL_EC2:
                stage, dec, reason = "Stage2_TitleAbstract", "Excluded", "EC2"
            elif ci in EXCL_EC4:
                stage, dec, reason = "Stage2_TitleAbstract", "Excluded", "EC4"
            else:
                stage, dec, reason = "Stage2_TitleAbstract", "Excluded", "EC3"
        log392.append({
            "novel_id": novel_idx,
            "year": sr.get("Year", ""),
            "doc_type": sr.get("Document Type", ""),
            "doi": d,
            "title": sr.get("Title", ""),
            "venue": sr.get("Source title", ""),
            "stage": stage,
            "decision": dec,
            "reason": reason,
        })
    with open(os.path.join(DATA, "scopus_uncapped_screening_log_392.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(log392[0].keys()))
        wr.writeheader()
        wr.writerows(log392)

    excl_counts = Counter(r["reason"] for r in log392 if r["decision"] == "Excluded")
    print("392 novel screening breakdown:", dict(excl_counts), "Included:", sum(1 for r in log392 if r["decision"] == "Included"))

    # Save prisma_counts_240.json
    with open(os.path.join(DATA, "prisma_counts_160.json"), encoding="utf-8") as f:
        p240 = json.load(f)
    p240["scopus_uncapped_update"] = {
        "search_date": ENRICHMENT_DATE,
        "scopus_uncapped_total": len(scopus_rows),
        "duplicates_of_prior_streams": len(scopus_rows) - len(log392),
        "novel_records_screened": len(log392),
        "stage1_excluded_lexical": excl_counts["EC2_or_EC3_No_DF_LLM_Intersection"],
        "stage2_assessed_title_abstract": len(cands),
        "stage2_excluded": len(cands) - 80,
        "stage2_excluded_by_reason": {k: excl_counts[k] for k in ("EC1", "EC2", "EC3", "EC4")},
        "included_total": 80,
        "included_2021_2026": 77,
        "included_2027_online_first_2026": 3,
    }
    p240["database_stream"]["identified_with_uncapped_scopus"] = 691 + len(scopus_rows) + 463
    p240["database_stream"]["included_with_uncapped_scopus"] = 125 + 80
    p240["total_included"] = N
    with open(os.path.join(DATA, f"prisma_counts_{N}.json"), "w", encoding="utf-8") as f:
        json.dump(p240, f, indent=2, ensure_ascii=False)

    # ---- Bibliometric statistics & Fisher exact tests ----
    def get_oa(r):
        d = norm_doi(r["DOI"])
        if d and d in oa:
            return oa[d]
        return oa.get(f"title:{norm_title(r['Title'])}")

    def is_emp_tool(r):
        return r["Forensic_Direction"] == D and r["Study_Type"] == EMP

    def early(r):
        return int(r["Year"]) <= 2025

    def struct(rows):
        emp_r = [r for r in rows if is_emp_tool(r)]
        lc = Counter(r["Deployment_Locality"] for r in emp_r)
        n = len(emp_r)
        return {
            "N": len(rows), "n_emp_tools": n,
            "share_2025_2026": round(100 * sum(int(r["Year"]) >= 2025 for r in rows) / len(rows), 1),
            "axisB_pct": round(100 * sum(r["Forensic_Direction"] == F for r in rows) / len(rows), 1),
            "agentic_pct": round(100 * sum(r["Agentic_Scope"] != NON for r in rows) / len(rows), 1),
            "locality_pct": {k: round(100 * lc[k] / n, 1) for k in (LOC, CRS, CLD, UNS)},
            "locality_n": {k: lc[k] for k in (LOC, CRS, CLD, UNS)},
        }

    emp = [r for r in allrows if is_emp_tool(r)]
    tests = {}

    def add_test(name, a, b, c, d_val, label_a, label_b):
        tests[name] = {
            "group1": f"{a}/{a + b}", "group2": f"{c}/{c + d_val}",
            "pct1": round(100 * a / (a + b), 1), "pct2": round(100 * c / (c + d_val), 1),
            "OR": round(odds_ratio(c, d_val, a, b), 2), "p": fisher_two_sided(a, b, c, d_val),
            "labels": [label_a, label_b],
        }

    e_rows, l_rows = [r for r in allrows if early(r)], [r for r in allrows if not early(r)]
    add_test("axisB_by_period", sum(r["Forensic_Direction"] == F for r in e_rows), sum(r["Forensic_Direction"] != F for r in e_rows),
             sum(r["Forensic_Direction"] == F for r in l_rows), sum(r["Forensic_Direction"] != F for r in l_rows), "<=2025", "2026")
    add_test("journal_by_period", sum(r["Pub_Type"] == "journal-article" for r in e_rows), sum(r["Pub_Type"] != "journal-article" for r in e_rows),
             sum(r["Pub_Type"] == "journal-article" for r in l_rows), sum(r["Pub_Type"] != "journal-article" for r in l_rows), "<=2025", "2026")
    pj = [r for r in emp if r["Pub_Type"] != "journal-article"]
    jj = [r for r in emp if r["Pub_Type"] == "journal-article"]
    add_test("disclosure_by_pubtype", sum(r["Deployment_Locality"] != UNS for r in pj), sum(r["Deployment_Locality"] == UNS for r in pj),
             sum(r["Deployment_Locality"] != UNS for r in jj), sum(r["Deployment_Locality"] == UNS for r in jj), "proceedings", "journal")
    ee, le = [r for r in emp if early(r)], [r for r in emp if not early(r)]
    add_test("local_open_by_period", sum(r["Deployment_Locality"] in (LOC, CRS) for r in ee), sum(r["Deployment_Locality"] not in (LOC, CRS) for r in ee),
             sum(r["Deployment_Locality"] in (LOC, CRS) for r in le), sum(r["Deployment_Locality"] not in (LOC, CRS) for r in le), "<=2025", "2026")
    add_test("agentic_by_period", sum(r["Agentic_Scope"] != NON for r in e_rows), sum(r["Agentic_Scope"] == NON for r in e_rows),
             sum(r["Agentic_Scope"] != NON for r in l_rows), sum(r["Agentic_Scope"] == NON for r in l_rows), "<=2025", "2026")
    tnames = list(tests)
    for nme, adj in zip(tnames, holm([tests[k]["p"] for k in tnames])):
        tests[nme]["p"] = round(tests[nme]["p"], 4)
        tests[nme]["p_holm"] = round(adj, 4)

    countries_c, insts_c = Counter(), Counter()
    aff_indexed = multi_inst = cross_border = 0
    for r in allrows:
        cs = [x for x in r["OpenAlex_Countries"].split(";") if x]
        ins = [x for x in r["OpenAlex_Institutions"].split(";") if x]
        if cs or ins:
            aff_indexed += 1
            countries_c.update(cs)
            insts_c.update(ins)
            multi_inst += len(ins) >= 2
            cross_border += len(cs) >= 2

    parent = {}
    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    appearances, papers_by_author, names_by_id, single = 0, Counter(), {}, 0
    for r in allrows:
        w = get_oa(r)
        ids = []
        if w and w.get("authorships"):
            for au in w["authorships"]:
                a = au.get("author") or {}
                aid = a.get("id") or ("name:" + (a.get("display_name") or "?"))
                names_by_id[aid] = a.get("display_name")
                ids.append(aid)
        else:
            ids = [f"paper:{r['BibKey']}:author"]
        ids = list(dict.fromkeys(ids))
        appearances += len(ids)
        single += len(ids) == 1
        papers_by_author.update(ids)
        for x in ids:
            find(x)
        for x in ids[1:]:
            parent[find(x)] = find(ids[0])
    comps = Counter(find(x) for x in parent)
    comp_sizes = sorted(comps.values(), reverse=True)

    cites = sorted(int(r["OpenAlex_Citations"]) for r in allrows)
    med = (cites[N // 2 - 1] + cites[N // 2]) / 2 if N % 2 == 0 else cites[N // 2]

    # Keyword co-occurrence
    texts, abs_cov = {}, Counter()
    for r in allrows:
        d = norm_doi(r["DOI"])
        w = get_oa(r) or {}
        a = recon_abstract(w.get("abstract_inverted_index"))
        src = "openalex"
        if not a and d in scopus_abs:
            a, src = scopus_abs[d], "scopus"
        if not a:
            src = "title_only"
        abs_cov[src] += 1
        texts[r["BibKey"]] = (r["Title"] + " . " + a).lower()
    hits = {k: {b for b, txt in texts.items() if re.search(rx, txt, re.I)} for k, (_, rx) in KEYWORD_VOCAB.items()}
    kw = {
        "vocabulary": {k: {"label": lab, "regex": rx} for k, (lab, rx) in KEYWORD_VOCAB.items()},
        "abstract_coverage": dict(abs_cov),
        "node_counts": {k: len(v) for k, v in hits.items()},
        "pairs": sorted(([a, b, len(hits[a] & hits[b])] for i, a in enumerate(hits) for b in list(hits)[i + 1:]), key=lambda x: -x[2]),
    }
    with open(os.path.join(DATA, f"keyword_cooccurrence_{N}.json"), "w", encoding="utf-8") as f:
        json.dump(kw, f, indent=1, ensure_ascii=False)

    sens_rows = [r for r in allrows if not r["Sensitivity_Flag"]]
    db_rows = [r for r in allrows if r["Inclusion_Route"] != R4]
    stats = {
        "N": N, "enrichment_date": ENRICHMENT_DATE,
        "routes": dict(Counter(r["Inclusion_Route"] for r in allrows)),
        "oa_doi_match": sum(1 for r in allrows if get_oa(r) is not None),
        "years": dict(sorted(Counter(r["Year"] for r in allrows).items())),
        "pub_types": dict(Counter(r["Pub_Type"] for r in allrows)),
        "year_by_type": {f"{y}_{t}": v for (y, t), v in sorted(Counter((r["Year"], r["Pub_Type"]) for r in allrows).items())},
        "directions": dict(Counter(r["Forensic_Direction"] for r in allrows)),
        "study_types": dict(Counter(r["Study_Type"] for r in allrows)),
        "direction_by_type": {f"{a}|{b}": v for (a, b), v in Counter((r["Forensic_Direction"], r["Study_Type"]) for r in allrows).items()},
        "subdomains": dict(Counter(r["Subdomain"] for r in allrows).most_common()),
        "subdomain_by_route": {f"{a}|{b}": v for (a, b), v in Counter((r["Subdomain"], r["Inclusion_Route"]) for r in allrows).items()},
        "empirical_dfir_tools_n": len(emp),
        "deployment_locality": dict(Counter(r["Deployment_Locality"] for r in emp)),
        "agentic_scope": dict(Counter(r["Agentic_Scope"] for r in allrows)),
        "source_db": dict(Counter(r["Source_DB"] for r in allrows)),
        "top_venues": Counter(r["Venue"] for r in allrows).most_common(15),
        "aff_indexed": aff_indexed, "unique_countries": len(countries_c),
        "top_countries": countries_c.most_common(15),
        "multi_inst": multi_inst, "cross_border": cross_border,
        "top_institutions": insts_c.most_common(15),
        "oa_citations": {"sum": sum(cites), "mean": round(sum(cites) / N, 2), "median": med,
                         "max": max(cites), "uncited": sum(1 for x in cites if x == 0)},
        "top_cited": sorted(((r["BibKey"], int(r["OpenAlex_Citations"]), r["Year"]) for r in allrows), key=lambda x: -x[1])[:12],
        "coauthorship": {"appearances": appearances, "unique_authors": len(parent),
                         "mean_authors": round(appearances / N, 2), "single_authored": single,
                         "components": len(comp_sizes), "largest_components": comp_sizes[:6],
                         "top_authors": [(names_by_id.get(a, a), c) for a, c in papers_by_author.most_common(12)]},
        "fisher_tests": tests,
        "structure_full": struct(allrows),
        "structure_sensitivity_flags": struct(sens_rows),
        "structure_database_stream_only": struct(db_rows),
        "sensitivity_flagged": [r["BibKey"] for r in allrows if r["Sensitivity_Flag"]],
    }
    with open(os.path.join(DATA, f"bibliometric_stats_{N}.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)
    print(f"\n=== DONE: N={N} ===")
    print("Years:", stats["years"])
    print("Pub types:", stats["pub_types"])
    print("Directions:", stats["directions"])
    print("Subdomains:", stats["subdomains"])
    print("Locality (emp tools n=" + str(len(emp)) + "):", stats["deployment_locality"])
    print("Agentic:", stats["agentic_scope"])
    print("Fisher tests:", json.dumps(tests, indent=2))


if __name__ == "__main__":
    main()
