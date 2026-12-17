import argparse
import hashlib
import io
import json
import sys
import zipfile
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from xbrl_lakehouse.common.schemas import (
    EdgarDataset,
    EsefDataset,
    Source,
    Universe,
)
from xbrl_lakehouse.ingest.manifest import ManifestStore
from xbrl_lakehouse.ingest.protocols import Storage
from xbrl_lakehouse.ingest.schemas import ManifestRecord
from xbrl_lakehouse.ingest.settings import IngestSettings
from xbrl_lakehouse.ingest.storage import LocalStorage, VolumeStorage
from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings

Json = dict[str, Any]
# The fixtures are of the validation slice, not of the full universe.
FIXTURE_UNIVERSE_PATH = Path("tests/fixtures/universe.toml")


class FixtureFreezer:
    """What the freezers share: reading landed files by their manifest record,
    checked against its hash, and writing trimmed JSON fixtures with a
    provenance line each."""

    def __init__(self, *, storage: Storage, out_dir: Path, universe: Universe) -> None:
        self._storage = storage
        self._manifests = ManifestStore(storage=storage)
        self._out_dir = out_dir
        self._universe = universe
        self._root = storage.location(path="").rstrip("/") + "/"
        self._provenance: list[str] = []

    def _landed(self, *, manifest_path: str) -> list[ManifestRecord]:
        return self._manifests.landed_files(
            records=self._manifests.read(path=manifest_path)
        )

    def _read(self, *, record: ManifestRecord) -> bytes:
        content = self._storage.read(path=self._relative(record=record))
        if hashlib.sha256(content).hexdigest() != record.sha256:
            raise ValueError(f"{record.path} does not match its manifest hash")
        return content

    def _load(self, *, record: ManifestRecord) -> Json:
        document: Json = json.loads(self._read(record=record))
        return document

    def _write(self, *, record: ManifestRecord, document: Json, rule: str) -> None:
        name = self._relative(record=record).rsplit("/", 1)[-1]
        body = (json.dumps(document, indent=1, ensure_ascii=False) + "\n").encode()
        (self._out_dir / name).write_bytes(body)
        self._provenance.append(
            f"| `{name}` | {len(body):,} | {record.size_bytes:,} "
            f"| `{(record.sha256 or '')[:16]}` | {rule} |"
        )

    def _relative(self, *, record: ManifestRecord) -> str:
        if record.path is None:
            raise ValueError(f"{record.source_url} has no landed file")
        return record.path.removeprefix(self._root)


