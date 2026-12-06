"""Build the bibliography from cached publisher records, with sourced overrides."""
import json
import re
import unicodedata
from pathlib import Path

import bibtexparser


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "reference_revision"
REMOVED = {"R7", "R16"}
CONFERENCE_OVERRIDES = {
    "R12": {
        "author": "Hvarfner, Carl and Stoll, Danny and Souza, Artur and Lindauer, Marius and Hutter, Frank and Nardi, Luigi",
        "title": r"{$\pi$BO}: Augmenting Acquisition Functions with User Beliefs for Bayesian Optimization",
        "booktitle": "International Conference on Learning Representations",
        "year": "2022", "url": "https://iclr.cc/virtual/2022/poster/6843",
    },
    "R13": {
        "author": r"Liu, Tennison and Astorga, Nicol{\'a}s and Seedat, Nabeel and van der Schaar, Mihaela",
        "title": "Large Language Models to Enhance Bayesian Optimization",
        "booktitle": "International Conference on Learning Representations",
        "year": "2024", "pages": "31252--31284",
        "url": "https://proceedings.iclr.cc/paper_files/paper/2024/hash/84b8d9fcb4e262fcd429544697e1e720-Abstract-Conference.html",
    },
    "R21": {
        "author": "Yuan, Xinzhe and Chen, Zhuo and Zhang, Jianshu and Xiong, Huan and Ye, Nanyang and Li, Yuqiang and Gu, Qinying",
        "title": "Unleashing {LLMs} in Bayesian Optimization: Preference-Guided Framework for Scientific Discovery",
        "booktitle": "International Conference on Learning Representations",
        "year": "2026", "pages": "82348--82378",
        "url": "https://proceedings.iclr.cc/paper_files/paper/2026/hash/85381f4549b5ddf1d48e2e287d7d3d15-Abstract-Conference.html",
    },
    "R24": {
        "author": "Yang, Yaohong and Katt, Sammie and Kaski, Samuel",
        "title": r"Multi-Objective Bayesian Optimization via Adaptive {$\varepsilon$}-Constraints Decomposition",
        "booktitle": "Proceedings of the 43rd International Conference on Machine Learning",
        "series": "Proceedings of Machine Learning Research", "volume": "306",
        "year": "2026", "pages": "145028--145051", "publisher": "PMLR",
        "url": "https://proceedings.mlr.press/v306/yang26af.html",
    },
    "EHVI2020": {
        "author": "Daulton, Samuel and Balandat, Maximilian and Bakshy, Eytan",
        "title": "Differentiable Expected Hypervolume Improvement for Parallel Multi-Objective Bayesian Optimization",
        "booktitle": "Advances in Neural Information Processing Systems",
        "volume": "33", "year": "2020", "pages": "9851--9864",
        "url": "https://proceedings.neurips.cc/paper/2020/hash/6fec24eac8f18ed793f5eaad3dd7977c-Abstract.html",
    },
}


def tex(text):
    text = str(text).replace("\u2013", "--").replace("\u2014", "---")
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u00a0", " ")
    text = text.replace("&", r"\&")
    text = text.replace("\u03c0", r"{$\pi$}").replace("\u03b5", r"{$\varepsilon$}")
    text = unicodedata.normalize("NFD", text)
    for accent, command in (("\u0301", "'"), ("\u0308", '"'), ("\u0300", "`"), ("\u0302", "^")):
        text = re.sub(r"([A-Za-z])" + accent, lambda m: "{\\" + command + m[1] + "}", text)
    text.encode("ascii")
    return text


def protect_title(title):
    for word in ("MOBO-OSD", "PyBaMM", "ParEGO", "LiFePO4", "LLMs", "BORA", "P2D",
                 "DFN", "Bayesian", "Gaussian", "Doyle", "Fuller", "Newman", "Fisher"):
        title = re.sub(r"(?<![A-Za-z{])" + word + r"(?![A-Za-z}])", "{" + word + "}", title)
    return title


def crossref_entry(key, message):
    kind = "inproceedings" if message["type"] == "proceedings-article" else "article"
    if key == "GPML":
        kind = "book"
    if key in {"HV2007", "IGDPlus2015"}:
        kind = "inproceedings"
    date = message.get("published-print") or message.get("published") or {}
    year = date.get("date-parts", [[2007]])[0][0]
    fields = {
        "author": " and ".join(tex(a["family"]) + ", " + tex(a.get("given", ""))
                               for a in message["author"]),
        "title": protect_title(tex(message["title"][0])),
        "year": str(year),
    }
    venue = message.get("container-title", [])
    if venue:
        fields["journal" if kind == "article" else "booktitle"] = tex(venue[-1])
    for source, target in (("volume", "volume"), ("issue", "number"), ("page", "pages"), ("DOI", "doi")):
        if message.get(source):
            fields[target] = tex(message[source])
    if "pages" in fields:
        fields["pages"] = re.sub(r"(?<=\d)-(?=\d)", "--", fields["pages"])
    if key in {"R22", "R23", "R25"}:
        fields["booktitle"] = "Advances in Neural Information Processing Systems"
        fields["volume"] = {"R22": "36", "R23": "35", "R25": "38"}[key]
    if key in {"HV2007", "IGDPlus2015"}:
        fields["booktitle"] = "Evolutionary Multi-Criterion Optimization"
        fields["series"] = "Lecture Notes in Computer Science"
        fields["volume"] = "4403" if key == "HV2007" else "9019"
        fields["publisher"] = "Springer"
    if key == "GPML":
        fields.update(year="2006", publisher="MIT Press")
    return kind, fields


def main():
    cache = json.loads((OUT / "crossref_metadata.json").read_text(encoding="utf-8"))
    originals = bibtexparser.parse_file(str(OUT / "original_references.bib")).entries
    keys = [e.key for e in originals if e.key not in REMOVED]
    keys += [k for k in cache if k not in keys]
    keys.append("EHVI2020")
    entries = {}
    for key in keys:
        if key in CONFERENCE_OVERRIDES:
            kind, fields = "inproceedings", CONFERENCE_OVERRIDES[key].copy()
            fields["title"] = protect_title(fields["title"])
        else:
            kind, fields = crossref_entry(key, cache[key]["message"])
        entries[key] = {"type": kind, **fields}
    chunks = []
    for key, fields in entries.items():
        # Keep publisher links in the audit; long conference URLs overflow the
        # numeric bibliography and duplicate the identifying publication data.
        body = ",\n".join(f"  {name:<10} = {{{value}}}" for name, value in fields.items()
                          if name not in {"type", "url"})
        chunks.append(f"@{fields['type']}{{{key},\n{body}\n}}")
    (ROOT / "references" / "references.bib").write_text("\n\n".join(chunks) + "\n", encoding="ascii")
    (OUT / "verified_entries.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"total": len(entries), "removed": sorted(REMOVED),
                      "added": [k for k in entries if k not in {e.key for e in originals}],
                      "energy": [k for k, v in entries.items() if v.get("journal") == "Energy"]}))


if __name__ == "__main__":
    main()
