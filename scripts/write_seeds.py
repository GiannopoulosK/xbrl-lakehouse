import csv
from pathlib import Path

from xbrl_lakehouse.common.schemas import EdgarCompany, Universe
from xbrl_lakehouse.integrations.sec.service import SecService


class CompaniesSeed:
    """Writes dbt/seeds/companies.csv from config/universe.toml (`make seeds`), so
    that a company is entered once."""

    PATH = Path("dbt/seeds/companies.csv")
    COLUMNS = ("entity_id", "ticker", "name", "country", "fiscal_year_named_by")

    @classmethod
    def write(cls) -> None:
        with cls.PATH.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(cls.COLUMNS)
            for company in Universe.load().companies:
                if isinstance(company, EdgarCompany):
                    entity_id, country = SecService.format_cik(cik=company.cik), "US"
                else:
                    entity_id, country = company.lei, company.country
                writer.writerow(
                    (
                        entity_id,
                        company.ticker,
                        company.name,
                        country,
                        company.fiscal_year_named_by.value,
                    )
                )


if __name__ == "__main__":
    CompaniesSeed.write()
