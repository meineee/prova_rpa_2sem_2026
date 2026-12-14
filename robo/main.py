from __future__ import annotations

import logging
import sys
import time

from config import ErroConfiguracao, carregar_config
from config.settings import Config
from modules.estado import limpar_estado
from modules.etapas import COMANDOS, SEQUENCIA_TUDO
from modules.logger import configurar_logs

log = logging.getLogger("robo.main")

def rodar_etapa(nome: str, cfg: Config) -> bool:
    descricao, funcao = COMANDOS[nome]
    log.info("===== inicio: %s (%s) =====", nome, descricao)
    inicio = time.perf_counter()
    try:
        ok = funcao(cfg)
    except ErroConfiguracao as exc:
        log.error("%s: Configuração inválida: %s", nome, exc)
        ok = False
    except Exception as exc:
        log.error("%s: Falhou: %s: %s", nome, type(exc).__name__, exc)
        log.debug("detalhes", exc_info=True)
        ok = False
    log.info("===== Fim: %s -> %s (%.1fs) =====", nome, "OK" if ok else "FALHA", time.perf_counter() - inicio)
    return ok

def rodar_tudo(cfg: Config, limpar: bool) -> bool:
    if limpar:
        limpar_estado(cfg.ESTADO_DIR)
    resultados = {nome: rodar_etapa(nome, cfg) for nome in SEQUENCIA_TUDO}
    log.info("resumo: %s", {k: "OK" if v else "FALHA" for k, v in resultados.items()})
    return all(resultados.values())

def menu(cfg: Config) -> int:
    opcoes = list(COMANDOS) + ["tudo"]
    ultimo_ok = True
    while True:
        print("\nRobo Contas a Pagar - ContaFacil BPO")
        for i, nome in enumerate(opcoes, start=1):
            print(f"{i} - {COMANDOS[nome][0] if nome in COMANDOS else 'Executar tudo'}  [{nome}]")
        print("0 - Sair")
        try:
            escolha = input("Opção: ").strip()
        except EOFError:
            return 0 if ultimo_ok else 1
        if escolha == "0":
            print("Até logo!")
            return 0 if ultimo_ok else 1
        if not escolha.isdigit() or not 1 <= int(escolha) <= len(opcoes):
            print("Opção inválida.")
            continue
        nome = opcoes[int(escolha) - 1]
        ultimo_ok = rodar_tudo(cfg, limpar=False) if nome == "tudo" else rodar_etapa(nome, cfg)

def main(argv: list[str]) -> int:
    try:
        cfg = carregar_config()
    except ErroConfiguracao as exc:
        print(f"Configuração inválida: {exc}", file=sys.stderr)
        return 2
    configurar_logs(cfg.SAIDA_DIR / "logs", cfg.LOG_NIVEL)

    args = [a for a in argv if not a.startswith("--")]
    flags = {a for a in argv if a.startswith("--")}
    try:
        if not args:
            return menu(cfg)
        comando = args[0].lower()
        if comando == "tudo":
            return 0 if rodar_tudo(cfg, "--limpar-estado" in flags) else 1
        if comando in COMANDOS:
            if "--limpar-estado" in flags:
                limpar_estado(cfg.ESTADO_DIR)
            return 0 if rodar_etapa(comando, cfg) else 1
        print(f"Comando desconhecido: {comando}. Use: {', '.join(list(COMANDOS) + ['tudo'])}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        log.warning("Interrompido pelo usuário; O progresso ficou em estado/estado.json e poderá ser retomado")
        return 130

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))




