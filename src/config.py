import os
from dataclasses import dataclass
from pathlib import Path


_TRUE_VALUES = {"1", "true", "yes", "on", "sim", "s"}


@dataclass(frozen=True)
class TimingConfig:
    reset_hub_ms: int = 1_000
    autodocs_init_ms: int = 1_500
    login_stability_ms: int = 1_500
    modal_open_ms: int = 1_000
    type_select_ms: int = 800
    after_select_type_ms: int = 1_200
    before_uf_ms: int = 500
    after_uf_ms: int = 2_000
    after_cert_ms: int = 800
    after_cnpj_ms: int = 800
    after_nome_ms: int = 800
    after_next_step_ms: int = 1_200
    after_checkbox_ms: int = 500
    after_ie_ms: int = 800
    after_credential_ms: int = 1_200
    after_save_ms: int = 4_000
    post_save_load_timeout_ms: int = 1_000
    post_save_ui_timeout_ms: int = 500


@dataclass(frozen=True)
class AppConfig:
    planilha_path: Path
    chrome_profile_dir: Path
    logs_dir: Path
    evidence_dir: Path
    headless: bool
    capture_error_evidence: bool
    capture_success_evidence: bool
    timings: TimingConfig


def _ler_dotenv(caminho: Path = Path(".env")) -> dict[str, str]:
    if not caminho.exists():
        return {}

    valores: dict[str, str] = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        texto = linha.strip()
        if not texto or texto.startswith("#") or "=" not in texto:
            continue
        chave, valor = texto.split("=", 1)
        valores[chave.strip()] = valor.strip().strip("\"'")
    return valores


def _obter_valor(nome: str, dotenv: dict[str, str], padrao: str) -> str:
    return os.getenv(nome, dotenv.get(nome, padrao))


def _obter_bool(nome: str, dotenv: dict[str, str], padrao: bool) -> bool:
    valor = _obter_valor(nome, dotenv, "true" if padrao else "false")
    return valor.strip().lower() in _TRUE_VALUES


def _obter_int(nome: str, dotenv: dict[str, str], padrao: int) -> int:
    valor = _obter_valor(nome, dotenv, str(padrao))
    return int(valor)


def _obter_path(nome: str, dotenv: dict[str, str], padrao: str) -> Path:
    return Path(_obter_valor(nome, dotenv, padrao))


def carregar_config() -> AppConfig:
    dotenv = _ler_dotenv()

    timings = TimingConfig(
        reset_hub_ms=_obter_int("SIEG_RESET_HUB_MS", dotenv, 1_000),
        autodocs_init_ms=_obter_int("SIEG_INIT_AUTODOCS_MS", dotenv, 1_500),
        login_stability_ms=_obter_int("SIEG_LOGIN_STABILITY_MS", dotenv, 1_500),
        modal_open_ms=_obter_int("SIEG_MODAL_OPEN_MS", dotenv, 1_000),
        type_select_ms=_obter_int("SIEG_TYPE_SELECT_MS", dotenv, 800),
        after_select_type_ms=_obter_int(
            "SIEG_AFTER_SELECT_TYPE_MS", dotenv, 1_200
        ),
        before_uf_ms=_obter_int("SIEG_BEFORE_UF_MS", dotenv, 500),
        after_uf_ms=_obter_int("SIEG_AFTER_UF_MS", dotenv, 2_000),
        after_cert_ms=_obter_int("SIEG_AFTER_CERT_MS", dotenv, 800),
        after_cnpj_ms=_obter_int("SIEG_AFTER_CNPJ_MS", dotenv, 800),
        after_nome_ms=_obter_int("SIEG_AFTER_NOME_MS", dotenv, 800),
        after_next_step_ms=_obter_int("SIEG_AFTER_NEXT_STEP_MS", dotenv, 1_200),
        after_checkbox_ms=_obter_int("SIEG_AFTER_CHECKBOX_MS", dotenv, 500),
        after_ie_ms=_obter_int("SIEG_AFTER_IE_MS", dotenv, 800),
        after_credential_ms=_obter_int(
            "SIEG_AFTER_CREDENTIAL_MS", dotenv, 1_200
        ),
        after_save_ms=_obter_int("SIEG_AFTER_SAVE_MS", dotenv, 4_000),
        post_save_load_timeout_ms=_obter_int(
            "SIEG_POST_SAVE_LOAD_TIMEOUT_MS", dotenv, 1_000
        ),
        post_save_ui_timeout_ms=_obter_int(
            "SIEG_POST_SAVE_UI_TIMEOUT_MS", dotenv, 500
        ),
    )

    logs_dir = _obter_path("LOGS_DIR", dotenv, "logs")
    evidence_dir = _obter_path(
        "EVIDENCIAS_DIR", dotenv, str(logs_dir / "evidencias")
    )
    return AppConfig(
        planilha_path=_obter_path("PLANILHA_PATH", dotenv, "data/empresas.xlsx"),
        chrome_profile_dir=_obter_path(
            "CHROME_PROFILE_DIR", dotenv, "data/chrome-profile"
        ),
        logs_dir=logs_dir,
        evidence_dir=evidence_dir,
        headless=_obter_bool("HEADLESS", dotenv, False),
        capture_error_evidence=_obter_bool(
            "CAPTURAR_EVIDENCIA_ERRO", dotenv, True
        ),
        capture_success_evidence=_obter_bool(
            "CAPTURAR_EVIDENCIA_SUCESSO", dotenv, False
        ),
        timings=timings,
    )
