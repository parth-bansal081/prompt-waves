from typing import List, Dict


def chunk_text(text: str, size: int = 800, overlap: int = 150) -> List[Dict[str, int | str]]:
    if not text:
        return []

    chunks = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + size, text_len)

        if end < text_len:
            whitespace_pos = text.rfind(" ", start + size // 2, end)
            if whitespace_pos != -1:
                end = whitespace_pos + 1
            else:
                newline_pos = text.rfind("\n", start + size // 2, end)
                if newline_pos != -1:
                    end = newline_pos + 1

        chunk_text = text[start:end]
        chunks.append({
            "start": start,
            "end": end,
            "text": chunk_text
        })

        if end >= text_len:
            break

        start = end - overlap
        if start < 0:
            start = 0
        if start >= end:
            start = end

    return chunks