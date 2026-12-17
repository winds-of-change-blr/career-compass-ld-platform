from ldp.stage2_quality.pii import pseudonymous_id, scrub, token


def test_government_ids_are_dropped_not_tokenised():
    text, findings = scrub("Aadhaar: 4521 8890 2231 | PAN: ABCPK1234F | DOB: 14/03/1994", "EMP-T1")
    assert "4521" not in text and "ABCPK1234F" not in text and "1994" not in text
    assert {f["type"] for f in findings} == {"AADHAAR", "PAN", "DOB"}
    assert all(f["action"] == "dropped_irreversibly" and "token" not in f for f in findings)


def test_contact_details_are_tokenised_deterministically():
    text, findings = scrub("mail a.b@example.com or call +91 98450 11223", "EMP-T2")
    assert "a.b@example.com" not in text and "98450" not in text
    assert token("EMAIL", "a.b@example.com") in text
    assert {f["type"] for f in findings} == {"EMAIL", "PHONE"}


def test_health_sentence_is_removed_entirely():
    text, findings = scrub("- Prefers mornings.\n- She had a back surgery last year.", "EMP-T3")
    assert "surgery" not in text
    assert findings[0]["type"] == "HEALTH_SPECIAL_CATEGORY"


def test_findings_never_contain_raw_values():
    raw = "x@y.io 4521 8890 2231"
    _, findings = scrub(raw, "EMP-T4")
    assert not any(raw_part in str(findings) for raw_part in ("x@y.io", "4521 8890 2231"))


def test_pseudonymous_id_is_stable_and_opaque():
    assert pseudonymous_id("EMP1001") == pseudonymous_id("EMP1001")
    assert "1001" not in pseudonymous_id("EMP1001")
