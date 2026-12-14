"""LLM provider interface.

Default brain is deterministic (see agent.py) so the full call flow is
testable headlessly with zero credentials. When BRAIN=llm and a key is
available, off-script caller utterances are answered by an
OpenAI-compatible endpoint (jerouter chain by default), with automatic
fallback to the deterministic reply on any error. Keys are read from the
environment or a protected key file and are never printed or logged.
"""
import json
import os
import urllib.request

DEFAULT_BASE_URL = "https://je.jerouter.web.id/v1"
DEFAULT_MODELS = ["subq-savant-unrestricted", "sensenova-flash-unrestricted", "auto"]


def _load_key():
    key = os.environ.get("JEROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if key:
        return key.strip()
    path = os.environ.get(
        "JEROUTER_KEY_FILE", os.path.expanduser("~/.dialectica/jerouter-key")
    )
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip() or None
    except OSError:
        return None


class JerouterProvider:
    """OpenAI-compatible chat provider with a model fallback chain."""

    def __init__(self, base_url=None, models=None, timeout=20):
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL)).rstrip("/")
        env_models = os.environ.get("LLM_MODELS")
        self.models = models or (env_models.split(",") if env_models else DEFAULT_MODELS)
        self.timeout = timeout
        self._key = _load_key()

    @property
    def available(self):
        return bool(self._key)

    def complete(self, system, user):
        """Return reply text, or None if unavailable / all models fail."""
        if not self._key:
            return None
        for model in self.models:
            try:
                body = json.dumps({
                    "model": model.strip(),
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.4,
                    "max_tokens": 160,
                }).encode()
                req = urllib.request.Request(
                    self.base_url + "/chat/completions",
                    data=body,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + self._key,
                    },
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode())
                text = data["choices"][0]["message"]["content"].strip()
                if text:
                    return text
            except Exception:
                continue  # try next model in chain; caller falls back
        return None


def get_provider():
    """Provider only when explicitly enabled; deterministic otherwise."""
    if os.environ.get("BRAIN", "deterministic").lower() == "llm":
        provider = JerouterProvider()
        return provider if provider.available else None
    return None
