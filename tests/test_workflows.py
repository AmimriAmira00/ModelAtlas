from dataclasses import replace

import pytest
from sqlalchemy import select

from app.core.errors import APIError
from app.db.models import WorkflowEdge, WorkflowNode
from app.projects.engine import catalog_items_from_db
from app.projects.schemas import Requirements
from app.workflows.graph import Draft, Edge, Graph, Node
from app.workflows.planner import plan
from app.workflows.templates import decompose
from tests.fixtures import build_fixture_catalog
from tests.test_benchmarks import _auth

BASE = "/api/v1/workflows"


def node(key, **kwargs):
    return Node(key=key, name=key, **kwargs)


def edge(pair, **kwargs):
    return Edge(source=pair[0], target=pair[1], **kwargs)


def test_decomposition():
    simple, _, _ = decompose(Draft(objective="Summarize a memo"), Requirements())
    assert len(simple) == 1
    chain, edges, _ = decompose(Draft(objective="Transcribe audio then summarize for human approval"), Requirements())
    assert [n.input_schema for n in chain] == ["audio", "text", "text"]
    assert chain[-1].kind == "human"
    assert Graph(chain, edges).order == ["n1", "n2", "n3"]


@pytest.mark.parametrize("pattern", ["parallel", "routing", "review", "workers", "multi_agent",
                                     "cascade", "approval", "validation", "fallback"])
def test_bounded_patterns(pattern):
    nodes, edges, _ = decompose(Draft(objective="Classify and summarize", template=pattern), Requirements())
    assert len(Graph(nodes, edges).order) == len(nodes)


def test_parallel_and_routing():
    nodes = [node(k) for k in "dcba"]
    graph = Graph(nodes, [edge(p) for p in ("ab", "ac", "bd", "cd")])
    assert graph.order[0] == "a" and graph.order[-1] == "d"
    times = dict(a=10, b=20, c=40, d=5)
    assert graph.timing(times) == (55, ["a", "c", "d"])
    routed = Graph(nodes, [edge("ab", condition="A", probability=.75), edge("ac", condition="B", probability=.25),
                           edge("bd"), edge("cd")])
    assert routed.timing(times) == (40, ["a", "c", "d"])
    assert routed.frequency == dict(a=1, b=.75, c=.25, d=1)
    assert routed.timing({**times, "c": None}) == (None, [])


@pytest.mark.parametrize("edges", [[edge("ab"), edge("ba")], [edge("ax")], [edge("aa")],
                                  [edge("ab"), edge("ab")], [edge("ab", probability=.4)]])
def test_invalid_dependencies(edges):
    with pytest.raises(APIError):
        Graph([node("a"), node("b")], edges)


def test_bad_contract():
    with pytest.raises(APIError, match="Incompatible"):
        Graph([node("a", output_schema="audio"), node("b")], [edge("ab")])


def test_scenario_limit_and_incomplete_weights():
    with pytest.raises(APIError, match="probabilities"):
        Graph([node(k) for k in "abc"], [edge("ab", condition="A", probability=.7),
                                         edge("ac", condition="B", probability=.6)])
    with pytest.raises(APIError, match="256"):
        Graph([node(k) for k in "abcdefghij"], [edge(pair, condition="Continue", probability=.5)
              for pair in ("ab","bc","cd","de","ef","fg","gh","hi","ij")])


def test_deterministic_plan_and_approval_order():
    deterministic = plan(Draft(objective="Deduplicate and validate records"), Requirements(), [], None)
    assert deterministic["alternatives"]["local"]["monthly_usd"] == 0
    assert all(n["kind"] == "software" for n in deterministic["draft"]["nodes"])
    nodes, _, _ = decompose(Draft(objective="Draft an email for human approval", template="review"), Requirements())
    assert nodes[-1].kind == "human" and nodes[-2].capability == "revision"


def test_explicit_choice_and_unavailable_budget(client, db_session):
    data = build_fixture_catalog(db_session)
    auth = _auth(client)
    payload = {"objective":"Summarize notes", "architecture":"local"}
    result = client.post(BASE, headers=auth, json=payload).json()
    assert result["selected"] == "local"
    assert result["alternatives"]["local"]["assignments"]["n1"]["primary"]["deployment"] == "local"
    payload = {"objective":"Summarize notes under $5 per month", "nodes":[
        {"key":"a","name":"Summarize", "offering_id":data["offerings"]["cloud_alpha"].id}]}
    assert client.post(BASE + "/plan", headers=auth, json=payload).json()["recommended"] is None
    assert client.post(BASE, headers=auth, json=payload).status_code == 422


