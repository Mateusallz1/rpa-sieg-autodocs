from contextlib import contextmanager
from logging import Logger
from time import perf_counter

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, TimeoutError as PWTimeout

from .config import AppConfig, TimingConfig
from .evidencias import capturar_evidencias
from .modelos import Empresa, Status

URL_HUB = "https://hub.sieg.com"
URL_AUTODOCS = "https://hub.sieg.com/AutoDocs/Home"

UF_PI = "22"
TIPO_INTEGRACAO_ESTADUAL = "13"
TOAST_ERRO_SALVAR_IGNORAVEL = "Erro ao Salvar Automação!"


class CadastroError(Exception):
    pass


def _toast_textos_visiveis(page: Page) -> list[str]:
    textos = page.evaluate(
        """() => {
            const seletores = [
                '#toast-container .toast',
                '.toast',
                '.toast-message',
                '.toast-title',
                '.alert',
                '.notification',
                '.swal2-popup',
            ];
            const vistos = new Set();
            const textos = [];
            for (const seletor of seletores) {
                for (const el of document.querySelectorAll(seletor)) {
                    const style = window.getComputedStyle(el);
                    const texto = (el.innerText || el.textContent || '').trim();
                    if (!texto) continue;
                    if (style.display === 'none' || style.visibility === 'hidden') continue;
                    if (el.offsetParent === null && style.position !== 'fixed') continue;
                    if (vistos.has(texto)) continue;
                    vistos.add(texto);
                    textos.push(texto.replace(/\\s+/g, ' '));
                }
            }
            return textos;
        }"""
    )
    return [texto.strip() for texto in textos if texto.strip()]


def _visivel(page: Page, seletor: str, timeout_ms: int) -> bool:
    try:
        return page.locator(seletor).first.is_visible(timeout=timeout_ms)
    except (PWTimeout, PlaywrightError):
        return False


def _registrar_confirmacao_pos_save(
    page: Page,
    empresa: Empresa,
    logger: Logger | None,
    timings: TimingConfig,
) -> None:
    if logger is None:
        return

    try:
        page.wait_for_load_state(
            "domcontentloaded",
            timeout=timings.post_save_load_timeout_ms,
        )
    except (PWTimeout, PlaywrightError):
        pass

    modal_visivel = _visivel(
        page,
        "#modalAddAutomationStateIntegration",
        timings.post_save_ui_timeout_ms,
    )
    botao_add_visivel = _visivel(
        page,
        "#btnAddAutomation",
        timings.post_save_ui_timeout_ms,
    )
    try:
        toast_textos = _toast_textos_visiveis(page)
    except PlaywrightError:
        toast_textos = []

    toasts_ignoraveis = [
        texto for texto in toast_textos if TOAST_ERRO_SALVAR_IGNORAVEL in texto
    ]
    toasts_relevantes = [
        texto for texto in toast_textos if texto not in toasts_ignoraveis
    ]

    sinais_positivos: list[str] = []
    sinais_alerta: list[str] = []

    if page.url.startswith(URL_AUTODOCS):
        sinais_positivos.append("url_autodocs")
    else:
        sinais_alerta.append(f"url_inesperada={page.url}")

    if botao_add_visivel:
        sinais_positivos.append("botao_add_visivel")
    else:
        sinais_alerta.append("botao_add_nao_visivel")

    if modal_visivel:
        sinais_alerta.append("modal_ainda_visivel")
    else:
        sinais_positivos.append("modal_fechado")

    if toasts_ignoraveis:
        sinais_positivos.append("toast_erro_salvar_ignorado")

    if toasts_relevantes:
        sinais_alerta.append(f"toasts={toasts_relevantes}")

    status_confirmacao = "forte" if not sinais_alerta else "inconclusiva"
    logger.info(
        "[CONFIRMACAO] %s | status=%s | positivos=%s | alertas=%s",
        empresa.cnpj_limpo or empresa.cnpj,
        status_confirmacao,
        ", ".join(sinais_positivos) if sinais_positivos else "nenhum",
        ", ".join(sinais_alerta) if sinais_alerta else "nenhum",
    )


@contextmanager
def _medir_etapa(
    logger: Logger | None,
    empresa: Empresa,
    etapa: str,
):
    inicio = perf_counter()
    try:
        yield
    finally:
        if logger:
            logger.info(
                "[TELEMETRIA] %s | %s | %.2fs",
                empresa.cnpj_limpo or empresa.cnpj,
                etapa,
                perf_counter() - inicio,
            )


