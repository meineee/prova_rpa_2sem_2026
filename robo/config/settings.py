from __future__ import annotations

import json
import os
from dataclasses import dataclass, fields
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

RAIZ_ROBO = Path(__file__).resolve().parent.parent

VERDADEIROS = {"1", "true", "t", "sim", "s", "yes", "y", "on"}
FALSOS = {"0", "false", "f", "nao", "não", "n", "no", "off", ""}

CENTROS_PADRAO = {
    "Tecnologia": "CC-100",
    "Limpeza": "CC-200",
    "Logistica": "CC-300",
    "Escritorio": "CC-400",
    "Marketing": "CC-500",
}

CAMPOS_SECRETOS = {"PORTAL_SENHA", "ERP_TOKEN", "SMTP_SENHA"}

class ErroConfiguracao(ValueError):
    """Variável do ambiente está ausente ou com valor inválido."""

# conversçao
def para_bool(valor: str, nome: str = "") -> bool:
    v = valor.strip().lower()
    if v in VERDADEIROS:
        return True
    if v in FALSOS:
        return False
    raise ErroConfiguracao(f"{nome}: Valor em booleano inválido {valor!r}")

def para_int(valor: str, nome: str = "") -> int:
    try:
        return int(valor.strip())
    except ValueError as exc:
        raise ErroConfiguracao(f"{nome}: Era esperado número inteiro, recebido {valor!r}") from exc

def para_float(valor: str, nome: str = "") -> float:
    try:
        return float(valor.strip().replace(",", "."))
    except ValueError as exc:
        raise ErroConfiguracao(f"{nome}: Era esperado um número, recebido {valor!r}") from exc

def para_caminho(valor: str) -> Path:
    p = Path(valor.strip()).expanduser()
    return p if p.is_absolute() else (RAIZ_ROBO / p).resolve()

def _ler(nome: str, padrao: str | None = None) -> str:
    valor = os.getenv(nome)
    if valor is None:
        return "" if padrao is None else padrao
    return valor

# dataclass
@dataclass(frozen=True)
class Config:
    BOT_NAME: str
    RA: str
    MAX_RETRIES: int
    TIMEOUT_SEGUNDOS: float
    MODO_PRODUCAO: bool
    LIMITE_ALCADA: float
    LIMITE_MARKETING: float
    WORKERS_ERP: int
    # caminhos
    DADOS_DIR: Path
    SAIDA_DIR: Path
    ESTADO_DIR: Path
    # sistema web
    BASE_URL: str
    PORTAL_USUARIO: str
    PORTAL_SENHA: str
    ERP_TOKEN: str
    NAVEGADOR: str
    CENTROS_CUSTO: dict
    # email
    SMTP_HOST: str
    SMTP_PORTA: int
    SMTP_TLS: bool
    SMTP_USUARIO: str
    SMTP_SENHA: str
    EMAIL_REMETENTE: str
    EMAIL_DESTINATARIO: str
    # comando desktop
    ERP_JANELA_TITULO: str
    PYAUTOGUI_PAUSA: float
    LOG_NIVEL: str

    @property
    def user_agent(self) -> str:
        return f"{self.BOT_NAME}/1.0 (RA {self.RA})"

    def exigir(self, *nomes: str) -> None:
        faltando = [n for n in nomes if not str(getattr(self, n)).strip()]
        if faltando:
            raise ErroConfiguracao("Configuração obrigatória ausente: " + ", ".join(faltando)
                                   + " (Defina no .env ou em variáveis de ambiente)")

    def como_linhas(self) -> list[tuple[str, str, str]]:
        linhas = []
        for f in fields(self):
            valor = getattr(self, f.name)
            exibir = "****" if f.name in CAMPOS_SECRETOS and valor else repr(valor)
            linhas.append((f.name, exibir, type(valor).__name__))
        return linhas

def carregar_config(arquivo_env: Path | None = None) -> Config:
    if load_dotenv is not None:
        load_dotenv(arquivo_env or RAIZ_ROBO / ".env", override=False)

    centros_txt = _ler("CENTROS_CUSTO", "")
    try:
        centros = json.loads(centros_txt) if centros_txt.strip() else dict(CENTROS_PADRAO)
    except json.JSONDecodeError as exc:
        raise ErroConfiguracao(f"CENTROS_CUSTO deve ser JSON: {exc}") from exc

    return Config(
        BOT_NAME=_ler("BOT_NAME", "ContaFacilBot").strip(),
        RA=_ler("RA", "").strip(),
        MAX_RETRIES=para_int(_ler("MAX_RETRIES", "4"), "MAX_RETRIES"),
        TIMEOUT_SEGUNDOS=para_float(_ler("TIMEOUT_SEGUNDOS", "15"), "TIMEOUT_SEGUNDOS"),
        MODO_PRODUCAO=para_bool(_ler("MODO_PRODUCAO", "false"), "MODO_PRODUCAO"),
        LIMITE_ALCADA=para_float(_ler("LIMITE_ALCADA", "10000.00"), "LIMITE_ALCADA"),
        LIMITE_MARKETING=para_float(_ler("LIMITE_MARKETING", "5000.00"), "LIMITE_MARKETING"),
        WORKERS_ERP=max(2, para_int(_ler("WORKERS_ERP", "3"), "WORKERS_ERP")),
        DADOS_DIR=para_caminho(_ler("DADOS_DIR", "../dados")),
        SAIDA_DIR=para_caminho(_ler("SAIDA_DIR", "saida")),
        ESTADO_DIR=para_caminho(_ler("ESTADO_DIR", "estado")),
        BASE_URL=_ler("BASE_URL", "http://localhost:8000").strip().rstrip("/"),
        PORTAL_USUARIO=_ler("PORTAL_USUARIO").strip(),
        PORTAL_SENHA=_ler("PORTAL_SENHA"),
        ERP_TOKEN=_ler("ERP_TOKEN").strip(),
        NAVEGADOR=_ler("NAVEGADOR", "chrome").strip().lower(),
        CENTROS_CUSTO=centros,
        SMTP_HOST=_ler("SMTP_HOST", "localhost").strip(),
        SMTP_PORTA=para_int(_ler("SMTP_PORTA", "1025"), "SMTP_PORTA"),
        SMTP_TLS=para_bool(_ler("SMTP_TLS", "false"), "SMTP_TLS"),
        SMTP_USUARIO=_ler("SMTP_USUARIO").strip(),
        SMTP_SENHA=_ler("SMTP_SENHA"),
        EMAIL_REMETENTE=_ler("EMAIL_REMETENTE", "robo@contafacil.local").strip(),
        EMAIL_DESTINATARIO=_ler("EMAIL_DESTINATARIO", "gestor@contafacil.local").strip(),
        ERP_JANELA_TITULO=_ler("ERP_JANELA_TITULO", "ERP Legado - Contas a Pagar"),
        PYAUTOGUI_PAUSA=para_float(_ler("PYAUTOGUI_PAUSA", "0.15"), "PYAUTOGUI_PAUSA"),
        LOG_NIVEL=_ler("LOG_NIVEL", "INFO").strip().upper(),
    )




