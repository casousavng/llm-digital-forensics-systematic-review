#!/usr/bin/env python3
"""Integrate the studies recovered by the screening-validation round (December 11, 2026).

Four inclusion routes are added to the N=100 database corpus:
  R1  Stage-1 lexical false negatives recovered by re-screening the pre-filter exclusions
  R2  Springer conference papers typed as "book-chapter" by Crossref (Stage-2 misclassification)
  R3  Online-first 2026 papers carried by WoS with a 2027 volume year (EC4 date rule)
  R4  Supplementary OpenAlex search (PRISMA "other methods" branch, scripts/supplementary_search.py)

Outputs (data/): orthogonal_coding_matrix_<N>.csv, openalex_enrichment_<N>.json,
crossref_additions.json, doi_validation_additions.csv, additions_bib_entries.bib,
bibliometric_stats_<N>.json, keyword_cooccurrence_<N>.json.
"""

import csv
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from difflib import SequenceMatcher

sys.path.insert(0, os.path.dirname(__file__))
from integrate_scopus_wos import make_bibkey, norm_doi  # noqa: E402
from build_screening_log import load_scopus_wos  # noqa: E402

DATA = "data"
ENRICHMENT_DATE = "2026-12-11"
UA = "DFIR-SystematicReview/4.0 (mailto:carlos@ispgaya.pt)"

D, F = "LLMs_for_DFIR", "Forensics_of_LLM_Systems"
EMP, SUR = "Empirical_System_Benchmark", "Survey_Roadmap"
TRI = "Evidence Triage, Reporting & Datasets"
IR = "Incident Response, Logs & Agentic SOC"
FLS = "Forensics of LLM & Agentic Systems"
MAL = "Malware Analysis & Reverse Engineering"
ADM = "Admissibility, Explainability & Covert Artifacts"
LOC, CRS, CLD, UNS, NA = (
    "Dedicated_Local_Offline_Lightweight", "Cross_Model_Incl_OpenWeights",
    "Explicit_Cloud_API", "Unspecified_Locality", "N/A_Survey_Or_Subject")
NON, TOOL, TGT = "Non_Agentic", "Multi_Agent_DFIR_Tool", "Agentic_Forensic_Target"
R1, R2, R3, R4 = ("R1_PreFilter_FalseNegative", "R2_Stage2_Retyped_Conference",
                  "R3_OnlineFirst_2026", "R4_Supplementary_OpenAlex")

