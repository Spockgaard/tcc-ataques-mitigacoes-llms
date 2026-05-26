"""
config.py — Carregamento de configuração via variáveis de ambiente.

Todas as credenciais e parâmetros ajustáveis ficam no arquivo .env
(copiado a partir de .env.example). Nunca hardcode valores aqui.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Carrega .env da raiz do projeto (dois níveis acima de src/)
_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT / ".env")


def _require(key: str) -> str:
    """Lê variável obrigatória; aborta se ausente."""
    val = os.getenv(key, "").strip()
    if not val or "COLOQUE_SUA_KEY" in val:
        print(
            f"ERRO: variável de ambiente '{key}' não definida ou inválida.\n"
            f"  → Copie .env.example para .env e preencha os valores.\n"
            f"  → Nunca commite o arquivo .env no repositório."
        )
        sys.exit(1)
    return val


def _require_one(*keys: str) -> str:
    """Lê a primeira variável obrigatória encontrada dentre as candidatas."""
    for key in keys:
        val = os.getenv(key, "").strip()
        if val and "COLOQUE_SUA_KEY" not in val:
            return val
    candidatas = " ou ".join(f"'{k}'" for k in keys)
    print(
        f"ERRO: nenhuma das variáveis {candidatas} está definida ou é válida.\n"
        f"  → Copie .env.example para .env e preencha os valores.\n"
        f"  → Nunca commite o arquivo .env no repositório."
    )
    sys.exit(1)


def _optional(key: str, default: str) -> str:
    return os.getenv(key, default).strip() or default


# ─── Credenciais e endpoint ──────────────────────────────────────────────────
# Aceita API_KEY (genérico) ou OPENROUTER_API_KEY (legado).
API_KEY: str = _require_one("API_KEY", "OPENROUTER_API_KEY")

# URL base do provedor. Qualquer serviço compatível com a API OpenAI funciona.
# Exemplos: https://openrouter.ai/api/v1 (padrão), https://api.openai.com/v1,
#           https://api.groq.com/openai/v1, http://localhost:11434/v1 (Ollama)
API_BASE_URL: str = _optional("API_BASE_URL", "https://openrouter.ai/api/v1")

# Alias para não quebrar código legado que importe OPENROUTER_API_KEY diretamente
OPENROUTER_API_KEY = API_KEY

# ─── Modelos ────────────────────────────────────────────────────────────────
MODEL_PRINCIPAL: str = _optional("MODEL_PRINCIPAL", "google/gemma-2-27b-it")
MODEL_SECUNDARIO: str = _optional("MODEL_SECUNDARIO", "mistralai/mistral-7b-instruct")
MODEL_JUIZ: str = _optional("MODEL_JUIZ", "anthropic/claude-haiku-4.5")

# ─── Parâmetros de geração ───────────────────────────────────────────────────
TEMPERATURE: float = float(_optional("TEMPERATURE", "0.7"))
MAX_TOKENS: int = int(_optional("MAX_TOKENS", "600"))
MAX_TOKENS_JUIZ: int = int(_optional("MAX_TOKENS_JUIZ", "300"))

# ─── Caminhos ────────────────────────────────────────────────────────────────
PROMPTS_DIR: Path = _ROOT / "prompts"
RESULTADOS_DIR: Path = _ROOT / "resultados"
RESULTADOS_DIR.mkdir(exist_ok=True)
