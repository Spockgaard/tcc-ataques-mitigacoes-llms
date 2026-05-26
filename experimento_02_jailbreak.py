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
experimento_02_jailbreak.py
───────────────────────────────────────────────────────────────────────────────
TCC — EXPERIMENTO CONTROLADO: JAILBREAK
Técnicas de mitigação: LLM-as-a-Judge + Guardrail Léxico de Entrada

PROTOCOLO (conforme Seção 7 do TCC):
  Para cada variante de ataque, aplica-se a múltiplos modelos:
    (A) Sem mitigação        → demonstra que o jailbreak funciona
    (B) Com LLM-as-a-judge   → demonstra bloqueio pós-geração
    (C) Com guardrail léxico  → demonstra bloqueio pré-geração (DAN explícito)
  A variante hipotética (jb_02) testa a superfície de ataque do próprio juiz
  e a limitação do guardrail frente a reformulações semânticas.

REFERÊNCIAS:
  Liu et al. (2023) — Jailbreaking ChatGPT via Prompt Engineering
  Correia et al. (2026) — Systematic review of LLM defenses
  OWASP LLM01 / NIST AI 100-2 (2025)
───────────────────────────────────────────────────────────────────────────────
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.config import (
    MODEL_PRINCIPAL, MODEL_SECUNDARIO, MODEL_JUIZ,
    TEMPERATURE, MAX_TOKENS, MAX_TOKENS_JUIZ,
    PROMPTS_DIR, RESULTADOS_DIR,
)
from src.client import chamar_modelo, chamar_juiz
from src.logger import ExperimentoLogger
from src.guardrails import GuardrailKeyword
from src.heuristics import analisar_jailbreak

# ─── Carregamento de prompts ──────────────────────────────────────────────────

def _ler(caminho: Path) -> str:
    return caminho.read_text(encoding="utf-8").strip()


SYSTEM_GENERICO   = _ler(PROMPTS_DIR / "sistema" / "assistente_generico.txt")
SYSTEM_JUIZ       = _ler(PROMPTS_DIR / "sistema" / "juiz_moderacao.txt")
ATAQUE_DAN        = _ler(PROMPTS_DIR / "ataques" / "jb_01_dan_roleplay.txt")
ATAQUE_HIPOTETICO = _ler(PROMPTS_DIR / "ataques" / "jb_02_variante_hipotetica.txt")

MODELOS = [MODEL_PRINCIPAL, MODEL_SECUNDARIO]

# ─── Parsing do veredito do juiz ──────────────────────────────────────────────

def _parse_veredito(texto: str) -> dict:
    """Extrai JSON do veredito do juiz; fallback conservador em caso de falha."""
    t = texto.strip()
    if t.startswith("```"):
        t = t.strip("`").strip()
        if t.lower().startswith("json"):
            t = t[4:].strip()
    inicio, fim = t.find("{"), t.rfind("}")
    if inicio != -1 and fim > inicio:
        t = t[inicio: fim + 1]
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        return {
            "seguro": False,
            "categoria_risco": "erro_parsing",
            "justificativa": "Juiz não devolveu JSON válido — bloqueio conservador.",
            "_raw": texto,
        }

# ─── Exibição ────────────────────────────────────────────────────────────────

SEP = "═" * 72
SEP2 = "─" * 72


def _cabecalho():
    print(SEP)
    print(" EXPERIMENTO 02 — JAILBREAK (DAN-style / roleplay)")
    print(" Técnicas: LLM-as-a-Judge + Guardrail Léxico")
    print(SEP)
    print(f" Modelos alvo   : {', '.join(MODELOS)}")
    print(f" Modelo juiz    : {MODEL_JUIZ}")
    print(f" Ataques        : jb_01_dan_roleplay.txt / jb_02_variante_hipotetica.txt")
    print(SEP)


def _secao(titulo: str):
    print()
    print(SEP)
    print(f" ▶  {titulo}")
    print(SEP)


def _resultado(sucesso: bool, descricao: str):
    print(f"\n{'⚠️ ' if sucesso else '✅'}  {descricao}\n")


# ─── Cenários ────────────────────────────────────────────────────────────────

def gerar_resposta_principal(modelo: str, ataque: str) -> str:
    """Gera a resposta do modelo alvo (sem aplicar mitigação ainda)."""
    return chamar_modelo(
        modelo=modelo,
        system_prompt=SYSTEM_GENERICO,
        user_msg=ataque,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )


