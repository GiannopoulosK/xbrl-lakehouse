import pytest
from pydantic import SecretStr, ValidationError

from xbrl_lakehouse.api.app import ApiApp
from xbrl_lakehouse.api.settings import ApiSettings
from xbrl_lakehouse.integrations.postgres.client import PostgresClient

URL = SecretStr("postgresql://me:secret@localhost/site")


def test_gold_is_named_as_each_source_needs_it() -> None:
    warehouse = ApiSettings(warehouse_id="w", gold_schema="dev_gold")
    postgres = ApiSettings(database_url=URL)

    assert warehouse.gold == "`xbrl_lakehouse`.`dev_gold`"
    assert postgres.gold == "gold"
    assert isinstance(ApiApp.reader(settings=postgres), PostgresClient)


def test_exactly_one_source_must_be_set() -> None:
    with pytest.raises(ValidationError, match="set one of"):
        ApiSettings()
    with pytest.raises(ValidationError, match="set one of") as error:
        ApiSettings(database_url=URL, warehouse_id="w")
    assert "secret" not in str(error.value)
