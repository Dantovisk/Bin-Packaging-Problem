"""Roda o Simulated Annealing (seção 5) nas instâncias e registra os resultados em CSV.

Parte da mesma solução gulosa (FFD) que os solvers recebem como warm start. Cada
semente gera uma linha no CSV e um JSON de solução (lido pelo bpp-validador).

    bpp-sa data/instancias/instancia_500_vms.csv
    bpp-sa data/instancias/instancia_{50,100,500,1000,2000}_vms.csv --sementes 0 1 2 3 4

Detalhes do método e dos parâmetros: docs/heuristica.md.
"""

from __future__ import annotations

import argparse
import glob
import time
from datetime import datetime

from bpp.dados.azure import garantir_csv
from bpp.experimentos.rodar import anexar_csv, maquina, salvar_solucao_json
from bpp.heuristica.sa import OPERADORES, ParametrosSA, simulated_annealing
from bpp.modelo.comum import Resultado
from bpp.modelo.instancia import ler_csv
from bpp.modelo.limitantes import custo, limitantes_inferiores, melhor_guloso, verificar

COLUNAS_SA = ["instancia", "n_vms", "metodo", "semente", "status", "custo", "ub_guloso", "lb3",
              "gap_lb3", "tempo", "tempo_melhor", "iteracoes", "parada",
              "servidores_tipo1", "servidores_tipo2", "servidores_tipo3",
              "iteracoes_max", "tempo_limite", "t0", "t_min", "alfa", "eps", "probs", "aceitos",
              "valida", "mensagem", "maquina", "data"]


def rodar_instancia_sa(caminho: str, par: ParametrosSA, pasta_solucoes: str | None = None,
                       **kw_leitura) -> dict:
    inst = ler_csv(caminho, **kw_leitura)
    sol0 = melhor_guloso(inst)
    lb3 = limitantes_inferiores(inst)["lb3"]
    res = simulated_annealing(inst, sol0, par, lb=lb3)

    erros = verificar(inst, res.solucao)
    # custo = LB3 prova a otimalidade; senão é só uma solução heurística
    status = "otimo" if res.parada == "limitante" else "heuristica"
    if pasta_solucoes:
        salvar_solucao_json(inst, f"sa+s{par.semente}",
                            Resultado(status, res.custo, None, None, res.tempo, 0, 0,
                                      solucao=res.solucao), pasta_solucoes)
    por_tipo = {t.k: 0 for t in inst.tipos}
    for k, _ in res.solucao:
        por_tipo[k] += 1

    return {
        "instancia": inst.nome, "n_vms": inst.n, "metodo": "sa", "semente": par.semente,
        "status": status, "custo": res.custo, "ub_guloso": custo(inst, sol0),
        "lb3": round(lb3, 4), "gap_lb3": round((res.custo - lb3) / lb3, 6),
        "tempo": round(res.tempo, 3), "tempo_melhor": round(res.tempo_melhor, 3),
        "iteracoes": res.iteracoes, "parada": res.parada,
        "servidores_tipo1": por_tipo.get(1), "servidores_tipo2": por_tipo.get(2),
        "servidores_tipo3": por_tipo.get(3),
        "iteracoes_max": par.iteracoes, "tempo_limite": par.tempo_limite,
        "t0": round(res.t0, 6), "t_min": f"{res.t_min:.3g}", "alfa": f"{res.alfa:.10f}",
        "eps": round(res.eps, 6), "probs": "/".join(f"{p:g}" for p in par.probs),
        "aceitos": ";".join(f"{o}={res.aceitos[o]}/{res.tentados[o]}" for o in OPERADORES),
        "valida": not erros, "mensagem": "; ".join(erros[:3]),
        "maquina": maquina(), "data": datetime.now().isoformat(timespec="seconds"),
    }


def main() -> None:
    pad = ParametrosSA()
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("instancias", nargs="+",
                    help="CSVs das instâncias (aceita curingas; instancia_<N>_vms.csv ausente é gerada)")
    ap.add_argument("--sementes", nargs="+", type=int, default=[0])
    ap.add_argument("--iteracoes", type=int, default=pad.iteracoes)
    ap.add_argument("--tempo", type=float, default=pad.tempo_limite, help="limite de tempo (s)")
    ap.add_argument("--t0", type=float, help="temperatura inicial (padrão: MDC dos custos / ln 20)")
    ap.add_argument("--t-min", type=float, help="temperatura final (padrão: eps / 1000)")
    ap.add_argument("--probs", nargs=len(OPERADORES), type=float, default=list(pad.probs),
                    metavar="P", help=f"pesos de {', '.join(OPERADORES)}")
    ap.add_argument("--saida", default="resultados/sa.csv")
    ap.add_argument("--solucoes", default="resultados/solucoes/sa",
                    help="pasta dos JSONs de solução ('' para não salvar)")
    ap.add_argument("--col-id")
    ap.add_argument("--col-cpu")
    ap.add_argument("--col-ram")
    a = ap.parse_args()

    arquivos = sorted({f for padrao in a.instancias for f in (glob.glob(padrao) or [padrao])})
    arquivos = [str(garantir_csv(f)) for f in arquivos]
    leitura = dict(col_id=a.col_id, col_cpu=a.col_cpu, col_ram=a.col_ram)
    for arq in arquivos:
        for semente in a.sementes:
            par = ParametrosSA(iteracoes=a.iteracoes, tempo_limite=a.tempo, t0=a.t0,
                               t_min=a.t_min, probs=tuple(a.probs), semente=semente)
            t = time.perf_counter()
            linha = rodar_instancia_sa(arq, par, a.solucoes or None, **leitura)
            anexar_csv(linha, a.saida, COLUNAS_SA)
            print(f"{linha['instancia']:<22} sa s={semente:<3} {linha['status']:<10} "
                  f"custo={linha['custo']} UB0={linha['ub_guloso']} LB3={linha['lb3']} "
                  f"t={linha['tempo']}s (melhor em {linha['tempo_melhor']}s) "
                  f"parada={linha['parada']} valida={linha['valida']} "
                  f"({time.perf_counter() - t:.1f}s)", flush=True)
            if linha["mensagem"]:
                print("   ", linha["mensagem"][:200])


if __name__ == "__main__":
    main()
