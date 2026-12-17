import pytest

from xbrl_lakehouse.integrations.postgres.client import PostgresClient
from xbrl_lakehouse.integrations.postgres.errors import PostgresError


def test_location_leaves_the_password_out() -> None:
    client = PostgresClient(url="postgresql://me:secret@db.example.com/site?sslmode=x")

    assert client.location == "db.example.com:5432/site"


def test_a_malformed_url_is_not_quoted_in_the_error() -> None:
    with pytest.raises(PostgresError) as error:
        _ = PostgresClient(url="me:secret@db").location
    assert "secret" not in str(error.value)


def test_a_failed_connection_raises_our_error() -> None:
    # Port 1 refuses at once.
    client = PostgresClient(url="postgresql://me:secret@127.0.0.1:1/site")

    with pytest.raises(PostgresError) as error:
        client.query(statement="SELECT 1", parameters={})
    assert "secret" not in str(error.value)