class EdgarFixtureFreezer(FixtureFreezer):
    """Trims landed EDGAR files into small, real test fixtures.

    Company Facts keeps the candidate concepts for the slice metrics (plus a few
    unrelated ones, to test filtering) and every fact whose period ends on or after
    MIN_PERIOD_END, from every form. Submissions keep the filings those facts refer
    to plus a few unrelated filings; a history file is kept only if it holds some of
    them. Facts and filings are copied unchanged, only selected.

    A file the run found unchanged is read from the earlier upload with the same
    hash, so any run's manifest works, not only one that uploaded every file.
    """

    MIN_PERIOD_END = "2022-01-01"
    UNRELATED_FILINGS = 3
    CONCEPTS: dict[str, tuple[str, ...]] = {
        "us-gaap": (
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
            "SalesRevenueNet",
            "OperatingIncomeLoss",
            "NetIncomeLoss",
            "ProfitLoss",
            "NetIncomeLossAttributableToNoncontrollingInterest",
            "Assets",
            "Liabilities",
            "LiabilitiesAndStockholdersEquity",
            "CashAndCashEquivalentsAtCarryingValue",
            "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
            "MinorityInterest",
            # Unrelated to the metrics: per-share and share-count units.
            "EarningsPerShareBasic",
        ),
        "dei": ("EntityCommonStockSharesOutstanding",),
    }

    # Financial Statement Data Sets: the annual reports of the companies that list
    # the quarter, plus this many other filers' submissions, to test filtering.
    FSDS_MEMBERS = ("sub.txt", "num.txt", "pre.txt", "tag.txt")
    FSDS_ANNUAL_FORMS = (b"10-K", b"10-K/A")

    def __init__(
        self,
        *,
        storage: Storage,
        out_dir: Path,
        universe: Universe,
        datasets: Sequence[EdgarDataset] = tuple(EdgarDataset),
    ) -> None:
        super().__init__(storage=storage, out_dir=out_dir, universe=universe)
        self._datasets = set(datasets)

    def freeze(self, *, manifest_path: str) -> None:
        records = [
            r
            for r in self._landed(manifest_path=manifest_path)
            if r.dataset in self._datasets
        ]
        by_entity: dict[str, list[ManifestRecord]] = defaultdict(list)
        quarters: list[ManifestRecord] = []
        for record in records:
            if record.dataset == EdgarDataset.FSDS:
                quarters.append(record)
            else:
                by_entity[record.entity_id].append(record)
        self._out_dir.mkdir(parents=True, exist_ok=True)
        for entity_id in sorted(by_entity):
            self._freeze_entity(records=by_entity[entity_id])
        for record in sorted(quarters, key=lambda r: r.path or ""):
            self._freeze_quarter(record=record)
        self._write_provenance(manifest_path=manifest_path)

    def trim_financial_statements(self, *, content: bytes, quarter: str) -> bytes:
        """The quarter's ZIP with only the annual-report submissions of the
        companies that list it, and UNRELATED_FILINGS other filers'
        submissions: their sub, num and pre rows, and the tag rows of their
        custom tags. Lines are copied byte for byte; the ZIP is rebuilt with
        fixed timestamps, so the same input gives the same bytes."""
        ciks = {
            str(c.cik).encode()
            for c in self._universe.edgar_companies
            if quarter in c.fsds_quarters
        }
        universe = {str(c.cik).encode() for c in self._universe.edgar_companies}
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = {
                name: archive.read(name).split(b"\n") for name in self.FSDS_MEMBERS
            }
        header = members["sub.txt"][0].split(b"\t")
        cik, form = header.index(b"cik"), header.index(b"form")
        kept: set[bytes] = set()
        unrelated = 0
        for line in members["sub.txt"][1:]:
            fields = line.split(b"\t")
            if len(fields) <= form:
                continue
            if fields[cik] in ciks and fields[form] in self.FSDS_ANNUAL_FORMS:
                kept.add(fields[0])
            elif fields[cik] not in universe and unrelated < self.UNRELATED_FILINGS:
                kept.add(fields[0])
                unrelated += 1
        # tag.txt is keyed by (tag, version); a custom tag's version is its adsh.
        key_field = {"tag.txt": 1}
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, lines in members.items():
                field = key_field.get(name, 0)
                rows = [
                    line
                    for line in lines[1:]
                    if (parts := line.split(b"\t", field + 1))[field:]
                    and parts[field] in kept
                ]
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, b"\n".join([lines[0], *rows]) + b"\n")
        return out.getvalue()

    def _freeze_quarter(self, *, record: ManifestRecord) -> None:
        name = self._relative(record=record).rsplit("/", 1)[-1]
        quarter = name.removeprefix(f"{EdgarDataset.FSDS}_").removesuffix(".zip")
        body = self.trim_financial_statements(
            content=self._read(record=record), quarter=quarter
        )
        (self._out_dir / name).write_bytes(body)
        self._provenance.append(
            f"| `{name}` | {len(body):,} | {record.size_bytes:,} "
            f"| `{(record.sha256 or '')[:16]}` | annual reports of the companies "
            f"listing {quarter}, {self.UNRELATED_FILINGS} other submissions |"
        )

    def trim_company_facts(self, *, document: Json) -> tuple[Json, set[str]]:
        trimmed: Json = {k: v for k, v in document.items() if k != "facts"}
        trimmed["facts"] = {}
        accessions: set[str] = set()
        for taxonomy, concepts in self.CONCEPTS.items():
            for concept in concepts:
                body = document["facts"].get(taxonomy, {}).get(concept)
                if body is None:
                    continue
                units = {
                    unit: kept
                    for unit, facts in body["units"].items()
                    if (kept := [f for f in facts if f["end"] >= self.MIN_PERIOD_END])
                }
                if not units:
                    continue
                trimmed["facts"].setdefault(taxonomy, {})[concept] = {
                    **{k: v for k, v in body.items() if k != "units"},
                    "units": units,
                }
                for facts in units.values():
                    accessions.update(f["accn"] for f in facts)
        return trimmed, accessions

    def trim_filings(
        self, *, columns: Json, accessions: set[str], unrelated: int
    ) -> tuple[Json, set[str]]:
        """Keep the rows of EDGAR's column-wise filing table that match accessions,
        plus the first `unrelated` other rows."""
        keep: list[int] = []
        extra = 0
        for i, accession in enumerate(columns["accessionNumber"]):
            if accession in accessions:
                keep.append(i)
            elif extra < unrelated:
                keep.append(i)
                extra += 1
        trimmed = {name: [values[i] for i in keep] for name, values in columns.items()}
        return trimmed, {columns["accessionNumber"][i] for i in keep}

    def _freeze_entity(self, *, records: list[ManifestRecord]) -> None:
        by_dataset = defaultdict(list)
        for record in records:
            by_dataset[record.dataset].append(record)
        facts_record = by_dataset[EdgarDataset.COMPANYFACTS][0]
        facts, accessions = self.trim_company_facts(
            document=self._load(record=facts_record)
        )
        self._write(
            record=facts_record,
            document=facts,
            rule=f"concepts and periods ending >= {self.MIN_PERIOD_END}",
        )

        submissions_record = by_dataset[EdgarDataset.SUBMISSIONS][0]
        submissions = self._load(record=submissions_record)
        recent, found = self.trim_filings(
            columns=submissions["filings"]["recent"],
            accessions=accessions,
            unrelated=self.UNRELATED_FILINGS,
        )
        submissions["filings"]["recent"] = recent
        self._write(
            record=submissions_record,
            document=submissions,
            rule="filings referenced by the facts",
        )

        missing = accessions - found
        for record in sorted(
            by_dataset[EdgarDataset.SUBMISSIONS_HISTORY], key=lambda r: r.path or ""
        ):
            history = self._load(record=record)
            if not missing & set(history["accessionNumber"]):
                continue
            trimmed, kept = self.trim_filings(
                columns=history, accessions=missing, unrelated=0
            )
            missing -= kept
            self._write(
                record=record, document=trimmed, rule="filings referenced by the facts"
            )
        if missing:
            raise ValueError(f"{len(missing)} accessions not in any filing list")

    def _write_provenance(self, *, manifest_path: str) -> None:
        """PROVENANCE.md for the JSON fixtures; PROVENANCE_FSDS.md when only the
        data sets quarters were frozen, so either can be regenerated alone."""
        run_id = manifest_path.rsplit("/", 1)[-1].removesuffix(".jsonl")
        only_fsds = self._datasets == {EdgarDataset.FSDS}
        rules = (
            [
                "- Financial Statement Data Sets: per quarter, the 10-K and 10-K/A"
                " submissions of the companies whose `fsds_quarters` list it, plus"
                f" the first {self.UNRELATED_FILINGS} submissions of other filers;"
                " their sub, num and pre rows and the tag rows of their custom tags.",
                "- Lines are copied byte for byte. The ZIP is rebuilt with fixed"
                " timestamps.",
            ]
            if only_fsds
            else [
                f"- Company Facts: the concepts listed in the script, facts with a"
                f" period end on or after {self.MIN_PERIOD_END}, from every form.",
                "- Submissions: the filings those facts refer to, plus the first"
                f" {self.UNRELATED_FILINGS} other filings. History files are included"
                " only if they hold some of those filings; `filings.files` still"
                " lists every original history file.",
                "- Facts and filings are copied unchanged, only selected. Files are"
                " re-serialised, so numbers are equal by value, not byte for byte.",
            ]
        )
        command = (
            "uv run python scripts/freeze_fixtures.py manifests/<date>/<run>.jsonl"
        )
        if only_fsds:
            command += f" --dataset {EdgarDataset.FSDS}"
        lines = [
            "# EDGAR fixtures"
            + (": Financial Statement Data Sets" if only_fsds else ""),
            "",
            "Real files from SEC EDGAR, trimmed to stay small. Generated by",
            "`scripts/freeze_fixtures.py`; do not edit by hand.",
            "",
            f"- Ingest run: `{run_id}`",
            f"- Manifest: `{self._root}{manifest_path}`",
            *rules,
            "",
            "| Fixture | Bytes | Original bytes | Original SHA-256 | Kept |",
            "|---|---|---|---|---|",
            *self._provenance,
            "",
            "Regenerate from a later run with:",
            "",
            "```sh",
            command,
            "```",
            "",
        ]
        name = "PROVENANCE_FSDS.md" if only_fsds else "PROVENANCE.md"
        (self._out_dir / name).write_text("\n".join(lines))


