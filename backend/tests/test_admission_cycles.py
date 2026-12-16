from datetime import date
from career_agent import clean_html_to_markdown, evaluate_admission_cycles


def test_admission_cycle_and_formatting_scenarios():

    CYCLES = [
        {
            "session": "Spring 2026",
            "level": "Undergraduate & MS",
            "announcement_date": "2025-12-15",
            "open_date": "2025-12-15",
            "deadline_date": "2026-01-15",
            "verified_announcement": True,
            "source_document": "2nd-Final-Admission-along-with-MS.pdf",
        },
        {
            "session": "Fall 2026",
            "level": "Undergraduate & MS",
            "announcement_date": "2026-06-15",
            "open_date": "2026-06-15",
            "deadline_date": "2026-07-10",
            "verified_announcement": True,
            "source_document": "1st-Admission-along-with-MS-1-1-v2.pdf",
        },
        {
            "session": "Fall 2026 (PhD)",
            "level": "PhD",
            "announcement_date": None,
            "open_date": None,
            "deadline_date": None,
            "verified_announcement": False,
            "source_document": "15_Official_Notifications.md",
        },
        {
            "session": "Spring 2027",
            "level": "Undergraduate & MS",
            "announcement_date": "2026-12-06",
            "open_date": "2026-12-06",
            "deadline_date": "2027-01-03",
            "verified_announcement": True,
            "source_document": "Academic-Calendar-2026-27.pdf",
        },
    ]

    # 1. Active open window (Dec 15, 2026) -> Admissions Open
    r1 = evaluate_admission_cycles(CYCLES, today=date(2026, 12, 15))
    assert r1["overall_ug_ms_status"] == "Admissions Open"

    # 2, 3, 4, 9. Today (Nov 25, 2026) -> Fall 2026 Closed/Historical, Spring 2027 Upcoming, PhD Unavailable
    r2 = evaluate_admission_cycles(CYCLES, today=date(2026, 11, 25))
    by_s = {c["session"]: c for c in r2["evaluated_cycles"]}
    assert by_s["Fall 2026"]["status"] == "Admissions Closed"
    assert by_s["Fall 2026"]["temporal_category"] == "historical"
    assert by_s["Spring 2026"]["temporal_category"] == "historical"
    assert by_s["Spring 2027"]["status"] == "Upcoming Admissions"
    assert by_s["Fall 2026 (PhD)"]["status"] == "Status Unavailable"

    # 5. No verified admission info -> Status Unavailable
    r5 = evaluate_admission_cycles([], today=date(2026, 11, 25))
    assert r5["overall_ug_ms_status"] == "Status Unavailable"

    # 6. <br>, <br/>, <br /> cleaned cleanly in prose & tables
    prose = clean_html_to_markdown("Admissions info<br><br>Applications are closed.<br/>Contact office.<br />Thanks.")
    assert "<br" not in prose.lower() and "\n\n" in prose
    tbl = clean_html_to_markdown("| Fall 2026 | Closed | • Portal <br>• Fee Rs 500 <br/>• Merit |")
    assert "<br" not in tbl.lower() and "\n" not in tbl

    # 7 & 8. HTML headings & lists converted cleanly
    doc = clean_html_to_markdown("<h2>Rules</h2><ul><li>Item A</li></ul><ol><li>Step 1</li></ol>")
    assert "## Rules" in doc and "- Item A" in doc and "1. Step 1" in doc and "<" not in doc
