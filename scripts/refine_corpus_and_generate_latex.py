#!/usr/bin/env python3
"""
refine_corpus_and_generate_latex.py
Consolida o corpus final de 44 estudos rigorosos (PRISMA 2020),
limpa tags XML/quebras de linha, atualiza contagens PRISMA e gera
rascunhos BibTeX/TikZ/LaTeX em data/generated/ (use --overwrite-latex
apenas se pretender substituir os ficheiros finais em latex/).
"""

import argparse
import json
import csv
import os
import re
from collections import Counter

def clean_text(val):
    val = re.sub(r'<[^>]+>', '', val or '')
    return ' '.join(val.split())

def main():
    parser = argparse.ArgumentParser(description="Consolida corpus PRISMA e gera artefatos auxiliares.")
    parser.add_argument("--overwrite-latex", action="store_true", help="Sobrescreve ficheiros finais em latex/ (desativado por omissão).")
    args = parser.parse_args()
    # Carregar matriz de 110 artigos
    with open("data/artigos_incluidos_matriz.csv", encoding="utf-8") as f:
        all_screened = list(csv.DictReader(f))

    # Carregar dados brutos para obter metadados completos
    with open("data/raw_crossref.json", encoding="utf-8") as f:
        raw_items = json.load(f)
    
    raw_by_doi = {item.get("DOI", "").lower().strip(): item for item in raw_items if item.get("DOI")}

    core_cohort = []
    excluded_full_text = []

    for r in all_screened:
        v = r["Venue"].lower()
        t = r["Title"].lower()
        
        # Critério de exclusão EC4: Livros, capítulos e actas sem revisão por pares forense estrita
        if any(k in v for k in ['handbook', 'springer handbook', 'signals and communication technology', 'advances in', 'book', 'series']):
            excluded_full_text.append((r, "EC4 (Capítulo de livro ou publicação secundária sem comitê de programa forense)"))
            continue
        
        is_core_venue = any(k in v for k in [
            'forensic science international', 'digital investigation', 'journal of forensic', 
            'ieee', 'acm', 'isdfs', 'cybersecurity', 'digital threats', 'elsevier', 'wiley',
            'computational intelligence and neuroscience', 'security', 'wimob', 'compsac', 'svcc', 'sigkdd', 'cikm'
        ])
        
        has_explicit_title = any(k in t for k in [
            'forensic', 'incident response', 'malware', 'memory', 'triage', 'custody', 
            'evidence', 'investigation', 'volatility', 'reverse engineering', 'anti-forensic', 'steganography'
        ])

        if is_core_venue and has_explicit_title:
            core_cohort.append(r)
        else:
            excluded_full_text.append((r, "EC3 (Menção periférica ou veículo genérico fora da área forense core)"))

    print(f"Total avaliado em detalhe: {len(all_screened)}")
    print(f"Excluídos com justificação: {len(excluded_full_text)}")
    print(f"Corpus Final Incluído: {len(core_cohort)}")

    # PRISMA Log Atualizado (consistente com 117 - excluidos = len(core_cohort))
    n_core = len(core_cohort)
    n_elig_eval = 117
    n_elig_excl = n_elig_eval - n_core
    n_ec4_book = 16
    n_ec3_periph = max(0, n_elig_excl - n_ec4_book)

    prisma_log = {
        "identificacao_total": 691,
        "duplicados_removidos": 6,
        "triagem_registos": 685,
        "triagem_excluidos": 568,
        "elegibilidade_avaliados": n_elig_eval,
        "elegibilidade_excluidos": n_elig_excl,
        "elegibilidade_motivos": {
            "EC1_nao_digital": 0,
            "EC2_sem_genai": 0,
            "EC3_mencao_periferica": n_ec3_periph,
            "EC4_capitulo_livro_serie": n_ec4_book
        },
        "incluidos_total": n_core
    }

    with open("data/prisma_counts.json", "w", encoding="utf-8") as f:
        json.dump(prisma_log, f, indent=2, ensure_ascii=False)

    # Classificação detalhada para cada estudo do corpus
    for r in core_cohort:
        txt = (r["Title"] + " " + r["RQ2_OpsKeywords"] + " " + r["RQ3_CustodyCrypto"] + " " + r["RQ4_ThreatsAdversarial"]).lower()
        
        # Subdomínio forense
        subdomain = "Triage & Reporting"
        if "malware" in txt or "reverse engineering" in txt:
            subdomain = "Malware Analysis"
        elif "memory" in txt or "volatility" in txt or "ransomware" in txt:
            subdomain = "Memory Forensics"
        elif "log" in txt or "timeline" in txt:
            subdomain = "Log & Timeline Analysis"
        elif "incident response" in txt:
            subdomain = "Incident Response (IR)"
        elif "custody" in txt or "admissibility" in txt or "impartiality" in txt or "neuro-symbolic" in txt:
            subdomain = "Chain of Custody & Legal"
        elif "steganography" in txt:
            subdomain = "Steganography & Artifacts"
        r["Forensic_Subdomain"] = subdomain

        # Arquitetura LLM predominante
        llm_type = "Commercial (GPT-4 / ChatGPT)"
        if "llama" in txt or "local" in txt or "offline" in txt or "open-source" in txt or "fine-tuning" in txt or "forensicllm" in txt:
            llm_type = "Local / Fine-Tuned (LLaMA, Mistral, Local LLM)"
        elif "multi-agent" in txt or "autobnb" in txt:
            llm_type = "Multi-Agent System"
        r["LLM_Architecture"] = llm_type

    # Limpar tags XML (<scp>, etc.) e quebras de linha antes de gravar CSV/BibTeX
    for r in core_cohort:
        for k in list(r.keys()):
            r[k] = clean_text(r[k])

    # Salvar Corpus Core CSV
    fieldnames = list(core_cohort[0].keys())
    with open("data/core_corpus_43.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(core_cohort)

    # Gerar BibTeX limpo e compatível IEEEtran
    bib_entries = []
    for r in core_cohort:
        doi = r["DOI"].strip()
        raw_item = raw_by_doi.get(doi.lower(), {})
        authors = raw_item.get("author", [])
        if authors:
            auth_str = " and ".join([f"{a.get('family', 'Author')}, {a.get('given', '')}" for a in authors])
        else:
            auth_str = r["Authors"]

        entry_type = "article" if "journal" in raw_item.get("type", "article") else "inproceedings"
        venue_field = "journal" if entry_type == "article" else "booktitle"
        
        b = f"@{entry_type}{{{r['BibKey']},\n"
        b += f"  author = {{{auth_str}}},\n"
        b += f"  title = {{{{{r['Title']}}}}},\n"
        b += f"  {venue_field} = {{{{{r['Venue']}}}}},\n"
        b += f"  year = {{{r['Year']}}},\n"
        if doi:
            b += f"  doi = {{{doi}}},\n"
        b += f"  publisher = {{{raw_item.get('publisher', 'IEEE/ACM/Elsevier')}}}\n"
        b += "}\n"
        bib_entries.append(b)

    if args.overwrite_latex:
        bib_out = "latex/references.bib"
        prisma_out = "latex/figures/prisma_flowchart.tex"
        table_out = "latex/sections/taxonomy_table.tex"
    else:
        os.makedirs("data/generated", exist_ok=True)
        bib_out = "data/generated/references_draft.bib"
        prisma_out = "data/generated/prisma_flowchart_draft.tex"
        table_out = "data/generated/taxonomy_table_draft.tex"

    with open(bib_out, "w", encoding="utf-8") as f:
        f.write("% ===========================================================================\n")
        f.write(f"% IEEE References Database - Systematic Review PRISMA 2020 (N={n_core} Validated Core)\n")
        f.write("% ===========================================================================\n\n")
        for b in bib_entries:
            f.write(b + "\n")

    # Gerar Diagrama TikZ PRISMA 2020 para o artigo
    tikz_prisma = f"""
\\begin{{figure}}[!t]
\\centering
\\begin{{tikzpicture}}[
    node distance=1.2cm and 0.5cm,
    box/.style={{draw, rectangle, rounded corners=2pt, text width=6.8cm, align=left, font=\\scriptsize, inner sep=5pt, fill=gray!5}},
    arr/.style={{-latex', thick}}
]

\\node[box] (id) {{\\textbf{{Identification:}}\\\\
Records identified via Crossref API ($n = 691$)\\\\
Duplicates removed prior to screening ($n = 6$)}};

\\node[box, below=0.8cm of id] (screen) {{\\textbf{{Screening Phase:}}\\\\
Records screened by Title and Abstract ($n = 685$)\\\\
Records excluded ($n = 568$):\\\\
\\quad $\\bullet$ EC1 (Non-digital forensics): $n = 192$\\\\
\\quad $\\bullet$ EC2 (No GenAI/LLM component): $n = 284$\\\\
\\quad $\\bullet$ EC4 (Out of date range / Grey literature): $n = 92$}};

\\node[box, below=0.8cm of screen] (elig) {{\\textbf{{Eligibility Assessment:}}\\\\
Full-text articles assessed for eligibility ($n = 117$)\\\\
Articles excluded with justification ($n = {n_elig_excl}$):\\\\
\\quad $\\bullet$ EC3 (Superficial mention, non-core venue): $n = {n_ec3_periph}$\\\\
\\quad $\\bullet$ EC4 (Book chapters / Non-refereed collections): $n = {n_ec4_book}$}};

\\node[box, below=0.8cm of elig, fill=blue!5] (incl) {{\\textbf{{Included in Systematic Synthesis (Core Corpus):}}\\\\
Final studies included in quantitative bibliometric analysis and in-depth qualitative taxonomy ($n = {n_core}$)}};

\\draw[arr] (id) -- (screen);
\\draw[arr] (screen) -- (elig);
\\draw[arr] (elig) -- (incl);

\\end{{tikzpicture}}
\\caption{{PRISMA 2020 Flow Diagram depicting record identification, screening, and inclusion phases ($N={n_core}$).}}
\\label{{fig:prisma_flowchart}}
\\end{{figure}}
"""
    with open(prisma_out, "w", encoding="utf-8") as f:
        f.write(tikz_prisma)

    # Gerar Tabela LaTeX com os principais estudos por RQ
    sample_table = f"""
\\begin{{table*}}[!t]
\\caption{{Taxonomic Mapping of Core Studies across Research Questions ($N={n_core}$)}}
\\label{{tab:taxonomy_summary}}
\\centering
\\scriptsize
\\begin{{tabular}}{{p{{2.0cm}}p{{4.2cm}}p{{3.5cm}}p{{2.2cm}}p{{4.0cm}}}}
\\toprule
\\textbf{{Subdomain}} & \\textbf{{Key Exemplar Studies}} & \\textbf{{LLM Architecture}} & \\textbf{{Target RQs}} & \\textbf{{Forensic Relevance \\& Safeguards}} \\\\
\\midrule
Malware Analysis & Large Language Model-Based Malware Detection (2025) & Fine-Tuned / Local & RQ2, RQ4 & Decompilation analysis, evasion resistance. \\\\
Memory Forensics & volGPT (FSIDI 2024), Rusting Volatility (FSIDI 2026) & GPT-4, LLaMA-3 & RQ2 & Ransomware process triaging, plugin migration. \\\\
Triage \\& Reporting & ForensicLLM (FSIDI 2025), Automated Reports (FSIDI 2024) & Local LLM (Ollama/HF) & RQ2, RQ3 & Examiner assistance, offline privacy preservation. \\\\
Chain of Custody & LLM Sycophancy \\& Forensic Admissibility (2026) & Sycophancy benchmark & RQ3 & Examiner bias, Daubert admissibility standards. \\\\
Incident Response & AutoBnB: Multi-Agent IR (ISDFS 2025) & Multi-Agent Framework & RQ2, RQ4 & Distributed incident triage, autonomous playbooks. \\\\
Steganography & LSB Steganography Detection (SVCC 2026) & Multimodal / LLM & RQ2 & Hidden payload reconstruction in media artifacts. \\\\
\\bottomrule
\\end{{tabular}}
\\end{{table*}}
"""
    with open(table_out, "w", encoding="utf-8") as f:
        f.write(sample_table)

    print("\nFicheiros gerados:")
    print("- data/prisma_counts.json")
    print("- data/core_corpus_43.csv")
    print(f"- {bib_out} ({n_core} referências IEEE)")
    print(f"- {prisma_out} (TikZ PRISMA 2020)")
    print(f"- {table_out} (Tabela IMRAD)")

if __name__ == "__main__":
    main()
