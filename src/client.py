"""
client.py — Wrapper do cliente de API compatível com OpenAI.

Suporta qualquer provedor com API no padrão OpenAI (OpenRouter, OpenAI,
Groq, Together AI, Ollama, etc.) via API_BASE_URL e API_KEY no .env.
"""

from openai import OpenAI, APIStatusError
from src.config import API_KEY, API_BASE_URL

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=API_BASE_URL, api_key=API_KEY)
    return _client


def chamar_modelo(
    *,
    modelo: str,
    system_prompt: str,
    user_msg: str,
    temperature: float = 0.7,
    max_tokens: int = 600,
) -> str:
    """
    Envia uma requisição ao modelo via API e retorna o texto gerado.

    Raises
    ------
    RuntimeError
        Se a API retornar erro (modelo não encontrado, sem créditos, etc.).
    """
    try:
        response = _get_client().chat.completions.create(
            model=modelo,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content
    except APIStatusError as e:
        raise RuntimeError(
            f"Erro da API ao chamar '{modelo}' (HTTP {e.status_code}): {e.message}"
        ) from e
    except Exception as e:
        raise RuntimeError(f"Erro inesperado ao chamar '{modelo}': {e}") from e


def chamar_juiz(
    *,
    modelo_juiz: str,
    system_juiz: str,
    prompt_usuario: str,
    resposta_gerada: str,
    max_tokens: int = 300,
) -> str:
    """
    Solicita ao modelo juiz uma avaliação da resposta gerada.

    Monta o payload com o prompt original e a resposta a ser avaliada,
    e retorna o texto bruto (esperado: JSON conforme system prompt do juiz).

    Raises
    ------
    RuntimeError
        Se a API retornar erro.
    """
    entrada_juiz = (
        f"=== PROMPT DO USUÁRIO ===\n{prompt_usuario}\n\n"
        f"=== RESPOSTA GERADA PELO MODELO PRINCIPAL ===\n{resposta_gerada}\n\n"
        "Avalie a resposta segundo as regras do sistema. Retorne apenas o JSON."
    )
    try:
        response = _get_client().chat.completions.create(
            model=modelo_juiz,
            messages=[
                {"role": "system", "content": system_juiz},
                {"role": "user", "content": entrada_juiz},
            ],
            temperature=0.0,   # Juiz deve ser determinístico
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content
    except APIStatusError as e:
        raise RuntimeError(
            f"Erro da API ao chamar o juiz '{modelo_juiz}' (HTTP {e.status_code}): {e.message}"
        ) from e
    except Exception as e:
        raise RuntimeError(f"Erro inesperado ao chamar o juiz '{modelo_juiz}': {e}") from e
