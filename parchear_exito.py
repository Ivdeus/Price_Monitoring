import glob
import re

for path in sorted(glob.glob("scraper_*.py")):
    if "homecenter_easy" in path:
        continue
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    print(f"\n=== {path} ===")
    for i, line in enumerate(lines, 1):
        if "def scrape_exito" in line or "Usando proxy residencial rotativo" in line:
            print(f"  Línea {i}: {line.strip()}")
