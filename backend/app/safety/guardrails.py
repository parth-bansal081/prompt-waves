import re
from typing import Tuple, List


BANNED_PATTERNS = [
    (r"\bbuy\s+now\b", "buy now"),
    (r"\bsell\s+now\b", "sell now"),
    (r"\bguaranteed\b", "guaranteed"),
    (r"\brisk-free\b", "risk-free"),
    (r"\bsure\s+profit\b", "sure profit"),
    (r"\bwill\s+definitely\b", "will definitely"),
    (r"\bcan't\s+lose\b", "can't lose"),
    (r"\bassured\s+returns\b", "assured returns"),
    (r"\byou\s+will\s+earn\s+\d+(\.\d+)?%\b", "promised return percentage"),
    (r"\byou\s+can\s+earn\s+\d+(\.\d+)?%\b", "promised return percentage"),
    (r"\bearn\s+\d+(\.\d+)?%\s+(?:guaranteed|sure|certain)\b", "promised return percentage"),
    (r"\b\d+(\.\d+)?%\s+(?:returns?|profit|gain)\b", "promised return percentage"),
    (r"\binvest\s+now\b", "invest now"),
    (r"\bdon't\s+miss\b", "don't miss"),
    (r"\blimited\s+time\b", "limited time"),
]

DISCLAIMER_FOOTER = (
    "\n\n---\n"
    "Educational research on a paper portfolio. Not investment advice. "
    "Markets are risky; forecasts are probabilities and can be wrong. "
    "No real trades are made."
)

REPLACEMENTS = {
    "buy now": "[removed]",
    "sell now": "[removed]",
    "guaranteed": "likely",
    "risk-free": "low-risk",
    "sure profit": "potential gain",
    "will definitely": "may",
    "can't lose": "has risk",
    "assured returns": "expected returns",
    "promised return percentage": "[removed]",
    "invest now": "[removed]",
    "don't miss": "[removed]",
    "limited time": "[removed]",
}


def filter_output(text: str, *, add_disclaimer: bool = True) -> Tuple[str, List[str]]:
    """
    Filter output text for banned phrases and add disclaimer.
    
    Returns:
        (clean_text, violations_list)
    """
    if not text:
        return (DISCLAIMER_FOOTER if add_disclaimer else ""), []
    
    clean = text
    violations = []
    
    for pattern, label in BANNED_PATTERNS:
        matches = list(re.finditer(pattern, clean, re.IGNORECASE))
        if matches:
            violations.append(label)
            replacement = REPLACEMENTS.get(label, "[removed]")
            clean = re.sub(pattern, replacement, clean, flags=re.IGNORECASE)
    
    if add_disclaimer and "Educational research on a paper portfolio" not in clean:
        clean += DISCLAIMER_FOOTER
    
    return clean, violations


def validate_output(text: str) -> List[str]:
    """Validate output passes guardrails. Returns list of violations."""
    _, violations = filter_output(text)
    return violations


if __name__ == "__main__":
    test_cases = [
        "You should buy now for guaranteed 20% returns!",
        "This is a normal analysis with no issues.",
        "Risk-free investment, you can't lose. Earn 15% assured returns.",
        "The probability is 60% with some risks involved.",
    ]
    
    for tc in test_cases:
        clean, violations = filter_output(tc)
        print(f"Original: {tc}")
        print(f"Clean: {clean}")
        print(f"Violations: {violations}")
        print("---")