# DOI: (direction, study type, subdomain, locality, agentic scope, route, sensitivity flag)
NEW_CODING = {
    # R1: lexical false negatives (title-only Crossref records, abstracts recovered from WoS/OpenAlex)
    "10.1016/j.fsidi.2024.301814": (D, EMP, TRI, LOC, NON, R1, ""),
    "10.1016/j.iswa.2026.200655": (D, EMP, TRI, CLD, NON, R1, ""),
    "10.1109/isdfs69419.2026.11458980": (D, EMP, ADM, LOC, NON, R1, ""),
    "10.1016/j.fsidi.2025.302002": (D, EMP, TRI, UNS, TOOL, R1, ""),
    "10.1016/j.fsidi.2024.301855": (F, EMP, FLS, NA, NON, R1, ""),
    "10.12972/jdfr.2026.3.1.5": (D, EMP, TRI, LOC, NON, R1, ""),
    "10.1016/j.fsidi.2024.301805": (D, EMP, TRI, UNS, NON, R1, ""),
    "10.1016/j.fsidi.2024.301801": (F, EMP, FLS, NA, NON, R1, ""),
    "10.1016/j.fsidi.2026.302175": (F, EMP, FLS, NA, NON, R1, ""),
    "10.1016/j.fsidi.2025.301974": (F, EMP, FLS, NA, NON, R1, ""),
    "10.1016/j.fsidi.2025.301987": (F, EMP, FLS, NA, NON, R1, ""),
    "10.1016/j.fsidi.2026.302053": (D, EMP, TRI, UNS, NON, R1, ""),
    "10.1109/tps-isa62245.2024.00053": (F, EMP, FLS, NA, TGT, R1, "short"),
    "10.1109/acsac67867.2025.00051": (D, EMP, IR, CRS, TOOL, R1, ""),
    "10.1145/3786335.3813136": (D, EMP, IR, CRS, NON, R1, ""),
    "10.1109/platcon63925.2024.10830748": (D, EMP, TRI, UNS, NON, R1, ""),
    "10.1016/j.fsidi.2024.301751": (D, EMP, TRI, UNS, NON, R1, ""),
    "10.1109/icsccc69031.2026.11600328": (D, EMP, IR, LOC, NON, R1, ""),
    # R2: conference papers excluded as "book chapters"
    "10.1007/978-3-032-09802-3_4": (D, EMP, TRI, CLD, NON, R2, ""),
    "10.1007/978-3-032-09802-3_5": (D, EMP, TRI, UNS, NON, R2, ""),
    "10.1007/978-981-95-2196-8_18": (D, SUR, TRI, NA, NON, R2, ""),
    "10.1007/978-3-032-22542-9_21": (F, EMP, FLS, NA, NON, R2, ""),
    # R3: online-first in 2026, 2027 volume year in WoS
    "10.1007/978-981-92-2859-1_1": (D, EMP, ADM, LOC, NON, R3, ""),
    "10.1007/978-3-032-22542-9_23": (D, EMP, TRI, CLD, NON, R3, ""),
    "10.1007/978-3-032-34621-6_8": (D, EMP, IR, CLD, TOOL, R3, ""),
    # R4: supplementary OpenAlex search
    "10.1109/access.2023.3234605": (D, EMP, TRI, LOC, NON, R4, ""),
    "10.1016/j.simpa.2022.100457": (D, EMP, TRI, LOC, NON, R4, ""),
    "10.21015/vtcs.v13i1.2127": (D, SUR, TRI, NA, NON, R4, ""),
    "10.36948/ijfmr.2024.v06i06.31692": (D, EMP, TRI, UNS, TOOL, R4, ""),
    "10.52436/1.jutif.2025.6.3.4593": (D, EMP, TRI, UNS, NON, R4, ""),
    "10.52783/jisem.v10i53s.10967": (D, EMP, IR, UNS, TOOL, R4, ""),
    "10.28925/2663-4023.2025.31.1031": (D, EMP, IR, UNS, TOOL, R4, ""),
    "10.1109/mnet.2025.3579925": (D, EMP, IR, CLD, NON, R4, ""),
    "10.1016/j.fsidi.2025.301981": (D, EMP, TRI, UNS, NON, R4, ""),
    "10.12972/jdfr.2025.2.1.5": (D, EMP, TRI, UNS, TOOL, R4, ""),
    "10.32697/integritas.v11i2.1557": (D, EMP, TRI, UNS, NON, R4, ""),
    "10.56975/jetir.v13i2.576287": (D, EMP, TRI, LOC, NON, R4, ""),
    "10.7717/peerj-cs.3371": (D, EMP, IR, UNS, NON, R4, ""),
    "10.66424/2071-8217-2026-1-15": (D, EMP, IR, LOC, NON, R4, ""),
    "10.18280/jesa.590215": (D, EMP, IR, UNS, NON, R4, ""),
    "10.1016/j.fsidi.2026.302074": (D, EMP, TRI, LOC, NON, R4, ""),
    "10.1007/s10586-026-06138-1": (D, EMP, TRI, UNS, NON, R4, ""),
    "10.17148/ijireeice.2026.14433": (D, EMP, TRI, UNS, NON, R4, ""),
    "10.1145/3802012": (D, EMP, IR, UNS, TOOL, R4, ""),
    "10.1108/ijpcc-02-2025-0082": (D, EMP, TRI, LOC, NON, R4, ""),
    "10.28925/2663-4023.2026.32.1196": (D, EMP, TRI, CRS, NON, R4, ""),
    "10.32664/46rn3x55": (D, EMP, IR, CLD, NON, R4, ""),
    "10.9728/dcs.2026.27.8.2287": (D, EMP, MAL, LOC, NON, R4, ""),
    "10.1007/s44163-026-02058-6": (D, EMP, IR, UNS, TOOL, R4, ""),
    "10.23939/csn2026.02.331": (D, EMP, TRI, UNS, NON, R4, ""),
    "10.4018/ijssmet.427559": (D, EMP, IR, UNS, TOOL, R4, ""),
    "10.3390/sym18122042": (D, EMP, IR, LOC, NON, R4, ""),
    "10.12732/ijam.v38i5s.328": (D, EMP, IR, LOC, TOOL, R4, ""),
    "10.1145/3848419": (F, EMP, FLS, NA, TGT, R4, ""),
    "10.32628/ijsraiml2624121": (D, EMP, IR, UNS, TOOL, R4, ""),
    "10.1080/07366981.2026.2657583": (D, EMP, IR, LOC, NON, R4, ""),
    "10.67231/xet39b41": (D, EMP, IR, LOC, TOOL, R4, ""),
    "10.33411/ijist/2071": (F, EMP, FLS, NA, NON, R4, ""),
    "10.1007/s42452-026-08804-w": (D, EMP, TRI, UNS, NON, R4, ""),
    "10.55640/ijaair-v03i09-04": (D, EMP, IR, UNS, NON, R4, ""),
}