def _resetar_pagina(page: Page, timings: TimingConfig) -> None:
    page.goto(URL_HUB, wait_until="load", timeout=60_000)
    page.wait_for_timeout(timings.reset_hub_ms)
    page.goto(URL_AUTODOCS, wait_until="load", timeout=60_000)
    # Pausa extra para o Angular terminar de inicializar o componente
    page.wait_for_timeout(timings.autodocs_init_ms)


def _click_js(page: Page, seletor: str) -> None:
    """Click via JS — bypassa checagens de visibilidade do Playwright."""
    page.evaluate(
        """(sel) => {
            const el = document.querySelector(sel);
            if (!el) throw new Error('Elemento não encontrado: ' + sel);
            el.click();
        }""",
        seletor,
    )


def _marcar_checkbox(page: Page, seletor: str) -> None:
    """Marca checkbox se ainda não estiver marcado, via JS."""
    page.evaluate(
        """(sel) => {
            const el = document.querySelector(sel);
            if (!el) throw new Error('Checkbox não encontrado: ' + sel);
            if (!el.checked) el.click();
        }""",
        seletor,
    )


def _set_val(page: Page, seletor: str, valor: str) -> None:
    """Replica o setVal do guia: atribuição direta + dispatchEvent.

    Necessário porque o Angular do SIEG mantém campos no DOM mas com
    visibility=hidden até o passo anterior estar válido.
    """
    page.evaluate(
        """([sel, val]) => {
            const el = document.querySelector(sel);
            if (!el) throw new Error('Elemento não encontrado: ' + sel);
            el.value = val;
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
        }""",
        [seletor, valor],
    )


def _aguardar_login(
    page: Page,
    timeout_ms: int = 60_000,
    stability_wait_ms: int = 1_500,
) -> None:
    """Garante que estamos na tela do AutoDocs autenticada e visualmente estável."""
    try:
        page.wait_for_selector(
            "#btnAddAutomation", state="visible", timeout=timeout_ms
        )
        # Pausa de estabilização: garante que o Angular terminou de renderizar
        # o restante da página além do botão
        page.wait_for_timeout(stability_wait_ms)
    except PWTimeout as e:
        url_atual = page.url
        raise CadastroError(
            f"Tela do AutoDocs não carregou (URL atual: {url_atual}). "
            "Provavelmente o login expirou — rode 'uv run python main.py --login' "
            "para autenticar."
        ) from e


def fazer_login_interativo(
    page: Page,
    timeout_minutos: int = 5,
    timings: TimingConfig | None = None,
) -> None:
    """Abre o SIEG HUB e espera o usuário fazer login manualmente."""
    timings = timings or TimingConfig()
    page.goto(URL_HUB, wait_until="domcontentloaded")
    print(
        "\n[LOGIN] Faça login manualmente na janela do Chrome.\n"
        f"        Aguardando até {timeout_minutos} minutos...\n"
        "        (a sessão será salva automaticamente no perfil dedicado)"
    )
    page.goto(URL_AUTODOCS, wait_until="domcontentloaded")
    page.wait_for_selector(
        "#btnAddAutomation",
        state="visible",
        timeout=timeout_minutos * 60_000,
    )
    page.wait_for_timeout(timings.login_stability_ms)
    print("[LOGIN] Sessão autenticada. Perfil salvo.")


def _fechar_modal_silencioso(page: Page) -> None:
    for seletor in (
        "#modalAddAutomationStateIntegration .close",
        "#modalAutomationType .close",
    ):
        try:
            botao = page.locator(seletor).first
            if botao.is_visible(timeout=1_000):
                botao.click()
        except PWTimeout:
            continue


