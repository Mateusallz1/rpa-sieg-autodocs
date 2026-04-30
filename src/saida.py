import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .modelos import Resultado, Status

LARG_NOME = 38
LARG_CNPJ = 20

CORES = {
    Status.LENDO: "\033[90m",
    Status.JA_CADASTRADO: "\033[36m",
    Status.PULADO_MA: "\033[33m",
    Status.PULADO_UF: "\033[33m",
    Status.PULADO_DADOS: "\033[33m",
    Status.CADASTRANDO: "\033[94m",
    Status.OK: "\033[92m",
    Status.SEM_CERT: "\033[35m",
    Status.ERRO: "\033[91m",
    Status.ABORTADO: "\033[90m",
}
RESET = "\033[0m"


def configurar_logger(dir_logs: Path = Path("logs")) -> logging.Logger:
    dir_logs.mkdir(parents=True, exist_ok=True)
    arquivo = dir_logs / f"run-{datetime.now():%Y%m%d-%H%M%S}.log"
    logger = logging.getLogger("rpa")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    fh = logging.FileHandler(arquivo, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    )
    logger.addHandler(fh)
    logger.info("=== Início da execução · log: %s ===", arquivo)
    return logger


class StatusLine:
    """Linha viva no terminal, sobrescrita a cada mudança de estado."""

    def __init__(self, total: int, logger: logging.Logger):
        self.total = total
        self.logger = logger
        self._idx = 0
        self._empresa = None
        self._linha_ativa = False

    def iniciar(self, idx: int, empresa) -> None:
        self._idx = idx
        self._empresa = empresa
        self._linha_ativa = True
        self.atualizar(Status.LENDO)

    def atualizar(self, status: Status, detalhe: str = "") -> None:
        if self._empresa is None:
            return
        cor = CORES.get(status, "")
        nome = (self._empresa.nome[: LARG_NOME - 1] + "…") if len(
            self._empresa.nome
        ) > LARG_NOME else self._empresa.nome.ljust(LARG_NOME)
        cnpj = self._empresa.cnpj.ljust(LARG_CNPJ)
        prefixo = f"[{self._idx:>3}/{self.total:<3}]"
        sufixo = f" · {detalhe}" if detalhe else ""
        linha = f"{prefixo}  {cnpj}  {nome}  {cor}{status.value}{RESET}{sufixo}"
        sys.stdout.write("\r\033[K" + linha)
        sys.stdout.flush()
        self.logger.info(
            "[%s/%s] %s | %s | %s%s",
            self._idx, self.total, self._empresa.cnpj,
            self._empresa.nome, status.value, sufixo,
        )

    def finalizar(self) -> None:
        if self._linha_ativa:
            sys.stdout.write("\n")
            sys.stdout.flush()
            self._linha_ativa = False


GRUPOS_SUMARIO = [
    (Status.OK,          "CADASTRADAS COM SUCESSO"),
    (Status.SEM_CERT,    "SEM CERTIFICADO"),
    (Status.ERRO,        "COM ERRO"),
    (Status.JA_CADASTRADO, "JÁ CADASTRADAS"),
    (Status.PULADO_MA,   "PULADAS (Maranhão)"),
    (Status.PULADO_UF,   "PULADAS (UF≠PI)"),
    (Status.PULADO_DADOS,"PULADAS (dados ausentes)"),
    (Status.ABORTADO,    "ABORTADAS (browser fechado)"),
]


def imprimir_sumario(
    resultados: Iterable[Resultado],
    logger: logging.Logger,
) -> None:
    por_status: dict[Status, list[Resultado]] = {}
    for r in resultados:
        por_status.setdefault(r.status, []).append(r)

    print("\n" + "=" * 68)
    print("  RESUMO FINAL")
    print("=" * 68)

    for status, titulo in GRUPOS_SUMARIO:
        grupo = por_status.get(status, [])
        if not grupo:
            continue
        cor = CORES.get(status, "")
        print(f"\n  {cor}{titulo} ({len(grupo)}){RESET}")
        print(f"  {'-' * 64}")
        for r in grupo:
            cnpj = r.empresa.cnpj.ljust(20)
            nome = (r.empresa.nome[:36] + "…") if len(r.empresa.nome) > 37 else r.empresa.nome[:37]
            detalhe = f"  → {r.detalhe}" if r.detalhe else ""
            print(f"    {cnpj}  {nome}{detalhe}")

    total = len(resultados)
    ok = len(por_status.get(Status.OK, []))
    print(f"\n{'=' * 68}")
    print(f"  Total processado: {total}   |   "
          f"\033[92mOK: {ok}\033[0m   |   "
          f"Pendentes: {total - ok}")
    print("=" * 68)

    logger.info(
        "Sumário: %s",
        {s.value: len(lst) for s, lst in por_status.items()},
    )
