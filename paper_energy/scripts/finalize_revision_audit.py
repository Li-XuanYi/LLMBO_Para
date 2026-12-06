"""Report verified bibliography coverage and protect the accepted result assets."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

import bibtexparser


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent if (ROOT.parent / ".git").exists() else ROOT.parent / "LLMBO_Para"
BASE_COMMIT = "832352dd618faf68874d725cfc0d1d38298f66a1"
OUT = ROOT / "evidence/reference_revision"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def baseline(relative):
    return subprocess.check_output(["git", "-C", str(REPO), "show",
                                    f"{BASE_COMMIT}:paper_energy/{relative}"])


def text(value):
    return str(value).replace("|", r"\|").replace("\n", " ")


def main():
    entries = json.loads((OUT / "verified_entries.json").read_text(encoding="utf-8"))
    old = {e.key: {f.key: f.value for f in e.fields}
           for e in bibtexparser.parse_file(str(OUT / "original_references.bib")).entries}
    aux = (ROOT / "tmp/build/main.aux").read_text(encoding="utf-8")
    numbered = re.findall(r"\\bibcite\{([^}]+)\}\{\{(\d+)\}", aux)
    assert len(numbered) == len(entries) == 35
    assert len({key for key, _ in numbered}) == 35
    locations = {key: [] for key in entries}
    for path in sorted((ROOT / "sections").glob("*.tex")):
        section = {"01": "1", "02": "2", "03": "3", "04": "4"}.get(path.name[:2])
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in re.finditer(r"\\(?:refnote|cite)\{([^}]+)\}", line):
                for key in match[1].split(","):
                    assert key in entries, (path.name, line_number, key)
                    locations[key].append(f"Section {section}, `{path.name}:{line_number}`")
    assert all(locations.values())
    dois = [e["doi"].lower() for e in entries.values() if "doi" in e]
    assert len(dois) == len(set(dois))
    added = sorted(set(entries) - set(old))
    removed = sorted(set(old) - set(entries))
    energy = [key for key, e in entries.items() if e.get("journal") == "Energy"]
    rows = []
    for key, number in numbered:
        e = entries[key]
        venue = e.get("journal", e.get("booktitle", e.get("publisher", "")))
        details = "; ".join(f"{name}: {e[name]}" for name in
                            ("volume", "number", "pages") if name in e)
        source = "https://doi.org/" + e["doi"] if "doi" in e else e["url"]
        rows.append("| " + " | ".join(map(text, [number, key, e["title"], e["author"],
                    venue, e["year"], details, source, "Published", "; ".join(dict.fromkeys(locations[key]))])) + " |")
    report = [
        "# Reference verification record", "", "Verified on 2026-12-06.", "",
        "35 references: 12 added, 2 removed, and 5 published in Energy. "
        "Three existing publication records (R12, R13, R21) were updated to verified conference records. "
        "Author and other bibliographic metadata were also normalized against the stored records.", "",
        "## Verification basis", "",
        "Journal metadata were checked against DOI/Crossref records and available publisher records; "
        "conference metadata were checked against official proceedings or conference pages. "
        "The original source responses are preserved in this directory. "
        "Conference papers without an assigned DOI retain their official URL here; a DOI was not invented. "
        "Long URLs are omitted from the typeset bibliography to avoid overflow, while the identifying publication data remain.", "",
        "## Complete bibliography and citation locations", "",
        "| No. | Key | Paper or book | Authors in order | Venue | Year | Volume / issue / pages | DOI or official source | Status | Citation location |",
        "|---|---|---|---|---|---|---|---|---|---|", *rows, "",
        "## Changes", "", "Added: " + ", ".join(f"`{k}`" for k in added) + ".", "",
        "Removed: `R7` (initial submission) and `R16` (unpublished manuscript). "
        "A verifiable published version was not established; neither remains in the final bibliography or body citations.", "",
        "Publication-record updates: `R12` uses the official ICLR 2022 record; `R13` uses ICLR 2024 "
        "instead of the preprint; `R21` uses ICLR 2026 instead of the preprint.", "",
        "Citation changes cover Sections 1-4. Each comparator is cited at its own description. "
        "The additions support recent battery identification, multiphysics calibration, GP regression, "
        "Sobol sampling, maximin selection, EHVI, HV, and IGD+. No unused NSGA-II citation was added.", "",
        "## Unresolved reference records", "",
        "None among the retained 35 entries. The two excluded manuscripts remain documented only in "
        "the original inventory and this revision record.", "",
    ]
    (OUT / "reference_verification.md").write_text("\n".join(report), encoding="utf-8")

    preservation = {"compared_against_commit": BASE_COMMIT, "unchanged_groups": {}, "equations": {},
                    "line_endings_only": []}
    tracked = subprocess.check_output(["git", "-C", str(REPO), "ls-tree", "-r", "-z", "--name-only",
                                       BASE_COMMIT, "paper_energy"]).decode("utf-8").split("\0")
    for folder in ("sections/generated", "figures", "evidence/exp1", "evidence/exp2", "evidence/exp3"):
        checked = []
        for item in tracked:
            relative = item.removeprefix("paper_energy/")
            if not relative.startswith(folder + "/"):
                continue
            current = ROOT / relative
            before_bytes = baseline(relative)
            assert current.is_file(), relative
            if current.read_bytes() != before_bytes:
                assert current.suffix in {".tex", ".py", ".md", ".txt", ".csv", ".json", ".svg"}, relative
                before_text = before_bytes.decode("utf-8").replace("\r\n", "\n")
                assert current.read_text(encoding="utf-8") == before_text, relative
                preservation["line_endings_only"].append(relative)
            checked.append(relative)
        preservation["unchanged_groups"][folder] = checked
    pattern = re.compile(r"\\begin\{(equation\*?|align\*?|gather\*?)\}.*?\\end\{\1\}", re.S)
    for name in ("02_model_problem.tex", "03_proposed_method.tex", "04_experiments.tex"):
        # Compare whole environments, not only their names.
        before = [m[0] for m in pattern.finditer(baseline("sections/" + name).decode("utf-8").replace("\r\n", "\n"))]
        after = [m[0] for m in pattern.finditer((ROOT / "sections" / name).read_text(encoding="utf-8"))]
        assert before == after, name
        preservation["equations"][name] = {"count": len(after), "unchanged": True}
    (OUT / "preservation_check.json").write_text(json.dumps(preservation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"references": len(entries), "added": len(added), "removed": len(removed),
                      "energy": len(energy), "all_cited": True, "unique_dois": True,
                      "protected_files_unchanged": sum(map(len, preservation["unchanged_groups"].values())),
                      "equations_unchanged": True}))


if __name__ == "__main__":
    main()
