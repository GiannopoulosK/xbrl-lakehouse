import argparse
import hashlib
import json
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from xbrl_lakehouse.common.schemas import EdgarDataset
from xbrl_lakehouse.ingest.manifest import ManifestStore
from xbrl_lakehouse.ingest.protocols import Storage
from xbrl_lakehouse.ingest.schemas import ManifestRecord
from xbrl_lakehouse.ingest.settings import IngestSettings
from xbrl_lakehouse.ingest.storage import LocalStorage, VolumeStorage
from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings

Json = dict[str, Any]


class EdgarFixtureFreezer:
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

    def __init__(self, *, storage: Storage, out_dir: Path) -> None:
        self._storage = storage
        self._manifests = ManifestStore(storage=storage)
        self._out_dir = out_dir
        self._root = storage.location(path="").rstrip("/") + "/"
        self._provenance: list[str] = []

    def freeze(self, *, manifest_path: str) -> None:
        records = self._manifests.landed_files(
            records=self._manifests.read(path=manifest_path)
        )
        by_entity: dict[str, list[ManifestRecord]] = defaultdict(list)
        for record in records:
            by_entity[record.entity_id].append(record)
        self._out_dir.mkdir(parents=True, exist_ok=True)
        for entity_id in sorted(by_entity):
            self._freeze_entity(records=by_entity[entity_id])
        self._write_provenance(manifest_path=manifest_path)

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

    def _load(self, *, record: ManifestRecord) -> Json:
        content = self._storage.read(path=self._relative(record=record))
        if hashlib.sha256(content).hexdigest() != record.sha256:
            raise ValueError(f"{record.path} does not match its manifest hash")
        document: Json = json.loads(content)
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

    def _write_provenance(self, *, manifest_path: str) -> None:
        run_id = manifest_path.rsplit("/", 1)[-1].removesuffix(".jsonl")
        lines = [
            "# EDGAR fixtures",
            "",
            "Real files from SEC EDGAR, trimmed to stay small. Generated by",
            "`scripts/freeze_fixtures.py`; do not edit by hand.",
            "",
            f"- Ingest run: `{run_id}`",
            f"- Manifest: `{self._root}{manifest_path}`",
            f"- Company Facts: the concepts listed in the script, facts with a period"
            f" end on or after {self.MIN_PERIOD_END}, from every form.",
            "- Submissions: the filings those facts refer to, plus the first"
            f" {self.UNRELATED_FILINGS} other filings. History files are included only"
            " if they hold some of those filings; `filings.files` still lists every"
            " original history file.",
            "- Facts and filings are copied unchanged, only selected. Files are"
            " re-serialised, so numbers are equal by value, not byte for byte.",
            "",
            "| Fixture | Bytes | Original bytes | Original SHA-256 | Kept |",
            "|---|---|---|---|---|",
            *self._provenance,
            "",
            "Regenerate from a later run with:",
            "",
            "```sh",
            "uv run python scripts/freeze_fixtures.py manifests/<date>/<run>.jsonl",
            "```",
            "",
        ]
        (self._out_dir / "PROVENANCE.md").write_text("\n".join(lines))

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        parser = argparse.ArgumentParser(description=EdgarFixtureFreezer.__doc__)
        parser.add_argument(
            "manifest", help="manifest path relative to the landing root"
        )
        parser.add_argument("--out", type=Path, default=Path("tests/fixtures/edgar"))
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
        EdgarFixtureFreezer(storage=storage, out_dir=args.out).freeze(
            manifest_path=args.manifest
        )
        return 0


if __name__ == "__main__":
    sys.exit(EdgarFixtureFreezer.main())