def test_assignment_cost_fallback_and_constraints(db_session):
    data = build_fixture_catalog(db_session)["offerings"]
    items = [replace(i, latency_ms=20) for i in catalog_items_from_db(db_session)]
    cloud, local = data["cloud_alpha"].id, data["local_alpha"].id
    draft = Draft(objective="Summarize", nodes=[
        node("a", offering_id=local, fallback_id=cloud, fallback_probability=.2),
        node("b", offering_id=cloud)], edges=[edge("ab", condition="urgent", probability=.5)])
    result = plan(draft, Requirements(), items, None)
    option = result["alternatives"]["hybrid"]
    assert option["monthly_usd"] == pytest.approx(12.5 * .7)
    assert option["latency_ms"] == pytest.approx(34)
    assert not plan(draft, Requirements(monthly_budget_usd=1), items, None)["recommended"]
    with pytest.raises(APIError):
        plan(draft, Requirements(data_may_leave_local=False), items, None)
    draft.nodes[0].fallback_id = local
    with pytest.raises(APIError, match="different"):
        plan(draft, Requirements(), items, None)
    draft.nodes[0].fallback_id = data["cloud_beta"].id
    with pytest.raises(APIError, match="incompatible"):
        plan(draft, Requirements(), items, None)


def test_versions_and_exports(client, db_session):
    build_fixture_catalog(db_session)
    auth = _auth(client)
    other = _auth(client, "other@example.com")
    payload = dict(objective="Summarize notes then request human approval", name="Private notes")
    assert client.post(BASE, json=payload).status_code == 401
    created = client.post(BASE, headers=auth, json=payload)
    assert created.status_code == 201, created.text
    result = created.json()
    assert result["recommended"] == "single"
    assert len(db_session.scalars(select(WorkflowNode)).all()) == 2
    assert db_session.scalar(select(WorkflowEdge)).target == "n2"
    versions = f"{BASE}/{result['workflow_id']}/versions"
    payload["name"] = "Changed"
    assert client.post(versions, headers=auth, json=payload).json()["number"] == 2
    assert client.get(versions + "/1", headers=auth).json() == result
    assert client.get(BASE, headers=other).json()["workflows"] == []
    assert client.post(versions, headers=other, json=payload).status_code == 404
    for fmt in ("mermaid", "markdown", "json"):
        path = versions + "/1/export?format=" + fmt
        assert client.get(path, headers=other).status_code == 404
        export = client.get(path, headers=auth).json()
        if fmt == "json":
            assert export == result
        else:
            assert "W_n1 --> W_n2" in export["content"]
            assert "Changed" not in export["content"]
    assert client.post(BASE, json={"objective": "password=unsafe"}, headers=auth).status_code >= 400


def test_profile_access(client, db_session):
    build_fixture_catalog(db_session)
    auth = _auth(client)
    project = client.post("/api/v1/projects", json={"name": "Private"}, headers=auth).json()
    profile = client.post(f"/api/v1/projects/{project['id']}/requirements", headers=auth,
                          json={"objectives": "Summarize", "data_may_leave_local": False}).json()
    payload = {"profile_id": profile["id"]}
    preview = client.post(BASE + "/plan", headers=auth, json=payload)
    assert preview.status_code == 200, preview.text
    assert set(preview.json()["alternatives"]) == {"single", "local", "custom"}
    other = _auth(client, "second@example.com")
    assert client.post(BASE + "/plan", headers=other, json=payload).status_code == 404


def test_owner_benchmark_matching_and_mock_exclusion(client, db_session):
    from app.benchmarks.worker import run_one
    from app.benchmarks.providers import DeterministicMockAdapter
    from app.db.models import BenchmarkRun
    from app.db.session import make_session_factory
    from tests.test_benchmarks import _payload

    local = build_fixture_catalog(db_session)["offerings"]["local_alpha"]
    auth = _auth(client)
    payload = _payload(models=[{"provider":"ollama", "model":"Alpha Chat", "offering_id":local.id,
                                "parameters":{"max_output_tokens":32}}])
    definition = client.post("/api/v1/benchmarks", json=payload, headers=auth).json()
    run = client.post(f"/api/v1/benchmarks/{definition['id']}/runs", headers=auth,
                      json={"confirm_execution_and_budget":True}).json()
    # The test adapter is injected; the network is never used.
    assert run_one(make_session_factory(db_session.get_bind()), {"ollama":DeterministicMockAdapter()})
    preview = client.post(BASE + "/plan", json={"objective":"Classify emails locally"}, headers=auth).json()
    assignment = preview["alternatives"]["single"]["assignments"]["n1"]
    assert assignment["primary"]["benchmark"]["run_ids"] == [run["id"]]
    assert assignment["primary"]["quality"] == 1
    assert "positive example" not in str(preview)
    other = _auth(client, "outsider@example.com")
    assert client.post(BASE + "/plan", json=preview["draft"], headers=other).status_code == 404
    assert db_session.get(BenchmarkRun, run["id"]).status.value == "completed"
    payload["models"][0]["provider"] = "mock"
    definition = client.post("/api/v1/benchmarks", json=payload, headers=auth).json()
    mock = client.post(f"/api/v1/benchmarks/{definition['id']}/runs", headers=auth,
                       json={"confirm_execution_and_budget":True}).json()
    assert run_one(make_session_factory(db_session.get_bind()), {"mock":DeterministicMockAdapter()})
    preview["draft"]["nodes"][0]["benchmark_run_ids"] = [mock["id"]]
    assert client.post(BASE + "/plan", json=preview["draft"], headers=auth).status_code == 422
