#!/usr/bin/env python3
import os
import sys
import time
import subprocess

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
LATEX_DIR = os.path.join(PROJECT_DIR, "latex")
TECTONIC = "/Users/andresousa/Documents/Meus Desenvolvimentos/Ferramentas minhas/editor_latex/Vendor/tectonic"

def get_mtimes():
    mtimes = {}
    for root, _, files in os.walk(LATEX_DIR):
        for f in files:
            if f.endswith(('.tex', '.bib', '.cls')):
                p = os.path.join(root, f)
                try:
                    mtimes[p] = os.path.getmtime(p)
                except OSError:
                    pass
    return mtimes

def compile_pdf():
    print("\n[WATCH] Change detected. Compiling main.tex...")
    t0 = time.time()
    res = subprocess.run([TECTONIC, "main.tex"], cwd=LATEX_DIR)
    elapsed = time.time() - t0
    if res.returncode == 0:
        print(f"[WATCH] Success in {elapsed:.2f}s -> latex/main.pdf updated!\n")
    else:
        print(f"[WATCH] Error during compilation (exit {res.returncode})\n")

def main():
    print(f"[WATCH] Watching {LATEX_DIR} for changes...")
    print("[WATCH] Press Ctrl+C to stop.")
    last_state = get_mtimes()
    try:
        while True:
            time.sleep(0.5)
            curr_state = get_mtimes()
            if curr_state != last_state:
                last_state = curr_state
                compile_pdf()
    except KeyboardInterrupt:
        print("\n[WATCH] Stopped.")

if __name__ == "__main__":
    main()
