"""Valida soluções em JSON (formato de resultados/solucoes/) contra as instâncias CSV.

O CSV de cada JSON é achado pelo campo `instancia` em data/instancias/ e
data/instancias/teste/.

Serve para qualquer método (Gurobi, SCIP, SA, guloso...). Para a validação ser
independente do que está sendo validado, este módulo não importa nada de bpp.modelo
nem de bpp.heuristica: lê o CSV com o módulo csv e tem a própria tabela de tipos.

    bpp-validador                                          # resultados/solucoes/ (com subpastas)
    bpp-validador resultados/solucoes/instancia_50_vms__scip.json
    bpp-validador resultados/solucoes/reforcos resultados/teste/solucoes

Sai com código 1 se alguma solução for inválida.
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from bpp.dados.azure import RAW_DIR, garantir_csv

TOL = 1e-6
# tabela do enunciado, repetida de propósito (não importar de bpp.modelo):
# tipo -> (nome, núcleos, GB, custo)
TIPOS = {1: ("Uso geral", 64, 256, 100), 2: ("Memória", 64, 512, 140),
         3: ("Computação", 128, 256, 120)}
# faixas abertas do vmtable, com o mesmo valor adotado na geração das instâncias
FAIXAS_ABERTAS = {">24": 32.0, ">64": 128.0}
# uma VM: (id, núcleos, GB); a lista tem uma entrada por linha do CSV
VM = tuple[str, float, float]
PADRAO_JSONS = "resultados/solucoes"
INST_DIRS = ["data/instancias", "data/instancias/teste"]


@dataclass
class Relatorio:
    arquivo: str
    instancia: str = ""
    metodo: str = ""
    custo_declarado: float | None = None
    custo_calculado: float | None = None
    servidores: int = 0
    erros: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def valida(self) -> bool:
        return not self.erros


def _coluna(cab: list[str], escolhida: str | None, trechos: tuple[str, ...]) -> str:
    if escolhida:
        if escolhida not in cab:
            raise KeyError(f"coluna {escolhida!r} não existe em {cab}")
        return escolhida
    for c in cab:
        if any(t in c.lower() for t in trechos):
            return c
    raise KeyError(f"nenhuma coluna contém {trechos} em {cab}")


def _valor(v: str) -> float:
    v = v.strip()
    return FAIXAS_ABERTAS[v] if v in FAIXAS_ABERTAS else float(v)


def ler_vms(caminho: str | Path, col_id: str | None = None, col_cpu: str | None = None,
            col_ram: str | None = None) -> list[VM]:
    with open(caminho, newline="", encoding="utf-8") as f:
        leitor = csv.DictReader(f)
        cab = leitor.fieldnames or []
        c_id = col_id or cab[0]
        c_cpu = _coluna(cab, col_cpu, ("core", "cpu"))
        c_ram = _coluna(cab, col_ram, ("mem", "ram"))
        return [(str(r[c_id]), _valor(r[c_cpu]), _valor(r[c_ram])) for r in leitor]


def validar(sol: dict, vms: list[VM], arquivo: str = "") -> Relatorio:
    rel = Relatorio(arquivo, str(sol.get("instancia", "")), str(sol.get("metodo", "")))
    servidores = sol.get("servidores")
    if not isinstance(servidores, list):
        rel.erros.append("campo 'servidores' ausente ou não é uma lista")
        return rel
    rel.servidores = len(servidores)

    # multiplicidade por id: um id repetido no CSV deve aparecer o mesmo nº de vezes
    esperado = Counter(vm for vm, _, _ in vms)
    atributos: dict[str, tuple[float, float]] = {}
    for vm, c, r in vms:
        atributos.setdefault(vm, (c, r))
    alocado: Counter[str] = Counter()

    custo = 0.0
    for pos, s in enumerate(servidores):
        nome = f"servidor {s.get('id', pos)!s}" if isinstance(s, dict) else f"servidor {pos}"
        if not isinstance(s, dict) or not isinstance(s.get("vms"), list):
            rel.erros.append(f"{nome}: sem lista 'vms'")
            continue
        k = s.get("tipo")
        if k not in TIPOS:
            rel.erros.append(f"{nome}: tipo {k!r} inválido (válidos: {sorted(TIPOS)})")
            continue
        nome_tipo, cap_cpu, cap_ram, preco = TIPOS[k]
        custo += preco
        if "nome_tipo" in s and s["nome_tipo"] != nome_tipo:
            rel.avisos.append(f"{nome}: nome_tipo {s['nome_tipo']!r} != {nome_tipo!r} (tipo {k})")
        if not s["vms"]:
            rel.avisos.append(f"{nome}: ligado sem VMs (custo {preco} desnecessário)")

        cpu = ram = 0.0
        for vm in map(str, s["vms"]):
            alocado[vm] += 1
            if vm not in atributos:
                rel.erros.append(f"{nome}: VM {vm} não existe na instância")
                continue
            cpu += atributos[vm][0]
            ram += atributos[vm][1]
        if cpu > cap_cpu + TOL:
            rel.erros.append(f"{nome} (tipo {k}): CPU {cpu:g} > {cap_cpu:g}")
        if ram > cap_ram + TOL:
            rel.erros.append(f"{nome} (tipo {k}): RAM {ram:g} > {cap_ram:g}")

    for vm, n in esperado.items():
        if alocado[vm] != n:
            rel.erros.append(f"VM {vm} alocada {alocado[vm]} vez(es), esperado {n}")

    rel.custo_calculado = custo
    declarado = sol.get("custo")
    if declarado is None:
        rel.avisos.append("custo não declarado")
    else:
        rel.custo_declarado = float(declarado)
        if abs(rel.custo_declarado - custo) > TOL * max(1.0, abs(custo)):
            rel.erros.append(f"custo declarado {rel.custo_declarado:g} != calculado {custo:g}")
    return rel


def achar_instancia(nome: str, dirs: list[str], raw_dir: str | Path = RAW_DIR) -> Path:
    for d in dirs:
        caminho = Path(d) / f"{nome}.csv"
        if caminho.exists():
            return caminho
    # instância real ausente: gera a partir do dataset, como o bpp-solvers
    caminho = garantir_csv(Path(dirs[0]) / f"{nome}.csv", raw_dir)
    if not caminho.exists():
        raise FileNotFoundError(f"instância {nome!r} não encontrada em {dirs}")
    return caminho


def expandir(entradas: list[str]) -> list[str]:
    arquivos = []
    for e in entradas:
        if Path(e).is_dir():
            arquivos += sorted(map(str, Path(e).rglob("*.json")))
        else:
            arquivos += sorted(glob.glob(e)) or [e]
    return list(dict.fromkeys(arquivos))


def validar_arquivo(arquivo: str, a: argparse.Namespace,
                    cache: dict[str, list[VM]]) -> Relatorio:
    try:
        with open(arquivo, encoding="utf-8") as f:
            sol = json.load(f)
        caminho = str(achar_instancia(str(sol.get("instancia", "")), a.inst_dir, a.raw_dir))
        if caminho not in cache:
            cache[caminho] = ler_vms(caminho, a.col_id, a.col_cpu, a.col_ram)
        return validar(sol, cache[caminho], arquivo)
    except (OSError, ValueError, KeyError) as e:
        return Relatorio(arquivo, erros=[f"{type(e).__name__}: {e}"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jsons", nargs="*", default=[PADRAO_JSONS],
                    help=f"JSONs, pastas (recursivo) ou curingas (padrão: {PADRAO_JSONS})")
    ap.add_argument("--inst-dir", nargs="+", default=INST_DIRS,
                    help="pastas onde procurar <instancia>.csv")
    ap.add_argument("--raw-dir", default=str(RAW_DIR))
    ap.add_argument("--col-id")
    ap.add_argument("--col-cpu")
    ap.add_argument("--col-ram")
    ap.add_argument("--max-erros", type=int, default=5,
                    help="erros mostrados por arquivo (0 = todos)")
    a = ap.parse_args()

    arquivos = expandir(a.jsons)
    if not arquivos:
        sys.exit("nenhum JSON encontrado")
    cache: dict[str, list[VM]] = {}
    invalidas = 0
    for arq in arquivos:
        rel = validar_arquivo(arq, a, cache)
        invalidas += not rel.valida
        custo = "-" if rel.custo_calculado is None else f"{rel.custo_calculado:g}"
        print(f"{'OK      ' if rel.valida else 'INVÁLIDA'} {arq}  "
              f"[{rel.instancia} {rel.metodo}] servidores={rel.servidores} custo={custo}")
        lim = a.max_erros or None
        for msg in rel.erros[:lim]:
            print(f"    erro:  {msg}")
        if lim and len(rel.erros) > lim:
            print(f"    ... mais {len(rel.erros) - lim} erro(s)")
        for msg in rel.avisos[:lim]:
            print(f"    aviso: {msg}")
    print(f"{len(arquivos) - invalidas}/{len(arquivos)} válidas")
    sys.exit(1 if invalidas else 0)


if __name__ == "__main__":
    main()
