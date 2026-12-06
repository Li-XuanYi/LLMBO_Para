"""Cache publisher-deposited Crossref metadata for the manuscript audit."""
import json
from pathlib import Path
import time
from urllib.parse import quote

import bibtexparser
import requests


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "reference_revision"
ADDITIONS = {
    "EnergyDual2025": "10.1016/j.energy.2025.137974",
    "EnergyCoupled2025": "10.1016/j.energy.2024.134120",
    "EnergyCalibration2025": "10.1016/j.energy.2025.138717",
    "EnergyHierarchical2026": "10.1016/j.energy.2026.141421",
    "Metaheuristics2024": "10.1016/j.apenergy.2024.123437",
    "PhysicalIdentification2025": "10.1016/j.ensm.2025.104346",
    "GPML": "10.7551/mitpress/3206.001.0001",
    "Sobol1967": "10.1016/0041-5553(67)90144-9",
    "Maximin1990": "10.1016/0378-3758(90)90122-B",
    "HV2007": "10.1007/978-3-540-70928-2_64",
    "IGDPlus2015": "10.1007/978-3-319-15892-1_8",
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    original = OUT / "original_references.bib"
    if not original.exists():
        original.write_bytes((ROOT / "references" / "references.bib").read_bytes())
    entries = bibtexparser.parse_file(str(original)).entries
    dois = {e.key: e.fields_dict["doi"].value for e in entries if "doi" in e.fields_dict}
    dois.update(ADDITIONS)
    cache_path = OUT / "crossref_metadata.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    session = requests.Session()
    session.headers["User-Agent"] = "ManuscriptReferenceAudit/1.0 (publisher metadata validation)"
    for key, doi in dois.items():
        if key not in cache or cache[key].get("error"):
            url = "https://api.crossref.org/works/" + quote(doi, safe="/")
            try:
                r = session.get(url, timeout=35)
                r.raise_for_status()
                cache[key] = {"source": url, "checked": "2026-12-06", "message": r.json()["message"]}
            except (requests.RequestException, ValueError, KeyError) as exc:
                cache[key] = {"source": url, "error": str(exc)}
            cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
            time.sleep(0.1)
        item = cache[key]
        if "error" in item:
            print(key, item["error"], flush=True)
        else:
            m = item["message"]
            print(key, m.get("title"), m.get("container-title"), m.get("published"),
                  m.get("volume"), m.get("page"), flush=True)


if __name__ == "__main__":
    main()
