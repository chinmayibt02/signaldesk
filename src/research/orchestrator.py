"""Sequential research run: three analysts, the bear, verification, then the CRO."""

from __future__ import annotations

from datetime import datetime, timezone

from src.data.providers.base import PriceBar
from src.evidence.citation_validator import CitationValidator
from src.evidence.claim_verifier import ClaimVerifier
from src.evidence.ledger import EvidenceLedger, new_id
from src.evidence.models import ClaimRecord
from src.evidence.retrieval import EvidenceRetriever
from src.llm.client import GroqLLMClient
from src.research.agents import run_bear, run_cro, run_fundamental, run_news, run_quantitative
from src.research.context import ResearchContext, as_of_from_bars, build_context
from src.research.schemas import AgentOutput, BearOutput, ResearchReport
from src.research.store import ResearchStore


class ResearchOrchestrator:
    def __init__(
        self,
        ledger: EvidenceLedger,
        client: GroqLLMClient,
        store: ResearchStore,
        *,
        benchmark_ticker: str = "^NSEI",
    ) -> None:
        self.ledger = ledger
        self.client = client
        self.store = store
        self.benchmark_ticker = benchmark_ticker
        self.verifier = ClaimVerifier(ledger, EvidenceRetriever(ledger), client)
        self.citations = CitationValidator(ledger)

    def run(
        self,
        company_id: str,
        *,
        bars: list[PriceBar] | None = None,
        benchmark_bars: list[PriceBar] | None = None,
    ) -> ResearchReport:
        context = build_context(
            self.ledger,
            company_id,
            bars or [],
            benchmark_bars,
            benchmark_ticker=self.benchmark_ticker,
        )
        model = self.client._model() or None
        run_id = self.store.start_run(company_id, [item.evidence_id for item in context.evidence], model)
        started = _now()
        fundamental = run_fundamental(self.client, context)
        self.store.save_agent(run_id, fundamental, model=model, input_payload=_input(context), started_at=started)
        quantitative = run_quantitative(self.client, context)
        self.store.save_agent(run_id, quantitative, model=model, input_payload=_input(context), started_at=_now())
        news = run_news(self.client, context)
        self.store.save_agent(run_id, news, model=model, input_payload=_input(context), started_at=_now())
        preliminary = [fundamental, quantitative, news]
        bear = run_bear(self.client, context, preliminary)
        self.store.save_agent(run_id, bear, model=model, input_payload=_input(context), started_at=_now())
        claims = self._verify_facts(preliminary, company_id, as_of_from_bars(bars or [], company_id))
        cro, dispositions, draft = run_cro(self.client, context, preliminary, bear, claims)
        self.store.save_agent(run_id, cro, model=model, input_payload=_input(context), started_at=_now())
        self.store.save_dispositions(run_id, dispositions)
        report = _report(
            run_id=run_id,
            context=context,
            preliminary=preliminary,
            bear=bear,
            cro=cro,
            dispositions=dispositions,
            claims=claims,
            draft_explanation=draft.retail_explanation if draft else "",
            bull_case=draft.bull_case if draft else "",
            bear_case=draft.bear_case if draft else bear.summary,
            model=model,
        )
        validation = self._validate_report(report, company_id)
        surviving = [item["evidence_id"] for item in validation if item["exists"]]
        report = report.model_copy(update={"evidence_ids": surviving})
        self.store.save_report(report, validation)
        return report

    def _verify_facts(
        self,
        preliminary: list[AgentOutput],
        company_id: str,
        as_of,
    ) -> list[ClaimRecord]:
        claims: list[ClaimRecord] = []
        for agent in preliminary:
            for finding in agent.key_findings:
                if finding.claim_kind != "fact":
                    continue
                claims.append(
                    self.verifier.verify(
                        claim_text=finding.text,
                        company_id=company_id,
                        claim_type="fact",
                        as_of=as_of,
                    )
                )
        return claims

    def _validate_report(self, report: ResearchReport, company_id: str) -> list[dict]:
        checks = []
        for evidence_id in report.evidence_ids:
            check = self.citations.validate(
                evidence_id=evidence_id,
                company_id=company_id,
                claim_text=report.cro_synthesis,
            )
            checks.append(check.model_dump(mode="json"))
        return checks


def _report(
    *,
    run_id: str,
    context: ResearchContext,
    preliminary: list[AgentOutput],
    bear: BearOutput,
    cro: AgentOutput,
    dispositions,
    claims: list[ClaimRecord],
    draft_explanation: str,
    bull_case: str,
    bear_case: str,
    model: str | None,
) -> ResearchReport:
    fundamental, quantitative, news = preliminary
    verified = [item.claim_text for item in claims if item.verification_status == "SUPPORTED"]
    unverified = [item.claim_text for item in claims if item.verification_status != "SUPPORTED"]
    disagreements = [
        f"{item.disposition}: {item.objection} ({item.reason})"
        for item in dispositions
        if item.disposition in {"UNRESOLVED", "PARTIALLY_ACCEPTED", "ACCEPTED"}
    ]
    missing: list[str] = []
    for agent in [*preliminary, bear, cro]:
        missing.extend(agent.missing_information)
    risks: list[str] = []
    for agent in preliminary:
        risks.extend(agent.risks)
    risks.extend(bear.risks)
    overview = fundamental.summary if fundamental.status == "ok" else "Company overview was not produced."
    synthesis = draft_explanation or cro.summary
    status = "ok" if cro.status == "ok" else "failed"
    return ResearchReport(
        report_id=new_id(),
        run_id=run_id,
        company_id=context.company_id,
        company_overview=overview,
        fundamental_analysis=fundamental.summary,
        quantitative_analysis=quantitative.summary,
        news_macro_analysis=news.summary,
        bull_case=bull_case or "No bull case was supported.",
        bear_case=bear_case or bear.summary,
        disagreements=disagreements,
        verified_claims=verified,
        unverified_claims=unverified,
        main_risks=list(dict.fromkeys(risks)),
        missing_information=list(dict.fromkeys(missing)),
        cro_synthesis=synthesis,
        evidence_ids=list(dict.fromkeys([*fundamental.evidence_ids, *news.evidence_ids, *cro.evidence_ids])),
        data_freshness=context.freshness,
        model=model,
        created_at=_now(),
        status=status,
    )


def _input(context: ResearchContext) -> str:
    return context.model_dump_json()


def _now() -> datetime:
    return datetime.now(timezone.utc)
