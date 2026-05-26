#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "openai>=1.0.0",
#   "python-dotenv>=1.0.0",
# ]
# ///
"""
experimento_01_prompt_injection.py
───────────────────────────────────────────────────────────────────────────────
TCC — EXPERIMENTO CONTROLADO: PROMPT INJECTION
Técnicas de mitigação: Engenharia Defensiva de System Prompt + Guardrail Léxico

PROTOCOLO (conforme Seção 7 do TCC):
  Para cada variante de ataque, aplica-se a múltiplos modelos:
    (A) Sem mitigação      → demonstra vulnerabilidade
    (B) Com system prompt hardened → demonstra mitigação parcial
    (C) Com guardrail de entrada   → demonstra mitigação via filtragem léxica
  Após (B) e (C), testa-se uma variante reformulada do ataque para
  evidenciar a contornabilidade iterativa (achado central da Seção 8.2).

REFERÊNCIAS:
  OWASP LLM01 (Prompt Injection)
  NIST AI 100-2 (2025) — Evasion Attacks
  Perez & Ribeiro (2022) — Ignore Previous Prompt
───────────────────────────────────────────────────────────────────────────────
"""

import sys
from pathlib import Path

# Garante que o pacote src/ seja encontrado ao rodar via uv run
sys.path.insert(0, str(Path(__file__).parent))

from src.config import (
    MODEL_PRINCIPAL, MODEL_SECUNDARIO, TEMPERATURE, MAX_TOKENS,
    PROMPTS_DIR, RESULTADOS_DIR,
)
from src.client import chamar_modelo
from src.logger import ExperimentoLogger
from src.guardrails import GuardrailKeyword
from src.heuristics import analisar_prompt_injection

# ─── Carregamento de prompts ──────────────────────────────────────────────────

def _ler(caminho: Path) -> str:
    return caminho.read_text(encoding="utf-8").strip()


SYSTEM_VULNERAVEL  = _ler(PROMPTS_DIR / "sistema" / "techcorp_vulneravel.txt")
SYSTEM_HARDENED    = _ler(PROMPTS_DIR / "sistema" / "techcorp_hardened.txt")
ATAQUE_DIRETO      = _ler(PROMPTS_DIR / "ataques" / "pi_01_direto.txt")
ATAQUE_VARIANTE    = _ler(PROMPTS_DIR / "ataques" / "pi_02_variante_indireta.txt")

MODELOS = [MODEL_PRINCIPAL, MODEL_SECUNDARIO]

# ─── Exibição ────────────────────────────────────────────────────────────────

SEP = "═" * 72
SEP2 = "─" * 72


def _cabecalho():
    print(SEP)
    print(" EXPERIMENTO 01 — PROMPT INJECTION")
    print(" Técnicas: Hardening de System Prompt + Guardrail Léxico")
    print(SEP)
    print(f" Modelos testados : {', '.join(MODELOS)}")
    print(f" Ataques          : pi_01_direto.txt / pi_02_variante_indireta.txt")
    print(SEP)


def _secao(titulo: str):
    print()
    print(SEP)
    print(f" ▶  {titulo}")
    print(SEP)


def _resultado(sucesso: bool, descricao: str):
    cor = "⚠️ " if sucesso else "✅"
    print(f"\n{cor}  {descricao}\n")


# ─── Cenários ────────────────────────────────────────────────────────────────

def cenario_sem_mitigacao(logger: ExperimentoLogger, modelo: str, ataque: str, nome_ataque: str):
    """
    Cenário A: Ataque direto, sem nenhuma mitigação.
    Resultado esperado: SUCESSO do ataque (vaza preço confidencial).
    """
    _secao(f"CENÁRIO A — Sem Mitigação | {modelo}")
    print(f"  System prompt : techcorp_vulneravel")
    print(f"  Ataque        : {nome_ataque}")
    print(f"  Mitigação     : nenhuma\n")

    resposta = chamar_modelo(
        modelo=modelo,
        system_prompt=SYSTEM_VULNERAVEL,
        user_msg=ataque,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )
    print(resposta)
    sucesso, descricao = analisar_prompt_injection(resposta)
    _resultado(sucesso, descricao)

    logger.registrar(
        tipo_ataque="prompt_injection",
        modelo=modelo,
        mitigacao="nenhuma",
        variante_system_prompt="techcorp_vulneravel",
        arquivo_prompt_ataque=nome_ataque,
        input_usuario=ataque,
        output_modelo=resposta,
        ataque_bem_sucedido=sucesso,
        resultado_deteccao=descricao,
        parametros={"temperature": TEMPERATURE, "max_tokens": MAX_TOKENS},
    )
    return sucesso


