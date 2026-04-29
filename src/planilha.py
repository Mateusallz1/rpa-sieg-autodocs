from pathlib import Path
import pandas as pd

from .modelos import Empresa


COLUNAS_ESPERADAS = {"EMPRESAS", "UF", "CNPJ", "IE"}


def carregar_empresas(caminho: Path) -> list[Empresa]:
    if not caminho.exists():
        raise FileNotFoundError(f"Planilha não encontrada: {caminho}")

    sufixo = caminho.suffix.lower()
    if sufixo in {".xlsx", ".xls"}:
        df = pd.read_excel(caminho, dtype=str)
    elif sufixo == ".csv":
        df = pd.read_csv(caminho, sep=";", dtype=str)
    else:
        raise ValueError(f"Formato não suportado: {sufixo}")

    df.columns = [c.strip().upper() for c in df.columns]
    faltando = COLUNAS_ESPERADAS - set(df.columns)
    if faltando:
        raise ValueError(
            f"Colunas faltando na planilha: {faltando}. "
            f"Esperado: {COLUNAS_ESPERADAS}"
        )

    df = df.fillna("")
    empresas: list[Empresa] = []
    for _, row in df.iterrows():
        empresas.append(
            Empresa(
                nome=str(row["EMPRESAS"]).strip(),
                uf=str(row["UF"]).strip().upper(),
                cnpj=str(row["CNPJ"]).strip(),
                ie=str(row["IE"]).strip(),
            )
        )
    return empresas
