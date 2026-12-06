"""Save primary publication pages and readable metadata for reference checking."""
import json
from pathlib import Path

from bs4 import BeautifulSoup
import requests


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "reference_revision"
PAGES = {
    "R12": "https://openreview.net/forum?id=IrL6vRYNS3Z",
    "R13": "https://proceedings.iclr.cc/paper_files/paper/2024/hash/84b8d9fcb4e262fcd429544697e1e720-Abstract-Conference.html",
    "R21": "https://proceedings.iclr.cc/paper_files/paper/2026/hash/85381f4549b5ddf1d48e2e287d7d3d15-Abstract-Conference.html",
    "R24": "https://proceedings.mlr.press/v306/yang26af.html",
    "GPML": "https://gaussianprocess.org/gpml/",
    "EHVI2020": "https://proceedings.neurips.cc/paper/2020/hash/6fec24eac8f18ed793f5eaad3dd7977c-Abstract.html",
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    result = {}
    for key, url in PAGES.items():
        try:
            response = requests.get(url, timeout=25)
            response.raise_for_status()
            response.encoding = "utf-8"
            (OUT / (key + "_publisher.html")).write_text(response.text, encoding="utf-8")
            soup = BeautifulSoup(response.text, "html.parser")
            meta = {}
            for tag in soup.find_all("meta"):
                name = tag.get("name", "")
                if name.startswith("citation_"):
                    meta.setdefault(name, []).append(tag.get("content", ""))
            selected = [
                {"text": a.get_text(" ", strip=True), "href": a.get("href")}
                for a in soup.find_all("a", href=True)
                if any(s in a.get_text(" ", strip=True).lower()
                       for s in ("bayesian", "constraint", "bibtex", "pdf", "gaussian", "book"))
            ]
            body = soup.find("div", class_="main-container") or soup.find("main") or soup.body or soup
            result[key] = {"url": response.url, "checked": "2026-12-06", "meta": meta,
                           "links": selected, "text": body.get_text(" ", strip=True)}
            print(key, json.dumps({"meta": meta, "links": selected[:30],
                                   "text": result[key]["text"][:4500]}, ensure_ascii=True), flush=True)
        except requests.RequestException as exc:
            result[key] = {"url": url, "error": str(exc)}
            print(key, str(exc), flush=True)
    (OUT / "publication_pages.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
