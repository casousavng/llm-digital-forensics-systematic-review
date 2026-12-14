#!/usr/bin/env python3
"""Fix Scopus-style uncommaed BibTeX authors and non-ASCII encoding in latex/references.bib.

1. Replaces Scopus abbreviated authors lacking a comma (e.g. 'Wang J. and Li Z.', which
   BibTeX misparses as Given=Wang, Surname=J.) with full 'Surname, Given' names from the
   Scopus 'Author full names' column (falling back to 'Surname, Initials.').
2. Converts non-ASCII characters (diacritics, NBSP U+00A0, curly quotes, stray MDPI
   footnote daggers) in latex/references.bib into standard LaTeX macros / ASCII so
   Tectonic + BibTeX (T1 fontenc) compiles with zero missing-character warnings.
3. Also cleans NBSP / curly quotes / stray daggers in data/orthogonal_coding_matrix_240.csv
   titles so generate_appendix.py produces clean LaTeX.
"""

import csv
import os
import re
import unicodedata

DATA = "data"
BIB_PATH = os.path.join("latex", "references.bib")
MAT_PATH = os.path.join(DATA, "orthogonal_coding_matrix_240.csv")
SC_FULL = os.path.join(DATA, "scopus_export_Dec 14-2026_fdb87201-90d1-489a-9f1a-b31ca05763e8.csv")

LATEX_MAP = {
    "\u00a0": " ",
    "\u2019": "'",
    "\u2018": "'",
    "\u201c": "``",
    "\u201d": "''",
    "\u2013": "--",
    "\u2014": "---",
    "\u2020": "",
    "á": r"{\'a}", "Á": r"{\'A}",
    "à": r"{\`a}", "À": r"{\`A}",
    "ä": r"{\"a}", "Ä": r"{\"A}",
    "â": r"{\^a}", "Â": r"{\^A}",
    "ã": r"{\~a}", "Ã": r"{\~A}",
    "ă": r"{\u{a}}", "Ă": r"{\u{A}}",
    "ā": r"{\={a}}", "Ā": r"{\={A}}",
    "ć": r"{\'c}", "Ć": r"{\'C}",
    "č": r"{\v{c}}", "Č": r"{\v{C}}",
    "ç": r"{\c{c}}", "Ç": r"{\c{C}}",
    "é": r"{\'e}", "É": r"{\'E}",
    "è": r"{\`e}", "È": r"{\`E}",
    "ë": r"{\"e}", "Ë": r"{\"E}",
    "ê": r"{\^e}", "Ê": r"{\^E}",
    "ė": r"{\.{e}}", "Ė": r"{\.{E}}",
    "ě": r"{\v{e}}", "Ě": r"{\v{E}}",
    "ğ": r"{\u{g}}", "Ğ": r"{\u{G}}",
    "í": r"{\'i}", "Í": r"{\'I}",
    "ì": r"{\`i}", "Ì": r"{\`I}",
    "ï": r"{\"i}", "Ï": r"{\"I}",
    "î": r"{\^i}", "Î": r"{\^I}",
    "ı": r"{\i}", "İ": r"{\.{I}}",
    "ł": r"{\l}", "Ł": r"{\L}",
    "ń": r"{\'n}", "Ń": r"{\'N}",
    "ñ": r"{\~n}", "Ñ": r"{\~N}",
    "ó": r"{\'o}", "Ó": r"{\'O}",
    "ò": r"{\`o}", "Ò": r"{\`O}",
    "ö": r"{\"o}", "Ö": r"{\"O}",
    "ô": r"{\^o}", "Ô": r"{\^O}",
    "õ": r"{\~o}", "Õ": r"{\~O}",
    "ø": r"{\o}", "Ø": r"{\O}",
    "ř": r"{\v{r}}", "Ř": r"{\v{R}}",
    "ś": r"{\'s}", "Ś": r"{\'S}",
    "ş": r"{\c{s}}", "Ş": r"{\c{S}}",
    "ș": r"{\c{s}}", "Ș": r"{\c{S}}",
    "š": r"{\v{s}}", "Š": r"{\v{S}}",
    "ţ": r"{\c{t}}", "Ţ": r"{\c{T}}",
    "ț": r"{\c{t}}", "Ț": r"{\c{T}}",
    "ú": r"{\'u}", "Ú": r"{\'U}",
    "ù": r"{\`u}", "Ù": r"{\`U}",
    "ü": r"{\"u}", "Ü": r"{\"U}",
    "û": r"{\^u}", "Û": r"{\^U}",
    "ū": r"{\={u}}", "Ū": r"{\={U}}",
    "ý": r"{\'y}", "Ý": r"{\'Y}",
    "ź": r"{\'z}", "Ź": r"{\'Z}",
    "ż": r"{\.{z}}", "Ż": r"{\.{Z}}",
    "ž": r"{\v{z}}", "Ž": r"{\v{Z}}",
    "ß": r"{\ss}",
}


def norm_doi(d):
    if not d:
        return ""
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", str(d).lower().strip()).strip()


def norm_title(t):
    if not t:
        return ""
    t = unicodedata.normalize("NFKD", str(t))
    t = re.sub(r"[\u2010-\u2015\u2212\xa0]", " ", t)
    t = re.sub(r"[^a-z0-9 ]", " ", t.lower())
    return " ".join(t.split())


def to_latex_ascii(s):
    out = []
    for ch in s:
        if ch in LATEX_MAP:
            out.append(LATEX_MAP[ch])
        elif ord(ch) > 127:
            # Strip combining accents if unmapped
            decomposed = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
            out.append(decomposed)
        else:
            out.append(ch)
    res = "".join(out)
    res = re.sub(r"[ \t]{2,}", " ", res)
    return res


