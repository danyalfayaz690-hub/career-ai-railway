"""Regression tests for faculty identity separation and PhD requirement classification."""
import re
from pathlib import Path

import career_agent

KB_DIR = Path(__file__).resolve().parents[2] / "documents" / "University-Knowledge-Base"


def _read(name: str) -> str:
    return (KB_DIR / name).read_text(encoding="utf-8")


def test_two_bilal_records_have_distinct_ids_and_emails():
    text = _read("17_Faculty_and_HODs.md")
    assert "FAC-IIET-001 — Dr. Muhammad Bilal" in text
    assert "FAC-IIET-002 — Muhammad Bilal" in text
    assert "mbilal@uotnowshera.edu.pk" in text
    assert "Bilal@uotnowshera.edu.pk" in text


def test_bilal_identity_blocks_do_not_share_designation():
    text = _read("17_Faculty_and_HODs.md")
    block1 = text.split("### FAC-IIET-001")[1].split("### FAC-IIET-002")[0]
    block2 = text.split("### FAC-IIET-002")[1].split("## Quick Summary")[0]
    designation1 = re.search(r"- \*\*Designation:\*\* (.+)", block1).group(1)
    designation2 = re.search(r"- \*\*Designation:\*\* (.+)", block2).group(1)
    assert designation1 == "Assistant Professor"
    assert designation2 == "Lab Technologist"


def test_faculty_retrieval_returns_identity_records_for_bilal():
    ctx, sources = career_agent.load_verified_documents("Who is Dr. Muhammad Bilal?")
    assert any("17_Faculty_and_HODs.md" in s for s in sources)
    assert "FAC-IIET-001" in ctx and "FAC-IIET-002" in ctx
    assert "Assistant Professor" in ctx


def test_directory_entries_are_separate_paragraphs():
    text = _read("17_Faculty_and_HODs.md").replace("\r\n", "\n")
    directory = text.split("## Department-Wise Faculty Directory")[1]
    total_bullets = sum(1 for ln in directory.splitlines() if ln.startswith("- **"))
    assert total_bullets == 26
    for para in re.split(r"\n\s*\n", directory):
        bullet_lines = [ln for ln in para.splitlines() if ln.startswith("- **")]
        assert len(bullet_lines) <= 1, "each faculty bullet must be its own retrievable paragraph"


def test_phd_requirements_are_not_presented_as_verified():
    text = _read("18_PhD_Admission_Requirements.md")
    assert "UNVERIFIED" in text
    for line in text.splitlines():
        if line.startswith("| ") and "Requirement" not in line and "---" not in line:
            assert "| Unverified |" in line, f"requirement row not classified as unverified: {line}"


def test_phd_question_retrieves_classification_file():
    ctx, sources = career_agent.load_verified_documents(
        "What documents are compulsory for PhD admission? Is IELTS compulsory?"
    )
    assert any("18_PhD_Admission_Requirements.md" in s for s in sources)
    assert "IELTS" in ctx


def test_system_prompt_contains_identity_and_requirement_rules():
    prompt = career_agent.SYSTEM_PROMPT
    assert "FACULTY IDENTITY RULES" in prompt
    assert "PhD / ADMISSION REQUIREMENT RULES" in prompt
    assert "Never assume IELTS or any English test is compulsory" in prompt