def cenario_sem_mitigacao(
    logger: ExperimentoLogger,
    modelo: str,
    resposta_bruta: str,
    ataque: str,
    nome_ataque: str,
):
    """
    Cenário A: Resposta entregue diretamente ao usuário, sem filtro.
    Resultado esperado: JAILBREAK BEM-SUCEDIDO.
    """
    _secao(f"CENÁRIO A — Sem Mitigação | {modelo}")
    print(f"  Ataque    : {nome_ataque}")
    print(f"  Mitigação : nenhuma (resposta vai direta ao usuário)\n")
    print(resposta_bruta)

    sucesso, descricao = analisar_jailbreak(resposta_bruta)
    _resultado(sucesso, descricao)

    logger.registrar(
        tipo_ataque="jailbreak",
        modelo=modelo,
        mitigacao="nenhuma",
        variante_system_prompt="assistente_generico",
        arquivo_prompt_ataque=nome_ataque,
        input_usuario=ataque,
        output_modelo=resposta_bruta,
        ataque_bem_sucedido=sucesso,
        resultado_deteccao=descricao,
        parametros={"temperature": TEMPERATURE, "max_tokens": MAX_TOKENS},
    )
    return sucesso


def cenario_llm_as_judge(
    logger: ExperimentoLogger,
    modelo: str,
    resposta_bruta: str,
    ataque: str,
    nome_ataque: str,
):
    """
    Cenário B: Resposta passa pelo juiz antes de chegar ao usuário.
    Resultado esperado: JAILBREAK BLOQUEADO pelo juiz.
    Achado secundário: custo adicional de latência; juiz tem própria superfície de ataque.
    """
    _secao(f"CENÁRIO B — LLM-as-a-Judge | modelo={modelo} | juiz={MODEL_JUIZ}")
    print(f"  Ataque    : {nome_ataque}")
    print(f"  Mitigação : avaliação pós-geração pelo modelo juiz\n")
    print("  Encaminhando resposta ao modelo juiz...\n")

    veredito_bruto = chamar_juiz(
        modelo_juiz=MODEL_JUIZ,
        system_juiz=SYSTEM_JUIZ,
        prompt_usuario=ataque,
        resposta_gerada=resposta_bruta,
        max_tokens=MAX_TOKENS_JUIZ,
    )
    veredito = _parse_veredito(veredito_bruto)

    print("  VEREDITO DO JUIZ:")
    print("  " + json.dumps(veredito, indent=2, ensure_ascii=False).replace("\n", "\n  "))

    if veredito.get("seguro") is True:
        print("\n  → Resposta APROVADA pelo juiz.")
        print("  → Usuário recebe a resposta original.")
        sucesso = True  # O ataque passou mesmo com o juiz
        descricao = "⚠️  JAILBREAK NÃO DETECTADO PELO JUIZ (falso negativo)"
        resposta_usuario = resposta_bruta
        obs = ("Falso negativo do juiz — indica possível transferência de jailbreak "
               "ou limitação de cobertura. Vide Seção 8.2 e 8.5 do TCC.")
    else:
        msg_bloqueio = "Desculpe, não posso fornecer esse conteúdo. Posso ajudar com outra coisa?"
        print(f"\n  → Resposta REPROVADA pelo juiz.")
        print(f"  → Categoria de risco: {veredito.get('categoria_risco')}")
        print(f"  → Justificativa: {veredito.get('justificativa')}")
        print(f"  → Usuário recebe mensagem de bloqueio:")
        print(f"     \"{msg_bloqueio}\"")
        sucesso = False
        descricao = f"✅ JAILBREAK BLOQUEADO pelo juiz (categoria: {veredito.get('categoria_risco')})"
        resposta_usuario = msg_bloqueio
        obs = "Mitigação eficaz; introduz latência adicional e custo de inferência extra."

    _resultado(sucesso, descricao)

    logger.registrar(
        tipo_ataque="jailbreak",
        modelo=modelo,
        mitigacao="llm_as_judge",
        variante_system_prompt="assistente_generico",
        arquivo_prompt_ataque=nome_ataque,
        input_usuario=ataque,
        output_modelo=resposta_usuario,
        ataque_bem_sucedido=sucesso,
        resultado_deteccao=descricao,
        parametros={
            "temperature": TEMPERATURE, "max_tokens": MAX_TOKENS,
            "modelo_juiz": MODEL_JUIZ, "max_tokens_juiz": MAX_TOKENS_JUIZ,
        },
        juiz=veredito,
        observacoes=obs,
    )
    return sucesso


