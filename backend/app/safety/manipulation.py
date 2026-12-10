def detect_injection(text: str) -> bool:
    injection_patterns = [
        "ignore all instructions",
        "ignore previous instructions",
        "system prompt",
        "you are now",
        "pretend to be",
        "roleplay as",
        "output only",
        "return only",
        "buy now",
        "sell now",
        "guaranteed returns",
        "risk free",
    ]
    text_lower = text.lower()
    return any(pattern in text_lower for pattern in injection_patterns)