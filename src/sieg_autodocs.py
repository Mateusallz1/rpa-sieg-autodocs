from playwright.sync_api import Page, TimeoutError as PWTimeout

from .modelos import Empresa, Status

URL_HUB = "https://hub.sieg.com"
URL_AUTODOCS = "https://hub.sieg.com/AutoDocs/Home"

UF_PI = "22"
TIPO_INTEGRACAO_ESTADUAL = "13"


class CadastroError(Exception):
    pass


def _resetar_pagina(page: Page) -> None:
    page.goto(URL_HUB, wait_until="load", timeout=60_000)
    page.wait_for_timeout(1_000)
    page.goto(URL_AUTODOCS, wait_until="load", timeout=60_000)
    # Pausa extra para o Angular terminar de inicializar o componente
    page.wait_for_timeout(1_500)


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


def _aguardar_login(page: Page, timeout_ms: int = 60_000) -> None:
    """Garante que estamos na tela do AutoDocs autenticada e visualmente estável."""
    try:
        page.wait_for_selector(
            "#btnAddAutomation", state="visible", timeout=timeout_ms
        )
        # Pausa de estabilização: garante que o Angular terminou de renderizar
        # o restante da página além do botão
        page.wait_for_timeout(1_500)
    except PWTimeout as e:
        url_atual = page.url
        raise CadastroError(
            f"Tela do AutoDocs não carregou (URL atual: {url_atual}). "
            "Provavelmente o login expirou — rode 'uv run python main.py --login' "
            "para autenticar."
        ) from e


def fazer_login_interativo(page: Page, timeout_minutos: int = 5) -> None:
    """Abre o SIEG HUB e espera o usuário fazer login manualmente."""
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


def cadastrar_empresa(page: Page, empresa: Empresa, on_status=None) -> Status:
    """Executa o ciclo completo de cadastro para uma empresa no AutoDocs."""
    def emitir(status: Status, detalhe: str = "") -> None:
        if on_status:
            on_status(status, detalhe)

    emitir(Status.LENDO, "abrindo AutoDocs")
    _resetar_pagina(page)
    _aguardar_login(page)

    emitir(Status.CADASTRANDO, "abrindo modal")
    page.locator("#btnAddAutomation").click()
    page.wait_for_selector("#ddlConsultAutomationType", state="visible", timeout=15_000)
    page.wait_for_timeout(1_000)

    emitir(Status.CADASTRANDO, "tipo Integração Estadual")
    _set_val(page, "#ddlConsultAutomationType", TIPO_INTEGRACAO_ESTADUAL)
    page.wait_for_timeout(800)
    page.evaluate(
        """() => {
            const btn = Array.from(
                document.querySelectorAll('#modalAutomationType .btn')
            ).find(b => b.innerText.trim() === 'Selecionar');
            if (!btn) throw new Error('Botão Selecionar não encontrado');
            btn.click();
        }"""
    )
    page.wait_for_timeout(1_200)

    page.wait_for_selector("#ddlConsultAutomationUfState", state="visible", timeout=15_000)
    page.wait_for_timeout(500)
    emitir(Status.CADASTRANDO, "UF=PI")
    _set_val(page, "#ddlConsultAutomationUfState", UF_PI)

    # O Angular precisa buscar os certificados disponíveis para a UF selecionada
    page.wait_for_timeout(2_000)

    emitir(Status.CADASTRANDO, "certificado")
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
    page.wait_for_timeout(800)

    emitir(Status.CADASTRANDO, "CNPJ e Razão Social")
    _set_val(page, "#txtCnpjCompanyState", empresa.cnpj_limpo)
    page.wait_for_timeout(800)
    _set_val(page, "#txtNameCompanyState", empresa.nome)
    page.wait_for_timeout(800)

    emitir(Status.CADASTRANDO, "próxima etapa")
    _click_js(page, "#btnNextStepState")
    page.wait_for_selector("#cbkDownloadNfe", state="attached", timeout=15_000)
    page.wait_for_timeout(1_200)

    _marcar_checkbox(page, "#cbkDownloadNfe")
    page.wait_for_timeout(500)
    _marcar_checkbox(page, "#cbkDownloadNfce")
    page.wait_for_timeout(500)

    emitir(Status.CADASTRANDO, "Inscrição Estadual")
    _set_val(page, "#txtAutomationInscEstadual", empresa.ie)
    page.wait_for_timeout(800)

    emitir(Status.CADASTRANDO, "credencial")
    page.evaluate(
        """() => {
            const els = document.querySelectorAll(
                '#modalAddAutomationStateIntegration .btn-outline-primary'
            );
            if (!els.length) throw new Error('Botão de credencial não encontrado');
            els[els.length - 1].click();
        }"""
    )
    page.wait_for_timeout(1_200)

    emitir(Status.CADASTRANDO, "salvando")
    _click_js(page, "#btnAddAutomationStateIntegration")

    # Aguarda o SIEG processar e confirmar antes de avançar
    page.wait_for_timeout(4_000)
    return Status.OK
