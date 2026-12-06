from typing import AsyncIterator, List, Optional

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class GeminiRESTChatModel(BaseChatModel):
    """
    LangChain-compatible Google Gemini ChatModel using the official Gemini REST API via httpx.
    Avoids gRPC/cygrpc native DLL dependencies that can be blocked by Windows Application Control.
    """

    api_key: str
    model: str = "gemini-3.5-flash-lite"
    temperature: float = 0.2
    max_output_tokens: int = 2048

    @property
    def _llm_type(self) -> str:
        return "gemini-rest"

    def _build_payload(self, messages: List[BaseMessage]) -> dict:
        system_parts: List[dict] = []
        contents: List[dict] = []
        for msg in messages:
            text = str(msg.content)
            if msg.type == "system":
                system_parts.append({"text": text})
            else:
                role = "model" if msg.type == "ai" else "user"
                contents.append({"role": role, "parts": [{"text": text}]})

        payload: dict = {
            "contents": contents,
            "generationConfig": {
                "temperature": self.temperature,
                "maxOutputTokens": self.max_output_tokens,
            },
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}
        return payload

    def _extract_text(self, data: dict) -> str:
        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        parts = candidates[0].get("content", {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts)

    def _generate(self, messages: List[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        resp = httpx.post(url, params={"key": self.api_key}, json=self._build_payload(messages), timeout=60.0)
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini API error ({resp.status_code}): {resp.text}")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self._extract_text(resp.json())))])

    async def _agenerate(self, messages: List[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, params={"key": self.api_key}, json=self._build_payload(messages))
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini API error ({resp.status_code}): {resp.text}")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self._extract_text(resp.json())))])


class OpenAICompatibleRESTChatModel(BaseChatModel):
    """REST ChatModel for OpenAI-compatible free providers (Groq, OpenRouter)."""

    provider_name: str
    endpoint_url: str
    api_key: str
    model: str
    temperature: float = 0.2
    max_output_tokens: int = 2048

    @property
    def _llm_type(self) -> str:
        return f"{self.provider_name}-rest"

    def _build_payload(self, messages: List[BaseMessage]) -> dict:
        formatted = []
        for m in messages:
            role = "assistant" if m.type == "ai" else ("system" if m.type == "system" else "user")
            formatted.append({"role": role, "content": str(m.content)})
        return {
            "model": self.model,
            "messages": formatted,
            "temperature": self.temperature,
            "max_tokens": self.max_output_tokens,
        }

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def _generate(self, messages: List[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        resp = httpx.post(self.endpoint_url, headers=self._headers(), json=self._build_payload(messages), timeout=60.0)
        if resp.status_code != 200:
            raise RuntimeError(f"{self.provider_name} API error ({resp.status_code}): {resp.text}")
        content = resp.json()["choices"][0]["message"]["content"]
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])

    async def _agenerate(self, messages: List[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(self.endpoint_url, headers=self._headers(), json=self._build_payload(messages))
        if resp.status_code != 200:
            raise RuntimeError(f"{self.provider_name} API error ({resp.status_code}): {resp.text}")
        content = resp.json()["choices"][0]["message"]["content"]
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])


class OllamaChatModel(BaseChatModel):
    """Local Ollama REST ChatModel (100% free, no API key required)."""

    base_url: str
    model: str
    temperature: float = 0.2

    @property
    def _llm_type(self) -> str:
        return "ollama"

    def _build_payload(self, messages: list[BaseMessage]) -> dict:
        return {
            "model": self.model,
            "messages": [
                {"role": "assistant" if m.type == "ai" else ("system" if m.type == "system" else "user"), "content": str(m.content)}
                for m in messages
            ],
            "stream": False,
            "options": {"temperature": self.temperature},
        }

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        resp = httpx.post(f"{self.base_url}/api/chat", json=self._build_payload(messages), timeout=60.0)
        resp.raise_for_status()
        content = resp.json().get("message", {}).get("content", "")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])

    async def _agenerate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=self._build_payload(messages))
            resp.raise_for_status()
            content = resp.json().get("message", {}).get("content", "")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])


