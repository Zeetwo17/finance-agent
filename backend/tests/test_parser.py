"""Tests for the citation marker parser."""

from __future__ import annotations

from app.verification.parser import parse_citations


def test_single_marker() -> None:
    answer = "Apple's total net sales were $391 billion in FY2024 [chunk:1]."
    citations = parse_citations(answer)
    assert len(citations) == 1
    citation = citations[0]
    assert citation.marker == "chunk:1"
    assert citation.label == 1
    assert "[chunk" not in citation.claim_text
    assert "total net sales" in citation.claim_text


def test_multiple_markers_same_sentence_yield_one_entry_each() -> None:
    answer = "Revenue grew 8% year over year [chunk:1] [chunk:2]."
    citations = parse_citations(answer)
    assert len(citations) == 2
    assert {c.label for c in citations} == {1, 2}
    assert {c.marker for c in citations} == {"chunk:1", "chunk:2"}
    # Both markers share the same containing sentence as their claim.
    assert citations[0].claim_text == citations[1].claim_text
    assert "[chunk" not in citations[0].claim_text
    assert "Revenue grew 8%" in citations[0].claim_text


def test_no_markers_returns_empty_list() -> None:
    answer = "Apple is headquartered in Cupertino, California."
    assert parse_citations(answer) == []


def test_marker_mid_sentence_claims_whole_sentence() -> None:
    answer = "Services revenue [chunk:3] reached a new record in fiscal 2024."
    citations = parse_citations(answer)
    assert len(citations) == 1
    assert citations[0].label == 3
    claim = citations[0].claim_text
    assert "[chunk" not in claim
    assert "Services revenue" in claim
    assert "new record" in claim


def test_decimal_numbers_do_not_split_sentences() -> None:
    answer = (
        "Gross margin was 46.2% in fiscal 2024 [chunk:4]. "
        "Operating expenses are discussed elsewhere."
    )
    citations = parse_citations(answer)
    assert len(citations) == 1
    claim = citations[0].claim_text
    assert "46.2" in claim
    assert "fiscal 2024" in claim
    # The claim is the citing sentence only — not the following sentence,
    # and not truncated at the decimal point.
    assert "Operating expenses" not in claim
