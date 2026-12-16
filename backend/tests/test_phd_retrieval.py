"""Regression tests for PhD retrieval: the failing 'Seeking admission in PhD in Computer Science.' case."""
import json
from pathlib import Path

import career_agent

KB_DIR = Path(__file__).resolve().parents[2] / "documents" / "University-Knowledge-Base"
PHD_QUERY = "Seeking admission in PhD in Computer Science."


def _sources(query):
    _, sources = career_agent.load_verified_documents(query)
    return [Path(s).name for s in sources]


def test_failing_phd_query_retrieves_official_policy_and_classification():
    names = _sources(PHD_QUERY)
    assert "19_PhD_Eligibility_Policy_Official.md" in names
    assert "18_PhD_Admission_Requirements.md" in names
    assert names[0] in {"18_PhD_Admission_Requirements.md", "19_PhD_Eligibility_Policy_Official.md"}


def test_phd_query_context_contains_official_eligibility_clauses():
    ctx, _ = career_agent.load_verified_documents(PHD_QUERY)
    assert "3.0 out of 4.0" in ctx          # Item 3: CGPA
    assert "passing score of 60%" in ctx    # Item 4: admission test
    assert "Statement of Purpose" in ctx    # Item 5: SoP
    assert "NOT stated in this policy" in ctx


def test_undergraduate_schedule_does_not_outrank_phd_documents():
    names = _sources(PHD_QUERY)
    assert "02_Admission_Information.md" not in names[:2]


def test_phd_computer_science_eligibility_does_not_return_undergraduate_eligibility_first():
    names = _sources("What is the eligibility criteria for PhD Computer Science?")
    assert names[0] != "05_Eligibility_Criteria.md"
    assert "19_PhD_Eligibility_Policy_Official.md" in names[:2]


def test_typed_terms_outweigh_synonym_expansions():
    weights = career_agent.extract_keyword_weights(PHD_QUERY)
    assert weights["phd"] == 1.0 and weights["admission"] == 1.0
    assert weights["deadline"] == career_agent.SYNONYM_WEIGHT
    assert all(w <= 1.0 for w in weights.values())


def test_heading_is_scored_together_with_its_body(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUMENTS_DIR", str(tmp_path))
    (tmp_path / "policy.md").write_text(
        "# Doctoral fees\n\nThe tuition amount is set by the finance office.\n\n"
        "# Unrelated\n\nLibrary opening hours are nine to five.\n"
    )
    ctx, sources = career_agent.load_verified_documents("doctoral fees")
    assert sources == ["policy.md"]
    assert "tuition amount" in ctx


def test_policy_does_not_claim_english_test_or_fees_as_required():
    policy = (KB_DIR / "19_PhD_Eligibility_Policy_Official.md").read_text(encoding="utf-8")
    not_stated = policy.split("## NOT stated in this policy")[1].split("## PhD policy item 1")[0]
    assert "IELTS" in not_stated and "Application fee" in not_stated
    assert "compulsory" not in policy.lower()


def test_phd_requirements_file_keeps_unverified_rows_and_points_to_policy():
    text = (KB_DIR / "18_PhD_Admission_Requirements.md").read_text(encoding="utf-8")
    assert "19_PhD_Eligibility_Policy_Official.md" in text
    assert "PARTIALLY VERIFIED" in text
    assert "| English language proficiency / IELTS or equivalent | Unverified |" in text


def test_admission_cycles_is_valid_and_phd_cycle_stays_unverified():
    data = json.loads((KB_DIR / "admission_cycles.json").read_text(encoding="utf-8"))
    phd = [c for c in data["cycles"] if c["level"] == "PhD"]
    assert len(phd) == 1
    assert phd[0]["verified_announcement"] is False
    assert "could not be read" in phd[0]["verification_note"]
    assert any("are now open" in c for c in data["known_conflicts"])


def test_images_without_text_transcript_are_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUMENTS_DIR", str(tmp_path))
    (tmp_path / "ad.jpg").write_bytes(b"\xff\xd8")
    (tmp_path / "ad_with_text.png").write_bytes(b"\x89PNG")
    (tmp_path / "ad_with_text.md").write_text("Transcript of the advertisement.")
    assert career_agent.list_images_without_transcripts() == ["ad.jpg"]


class _FakeCompletions:
    def __init__(self, captured):
        self._captured = captured

    async def create(self, **kwargs):
        self._captured.update(kwargs)
        message = type("Message", (), {"content": "stub reply"})()
        choice = type("Choice", (), {"message": message})()
        return type("Completion", (), {"choices": [choice]})()


def test_end_to_end_chat_sends_official_phd_policy_to_the_model(monkeypatch):
    """Runs the real generate_counselling_reply path and inspects what the LLM would receive."""
    import asyncio

    captured = {}

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = type("Chat", (), {"completions": _FakeCompletions(captured)})()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    monkeypatch.setattr(career_agent, "AsyncOpenAI", FakeClient)
    monkeypatch.setattr(career_agent, "is_llm_configured", lambda: True)

    reply, sources = asyncio.run(career_agent.generate_counselling_reply(PHD_QUERY, []))

    assert reply == "stub reply"
    assert "19_PhD_Eligibility_Policy_Official.md" in [Path(s).name for s in sources]
    system_prompt = captured["messages"][0]["content"]
    assert "VERIFIED REFERENCE DOCUMENTS" in system_prompt
    assert "3.0 out of 4.0" in system_prompt
    assert "passing score of 60%" in system_prompt
    assert "Do not reply that the information is unavailable" in system_prompt
    assert captured["messages"][-1] == {"role": "user", "content": PHD_QUERY}
