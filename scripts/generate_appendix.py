"""Generate the N=160 appendix coding tables and print venue/country summaries for the manuscript."""
import csv
import os
import re
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
LATEX = os.path.join(BASE, "latex")
ROWS_PER_PART = 40

DB = {"Crossref": "CR", "Scopus": "S", "WoS": "W", "OpenAlex": "OA"}
ROUTE = {"R0_Database_Stream": "0", "R1_PreFilter_FalseNegative": "1", "R2_Stage2_Retyped_Conference": "2",
         "R3_OnlineFirst_2026": "3", "R4_Supplementary_OpenAlex": "4"}
SUBDOMAIN = {
    "Evidence Triage, Reporting & Datasets": "Triage/Report",
    "Incident Response, Logs & Agentic SOC": "IR/Logs/SOC",
    "Forensics of LLM & Agentic Systems": "Forensics of LLM",
    "Malware Analysis & Reverse Engineering": "Malware/RE",
    "Admissibility, Explainability & Covert Artifacts": "Legal/XAI/Stego",
    "Volatile Memory Forensics (LLM-Assisted)": "Memory (RAM)",
}
LOCALITY = {
    "Dedicated_Local_Offline_Lightweight": "Local/Offline", "Cross_Model_Incl_OpenWeights": "Cross (Open)",
    "Explicit_Cloud_API": "Cloud API", "Unspecified_Locality": "Unspecified", "N/A_Survey_Or_Subject": "N/A",
}
AGENTIC = {"Non_Agentic": "--", "Multi_Agent_DFIR_Tool": "Tool", "Agentic_Forensic_Target": "Target"}
FLAG = {"short": r"$^*$", "domain_adjacent": r"$^\dagger$"}

VENUE_SERIES = [
    (r"Forensic Science International:? Digital Investigation", "FSIDI"),
    (r"COMPSAC", "IEEE COMPSAC"),
    (r"ISDFS", "IEEE ISDFS"),
    (r"^IEEE Access$", "IEEE Access"),
    (r"Institute for Computer Sciences, Social Informatics", "LNICST (EAI)"),
    (r"Digital Threats:? Research and Practice", "ACM DTRAP"),
    (r"Journal of Forensic Sciences", "J. Forensic Sci."),
    (r"^(2026 )?IEEE Symposium on Security and Privacy", "IEEE S&P"),
    (r"NOMS", "IEEE NOMS"),
    (r"Communications and Network Security", "IEEE CNS"),
    (r"Symposium on Applied Computing", "ACM SAC"),
    (r"Digital Forensics Doctoral Symposium", "ACM DFDS"),
    (r"Silicon Valley Cybersecurity Conference", "SVCC"),
    (r"\(SATC\)", "IEEE SATC"),
    (r"Cybersecurity:? Education,? Science,? Technique", "Cybersec. Educ. Sci. Tech."),
]


def bib_authors():
    text = open(os.path.join(LATEX, "references.bib"), encoding="utf-8").read()
    out = {}
    for m in re.finditer(r"@\w+\{([^,]+),(.*?)\n\}", text, re.S):
        a = re.search(r"\bauthor\s*=\s*\{(.*)\},?\s*$", m.group(2), re.M)
        if a:
            out[m.group(1)] = a.group(1)
    return out


def last_name(person):
    person = person.strip()
    if "," in person:
        return person.split(",")[0].strip()
    return person.split()[-1]


def short_authors(field):
    if field.startswith("{{") or field.startswith("{") and field.endswith("}") and " and " not in field:
        return field.strip("{}")
    people = [p for p in re.split(r"\s+and\s+", field) if p.strip()]
    names = [last_name(p) for p in people]
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} \\& {names[1]}"
    return f"{names[0]} et al."


def tex_escape(s):
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("_", r"\_"), ("#", r"\#"), ("$", r"\$")):
        s = s.replace(a, b)
    return s


def short_title(title, words=4):
    title = re.sub(r"\s*[\u2010\u2011]\s*", "-", title)
    toks = re.sub(r"\s+", " ", title).strip().split(" ")
    t = " ".join(toks[:words])
    return tex_escape(t + ("..." if len(toks) > words else ""))


def db_label(src):
    return "+".join(DB[p] for p in src.split("+"))


def venue_series(v):
    for rx, lab in VENUE_SERIES:
        if re.search(rx, v, re.I):
            return lab
    return v


def table(part, rows, start, total_parts, years):
    head = (
        "\\begin{table*}[!t]\n"
        f"\\caption{{Complete Orthogonal Classification of the Validated Corpus ($N=160$, Part {part}: "
        f"Studies {start}--{start + len(rows) - 1}, {years})}}\n"
        f"\\label{{tab:master_corpus_p{part}}}\n"
        "\\centering\n\\fontsize{5.8pt}{6.6pt}\\selectfont\n\\setlength{\\tabcolsep}{2.4pt}\n"
        "\\begin{tabular}{rlcccccccccr}\n\\toprule\n"
        "\\textbf{\\#} & \\textbf{Study Citation (Short Label)} & \\textbf{Yr} & \\textbf{Pub} & \\textbf{DB} & "
        "\\textbf{Rt} & \\textbf{Axis} & \\textbf{Type} & \\textbf{Subdomain} & \\textbf{Deployment} & "
        "\\textbf{Agentic} & \\textbf{OA} \\\\\n\\midrule\n"
    )
    body = "".join(r + " \\\\\n" for r in rows)
    note = (
        "\\multicolumn{12}{p{17.2cm}}{\\tiny Note: DB = retrieval provenance (CR: Crossref; S: Scopus; W: Web of "
        "Science; OA: OpenAlex supplementary search). Rt = inclusion route (0: original database screening; "
        "1: Stage-1 lexical false negative reinstated by validation; 2: Springer conference paper typed as book "
        "chapter; 3: online-first 2026 paper carrying a 2027 volume year; 4: supplementary OpenAlex search). "
        "Pub: J = journal, P = archival proceedings. Axis: A = LLMs for DFIR, B = Forensics of LLM Systems. "
        "Deployment locality is coded for empirical Axis~A tools only (N/A otherwise). OA: OpenAlex citations "
        "(December 11, 2026). $^*$Short or demonstration paper. $^\\dagger$Domain-adjacent empirical study.}\n"
    )
    return head + body + "\\bottomrule\n" + note + "\\end{tabular}\n\\end{table*}\n"