def clean_scopus_full_names(raw):
    """Convert 'Kumar, Madhvesh (60574910900); Singh, Deepika (60575248100)' -> 'Kumar, Madhvesh and Singh, Deepika'."""
    if not raw or not raw.strip():
        return ""
    parts = [p.strip() for p in raw.split(";") if p.strip()]
    cleaned = []
    for p in parts:
        p = re.sub(r"\s*\(\d+\)\s*$", "", p).strip()
        if not p:
            continue
        # Ensure initials like "M.K." have spacing "M. K." for clean IEEEtran formatting
        if "," in p:
            sur, giv = [x.strip() for x in p.split(",", 1)]
            giv = re.sub(r"\.(?=[A-Z])", ". ", giv)
            cleaned.append(f"{sur}, {giv}" if giv else f"{{{sur}}}")
        else:
            # Single-name author (e.g., Indonesian mononym like "Girinoto")
            cleaned.append(f"{{{p}}}")
    return " and ".join(cleaned)


def fallback_fix_uncommaed(auth):
    """Convert 'Wang J. and Li Z.' -> 'Wang, J. and Li, Z.'."""
    people = [p.strip() for p in re.split(r"\s+and\s+", auth) if p.strip()]
    out = []
    for p in people:
        if "," in p or p.startswith("{"):
            out.append(p)
            continue
        m = re.match(r"^(.*\S)\s+((?:[A-Z]\.-?)+)$", p)
        if m:
            sur, inits = m.group(1).strip(), re.sub(r"\.(?=[A-Z])", ". ", m.group(2).strip())
            out.append(f"{sur}, {inits}")
        else:
            out.append(p)
    return " and ".join(out)


def is_scopus_uncommaed(auth):
    people = [p.strip() for p in re.split(r"\s+and\s+", auth) if p.strip()]
    return any("," not in p and not p.startswith("{") and re.search(r"\b[A-Z]\.$", p) for p in people)


def main():
    sc_by_doi, sc_by_title = {}, {}
    with open(SC_FULL, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            full_auth = clean_scopus_full_names(r.get("Author full names", ""))
            if not full_auth:
                continue
            d = norm_doi(r.get("DOI"))
            t = norm_title(r.get("Title"))
            if d:
                sc_by_doi[d] = full_auth
            if t:
                sc_by_title[t] = full_auth

    bib = open(BIB_PATH, encoding="utf-8").read()
    fixed_scopus_full = 0
    fixed_fallback = 0

    def fix_entry(match):
        nonlocal fixed_scopus_full, fixed_fallback
        entry = match.group(0)
        am = re.search(r"(^\s*author\s*=\s*\{)(.*?)(\},?\s*$)", entry, re.M)
        if am and is_scopus_uncommaed(am.group(2)):
            dm = re.search(r"\bdoi\s*=\s*\{([^}]+)\}", entry)
            tm = re.search(r"\btitle\s*=\s*\{\{?(.*?)\}?\},?\s*$", entry, re.M)
            doi = norm_doi(dm.group(1)) if dm else ""
            tit = norm_title(tm.group(1)) if tm else ""
            new_auth = (sc_by_doi.get(doi) if doi else None) or (sc_by_title.get(tit) if tit else None)
            if new_auth:
                fixed_scopus_full += 1
            else:
                new_auth = fallback_fix_uncommaed(am.group(2))
                fixed_fallback += 1
            entry = entry[:am.start(2)] + new_auth + entry[am.end(2):]
        # Clean stray space before closing brace from dagger removal e.g. 'Agents †}}' -> 'Agents}}'
        entry = entry.replace(" \u2020", "").replace("\u2020", "")
        entry = to_latex_ascii(entry)
        return entry

    new_bib = re.sub(r"@\w+\{[^,]+,.*?\n\}", fix_entry, bib, flags=re.S)

    # Verify zero remaining non-ASCII and zero uncommaed Scopus authors
    rem_non_ascii = [(i + 1, ch, hex(ord(ch))) for i, line in enumerate(new_bib.splitlines()) for ch in line if ord(ch) > 127]
    rem_uncommaed = []
    for m in re.finditer(r"@\w+\{([^,]+),(.*?)\n\}", new_bib, re.S):
        am = re.search(r"\bauthor\s*=\s*\{(.*?)\},?\s*$", m.group(2), re.M)
        if am and is_scopus_uncommaed(am.group(1)):
            rem_uncommaed.append((m.group(1), am.group(1)[:80]))

    with open(BIB_PATH, "w", encoding="utf-8") as f:
        f.write(new_bib)

    print(f"BibTeX fixed: {fixed_scopus_full} via Scopus full names, {fixed_fallback} via fallback.")
    print(f"Remaining non-ASCII in references.bib: {len(rem_non_ascii)} {rem_non_ascii[:5]}")
    print(f"Remaining uncommaed Scopus authors: {len(rem_uncommaed)} {rem_uncommaed[:5]}")

    # Clean titles in orthogonal_coding_matrix_240.csv (NBSP, curly quotes, dagger)
    with open(MAT_PATH, encoding="utf-8-sig") as f:
        rdr = csv.DictReader(f)
        fields = rdr.fieldnames
        rows = list(rdr)
    cleaned_titles = 0
    for r in rows:
        orig = r["Title"]
        t = orig.replace("\u00a0", " ").replace("\u2019", "'").replace("\u2018", "'").replace(" \u2020", "").replace("\u2020", "")
        t = re.sub(r"\s+", " ", t).strip()
        if t != orig:
            r["Title"] = t
            cleaned_titles += 1
    with open(MAT_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"Cleaned {cleaned_titles} titles in {MAT_PATH}.")


if __name__ == "__main__":
    main()
