"""Thin client for the local Ollama server (standard library only, so no pip install is needed)."""
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import config


class LLMError(Exception):
    """The model server could not be reached or answered badly."""


@dataclass
class LLMReply:
    content: str
    tool_calls: list          # [{"name": str, "arguments": dict}]
    prompt_tokens: int
    completion_tokens: int
    seconds: float


class OllamaLLM:
    def __init__(self, model: str = None, url: str = None):
        self.model = model or config.MODEL
        self.url = (url or config.OLLAMA_URL).rstrip("/")

    def ping(self) -> None:
        """Raise LLMError with a helpful message if Ollama is down or the model is not pulled."""
        try:
            with urllib.request.urlopen(self.url + "/api/tags", timeout=5) as r:
                names = [m.get("name", "") for m in json.load(r).get("models", [])]
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise LLMError(f"Ollama is not reachable at {self.url} ({e}). Start it with: ollama serve")
        if not any(n == self.model or n.split(":")[0] == self.model for n in names):
            raise LLMError(f"Model '{self.model}' is not installed. Run: ollama pull {self.model}")

    def chat(self, messages: list, tools: list) -> LLMReply:
        body = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "stream": False,
            "options": {
                "temperature": config.TEMPERATURE,
                "seed": config.SEED,
                "num_ctx": config.NUM_CTX,
                "num_predict": config.NUM_PREDICT,
            },
        }
        req = urllib.request.Request(
            self.url + "/api/chat",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.load(r)
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
            raise LLMError(f"model call failed: {e}")
        seconds = time.perf_counter() - start

        msg = data.get("message") or {}
        calls = []
        for c in msg.get("tool_calls") or []:
            fn = c.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            calls.append({"name": fn.get("name", ""), "arguments": args if isinstance(args, dict) else {}})
        return LLMReply(
            content=msg.get("content") or "",
            tool_calls=calls,
            prompt_tokens=int(data.get("prompt_eval_count") or 0),
            completion_tokens=int(data.get("eval_count") or 0),
            seconds=seconds,
        )
