from dataclasses import dataclass
from enum import Enum


class Status(str, Enum):
    LENDO = "LENDO"
    JA_CADASTRADO = "JÁ CADASTRADO"
    PULADO_MA = "PULADO (MA)"
    PULADO_UF = "PULADO (UF≠PI)"
    PULADO_DADOS = "PULADO (dados ausentes)"
    CADASTRANDO = "CADASTRANDO"
    OK = "OK"
    SEM_CERT = "SEM CERTIFICADO"
    ERRO = "ERRO"
    ABORTADO = "ABORTADO"


@dataclass
class Empresa:
    nome: str
    uf: str
    cnpj: str
    ie: str

    @property
    def cnpj_limpo(self) -> str:
        return "".join(c for c in self.cnpj if c.isdigit())

    @property
    def cert_id(self) -> str:
        return f"8159-{self.cnpj_limpo}"


@dataclass
class Resultado:
    empresa: Empresa
    status: Status
    detalhe: str = ""
