import re
from collections import Counter
from pathlib import Path

import pymupdf
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import CHUNK_OVERLAP, CHUNK_SIZE, MARGIN_RATIO, PDF_DIR, TABLE_MAX_CHARS

BULLET_RE = re.compile(r"^\s*(?:[•●▪◦‣\-–*]|\d{1,3}[.)]|[a-zA-Z]\)|\(\w{1,3}\))\s+")
PAGE_NUMBER_RE = re.compile(r"^(page\s*)?\d+(\s*(of|/)\s*\d+)?$", re.IGNORECASE)
BOLD_FLAG = 16

# Default flags keep ligatures ("ﬁ") as one character, which breaks search.
# Without TEXT_PRESERVE_LIGATURES they come out as "fi". Images are not collected.
TEXT_FLAGS = pymupdf.TEXT_MEDIABOX_CLIP


def clean_text(text: str) -> str:
    text = text.replace("­", "").replace("​", "").replace(" ", " ")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def visual_lines(block: dict) -> list[dict]:
    """Lines as seen on the page. Justified text and wide word gaps make PyMuPDF split one
    row into several 'lines', so pieces sharing a baseline are merged back together."""
    rows: list[dict] = []
    for line in sorted(block["lines"], key=lambda l: (l["bbox"][1], l["bbox"][0])):
        text = "".join(s["text"] for s in line["spans"])
        if not text.strip():
            continue
        x0, y0, x1, y1 = line["bbox"]
        row = rows[-1] if rows else None
        if row and min(y1, row["y1"]) - max(y0, row["y0"]) > 0.5 * min(y1 - y0, row["y1"] - row["y0"]):
            row["parts"].append((x0, text.strip()))
            row["x0"], row["x1"] = min(row["x0"], x0), max(row["x1"], x1)
            row["y0"], row["y1"] = min(row["y0"], y0), max(row["y1"], y1)
        else:
            rows.append({"parts": [(x0, text.strip())], "x0": x0, "x1": x1, "y0": y0, "y1": y1})
    for row in rows:
        row["text"] = clean_text(" ".join(t for _, t in sorted(row["parts"])))
    return rows


def block_text(block: dict) -> str:
    """Rebuild a text block: join wrapped lines, keep real line breaks, bullets, dehyphenate."""
    lines = visual_lines(block)
    if not lines:
        return ""
    block_width = max(l["x1"] - l["x0"] for l in lines)
    result: list[str] = []
    prev_width = 0.0
    for line in lines:
        text = line["text"]
        width = line["x1"] - line["x0"]
        if not result or BULLET_RE.match(text) or prev_width < 0.8 * block_width:
            # first line, a new list item, or the previous line ended short: real break
            result.append(text)
        elif result[-1].endswith("-") and len(result[-1]) > 1 and result[-1][-2].isalpha() and text[:1].islower():
            result[-1] = result[-1][:-1] + text
        else:
            result[-1] += " " + text
        prev_width = width
    return "\n".join(result)


def block_style(block: dict) -> tuple[float, bool]:
    """Largest font size in the block, and whether every character is bold."""
    spans = [s for l in block["lines"] for s in l["spans"] if s["text"].strip()]
    if not spans:
        return 0.0, False
    size = max(s["size"] for s in spans)
    bold = all(s["flags"] & BOLD_FLAG or "bold" in s["font"].lower() for s in spans)
    return size, bold


def heading_prefix(text: str, size: float, bold: bool, body_size: float) -> str:
    """Markdown heading marker for large or bold short blocks, else ''."""
    if len(text) > 150 or text.count("\n") > 1:
        return ""
    ratio = size / body_size if body_size else 1.0
    if ratio >= 1.6:
        return "# "
    if ratio >= 1.3:
        return "## "
    if ratio >= 1.12 or (bold and ratio >= 0.95 and len(text) <= 100):
        return "### "
    return ""


def table_chunks(table) -> list[str]:
    """Markdown for a table, split into row groups that each repeat the header."""
    markdown = table.to_markdown().strip()
    lines = markdown.splitlines()
    if len(markdown) <= TABLE_MAX_CHARS or len(lines) < 4:
        return [markdown]
    header = lines[:2]
    chunks, current = [], []
    for row in lines[2:]:
        if current and len("\n".join(header + current + [row])) > TABLE_MAX_CHARS:
            chunks.append("\n".join(header + current))
            current = []
        current.append(row)
    if current:
        chunks.append("\n".join(header + current))
    return chunks


def is_real_table(table) -> bool:
    if table.row_count < 2 or table.col_count < 2:
        return False
    cells = [c for row in table.extract() for c in row]
    filled = [c for c in cells if c and c.strip()]
    return len(filled) >= max(2, len(cells) * 0.2)


def overlap_ratio(inner: pymupdf.Rect, outer: pymupdf.Rect) -> float:
    area = inner.get_area()
    return (inner & outer).get_area() / area if area else 0.0