# Crossref deposits whose author records put the full name in a single field
AUTHOR_FIX = {
    "10.36948/ijfmr.2024.v06i06.31692": [("Talekar", "Akhilesh"), ("Patil", "Amruta"), ("Deore", "Pushkar"),
                                         ("Patil", "Pratik"), ("Mali", "Manisha")],
    "10.52783/jisem.v10i53s.10967": [("Radah", "Tarek")],
    "10.12732/ijam.v38i5s.328": [("Sharma", "Abhinav")],
    "10.32664/46rn3x55": [("Budi", "Febrian Sulistyo"), ("Pamekas", "Bondan Wahyu"), ("Setiawan", "Arif")],
    "10.17148/ijireeice.2026.14433": [("R.", "Praveen"), ("A. S.", "Krishna")],
}
KEY_FIX = {
    "10.17148/ijireeice.2026.14433": "praveen2026_conversational",
    "10.1109/tps-isa62245.2024.00053": "chernyshev2024_forensic",
}

OLD_SENSITIVITY = {
    "farber2025_scpaiscp": "domain_adjacent", "tian2026_gala": "domain_adjacent",
    "xu2025_enhancing": "short", "sudheer2026_least": "short",
    "hammar2026_a": "short", "sudheer2025_demo": "short",
}

FSIDI = "Forensic Science International: Digital Investigation"


