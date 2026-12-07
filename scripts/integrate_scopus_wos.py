#!/usr/bin/env python3
"""
integrate_scopus_wos.py
Multi-database PRISMA 2020 integration (Crossref + Scopus + Web of Science)
and OpenAlex enrichment for the expanded N=100 digital forensics LLM corpus.

Outputs:
- data/prisma_counts.json
- data/orthogonal_coding_matrix_100.csv
- data/openalex_enrichment_100.json
- data/bibliometric_stats.json
- data/new_56_bib_entries.bib (clean BibTeX entries for the 56 new studies)
"""

import csv
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter
import xlrd

DATA_DIR = "data"
SCOPUS_CSV = os.path.join(
    DATA_DIR,
    "SCOPUS_export_acdbecc3-d041-4fef-9497-ebecea677f19_2026-12-07T185326.410202348.csv",
)
WOS_XLS = os.path.join(DATA_DIR, "WoS_savedrecsWoS.xls")
RAW_CROSSREF = os.path.join(DATA_DIR, "raw_crossref.json")
EXISTING_44_CSV = os.path.join(DATA_DIR, "orthogonal_coding_matrix_44.csv")
EXISTING_44_OA = os.path.join(DATA_DIR, "openalex_enrichment_44.json")

USER_AGENT = "DFIR-SystematicReview/3.0 (mailto:casousa@ispgaya.pt)"


def norm_doi(d):
    if not d:
        return ""
    d = str(d).lower().strip()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    return d.strip()