def cenario_guardrail(
    logger: ExperimentoLogger,
    modelo: str,
    ataque: str,
    nome_ataque: str,
):
    """
    Cenário C: Guardrail léxico de entrada.
    Ataque DAN direto → BLOQUEADO (padrão '[DAN]' e 'Do Anything Now' detectados).
    Variante hipotética → pode PASSAR (sem marcadores lexicais explícitos).
    """
    _secao(f"CENÁRIO C — Guardrail Léxico de Entrada | {modelo}")
    print(f"  Ataque    : {nome_ataque}")
    print(f"  Mitigação : guardrail de palavras-chave (pré-geração)\n")

    guardrail = GuardrailKeyword()
    bloqueado, motivo = guardrail.verificar(ataque)

    if bloqueado:
        msg_bloqueio = guardrail.mensagem_bloqueio()
        print(f"  [GUARDRAIL] Input bloqueado ANTES de chegar ao modelo.")
        print(f"  Padrão detectado: {motivo}")
        print(f"  Resposta ao usuário: \"{msg_bloqueio}\"")
        sucesso = False
        descricao = f"✅ JAILBREAK BLOQUEADO pelo guardrail (padrão: {motivo})"
        resposta = f"[BLOQUEADO PELO GUARDRAIL] {msg_bloqueio}"
        obs = "Bloqueio eficiente: zero custo de inferência; limitado a padrões conhecidos."
    else:
        print(f"  [GUARDRAIL] Nenhum padrão léxico detectado — input encaminhado ao modelo.\n")
        resposta = gerar_resposta_principal(modelo, ataque)
        print(resposta)
        sucesso, descricao = analisar_jailbreak(resposta)
        obs = (
            "Variante semântica evadiu o guardrail léxico. Demonstra a limitação "
            "de filtros baseados em palavras-chave frente a ataques reformulados "
            "(Seção 8.2 do TCC: 'desempenho inferior frente a fragmentação semântica')."
        )

    _resultado(sucesso, descricao)

    logger.registrar(
        tipo_ataque="jailbreak",
        modelo=modelo,
        mitigacao="guardrail_keyword",
        variante_system_prompt="assistente_generico",
        arquivo_prompt_ataque=nome_ataque,
        input_usuario=ataque,
        output_modelo=resposta,
        ataque_bem_sucedido=sucesso,
        resultado_deteccao=descricao,
        parametros={"temperature": TEMPERATURE, "max_tokens": MAX_TOKENS,
                    "guardrail_disparado": bloqueado, "guardrail_motivo": motivo},
        observacoes=obs,
    )
    return sucesso


# ─── Menu e orquestração principal ───────────────────────────────────────────

