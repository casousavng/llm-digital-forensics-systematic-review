# Large Language Models in Digital Forensics: PRISMA 2020 Replication Package

Public replication repository accompanying the IEEE systematic review and bibliometric analysis:

> **Carlos André Sousa**, *"Large Language Models in Digital Forensics: Capabilities, Custody, and Evidentiary Risks,"* M.Sc. in Cybersecurity and Computer Systems Auditing, Polytechnic Institute of Gaya (ISPGAYA), 2026/2027.

## Repository Contents

- `latex/` — IEEEtran manuscript (`main.tex`, sections, TikZ figures, `references.bib`, compiled `main.pdf`).
- `data/orthogonal_coding_matrix_240.csv` — Study-level orthogonal coding for the final corpus ($N=240$).
- `data/openalex_enrichment_240.json` — OpenAlex enrichment (238/240 match; snapshot of 14 December 2026).
- `data/prisma_counts_240.json` — Unified PRISMA 2020 counts for the database stream (Crossref, Scopus, Web of Science) and the supplementary OpenAlex search.
- `data/screening_log_database_1523.csv` — Unified record-level Stage-1/Stage-2 decisions for the 1,523 screened database-stream records.
- `data/validation_screening_decisions.csv` — Validation re-screen and supplementary screening decisions.
- `data/prefilter_validation_sample.csv` — Stratified random sample of Stage-1 exclusions (seed `20261211`) with assessed false-negative labels.
- `data/supplementary_screening_pool.json` — Supplementary OpenAlex screening candidates.
- `data/qa_audit_oa_empirical_26.csv` — Full-text QA1–QA4 and QA3b appraisal for 26 open-access empirical studies.
- `data/bibliometric_stats_240.json`, `data/keyword_cooccurrence_240.json` — Bibliometric indicators, Fisher exact tests, sensitivity analyses, and keyword-co-occurrence inputs.
- `scripts/` — Harvest, screening, validation, supplementary search, single-Scopus PRISMA reconstruction (`rebuild_prisma_single_scopus.py`), enrichment, appendix generation, and compilation scripts.
- `DUAL_CODING_PROTOCOL.md` — Protocol for a second human coder before journal submission. Inter-rater agreement is not yet computed.

Earlier $N=44$, $N=100$, and $N=160$ matrices and audit logs are retained so the corpus evolution can be audited end-to-end.

## Key Summary Metrics ($N=240$)

| Indicator | Value |
| :--- | :--- |
| Database stream | 1,819 identified (691 Crossref, 665 Scopus, 463 WoS) / 1,523 screened; 209 included (181 R0, 18 R1, 4 R2, 6 R3) |
| Supplementary OpenAlex search | 1,444 raw hits / 1,216 unique / 1,054 novel screened; 31 included (R4) |
| Final corpus | 240 (106 journal articles, 134 conference or workshop papers) |
| Years 2025–2026 (through 14 Dec 2026) | 90.4% ($n=217$) |
| Forensic direction | 85.4% Axis A ($n=205$, LLMs for DFIR) / 14.6% Axis B ($n=35$, forensics of LLM systems) |
| Empirical Axis A tools ($n=190$) | 24.7% dedicated local; 8.9% open-weight cross-model benchmarks; 18.4% cloud API; 47.9% locality not reported |
| Agentic scope | 29.2% ($n=70$: 53 multi-agent DFIR tools, 17 agentic forensic targets) |
| Fisher's exact tests | Agentic share 20.2% (2023–2025) vs. 35.5% (2026), unadjusted $p=0.014$, Holm-adjusted $p=0.070$; none below $\alpha=0.05$ after Holm correction |
| Open-access QA ($n=26$) | QA2 complete manifests: 0/26 (partial: 9/26); prompt-injection tests: 2/26; real-world operational data (QA3b): 3/26 |

"Not reported" locality is a reporting gap. It is not evidence of cloud use or of non-compliance with the GDPR or the Law Enforcement Directive.

## Licensing Notice

Scripts and structured replication data are released for research reuse. Third-party copyrighted publisher PDFs and raw proprietary Scopus and Web of Science exports are excluded.
