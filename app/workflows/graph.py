"""Bounded workflow language. Conditions are labels and never interpreted."""
from collections import defaultdict
from graphlib import CycleError, TopologicalSorter
from itertools import product
from math import isclose, prod
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.errors import APIError
from app.projects.schemas import UsageAssumptions

Key = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,39}$")]
Contract = Literal["text", "json", "audio", "image", "document", "video", "vector"]
Probability = Annotated[float, Field(ge=0, le=1)]
ID = Annotated[int, Field(gt=0, le=2147483647)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Position(Strict):
    x: float = Field(ge=-50000, le=50000)
    y: float = Field(ge=-50000, le=50000)


class Node(Strict):
    key: Key
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=600)
    kind: Literal["model", "software", "human"] = "model"
    capability: str = Field(default="large_language_models", pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    input_schema: Contract = "text"
    output_schema: Contract = "text"
    offering_id: ID | None = None
    fallback_id: ID | None = None
    fallback_probability: Probability | None = None
    timeout_ms: int = Field(default=30000, ge=1, le=86400000)
    latency_ms: float | None = Field(default=None, ge=0, le=86400000)
    benchmark_run_ids: list[ID] = Field(default_factory=list, max_length=10)
    position: Position | None = None


class Edge(Strict):
    source: Key
    target: Key
    condition: str | None = Field(default=None, min_length=1, max_length=160)
    probability: Probability | None = None


class Draft(Strict):
    name: str = Field(default="New workflow", min_length=1, max_length=160)
    objective: str = Field(default="", max_length=4000)
    profile_id: ID | None = None
    template: Literal["auto", "sequential", "parallel", "routing", "cascade", "fallback",
                      "review", "workers", "multi_agent", "approval", "validation"] = "auto"
    nodes: list[Node] = Field(default_factory=list, max_length=32)
    edges: list[Edge] = Field(default_factory=list, max_length=96)
    usage: UsageAssumptions = Field(default_factory=UsageAssumptions)
    architecture: Literal["auto", "single", "specialized", "local", "hybrid", "custom"] = "auto"

    @model_validator(mode="after")
    def source(self):
        if not self.profile_id and not self.objective:
            raise ValueError("Choose a confirmed profile or enter an objective.")
        if not self.nodes and self.edges:
            raise ValueError("Edges require nodes.")
        return self


def invalid(message: str):
    raise APIError(422, "invalid_workflow", message)


class Graph:
    def __init__(self, nodes: list[Node], edges: list[Edge]):
        self.nodes = {n.key: n for n in nodes}
        if not nodes or len(nodes) > 32 or len(nodes) != len(self.nodes):
            invalid("Provide 1–32 nodes with unique identifiers.")
        self.parents = {key: [] for key in self.nodes}
        self.routes = defaultdict(list)
        for e in edges:
            if e.source not in self.nodes or e.target not in self.nodes:
                invalid("A dependency references a missing node.")
            if e.source in self.parents[e.target]:
                invalid("Duplicate dependency.")
            if self.nodes[e.source].output_schema != self.nodes[e.target].input_schema:
                invalid(f"Incompatible contracts: {e.source} → {e.target}. Add a conversion step.")
            self.parents[e.target].append(e.source)
            if e.condition:
                self.routes[e.source].append(e)
            elif e.probability is not None:
                invalid("A probability requires a routing condition.")
        try:
            self.order = list(TopologicalSorter(self.parents).static_order())
        except CycleError:
            invalid("Cycle detected. Add a separate, bounded revision step.")
        for group in self.routes.values():
            if len({e.condition for e in group}) != len(group):
                invalid("Route labels must be distinct per source.")
            probs = [e.probability for e in group]
            if any(p is not None for p in probs) and (
                None in probs or sum(probs) > 1 + 1e-10
            ):
                invalid("Supply all route probabilities with a sum ≤ 1, or leave all blank.")
        self.scenarios = self._scenarios()
        self.frequency = {k: sum(p for p, active in self.scenarios if k in active) for k in self.nodes}

    def _scenarios(self):
        """Exclusive known routes; unweighted edges all active. Joins wait for active parents."""
        choices = []
        for source, group in self.routes.items():
            if group[0].probability is None:
                continue
            options = [(e.target, e.probability) for e in group if e.probability]
            total = sum(p for _, p in options)
            if not isclose(total, 1):
                options.append((None, 1 - total))
            choices.append([(source, target, p) for target, p in options])
        if prod(map(len, choices)) > 256:
            invalid("Reduce the number of independent routes (maximum 256 scenarios).")
        scenarios = []
        for selection in product(*choices):
            blocked = {(s, e.target) for s, t, _ in selection for e in self.routes[s] if e.target != t}
            active = {}
            for k in self.order:
                parents = [a for a in self.parents[k] if a in active and (a, k) not in blocked]
                if parents or not self.parents[k]:
                    active[k] = parents
            scenarios.append((prod(p for _, _, p in selection), active))
        return scenarios

    def timing(self, durations: dict[str, float | None]):
        """Expected critical-path duration and longest reachable path."""
        expected, longest, path = 0.0, -1, []
        for probability, active in self.scenarios:
            done = {}
            for key, parents in active.items():
                if durations[key] is None:
                    return None, []
                start, chain = max((done[p] for p in parents), default=(0, []))
                done[key] = start + durations[key], chain + [key]
            elapsed, chain = max(done.values())
            expected += probability * elapsed
            if elapsed > longest:
                longest, path = elapsed, chain
        return expected, path
