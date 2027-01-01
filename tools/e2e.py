"""Real API and worker with a synthetic catalog and private local test accounts."""
import os
import secrets
import socket
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import User
from tests.fixtures import build_fixture_catalog
from tools.lab import database, environment


def stop(process):
    process.terminate()
    process.wait(timeout=15)


if __name__ == "__main__":
    for port in (18722,18723):
        with socket.socket() as check:
            check.bind(("127.0.0.1",port))
    with database() as url, ExitStack() as stack:
        env = environment(url)
        env.update(ATLAS_E2E_ADMIN=secrets.token_hex(24), MODELATLAS_API_URL="http://127.0.0.1:18722",
                   WORKER_ROLE="benchmark")
        engine = create_engine(url)
        with Session(engine) as db:
            build_fixture_catalog(db)
            db.add(User(email="operator@example.org",role="admin",password_hash=hash_password(env["ATLAS_E2E_ADMIN"])))
            db.commit()
        engine.dispose()
        for args in [["uvicorn","app.main:app","--port","18722","--no-access-log"], ["app.benchmarks.worker"]]:
            process = subprocess.Popen([sys.executable,"-m",*args],env=env)
            stack.callback(stop,process)
        edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        if os.name == "nt" and edge.exists():
            env["E2E_BROWSER"] = str(edge)
        subprocess.run(["node","node_modules/@playwright/test/cli.js","test"],cwd="frontend",env=env,check=True)
