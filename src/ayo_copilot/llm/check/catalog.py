"""OpenRouter's public models listing: tool support, the parameters the model accepts,
context length, prices and ZDR.

`GET /models` and `GET /models?zdr=true` (the models with a Zero Data Retention endpoint);
for one model, `GET /models/{id}/endpoints` (one entry per provider) and `GET /endpoints/zdr`
(the ZDR endpoints). All are public, so no key is sent. Prices are USD per token, as
strings; the models listing gives the model's listed (default) endpoint, and the endpoint
actually used may differ, so costs computed from them are approximate.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx2

from ayo_copilot.llm.check.runner import Pricing

CATALOG_TIMEOUT_SECONDS = 30.0


class CatalogError(Exception):
    """The models listing could not be read. The message holds no response body."""


@dataclass(frozen=True)
class ModelInfo:
    id: str
    tools: bool
    context_length: int | None
    prompt_price: float | None  # USD per token
    completion_price: float | None
    zdr: bool  # has at least one Zero Data Retention endpoint
    # "-" (no reasoning metadata), "optional", "default on" or "mandatory".
    reasoning: str
    # `supported_parameters` as listed; None when the listing gives none.
    parameters: frozenset[str] | None = None
    # Shown by `models --detail` only; None (or empty) when not listed.
    name: str | None = None
    modality: str | None = None  # e.g. "text+image->text"
    tokenizer: str | None = None
    knowledge_cutoff: str | None = None
    max_completion_tokens: int | None = None  # on the top provider
    moderated: bool | None = None
    cache_read_price: float | None = None  # USD per token
    cache_write_price: float | None = None
    default_parameters: tuple[tuple[str, str], ...] = ()
    description: str | None = None  # the first line only

    @property
    def pricing(self) -> Pricing | None:
        if self.prompt_price is None or self.completion_price is None:
            return None
        return Pricing(prompt=self.prompt_price, completion=self.completion_price)


@dataclass(frozen=True)
class EndpointInfo:
    """One provider serving a model."""

    provider: str
    tag: str
    quantization: str | None
    context_length: int | None
    max_completion_tokens: int | None
    prompt_price: float | None  # USD per token
    completion_price: float | None
    zdr: bool
    # `supported_parameters` as listed; None when the listing gives none.
    parameters: frozenset[str] | None
    uptime_1d: float | None  # percent

    @property
    def tools(self) -> bool:
        return self.parameters is not None and "tools" in self.parameters


def fetch_catalog(client: httpx2.Client) -> dict[str, ModelInfo]:
    """Every listed model by id. `client` has the OpenRouter base URL."""
    zdr_ids = {model["id"] for model in _get_models(client, zdr=True)}
    return {
        model["id"]: _model_info(model, zdr=model["id"] in zdr_ids)
        for model in _get_models(client, zdr=False)
    }


def fetch_endpoints(client: httpx2.Client, model_id: str) -> list[EndpointInfo] | None:
    """The model's endpoints, one per provider; None when OpenRouter does not know the
    model (HTTP 404). `client` has the OpenRouter base URL."""
    path = f"/models/{quote(model_id, safe='/:')}/endpoints"
    data = _get_data(client, path, None, allow_missing=True)
    if data is None:
        return None
    raw = data.get("endpoints") if isinstance(data, Mapping) else None
    if not isinstance(raw, list):
        raise CatalogError("OpenRouter endpoints listing is malformed")
    zdr_data = _get_data(client, "/endpoints/zdr", None)
    if not isinstance(zdr_data, list):
        raise CatalogError("OpenRouter ZDR endpoints listing is malformed")
    zdr_tags = {
        e.get("tag") for e in zdr_data if isinstance(e, Mapping) and e.get("model_id") == model_id
    }
    return [
        _endpoint_info(e, zdr=e.get("tag") in zdr_tags)
        for e in raw
        if isinstance(e, Mapping) and isinstance(e.get("provider_name"), str)
    ]


def catalog_client(base_url: str) -> httpx2.Client:
    return httpx2.Client(base_url=base_url, timeout=CATALOG_TIMEOUT_SECONDS)


def _get_models(client: httpx2.Client, *, zdr: bool) -> list[dict[str, Any]]:
    data = _get_data(client, "/models", {"zdr": "true"} if zdr else None)
    if not isinstance(data, list):
        raise CatalogError("OpenRouter models listing is malformed")
    return [m for m in data if isinstance(m, dict) and isinstance(m.get("id"), str)]


def _get_data(
    client: httpx2.Client,
    path: str,
    params: dict[str, str] | None,
    *,
    allow_missing: bool = False,
) -> Any:
    """The `data` member of a listing; None for a 404 when `allow_missing`."""
    try:
        response = client.get(path, params=params)
    except httpx2.TransportError as exc:
        name = type(exc).__name__
        raise CatalogError(f"OpenRouter models listing unreachable ({name})") from None
    if allow_missing and response.status_code == 404:
        return None
    if response.status_code != 200:
        raise CatalogError(f"OpenRouter models listing returned HTTP {response.status_code}")
    try:
        return response.json()["data"]
    except (ValueError, KeyError, TypeError):
        raise CatalogError("OpenRouter models listing is malformed") from None


def _price(pricing: object, key: str) -> float | None:
    value = pricing.get(key) if isinstance(pricing, Mapping) else None
    try:
        price = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return price if price >= 0 else None


def _reasoning(raw: object) -> str:
    if not isinstance(raw, Mapping):
        return "-"
    if raw.get("mandatory") is True:
        return "mandatory"
    if raw.get("default_enabled") is True:
        return "default on"
    return "optional"


def _model_info(model: Mapping[str, Any], *, zdr: bool) -> ModelInfo:
    parameters = model.get("supported_parameters")
    pricing = model.get("pricing")
    architecture = _mapping(model.get("architecture"))
    top = _mapping(model.get("top_provider"))
    defaults = _mapping(model.get("default_parameters"))
    return ModelInfo(
        id=model["id"],
        tools=isinstance(parameters, list) and "tools" in parameters,
        context_length=_int(model.get("context_length")),
        prompt_price=_price(pricing, "prompt"),
        completion_price=_price(pricing, "completion"),
        zdr=zdr,
        reasoning=_reasoning(model.get("reasoning")),
        parameters=_names(parameters),
        name=_str(model.get("name")),
        modality=_str(architecture.get("modality")),
        tokenizer=_str(architecture.get("tokenizer")),
        knowledge_cutoff=_str(model.get("knowledge_cutoff")),
        max_completion_tokens=_int(top.get("max_completion_tokens")),
        moderated=top.get("is_moderated") if isinstance(top.get("is_moderated"), bool) else None,
        cache_read_price=_price(pricing, "input_cache_read"),
        cache_write_price=_price(pricing, "input_cache_write"),
        default_parameters=tuple(
            (str(key), str(value))
            for key, value in sorted(defaults.items())
            if value is not None and not isinstance(value, Mapping | list)
        ),
        description=_first_line(model.get("description")),
    )


def _endpoint_info(endpoint: Mapping[str, Any], *, zdr: bool) -> EndpointInfo:
    pricing = endpoint.get("pricing")
    uptime = endpoint.get("uptime_last_1d")
    return EndpointInfo(
        provider=endpoint["provider_name"],
        tag=_str(endpoint.get("tag")) or "-",
        quantization=_str(endpoint.get("quantization")),
        context_length=_int(endpoint.get("context_length")),
        max_completion_tokens=_int(endpoint.get("max_completion_tokens")),
        prompt_price=_price(pricing, "prompt"),
        completion_price=_price(pricing, "completion"),
        zdr=zdr,
        parameters=_names(endpoint.get("supported_parameters")),
        uptime_1d=float(uptime) if type(uptime) in (int, float) else None,
    )


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _int(value: object) -> int | None:
    return value if type(value) is int else None


def _str(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _names(value: object) -> frozenset[str] | None:
    if not isinstance(value, list):
        return None
    return frozenset(p for p in value if isinstance(p, str))


def _first_line(value: object) -> str | None:
    text = _str(value)
    return text.strip().splitlines()[0].strip() if text else None
