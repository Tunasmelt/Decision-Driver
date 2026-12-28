"""Applies apps/api/migrations/*.sql in name order, each once, in its own transaction.

Run as the database owner, not as the API's role: MIGRATION_DATABASE_URL=... python -m howsure.store.migrate
"""

from pathlib import Path

import psycopg

from howsure.config import required

MIGRATIONS = Path(__file__).parents[2] / "migrations"


def migrate(url: str) -> list[str]:
    applied: list[str] = []
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("select pg_advisory_lock(hashtext('howsure_migrations'))")
        conn.execute(
            "create table if not exists schema_migrations"
            " (name text primary key, applied_at timestamptz not null default now())"
        )
        done = {name for (name,) in conn.execute("select name from schema_migrations")}
        for file in sorted(MIGRATIONS.glob("*.sql")):
            if file.name in done:
                continue
            with conn.transaction():
                conn.execute(file.read_bytes())
                conn.execute("insert into schema_migrations (name) values (%s)", [file.name])
            applied.append(file.name)
    return applied


if __name__ == "__main__":
    print("\n".join(migrate(required("MIGRATION_DATABASE_URL"))) or "nothing to apply")
