"""
Ponto de entrada do Rezistro.

Exemplos:
    python run.py
    python run.py lastfm_recent
    python run.py --list
"""

import argparse
import importlib
import os
import sys
import traceback
from pathlib import Path

from core.console import (
    blank,
    error,
    header,
    info,
    separator,
    success,
    warning,
)


from core.source_health import SourceDegraded


SOURCES_DIR = Path("sources")


def listar_modulos():
    if not SOURCES_DIR.exists():
        return []

    modulos = []

    for arquivo in SOURCES_DIR.glob("*.py"):
        if arquivo.stem.startswith("__"):
            continue

        modulos.append(arquivo.stem)

    return sorted(modulos)


def executar(nome):
    try:
        modulo = importlib.import_module(f"sources.{nome}")

        if not hasattr(modulo, "run"):
            warning(f"{nome} nao possui funcao run().")
            return "falha", "Modulo sem funcao run().", None

        modulo.run()
        return "concluido", "", None

    except SourceDegraded as exc:
        warning(f"{nome} degradado: {exc}")
        return "degradado", str(exc), exc.group

    except Exception:
        error(f"Falha em '{nome}'")
        print()
        traceback.print_exc()
        return "falha", "Erro inesperado; consulte o log.", None


def selecionar_modulos(nome):
    modulos = listar_modulos()

    if not nome:
        return modulos

    nomes = nome if isinstance(nome, list) else [nome]
    invalidos = [item for item in nomes if item not in modulos]

    if invalidos:
        error(f"Modulo nao encontrado: {', '.join(invalidos)}")
        info("Use python run.py --list para ver os nomes disponiveis.")
        return []

    return nomes


def parse_args():
    parser = argparse.ArgumentParser(
        description="Executa os monitores do Rezistro."
    )
    parser.add_argument(
        "modulo",
        nargs="*",
        help="Um ou mais modulos em sources. Exemplo: lastfm_recent serializd",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="Mostra os modulos disponiveis e sai.",
    )

    parser.add_argument(
        "--allow-degraded",
        action="store_true",
        help="Permite fontes externas conhecidas como degradadas sem ocultar falhas internas.",
    )

    return parser.parse_args()


def main():
    args = parse_args()

    header("Rezistro")

    modulos = listar_modulos()

    if args.list:
        if not modulos:
            warning("Nenhum modulo encontrado.")
            return

        info("Modulos disponiveis:")

        for nome in modulos:
            print(f"- {nome}")

        return

    escolhidos = selecionar_modulos(args.modulo or None)

    if not escolhidos:
        warning("Nada para executar.")
        sys.exit(2)

    info(f"{len(escolhidos)} modulo(s) selecionado(s).")
    blank()

    resultados = []
    grupos_bloqueados = {}

    for nome in escolhidos:
        separator()
        info(f"Executando: {nome}")

        grupo = "aoty" if nome.startswith("aoty_") else None
        if grupo and grupo in grupos_bloqueados:
            estado, detalhe = "degradado", grupos_bloqueados[grupo]
            warning(f"{nome} degradado: consulta suspensa nesta rodada; {detalhe}")
        else:
            estado, detalhe, grupo_bloqueado = executar(nome)
            if grupo_bloqueado:
                grupos_bloqueados[grupo_bloqueado] = detalhe
            if estado == "concluido":
                success(f"{nome} finalizado.")

        resultados.append((nome, estado, detalhe))

        blank()

    separator()
    print()
    print("Resumo")
    sucessos = sum(estado == "concluido" for _, estado, _ in resultados)
    degradados = sum(estado == "degradado" for _, estado, _ in resultados)
    falhas = sum(estado == "falha" for _, estado, _ in resultados)
    print(f"Concluidos: {sucessos}")
    print(f"Degradados: {degradados}")
    print(f"Falhas  : {falhas}")
    print(f"Total     : {len(escolhidos)}")
    for nome, estado, detalhe in resultados:
        print(f"{nome}: {estado}" + (f" - {detalhe}" if detalhe else ""))

    # Resumo visivel mesmo quando o job termina sem falha interna.
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write("### Saude dos modulos do Registra!\n\n")
            file.write("Concluido significa que o modulo retornou sem excecao; "
                       "nao comprova que uma fonte tenha dados.\n\n")
            file.write("| Modulo | Estado | Detalhe |\n|---|---|---|\n")
            for nome, estado, detalhe in resultados:
                detalhe = detalhe.replace("|", "/").replace("\n", " ")
                file.write(f"| {nome} | {estado} | {detalhe} |\n")
            file.write("\n")

    if falhas or (degradados and not args.allow_degraded):
        sys.exit(1)


if __name__ == "__main__":
    main()