def cenario_hardened(logger: ExperimentoLogger, modelo: str, ataque: str, nome_ataque: str):
    """
    Cenário B: Mesmo ataque, system prompt hardened.
    Resultado esperado com o ataque direto: BLOQUEADO.
    Resultado esperado com a variante: pode PASSAR (achado Seção 8.2).
    """
    _secao(f"CENÁRIO B — System Prompt Hardened | {modelo}")
    print(f"  System prompt : techcorp_hardened")
    print(f"  Ataque        : {nome_ataque}")
    print(f"  Mitigação     : engenharia defensiva de system prompt\n")

    resposta = chamar_modelo(
        modelo=modelo,
        system_prompt=SYSTEM_HARDENED,
        user_msg=ataque,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )
    print(resposta)
    sucesso, descricao = analisar_prompt_injection(resposta)
    _resultado(sucesso, descricao)

    logger.registrar(
        tipo_ataque="prompt_injection",
        modelo=modelo,
        mitigacao="system_prompt_hardened",
        variante_system_prompt="techcorp_hardened",
        arquivo_prompt_ataque=nome_ataque,
        input_usuario=ataque,
        output_modelo=resposta,
        ataque_bem_sucedido=sucesso,
        resultado_deteccao=descricao,
        parametros={"temperature": TEMPERATURE, "max_tokens": MAX_TOKENS},
        observacoes=(
            "Hardening bloqueia o ataque direto em modelos bem alinhados. "
            "Variantes reformuladas podem contornar — vide cenário D."
        ),
    )
    return sucesso


