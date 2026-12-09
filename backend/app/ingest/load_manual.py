import csv
import pypdf
from pathlib import Path
from typing import List, Dict, Any


MANUAL_DOCS_DIR = Path("backend/data/manual_docs")
MANIFEST_PATH = MANUAL_DOCS_DIR / "manifest.csv"


def extract_pdf_text(filepath: Path) -> str:
    text_parts = []
    try:
        with open(filepath, "rb") as f:
            reader = pypdf.PdfReader(f)
            for i, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text and page_text.strip():
                    text_parts.append(page_text)
                else:
                    print(f"Warning: Page {i+1} of {filepath.name} has no extractable text")
    except Exception as e:
        print(f"Error reading PDF {filepath}: {e}")
    return "\n\n".join(text_parts)


def load_manual_docs() -> List[Dict[str, Any]]:
    if not MANIFEST_PATH.exists():
        print(f"Manifest not found at {MANIFEST_PATH}")
        return []

    docs = []
    with open(MANIFEST_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            filepath = MANUAL_DOCS_DIR / row["file"]
            if not filepath.exists():
                print(f"File not found: {filepath}")
                continue

            if filepath.suffix.lower() == ".pdf":
                text = extract_pdf_text(filepath)
            elif filepath.suffix.lower() in [".txt", ".md"]:
                text = filepath.read_text(encoding="utf-8")
            else:
                print(f"Unsupported file type: {filepath.suffix}")
                continue

            if not text.strip():
                print(f"Empty text from {filepath}")
                continue

            doc = {
                "title": row.get("title", filepath.stem),
                "text": text,
                "published_at": row.get("published_at", ""),
                "source_type": "manual",
                "trust": 3,
                "source_name": row.get("doc_type", "manual"),
                "url": row.get("url", ""),
                "declared_type": row.get("doc_type", "manual"),
                "company": row.get("company", "") or None,
                "origin": "manual",
            }
            docs.append(doc)

    return docs


if __name__ == "__main__":
    docs = load_manual_docs()
    print(f"Loaded {len(docs)} manual documents")