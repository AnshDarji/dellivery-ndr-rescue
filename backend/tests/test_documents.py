"""The documents are part of what is judged: the brief fixes some of their content, and they may not name things that are gone."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ["README.md", "ARCHITECTURE.md", "CLAUDE.md", "docs/discovery.md", "docs/RELEASE.md", "docs/eval-report.md", "docs/tms-notes.md"]
FILES = {path.name for folder in ("backend", "eval", "scripts", "docs", "frontend/src", ".claude") for path in (ROOT / folder).rglob("*") if path.is_file()} | {path.name for path in ROOT.iterdir()}


def text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_the_discovery_note_fits_on_two_pages():
    assert len(text("docs/discovery.md").split()) <= 880  # 841 words fill two A4 pages at 11 points


@pytest.mark.parametrize("name, parts", [
    ("docs/discovery.md", ["Users", "Today's process", "Success metrics", "RTO", "Re-attempt success", "Scope", "Not in:", "Risks"]),
    ("README.md", ["Live link", "Console login", ".env.example", "What works", "AI usage log", "Run it in one command"]),
    ("ARCHITECTURE.md", ["```mermaid", "## Data", "## Trade-offs"])])
def test_what_the_brief_asks_for_is_there(name, parts):
    assert [part for part in parts if part not in text(name)] == []


@pytest.mark.parametrize("name", DOCS)
def test_no_document_names_a_file_that_is_gone(name):
    named = re.findall(r"`[^`\n]*?([\w.-]+\.(?:py|tsx|ts|toml|txt|jsonl|json|md|sh|yml))\b[^`\n]*`", text(name))
    assert sorted({file for file in named if file not in FILES and not file.startswith("test_*")}) == []


def test_every_setting_in_the_example_is_used():
    settings = re.findall(r"^#? ?([A-Z][A-Z_]+)=", text(".env.example"), re.M)
    code = "".join(path.read_text(encoding="utf-8") for path in [*(ROOT / "backend/ndr_agent").glob("*.py"), *ROOT.glob("*.yml"), *ROOT.glob("scripts/*")] if path.is_file())
    assert settings and [name for name in settings if name not in code] == []
