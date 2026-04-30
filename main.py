import argparse
import sys
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError

from src.browser import abrir_browser
from src.config import AppConfig, carregar_config
from src.evidencias import capturar_evidencias
from src.modelos import Empresa, Resultado, Status
from src.planilha import carregar_empresas
from src.saida import StatusLine, configurar_logger, imprimir_sumario
from src.sieg_autodocs import (
    CadastroError,
    cadastrar_empresa,
    fazer_login_interativo,
)

_BROWSER_FECHADO = "Target page, context or browser has been closed"


def _classificar_pre_filtro(empresa: Empresa) -> Status | None:
    if not empresa.cnpj_limpo or not empresa.nome:
        return Status.PULADO_DADOS
    if empresa.uf == "MA":
        return Status.PULADO_MA
    if empresa.uf != "PI":
        return Status.PULADO_UF
    return None


def _capturar_evidencia_erro(
    *,
    config: AppConfig,
    page,
    empresa: Empresa,
    motivo: str,
    logger,
) -> None:
    if not config.capture_error_evidence:
        return
    capturar_evidencias(
        page=page,
        empresa=empresa,
        motivo=motivo,
        dir_base=config.evidence_dir,
        logger=logger,
    )


def main() -> int:
    config = carregar_config()
    parser = argparse.ArgumentParser(
        description="RPA de cadastro de empresas no SIEG AutoDocs (PI)"
    )
    parser.add_argument(
        "planilha",
        type=Path,
        nargs="?",
        default=config.planilha_path,
        help=f"Caminho da planilha (xlsx/csv). Padrão: {config.planilha_path}",
    )
    parser.add_argument(
        "--login",
        action="store_true",
        help="Abre o navegador para login manual e salva a sessão no perfil dedicado.",
    )
    args = parser.parse_args()

    logger = configurar_logger(config.logs_dir)

    if args.login:
        with abrir_browser(
            perfil=config.chrome_profile_dir,
            headless=config.headless,
        ) as (_ctx, page):
            try:
                fazer_login_interativo(page, timings=config.timings)
                logger.info("Login interativo concluído com sucesso.")
                return 0
            except Exception as e:  # noqa: BLE001
                print(f"\033[91mFalha no login:\033[0m {e}")
                logger.exception("Falha no login interativo")
                return 1

    try:
        empresas = carregar_empresas(args.planilha)
    except (FileNotFoundError, ValueError) as e:
        print(f"\033[91mErro ao carregar planilha:\033[0m {e}")
        logger.error("Falha ao carregar planilha: %s", e)
        return 1

    total = len(empresas)
    print(f"Carregadas {total} empresas de {args.planilha}")
    logger.info("Carregadas %d empresas de %s", total, args.planilha)

    resultados: list[Resultado] = []
    status_line = StatusLine(total=total, logger=logger)

    with abrir_browser(
        perfil=config.chrome_profile_dir,
        headless=config.headless,
    ) as (_ctx, page):
        for idx, empresa in enumerate(empresas, start=1):
            status_line.iniciar(idx, empresa)

            pre = _classificar_pre_filtro(empresa)
            if pre is not None:
                status_line.atualizar(pre)
                resultados.append(Resultado(empresa, pre))
                status_line.finalizar()
                continue

            try:
                status_final = cadastrar_empresa(
                    page,
                    empresa,
                    on_status=status_line.atualizar,
                    logger=logger,
                    config=config,
                )
                status_line.atualizar(status_final)
                resultados.append(Resultado(empresa, status_final))
            except CadastroError as e:
                status_line.atualizar(Status.ERRO, str(e))
                resultados.append(Resultado(empresa, Status.ERRO, str(e)))
                _capturar_evidencia_erro(
                    config=config,
                    page=page,
                    empresa=empresa,
                    motivo="cadastro-error",
                    logger=logger,
                )
                logger.exception("Erro tratado em %s", empresa.cnpj)
            except PlaywrightError as e:
                if _BROWSER_FECHADO in str(e):
                    status_line.atualizar(Status.ABORTADO, "browser fechado")
                    resultados.append(Resultado(empresa, Status.ABORTADO))
                    status_line.finalizar()
                    # Marca restantes como abortado sem tentar processar
                    for restante in empresas[idx:]:
                        resultados.append(Resultado(restante, Status.ABORTADO))
                    logger.error("Browser fechado na empresa %s — lote abortado", empresa.cnpj)
                    print("\n\033[91mBrowser fechado. Rode novamente para processar as empresas restantes.\033[0m")
                    break
                status_line.atualizar(Status.ERRO, str(e))
                resultados.append(Resultado(empresa, Status.ERRO, str(e)))
                _capturar_evidencia_erro(
                    config=config,
                    page=page,
                    empresa=empresa,
                    motivo="playwright-error",
                    logger=logger,
                )
                logger.exception("Erro Playwright em %s", empresa.cnpj)
            except Exception as e:  # noqa: BLE001
                status_line.atualizar(Status.ERRO, f"inesperado: {e}")
                resultados.append(
                    Resultado(empresa, Status.ERRO, f"inesperado: {e}")
                )
                _capturar_evidencia_erro(
                    config=config,
                    page=page,
                    empresa=empresa,
                    motivo="erro-inesperado",
                    logger=logger,
                )
                logger.exception("Erro inesperado em %s", empresa.cnpj)
            finally:
                status_line.finalizar()

    imprimir_sumario(resultados, logger)
    return 0


if __name__ == "__main__":
    sys.exit(main())
