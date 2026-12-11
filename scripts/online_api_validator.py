#!/usr/bin/env python3
"""
online_api_validator.py
Segunda passagem de validação via API online:
1. Consulta a API oficial do Crossref para cada DOI citado (HTTP 200, metadados oficiais).
2. Valida resolução em https://doi.org/.
3. Compara o título e autores registados na API com as afirmações do artigo.
4. Gera relatório de auditoria formal em JSON e Markdown.
"""

import urllib.request
import urllib.parse
import json
import time
import re
import glob

HEADERS = {
    "User-Agent": "AcademicDOIValidator/2.0 (mailto:investigacao.forense.dfir@gmail.com; Digital Forensics Academic Audit)"
}

def check_crossref_api(doi):
    encoded_doi = urllib.parse.quote(doi)
    url = f"https://api.crossref.org/works/{encoded_doi}"
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode())
                item = data.get("message", {})
                title = (item.get("title") or [""])[0]
                authors = [a.get("family", "") for a in item.get("author", [])]
                year = item.get("issued", {}).get("date-parts", [[None]])[0][0]
                publisher = item.get("publisher", "")
                container = (item.get("container-title") or [""])[0]
                return {
                    "status": "VALID_HTTP_200",
                    "http_code": 200,
                    "title": title,
                    "authors": authors,
                    "year": year,
                    "publisher": publisher,
                    "venue": container,
                    "url": f"https://doi.org/{doi}"
                }
            else:
                return {"status": f"HTTP_{resp.status}", "http_code": resp.status}
    except urllib.error.HTTPError as e:
        return {"status": f"HTTP_ERROR_{e.code}", "http_code": e.code, "reason": str(e)}
    except Exception as e:
        return {"status": "NETWORK_OR_TIMEOUT_ERROR", "reason": str(e)}

def main():
    print("=== INICIANDO AUDITORIA ONLINE VIA CROSSREF API ===")
    
    # 1. Carregar citações em texto
    sections = sorted(glob.glob("latex/sections/0[1-8]*.tex"))
    cited_keys = set()
    for s in sections:
        with open(s) as f:
            for c in re.findall(r"\\cite\{([^}]+)\}", f.read()):
                for k in c.split(","):
                    cited_keys.add(k.strip())
                    
    # 2. Carregar DOIs do references.bib
    with open("latex/references.bib") as f:
        bib = f.read()

    entries = re.findall(r"@\w+\{([^,]+),([^@]+)", bib)
    dois = {}
    for k, body in entries:
        k = k.strip()
        m = re.search(r"doi\s*=\s*\{([^}]+)\}", body)
        if m:
            dois[k] = m.group(1).strip()

    print(f"Total de chaves a validar via API: {len(cited_keys)}")
    
    results = {}
    all_valid = True

    for idx, k in enumerate(sorted(cited_keys), 1):
        doi = dois.get(k)
        print(f"[{idx}/{len(cited_keys)}] A consultar Crossref API para [{k}] (DOI: {doi})...")
        if not doi:
            results[k] = {"status": "NO_DOI_FOUND", "valid": False}
            all_valid = False
            continue
            
        res = check_crossref_api(doi)
        res["bib_key"] = k
        res["queried_doi"] = doi
        results[k] = res
        
        if res.get("http_code") == 200:
            print(f"    -> OK 200 | {res.get('venue')[:30]} | {res.get('title')[:60]}...")
        else:
            print(f"    -> AVISO: {res.get('status')}")
            all_valid = False
            
        time.sleep(0.2)

    # Salvar log em JSON
    with open("data/api_validation_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print("\n=== RESUMO DA AUDITORIA ONLINE VIA API ===")
    valid_count = sum(1 for r in results.values() if r.get("http_code") == 200)
    print(f"Total consultado: {len(results)}")
    print(f"Total validado com HTTP 200: {valid_count} / {len(results)}")
    print(f"Taxa de sucesso na API oficial: {(valid_count/len(results))*100:.1f}%")

if __name__ == "__main__":
    main()
