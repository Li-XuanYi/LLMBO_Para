"""Check labels and preserve all supplied Word values; render Word PDF for QA."""

import csv
import hashlib
import json
from pathlib import Path
import re
import zipfile
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw
import pypdf
import pypdfium2 as pdfium


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
W = "{" + NS["w"] + "}"
REPLACEMENTS = {
    "Full-Budget HV-AUC": "End-to-End HV-AUC",
    "Early 10-Round HV-AUC": "Post-Init Early10 HV-AUC",
}


def inspect(path):
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    paragraphs, tables = [], []
    for child in root.find("w:body", NS):
        if child.tag == W + "p":
            paragraphs.append("".join(node.text or "" for node in child.findall(".//w:t", NS)))
        elif child.tag == W + "tbl":
            tables.append([
                ["".join(node.text or "" for node in cell.findall(".//w:t", NS))
                 for cell in row.findall("w:tc", NS)]
                for row in child.findall("w:tr", NS)
            ])
    return paragraphs, tables


before = HERE / "消融实验结果_修改前备份.docx"
after = HERE / "消融实验结果_命名修订.docx"
old_paragraphs, old_tables = inspect(before)
new_paragraphs, new_tables = inspect(after)
assert old_paragraphs == new_paragraphs, "Unrequested paragraphs were added or modified."
assert len(old_tables) == len(new_tables) == 12
numeric = []
for old, new in zip(old_tables, new_tables):
    assert len(old) == len(new) == 9
    for old_row, new_row in zip(old, new):
        assert len(old_row) == len(new_row) == 5
        expected = old_row[0]
        for find, replacement in REPLACEMENTS.items():
            expected = expected.replace(find, replacement)
        assert new_row[0] == expected
        assert old_row[1:] == new_row[1:], "A supplied value or method header changed."
    numeric.extend(value for row in new[1:] for value in row[1:])
assert len(numeric) == 384

source_csv = ROOT / "outputs/ablation_figures_word_20261121/source_values.csv"
with source_csv.open(encoding="utf-8-sig", newline="") as stream:
    csv_values = [row["value"] for row in csv.DictReader(stream)]
assert csv_values == numeric
pdf_path = HERE / "消融实验结果_命名修订.pdf"
reader = pypdf.PdfReader(pdf_path)
pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
for old, new in REPLACEMENTS.items():
    assert old not in pdf_text
    assert len(re.findall(re.escape(new), pdf_text)) == 12

pdf = pdfium.PdfDocument(str(pdf_path))
previews = []
for page_no in range(len(pdf)):
    page = pdf[page_no]
    image = page.render(scale=1.5).to_pil().convert("RGB")
    image.save(HERE / f"word_page_{page_no + 1:02d}.png")
    image.thumbnail((600, 850))
    previews.append(image)
    page.close()
pdf.close()
contact = Image.new("RGB", (620 * 3, 890 * ((len(previews) + 2) // 3)), "#D8D8D8")
draw = ImageDraw.Draw(contact)
for index, image in enumerate(previews):
    x, y = (index % 3) * 620, (index // 3) * 890
    contact.paste(image, (x + 10, y + 25))
    draw.text((x + 10, y + 7), f"Page {index + 1}", fill="black")
contact.save(HERE / "word_contact_sheet.png")
evidence = {
    "source_before_sha256": hashlib.sha256(before.read_bytes()).hexdigest(),
    "source_after_sha256": hashlib.sha256(after.read_bytes()).hexdigest(),
    "numeric_values_verified_unchanged": 384,
    "source_csv_numeric_values_match": True,
    "original_paragraphs_unchanged": True,
    "new_Chinese_text_added": False,
    "label_replacements_per_metric": 12,
    "new_labels": list(REPLACEMENTS.values()),
    "pdf_pages": len(reader.pages),
}
(HERE / "label_verification.json").write_text(
    json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
print(json.dumps(evidence, ensure_ascii=False))
