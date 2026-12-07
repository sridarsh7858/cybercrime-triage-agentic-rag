"""One small entry point for every structured LLM call: chat_json().

The caller passes a Pydantic model. Its JSON schema is handed to Ollama's
`format=` option, which constrains generation to that schema (an enum field can
only produce one of its listed values). The reply is then validated with the
same Pydantic model, so a bad reply never reaches the rest of the pipeline.

If validation fails, the call is retried (temperature 0 is deterministic, so the
retry adds a short corrective note to the prompt). After the last retry it
raises LLMError and the caller decides the fallback.

C3 will add a Bedrock branch here; callers do not change.
"""

from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app import config

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """The LLM gave no valid answer after all retries (or could not be reached)."""


_client = None


def _ollama():
    global _client
    if _client is None:
        import ollama  # imported lazily so unit tests never need a server

        _client = ollama.Client(host=config.OLLAMA_HOST)
    return _client


def strict_schema(schema: type[BaseModel]) -> dict:
    """The model's JSON schema with EVERY field required.

    Pydantic leaves fields that have a default out of "required", and the
    constrained decoder then lets the LLM skip them, which a small model happily
    does. Requiring every key forces an explicit value (null / [] allowed).
    Note: the decoder only sees the schema as a grammar; the LLM does not read
    the field descriptions, so prompts must describe the fields themselves.
    """
    js = schema.model_json_schema()
    js["required"] = list(js.get("properties", {}))
    return js


def chat_json(system: str, user: str, schema: type[T], *, retries: int = 1,
              max_tokens: int = 256, model: str | None = None) -> T:
    """Ask the LLM for JSON matching `schema`; return the validated object."""
    if config.LLM_PROVIDER != "ollama":
        raise NotImplementedError(f"LLM_PROVIDER={config.LLM_PROVIDER!r} arrives with C3")

    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    json_schema = strict_schema(schema)
    last_err: Exception | None = None
    for _ in range(retries + 1):
        try:
            resp = _ollama().chat(
                model=model or config.OLLAMA_MODEL,
                messages=messages,
                format=json_schema,
                options={"temperature": 0, "num_ctx": config.OLLAMA_NUM_CTX,
                         "num_predict": max_tokens},
            )
            return schema.model_validate_json(resp.message.content)
        except ValidationError as e:
            last_err = e
            messages = messages[:2] + [{
                "role": "user",
                "content": "Your previous answer was not valid JSON for the required schema. "
                           "Answer again with valid JSON only.",
            }]
        except Exception as e:  # connection refused, model missing, timeout...
            raise LLMError(f"LLM call failed: {e}") from e
    raise LLMError(f"no valid answer after {retries + 1} tries: {last_err}")
