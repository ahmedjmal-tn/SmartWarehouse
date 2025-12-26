import logging
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx


logger = logging.getLogger(__name__)


class OllamaClient:
    def __init__(
        self,
        host: Optional[str] = None,
        default_model: Optional[str] = None,
        temperature: Optional[float] = None,
        timeout_s: float = 30.0,
        retries: int = 1,
    ) -> None:
        self.host = (host or os.getenv("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        self.default_model = default_model or os.getenv("LLM_CHAT_MODEL", "llama3")
        self.temperature = float(temperature or os.getenv("LLM_TEMPERATURE", "0.2"))
        self.timeout_s = timeout_s
        self.retries = retries
        self._client = httpx.Client(timeout=self.timeout_s)

    def close(self) -> None:
        self._client.close()

    def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.host}{path}"
        last_error: Optional[Exception] = None
        for attempt in range(self.retries + 1):
            try:
                response = self._client.post(url, json=payload)
                response.raise_for_status()
                return response.json()
            except Exception as exc:  # pragma: no cover - network error handling
                last_error = exc
                logger.warning("Ollama request failed (attempt %s): %s", attempt + 1, exc)
                if attempt < self.retries:
                    time.sleep(0.5 * (attempt + 1))
        raise last_error or RuntimeError("Ollama request failed")

    def _messages_to_prompt(self, messages: List[Dict[str, str]]) -> str:
        lines: List[str] = []
        for msg in messages:
            role = msg.get("role", "user").upper()
            content = msg.get("content", "")
            lines.append(f"{role}: {content}")
        lines.append("ASSISTANT:")
        return "\n".join(lines)

    def chat(self, messages: List[Dict[str, str]], model: Optional[str] = None) -> Dict[str, Any]:
        payload = {
            "model": model or self.default_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        try:
            return self._post("/api/chat", payload)
        except Exception as exc:
            logger.warning("Ollama /api/chat failed, falling back to /api/generate: %s", exc)
            prompt = self._messages_to_prompt(messages)
            gen = self.generate(prompt, model=model)
            return {"message": {"content": gen.get("response", "")}, "raw": gen}

    def generate(self, prompt: str, model: Optional[str] = None) -> Dict[str, Any]:
        payload = {
            "model": model or self.default_model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        return self._post("/api/generate", payload)

    def ping(self) -> Tuple[bool, List[str]]:
        try:
            response = self._client.get(f"{self.host}/api/tags")
            response.raise_for_status()
            data = response.json()
            models = [m.get("name") for m in data.get("models", []) if m.get("name")]
            return True, models
        except Exception as exc:  # pragma: no cover - network error handling
            logger.warning("Ollama ping failed: %s", exc)
            return False, []
