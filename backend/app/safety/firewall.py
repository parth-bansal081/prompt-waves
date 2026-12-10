def scan_document(doc: dict) -> dict:
    return {"status": "clean", "reason": None, "regex_hits": []}


def scan_chunk(chunk: dict) -> dict:
    return {"status": "clean", "reason": None, "regex_hits": []}