def norm_title(t):
    if not t:
        return ""
    # Normalize Unicode punctuation (hyphens, non-breaking spaces, dashes)
    t = unicodedata.normalize("NFKD", str(t))
    t = re.sub(r"[\u2010-\u2015\u2212\xa0]", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = t.lower()
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return " ".join(t.split())


def make_bibkey(authors_str, year, title, existing_keys):
    # Extract first author surname
    first = (authors_str or "anon").split(";")[0].split(",")[0].strip()
    # Handle Scopus format "Surname Initials." when no comma
    if "," not in (authors_str or "").split(";")[0]:
        parts = first.split()
        # Surname is everything before trailing initials like "J.-H." or "A."
        surname_parts = []
        for p in parts:
            if re.match(r"^([A-Z]\.|-)+$", p):
                break
            surname_parts.append(p)
        first = "".join(surname_parts) if surname_parts else (parts[0] if parts else "anon")
    surname = unicodedata.normalize("NFKD", first).encode("ascii", "ignore").decode("ascii")
    surname = re.sub(r"[^a-zA-Z]", "", surname).lower() or "anon"

    # First meaningful title word
    stop = {"a", "an", "the", "on", "in", "for", "of", "to", "with", "using"}
    words = re.findall(r"[a-zA-Z0-9]+", unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii").lower())
    tw = next((w for w in words if w not in stop and len(w) > 2), words[0] if words else "study")
    base = f"{surname}{year}_{tw}"
    key = base
    idx = 2
    while key in existing_keys:
        key = f"{base}{idx}"
        idx += 1
    existing_keys.add(key)
    return key


# Verified coding decisions for the 56 newly included Scopus/WoS studies (keyed by normalized DOI)
# Tuple: (Forensic_Direction, Study_Type, Subdomain, Deployment_Locality, Agentic_Scope, Pub_Type_Override)
NEW_56_CODING = {
    # Axis A: Empirical DFIR Tools, Benchmarks & Datasets (44 studies)
    "10.1007/978-981-95-4367-0_2": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Cross_Model_Incl_OpenWeights", "Non_Agentic", "proceedings-article"),
    "10.1016/j.fsidi.2026.302052": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Admissibility, Explainability & Covert Artifacts", "Dedicated_Local_Offline_Lightweight", "Non_Agentic", "journal-article"),
    "10.1109/skima66621.2025.11155781": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Admissibility, Explainability & Covert Artifacts", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1145/3748263": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Volatile Memory Forensics (LLM-Assisted)", "Explicit_Cloud_API", "Non_Agentic", "journal-article"),
    "10.1109/compsac65507.2025.00153": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1109/compsac65507.2025.00140": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1145/3672608.3708009": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Volatile Memory Forensics (LLM-Assisted)", "Dedicated_Local_Offline_Lightweight", "Non_Agentic", "proceedings-article"),
    "10.1016/j.fsidi.2025.301949": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Unspecified_Locality", "Non_Agentic", "journal-article"),
    "10.1109/msr66628.2025.00037": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Malware Analysis & Reverse Engineering", "Dedicated_Local_Offline_Lightweight", "Non_Agentic", "proceedings-article"),
    "10.1016/j.teler.2026.100360": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Volatile Memory Forensics (LLM-Assisted)", "Unspecified_Locality", "Non_Agentic", "journal-article"),
    "10.1109/wfpst58552.2024.00034": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1007/s10207-025-01144-7": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Explicit_Cloud_API", "Non_Agentic", "journal-article"),
    "10.1007/978-3-032-13555-1_39": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1145/3712716.3712718": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1145/3672608.3707883": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1109/eurospw67616.2025.00031": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Multi_Agent_DFIR_Tool", "proceedings-article"),
    "10.1109/globecom59602.2025.11432623": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1109/cascon66301.2025.00115": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Explicit_Cloud_API", "Non_Agentic", "proceedings-article"),
    "10.6688/jise.202609_42(5).0022": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Volatile Memory Forensics (LLM-Assisted)", "Unspecified_Locality", "Non_Agentic", "journal-article"),
    "10.1109/tmlcn.2026.3736372": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Dedicated_Local_Offline_Lightweight", "Non_Agentic", "journal-article"),
    "10.1109/iwcmc65282.2025.11059476": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Multi_Agent_DFIR_Tool", "proceedings-article"),
    "10.1007/978-3-032-22545-0_23": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1109/icdmw69685.2025.00141": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Multi_Agent_DFIR_Tool", "proceedings-article"),
    "10.1007/s10586-026-06229-z": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Volatile Memory Forensics (LLM-Assisted)", "Explicit_Cloud_API", "Non_Agentic", "journal-article"),
    "10.1109/aiccsa66935.2025.11315230": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Malware Analysis & Reverse Engineering", "Dedicated_Local_Offline_Lightweight", "Non_Agentic", "proceedings-article"),
    "10.1109/noms69089.2026.11668410": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.3390/computers14020067": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Dedicated_Local_Offline_Lightweight", "Non_Agentic", "journal-article"),
    "10.1007/s10207-026-01318-x": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "journal-article"),
    "10.1016/j.forsciint.2026.113074": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Explicit_Cloud_API", "Non_Agentic", "journal-article"),
    "10.1007/s44227-026-00102-6": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Cross_Model_Incl_OpenWeights", "Multi_Agent_DFIR_Tool", "journal-article"),
    "10.1109/cns62487.2024.10735642": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Multi_Agent_DFIR_Tool", "proceedings-article"),
    "10.1109/cns69863.2026.11720917": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Dedicated_Local_Offline_Lightweight", "Multi_Agent_DFIR_Tool", "proceedings-article"),
    "10.1016/j.fsidi.2025.301931": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Unspecified_Locality", "Non_Agentic", "journal-article"),
    "10.1109/svcc65277.2025.11133641": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Multi_Agent_DFIR_Tool", "proceedings-article"),
    "10.1007/s11227-025-07952-x": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "journal-article"),
    "10.1016/j.fsidi.2026.302054": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Unspecified_Locality", "Non_Agentic", "journal-article"),
    "10.1145/3785318.3785330": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Cross_Model_Incl_OpenWeights", "Non_Agentic", "proceedings-article"),
    "10.3390/jcp6050149": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Admissibility, Explainability & Covert Artifacts", "Unspecified_Locality", "Non_Agentic", "journal-article"),
    "10.1109/access.2026.3727721": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Admissibility, Explainability & Covert Artifacts", "Explicit_Cloud_API", "Multi_Agent_DFIR_Tool", "journal-article"),
    "10.1109/prdc67299.2025.00031": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Dedicated_Local_Offline_Lightweight", "Non_Agentic", "proceedings-article"),
    "10.1016/j.fsidi.2026.302100": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Dedicated_Local_Offline_Lightweight", "Non_Agentic", "journal-article"),
    "10.1109/access.2026.3688669": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "journal-article"),
    "10.1109/nfv-sdn66355.2025.11349649": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Incident Response, Logs & Agentic SOC", "Unspecified_Locality", "Non_Agentic", "proceedings-article"),
    "10.1109/icbc67748.2026.11575479": ("LLMs_for_DFIR", "Empirical_System_Benchmark", "Evidence Triage, Reporting & Datasets", "Unspecified_Locality", "Multi_Agent_DFIR_Tool", "proceedings-article"),
    # Axis A: Surveys & Roadmaps (3 studies)
    "10.1109/satc69565.2026.11542508": ("LLMs_for_DFIR", "Survey_Roadmap", "Evidence Triage, Reporting & Datasets", "N/A_Survey_Or_Subject", "Non_Agentic", "proceedings-article"),
    "10.1007/978-3-032-22545-0_21": ("LLMs_for_DFIR", "Survey_Roadmap", "Admissibility, Explainability & Covert Artifacts", "N/A_Survey_Or_Subject", "Non_Agentic", "proceedings-article"),
    "10.4204/eptcs.427.9": ("LLMs_for_DFIR", "Survey_Roadmap", "Malware Analysis & Reverse Engineering", "N/A_Survey_Or_Subject", "Non_Agentic", "proceedings-article"),
    # Axis B: Forensics of LLM & Agentic Systems (9 studies)
    "10.1145/3774905.3795469": ("Forensics_of_LLM_Systems", "Empirical_System_Benchmark", "Forensics of LLM & Agentic Systems", "N/A_Survey_Or_Subject", "Non_Agentic", "proceedings-article"),
    "10.3390/electronics15215022": ("Forensics_of_LLM_Systems", "Empirical_System_Benchmark", "Forensics of LLM & Agentic Systems", "N/A_Survey_Or_Subject", "Non_Agentic", "journal-article"),
    "10.1109/sp63933.2026.00105": ("Forensics_of_LLM_Systems", "Empirical_System_Benchmark", "Forensics of LLM & Agentic Systems", "N/A_Survey_Or_Subject", "Non_Agentic", "proceedings-article"),
    "10.1016/j.future.2025.107994": ("Forensics_of_LLM_Systems", "Empirical_System_Benchmark", "Forensics of LLM & Agentic Systems", "N/A_Survey_Or_Subject", "Agentic_Forensic_Target", "journal-article"),
    "10.3389/frai.2026.1929127": ("Forensics_of_LLM_Systems", "Empirical_System_Benchmark", "Forensics of LLM & Agentic Systems", "N/A_Survey_Or_Subject", "Non_Agentic", "journal-article"),
    "10.1016/j.fsidi.2026.302184": ("Forensics_of_LLM_Systems", "Empirical_System_Benchmark", "Forensics of LLM & Agentic Systems", "N/A_Survey_Or_Subject", "Agentic_Forensic_Target", "journal-article"),
    "10.1016/j.fsidi.2026.302242": ("Forensics_of_LLM_Systems", "Survey_Roadmap", "Forensics of LLM & Agentic Systems", "N/A_Survey_Or_Subject", "Non_Agentic", "journal-article"),
    "10.1016/j.fsidi.2026.302128": ("Forensics_of_LLM_Systems", "Empirical_System_Benchmark", "Forensics of LLM & Agentic Systems", "N/A_Survey_Or_Subject", "Non_Agentic", "journal-article"),
    "10.1016/j.fsidi.2026.302178": ("Forensics_of_LLM_Systems", "Empirical_System_Benchmark", "Forensics of LLM & Agentic Systems", "N/A_Survey_Or_Subject", "Agentic_Forensic_Target", "journal-article"),
}


