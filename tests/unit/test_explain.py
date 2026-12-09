"""Plain-language explain helpers do not call Groq."""

from datetime import UTC, datetime

from src.research.schemas import ResearchReport
from src.services.explain import guardrail_markdown, plain_language_research


def test_guardrails_state_education_not_advice():
    text = guardrail_markdown().lower()
    assert "not investment advice" in text
    assert "paper trades" in text


def test_plain_language_research_uses_report_fields():
    report = ResearchReport(
        report_id="rep-1",
        run_id="run-1",
        company_id="RELIANCE.NS",
        company_overview="Large Indian conglomerate in the demo universe.",
        fundamental_analysis="Fundamentals look steady.",
        quantitative_analysis="Trend is mixed.",
        news_macro_analysis="No major catalyst.",
        bull_case="Revenue growth continued in recent filings.",
        bear_case="Debt and project risk remain.",
        disagreements=["Margin outlook is unsettled."],
        verified_claims=["Revenue grew year over year."],
        unverified_claims=["A rumour about a stake sale."],
        main_risks=["Execution risk"],
        missing_information=["Full cash-flow notes"],
        cro_synthesis="The evidence supports cautious optimism, not certainty.",
        evidence_ids=["e1"],
        data_freshness="historical",
        model="unit-test",
        created_at=datetime.now(UTC),
        status="ok",
    )
    brief = plain_language_research(report)
    assert "cautious optimism" in str(brief["headline"]).lower()
    assert any("Optimistic view" in item for item in brief["bullets"])
    assert any("Cautious view" in item for item in brief["bullets"])
    assert any("Verified points" in item for item in brief["bullets"])
