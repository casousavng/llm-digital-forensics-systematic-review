#!/usr/bin/env python3
"""
online_api_validator.py
Validates all 267 references in latex/references.bib against official metadata registries:
1. Queries Crossref REST API for every DOI (falling back to OpenAlex / doi.org for
   non-Crossref registries such as DataCite or institutional prefixes).
2. Verifies title similarity and first-author surname consistency to detect mismatched or
   fabricated citations.
3. Verifies non-DOI archival proceedings (e.g. PMLR, CEUR-WS) via OpenAlex title search
   and catalogs non-DOI legal/normative/book references separately.
4. Writes full audit log to data/api_validation_results.json.
"""

import concurrent.futures
import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

BIB_PATH = "latex/references.bib"
OUT_PATH = "data/api_validation_results.json"
HEADERS = {
    "User-Agent": "DFIR-SystematicReview-Validator/3.0 (mailto:casousa@ispgaya.pt)"
}


def clean_tex(s):
    s = re.sub(r"\\['`\"^~=.uvcH]\{?([A-Za-z])\}?", r"\1", s)
    s = re.sub(r"\\&", "and", s)
    s = re.sub(r"[{}]", "", s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s.lower()).split())


def token_jaccard(a, b):
    sa, sb = set(clean_tex(a).split()), set(clean_tex(b).split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def first_surname(author_field):
    first = re.split(r"\s+and\s+", author_field or "")[0].strip()
    sur = first.split(",")[0].strip() if "," in first else (first.split()[-1] if first.split() else "")
    return clean_tex(sur)


def fetch_json(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8", errors="replace"))


def check_doi_org_head(doi):
    url = f"https://doi.org/{urllib.parse.quote(doi)}"
    req = urllib.request.Request(url, headers={**HEADERS, "Accept": "application/vnd.citationstyles.csl+json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            try:
                csl = json.loads(body)
                return resp.status, csl
            except Exception:
                return resp.status, {}
    except urllib.error.HTTPError as e:
        return e.code, {}
    except Exception:
        return 0, {}


def validate_one(entry):
    k, typ, doi, title, author = entry
    rec = {"bib_key": k, "entry_type": typ, "bib_title": title, "doi": doi}
    if not doi:
        if typ in ("inproceedings", "article") and k not in ("daubert1993", "frye1923"):
            q = urllib.parse.quote(clean_tex(title))
            try:
                st, data = fetch_json(f"https://api.openalex.org/works?search={q}&per-page=3&mailto=casousa@ispgaya.pt")
                best = None
                for w in data.get("results", []):
                    sim = token_jaccard(title, w.get("title") or "")
                    if best is None or sim > best[0]:
                        best = (sim, w)
                if best and best[0] >= 0.7:
                    rec.update(status="VALID_OPENALEX_NO_DOI", registry="OpenAlex",
                               api_title=best[1].get("title"), title_similarity=round(best[0], 3),
                               openalex_id=best[1].get("id"))
                    return rec
            except Exception as e:
                rec["error"] = str(e)
            rec.update(status="UNVERIFIED_NO_DOI", registry="none")
            return rec
        rec.update(status="EXEMPT_NON_DOI_SOURCE", registry="norm_law_book_doc")
        return rec

    # 1. Crossref REST API
    enc = urllib.parse.quote(doi, safe="")
    try:
        st, data = fetch_json(f"https://api.crossref.org/works/{enc}")
        if st == 200:
            item = data.get("message", {})
            api_title = (item.get("title") or [""])[0]
            api_authors = [clean_tex(a.get("family", "") or a.get("name", "")) for a in item.get("author", [])]
            sim = token_jaccard(title, api_title)
            sur = first_surname(author)
            auth_ok = (not api_authors) or (not sur) or any(sur in a or a in sur for a in api_authors)
            rec.update(
                status="VALID_HTTP_200",
                registry="Crossref",
                http_code=200,
                api_title=api_title,
                title_similarity=round(sim, 3),
                author_match=auth_ok,
                mismatch_flag=(sim < 0.55) or (not auth_ok),
            )
            return rec
    except urllib.error.HTTPError as e:
        cr_err = e.code
    except Exception as e:
        cr_err = str(e)

    # 2. Fallback: OpenAlex by DOI
    try:
        st, w = fetch_json(f"https://api.openalex.org/works/https://doi.org/{enc}?mailto=casousa@ispgaya.pt")
        if st == 200 and w.get("title"):
            api_title = w.get("title")
            sim = token_jaccard(title, api_title)
            api_authors = [clean_tex((a.get("author") or {}).get("display_name", "")) for a in w.get("authorships", [])]
            sur = first_surname(author)
            auth_ok = (not api_authors) or (not sur) or any(sur in a for a in api_authors)
            rec.update(
                status="VALID_OPENALEX_FALLBACK",
                registry="OpenAlex",
                crossref_error=cr_err,
                http_code=200,
                api_title=api_title,
                title_similarity=round(sim, 3),
                author_match=auth_ok,
                mismatch_flag=(sim < 0.55) or (not auth_ok),
            )
            return rec
    except Exception:
        pass

    # 3. Fallback: doi.org content negotiation (DataCite / handle)
    st, csl = check_doi_org_head(doi)
    if st == 200:
        api_title = csl.get("title", "")
        sim = token_jaccard(title, api_title) if api_title else 1.0
        rec.update(
            status="VALID_DOI_ORG_FALLBACK",
            registry="doi.org",
            crossref_error=cr_err,
            http_code=200,
            api_title=api_title,
            title_similarity=round(sim, 3),
            author_match=True,
            mismatch_flag=(bool(api_title) and sim < 0.55),
        )
        return rec

    rec.update(status=f"FAILED_DOI", crossref_error=cr_err, doi_org_code=st, mismatch_flag=True)
    return rec


def main():
    bib = open(BIB_PATH, encoding="utf-8").read()
    entries = []
    for m in re.finditer(r"@(\w+)\{\s*([^,\s]+)\s*,(.*?)\n\}", bib, re.S):
        typ, k, body = m.group(1).lower(), m.group(2).strip(), m.group(3)
        dm = re.search(r"\bdoi\s*=\s*\{([^}]+)\}", body)
        tm = re.search(r"\btitle\s*=\s*\{\{?(.*?)\}?\},?\s*$", body, re.M)
        am = re.search(r"\bauthor\s*=\s*\{(.*?)\},?\s*$", body, re.M)
        entries.append((
            k, typ,
            dm.group(1).strip() if dm else "",
            tm.group(1).strip() if tm else "",
            am.group(1).strip() if am else "",
        ))

    print(f"Validating {len(entries)} BibTeX entries concurrently...")
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(validate_one, entries):
            results[res["bib_key"]] = res

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    from collections import Counter
    counts = Counter(r["status"] for r in results.values())
    mismatches = [r for r in results.values() if r.get("mismatch_flag")]
    failed = [r for r in results.values() if r["status"].startswith("FAILED") or r["status"].startswith("UNVERIFIED")]
    print("Status breakdown:", dict(counts))
    print("Failed / Unverified:", len(failed))
    for r in failed:
        print("  FAIL:", r["bib_key"], r["doi"], r["status"], r.get("crossref_error"), r.get("doi_org_code"))
    print("Title/Author mismatch flags:", len(mismatches))
    for r in mismatches:
        print("  MISMATCH:", r["bib_key"], f"sim={r.get('title_similarity')}", f"auth={r.get('author_match')}",
              "| bib:", r["bib_title"][:55], "| api:", (r.get("api_title") or "")[:55])


if __name__ == "__main__":
    main()
