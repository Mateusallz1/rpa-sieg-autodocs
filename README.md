# RPA SIEG AutoDocs — Cadastro de Empresas (PI)

Automação de cadastro em lote de empresas no módulo **AutoDocs** do **SIEG HUB**, modalidade **Integração Estadual do Piauí (PI)**.

Construído em **Python 3.13 + Playwright**
---

## Por que este script foi criado

O SIEG HUB oferece o módulo AutoDocs para automatizar a busca e download de documentos fiscais estaduais (NF-e, NFC-e) diretamente dos portais das Secretarias de Fazenda. Para cada empresa cliente, é necessário cadastrar individualmente uma "Integração Estadual" no sistema, preenchendo tipo de automação, UF, certificado digital, CNPJ, razão social e inscrição estadual.

Com um volume crescente de clientes no Piauí, esse processo feito manualmente tornou-se inviável: cada cadastro exige cerca de 10 cliques e preenchimentos numa interface Angular que recarrega a cada etapa, levando entre 2 e 4 minutos por empresa. Para um lote de 50 empresas, isso representa mais de 3 horas de trabalho repetitivo, sujeito a erros humanos e interrupções.

Este RPA replica fielmente o fluxo manual — incluindo os eventos JavaScript que o Angular exige para detectar mudanças de valor — e processa o lote de forma sequencial, com cadência segura entre as etapas, respeitando o comportamento instável do sistema em ambiente de produção (beta).

---

## Pré-requisitos

- Python **3.13+**
- [uv](https://github.com/astral-sh/uv) (gerenciador de pacotes)
- Google Chrome instalado
- Acesso ao SIEG HUB com certificados das empresas já importados (formato `8159-{CNPJ}`)

---

## Setup

```bash
# 1. Instalar dependências
uv sync

# 2. Instalar o navegador Playwright (apenas na primeira vez)
uv run playwright install chrome

# 3. Colocar a planilha de entrada em data/empresas.xlsx
#    Colunas obrigatórias: EMPRESAS | UF | CNPJ | IE
```

### Formato da planilha

| EMPRESAS | UF | CNPJ | IE |
|---|---|---|---|
| EMPRESA EXEMPLO LTDA | PI | 12345678000100 | 123456789 |
| OUTRA EMPRESA SA | MA | 98765432000100 | 987654321 |

- **EMPRESAS**: razão social
- **UF**: sigla do estado — apenas **PI** é processado; demais ficam como `PULADO`
- **CNPJ**: com ou sem máscara (limpo automaticamente)
- **IE**: inscrição estadual

---

## Uso

### Primeira execução — autenticação

O script usa um perfil dedicado do Chrome (`data/chrome-profile/`) separado do perfil pessoal. Na primeira rodada, autentique-se manualmente:

```bash
uv run python main.py --login
```

O Chrome abre, você faz login no SIEG HUB normalmente e a sessão fica salva. Nas próximas execuções o login é automático.

### Rodando o lote

```bash
# Planilha padrão: data/empresas.xlsx
uv run python main.py

# Planilha customizada
uv run python main.py data/outro-lote.xlsx
```

### Saída no terminal

Cada empresa tem uma linha viva que atualiza em tempo real:

```
[  3/47]  12345678000100        EMPRESA EXEMPLO LTDA              CADASTRANDO · UF=PI
[  3/47]  12345678000100        EMPRESA EXEMPLO LTDA              OK
[  4/47]  98765432000100        OUTRA EMPRESA SA                  PULADO (MA)
```

Ao final, um resumo completo com totais e listagem por status:

```
====================================================================
  RESUMO FINAL
====================================================================

  CADASTRADAS COM SUCESSO (38)
  ----------------------------------------------------------------
    12345678000100        EMPRESA EXEMPLO LTDA
    ...

  SEM CERTIFICADO (5)
  ----------------------------------------------------------------
    ...

====================================================================
  Total processado: 47   |   OK: 38   |   Pendentes: 9
====================================================================
```

### Estados possíveis

| Estado | Significado |
|---|---|
| `CADASTRANDO` | preenchendo o formulário no SIEG |
| `OK` | cadastro concluído com sucesso |
| `SEM CERTIFICADO` | certificado `8159-{CNPJ}` não importado no HUB |
| `PULADO (MA)` | Maranhão — requer upload manual de certificado |
| `PULADO (UF≠PI)` | UF fora do escopo deste RPA |
| `PULADO (dados ausentes)` | CNPJ ou razão social em branco na planilha |
| `ABORTADO` | browser foi fechado durante a execução |
| `ERRO` | falha inesperada — ver log para detalhes |

---

## Estrutura do projeto

```
rpa-sieg-autodocs/
├── main.py                    # CLI — orquestra o lote
├── src/
│   ├── modelos.py             # Empresa, Resultado, Status
│   ├── planilha.py            # leitura xlsx/csv com pandas
│   ├── browser.py             # perfil persistente do Chrome
│   ├── saida.py               # status-line colorido + logger
│   └── sieg_autodocs.py       # fluxo de cadastro com Playwright
├── data/
│   ├── empresas.xlsx          # planilha de entrada (não versionada)
│   └── chrome-profile/        # sessão do Chrome (não versionada)
└── logs/
    └── run-YYYYMMDD-HHMMSS.log
```

---

## Logs

Cada execução gera `logs/run-YYYYMMDD-HHMMSS.log` com timestamp por evento, CNPJ, nome e stack trace completo em caso de erro.

Os logs **contêm dados reais de clientes**. Tratar como confidencial — nunca versionar.

---

## Segurança e dados sensíveis

Os itens abaixo estão no `.gitignore` e **nunca devem ser commitados**:

| Item | Motivo |
|---|---|
| `data/chrome-profile/` | cookies de sessão e credenciais salvas |
| `data/empresas.*` | CNPJs, IEs e razões sociais de clientes |
| `logs/` | logs com dados reais de operação |
| `.env`, `*.pem`, `*.pfx` | segredos e certificados |

---

## Solução de problemas

**Login expirou / "Tela do AutoDocs não carregou"**
→ Rode `uv run python main.py --login` para reautenticar.

**`SEM CERTIFICADO` em empresa que deveria ter**
→ O certificado `8159-{CNPJ}` não está importado no SIEG HUB. Importe e reprocesse.

**Browser fechado no meio do lote**
→ As empresas não processadas aparecem como `ABORTADO` no sumário. Rode novamente com o mesmo arquivo.

**Toast "Erro ao Salvar Automação!" no SIEG**
→ Bug conhecido do sistema (beta). O cadastro é processado normalmente — ignorar.

**Erros de timeout ou seletor não encontrado**
→ O SIEG pode ter atualizado a interface. Verificar o log e ajustar seletores em [src/sieg_autodocs.py](src/sieg_autodocs.py).

---