class EsefFixtureFreezer(FixtureFreezer):
    """Trims landed ESEF files into small, real test fixtures.

    Reports: those of the universe's fiscal years (by period end), with every
    numeric fact and the first TEXT_FACTS facts with a language, so the copy's
    language can still be told. Index files of those years: the entries of the
    frozen reports, the universe companies' other filings (interim reports, to
    test the selection) and the first UNRELATED_FILINGS entries of other
    entities, with the entities they refer to. A report's other copies never
    landed (they were skipped), so the index leaves them out. Entries and facts
    are copied unchanged, only selected.
    """

    TEXT_FACTS = 3
    UNRELATED_FILINGS = 3

    def freeze(self, *, manifest_path: str) -> None:
        years = {str(y) for y in self._universe.fiscal_years}
        records = self._landed(manifest_path=manifest_path)
        reports = {
            filing_id: r
            for r in records
            if r.dataset == EsefDataset.XBRL_JSON
            and (filing_id := self._name(record=r)[1])[21:25] in years
        }
        indexes = [
            r
            for r in records
            if r.dataset == EsefDataset.INDEX
            and self._name(record=r)[1].removeprefix("filings-") in years
        ]
        self._out_dir.mkdir(parents=True, exist_ok=True)
        for record in sorted(indexes, key=lambda r: r.path or ""):
            self._write(
                record=record,
                document=self.trim_index(
                    document=self._load(record=record), frozen=set(reports)
                ),
                rule=f"frozen reports, other filings of the universe, "
                f"{self.UNRELATED_FILINGS} other entities",
            )
        for filing_id in sorted(reports):
            record = reports[filing_id]
            self._write(
                record=record,
                document=self.trim_report(document=self._load(record=record)),
                rule=f"numeric facts, {self.TEXT_FACTS} text facts",
            )
        self._write_provenance(manifest_path=manifest_path)

    def trim_index(self, *, document: Json, frozen: set[str]) -> Json:
        leis = {c.lei for c in self._universe.esef_companies}
        # A frozen report's period, as LEI-YYYY-MM-DD: its other copies are left out.
        frozen_periods = {filing_id[:31] for filing_id in frozen}
        identifiers = {
            e["id"]: e["attributes"].get("identifier") for e in document["included"]
        }
        kept: list[Json] = []
        unrelated = 0
        for filing in document["data"]:
            filing_id = filing["attributes"].get("fxo_id") or ""
            entity = filing["relationships"]["entity"]["data"]["id"]
            if identifiers.get(entity) in leis:
                if filing_id in frozen or filing_id[:31] not in frozen_periods:
                    kept.append(filing)
            elif unrelated < self.UNRELATED_FILINGS:
                kept.append(filing)
                unrelated += 1
        entities = {f["relationships"]["entity"]["data"]["id"] for f in kept}
        return {
            **document,
            "data": kept,
            "included": [e for e in document["included"] if e["id"] in entities],
        }

    def trim_report(self, *, document: Json) -> Json:
        facts: Json = {}
        text = 0
        for fact_id, fact in document["facts"].items():
            dimensions = fact["dimensions"]
            if "unit" in dimensions:
                facts[fact_id] = fact
            elif "language" in dimensions and text < self.TEXT_FACTS:
                facts[fact_id] = fact
                text += 1
        return {**document, "facts": facts}

    def _name(self, *, record: ManifestRecord) -> tuple[str, str]:
        """The landed file's dataset prefix and name, without .json."""
        name = self._relative(record=record).rsplit("/", 1)[-1].removesuffix(".json")
        dataset = str(record.dataset)
        return dataset, name.removeprefix(f"{dataset}_")

    def _write_provenance(self, *, manifest_path: str) -> None:
        run_id = manifest_path.rsplit("/", 1)[-1].removesuffix(".jsonl")
        lines = [
            "# ESEF fixtures",
            "",
            "Real files from filings.xbrl.org, trimmed to stay small. Generated by",
            "`scripts/freeze_fixtures.py`; do not edit by hand.",
            "",
            f"- Ingest run: `{run_id}`",
            f"- Manifest: `{self._root}{manifest_path}`",
            f"- Reports of the fiscal years {sorted(self._universe.fiscal_years)}:"
            f" every numeric fact, and the first {self.TEXT_FACTS} facts with a"
            " language.",
            "- Index files of those years: the entries of the frozen reports, the"
            " universe companies' other filings (interim reports), and the first"
            f" {self.UNRELATED_FILINGS} entries of other entities, with their"
            " entities. Other copies of a frozen report are left out: they never"
            " landed.",
            "- Entries and facts are copied unchanged, only selected. Files are"
            " re-serialised, so numbers are equal by value, not byte for byte.",
            "",
            "| Fixture | Bytes | Original bytes | Original SHA-256 | Kept |",
            "|---|---|---|---|---|",
            *self._provenance,
            "",
            "Regenerate from a later run with:",
            "",
            "```sh",
            "uv run python scripts/freeze_fixtures.py manifests/<date>/<run>.jsonl"
            " --source esef",
            "```",
            "",
        ]
        (self._out_dir / "PROVENANCE.md").write_text("\n".join(lines))


