"""Test that only one companies.json exists in the codebase."""
import pytest
from pathlib import Path


def test_single_companies_json():
    """Fail if more than one companies.json exists."""
    project_root = Path(__file__).parent.parent.parent
    found = list(project_root.rglob("companies.json"))
    # Filter out any in .git, __pycache__, .venv, node_modules
    filtered = [p for p in found if not any(part in p.parts for part in (".git", "__pycache__", ".venv", "node_modules", ".pytest_cache"))]
    assert len(filtered) == 1, f"Multiple companies.json files found: {[str(p) for p in filtered]}. Only data/companies.json should exist."
    assert filtered[0].name == "companies.json"
    assert "data" in filtered[0].parts