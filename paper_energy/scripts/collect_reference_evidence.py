"""Collect public primary-source records needed beyond Crossref metadata."""
import json
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import requests


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "reference_revision"


def get(url):
    response = requests.get(url, timeout=25)
    response.raise_for_status()
    response.encoding = "utf-8"
    return response


def main():
    records = {}
    for key, url in {
        "R12": "https://api.openreview.net/notes?id=IrL6vRYNS3Z",
        "R12_v2": "https://api2.openreview.net/notes?id=IrL6vRYNS3Z",
    }.items():
        try:
            data = get(url).json()
            records[key] = {"url": url, "data": data}
            print(key, json.dumps(data, ensure_ascii=True)[:12000], flush=True)
        except (requests.RequestException, ValueError) as exc:
            records[key] = {"url": url, "error": str(exc)}
    for year, key, phrase in (
        (2023, "R22", "Unexpected Improvements to Expected Improvement"),
        (2022, "R23", "Joint Entropy Search for Multi-Objective"),
        (2025, "R25", "MOBO-OSD"),
    ):
        try:
            index = get(f"https://proceedings.neurips.cc/paper_files/paper/{year}")
            soup = BeautifulSoup(index.text, "html.parser")
            link = next(a for a in soup.find_all("a", href=True) if phrase in a.get_text())
            response = get(urljoin(index.url, link["href"]))
            (OUT / (key + "_publisher.html")).write_text(response.text, encoding="utf-8")
            soup = BeautifulSoup(response.text, "html.parser")
            meta = {}
            for tag in soup.find_all("meta"):
                name = tag.get("name", "")
                if name.startswith("citation_"):
                    meta.setdefault(name, []).append(tag.get("content", ""))
            records[key] = {"url": response.url, "meta": meta,
                            "text": soup.get_text(" ", strip=True)}
            print(key, json.dumps(records[key], ensure_ascii=True)[:7000], flush=True)
        except (requests.RequestException, ValueError, StopIteration) as exc:
            records[key] = {"error": str(exc)}
    cache = json.loads((OUT / "crossref_metadata.json").read_text(encoding="utf-8"))
    for key in ("EnergyDual2025", "EnergyCoupled2025", "EnergyCalibration2025",
                "EnergyHierarchical2026", "Metaheuristics2024", "PhysicalIdentification2025"):
        url = cache[key]["message"]["link"][0]["URL"]
        try:
            response = get(url)
            (OUT / (key + "_publisher.xml")).write_text(response.text, encoding="utf-8")
            soup = BeautifulSoup(response.text, "xml")
            abstract = soup.find("description") or soup.find("abstract")
            records[key] = {"url": response.url, "abstract": abstract.get_text(" ", strip=True) if abstract else "",
                            "text": soup.get_text(" ", strip=True)[:12000]}
            print(key, json.dumps(records[key], ensure_ascii=True)[:7000], flush=True)
        except (requests.RequestException, ValueError) as exc:
            records[key] = {"url": url, "error": str(exc)}
            print(key, str(exc), flush=True)
    for key, title in {
        "R7": "Generative Parameter Identification of Electrochemical Model of Lithium-Ion Batteries via Response-Guided Distribution Learning",
        "R16": "Battery Fast-Charging Protocol Design via Large Language Model-Informed Multiobjective Bayesian Optimization",
    }.items():
        try:
            response = requests.get("https://api.crossref.org/works", params={"query.title": title, "rows": 3}, timeout=25)
            response.raise_for_status()
            items = response.json()["message"]["items"]
            records[key] = {"query": title, "url": response.url,
                            "matches": [{k: m.get(k) for k in ("title", "DOI", "score", "container-title", "published")}
                                        for m in items]}
            print(key, json.dumps(records[key], ensure_ascii=True), flush=True)
        except (requests.RequestException, ValueError) as exc:
            records[key] = {"query": title, "error": str(exc)}
    (OUT / "additional_publication_evidence.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
