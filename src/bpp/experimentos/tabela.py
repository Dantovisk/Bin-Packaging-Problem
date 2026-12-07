"""Gera as tabelas da seção "Solução via Solvers" a partir de resultados/solvers.csv.

    bpp-tabela resultados/solvers.csv                              # Markdown
    bpp-tabela resultados/solvers.csv --latex --reforcos nenhum    # LaTeX

Com --reforcos, só entra essa configuração e a coluna "Reforços" sai da tabela (é o
formato da tabela de resultados do relatorio/secao_solvers.tex). No LaTeX os números
saem com vírgula decimal, como no texto do relatório.

Se a mesma (instância, método, reforços) aparecer mais de uma vez no CSV, vale a última.

Com --sa, monta a tabela da seção 5 (SA x ótimo) a partir de resultados/sa.csv; o ótimo
z* e o tempo do Gurobi+(R2) vêm dos CSVs dos solvers em --ref:

    bpp-tabela resultados/sa.csv --sa --ref resultados/solvers.csv resultados/reforcos.csv --latex
"""

import argparse
import csv
import sys
from collections import defaultdict
from statistics import mean

STATUS = {"otimo": "Ótimo", "limite_tempo": "Limite de tempo", "sem_solucao": "Sem solução",
          "gap_limit": "Gap tolerado", "inviavel": "Inviável", "erro": "Erro"}
# No LaTeX a coluna Status vira "Ótimo provado?" (Sim/Não), mais fácil de ler no relatório
STATUS_LATEX = {**STATUS, "otimo": "Sim", "gap_limit": "Não",
                "limite_tempo": "Não", "sem_solucao": "Não"}
# Cabeçalho em duas linhas no LaTeX: (linha de cima, linha de baixo)
CAB_LATEX = {"Status": ("Ótimo", "provado?"), "Bound": ("Limite", "inferior"),
             "Servidores (T1/T2/T3)": ("Servidores", "T1/T2/T3")}
SOLVER = {"gurobi": "Gurobi", "scip": "SCIP"}


def fmt(v, casas=1, pct=False, virgula=False):
    if v in (None, "", "None"):
        return "–"
    x = float(v)
    s = f"{100 * x:.2f}%" if pct else f"{x:.{casas}f}"
    return s.replace(".", ",") if virgula else s


def _ultimas(linhas, caminho):
    """Deduplica por (instância, método, reforços, semente), ficando com a última
    execução (os CSVs são append-only, em ordem cronológica)."""
    ult = {}
    for r in linhas:
        ult[(r["instancia"], r["metodo"], r.get("reforcos", ""), r.get("semente", ""))] = r
    if len(ult) < len(linhas):
        print(f"{caminho}: {len(linhas) - len(ult)} linha(s) repetida(s) descartada(s) "
              "(fica a execução mais recente)", file=sys.stderr)
    return list(ult.values())


def carregar(caminho):
    return sorted(_ultimas(_ler(caminho), caminho), key=lambda r: (int(r["n_vms"]), r["instancia"],
                                               r["reforcos"], r["metodo"]))


def tabela(linhas, latex=False, com_reforcos=True):
    cab = ["Instância", "$n$" if latex else "n", "Solver", "Reforços", "Status", "Custo",
           "Bound", "Gap", "Tempo (s)", "Servidores (T1/T2/T3)"]
    alin = ["l", "r", "l", "l", "l", "r", "r", "r", "r", "c"]
    v = latex
    corpo = []
    for r in linhas:
        corpo.append([r["instancia"], r["n_vms"], SOLVER.get(r["metodo"], r["metodo"]),
                      r["reforcos"], (STATUS_LATEX if latex else STATUS).get(r["status"], r["status"]),
                      fmt(r["custo"], 0, virgula=v), fmt(r["bound"], 1, virgula=v),
                      fmt(r["gap"], pct=True, virgula=v), fmt(r["tempo"], 2, virgula=v),
                      f'{r["servidores_tipo1"] or "–"}/{r["servidores_tipo2"] or "–"}/'
                      f'{r["servidores_tipo3"] or "–"}'])
    if not com_reforcos:
        for lista in [cab, alin] + corpo:
            del lista[3]
    if latex:
        # versão compacta para caber na página: n no lugar do nome da instância
        # e cabeçalho em duas linhas
        for lista in [cab, alin] + corpo:
            del lista[0]
        nc = len(cab)
        cima = [CAB_LATEX.get(c, ("", c))[0] for c in cab]
        baixo = [CAB_LATEX.get(c, ("", c))[1] for c in cab]
        out = ["\\begin{tabular}{" + " ".join(alin) + "}", "\\hline",
               " & ".join(cima) + " \\\\", " & ".join(baixo) + " \\\\", "\\hline"]
        out += [" & ".join(c.replace("_", "\\_").replace("%", "\\%") for c in l) + " \\\\"
                for l in corpo]
        out.append("\\hline")
        if any(r["bound"] in ("", "None") for r in linhas):
            out.append(f"\\multicolumn{{{nc}}}{{l}}{{\\footnotesize --: o solver não chegou "
                       "a calcular um limite inferior.} \\\\")
        out.append("\\end{tabular}")
    else:
        out = ["| " + " | ".join(cab) + " |", "|" + "---|" * len(cab)]
        out += ["| " + " | ".join(l) + " |" for l in corpo]
    return "\n".join(out)