def cadastrar_empresa(
    page: Page,
    empresa: Empresa,
    on_status=None,
    logger: Logger | None = None,
    config: AppConfig | None = None,
) -> Status:
    """Executa o ciclo completo de cadastro para uma empresa no AutoDocs."""
    timings = config.timings if config else TimingConfig()

    def emitir(status: Status, detalhe: str = "") -> None:
        if on_status:
            on_status(status, detalhe)

    inicio_total = perf_counter()
    try:
        emitir(Status.LENDO, "abrindo AutoDocs")
        with _medir_etapa(logger, empresa, "abrir_autodocs"):
            _resetar_pagina(page, timings)
            _aguardar_login(
                page,
                stability_wait_ms=timings.login_stability_ms,
            )

        emitir(Status.CADASTRANDO, "abrindo modal")
        with _medir_etapa(logger, empresa, "abrir_modal"):
            page.locator("#btnAddAutomation").click()
            page.wait_for_selector(
                "#ddlConsultAutomationType",
                state="visible",
                timeout=15_000,
            )
            page.wait_for_timeout(timings.modal_open_ms)

        emitir(Status.CADASTRANDO, "tipo Integração Estadual")
        with _medir_etapa(logger, empresa, "selecionar_tipo"):
            _set_val(page, "#ddlConsultAutomationType", TIPO_INTEGRACAO_ESTADUAL)
            page.wait_for_timeout(timings.type_select_ms)
            page.evaluate(
                """() => {
                    const btn = Array.from(
                        document.querySelectorAll('#modalAutomationType .btn')
                    ).find(b => b.innerText.trim() === 'Selecionar');
                    if (!btn) throw new Error('Botão Selecionar não encontrado');
                    btn.click();
                }"""
            )
            page.wait_for_timeout(timings.after_select_type_ms)

        with _medir_etapa(logger, empresa, "selecionar_uf"):
            page.wait_for_selector(
                "#ddlConsultAutomationUfState",
                state="visible",
                timeout=15_000,
            )
            page.wait_for_timeout(timings.before_uf_ms)
            emitir(Status.CADASTRANDO, "UF=PI")
            _set_val(page, "#ddlConsultAutomationUfState", UF_PI)

            # O Angular precisa buscar os certificados disponíveis para a UF selecionada
            page.wait_for_timeout(timings.after_uf_ms)

        emitir(Status.CADASTRANDO, "certificado")
        with _medir_etapa(logger, empresa, "selecionar_certificado"):
            valores_disp = page.evaluate(
                """() => {
                    const el = document.querySelector('#ddlAutomationCertificateHub');
                    return el ? Array.from(el.options).map(o => o.value) : [];
                }"""
            )
            if empresa.cert_id not in valores_disp:
                _fechar_modal_silencioso(page)
                return Status.SEM_CERT
            _set_val(page, "#ddlAutomationCertificateHub", empresa.cert_id)
            page.wait_for_timeout(timings.after_cert_ms)

        emitir(Status.CADASTRANDO, "CNPJ e Razão Social")
        with _medir_etapa(logger, empresa, "preencher_dados_basicos"):
            _set_val(page, "#txtCnpjCompanyState", empresa.cnpj_limpo)
            page.wait_for_timeout(timings.after_cnpj_ms)
            _set_val(page, "#txtNameCompanyState", empresa.nome)
            page.wait_for_timeout(timings.after_nome_ms)

        emitir(Status.CADASTRANDO, "próxima etapa")
        with _medir_etapa(logger, empresa, "avancar_para_detalhes"):
            _click_js(page, "#btnNextStepState")
            page.wait_for_selector(
                "#cbkDownloadNfe",
                state="attached",
                timeout=15_000,
            )
            page.wait_for_timeout(timings.after_next_step_ms)

            _marcar_checkbox(page, "#cbkDownloadNfe")
            page.wait_for_timeout(timings.after_checkbox_ms)
            _marcar_checkbox(page, "#cbkDownloadNfce")
            page.wait_for_timeout(timings.after_checkbox_ms)

        emitir(Status.CADASTRANDO, "Inscrição Estadual")
        with _medir_etapa(logger, empresa, "preencher_inscricao_estadual"):
            _set_val(page, "#txtAutomationInscEstadual", empresa.ie)
            page.wait_for_timeout(timings.after_ie_ms)

        emitir(Status.CADASTRANDO, "credencial")
        with _medir_etapa(logger, empresa, "confirmar_credencial"):
            page.evaluate(
                """() => {
                    const els = document.querySelectorAll(
                        '#modalAddAutomationStateIntegration .btn-outline-primary'
                    );
                    if (!els.length) throw new Error('Botão de credencial não encontrado');
                    els[els.length - 1].click();
                }"""
            )
            page.wait_for_timeout(timings.after_credential_ms)

        emitir(Status.CADASTRANDO, "salvando")
        with _medir_etapa(logger, empresa, "salvar"):
            _click_js(page, "#btnAddAutomationStateIntegration")

            # Aguarda o SIEG processar e confirmar antes de avançar
            page.wait_for_timeout(timings.after_save_ms)
            _registrar_confirmacao_pos_save(page, empresa, logger, timings)
            if config and config.capture_success_evidence:
                capturar_evidencias(
                    page=page,
                    empresa=empresa,
                    motivo="salvamento-ok",
                    dir_base=config.evidence_dir,
                    logger=logger,
                )
        return Status.OK
    finally:
        if logger:
            logger.info(
                "[TELEMETRIA] %s | total_cadastro | %.2fs",
                empresa.cnpj_limpo or empresa.cnpj,
                perf_counter() - inicio_total,
            )
