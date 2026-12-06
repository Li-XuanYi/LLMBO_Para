"""Render every manuscript page and the frozen selected figures for inspection."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps
from pypdf import PdfReader
import pypdfium2 as pdfium

PROJECT = Path(__file__).resolve().parents[1]
QA = PROJECT / "tmp/qa"


def contact_sheet(paths: list[Path], target: Path, columns: int, size: tuple[int, int]) -> None:
    width, height = size
    sheet = Image.new("RGB", (columns * width, math.ceil(len(paths) / columns) * height), "#dce2e5")
    draw = ImageDraw.Draw(sheet)
    for index, path in enumerate(paths):
        picture = Image.open(path).convert("RGB")
        picture.thumbnail((width - 20, height - 42))
        x = (index % columns) * width + (width - picture.width) // 2
        y = (index // columns) * height + 10
        sheet.paste(picture, (x, y))
        draw.text(((index % columns) * width + 10, (index // columns + 1) * height - 26), path.stem, fill="black")
    sheet.save(target)


def render_pdf(path: Path, output: Path, scale: float = 1.4) -> list[Path]:
    output.mkdir(parents=True, exist_ok=True)
    document = pdfium.PdfDocument(path)
    paths = []
    for index in range(len(document)):
        page = document[index]
        bitmap = page.render(scale=scale)
        image = bitmap.to_pil().convert("RGB")
        destination = output / f"{path.stem}_p{index + 1:02}.png"
        image.save(destination)
        paths.append(destination)
        bitmap.close()
        page.close()
    document.close()
    return paths


def main() -> None:
    QA.mkdir(parents=True, exist_ok=True)
    manuscript = PROJECT / "main.pdf"
    if not manuscript.exists():
        manuscript = PROJECT / "tmp/build/main.pdf"
    pages = render_pdf(manuscript, QA / "pages", scale=1.7)
    current_pages = set(pages)
    for stale in (QA / "pages").glob("main_p*.png"):
        if stale not in current_pages:
            stale.unlink()
    contact_sheet(pages, QA / "manuscript_contact_sheet.png", 4, (370, 530))
    framework = render_pdf(PROJECT / "figures/framework.pdf", QA / "framework", scale=2.5)
    Image.open(framework[0]).save(PROJECT / "figures/framework_preview.png")
    selected = []
    for path in sorted((PROJECT / "figures/selected_results").rglob("*.pdf")):
        selected.extend(render_pdf(path, QA / "selected_results", scale=1.0))
    contact_sheet(selected, QA / "selected_results_contact_sheet.png", 2, (850, 620))
    reader = PdfReader(manuscript)
    section_text = []
    for index, page in enumerate(reader.pages):
        text = page.extract_text()
        (QA / f"page_{index + 1:02}.txt").write_text(text, encoding="utf-8")
        section_text.append({"page": index + 1, "text_characters": len(text), "opening": text[:110]})
    for stale in QA.glob("page_*.txt"):
        if re.fullmatch(r"page_\d+\.txt", stale.name) and int(stale.stem[5:]) > len(reader.pages):
            stale.unlink()
    abstract = (PROJECT / "sections/abstract.tex").read_text(encoding="utf-8")
    log = (PROJECT / "tmp/build/main.log").read_text(encoding="utf-8", errors="replace")
    warnings = [line for line in log.splitlines() if re.search(r"Overfull|Underfull|Warning|undefined|Missing character", line)]
    report = {"page_count": len(reader.pages), "abstract_word_count": len(abstract.split()),
              "log_warnings": warnings, "pages": section_text,
              "selected_figure_pdfs_rendered": len(selected)}
    (QA / "build_review.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True))


if __name__ == "__main__":
    main()
