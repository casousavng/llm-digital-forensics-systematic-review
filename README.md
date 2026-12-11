# Large Language Models in Digital Forensics: PRISMA 2020 Replication Package

Public replication repository accompanying the IEEE systematic review and bibliometric analysis:

> **Carlos André Sousa**, *"Large Language Models in Digital Forensics: Capabilities, Custody, and Evidentiary Risks,"* M.Sc. in Cybersecurity and Computer Systems Auditing, Polytechnic Institute of Gaya (ISPGAYA), 2026/2027.

## Repository Contents

- `latex/` — IEEEtran manuscript (`main.tex`, sections, TikZ figures, `references.bib`, compiled `main.pdf`).
- `data/orthogonal_coding_matrix_160.csv` — Study-level coding for the final corpus (\(N=160\)).
- `data/openalex_enrichment_160.json` — OpenAlex enrichment (159/160 DOI match; snapshot of 11 December 2026).
- `data/prisma_counts_160.json` — PRISMA counts for the database stream and the supplementary OpenAlex search.
- `data/screening_log_1179.csv` — Record-level Stage-1/Stage-2 decisions for the database stream.
- `data/validation_screening_decisions.csv` — Validation re-screen decisions.
- `data/prefilter_validation_sample.csv` — Stratified random sample of Stage-1 exclusions (seed `20261211`) with assessed false-negative labels.
- `data/qa_audit_oa_empirical_26.csv` — Full-text QA1–QA4 and QA3b for 26 open-access empirical studies.
- `data/bibliometric_stats_160.json`, `data/keyword_cooccurrence_160.json` — Bibliometric and keyword-co-occurrence inputs.
- `scripts/` — Harvest, screening, validation, supplementary search, enrichment, and compilation scripts.
- `DUAL_CODING_PROTOCOL.md` — Protocol for a second human coder before journal submission. Inter-rater agreement is not yet computed.

Earlier \(N=44\) and \(N=100\) matrices and counts are retained so the expansion can be audited.

## Key Summary Metrics (\(N=160\))

| Indicator | Value |
| :--- | :--- |
| Database stream | 1,254 identified / 1,179 screened; 125 included after validation re-screen |
| Supplementary OpenAlex search | 1,216 unique hits; 35 included |
| Final corpus | 160 (95 journal articles, 65 conference or workshop papers) |
| Years 2025–2026 (through 7 Dec 2026) | 88.8% |
| Forensic direction | 85.6% Axis A (LLMs for DFIR) / 14.4% Axis B (forensics of LLM systems) |
| Empirical Axis A tools (\(n=127\)) | 26.0% dedicated local; 10.2% open-weight cross-model benchmarks; 21.3% cloud API; 42.5% locality not reported |
| Fisher's exact tests | None of five comparisons significant after Holm correction |
| Open-access QA (\(n=26\)) | QA2 complete manifests: 0/26; prompt-injection tests: 2/26; real-world operational data (QA3b): 3/26 |

"Not reported" locality is a reporting gap. It is not evidence of cloud use or of non-compliance with the GDPR or the Law Enforcement Directive.

## Licensing Notice

Scripts and structured replication data are released for research reuse. Third-party copyrighted publisher PDFs and raw proprietary Scopus and Web of Science exports are excluded.
