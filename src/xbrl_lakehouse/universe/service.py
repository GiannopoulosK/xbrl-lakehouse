import json
import logging
from datetime import date, timedelta

from xbrl_lakehouse.common.schemas import EdgarCompany, FiscalYearNaming, Universe
from xbrl_lakehouse.integrations.sec.errors import SecNotFoundError
from xbrl_lakehouse.integrations.sec.schemas import ConceptFact
from xbrl_lakehouse.integrations.sec.service import SecService
from xbrl_lakehouse.integrations.sp500.schemas import IndexMember
from xbrl_lakehouse.universe.protocols import ConceptSource, MemberList
from xbrl_lakehouse.universe.schemas import AnnualReport, LeftOut, Reason, Selection

logger = logging.getLogger(__name__)


class UniverseBuilder:
    """Finds the S&P 500 companies the universe lacks and checks each against the
    SEC, with one small request (ADR 23). It only ever adds: a company that leaves
    the index stays, and the entries there are not changed."""

    # Every balance sheet has it, so each annual report states one.
    CONCEPT = "Assets"
    # An older latest report means the company no longer files under this CIK.
    MAX_AGE = timedelta(days=550)
    # One filing can state the wrong fiscal year (ADR 17), so the last few must agree.
    REPORTS = 3

    def __init__(
        self, *, members: MemberList, concepts: ConceptSource, today: date
    ) -> None:
        self._members = members
        self._concepts = concepts
        self._today = today

    def select(self, *, universe: Universe) -> Selection:
        selection = Selection(added=[], left_out=[])
        ciks = {c.cik for c in universe.edgar_companies}
        tickers = {c.ticker for c in universe.edgar_companies}
        new = [m for m in self._members.members() if m.cik not in ciks]
        logger.info("Checking %d companies that are not in the universe", len(new))
        for member in new:
            outcome = (
                Reason.OTHER_CIK
                if member.ticker in tickers
                else self._naming(cik=member.cik)
            )
            if isinstance(outcome, Reason):
                selection.left_out.append(self._left_out(member=member, reason=outcome))
            else:
                selection.added.append(
                    EdgarCompany(
                        source="edgar",
                        cik=member.cik,
                        ticker=member.ticker,
                        name=member.name,
                        fiscal_year_named_by=outcome,
                    )
                )
        return selection

    def _naming(self, *, cik: int) -> FiscalYearNaming | Reason:
        """How the company names its fiscal years, or why it cannot be added."""
        facts = self._annual_facts(cik=cik)
        if not facts or facts[-1].end < self._today - self.MAX_AGE:
            return Reason.NO_REPORT
        reports = [self.annual_report(fact=fact) for fact in facts[-self.REPORTS :]]
        # A year that fits neither way is a typing error, and says nothing.
        namings = {r.naming for r in reports if r.naming is not None}
        return namings.pop() if len(namings) == 1 else Reason.UNCLEAR_NAMING

    def _annual_facts(self, *, cik: int) -> list[ConceptFact]:
        """The closing balance of each 10-K, oldest first. A 10-K also states the
        year before."""
        try:
            document = self._concepts.get_company_concept(cik=cik, concept=self.CONCEPT)
        except SecNotFoundError:
            return []
        closing: dict[str, ConceptFact] = {}
        for fact in SecService.company_concept(document=document).units.get("USD", []):
            seen = closing.get(fact.accn)
            if fact.form == "10-K" and (seen is None or fact.end > seen.end):
                closing[fact.accn] = fact
        return sorted(closing.values(), key=lambda fact: (fact.end, fact.filed))

    @staticmethod
    def annual_report(*, fact: ConceptFact) -> AnnualReport:
        """The names Gold would give the year: fiscal_year_label, in dbt/macros."""
        year_before = fact.end - timedelta(days=365)
        return AnnualReport(
            named_by_end=(fact.end - timedelta(days=7)).year,
            named_by_start=(year_before + timedelta(days=8)).year,
            stated=fact.fy,
        )

    @staticmethod
    def _left_out(*, member: IndexMember, reason: Reason) -> LeftOut:
        return LeftOut(
            cik=member.cik, ticker=member.ticker, name=member.name, reason=reason
        )


class UniverseFile:
    """config/universe.toml as text: entries are added at its end, so that the
    notes and comments of the others stay."""

    @staticmethod
    def entry(*, company: EdgarCompany) -> str:
        """A JSON string is also a TOML one."""
        lines = [
            "",
            "[[companies]]",
            f'source = "{company.source}"',
            f"cik = {company.cik}",
            f"ticker = {json.dumps(company.ticker)}",
            f"name = {json.dumps(company.name, ensure_ascii=False)}",
        ]
        if company.fiscal_year_named_by is not FiscalYearNaming.END:
            lines.append(f'fiscal_year_named_by = "{company.fiscal_year_named_by}"')
        return "\n".join(lines) + "\n"

    @classmethod
    def extended(cls, *, text: str, companies: list[EdgarCompany], today: date) -> str:
        if not companies:
            return text
        header = (
            f"\n# Added from the S&P 500 on {today} by make universe (ADR 23).\n"
            "# Names and tickers: Wikipedia, List of S&P 500 companies, CC BY-SA 4.0.\n"
        )
        return text + header + "".join(cls.entry(company=c) for c in companies)
