"""Cliente LLM agnóstico del proveedor. Implementado: DeepSeek (API compatible con OpenAI).

Documentación consultada (2026-11-27): https://api-docs.deepseek.com/ — POST /chat/completions, auth Bearer,
modelos `deepseek-flash` y `deepseek-v4-pro`, modo JSON (`response_format={"type":"json_object"}`, el prompt
debe mencionar "json" y conviene un ejemplo), modo de razonamiento (`thinking`/`reasoning_effort`; la
temperatura no aplica en ese modo), errores 429/500/503 reintentables y contenido vacío posible en modo JSON.

Credencial: variable `DEEPSEEK_API_KEY`. En entornos donde un proxy inyecta la credencial (sin variable),
se envía un marcador y el proxy lo reemplaza.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Protocol

import httpx


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    model: str

    def complete_json(self, system: str, user: str) -> dict: ...


@dataclass
class DeepSeekClient:
    model: str = "deepseek-v4-pro"
    reasoning_effort: str = "high"          # "none" desactiva el razonamiento
    max_tokens: int = 32000
    base_url: str = "https://api.deepseek.com"
    timeout: float = 600.0
    retries: int = 4
    usage: dict = field(default_factory=lambda: {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0})

    def _key(self) -> str:
        return os.getenv("DEEPSEEK_API_KEY") or "proxy-injected"

    def complete_json(self, system: str, user: str) -> dict:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "max_tokens": self.max_tokens,
            "stream": False,
        }
        if self.reasoning_effort == "none":
            body["thinking"] = {"type": "disabled"}
        else:
            body["thinking"] = {"type": "enabled"}
            body["reasoning_effort"] = self.reasoning_effort
        last = None
        for attempt in range(self.retries):
            try:
                r = httpx.post(f"{self.base_url}/chat/completions", json=body, timeout=self.timeout,
                               headers={"Authorization": f"Bearer {self._key()}"})
            except httpx.HTTPError as e:
                last = e
                time.sleep(2 ** attempt)
                continue
            if r.status_code in (429, 500, 503):
                last = LLMError(f"{r.status_code}: {r.text[:200]}")
                time.sleep(2 ** attempt * 2)
                continue
            if r.status_code != 200:
                raise LLMError(f"DeepSeek {r.status_code}: {r.text[:300]}")
            d = r.json()
            u = d.get("usage", {})
            self.usage["prompt_tokens"] += u.get("prompt_tokens", 0)
            self.usage["completion_tokens"] += u.get("completion_tokens", 0)
            self.usage["calls"] += 1
            ch = d["choices"][0]
            content = (ch["message"].get("content") or "").strip()
            if ch.get("finish_reason") == "length":
                last = LLMError("respuesta truncada (max_tokens)")
                continue
            if not content:          # modo JSON: contenido no-JSON se devuelve en blanco → reintentar
                last = LLMError("respuesta vacía")
                continue
            try:
                return json.loads(content)
            except json.JSONDecodeError as e:
                last = e
                continue
        raise LLMError(f"DeepSeek: sin respuesta válida tras {self.retries} intentos: {last}")


def make_client(cfg: dict) -> LLMClient:
    prov = cfg.get("provider", "deepseek")
    if prov == "deepseek":
        return DeepSeekClient(model=cfg.get("model", "deepseek-v4-pro"),
                              reasoning_effort=cfg.get("reasoning_effort", "high"))
    raise ValueError(f"Proveedor LLM no soportado: {prov}")
