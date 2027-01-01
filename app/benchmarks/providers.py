"""Isolated adapters for local, configured external and deterministic mock models."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import quote, urljoin

import httpx

from app.core.config import Settings


@dataclass(frozen=True)
class GenerationRequest:
    provider: str
    model: str
    prompt: str
    input_value: Any
    parameters: dict[str, Any]
    timeout_seconds: float
    model_version: str | None = None


@dataclass(frozen=True)
class GenerationResponse:
    provider: str
    model: str
    model_version: str | None
    text: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: float
    region: str | None = None
    hardware: str | None = None


class ProviderFailure(Exception):
    """Safe provider error. Never stores or formats response bodies or credentials."""
    def __init__(self, code: str, *, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


class ProviderAdapter(Protocol):
    provider_name: str

    def generate(self, request: GenerationRequest) -> GenerationResponse: ...


def _safe_json(response: httpx.Response) -> dict[str, Any]:
    try:
        value = response.json()
        return value if isinstance(value, dict) else {}
    except (ValueError, json.JSONDecodeError):
        return {}


def _raise_http(response: httpx.Response) -> None:
    if response.is_success:
        return
    if response.status_code == 429:
        raise ProviderFailure("rate_limited", retryable=True)
    if response.status_code in {408, 504}:
        # Do not retry unknown timeouts: a paid request may already have completed upstream.
        raise ProviderFailure("provider_timeout", retryable=False)
    if response.status_code >= 500:
        raise ProviderFailure("provider_unavailable", retryable=True)
    if response.status_code in {401, 403}:
        raise ProviderFailure("provider_auth_failed")
    raise ProviderFailure("provider_request_rejected")


class _HttpAdapter:
    provider_name = ""

    def __init__(self, client: httpx.Client | None = None):
        self.client = client or httpx.Client(trust_env=False)

    def _post(self, url: str, request: GenerationRequest, *, headers=None, body=None) -> tuple[dict[str, Any], float]:
        start = time.perf_counter()
        try:
            response = self.client.post(
                url, headers=headers, json=body, timeout=request.timeout_seconds
            )
        except httpx.TimeoutException as exc:
            raise ProviderFailure("provider_timeout", retryable=False) from exc
        except httpx.RequestError as exc:
            raise ProviderFailure("provider_connection_failed", retryable=True) from exc
        elapsed = (time.perf_counter() - start) * 1000
        _raise_http(response)
        return _safe_json(response), elapsed


class OllamaAdapter(_HttpAdapter):
    provider_name = "ollama"

    def __init__(self, base_url: str, client: httpx.Client | None = None):
        super().__init__(client)
        self.base_url = base_url.rstrip("/") + "/"

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        options = {
            "temperature": request.parameters.get("temperature", 0),
            "top_p": request.parameters.get("top_p", 1),
            "num_predict": request.parameters.get("max_output_tokens", 512),
        }
        if request.parameters.get("seed") is not None:
            options["seed"] = request.parameters["seed"]
        data, latency = self._post(
            urljoin(self.base_url, "api/generate"), request,
            body={"model": request.model, "prompt": request.prompt, "stream": False, "options": options},
        )
        return GenerationResponse(
            provider=self.provider_name, model=request.model,
            model_version=data.get("model") or request.model, text=str(data.get("response", "")),
            input_tokens=data.get("prompt_eval_count"), output_tokens=data.get("eval_count"),
            latency_ms=latency,
        )


class GeminiAdapter(_HttpAdapter):
    provider_name = "gemini"

    def __init__(self, api_key: str | None, client: httpx.Client | None = None):
        super().__init__(client)
        self.api_key = api_key

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        if not self.api_key:
            raise ProviderFailure("provider_not_configured")
        model_path = quote(request.model, safe="-_.")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_path}:generateContent"
        generation_config = {
            "temperature": request.parameters.get("temperature", 0),
            "topP": request.parameters.get("top_p", 1),
            "maxOutputTokens": request.parameters.get("max_output_tokens", 512),
        }
        data, latency = self._post(
            url, request, headers={"x-goog-api-key": self.api_key},
            body={"contents": [{"parts": [{"text": request.prompt}]}], "generationConfig": generation_config},
        )
        candidates = data.get("candidates") or []
        text = ""
        if candidates and isinstance(candidates[0], dict):
            content = candidates[0].get("content") or {}
            parts = content.get("parts") or []
            text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
        usage = data.get("usageMetadata") or {}
        return GenerationResponse(
            provider=self.provider_name, model=request.model,
            model_version=request.model_version, text=text,
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"), latency_ms=latency,
        )


class OpenAICompatibleAdapter(_HttpAdapter):
    provider_name = "openai_compatible"

    def __init__(self, base_url: str | None, api_key: str | None, client: httpx.Client | None = None):
        super().__init__(client)
        self.base_url = (base_url or "").rstrip("/") + "/"
        self.api_key = api_key

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        if not self.base_url.strip("/"):
            raise ProviderFailure("provider_not_configured")
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = {
            "model": request.model,
            "messages": [{"role": "user", "content": request.prompt}],
            "temperature": request.parameters.get("temperature", 0),
            "top_p": request.parameters.get("top_p", 1),
            "max_tokens": request.parameters.get("max_output_tokens", 512),
        }
        if request.parameters.get("seed") is not None:
            body["seed"] = request.parameters["seed"]
        data, latency = self._post(urljoin(self.base_url, "chat/completions"), request, headers=headers, body=body)
        choices = data.get("choices") or []
        text = ""
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            text = str(message.get("content", ""))
        usage = data.get("usage") or {}
        returned_model = data.get("model")
        return GenerationResponse(
            provider=self.provider_name, model=request.model,
            model_version=str(returned_model) if returned_model else request.model_version,
            text=text, input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"), latency_ms=latency,
        )


class DeterministicMockAdapter:
    provider_name = "mock"

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        started = time.perf_counter()
        by_input = request.parameters.get("mock_response_by_input") or {}
        key = json.dumps(request.input_value, sort_keys=True, ensure_ascii=False, default=str)
        if key in by_input:
            output = str(by_input[key])
        elif request.parameters.get("mock_response") is not None:
            output = str(request.parameters["mock_response"])
        else:
            output = str(request.input_value)
        failure = request.parameters.get("mock_failure")
        if failure:
            code = str(failure)
            raise ProviderFailure(code, retryable=code == "rate_limited")
        return GenerationResponse(
            provider=self.provider_name, model=request.model,
            model_version=request.model_version or "deterministic-mock-v1",
            text=output,
            input_tokens=len(request.prompt.split()),
            output_tokens=len(output.split()),
            latency_ms=max(0.001, (time.perf_counter() - started) * 1000),
        )


def adapters_from_settings(settings: Settings) -> dict[str, ProviderAdapter]:
    return {
        "mock": DeterministicMockAdapter(),
        "ollama": OllamaAdapter(settings.ollama_base_url),
        "gemini": GeminiAdapter(settings.gemini_api_key),
        "openai_compatible": OpenAICompatibleAdapter(
            settings.openai_compatible_base_url, settings.openai_api_key
        ),
    }