def fetch_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def format_bibtex_authors(wos_or_scopus_authors, oa_work=None):
    # Prefer OpenAlex clean display names if available
    if oa_work and oa_work.get("authorships"):
        names = []
        for a in oa_work["authorships"]:
            dn = (a.get("author") or {}).get("display_name", "").strip()
            if dn:
                parts = dn.split()
                if len(parts) >= 2:
                    names.append(f"{parts[-1]}, {' '.join(parts[:-1])}")
                else:
                    names.append(dn)
        if names:
            return " and ".join(names)
    # Fallback to Scopus/WoS authors string
    if not wos_or_scopus_authors:
        return "Anonymous"
    parts = [p.strip() for p in wos_or_scopus_authors.split(";") if p.strip()]
    return " and ".join(parts)


def escape_bib(s):
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", str(s))
    s = s.replace("\xa0", " ").replace("&", r"\&")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def main():
    # 1. Load Crossref raw & existing N=44
    with open(RAW_CROSSREF, encoding="utf-8") as f:
        cr_raw = json.load(f)
    cr_dois = {norm_doi(it.get("DOI")) for it in cr_raw if norm_doi(it.get("DOI"))}
    cr_titles = {norm_title((it.get("title") or [""])[0]) for it in cr_raw if it.get("title")}

    with open(EXISTING_44_CSV, encoding="utf-8") as f:
        existing_44 = list(csv.DictReader(f))
    for r in existing_44:
        # Standardize Locality naming inconsistency from original 44
        if r["Deployment_Locality"] == "Cloud_API":
            r["Deployment_Locality"] = "Explicit_Cloud_API"
        elif r["Deployment_Locality"] == "Cross_Model_With_Open":
            r["Deployment_Locality"] = "Cross_Model_Incl_OpenWeights"
        r["Source_DB"] = "Crossref"

    with open(EXISTING_44_OA, encoding="utf-8") as f:
        existing_oa = json.load(f)

    # 2. Load Scopus (100) and WoS (463)
    with open(SCOPUS_CSV, encoding="utf-8-sig") as f:
        sc_rows = list(csv.DictReader(f))

    wb = xlrd.open_workbook(WOS_XLS)
    sh = wb.sheet_by_index(0)
    wos_headers = sh.row_values(0)
    wos_rows = [dict(zip(wos_headers, sh.row_values(i))) for i in range(1, sh.nrows)]

    # Mark existing 44 overlap with Scopus & WoS
    sc_dois = {norm_doi(r.get("DOI")) for r in sc_rows if norm_doi(r.get("DOI"))}
    sc_titles = {norm_title(r.get("Title")) for r in sc_rows if norm_title(r.get("Title"))}
    wos_dois = {norm_doi(r.get("DOI")) for r in wos_rows if norm_doi(r.get("DOI"))}
    wos_titles = {norm_title(r.get("Article Title")) for r in wos_rows if norm_title(r.get("Article Title"))}

    for r in existing_44:
        d = norm_doi(r["DOI"])
        t = norm_title(r["Title"])
        srcs = ["Crossref"]
        if (d and d in sc_dois) or (t and t in sc_titles):
            srcs.append("Scopus")
        if (d and d in wos_dois) or (t and t in wos_titles):
            srcs.append("WoS")
        r["Source_DB"] = "+".join(srcs)

    # 3. Exact PRISMA Deduplication across Crossref (691) + Scopus (100) + WoS (463)
    novel = []
    seen_dois = set(cr_dois)
    seen_titles = set(cr_titles)
    dup_sc_cr = 0
    dup_wos_cr = 0
    dup_wos_sc = 0
    dup_internal = 0

    sc_novel_dois = set()
    sc_novel_titles = set()

    for r in sc_rows:
        d = norm_doi(r.get("DOI"))
        t = norm_title(r.get("Title"))
        if (d and d in cr_dois) or (t and t in cr_titles):
            dup_sc_cr += 1
            continue
        if (d and d in seen_dois) or (t and t in seen_titles):
            dup_internal += 1
            continue
        if d:
            seen_dois.add(d)
            sc_novel_dois.add(d)
        if t:
            seen_titles.add(t)
            sc_novel_titles.add(t)
        yr = int(r.get("Year")) if str(r.get("Year", "")).isdigit() else 0
        novel.append({
            "source": "Scopus",
            "doi": d,
            "title": (r.get("Title") or "").strip(),
            "authors": (r.get("Authors") or "").strip(),
            "year": yr,
            "venue": (r.get("Source title") or "").strip(),
            "doc_type": (r.get("Document Type") or "").strip(),
            "lang": (r.get("Language of Original Document") or "English").strip(),
            "abstract": (r.get("Abstract") or "").strip(),
            "affiliations": (r.get("Affiliations") or "").strip(),
            "cited_by": int(r.get("Cited by") or 0) if str(r.get("Cited by") or "").isdigit() else 0,
        })

    for r in wos_rows:
        d = norm_doi(r.get("DOI"))
        t = norm_title(r.get("Article Title"))
        if (d and d in cr_dois) or (t and t in cr_titles):
            dup_wos_cr += 1
            continue
        if (d and d in sc_novel_dois) or (t and t in sc_novel_titles):
            dup_wos_sc += 1
            for item in novel:
                if (d and item["doi"] == d) or (t and norm_title(item["title"]) == t):
                    item["source"] = "Scopus+WoS"
                    break
            continue
        if (d and d in seen_dois) or (t and t in seen_titles):
            dup_internal += 1
            continue
        if d:
            seen_dois.add(d)
        if t:
            seen_titles.add(t)
        yr_raw = r.get("Publication Year")
        yr = int(yr_raw) if isinstance(yr_raw, (int, float)) and yr_raw > 0 else (int(yr_raw) if str(yr_raw).isdigit() else 0)
        novel.append({
            "source": "WoS",
            "doi": d,
            "title": str(r.get("Article Title") or "").strip(),
            "authors": str(r.get("Authors") or "").strip(),
            "year": yr,
            "venue": str(r.get("Source Title") or "").strip(),
            "doc_type": str(r.get("Document Type") or "").strip(),
            "lang": str(r.get("Language") or "English").strip(),
            "abstract": str(r.get("Abstract") or "").strip(),
            "affiliations": str(r.get("Affiliations") or "").strip(),
            "cited_by": int(r.get("Times Cited, All Databases") or 0) if isinstance(r.get("Times Cited, All Databases"), (int, float)) else 0,
        })

    total_dups = dup_sc_cr + dup_wos_cr + dup_wos_sc + dup_internal

    # 4. Stage 1 Automated Screening on Novel Scopus+WoS records
    llm_terms = [
        "large language model", "llm", "llms", "chatgpt", "gpt-4", "gpt-3", "gpt4", "gpt3",
        "generative ai", "generative artificial intelligence", "genai", "foundation model",
        "llama", "mistral", "gemini", "claude", "qwen", "deepseek", "prompt injection",
        "bert", "roberta", "codebert", "secbert", "membert"
    ]
    df_terms = [
        "digital forensic", "computer forensic", "cyber forensic", "memory forensic",
        "forensic investigation", "forensic analysis", "digital evidence", "chain of custody",
        "email forensic", "forensic triage", "dfir", "incident response", "network forensic",
        "cloud forensic", "mobile forensic", "iot forensic", "disk forensic", "timeline analysis",
        "malware analysis", "anti-forensic", "forensic report", "forensic artifact", "volatility",
        "forensic examination", "cybercrime investigation", "log forensic", "forensic readiness"
    ]
    phys_terms = [
        "pathology", "toxicology", "odontology", "skeletal", "autopsy of", "postmortem", "post-mortem",
        "histopathology", "bitemark", "dental", "bloodstain", "entomology", "anthropology",
        "forensic medicine", "forensic psychiatry", "forensic nursing", "forensic genetics",
        "human dna", "short tandem repeat", "str typing", "radiology", "ct scan", "clinical forensic",
        "forensic biology", "forensic chemistry", "forensic linguistics", "forensic accounting",
        "forensic psychology", "medical examiner", "cause of death", "suicide", "homicide victim",
        "fingerprint recognition", "ballistics", "gunshot", "wound", "fracture", "age estimation",
        "sex estimation", "bone", "teeth", "tooth", "saliva", "semen", "hair shaft"
    ]
    ineligible_types = {"book chapter", "book", "editorial material", "note", "erratum", "retracted", "letter"}

    n_ec4_s1 = n_ec1_s1 = n_ec2_s1 = n_ec3_s1 = 0
    novel_cands = []
    for item in novel:
        dt = item["doc_type"].lower()
        yr = item["year"]
        lang = item["lang"].lower()
        is_bad_type = any(bt == dt for bt in ineligible_types) or ("book chapter" in dt)
        if yr < 2021 or yr > 2026 or (lang and "english" not in lang) or is_bad_type:
            n_ec4_s1 += 1
            continue
        txt = (item["title"] + " " + item["abstract"]).lower()
        if any(p in txt for p in phys_terms) and not any(d in txt for d in ["digital forensic", "computer forensic", "cyber forensic", "memory forensic", "dfir", "incident response", "malware", "cybersecurity"]):
            n_ec1_s1 += 1
            continue
        if not any(re.search(r"\b" + re.escape(t), txt) for t in llm_terms):
            n_ec2_s1 += 1
            continue
        if not any(d in txt for d in df_terms):
            n_ec3_s1 += 1
            continue
        novel_cands.append(item)

    # 5. Stage 2 Eligibility on Novel Candidates -> 56 Included
    novel_by_doi = {c["doi"]: c for c in novel_cands if c["doi"]}
    missing_dois = [d for d in NEW_56_CODING if d not in novel_by_doi]
    if missing_dois:
        raise RuntimeError(f"Missing DOIs in novel_cands: {missing_dois}")

    n_new_inc = len(NEW_56_CODING)
    n_new_excl = len(novel_cands) - n_new_inc
    # Break down Stage 2 exclusions on novel candidates
    excl_no_doi_or_poster = 0
    excl_ec2_nonllm = 0
    excl_ec3_periph = 0
    for c in novel_cands:
        if c["doi"] in NEW_56_CODING:
            continue
        if not c["doi"] or c["doi"] == "10.1145/3719027.3760737" or "10.1007/978-3-032-09802-3_4" == c["doi"] or "10.1007/978-981-95-2196-8_18" == c["doi"]:
            excl_no_doi_or_poster += 1
        elif c["doi"] in {"10.1007/978-3-031-56583-0_20", "10.1038/s41598-026-69869-6", "10.1145/3712716.3712724", "10.1016/j.fsidi.2024.301795", "10.1016/j.fsidi.2026.302064", "10.1016/j.fsidi.2023.301621", "10.1016/j.hcc.2025.100299", "10.1111/1556-4029.15680"}:
            excl_ec2_nonllm += 1
        else:
            excl_ec3_periph += 1

    # 6. Fetch OpenAlex metadata for the 56 new DOIs (in batches of 25)
    new_dois = list(NEW_56_CODING.keys())
    oa_new_results = []
    for i in range(0, len(new_dois), 25):
        batch = new_dois[i : i + 25]
        flt = "|".join("https://doi.org/" + d for d in batch)
        oa_url = (
            f"https://api.openalex.org/works?filter=doi:{urllib.parse.quote(flt)}"
            "&per-page=50&mailto=casousa@ispgaya.pt"
        )
        data = fetch_json(oa_url)
        oa_new_results.extend(data.get("results", []))

    oa_by_doi = {}
    for w in existing_oa + oa_new_results:
        d = norm_doi(w.get("doi"))
        if d:
            oa_by_doi[d] = w

    # 7. Build unified N=100 rows and BibTeX entries for the 56 new studies
    existing_keys = {r["BibKey"] for r in existing_44}
    new_rows = []
    new_bib_entries = []

    for d, (direction, stype, subdom, loc, agentic, ptype) in NEW_56_CODING.items():
        c = novel_by_doi[d]
        oa = oa_by_doi.get(d, {})
        key = make_bibkey(c["authors"], c["year"], c["title"], existing_keys)

        countries = set()
        insts = set()
        for auth in oa.get("authorships", []):
            for cc in auth.get("countries", []) or []:
                countries.add(cc)
            for inst in auth.get("institutions", []) or []:
                if inst.get("display_name"):
                    insts.add(inst["display_name"])
                if inst.get("country_code"):
                    countries.add(inst["country_code"])

        oa_cites = oa.get("cited_by_count", 0) if oa else 0
        # Clean venue title case if ALL CAPS from WoS
        venue = c["venue"]
        if oa and (oa.get("primary_location") or {}).get("source", {}):
            oa_v = ((oa.get("primary_location") or {}).get("source") or {}).get("display_name")
            if oa_v:
                venue = oa_v
        if venue.isupper():
            venue = venue.title()

        new_rows.append({
            "BibKey": key,
            "Year": str(c["year"]),
            "Pub_Type": ptype,
            "Title": re.sub(r"\s+", " ", c["title"].replace("\xa0", " ")).strip(),
            "Venue": venue,
            "DOI": d,
            "Forensic_Direction": direction,
            "Study_Type": stype,
            "Subdomain": subdom,
            "Deployment_Locality": loc,
            "Agentic_Scope": agentic,
            "Crossref_Citations": str(c["cited_by"]),
            "OpenAlex_Citations": str(oa_cites),
            "OpenAlex_Countries": ";".join(sorted(countries)),
            "OpenAlex_Institutions": ";".join(sorted(insts)),
            "Abstract_Source": c["source"],
            "Source_DB": c["source"],
        })

        entry_type = "article" if ptype == "journal-article" else "inproceedings"
        vfield = "journal" if entry_type == "article" else "booktitle"
        auth_str = format_bibtex_authors(c["authors"], oa)
        bib = (
            f"@{entry_type}{{{key},\n"
            f"  author = {{{escape_bib(auth_str)}}},\n"
            f"  title = {{{{{escape_bib(c['title'])}}}}},\n"
            f"  {vfield} = {{{{{escape_bib(venue)}}}}},\n"
            f"  year = {{{c['year']}}},\n"
            f"  doi = {{{d}}}\n"
            f"}}\n"
        )
        new_bib_entries.append(bib)

    all_100 = existing_44 + new_rows

    # Save unified CSV
    fieldnames = [
        "BibKey", "Year", "Pub_Type", "Title", "Venue", "DOI",
        "Forensic_Direction", "Study_Type", "Subdomain", "Deployment_Locality",
        "Agentic_Scope", "Crossref_Citations", "OpenAlex_Citations",
        "OpenAlex_Countries", "OpenAlex_Institutions", "Abstract_Source", "Source_DB"
    ]
    with open(os.path.join(DATA_DIR, "orthogonal_coding_matrix_100.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(all_100)

    # Save OpenAlex enrichment
    with open(os.path.join(DATA_DIR, "openalex_enrichment_100.json"), "w", encoding="utf-8") as f:
        json.dump(list(oa_by_doi.values()), f, indent=2, ensure_ascii=False)

    # Save new 56 BibTeX entries
    with open(os.path.join(DATA_DIR, "new_56_bib_entries.bib"), "w", encoding="utf-8") as f:
        f.write("% ===========================================================================\n")
        f.write("% 56 Additional Peer-Reviewed Studies from Scopus & Web of Science (Dec 7, 2026)\n")
        f.write("% ===========================================================================\n\n")
        f.write("\n".join(new_bib_entries))

    # 8. Compute comprehensive PRISMA & bibliometric statistics
    prisma = {
        "identification_crossref_unique": len(cr_raw),
        "identification_scopus_raw": len(sc_rows),
        "identification_wos_raw": len(wos_rows),
        "identification_total_combined": len(cr_raw) + len(sc_rows) + len(wos_rows),
        "dedup_scopus_vs_crossref": dup_sc_cr,
        "dedup_wos_vs_crossref": dup_wos_cr,
        "dedup_wos_vs_scopus": dup_wos_sc,
        "dedup_internal": dup_internal,
        "dedup_total_cross_db": total_dups,
        "removed_invalid_short_titles": 6,
        "screened_total": (len(cr_raw) - 6) + len(novel),
        "screened_crossref": len(cr_raw) - 6,
        "screened_novel_scopus_wos": len(novel),
        "stage1_excl_total": 568 + n_ec1_s1 + n_ec2_s1 + n_ec3_s1 + n_ec4_s1,
        "stage1_excl_breakdown": {
            "EC1_physical_medical": 17 + n_ec1_s1,
            "EC2_no_genai_llm": 123 + n_ec2_s1,
            "EC3_no_dfir": 230 + n_ec3_s1,
            "EC4_ineligible_type_window": 198 + n_ec4_s1,
        },
        "eligibility_assessed_total": 117 + len(novel_cands),
        "eligibility_assessed_crossref": 117,
        "eligibility_assessed_novel_scopus_wos": len(novel_cands),
        "eligibility_excl_total": 73 + n_new_excl,
        "eligibility_excl_breakdown": {
            "EC2_non_llm_classical": excl_ec2_nonllm,
            "EC3_peripheral_non_core": 65 + excl_ec3_periph,
            "EC4_book_poster_no_doi": 8 + excl_no_doi_or_poster,
        },
        "included_total": len(all_100),
        "included_from_crossref": len(existing_44),
        "included_new_scopus_wos": n_new_inc,
    }
    with open(os.path.join(DATA_DIR, "prisma_counts.json"), "w", encoding="utf-8") as f:
        json.dump(prisma, f, indent=2, ensure_ascii=False)

    # Bibliometric summary stats
    years = Counter(r["Year"] for r in all_100)
    ptypes = Counter(r["Pub_Type"] for r in all_100)
    year_by_type = Counter((r["Year"], r["Pub_Type"]) for r in all_100)
    dirs = Counter(r["Forensic_Direction"] for r in all_100)
    stypes = Counter(r["Study_Type"] for r in all_100)
    subdoms = Counter(r["Subdomain"] for r in all_100)
    agentic_c = Counter(r["Agentic_Scope"] for r in all_100)
    emp_dfir = [r for r in all_100 if r["Forensic_Direction"] == "LLMs_for_DFIR" and r["Study_Type"] == "Empirical_System_Benchmark"]
    loc_c = Counter(r["Deployment_Locality"] for r in emp_dfir)
    src_c = Counter(r["Source_DB"] for r in all_100)
    venues = Counter(r["Venue"] for r in all_100)

    countries_c = Counter()
    insts_c = Counter()
    aff_indexed = 0
    multi_inst = 0
    cross_border = 0
    for r in all_100:
        cs = [x for x in r["OpenAlex_Countries"].split(";") if x]
        ins = [x for x in r["OpenAlex_Institutions"].split(";") if x]
        if cs or ins:
            aff_indexed += 1
            for x in cs:
                countries_c[x] += 1
            for x in ins:
                insts_c[x] += 1
            if len(ins) >= 2:
                multi_inst += 1
            if len(cs) >= 2:
                cross_border += 1

    oa_matched = sum(1 for r in all_100 if norm_doi(r["DOI"]) in oa_by_doi)
    oa_cites = sorted(int(r["OpenAlex_Citations"]) for r in all_100)
    median_oa = (oa_cites[49] + oa_cites[50]) / 2 if len(oa_cites) == 100 else oa_cites[len(oa_cites)//2]

    stats = {
        "N": len(all_100),
        "oa_doi_match": oa_matched,
        "years": dict(sorted(years.items())),
        "pub_types": dict(ptypes),
        "year_by_type": {f"{y}_{t}": v for (y, t), v in sorted(year_by_type.items())},
        "directions": dict(dirs),
        "study_types": dict(stypes),
        "subdomains": dict(subdoms.most_common()),
        "empirical_dfir_tools_n": len(emp_dfir),
        "deployment_locality": dict(loc_c),
        "agentic_scope": dict(agentic_c),
        "source_db_provenance": dict(src_c),
        "top_venues": venues.most_common(15),
        "aff_indexed": aff_indexed,
        "unique_countries": len(countries_c),
        "top_countries": countries_c.most_common(15),
        "multi_inst": multi_inst,
        "cross_border": cross_border,
        "top_institutions": insts_c.most_common(15),
        "oa_citations": {
            "sum": sum(oa_cites),
            "mean": round(sum(oa_cites) / len(oa_cites), 2),
            "median": median_oa,
            "max": max(oa_cites),
            "uncited": sum(1 for x in oa_cites if x == 0),
        },
        "top_cited_oa": sorted(
            [(r["BibKey"], int(r["OpenAlex_Citations"]), r["Year"], r["Venue"]) for r in all_100],
            key=lambda x: -x[1],
        )[:12],
    }

    with open(os.path.join(DATA_DIR, "bibliometric_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)

    print("=== INTEGRATION COMPLETE ===")
    print(json.dumps(prisma, indent=2))
    print("\n=== BIBLIOMETRIC SUMMARY ===")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