def reading_order(items: list[dict], page_width: float) -> list[dict]:
    """Sort by position; in two-column areas read the whole left column, then the right.

    Items that cross the page's middle (full-width text, titles, wide tables) split the
    page into bands, and each band is ordered on its own.
    """
    mid, margin = page_width / 2, page_width * 0.05
    ordered, band = [], []

    def flush() -> None:
        left = [i for i in band if (i["bbox"].x0 + i["bbox"].x1) / 2 < mid]
        right = [i for i in band if i not in left]
        ordered.extend(sorted(left, key=lambda i: i["bbox"].y0))
        ordered.extend(sorted(right, key=lambda i: i["bbox"].y0))
        band.clear()

    for item in sorted(items, key=lambda i: (i["bbox"].y0, i["bbox"].x0)):
        if item["bbox"].x0 < mid - margin and item["bbox"].x1 > mid + margin:
            flush()
            ordered.append(item)
        else:
            band.append(item)
    flush()
    return ordered


def detect_boilerplate(pages: list[dict]) -> set[str]:
    """Normalised text that repeats in the top/bottom margin of many pages (headers, footers)."""
    counts: Counter[str] = Counter()
    for page in pages:
        seen = set()
        for block in page["blocks"]:
            if in_margin(block, page["height"]):
                seen.add(normalise(block_text(block)))
        counts.update(seen)
    threshold = max(2, len(pages) * 0.5)
    return {text for text, count in counts.items() if text and count >= threshold}


def in_margin(block: dict, page_height: float) -> bool:
    y0, y1 = block["bbox"][1], block["bbox"][3]
    return y1 <= page_height * MARGIN_RATIO or y0 >= page_height * (1 - MARGIN_RATIO)


def normalise(text: str) -> str:
    return re.sub(r"\d+", "#", " ".join(text.lower().split()))


def extract_page(page: dict, body_size: float, boilerplate: set[str], table_finder) -> str:
    tables = [t for t in table_finder.tables if is_real_table(t)]
    table_rects = [pymupdf.Rect(t.bbox) for t in tables]

    items = []
    for block in page["blocks"]:
        rect = pymupdf.Rect(block["bbox"])
        if any(overlap_ratio(rect, t) > 0.5 for t in table_rects):
            continue
        text = block_text(block)
        if not text:
            continue
        if in_margin(block, page["height"]):
            if PAGE_NUMBER_RE.match(text) or normalise(text) in boilerplate:
                continue
        size, bold = block_style(block)
        items.append({"bbox": rect, "text": heading_prefix(text, size, bold, body_size) + text})

    for table, rect in zip(tables, table_rects):
        items.append({"bbox": rect, "text": "\n\n".join(table_chunks(table))})

    return "\n\n".join(i["text"] for i in reading_order(items, page["width"]))


def load_pdf(path: Path) -> list[Document]:
    """Extract a digital PDF into one Document per page, with paragraphs, headings and tables kept."""
    try:
        pdf = pymupdf.open(path)
    except Exception as error:
        print(f"Skipping {path.name}: cannot open ({error})")
        return []

    with pdf:
        if pdf.needs_pass:
            print(f"Skipping {path.name}: password protected")
            return []

        pages = []
        sizes: Counter[float] = Counter()
        for page in pdf:
            blocks = [
                b for b in page.get_text("dict", flags=TEXT_FLAGS)["blocks"] if b["type"] == 0
            ]
            for block in blocks:
                for line in block["lines"]:
                    for span in line["spans"]:
                        sizes[round(span["size"], 1)] += len(span["text"].strip())
            pages.append({"blocks": blocks, "width": page.rect.width, "height": page.rect.height})

        body_size = sizes.most_common(1)[0][0] if sizes else 0.0
        boilerplate = detect_boilerplate(pages) if len(pages) >= 3 else set()

        docs = []
        for number, page in enumerate(pdf, start=1):
            text = extract_page(pages[number - 1], body_size, boilerplate, page.find_tables())
            if not text.strip():
                if page.get_images():
                    print(f"{path.name} page {number}: no text layer (scanned image), needs OCR")
                continue
            docs.append(
                Document(
                    page_content=text,
                    metadata={"source": path.name, "page": number},
                )
            )
    return docs


def load_pdfs(pdf_dir: Path) -> list[Document]:
    docs = []
    for path in sorted(pdf_dir.glob("*.pdf")):
        pages = load_pdf(path)
        print(f"Loaded {len(pages)} pages with text from {path.name}")
        docs.extend(pages)
    return docs


splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
)

if __name__ == "__main__":
    docs = load_pdfs(PDF_DIR)
    chunks = splitter.split_documents(docs)
    print(f"Split {len(docs)} pages into {len(chunks)} chunks")

    for chunk in chunks[:3]:
        print(f"[{chunk.metadata['source']} | page {chunk.metadata['page']}] {chunk.page_content[:100]!r}")