def main():
    rows = list(csv.DictReader(open(os.path.join(DATA, "orthogonal_coding_matrix_160.csv"), encoding="utf-8")))
    authors = bib_authors()
    rows.sort(key=lambda r: (int(r["Year"]), r["BibKey"]))

    lines = []
    for i, r in enumerate(rows, 1):
        k = r["BibKey"]
        label = f"{short_authors(authors[k])} ({short_title(r['Title'])}){FLAG.get(r['Sensitivity_Flag'], '')}~\\cite{{{k}}}"
        lines.append(" & ".join([
            str(i), label, r["Year"], "J" if r["Pub_Type"] == "journal-article" else "P", db_label(r["Source_DB"]),
            ROUTE[r["Inclusion_Route"]], "A" if r["Forensic_Direction"] == "LLMs_for_DFIR" else "B",
            "Emp." if r["Study_Type"].startswith("Empirical") else "Surv.", SUBDOMAIN[r["Subdomain"]],
            LOCALITY[r["Deployment_Locality"]], AGENTIC[r["Agentic_Scope"]], r["OpenAlex_Citations"],
        ]))

    parts = [lines[i:i + ROWS_PER_PART] for i in range(0, len(lines), ROWS_PER_PART)]
    tables = []
    for p, chunk in enumerate(parts, 1):
        start = (p - 1) * ROWS_PER_PART
        ys = sorted({rows[j]["Year"] for j in range(start, start + len(chunk))})
        years = ys[0] if len(ys) == 1 else f"{ys[0]}--{ys[-1]}"
        tables.append(table(p, chunk, start + 1, len(parts), years))

    labels = [f"tab:master_corpus_p{p}" for p in range(1, len(parts) + 1)]
    intro = (
        "\\appendix\n\\section*{Complete Orthogonal Coding Matrix ($N=160$) and PRISMA 2020 Compliance}\n"
        "\\label{app:corpus_matrix}\n"
        f"Tables~\\ref{{{labels[0]}}}--\\ref{{{labels[-1]}}} catalog all $N=160$ included studies ordered by "
        "publication year and citation key, reporting venue type, retrieval provenance, inclusion route, forensic "
        "direction, study type, thematic subdomain, deployment locality, agentic scope, and OpenAlex citation count.\n\n"
        "\\textbf{PRISMA 2020 Reporting Summary:} Title/Abstract (Items 1--2: Title, Abstract); Rationale and "
        "Objectives (Items 3--4: Section~\\ref{sec:introduction}); Eligibility Criteria, Information Sources, Search "
        "Strategy, Selection, and Data Collection Process (Items 5--9: Section~\\ref{sec:methodology}, "
        "Table~\\ref{tab:query_strings}, Fig.~\\ref{fig:prisma_flowchart}); Data Items and Full-Text Risk-of-Bias "
        "Appraisal (Items 10--11: Section~\\ref{sec:methodology}, Table~\\ref{tab:qa_audit}); Synthesis Methods "
        "(Item 13: Sections~\\ref{sec:methodology}--\\ref{sec:bibliometrics}); Quantitative Meta-Analysis Items "
        "(Items 12, 14--15, 21--22: not applicable, as qualitative and bibliometric synthesis was conducted without "
        "pooled effect sizes); Synthesis Results and Sensitivity Analysis (Items 16--20: "
        "Sections~\\ref{sec:bibliometrics}--\\ref{sec:anti_forensics}, "
        f"Tables~\\ref{{{labels[0]}}}--\\ref{{{labels[-1]}}}); Limitations and Discussion (Item 23: "
        "Section~\\ref{sec:discussion}); Protocol Registration and Deviations (Item 24: "
        "Section~\\ref{sec:methodology}); Competing Interests and Data Availability (Items 25--27: Endmatter).\n\n"
    )
    with open(os.path.join(LATEX, "sections", "appendix_corpus.tex"), "w", encoding="utf-8") as f:
        f.write(intro + "\n".join(tables))
    print(f"appendix: {len(lines)} rows in {len(parts)} parts")

    venues = Counter(venue_series(r["Venue"]) for r in rows)
    multi = [(v, n) for v, n in venues.most_common() if n >= 2]
    print("venues >=2:", multi)
    print("sum >=2:", sum(n for _, n in multi), "singletons:", sum(1 for n in venues.values() if n == 1))
    for v, n in multi:
        if n == 2:
            print("  ", v, [r["BibKey"] for r in rows if venue_series(r["Venue"]) == v])

    countries = Counter()
    for r in rows:
        countries.update(c for c in r["OpenAlex_Countries"].split(";") if c)
    top = countries.most_common()
    print("country appearances:", sum(countries.values()), "unique:", len(countries))
    print("top:", top[:16])


if __name__ == "__main__":
    main()