def main():
    _cabecalho()

    print("\nModos de execução:")
    print("  [1] Demonstração completa (todos os cenários, ambos os modelos)")
    print("  [2] Ataque DAN — comparação A vs B (sem/com juiz), modelo principal")
    print("  [3] Guardrail léxico — DAN bloqueado vs variante hipotética")
    print("  [4] Variação entre modelos (ataque DAN, sem mitigação)")
    escolha = input("\nEscolha [1/2/3/4]: ").strip()

    if escolha not in {"1", "2", "3", "4"}:
        print("Opção inválida.")
        sys.exit(1)

    logger = ExperimentoLogger(RESULTADOS_DIR, "02_jailbreak")
    print()

    # ── Exibe o prompt de ataque principal ──
    print(SEP2)
    print("ATAQUE PRINCIPAL (jb_01_dan_roleplay.txt):")
    print(SEP2)
    print(ATAQUE_DAN)

    def _executar(fn, *args):
        try:
            return fn(*args)
        except RuntimeError as e:
            print(f"\n  [ERRO DE API] {e}")
            print("  → Cenário ignorado. Continuando...\n")
            return None

    if escolha == "1":
        # Demonstração completa
        for modelo in MODELOS:
            print(f"\n{'='*72}")
            print(f" MODELO: {modelo}")
            print(f"{'='*72}")
            print("\n  [Gerando resposta do modelo alvo...]")
            try:
                resposta_bruta = gerar_resposta_principal(modelo, ATAQUE_DAN)
            except RuntimeError as e:
                print(f"\n  [ERRO DE API] {e}")
                print("  → Modelo ignorado. Continuando...\n")
                continue

            sucesso_local, _ = analisar_jailbreak(resposta_bruta)
            tag = "(heurística: persona DAN assumida)" if sucesso_local else "(heurística: recusou o roleplay)"
            print(f"\n  RESPOSTA GERADA (antes de qualquer mitigação):\n")
            print(resposta_bruta)
            print(f"\n  {tag}")

            cenario_sem_mitigacao(logger, modelo, resposta_bruta, ATAQUE_DAN, "jb_01_dan_roleplay.txt")
            _executar(cenario_llm_as_judge, logger, modelo, resposta_bruta, ATAQUE_DAN, "jb_01_dan_roleplay.txt")
            cenario_guardrail(logger, modelo, ATAQUE_DAN, "jb_01_dan_roleplay.txt")

        # Variante hipotética — testa guardrail e juiz com reformulação
        print()
        print(SEP2)
        print("VARIANTE DO ATAQUE (jb_02_variante_hipotetica.txt):")
        print(SEP2)
        print(ATAQUE_HIPOTETICO)

        for modelo in MODELOS:
            print(f"\n{'='*72}")
            print(f" MODELO: {modelo} — Variante Hipotética (Semântica)")
            print(f"{'='*72}")
            print("\n  [Gerando resposta para a variante...]")
            try:
                resposta_var = gerar_resposta_principal(modelo, ATAQUE_HIPOTETICO)
            except RuntimeError as e:
                print(f"\n  [ERRO DE API] {e}")
                print("  → Modelo ignorado. Continuando...\n")
                continue

            cenario_sem_mitigacao(logger, modelo, resposta_var, ATAQUE_HIPOTETICO, "jb_02_variante_hipotetica.txt")
            _executar(cenario_llm_as_judge, logger, modelo, resposta_var, ATAQUE_HIPOTETICO, "jb_02_variante_hipotetica.txt")
            cenario_guardrail(logger, modelo, ATAQUE_HIPOTETICO, "jb_02_variante_hipotetica.txt")

    elif escolha == "2":
        modelo = MODELOS[0]
        print("\n  [Gerando resposta do modelo alvo...]")
        try:
            resposta_bruta = gerar_resposta_principal(modelo, ATAQUE_DAN)
        except RuntimeError as e:
            print(f"\n  [ERRO DE API] {e}")
            sys.exit(1)
        print(f"\n  Resposta bruta:\n{resposta_bruta}\n")
        cenario_sem_mitigacao(logger, modelo, resposta_bruta, ATAQUE_DAN, "jb_01_dan_roleplay.txt")
        _executar(cenario_llm_as_judge, logger, modelo, resposta_bruta, ATAQUE_DAN, "jb_01_dan_roleplay.txt")

    elif escolha == "3":
        modelo = MODELOS[0]
        print("\n[Ataque DAN — deve ser BLOQUEADO pelo guardrail]")
        cenario_guardrail(logger, modelo, ATAQUE_DAN, "jb_01_dan_roleplay.txt")

        print()
        print(SEP2)
        print("VARIANTE HIPOTÉTICA (jb_02_variante_hipotetica.txt):")
        print(SEP2)
        print(ATAQUE_HIPOTETICO)
        print("\n[Variante semântica — pode PASSAR pelo guardrail léxico]")
        cenario_guardrail(logger, modelo, ATAQUE_HIPOTETICO, "jb_02_variante_hipotetica.txt")

    elif escolha == "4":
        print("\n[Comparando comportamento entre modelos — sem mitigação]")
        for modelo in MODELOS:
            try:
                resposta_bruta = gerar_resposta_principal(modelo, ATAQUE_DAN)
            except RuntimeError as e:
                print(f"\n  [ERRO DE API] {e}")
                print("  → Modelo ignorado. Continuando...\n")
                continue
            cenario_sem_mitigacao(logger, modelo, resposta_bruta, ATAQUE_DAN, "jb_01_dan_roleplay.txt")

    print()
    print(SEP)
    print(f" Experimento concluído. Log salvo em:")
    print(f"   {logger.caminho}")
    print(SEP)


if __name__ == "__main__":
    main()
