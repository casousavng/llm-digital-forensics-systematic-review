#!/usr/bin/env python3
"""
plagiarism_audit.py
Audits the full modular LaTeX manuscript (resolving \input{...}) for:
1. Direct statutory/standards verbatim strings (ISO/IEC 27037, NIST, GDPR, Daubert)
2. Academic clichés and low-rigor LLM filler phrases
3. LaTeX environment & curly brace balance
"""
import os
import re
from collections import Counter


def load_modular_tex(main_path="latex/main.tex"):
    base_dir = os.path.dirname(os.path.abspath(main_path))
    with open(main_path, "r", encoding="utf-8") as f:
        text = f.read()

    def _resolve(m):
        rel = m.group(1).strip()
        if not rel.endswith(".tex"):
            rel += ".tex"
        target = os.path.join(base_dir, rel)
        if os.path.exists(target):
            with open(target, "r", encoding="utf-8") as sf:
                return sf.read()
        return m.group(0)

    return re.sub(r"\\input\{([^}]+)\}", _resolve, text)


def main():
    text = load_modular_tex("latex/main.tex")

    verbatim_risks = [
        "processing of personal data in such a manner that",
        "can no longer be attributed to a specific data subject",
        "without the use of additional information",
        "kept separately and subject to technical and organisational measures",
        "all the means reasonably likely to be used",
        "technical and organisational measures",
        "freely given, specific, informed and unambiguous",
        "process of identifying, collecting, acquiring and preserving",
        "preserving the integrity of digital evidence",
        "general acceptance in the particular field in which it belongs",
        "whether the theory or technique can be and has been tested",
        "known or potential rate of error",
    ]

    print("==================================================")
    print("     SYSTEMATIC LIT-REVIEW PLAGIARISM AUDIT       ")
    print("==================================================")

    statutory_matches = 0
    for vr in verbatim_risks:
        matches = len(re.findall(r"\b" + re.escape(vr) + r"\b", text, re.IGNORECASE))
        if matches > 0:
            print(f"[ALERT] Direct Statutory Match: '{vr}' -> {matches} occurrence(s)")
            statutory_matches += matches

    if statutory_matches == 0:
        print("[PASS] Zero verbatim statutory strings detected.")

    cliches = [
        "paves the way", "game changer", "double edged sword", "double-edged sword",
        "in today's digital age", "in recent years", "it goes without saying",
        "needless to say", "last but not least", "at the end of the day",
        "plays a pivotal role", "silver bullet", "paradigm shift",
        "delve", "tapestry", "testament to", "landscape of"
    ]

    print("\n--- Academic Clichés & LLM Fingerprint Audit ---")
    cliche_matches = 0
    for c in cliches:
        matches = len(re.findall(r"\b" + re.escape(c) + r"\b", text, re.IGNORECASE))
        if matches > 0:
            print(f"[ALERT] Found cliché: '{c}' -> {matches} occurrence(s)")
            cliche_matches += matches

    if cliche_matches == 0:
        print("[PASS] Zero academic clichés / LLM fingerprints found.")

    print("\n--- Structural & LaTeX Integrity Check ---")
    begins = re.findall(r"\\begin\{([a-zA-Z0-9*]+)\}", text)
    ends = re.findall(r"\\end\{([a-zA-Z0-9*]+)\}", text)
    cb = Counter(begins)
    ce = Counter(ends)

    if cb == ce:
        print(f"[PASS] All {len(begins)} LaTeX environments balanced.")
    else:
        print(f"[FAIL] Unbalanced environments: begins={cb - ce}, ends={ce - cb}")

    open_b = text.count("{")
    close_b = text.count("}")
    if open_b == close_b:
        print(f"[PASS] Curly braces balanced: {open_b} pairs.")
    else:
        print(f"[FAIL] Braces mismatch: {open_b} open vs {close_b} close.")

    print("==================================================")
    if statutory_matches == 0 and cliche_matches == 0 and cb == ce and open_b == close_b:
        print("AUDIT RESULT: 100% CLEAN - READY FOR COMPILATION & SUBMISSION")
    else:
        print(f"AUDIT RESULT: ISSUES DETECTED ({statutory_matches} statutory, {cliche_matches} clichés)")
    print("==================================================")


if __name__ == "__main__":
    main()
