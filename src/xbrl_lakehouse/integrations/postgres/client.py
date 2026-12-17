import re
from collections.abc import Mapping, Sequence
from datetime import date
from typing import LiteralString

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from xbrl_lakehouse.integrations.postgres.errors import PostgresError
from xbrl_lakehouse.integrations.postgres.schemas import TableLoad


class PostgresClient:
    """Parameterised queries, and the replacement of a whole schema, on a Postgres
    database given by its URL.

    Each call opens a connection of its own, as DatabricksSqlClient does: a hosted
    database that stops when idle (Neon) drops the ones a pool would keep.
    """

    # A stopped database starts when the first connection asks for it.
    CONNECT_SECONDS = 30
    # :name, but not the ::type of a cast.
    PARAMETER = re.compile(r"(?<!:):([a-z_]\w*)")

    def __init__(self, *, url: str) -> None:
        self._url = url

    @property
    def location(self) -> str:
        """The host and database, for a log: the URL has the password."""
        try:
            parts = conninfo_to_dict(self._url)
        except psycopg.Error as exc:
            # The error quotes the URL.
            raise PostgresError("not a Postgres URL") from exc
        return f"{parts.get('host')}:{parts.get('port', 5432)}/{parts.get('dbname')}"

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]:
        """The rows of one query, by column name, in a read-only transaction.
        `:name` in the statement takes its value from parameters, which are bound.
        Raises PostgresError if the query or the connection fails."""
        marked = self.PARAMETER.sub(r"%(\1)s", statement.replace("%", "%%"))
        try:
            with psycopg.connect(
                self._url, connect_timeout=self.CONNECT_SECONDS, row_factory=dict_row
            ) as connection:
                connection.read_only = True
                return connection.execute(marked, dict(parameters)).fetchall()
        except psycopg.Error as exc:
            raise PostgresError(f"{type(exc).__name__}: {exc}") from exc

    def replace_schema(
        self, *, schema: str, statements: Sequence[str], loads: Sequence[TableLoad]
    ) -> None:
        """Runs the statements, which create tables and name no schema, in a new
        schema, fills the tables, and gives it the old one's name. All in one
        transaction: a reader sees the old rows or the new ones, and an error leaves
        the old ones in place.

        The old schema stays as <schema>_previous until the next call: dropping it
        here would lock tables that queries are reading, and deadlock with them."""
        try:
            with psycopg.connect(
                self._url, connect_timeout=self.CONNECT_SECONDS
            ) as connection:
                names = {
                    "live": sql.Identifier(schema),
                    "next": sql.Identifier(f"{schema}_next"),
                    "previous": sql.Identifier(f"{schema}_previous"),
                }

                def run(text: LiteralString, /) -> None:
                    """Positional only, as it stands in for connection.execute."""
                    connection.execute(sql.SQL(text).format(**names))

                run("DROP SCHEMA IF EXISTS {previous} CASCADE")
                run("CREATE SCHEMA {next}")
                run("SET LOCAL search_path TO {next}")
                for statement in statements:
                    connection.execute(statement)
                for load in loads:
                    self._copy(connection=connection, load=load)
                run("CREATE SCHEMA IF NOT EXISTS {live}")
                run("ALTER SCHEMA {live} RENAME TO {previous}")
                run("ALTER SCHEMA {next} RENAME TO {live}")
        except psycopg.Error as exc:
            raise PostgresError(f"{type(exc).__name__}: {exc}") from exc

    @staticmethod
    def _copy(
        *,
        connection: psycopg.Connection[tuple[object, ...]],
        load: TableLoad,
    ) -> None:
        command = sql.SQL("COPY {} ({}) FROM STDIN").format(
            sql.Identifier(load.table),
            sql.SQL(", ").join(sql.Identifier(c) for c in load.columns),
        )
        with connection.cursor() as cursor, cursor.copy(command) as copy:
            for row in load.rows:
                copy.write_row(row)