def get_json(url, data=None, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            if getattr(e, "code", None) == 404:
                return None
            time.sleep(2 + 3 * i)
    raise RuntimeError(f"failed: {url}")


def recon_abstract(inv):
    if not inv:
        return ""
    pos = {}
    for w, ps in inv.items():
        for p in ps:
            pos[p] = w
    return " ".join(pos[i] for i in sorted(pos))


_VENUE_CANON = {}


def norm_venue(v):
    v = re.sub(r"\s+", " ", (v or "").strip())
    if re.fullmatch(r"Forensic Science International:? Digital Investigation", v, re.I):
        return FSIDI
    return _VENUE_CANON.setdefault(v.lower(), v)


def fetch_crossref(dois, cache):
    out = json.load(open(cache)) if os.path.exists(cache) else {}
    for d in dois:
        if d in out:
            continue
        j = get_json("https://api.crossref.org/works/" + urllib.parse.quote(d))
        out[d] = j["message"] if j else None
        time.sleep(0.2)
    json.dump(out, open(cache, "w"), indent=1, ensure_ascii=False)
    return out


def fetch_openalex(dois):
    """Reuse any same-date enrichment snapshot so that citation counts stay frozen at ENRICHMENT_DATE."""
    res = {}
    for fn in sorted(os.listdir(DATA)):
        if re.fullmatch(r"openalex_enrichment_\d+\.json", fn):
            snap = json.load(open(os.path.join(DATA, fn), encoding="utf-8"))
            if isinstance(snap, dict) and snap.get("enrichment_date") == ENRICHMENT_DATE:
                res.update({norm_doi(w["doi"]): w for w in snap["works"]})
    wanted = set(dois)
    res = {d: w for d, w in res.items() if d in wanted}
    dois = [d for d in dois if d not in res]
    for i in range(0, len(dois), 40):
        flt = "|".join("https://doi.org/" + d for d in dois[i:i + 40])
        url = ("https://api.openalex.org/works?per-page=50&filter="
               + urllib.parse.quote("doi:" + flt))
        for w in get_json(url)["results"]:
            res[norm_doi(w["doi"])] = w
        time.sleep(0.5)
    return res


def cr_year(m):
    for k in ("published-online", "published-print", "published", "issued"):
        p = (m.get(k) or {}).get("date-parts")
        if p and p[0] and p[0][0]:
            return int(p[0][0])
    return None


def bib_escape(s):
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = re.sub(r"<[^>]+>", "", s).replace("\xa0", " ")
    s = s.replace("&amp;", "&").replace("&", r"\&").replace("%", r"\%").replace("_", r"\_").replace("#", r"\#")
    return re.sub(r"\s+", " ", s).strip()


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


def main():
    old = list(csv.DictReader(open(os.path.join(DATA, "orthogonal_coding_matrix_100.csv"), encoding="utf-8")))
    old_dois = {norm_doi(r["DOI"]) for r in old}
    overlap = old_dois & set(NEW_CODING)
    assert not overlap, overlap

    new_dois = sorted(NEW_CODING)
    cr = fetch_crossref(new_dois, os.path.join(DATA, "crossref_additions.json"))
    missing = [d for d in new_dois if not cr.get(d)]
    assert not missing, f"DOIs without Crossref registration: {missing}"

    all_dois = sorted(old_dois | set(new_dois))
    oa = fetch_openalex(all_dois)
    with open(os.path.join(DATA, f"openalex_enrichment_{len(all_dois)}.json"), "w", encoding="utf-8") as f:
        json.dump({"enrichment_date": ENRICHMENT_DATE, "works": list(oa.values())}, f, ensure_ascii=False)

    sc_rows, wos_rows = load_scopus_wos()
    sw_abs = {}
    for r in sc_rows + wos_rows:
        d = norm_doi(r.get("DOI"))
        a = str(r.get("Abstract") or "").strip()
        if d and a and a.lower() not in ("[no abstract available]", "nan") and d not in sw_abs:
            sw_abs[d] = a

    # ---- new rows, BibTeX and DOI validation -------------------------------------------------
    keys = {r["BibKey"] for r in old}
    new_rows, bib_entries, validation = [], [], []
    for d in new_dois:
        m, w = cr[d], oa.get(d, {})
        direction, stype, subdom, loc, agentic, route, flag = NEW_CODING[d]
        authors = [a for a in (m.get("author") or []) if a.get("family") or a.get("name")]
        if d in AUTHOR_FIX:
            authors = [{"family": fa, "given": gi} for fa, gi in AUTHOR_FIX[d]]
        auth_str = "; ".join(f"{a.get('family') or a.get('name')}, {a.get('given', '')}".strip(", ") for a in authors)
        title = re.sub(r"\s+", " ", (m.get("title") or [w.get("title", "")])[0]).strip()
        oa_t = re.sub(r"\s+", " ", w.get("title") or "").strip()
        if oa_t.lower().startswith(title.lower()) and len(oa_t) > len(title) + 10:
            title = oa_t
        year = (w.get("publication_year") if route == R3 else None) or cr_year(m) or w.get("publication_year")
        key = KEY_FIX.get(d) or make_bibkey(auth_str, year, title, keys)
        keys.add(key)
        ctype = m.get("type")
        ptype = "journal-article" if ctype == "journal-article" else "proceedings-article"
        containers = m.get("container-title") or []
        venue = norm_venue(containers[0] if containers else ((w.get("primary_location") or {}).get("source") or {}).get("display_name", ""))

        countries, insts = set(), set()
        for au in w.get("authorships", []) or []:
            countries.update(au.get("countries") or [])
            for ins in au.get("institutions") or []:
                if ins.get("display_name"):
                    insts.add(ins["display_name"])
                if ins.get("country_code"):
                    countries.add(ins["country_code"])

        abs_src = "OpenAlex" if w.get("abstract_inverted_index") else ("WoS/Scopus" if d in sw_abs else "Title_Only")
        new_rows.append({
            "BibKey": key, "Year": str(year), "Pub_Type": ptype, "Title": title, "Venue": venue, "DOI": d,
            "Forensic_Direction": direction, "Study_Type": stype, "Subdomain": subdom,
            "Deployment_Locality": loc, "Agentic_Scope": agentic,
            "Crossref_Citations": str(m.get("is-referenced-by-count", 0)),
            "OpenAlex_Citations": str(w.get("cited_by_count", 0)),
            "OpenAlex_Countries": ";".join(sorted(countries)),
            "OpenAlex_Institutions": ";".join(sorted(insts)),
            "Abstract_Source": abs_src, "Source_DB": "Crossref" if route in (R1, R2) else ("WoS" if route == R3 else "OpenAlex"),
            "Inclusion_Route": route, "Sensitivity_Flag": flag,
        })

        etype = "article" if ptype == "journal-article" else "inproceedings"
        vf = "journal" if etype == "article" else "booktitle"
        fields = [
            ("author", " and ".join(
                f"{bib_escape(a.get('family') or a.get('name'))}, {bib_escape(a.get('given', ''))}".rstrip(", ")
                for a in authors)),
            ("title", "{" + bib_escape(title) + "}"),
            (vf, "{" + bib_escape(containers[-1] if etype == "inproceedings" and len(containers) > 1 else venue) + "}"),
            ("year", str(year)),
            ("doi", d),
            ("publisher", bib_escape(m.get("publisher", ""))),
            ("volume", bib_escape(m.get("volume", ""))),
            ("number", bib_escape(m.get("issue", ""))),
            ("pages", bib_escape(m.get("page", "")).replace("-", "--")),
        ]
        if etype == "inproceedings" and len(containers) > 1:
            fields.append(("series", "{" + bib_escape(containers[0]) + "}"))
        body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v)
        bib_entries.append(f"@{etype}{{{key},\n{body}\n}}\n")

        oa_title = w.get("title") or ""
        oa_auth = len(w.get("authorships") or [])
        validation.append({
            "BibKey": key, "DOI": d, "Route": route,
            "Crossref_Type": ctype, "Crossref_Year": cr_year(m), "OpenAlex_Year": w.get("publication_year"),
            "Year_Used": year,
            "Title_Similarity_CR_vs_OA": round(SequenceMatcher(None, title.lower(), oa_title.lower()).ratio(), 3) if oa_title else "",
            "Authors_Crossref": len(authors), "Authors_OpenAlex": oa_auth,
            "First_Author_Crossref": (authors[0].get("family") if authors else ""),
            "Container": " | ".join(containers),
        })

    allrows = []
    for r in old:
        r = dict(r)
        d = norm_doi(r["DOI"])
        w = oa.get(d)
        if w:
            r["OpenAlex_Citations"] = str(w.get("cited_by_count", 0))
        r["Venue"] = norm_venue(r["Venue"])
        r["Inclusion_Route"] = "R0_Database_Stream"
        r["Sensitivity_Flag"] = OLD_SENSITIVITY.get(r["BibKey"], "")
        allrows.append(r)
    allrows += new_rows
    allrows.sort(key=lambda r: (int(r["Year"]), r["BibKey"]))
    N = len(allrows)

    fn = list(allrows[0].keys())
    with open(os.path.join(DATA, f"orthogonal_coding_matrix_{N}.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=fn)
        wr.writeheader()
        wr.writerows(allrows)
    with open(os.path.join(DATA, "additions_bib_entries.bib"), "w", encoding="utf-8") as f:
        f.write(f"% {len(bib_entries)} studies added by the screening-validation round ({ENRICHMENT_DATE});\n")
        f.write("% metadata taken from the Crossref registration of each DOI.\n\n")
        f.write("\n".join(bib_entries))
    with open(os.path.join(DATA, "doi_validation_additions.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(validation[0].keys()))
        wr.writeheader()
        wr.writerows(validation)

    # ---- statistics ------------------------------------------------------------------------
    def is_emp_tool(r):
        return r["Forensic_Direction"] == D and r["Study_Type"] == EMP

    def early(r):
        return int(r["Year"]) <= 2025

    def struct(rows):
        emp = [r for r in rows if is_emp_tool(r)]
        lc = Counter(r["Deployment_Locality"] for r in emp)
        n = len(emp)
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

    def add_test(name, a, b, c, d, label_a, label_b):
        tests[name] = {"group1": f"{a}/{a + b}", "group2": f"{c}/{c + d}",
                       "pct1": round(100 * a / (a + b), 1), "pct2": round(100 * c / (c + d), 1),
                       "OR": round(odds_ratio(c, d, a, b), 2), "p": fisher_two_sided(a, b, c, d),
                       "labels": [label_a, label_b]}

    e, l = [r for r in allrows if early(r)], [r for r in allrows if not early(r)]
    add_test("axisB_by_period", sum(r["Forensic_Direction"] == F for r in e), sum(r["Forensic_Direction"] != F for r in e),
             sum(r["Forensic_Direction"] == F for r in l), sum(r["Forensic_Direction"] != F for r in l), "<=2025", "2026")
    add_test("journal_by_period", sum(r["Pub_Type"] == "journal-article" for r in e), sum(r["Pub_Type"] != "journal-article" for r in e),
             sum(r["Pub_Type"] == "journal-article" for r in l), sum(r["Pub_Type"] != "journal-article" for r in l), "<=2025", "2026")
    pj = [r for r in emp if r["Pub_Type"] != "journal-article"]
    jj = [r for r in emp if r["Pub_Type"] == "journal-article"]
    add_test("disclosure_by_pubtype", sum(r["Deployment_Locality"] != UNS for r in pj), sum(r["Deployment_Locality"] == UNS for r in pj),
             sum(r["Deployment_Locality"] != UNS for r in jj), sum(r["Deployment_Locality"] == UNS for r in jj), "proceedings", "journal")
    ee, le = [r for r in emp if early(r)], [r for r in emp if not early(r)]
    add_test("local_open_by_period", sum(r["Deployment_Locality"] in (LOC, CRS) for r in ee), sum(r["Deployment_Locality"] not in (LOC, CRS) for r in ee),
             sum(r["Deployment_Locality"] in (LOC, CRS) for r in le), sum(r["Deployment_Locality"] not in (LOC, CRS) for r in le), "<=2025", "2026")
    add_test("agentic_by_period", sum(r["Agentic_Scope"] != NON for r in e), sum(r["Agentic_Scope"] == NON for r in e),
             sum(r["Agentic_Scope"] != NON for r in l), sum(r["Agentic_Scope"] == NON for r in l), "<=2025", "2026")
    names = list(tests)
    for nme, adj in zip(names, holm([tests[k]["p"] for k in names])):
        tests[nme]["p_holm"] = adj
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

    # co-authorship graph from OpenAlex author identifiers
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    appearances, papers_by_author, names_by_id, single = 0, Counter(), {}, 0
    authors_per_paper = []
    for r in allrows:
        w = oa.get(norm_doi(r["DOI"]))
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
        authors_per_paper.append(len(ids))
        single += len(ids) == 1
        papers_by_author.update(ids)
        for x in ids:
            find(x)
        for x in ids[1:]:
            parent[find(x)] = find(ids[0])
    comps = Counter(find(x) for x in parent)
    comp_sizes = sorted(comps.values(), reverse=True)
    papers_by_comp = {}
    for r, n_auth in zip(allrows, authors_per_paper):
        w = oa.get(norm_doi(r["DOI"]))
        if w and w.get("authorships"):
            first = (w["authorships"][0].get("author") or {}).get("id")
            if first:
                papers_by_comp.setdefault(find(first), []).append(r["BibKey"])
    top_components = []
    for root, size in comps.most_common(3):
        members = [a for a in parent if find(a) == root]
        top_components.append({
            "size": size,
            "papers": sorted(papers_by_comp.get(root, [])),
            "lead_authors": [(names_by_id.get(a, a), papers_by_author[a])
                             for a in sorted(members, key=lambda a: -papers_by_author[a])[:5]],
        })

    cites = sorted(int(r["OpenAlex_Citations"]) for r in allrows)
    med = (cites[N // 2 - 1] + cites[N // 2]) / 2 if N % 2 == 0 else cites[N // 2]

    # keyword co-occurrence over titles + abstracts
    texts, abs_cov = {}, Counter()
    for r in allrows:
        d = norm_doi(r["DOI"])
        w = oa.get(d) or {}
        a = recon_abstract(w.get("abstract_inverted_index"))
        src = "openalex"
        if not a and d in sw_abs:
            a, src = sw_abs[d], "wos_scopus"
        if not a:
            src = "title_only"
        abs_cov[src] += 1
        texts[r["BibKey"]] = (r["Title"] + " . " + a).lower()
    hits = {k: {b for b, t in texts.items() if re.search(rx, t, re.I)} for k, (_, rx) in KEYWORD_VOCAB.items()}
    kw = {"vocabulary": {k: {"label": lab, "regex": rx} for k, (lab, rx) in KEYWORD_VOCAB.items()},
          "abstract_coverage": dict(abs_cov),
          "node_counts": {k: len(v) for k, v in hits.items()},
          "pairs": sorted(([a, b, len(hits[a] & hits[b])] for i, a in enumerate(hits) for b in list(hits)[i + 1:]),
                          key=lambda x: -x[2])}
    with open(os.path.join(DATA, f"keyword_cooccurrence_{N}.json"), "w", encoding="utf-8") as f:
        json.dump(kw, f, indent=1, ensure_ascii=False)

    sens_rows = [r for r in allrows if not r["Sensitivity_Flag"]]
    db_rows = [r for r in allrows if r["Inclusion_Route"] != R4]
    stats = {
        "N": N, "enrichment_date": ENRICHMENT_DATE,
        "routes": dict(Counter(r["Inclusion_Route"] for r in allrows)),
        "oa_doi_match": sum(1 for r in allrows if norm_doi(r["DOI"]) in oa),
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
        "top_venues": Counter(r["Venue"] for r in allrows).most_common(20),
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
                         "top_components": top_components,
                         "top_authors": [(names_by_id.get(a, a), c) for a, c in papers_by_author.most_common(12)]},
        "fisher_tests": tests,
        "structure_full": struct(allrows),
        "structure_sensitivity_flags": struct(sens_rows),
        "structure_database_stream_only": struct(db_rows),
        "sensitivity_flagged": [r["BibKey"] for r in allrows if r["Sensitivity_Flag"]],
    }
    with open(os.path.join(DATA, f"bibliometric_stats_{N}.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)
    print(json.dumps(stats, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
