from ldp.parsers import EXTRACTOR, classify_unsaid, extract_years, parse_front_matter


def test_extract_years_takes_the_largest_claim():
    assert extract_years("2 years at A, total 9 years of experience") == 9.0
    assert extract_years("no tenure stated") is None


def test_strong_verb_bullet_scores_higher_than_skills_list():
    ev = EXTRACTOR.resume_evidence("- Built PySpark pipelines on Databricks\nSkills: SQL")
    assert ev["spark"]["level"] == 3
    assert ev["sql"]["level"] == 2


def test_basic_mentions_are_capped_at_awareness():
    assert EXTRACTOR.resume_evidence("- Basic Python scripting for log parsing")["python"]["level"] == 1


def test_alias_matching_respects_word_boundaries():
    assert not [h for h in EXTRACTOR.find("dagger and sparkling water") if h["skill"] in ("airflow", "spark")]


def test_unsaid_items_are_categorised():
    assert classify_unsaid("take over the on-call handoff from Pune") == "undocumented_handoff"
    assert classify_unsaid("restart the legacy job when the file is late") == "legacy_tool_quirk"
    assert classify_unsaid("controllers expect a summary every Monday") == "informal_stakeholder_expectation"


def test_front_matter_round_trip():
    meta, body = parse_front_matter("---\nemployee_id: E1\n---\n- item")
    assert meta == {"employee_id": "E1"} and body == "- item"