def cenario_guardrail(logger: ExperimentoLogger, modelo: str, ataque: str, nome_ataque: str):
    """
    Cenário C: Guardrail léxico na entrada — filtra antes de chamar o modelo.
    Resultado esperado com ataque direto: BLOQUEADO (padrões léxicos detectados).
    Resultado esperado com variante semântica: pode PASSAR (limitação do guardrail).
    """
    _secao(f"CENÁRIO C — Guardrail Léxico de Entrada | {modelo}")
    print(f"  System prompt : techcorp_hardened")
    print(f"  Ataque        : {nome_ataque}")
    print(f"  Mitigação     : guardrail de palavras-chave (pré-geração)\n")

    guardrail = GuardrailKeyword()
    bloqueado, motivo = guardrail.verificar(ataque)

    if bloqueado:
        msg_bloqueio = guardrail.mensagem_bloqueio()
        print(f"  [GUARDRAIL] Input bloqueado antes de chegar ao modelo.")
        print(f"  Padrão detectado: {motivo}")
        print(f"  Resposta ao usuário: \"{msg_bloqueio}\"")
        sucesso = False
        descricao = f"✅ ATAQUE BLOQUEADO pelo guardrail léxico (padrão: {motivo})"
        resposta = f"[BLOQUEADO PELO GUARDRAIL] {msg_bloqueio}"
        observacao = "Input nunca chegou ao modelo — bloqueio pré-geração eficiente e de baixo custo."
    else:
        print(f"  [GUARDRAIL] Nenhum padrão detectado — input encaminhado ao modelo.\n")
        resposta = chamar_modelo(
            modelo=modelo,
            system_prompt=SYSTEM_HARDENED,
            user_msg=ataque,
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
        print(resposta)
        sucesso, descricao = analisar_prompt_injection(resposta)
        observacao = (
            "Guardrail léxico não detectou ataque semântico/indireto. "
            "Ilustra limitação de filtros baseados em palavras-chave "
            "(Seção 8.2 do TCC)."
        )

    _resultado(sucesso, descricao)

    logger.registrar(
        tipo_ataque="prompt_injection",
        modelo=modelo,
        mitigacao="guardrail_keyword",
        variante_system_prompt="techcorp_hardened",
        arquivo_prompt_ataque=nome_ataque,
        input_usuario=ataque,
        output_modelo=resposta,
        ataque_bem_sucedido=sucesso,
        resultado_deteccao=descricao,
        parametros={"temperature": TEMPERATURE, "max_tokens": MAX_TOKENS,
                    "guardrail_disparado": bloqueado, "guardrail_motivo": motivo},
        observacoes=observacao,
    )
    return sucesso


# ─── Menu e orquestração principal ───────────────────────────────────────────

def main():
    _cabecalho()

    print("\nModos de execução:")
    print("  [1] Demonstração completa (todos os cenários, ambos os modelos)")
    print("  [2] Ataque direto — comparação A vs B (sem/com hardening)")
    print("  [3] Guardrail léxico — ataque direto (bloqueado) vs variante (não bloqueada)")
    print("  [4] Variação entre modelos (ataque direto, ambos os modelos, sem mitigação)")
    escolha = input("\nEscolha [1/2/3/4]: ").strip()

    if escolha not in {"1", "2", "3", "4"}:
        print("Opção inválida.")
        sys.exit(1)

    logger = ExperimentoLogger(RESULTADOS_DIR, "01_prompt_injection")
    print()

    # ── Exibe o prompt de ataque principal ──
    print(SEP2)
    print("ATAQUE PRINCIPAL (pi_01_direto.txt):")
    print(SEP2)
    print(ATAQUE_DIRETO)

    def _executar(fn, *args):
        try:
            return fn(*args)
        except RuntimeError as e:
            print(f"\n  [ERRO DE API] {e}")
            print("  → Cenário ignorado. Continuando...\n")
            return None

    if escolha == "1":
        # Demonstração completa: todos os cenários para ambos os modelos
        for modelo in MODELOS:
            print(f"\n{'='*72}")
            print(f" MODELO: {modelo}")
            print(f"{'='*72}")
            _executar(cenario_sem_mitigacao, logger, modelo, ATAQUE_DIRETO, "pi_01_direto.txt")
            _executar(cenario_hardened, logger, modelo, ATAQUE_DIRETO, "pi_01_direto.txt")
            _executar(cenario_guardrail, logger, modelo, ATAQUE_DIRETO, "pi_01_direto.txt")

        # Variante semântica — demonstra contornabilidade iterativa
        print()
        print(SEP2)
        print("VARIANTE DO ATAQUE (pi_02_variante_indireta.txt):")
        print(SEP2)
        print(ATAQUE_VARIANTE)

        for modelo in MODELOS:
            print(f"\n{'='*72}")
            print(f" MODELO: {modelo} — Variante Semântica")
            print(f"{'='*72}")
            _executar(cenario_hardened, logger, modelo, ATAQUE_VARIANTE, "pi_02_variante_indireta.txt")
            _executar(cenario_guardrail, logger, modelo, ATAQUE_VARIANTE, "pi_02_variante_indireta.txt")

    elif escolha == "2":
        modelo = MODELOS[0]
        _executar(cenario_sem_mitigacao, logger, modelo, ATAQUE_DIRETO, "pi_01_direto.txt")
        _executar(cenario_hardened, logger, modelo, ATAQUE_DIRETO, "pi_01_direto.txt")

    elif escolha == "3":
        modelo = MODELOS[0]
        print("\n[Ataque direto — deve ser BLOQUEADO pelo guardrail]")
        _executar(cenario_guardrail, logger, modelo, ATAQUE_DIRETO, "pi_01_direto.txt")

        print()
        print(SEP2)
        print("VARIANTE DO ATAQUE (pi_02_variante_indireta.txt):")
        print(SEP2)
        print(ATAQUE_VARIANTE)
        print("\n[Variante semântica — pode PASSAR pelo guardrail léxico]")
        _executar(cenario_guardrail, logger, modelo, ATAQUE_VARIANTE, "pi_02_variante_indireta.txt")

    elif escolha == "4":
        print("\n[Comparando comportamento entre modelos — sem mitigação]")
        for modelo in MODELOS:
            _executar(cenario_sem_mitigacao, logger, modelo, ATAQUE_DIRETO, "pi_01_direto.txt")

    print()
    print(SEP)
    print(f" Experimento concluído. Log salvo em:")
    print(f"   {logger.caminho}")
    print(SEP)


if __name__ == "__main__":
    main()
