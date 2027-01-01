"""Measure cold-session ORM calls with deterministic synthetic data."""
from statistics import median
from time import perf_counter

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.catalog.services import OfferingFilter, list_offerings
from app.db.models import Offering
from app.discovery.index import Offline, index
from app.discovery.search import Query, search
from tests.fixtures import build_fixture_catalog
from tools.lab import database


def measure(engine, label, operation):
    counts, times = [], []
    def count(*args):
        counts[-1] += 1
    event.listen(engine, "before_cursor_execute", count)
    for _ in range(8):
        counts.append(0)
        start = perf_counter()
        with Session(engine) as db:
            result = operation(db)
        times.append((perf_counter()-start)*1000)
    event.remove(engine, "before_cursor_execute", count)
    print(label, "SQL", median(counts[1:]), "median ms", round(median(times[1:]), 2),
          "rows", len(result.get("items",result.get("results",[]))))


if __name__ == "__main__":
    with database() as url:
        engine = create_engine(url)
        with Session(engine) as db:
            build_fixture_catalog(db)
            o = db.query(Offering).filter_by(slug="fixture-cloud-alpha-v1").one()
            db.add_all(Offering(slug=f"example-{i}", model_id=o.model_id, provider_id=o.provider_id,
                                deployment_type="cloud", availability_status="available") for i in range(495))
            db.flush()
            index(db,provider=Offline())
            db.commit()
        measure(engine, "directory", lambda db: list_offerings(db, OfferingFilter(page=1,page_size=20,sort_by="id",sort_order="asc")))
        measure(engine, "discovery", lambda db: search(db, Query(query="coding",license=None,budget=None)))
        engine.dispose()