class FreezeCli:
    """Freezes the files of one ingest run as test fixtures, by source."""

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        parser = argparse.ArgumentParser(description=FreezeCli.__doc__)
        parser.add_argument(
            "manifest", help="manifest path relative to the landing root"
        )
        parser.add_argument(
            "--source",
            type=Source,
            choices=[Source.EDGAR, Source.ESEF],
            default=Source.EDGAR,
            help="the run's source (default: edgar)",
        )
        parser.add_argument(
            "--out", type=Path, help="fixture folder (default: tests/fixtures/SOURCE)"
        )
        parser.add_argument(
            "--dataset",
            type=EdgarDataset,
            action="append",
            choices=list(EdgarDataset),
            help="only this dataset (repeatable; default: all)",
        )
        parser.add_argument(
            "--config",
            type=Path,
            default=FIXTURE_UNIVERSE_PATH,
            help="universe file (default: the validation slice of the fixtures)",
        )
        source = parser.add_mutually_exclusive_group()
        source.add_argument(
            "--local-dir", type=Path, help="local copy of the landing root"
        )
        source.add_argument(
            "--landing-root",
            type=IngestSettings.parse_landing_root,
            help="landing volume (default: XBRL_LANDING_ROOT or its default)",
        )
        args = parser.parse_args(argv)
        storage: Storage
        if args.local_dir:
            storage = LocalStorage(root=args.local_dir)
        else:
            client = DatabricksClient.from_settings(settings=DatabricksSettings())
            root = args.landing_root or IngestSettings().landing_root
            storage = VolumeStorage(client=client, root=root)
        universe = Universe.load(path=args.config)
        out_dir = args.out or Path("tests/fixtures") / args.source
        if args.source is Source.ESEF:
            if args.dataset:
                parser.error("--dataset applies to edgar only")
            EsefFixtureFreezer(
                storage=storage, out_dir=out_dir, universe=universe
            ).freeze(manifest_path=args.manifest)
            return 0
        EdgarFixtureFreezer(
            storage=storage,
            out_dir=out_dir,
            universe=universe,
            datasets=args.dataset or tuple(EdgarDataset),
        ).freeze(manifest_path=args.manifest)
        return 0


if __name__ == "__main__":
    sys.exit(FreezeCli.main())
