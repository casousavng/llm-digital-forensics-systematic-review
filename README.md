# Large Language Models in Digital Forensics: PRISMA 2020 Replication Package

Public replication repository accompanying the IEEE systematic review and bibliometric analysis:

> **Carlos André Sousa**, *"Large Language Models in Digital Forensics: Capabilities, Custody, and Evidentiary Risks,"* M.Sc. in Cybersecurity and Computer Systems Auditing, Polytechnic Institute of Gaya (ISPGAYA), 2026/2027.

## Repository Contents

- `latex/` — Complete IEEEtran journal LaTeX manuscript (`main.tex`, `sections/*.tex`, native TikZ `figures/*.tex`, `references.bib`, and compiled 22-page `main.pdf`).
- `data/raw_crossref.json` — Crossref REST API bibliographic snapshot executed on **November 10, 2026** across 28 keyword query inputs (`rows=35`, 2021–2026; 691 unique records after in-harvest deduplication).
- `data/orthogonal_coding_matrix_100.csv` — Complete decoupled orthogonal coding matrix for the $N=100$ multi-database core corpus (Crossref + Scopus + Web of Science; Direction, Study Type, 6 Subdomains, Deployment Locality verified via 100/100 abstracts and 26 OA full texts, Agentic Scope, citations, countries, and institutions).
- `data/openalex_enrichment_100.json` — OpenAlex metadata cross-validation and enrichment (**99/100 DOI match**, 98% OpenAlex affiliation coverage, citation counts as of December 7, 2026).
- `data/qa_audit_oa_empirical_26.csv` — Full-text forensic quality appraisal (QA1–QA4) across all directly accessible open-access empirical PDFs ($n=26$ of 90 empirical studies, 28.9%).
- `data/prisma_counts.json` & `data/bibliometric_stats.json` — Complete multi-database PRISMA 2020 flow counts (`1,254 -> 1,179 -> 308 -> N=100`) and bibliometric summary metrics.
- `scripts/` — Python harvesting (`harvest_and_screen.py`), multi-database Scopus/WoS integration (`integrate_scopus_wos.py`), OpenAlex enrichment (`enrich_openalex_and_audit.py`), and LaTeX compilation (`compile.sh`).

## Key Summary Metrics ($N=100$)

| Indicator | Value |
| :--- | :--- |
| Multi-Database Identified / Screened | 1,254 identified (691 Crossref + 100 Scopus + 463 WoS) / 1,179 screened |
| Validated Core Corpus ($N$) | 100 (48 journal articles, 52 archival proceedings; 44 Crossref + 56 novel Scopus/WoS) |
| Temporal Surge (2025–2026 YTD, Dec 7) | 91.0% ($n=91$; journal maturation in 2026: Fisher $p=0.0483$) |
| OpenAlex DOI / Abstract Coverage | 99/100 (99.0%) DOI match / 100/100 (100.0%) verified abstracts |
| Forensic Direction | 86.0% ($n=86$) LLMs for DFIR \| 14.0% ($n=14$) Forensics of LLMs (2026 surge: $p=0.0083$) |
| Empirical LLM-for-DFIR Tools ($n=78$) | 21.8% ($n=17$) Dedicated Local \| 12.8% ($n=10$) Cross-Model Open \| 26.9% ($n=21$) Cloud API \| 38.5% ($n=30$) Unspecified (local/open trend $p=0.4844$) |
| Agentic Scope ($N=100$) | 20.0% ($n=20$: 15 multi-agent DFIR tools, 5 agentic forensic targets) |
| Full-Text OA Empirical QA ($n=26$) | QA1: 80.8% \| QA2 Full: 0.0% (Partial: 34.6%) \| QA3: 100.0% \| QA4: 57.7% (Prompt Injection: 7.7%) |
| Sensitivity Stability ($N_{\text{sens}}=94$) | All structural proportions stable within $\le 1.0$ percentage point |

## Licensing Notice

Scripts and structured replication data are released under the MIT / CC-BY-4.0 open research licenses. Third-party copyrighted publisher PDFs and raw proprietary Scopus/Web of Science database exports are deliberately excluded in compliance with publisher licensing terms.
