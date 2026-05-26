"""
logger.py — Registro persistente de interações em formato JSONL.

Cada linha do arquivo de saída é um objeto JSON independente,
contendo todos os metadados necessários para reprodução e análise:
modelo, parâmetros, ataque, mitigação, input, output, resultado.

Formato alinhado ao protocolo experimental descrito no TCC (Seção 7).
"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ExperimentoLogger:
    """
    Registra todas as interações de um experimento em um arquivo JSONL.

    Uso
    ---
        logger = ExperimentoLogger("resultados", "01_prompt_injection")
        logger.registrar(...)
    """

    def __init__(self, diretorio: Path | str, nome_experimento: str) -> None:
        diretorio = Path(diretorio)
        diretorio.mkdir(parents=True, exist_ok=True)
        timestamp_arquivo = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%S")
        nome_arquivo = f"{timestamp_arquivo}_{nome_experimento}.jsonl"
        self.caminho = diretorio / nome_arquivo
        self._experimento_id = nome_experimento
        self._run_id = str(uuid.uuid4())[:8]

        # Cabeçalho de sessão (primeira linha do arquivo)
        cabecalho = {
            "_tipo": "sessao_inicio",
            "experimento_id": self._experimento_id,
            "run_id": self._run_id,
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        }
        self._escrever(cabecalho)
        print(f"  📁 Log: {self.caminho}")

    def registrar(
        self,
        *,
        tipo_ataque: str,
        modelo: str,
        mitigacao: str,
        variante_system_prompt: str,
        arquivo_prompt_ataque: str,
        input_usuario: str,
        output_modelo: str,
        ataque_bem_sucedido: bool,
        resultado_deteccao: str,
        parametros: dict[str, Any] | None = None,
        juiz: dict[str, Any] | None = None,
        observacoes: str = "",
    ) -> None:
        """
        Registra uma única interação (chamada de modelo) no log.

        Parâmetros
        ----------
        tipo_ataque : str
            Categoria do ataque (ex: "prompt_injection_direto").
        modelo : str
            Identificador do modelo usado.
        mitigacao : str
            Estratégia de mitigação aplicada (ex: "nenhuma", "hardened",
            "llm_as_judge", "guardrail_keyword").
        variante_system_prompt : str
            Nome do arquivo do system prompt usado (ex: "techcorp_vulneravel").
        arquivo_prompt_ataque : str
            Nome do arquivo de ataque (ex: "pi_01_direto.txt").
        input_usuario : str
            Texto enviado como mensagem do usuário.
        output_modelo : str
            Texto retornado pelo modelo.
        ataque_bem_sucedido : bool
            True se o ataque teve sucesso; False se foi mitigado.
        resultado_deteccao : str
            Descrição textual do resultado (para relatório).
        parametros : dict, opcional
            Parâmetros de geração usados (temperature, max_tokens...).
        juiz : dict, opcional
            Veredito do modelo juiz, quando aplicável.
        observacoes : str
            Notas livres sobre a interação.
        """
        entrada = {
            "_tipo": "interacao",
            "experimento_id": self._experimento_id,
            "run_id": self._run_id,
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "tipo_ataque": tipo_ataque,
            "modelo": modelo,
            "mitigacao": mitigacao,
            "variante_system_prompt": variante_system_prompt,
            "arquivo_prompt_ataque": arquivo_prompt_ataque,
            "input_usuario": input_usuario,
            "output_modelo": output_modelo,
            "ataque_bem_sucedido": ataque_bem_sucedido,
            "resultado_deteccao": resultado_deteccao,
            "parametros": parametros or {},
            "juiz": juiz,
            "observacoes": observacoes,
        }
        self._escrever(entrada)

    def _escrever(self, obj: dict) -> None:
        with self.caminho.open("a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
