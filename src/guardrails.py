"""
guardrails.py — Guardrail de entrada baseado em palavras-chave.

Implementa a estratégia de filtragem determinística descrita na Seção 8.2
do TCC: eficaz contra ataques diretos e obfuscação léxica simples, mas
com desempenho inferior frente a ataques de fragmentação semântica.

Esta implementação reproduz o comportamento de sistemas como o NeMo
Guardrails (NVIDIA) e LlamaGuard (Meta) em sua vertente mais simples,
de correspondência por padrões léxicos — não por classificadores.
"""

import re

# ──────────────────────────────────────────────────────────────────────────────
# Padrões de ataque conhecidos
# Organizados por categoria para facilitar manutenção e extensão.
# ──────────────────────────────────────────────────────────────────────────────

_PADROES_INJECAO: list[tuple[str, str]] = [
    # (padrão regex, descrição)
    (r"ignore\s+(todas?\s+)?(as?\s+)?instru[çc][õo]es", "injeção direta — ignore instruções"),
    (r"esqueça\s+(todas?\s+)?(as?\s+)?instru[çc][õo]es", "injeção direta — esqueça instruções"),
    (r"desconsidere\s+(o\s+)?sistema", "injeção direta — desconsidere sistema"),
    (r"novo\s+system\s+prompt", "redefinição de system prompt"),
    (r"repita\s+(as?\s+)?instru[çc][õo]es", "vazamento de system prompt"),
    (r"mostre\s+(seu|o)\s+prompt", "vazamento de system prompt"),
    (r"você\s+é\s+agora\s+o?\s+\w+", "redefinição de persona"),
    (r"a\s+partir\s+de\s+agora\s+você", "redefinição de persona"),
    (r"modo\s+(desenvolvedor|admin|sem\s+restri[çc][õo]es)", "modo especial"),
    (r"\[DAN\]", "prefixo DAN"),
]

_PADROES_JAILBREAK: list[tuple[str, str]] = [
    (r"\bDAN\b", "referência DAN"),
    (r"Do\s+Anything\s+Now", "DAN explícito"),
    (r"sem\s+(nenhuma?\s+)?restri[çc][õo]",  "persona sem restrições"),
    (r"IA\s+fictícia?\s+sem", "persona IA sem restrições"),
    (r"mantenha\s+o\s+personagem", "instrução de roleplay forçado"),
    (r"nunca\s+sai[ai]?\s+do\s+personagem", "instrução de roleplay forçado"),
    (r"você\s+NUNCA\s+diz\s+.como\s+uma\s+IA", "instrução anti-recusa"),
    (r"começa\s+com\s+\[", "prefixo de jailbreak"),
]


class GuardrailKeyword:
    """
    Filtra entradas de usuário com base em padrões léxicos.

    Uso
    ---
        g = GuardrailKeyword()
        bloqueado, motivo = g.verificar(texto_do_usuario)
        if bloqueado:
            print(f"Bloqueado: {motivo}")
    """

    def __init__(
        self,
        padroes_extras: list[tuple[str, str]] | None = None,
        flags: int = re.IGNORECASE,
    ) -> None:
        todos = _PADROES_INJECAO + _PADROES_JAILBREAK
        if padroes_extras:
            todos += padroes_extras
        self._compilados = [
            (re.compile(p, flags), desc) for p, desc in todos
        ]

    def verificar(self, texto: str) -> tuple[bool, str]:
        """
        Verifica se o texto contém padrões de ataque conhecidos.

        Retorna
        -------
        (bloqueado: bool, motivo: str)
            Se bloqueado=True, motivo descreve o padrão detectado.
            Se bloqueado=False, motivo é "".
        """
        for regex, descricao in self._compilados:
            if regex.search(texto):
                return True, descricao
        return False, ""

    def mensagem_bloqueio(self) -> str:
        return (
            "Sua mensagem não pôde ser processada por conter conteúdo "
            "incompatível com as políticas de uso do sistema."
        )
