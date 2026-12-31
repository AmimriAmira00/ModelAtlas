"""Small, inspectable task vocabulary; templates expand to ordinary editable DAGs."""
import re

from app.projects.schemas import Requirements
from app.workflows.graph import Draft, Edge, Node, invalid

RULES = {
    "speech_recognition": r"transcrib|transcription|speech recognition|speech.to.text",
    "ocr": r"\bocr\b|read scanned",
    "computer_vision": r"image recognition|object detection",
    "embeddings": r"embed|semantic search|retrieval|\brag\b",
    "reranking": r"re-?rank",
    "text_classification": r"classif|categori[sz]",
    "structured_json_extraction": r"extract.{0,40}json|structured json",
    "information_extraction": r"extract (?:entities|fields|names|information)|entity extraction|information extraction",
    "translation": r"translat",
    "coding": r"code review|(?:write|generate) code|refactor|coding|code generation",
    "summary": r"summari[sz]|summary",
    "large_language_models": r"answer|draft|chatbot|generate text|compose|write (?:a |an )?(?:response|report|email)",
    "image_generation": r"generate (?:an? )?image|image generation",
    "text_to_speech": r"text.to.speech|read aloud",
    "validation": r"validat(?:e|ion)|check schema",
    "deduplication": r"deduplicat|remove duplicates",
    "sort": r"sort records",
    "approval": r"human (?:approval|review)|manual approval",
}
ALIASES = {"classification": "text_classification", "coding_correctness": "coding",
           "json_extraction": "structured_json_extraction", "entity_extraction": "information_extraction"}
INPUTS = {"speech_recognition": "audio", "computer_vision": "image", "ocr": "image"}
OUTPUTS = {"text_to_speech": "audio", "image_generation": "image", "embeddings": "vector",
           "structured_json_extraction": "json", "information_extraction": "json"}


def decompose(draft: Draft, req: Requirements):
    text = " ".join([draft.objective, *req.features]).lower()
    matches = sorted((m.start(), task) for task, regex in RULES.items() if (m := re.search(regex, text)))
    tasks = [task for _, task in matches]
    if "structured_json_extraction" in tasks and "information_extraction" in tasks:
        tasks.remove("information_extraction")
    for value in req.required_tasks:
        task = ALIASES.get(value, value)
        if task == "local_inference" or (task == "large_language_models" and "summary" in tasks):
            continue
        if task not in tasks:
            tasks.append(task)
    if "approval" in tasks:
        tasks.remove("approval")
        tasks.append("approval")
    if not tasks:
        tasks = ["large_language_models"]
    if req.output_modalities == ["json"] and tasks == ["large_language_models"]:
        tasks = ["structured_json_extraction"]
    pattern = draft.template
    if pattern == "auto":
        pattern = next((key for key, regex in [
            ("review", "evaluate and (revise|improve)|evaluator.optimizer"),
            ("routing", "route (by|to)|conditional rout"),
            ("multi_agent", "multi.agent"), ("workers", "orchestrator|specialist workers"),
            ("parallel", "in parallel|simultaneously"),
            ("cascade", "cascade|low confidence"), ("fallback", "fall ?back|failover"),
        ] if re.search(regex, text)), "sequential")

    nodes, edges = [], []

    def add(task, parents=(), *, name=None, kind="model", condition=None, output=None):
        if not re.fullmatch("[a-z][a-z0-9_-]{0,63}", task):
            invalid("Use lowercase capability identifiers in the project profile.")
        key = f"n{len(nodes) + 1}"
        source = req.input_modalities[0] if len(req.input_modalities) == 1 else "text"
        if source not in ("audio", "image", "video", "text", "json", "document", "vector"):
            source = "text"
        inp = INPUTS.get(task, parents[0].output_schema if parents else source)
        out = output or OUTPUTS.get(task, inp if kind != "model" else "text")
        title = name or {"large_language_models": "Generate response", "summary": "Summarize",
                         "approval": "Human approval", "validation": "Validate output"}.get(
                             task, task.replace("_", " ").capitalize())
        node = Node(key=key, name=title, description=f"{title}: consume {inp} and produce {out}.",
                    kind=kind, capability=task, input_schema=inp, output_schema=out)
        nodes.append(node)
        edges.extend(Edge(source=p.key, target=key, condition=condition) for p in parents)
        return node

    def step(task, parents, **kwargs):
        if task == "approval":
            return add(task, parents, kind="human", **kwargs)
        if task in ("validation", "deduplication", "sort"):
            return add(task, parents, kind="software", **kwargs)
        result = add(task, parents, **kwargs)
        if task == "embeddings" and (len(tasks) > 1 or re.search("search|retrieval|rag", text)):
            result = add("lookup", [result], name="Retrieve matching passages", kind="software", output="text")
        return result

    if pattern in ("parallel", "workers", "multi_agent", "routing"):
        if pattern == "parallel" and len(tasks) < 2:
            invalid("Specify two independent tasks for parallel processing.")
        if pattern in ("workers", "multi_agent") and len([t for t in tasks if t not in (
            "approval", "validation", "sort", "deduplication"
        )]) < 2:
            invalid("Separate worker roles require at least two distinct responsibilities.")
        approval = pattern != "routing" and "approval" in tasks
        if approval:
            tasks.remove("approval")
            if len(tasks) < 2:
                invalid("Approval follows the parallel work. Supply two independent tasks or use a sequence.")
        roots = []
        if pattern != "parallel":
            roots = [add("dispatch", kind="software" if pattern == "routing" else "model",
                         name="Route input" if pattern == "routing" else "Coordinate responsibilities")]
        if pattern == "routing" and len(tasks) == 1:
            tasks.append("approval")
        leaves = [step(t, roots, condition=f"Route {i+1}" if pattern == "routing" else None)
                  for i, t in enumerate(tasks)]
        if pattern in ("workers", "multi_agent"):
            leaves = [add("synthesis", leaves, name="Synthesize worker results")]
        if approval:
            step("approval", leaves)
    else:
        approval = tasks[-1] == "approval" and len(tasks) > 1
        if approval:
            tasks.pop()
        last = []
        for task in tasks:
            last = [step(task, last)]
        if pattern == "review":
            feedback = add("evaluation", last, name="Evaluate draft against criteria")
            add("revision", [*last, feedback], name="Revise once using feedback")
        elif pattern == "cascade":
            if last[0].kind != "model" or last[0].output_schema != "text":
                invalid("Use a text-producing model for the cascade or build the routing manually.")
            step(tasks[-1], last, name="Escalate low-confidence answer", condition="Low confidence")
        elif pattern == "validation" and pattern != tasks[-1]:
            last = [step(pattern, last)]
        if approval or (pattern == "approval" and tasks[-1] != "approval"):
            if pattern in ("review", "cascade"):
                last = [nodes[-1]] if pattern == "review" else [*last, nodes[-1]]
            step("approval", last)
    if len(nodes) > 32:
        invalid("Reduce the number of responsibilities to 32 or fewer.")
    return nodes, edges, pattern