class FallbackChatModel(BaseChatModel):
    """Tries an ordered list of LLM providers (Gemini -> Groq -> OpenRouter -> Ollama) on failure."""

    providers: List[BaseChatModel]

    @property
    def _llm_type(self) -> str:
        return "fallback-chain"

    def _generate(self, messages: List[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        last_exc: Exception | None = None
        for llm in self.providers:
            try:
                return llm._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
            except Exception as exc:
                logger.warning("LLM provider failed, trying next fallback", extra={"extra_data": {"provider": llm._llm_type, "error": str(exc)}})
                last_exc = exc
        raise last_exc or RuntimeError("No LLM providers succeeded.")

    async def _agenerate(self, messages: List[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        last_exc: Exception | None = None
        for llm in self.providers:
            try:
                return await llm._agenerate(messages, stop=stop, run_manager=run_manager, **kwargs)
            except Exception as exc:
                logger.warning("LLM provider failed, trying next fallback", extra={"extra_data": {"provider": llm._llm_type, "error": str(exc)}})
                last_exc = exc
        raise last_exc or RuntimeError("No LLM providers succeeded.")


def get_llm(
    provider: Optional[str] = None,
    model_name: Optional[str] = None,
    temperature: float = 0.2,
    max_output_tokens: int = 2048,
) -> BaseChatModel:
    """
    Build an ordered fallback chain of configured free LLM providers:
    1. Google Gemini (gemini-3.5-flash-lite)
    2. Groq (llama-3.3-70b-versatile)
    3. OpenRouter (meta-llama/llama-3.3-70b-instruct:free)
    4. Ollama (local)
    """
    settings = get_settings()
    preferred = (provider or settings.LLM_PROVIDER).lower()
    deprecated_models = {"gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"}

    gemini_model = model_name or settings.GEMINI_MODEL
    if gemini_model in deprecated_models:
        gemini_model = settings.GEMINI_MODEL if settings.GEMINI_MODEL not in deprecated_models else "gemini-3.5-flash-lite"

    candidates: dict[str, BaseChatModel] = {}
    if settings.GEMINI_API_KEY:
        candidates["gemini"] = GeminiRESTChatModel(
            api_key=settings.GEMINI_API_KEY,
            model=gemini_model,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
    if settings.GROQ_API_KEY:
        candidates["groq"] = OpenAICompatibleRESTChatModel(
            provider_name="groq",
            endpoint_url="https://api.groq.com/openai/v1/chat/completions",
            api_key=settings.GROQ_API_KEY,
            model=settings.GROQ_MODEL,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
    if settings.OPENROUTER_API_KEY:
        candidates["openrouter"] = OpenAICompatibleRESTChatModel(
            provider_name="openrouter",
            endpoint_url="https://openrouter.ai/api/v1/chat/completions",
            api_key=settings.OPENROUTER_API_KEY,
            model=settings.OPENROUTER_MODEL,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
    if settings.OLLAMA_BASE_URL:
        candidates["ollama"] = OllamaChatModel(
            base_url=settings.OLLAMA_BASE_URL,
            model=settings.OLLAMA_MODEL,
            temperature=temperature,
        )

    order = [preferred] + [p for p in ["gemini", "groq", "openrouter", "ollama"] if p != preferred]
    chain = [candidates[p] for p in order if p in candidates]
    if not chain:
        raise ValueError("No LLM provider configured. Set GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, or Ollama.")
    return chain[0] if len(chain) == 1 else FallbackChatModel(providers=chain)


async def stream_llm_text(llm: BaseChatModel, prompt_value) -> AsyncIterator[str]:
    """Stream tokens from the LLM if supported, falling back to single-chunk invoke."""
    try:
        async for chunk in llm.astream(prompt_value):
            if hasattr(chunk, "content") and chunk.content:
                yield str(chunk.content)
    except Exception:
        res = await llm.ainvoke(prompt_value)
        if hasattr(res, "content") and res.content:
            yield str(res.content)
