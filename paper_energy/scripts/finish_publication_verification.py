"""Resolve remaining conference records and preserve primary-source evidence."""
import json
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import requests


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "reference_revision"


def save_page(key, url):
    response = requests.get(url, timeout=25)
    response.raise_for_status()
    response.encoding = "utf-8"
    (OUT / f"{key}_publisher.html").write_text(response.text, encoding="utf-8")
    soup = BeautifulSoup(response.text, "html.parser")
    metadata = {}
    for tag in soup.find_all("meta"):
        name = tag.get("name", "")
        if name.startswith("citation_"):
            metadata.setdefault(name, []).append(tag.get("content", ""))
    return soup, {"url": response.url, "checked": "2026-12-06", "meta": metadata,
                  "text": soup.get_text(" ", strip=True)}


def main():
    records = {}
    targets = {
        "R12_index": "https://iclr.cc/virtual/2022/papers.html",
        "R25_index": "https://proceedings.neurips.cc/paper_files/paper/2025",
        "HV2007": "https://link.springer.com/chapter/10.1007/978-3-540-70928-2_64",
        "IGDPlus2015": "https://link.springer.com/chapter/10.1007/978-3-319-15892-1_8",
    }
    for key, url in targets.items():
        try:
            soup, records[key] = save_page(key, url)
            if key.endswith("_index"):
                phrase = "augmenting acquisition" if key == "R12_index" else "orthogonal search"
                matches = [a for a in soup.find_all("a", href=True)
                           if phrase in a.get_text(" ", strip=True).casefold()]
                records[key]["matches"] = [{"text": a.get_text(" ", strip=True),
                                            "url": urljoin(url, a["href"])} for a in matches]
                for link in matches[:1]:
                    _, records[key.removesuffix("_index")] = save_page(
                        key.removesuffix("_index"), urljoin(url, link["href"]))
            print(key, json.dumps({"meta": records[key]["meta"],
                                    "matches": records[key].get("matches", []),
                                    "excerpt": records[key]["text"][:600] if not key.endswith("_index") else ""},
                                   ensure_ascii=True), flush=True)
        except requests.RequestException as exc:
            records[key] = {"url": url, "error": str(exc)}
            print(key, str(exc), flush=True)
    (OUT / "final_publication_evidence.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
