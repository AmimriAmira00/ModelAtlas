"""Deterministic Markdown parsing and rule-based requirement extraction.

Imported documents are untrusted data: only plain text is parsed, never executed,
and every extracted value keeps its line/section evidence location. Explicitly
stated requirements are distinguished from inferred ones.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from app.core.enums import EXTRACTION_VERSION, RequirementOrigin
from app.projects.schemas import ClarificationQuestion, EvidenceItem, ExtractionResult, Requirements

MAX_SNIPPET = 240

SECTION_HINTS: dict[str, tuple[str, ...]] = {
    "objectives": ("objective", "goal", "purpose", "about", "overview", "summary", "introduction", "mission"),
    "tech_stack": ("tech stack", "technology", "stack", "framework", "libraries", "dependencies", "built with"),
    "features": ("feature", "functionality", "capabilities", "what it does", "requirements"),
    "tasks": ("ai task", "model", "nlp", "use case", "tasks"),
    "integrations": ("integration", "third-party", "apis", "connectors", "services"),
    "deployment": ("deployment", "deploy", "hosting", "host", "infrastructure", "runtime", "environment"),
    "budget": ("budget", "cost", "pricing", "expense", "free"),
    "privacy": ("privacy", "security", "compliance", "data handling", "gdpr", "hipaa", "confidential"),
    "hardware": ("hardware", "gpu", "vram", "ram", "device", "machine", "resources"),
    "volume": ("volume", "traffic", "usage", "scale", "requests"),
    "latency": ("latency", "performance", "speed", "response time", "sla", "reliability"),
    "languages": ("languages", "localization", "i18n", "human languages", "supported languages"),
}

TASK_KEYWORDS: dict[str, tuple[str, ...]] = {
    "large_language_models": ("chatbot", "conversational", "text generation", "llm", "assistant", "summariz", "qa", "question answering"),
    "embeddings": ("embedding", "semantic search", "vector", "retrieval", "rag"),
    "reranking": ("rerank", "re-rank"),
    "coding": ("code generation", "code review", "autocomplete", "refactor", "programming assistant"),
    "reasoning": ("reasoning", "multi-step", "planning", "math problem"),
    "computer_vision": ("computer vision", "image recognition", "object detection", "image classification", "vision"),
    "ocr": ("ocr", "document extraction", "optical character"),
    "image_generation": ("image generation", "generate images", "diffusion", "text-to-image"),
    "speech_recognition": ("speech recognition", "transcrib", "speech-to-text", "asr", "whisper"),
    "text_to_speech": ("text-to-speech", "tts", "voice synthesis", "speak aloud"),
    "translation": ("translat", "multilingual translation"),
    "local_inference": ("local inference", "on-device", "offline inference", "ollama", "llama.cpp"),
}

TECH_TOKENS = (
    "React", "Next.js", "Vue", "Angular", "Svelte", "FastAPI", "Django", "Flask",
    "Node.js", "Express", "Spring Boot", "Python", "TypeScript", "JavaScript",
    "Go", "Rust", "Java", "C++", "C#", "PostgreSQL", "SQLite", "MySQL", "Redis",
    "Docker", "Kubernetes", "PyTorch", "TensorFlow", "LangChain", "Ollama", "Vite",
)
PROGRAMMING_LANGUAGES = ("Python", "TypeScript", "JavaScript", "Go", "Rust", "Java", "C++", "C#")
HUMAN_LANGUAGES = (
    "English", "French", "Spanish", "German", "Italian", "Portuguese", "Arabic",
    "Chinese", "Japanese", "Korean", "Hindi", "Dutch", "Polish", "Turkish", "Swedish",
)
PROVIDER_NAMES = ("OpenAI", "Anthropic", "Google Gemini", "Gemini", "Mistral", "Ollama", "Meta Llama", "DeepSeek")
CAPABILITY_KEYWORDS = {
    "tool_calling": ("tool calling", "function calling", "tools", "agent"),
    "structured_output": ("structured output", "json mode", "schema output", "json output"),
    "streaming": ("streaming", "server-sent events"),
    "vision": ("image input", "vision", "image understanding"),
}

ESSENTIAL_FIELDS = (
    "objectives", "required_tasks", "deployment_type", "monthly_budget_usd",
    "data_may_leave_local", "hardware_limitations", "latency_requirement",
)


@dataclass(frozen=True)
class ParsedLine:
    line: int
    section: str
    text: str


def parse_markdown(text: str) -> list[ParsedLine]:
    """Strip fenced code/HTML comments and preserve line numbers and section headings."""
    lines: list[ParsedLine] = []
    section = "General"
    in_fence = False
    in_comment = False
    for idx, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if stripped.startswith("<!--"):
            if "-->" not in stripped:
                in_comment = True
            continue
        if in_comment:
            if "-->" in stripped:
                in_comment = False
            continue
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        heading = re.match(r"^#{1,6}\s+(.+?)\s*#*$", stripped)
        if heading:
            section = heading.group(1).strip()
            lines.append(ParsedLine(idx, section, section))
            continue
        # Remove markdown link syntax but keep label text.
        clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", stripped)
        clean = re.sub(r"[*_`>#]+", "", clean).strip()
        if clean:
            lines.append(ParsedLine(idx, section, clean))
    return lines


def _section_key(section: str) -> Optional[str]:
    low = section.lower()
    for key, hints in SECTION_HINTS.items():
        if any(h in low for h in hints):
            return key
    return None


def _snippet(text: str) -> str:
    return text[:MAX_SNIPPET]


LIST_FIELDS = frozenset({
    "tech_stack", "features", "required_tasks", "input_modalities", "output_modalities",
    "programming_languages", "existing_integrations", "supported_human_languages",
    "required_capabilities", "license_requirements", "provider_preferences",
})


def _add_value(target: dict[str, Any], field: str, value: Any, evidence: list[EvidenceItem], item: EvidenceItem) -> None:
    """Append list values or set scalar once, preserving first evidence."""
    if field in LIST_FIELDS:
        current = target.setdefault(field, [])
        if isinstance(value, list):
            for v in value:
                if v and v not in current:
                    current.append(v)
        elif value and value not in current:
            current.append(value)
        evidence.append(item)
    elif target.get(field) is None:
        target[field] = value
        evidence.append(item)


def _parse_budget(text: str) -> tuple[Optional[float], Optional[bool]]:
    low = text.lower()
    if re.search(r"(zero\s+(api\s+)?budget|\$0\b|no\s+(paid\s+)?api\s+(budget|cost)|completely\s+free|free\s+only)", low):
        return 0.0, True
    m = re.search(r"(?:budget|max|maximum|under|up\s+to|below)[^\d$]{0,30}\$\s*(\d+(?:\.\d+)?)\s*(?:/\s*(?:mo|month|monthly))?", low)
    if m:
        return float(m.group(1)), float(m.group(1)) == 0
    m = re.search(r"\$\s*(\d+(?:\.\d+)?)\s*(?:/\s*(?:mo|month|monthly)|per\s+month)", low)
    if m:
        return float(m.group(1)), float(m.group(1)) == 0
    return None, None


def _parse_volume(text: str) -> Optional[int]:
    low = text.lower()
    m = re.search(r"(\d[\d,.]*)\s*(k|m)?\s*(?:requests?|req|calls?|messages?)\s*(?:/\s*(month|mo|day|year)|\s*per\s+(month|day|year))", low)
    if not m:
        return None
    raw = float(m.group(1).replace(",", ""))
    mult = {"k": 1000, "m": 1_000_000}.get(m.group(2) or "")
    if mult:
        raw *= mult
    period = m.group(3) or m.group(4)
    if period in ("day",):
        raw *= 30
    elif period in ("year",):
        raw /= 12
    return max(1, int(raw))


def _parse_hardware(text: str) -> Optional[str]:
    if re.search(r"(\d+\s*(?:gb|mb)\s*(?:vram|ram|memory)|rtx\s*\d+|cpu[- ]only|no\s+gpu|raspberry\s*pi|8\s*gb|16\s*gb|24\s*gb|edge\s+device|consumer\s+hardware)", text, re.I):
        return text[:200]
    return None


def _extract_list_from_line(text: str, vocabulary: tuple[str, ...]) -> list[str]:
    low = text.lower()
    found = [v for v in vocabulary if re.search(r"(?<![a-z0-9])" + re.escape(v.lower()) + r"(?![a-z0-9])", low)]
    return found


def extract_requirements(text: str, *, filename: str = "README.md", ai_patch: Optional[dict[str, Any]] = None) -> ExtractionResult:
    """Run the deterministic extraction pipeline and optionally merge validated AI fields."""
    lines = parse_markdown(text)
    values: dict[str, Any] = {}
    evidence: list[EvidenceItem] = []

    def emit(field: str, value: Any, line: ParsedLine, origin: RequirementOrigin, pattern: str) -> None:
        if isinstance(value, list) and not value:
            return
        item = EvidenceItem(
            field=field, value=value, origin=origin, line=line.line, section=line.section,
            snippet=_snippet(line.text), pattern=pattern,
        )
        _add_value(values, field, value, evidence, item)

    for line in lines:
        low = line.text.lower()
        skey = _section_key(line.section)
        explicit_context = bool(skey) or bool(re.search(r"(we need|require|must|should|will use|using|built with|target|support|budget|deploy|host|privacy)", low))
        origin = RequirementOrigin.EXPLICIT if explicit_context else RequirementOrigin.INFERRED

        if skey == "objectives" or re.search(r"\b(this (project|app|application|tool|service)|our goal|objective|purpose)\b", low):
            if len(line.text) >= 20 and not re.search(r"^(objective|goal|purpose|about|overview|summary|introduction|mission)$", low):
                emit("objectives", line.text[:400], line, RequirementOrigin.EXPLICIT if skey == "objectives" or "this project" in low else RequirementOrigin.INFERRED, "objective_statement")

        techs = _extract_list_from_line(line.text, TECH_TOKENS)
        if techs:
            emit("tech_stack", techs, line, origin, "tech_tokens")
        langs = _extract_list_from_line(line.text, PROGRAMMING_LANGUAGES)
        if langs:
            emit("programming_languages", langs, line, origin, "programming_languages")
        providers = _extract_list_from_line(line.text, PROVIDER_NAMES)
        if providers:
            emit("provider_preferences", providers, line, origin, "provider_names")

        for slug, words in TASK_KEYWORDS.items():
            if any(w in low for w in words):
                emit("required_tasks", slug, line, origin, "task_keywords")
        for cap, words in CAPABILITY_KEYWORDS.items():
            if any(w in low for w in words):
                emit("required_capabilities", cap, line, origin, "capability_keywords")

        # Modalities
        m = re.search(r"(?:input|accepts?|ingest)\s*(?:modalit(?:y|ies)|data|format)?\s*[:\-]?\s*([a-z,\s/]+(?:text|image|images|audio|video|pdf|documents?|speech))", low)
        if m:
            emit("input_modalities", [w.strip() for w in re.split(r"[,\s/]+", m.group(1)) if w.strip() in {"text", "image", "images", "audio", "video", "pdf", "documents", "document", "speech"}], line, RequirementOrigin.EXPLICIT, "input_modalities")
        m = re.search(r"(?:output|returns?|produces?|generates?)\s*(?:modalit(?:y|ies)|data|format)?\s*[:\-]?\s*([a-z,\s/]+(?:text|image|images|audio|video|json|speech))", low)
        if m:
            emit("output_modalities", [w.strip() for w in re.split(r"[,\s/]+", m.group(1)) if w.strip() in {"text", "image", "images", "audio", "video", "json", "speech"}], line, RequirementOrigin.EXPLICIT, "output_modalities")

        # Human languages (only when explicitly in a language/localization context)
        if skey == "languages" or re.search(r"(human languages|supported languages|localiz|multi-?language|responds? in)", low):
            hl = _extract_list_from_line(line.text, HUMAN_LANGUAGES)
            if hl:
                emit("supported_human_languages", hl, line, RequirementOrigin.EXPLICIT, "human_languages")

        if skey == "integrations" or re.search(r"(integrat(?:e|es|ion)|webhook|oauth|stripe|slack|github|s3|database)", low):
            emit("existing_integrations", line.text[:200], line, origin, "integrations")

        if skey == "features" and re.match(r"^[-*]\s+", line.text):
            emit("features", re.sub(r"^[-*]\s+", "", line.text)[:200], line, RequirementOrigin.EXPLICIT, "feature_bullet")

        if re.search(r"(offline|air-?gapped|on-?prem(?:ise)?|no internet|local[- ]only)", low):
            emit("deployment_type", "offline", line, RequirementOrigin.EXPLICIT if "offline" in low or "air" in low else origin, "deployment_offline")
        elif re.search(r"(hybrid deployment|hybrid architecture|edge[- ]cloud)", low):
            emit("deployment_type", "hybrid", line, origin, "deployment_hybrid")
        elif re.search(r"(self[- ]host|local server|run locally|ollama|docker compose|on[- ]premise)", low):
            emit("deployment_type", "local", line, origin, "deployment_local")
        elif re.search(r"(cloud[- ]only|serverless|aws|gcp|azure|vercel|cloud deployment|hosted api)", low):
            emit("deployment_type", "cloud", line, origin, "deployment_cloud")

        budget, zero = _parse_budget(line.text)
        if budget is not None:
            emit("monthly_budget_usd", budget, line, RequirementOrigin.EXPLICIT, "budget_amount")
            if zero is not None:
                emit("zero_api_budget", zero, line, RequirementOrigin.EXPLICIT, "budget_zero")

        if re.search(r"(data (?:must|may|can)?\s*not\s+leave|no (?:external|third[- ]party) api|never (?:send|transmit) (?:user )?data|on-?prem(?:ise)? only|gdpr|hipaa|data stays local|privacy[- ]first)", low):
            emit("data_may_leave_local", False, line, RequirementOrigin.EXPLICIT, "privacy_local")
        elif re.search(r"(cloud api (?:is )?allowed|external api (?:is )?(?:allowed|acceptable)|data may leave)", low):
            emit("data_may_leave_local", True, line, RequirementOrigin.EXPLICIT, "privacy_external_allowed")

        hw = _parse_hardware(line.text)
        if hw:
            emit("hardware_limitations", hw, line, RequirementOrigin.EXPLICIT if skey == "hardware" else RequirementOrigin.INFERRED, "hardware_spec")

        vol = _parse_volume(line.text)
        if vol:
            emit("expected_request_volume", vol, line, RequirementOrigin.EXPLICIT, "request_volume")

        if re.search(r"(latency|response time|p95|p99|real[- ]time|\bms\b|speed over quality|quality over speed|throughput)", low):
            emit("latency_requirement", line.text[:200], line, RequirementOrigin.EXPLICIT if skey == "latency" else RequirementOrigin.INFERRED, "latency_signal")
            if "quality over speed" in low:
                emit("priority", "quality", line, RequirementOrigin.EXPLICIT, "priority_quality")
            elif "speed over quality" in low or "low latency" in low:
                emit("priority", "speed", line, RequirementOrigin.EXPLICIT, "priority_speed")

        if re.search(r"(open[- ]weight|open source|mit license|apache|permissive|commercial use|license)", low):
            emit("license_requirements", line.text[:200], line, origin, "license_signal")

    # Normalize: scalar fields take the first explicit value when available.
    req_dict: dict[str, Any] = {
        "objectives": None, "tech_stack": [], "features": [], "required_tasks": [],
        "input_modalities": [], "output_modalities": [], "programming_languages": [],
        "existing_integrations": [], "deployment_type": None, "monthly_budget_usd": None,
        "zero_api_budget": None, "data_may_leave_local": None, "hardware_limitations": None,
        "expected_request_volume": None, "latency_requirement": None, "priority": None,
        "supported_human_languages": [], "required_capabilities": [],
        "license_requirements": [], "provider_preferences": [],
    }
    for key, val in values.items():
        if isinstance(req_dict.get(key), list):
            req_dict[key] = val
        elif req_dict.get(key) is None:
            req_dict[key] = val

    warnings: list[str] = []
    if ai_patch:
        validated = ai_patch.get("fields", {})
        for key, val in validated.items():
            if key in req_dict and val is not None:
                req_dict[key] = val
                evidence.append(EvidenceItem(
                    field=key, value=val, origin=RequirementOrigin.AI_ASSISTED,
                    line=1, section="AI-assisted extraction", snippet=_snippet(str(val)), pattern="validated_ai_output",
                ))
        warnings.extend(ai_patch.get("warnings", []))

    requirements = Requirements.model_validate(req_dict)

    missing = [f for f in ESSENTIAL_FIELDS if _is_missing(requirements, f)]
    if requirements.expected_request_volume is None:
        missing.append("expected_request_volume")

    contradictions = _detect_contradictions(evidence, requirements)
    clarifications = _build_clarifications(missing, contradictions, requirements)
    return ExtractionResult(
        requirements=requirements,
        evidence=evidence,
        missing=missing,
        contradictions=contradictions,
        clarifications=clarifications,
        warnings=warnings,
    )


def _is_missing(req: Requirements, field: str) -> bool:
    value = getattr(req, field)
    if field == "monthly_budget_usd":
        return req.zero_api_budget is None and value is None
    if isinstance(value, (list, str)):
        return len(value) == 0
    return value is None


def _detect_contradictions(evidence: list[EvidenceItem], req: Requirements) -> list[str]:
    issues: list[str] = []
    by_field: dict[str, list[EvidenceItem]] = {}
    for item in evidence:
        if item.origin == RequirementOrigin.EXPLICIT:
            by_field.setdefault(item.field, []).append(item)
    for field, items in by_field.items():
        distinct = {str(i.value) for i in items}
        if len(distinct) > 1 and field in {"deployment_type", "data_may_leave_local", "monthly_budget_usd", "priority"}:
            issues.append(f"Conflicting explicit statements for {field} at lines {', '.join(str(i.line) for i in items)}: {', '.join(sorted(distinct))}")
    if req.deployment_type == "offline" and req.data_may_leave_local is True:
        issues.append("Offline deployment conflicts with allowing user data to leave the local environment.")
    if req.deployment_type == "cloud" and req.data_may_leave_local is False:
        issues.append("Cloud deployment conflicts with prohibiting user data from leaving the local environment.")
    if req.zero_api_budget is True and req.deployment_type == "cloud" and (req.monthly_budget_usd or 0) > 0:
        issues.append("Zero API budget conflicts with a positive monthly cloud budget.")
    return issues


QUESTION_BANK: dict[str, tuple[str, list[str], str]] = {
    "objectives": ("What is the primary objective of this project?", ["text", "list"], "No clear project objective was stated."),
    "required_tasks": ("Which AI tasks must the application perform (e.g. chat, embeddings, OCR, coding)?", ["large_language_models", "embeddings", "coding", "computer_vision"], "Required AI tasks are unknown."),
    "deployment_type": ("Does the application need to work offline, on local hardware, in the cloud, or hybrid?", ["offline", "local", "cloud", "hybrid"], "Deployment type determines hard compatibility constraints."),
    "monthly_budget_usd": ("What is the maximum monthly API budget (enter 0 for zero API budget)?", ["0", "10", "50", "200"], "Budget is required to enforce the cost hard constraint."),
    "data_may_leave_local": ("Is user data allowed to leave the local environment?", ["true", "false"], "Privacy requirements determine whether cloud offerings are allowed."),
    "hardware_limitations": ("What hardware is available (CPU only, RAM/VRAM, GPU)?", ["CPU only", "16 GB RAM", "8 GB VRAM", "24 GB VRAM"], "Hardware limits local model compatibility."),
    "latency_requirement": ("Is response speed or output quality more important, and is there a latency target?", ["speed", "quality", "under 2s p95"], "Latency requirements affect recommendation weighting."),
    "expected_request_volume": ("What is the expected monthly request volume?", ["1000", "10000", "100000"], "Usage volume is required for monthly cost estimation."),
    "supported_human_languages": ("Which human languages should the AI output support?", ["English", "French", "Arabic"], "Supported human languages were not specified."),
    "input_modalities": ("What input modalities must the model accept?", ["text", "image", "audio"], "Input modalities were not specified."),
    "output_modalities": ("What output modalities must the model produce?", ["text", "image", "audio"], "Output modalities were not specified."),
}


OPTIONAL_CLARIFICATION_FIELDS = (
    "supported_human_languages", "input_modalities", "output_modalities",
)


def _build_clarifications(missing: list[str], contradictions: list[str], req: Requirements) -> list[ClarificationQuestion]:
    questions: list[ClarificationQuestion] = []
    for field in missing:
        q, opts, reason = QUESTION_BANK.get(field, (f"Please specify {field}.", [], "Missing requirement."))
        questions.append(ClarificationQuestion(field=field, question=q, reason=reason, suggested_options=opts))
    for field in OPTIONAL_CLARIFICATION_FIELDS:
        if field not in missing and not getattr(req, field):
            q, opts, reason = QUESTION_BANK[field]
            questions.append(ClarificationQuestion(
                field=field, question=q, reason=reason, suggested_options=opts, severity="recommended",
            ))
    for issue in contradictions:
        questions.append(ClarificationQuestion(
            field="contradiction", question=f"Please resolve this conflict: {issue}",
            reason="Contradictory statements were found in the imported document.", severity="conflict",
        ))
    return questions
