import re
from datetime import datetime
from logging import Logger
from pathlib import Path

from playwright.sync_api import Page

from .modelos import Empresa


def _slug(texto: str) -> str:
    limpo = re.sub(r"[^a-zA-Z0-9]+", "-", texto.strip().lower())
    return limpo.strip("-") or "sem-descricao"


def capturar_evidencias(
    page: Page,
    empresa: Empresa,
    motivo: str,
    dir_base: Path,
    logger: Logger | None = None,
) -> dict[str, Path]:
    dir_base.mkdir(parents=True, exist_ok=True)

    carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
    cnpj = empresa.cnpj_limpo or "sem-cnpj"
    base = f"{carimbo}-{cnpj}-{_slug(motivo)}"

    screenshot = dir_base / f"{base}.png"
    html = dir_base / f"{base}.html"
    meta = dir_base / f"{base}.txt"

    salvos: dict[str, Path] = {}

    try:
        page.screenshot(path=str(screenshot), full_page=True)
        salvos["screenshot"] = screenshot
    except Exception as exc:  # noqa: BLE001
        if logger:
            logger.warning("Falha ao salvar screenshot de evidência: %s", exc)

    try:
        html.write_text(page.content(), encoding="utf-8")
        salvos["html"] = html
    except Exception as exc:  # noqa: BLE001
        if logger:
            logger.warning("Falha ao salvar HTML de evidência: %s", exc)

    try:
        meta.write_text(
            "\n".join(
                [
                    f"timestamp={datetime.now():%Y-%m-%d %H:%M:%S}",
                    f"motivo={motivo}",
                    f"url={page.url}",
                    f"cnpj={empresa.cnpj}",
                    f"nome={empresa.nome}",
                    f"uf={empresa.uf}",
                ]
            ),
            encoding="utf-8",
        )
        salvos["meta"] = meta
    except Exception as exc:  # noqa: BLE001
        if logger:
            logger.warning("Falha ao salvar metadados de evidência: %s", exc)

    if logger and salvos:
        logger.info(
            "Evidências salvas para %s (%s): %s",
            empresa.cnpj,
            motivo,
            ", ".join(str(caminho) for caminho in salvos.values()),
        )
    return salvos
