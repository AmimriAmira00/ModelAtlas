"""Custom-format PostgreSQL backups and isolated restoration verification."""
import argparse
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.discovery.index import index
from tests.fixtures import build_fixture_catalog
from tools.lab import database


def postgres(url: str, *args: str):
    target = make_url(url)
    if target.get_backend_name() != "postgresql":
        raise ValueError("PostgreSQL required")
    env = dict(os.environ, PGHOST=target.host or "localhost", PGPORT=str(target.port or 5432),
               PGUSER=target.username or "", PGPASSWORD=target.password or "", PGDATABASE=target.database or "")
    if target.host == "localhost":
        engine = create_engine(target)
        with engine.connect() as conn:
            env["PGHOSTADDR"] = str(conn.scalar(text("select inet_server_addr()")))
        engine.dispose()
    if "sslmode" in target.query:
        env["PGSSLMODE"] = str(target.query["sslmode"])
    subprocess.run(args, env=env, check=True)


def backup(url: str, output: Path):
    with os.fdopen(os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"):
        pass
    try:
        postgres(url,"pg_dump","--format=custom","--no-acl","--file",str(output))
        subprocess.run(["pg_restore","--list",str(output)], stdout=subprocess.DEVNULL,check=True)
    except Exception:
        output.unlink(missing_ok=True)
        raise


def verify(path: Path):
    with database(migrate=False) as target:
        postgres(target, "pg_restore","--exit-on-error","--single-transaction","--no-owner","--no-acl",
                 "--dbname",str(make_url(target).database),str(path))
        engine = create_engine(target)
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT version_num, (SELECT count(*) FROM offerings),
                  (SELECT count(*) FROM search_documents WHERE vector_dims(embedding)=768),
                  (SELECT count(*) FROM users)
                FROM alembic_version
            """)).one()
        engine.dispose()
        print("Restored revision, offerings, vectors, accounts:",tuple(result))
        return result


def drill():
    with TemporaryDirectory() as root, database() as source:
        engine = create_engine(source)
        with Session(engine) as db:
            build_fixture_catalog(db)
            n = index(db)["updated"]
            db.commit()
        engine.dispose()
        path = Path(root)/"exercise.dump"
        backup(source,path)
        if tuple(verify(path))[1:] != (5,n,0):
            raise RuntimeError("Restored fixture differs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action",choices=["backup","verify","drill"])
    parser.add_argument("path",type=Path,nargs="?")
    args = parser.parse_args()
    if args.action == "drill":
        drill()
    elif not args.path:
        parser.error("Archive path required")
    elif args.action == "backup":
        backup(get_settings().database_url,args.path)
    else:
        verify(args.path)
