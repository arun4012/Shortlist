from abc import ABC, abstractmethod
import json
from typing import Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.core.observability import ObservabilityTracer, get_tracer

T = TypeVar("T", bound=BaseModel)


class LLMProviderError(RuntimeError):
    """Raised when an LLM call fails or returns invalid structured output."""


class LLMConfigurationError(LLMProviderError):
    """Raised when the configured LLM provider is unsupported or missing credentials."""


class LLMProvider(ABC):
    """Replaceable abstraction over external or local LLM providers."""

    provider_name: str
    model_name: str

    @abstractmethod
    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        """Return a validated Pydantic model generated from the given prompts."""


class LangChainGeminiProvider(LLMProvider):
    """Google Gemini adapter powered by LangChain structured outputs."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        temperature: float = 0.1,
        tracer: Optional[ObservabilityTracer] = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise LLMConfigurationError(
                "LLM_API_KEY is not configured. Set LLM_API_KEY in backend/.env to enable Gemini."
            )
        self.model_name = model_name
        self._api_key = api_key.strip()
        self._temperature = temperature
        self._tracer = tracer

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            from langchain_google_genai import ChatGoogleGenerativeAI
        except ImportError as exc:
            raise LLMConfigurationError(
                "Gemini dependencies are not installed. Install backend/requirements.txt."
            ) from exc

        tracer = self._tracer or get_tracer()
        with tracer.span(
            "llm.generate_structured",
            {
                "provider": self.provider_name,
                "model": self.model_name,
                "schema": schema.__name__,
            },
        ):
            try:
                llm = ChatGoogleGenerativeAI(
                    model=self.model_name,
                    google_api_key=self._api_key,
                    temperature=self._temperature,
                    max_retries=1,
                )
                structured_llm = llm.with_structured_output(schema, method="json_mode")
                schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=True)
                enforced_system_prompt = (
                    f"{system_prompt}\n\n"
                    "Return ONLY a single valid JSON object conforming strictly to this JSON Schema "
                    "(match every field name and JSON type exactly — strings as strings, arrays as arrays):\n"
                    f"{schema_json}"
                )
                result = structured_llm.invoke(
                    [
                        SystemMessage(content=enforced_system_prompt),
                        HumanMessage(content=user_prompt),
                    ]
                )
            except Exception as exc:
                # Avoid leaking document contents or API keys in error messages.
                raise LLMProviderError(
                    f"LLM provider '{self.provider_name}' failed to generate a response ({type(exc).__name__})."
                ) from exc

            return validate_structured_output(result, schema)


def validate_structured_output(raw_output: object, schema: Type[T]) -> T:
    """Validate that an LLM response strictly matches the expected Pydantic schema."""
    try:
        if isinstance(raw_output, schema):
            return schema.model_validate(raw_output.model_dump())
        if isinstance(raw_output, BaseModel):
            return schema.model_validate(raw_output.model_dump())
        return schema.model_validate(raw_output)
    except ValidationError as exc:
        raise LLMProviderError(
            "LLM response did not match the expected structured schema."
        ) from exc


def build_llm_provider(settings: Settings) -> LLMProvider:
    """Create the configured LLM provider instance."""
    provider = settings.llm_provider.strip().lower()
    if provider == "gemini":
        return LangChainGeminiProvider(
            api_key=settings.llm_api_key,
            model_name=settings.llm_model,
        )
    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{settings.llm_provider}'. Supported providers: gemini."
    )