def _ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def tabela_sa(caminho_sa, referencias, latex=False, metodo_tempo="gurobi"):
    """Uma linha por instância, agregando as sementes (última execução de cada uma)."""
    por_inst = defaultdict(dict)
    for r in _ultimas(_ler(caminho_sa), caminho_sa):
        por_inst[r["instancia"]][r["semente"]] = r
    otimo, t_r2 = {}, {}
    for caminho in referencias:
        for r in _ultimas(_ler(caminho), caminho):
            if r["status"] != "otimo":
                continue
            otimo[r["instancia"]] = min(float(r["custo"]), otimo.get(r["instancia"], float("inf")))
            if r["metodo"] == metodo_tempo and r["reforcos"] == "simetria":
                t_r2[r["instancia"]] = r["tempo"]

    v = latex
    cab = [("", "$n$" if latex else "n"), ("Guloso", "(UB)"), ("", "LB3"), ("Ótimo", "z*"),
           ("SA", "melhor"), ("SA", "média"), ("Desvio z*", "(média)"), ("Atingiu", "z*"),
           ("Tempo até a", "melhor (s)"), ("Tempo", "total (s)"), ("Tempo", f"{SOLVER.get(metodo_tempo, metodo_tempo)}+R2 (s)")]
    corpo = []
    for nome, sementes in sorted(por_inst.items(), key=lambda x: int(next(iter(x[1].values()))["n_vms"])):
        rs = list(sementes.values())
        custos = [float(r["custo"]) for r in rs]
        z = otimo.get(nome)
        gap = "–" if z is None else fmt(mean((c - z) / z for c in custos), pct=True, virgula=v)
        corpo.append([rs[0]["n_vms"], fmt(rs[0]["ub_guloso"], 0), fmt(rs[0]["lb3"], 0),
                      fmt(z, 0), fmt(min(custos), 0), fmt(mean(custos), 1, virgula=v), gap,
                      "–" if z is None else f"{sum(c <= z for c in custos)}/{len(rs)}",
                      fmt(mean(float(r["tempo_melhor"]) for r in rs), 2, virgula=v),
                      fmt(mean(float(r["tempo"]) for r in rs), 2, virgula=v),
                      fmt(t_r2.get(nome), 2, virgula=v)])
    if not latex:
        out = ["| " + " | ".join(f"{a} {b}".strip() for a, b in cab) + " |",
               "|" + "---|" * len(cab)]
        return "\n".join(out + ["| " + " | ".join(l) + " |" for l in corpo])
    cab = [(a.replace("z*", "$z^*$"), b.replace("z*", "$z^*$").replace("LB3", "$\\mathrm{LB}_3$"))
           for a, b in cab]
    out = ["\\begin{tabular}{" + " ".join("r" for _ in cab) + "}", "\\hline",
           " & ".join(a for a, _ in cab) + " \\\\", " & ".join(b for _, b in cab) + " \\\\",
           "\\hline"]
    out += [" & ".join(c.replace("%", "\\%") for c in l) + " \\\\" for l in corpo]
    out += ["\\hline", "\\end{tabular}"]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--latex", action="store_true")
    ap.add_argument("--reforcos", help="filtrar uma configuração (ex.: nenhum)")
    ap.add_argument("--sa", action="store_true", help="CSV do bpp-sa: tabela da seção 5")
    ap.add_argument("--ref", nargs="*", default=["resultados/solvers.csv", "resultados/reforcos.csv"],
                    help="CSVs dos solvers de onde sai o ótimo z* (com --sa)")
    ap.add_argument("--tempo-solver", default="gurobi", choices=["gurobi", "scip"],
                    help="solver (com R2) da coluna de tempo de referência (com --sa)")
    a = ap.parse_args()
    if a.sa:
        print(tabela_sa(a.csv, a.ref, a.latex, a.tempo_solver))
        return
    linhas = carregar(a.csv)
    if a.reforcos:
        linhas = [r for r in linhas if r["reforcos"] == a.reforcos]
    print(tabela(linhas, a.latex, com_reforcos=not a.reforcos))


if __name__ == "__main__":
    main()
