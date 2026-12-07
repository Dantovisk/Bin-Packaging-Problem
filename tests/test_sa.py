import csv
import json
from pathlib import Path

import pytest

from bpp.experimentos.rodar import anexar_csv
from bpp.experimentos.rodar_sa import COLUNAS_SA, rodar_instancia_sa
from bpp.experimentos.tabela import tabela_sa
from bpp.experimentos.validador import ler_vms, validar
from bpp.heuristica.sa import ParametrosSA, simulated_annealing
from bpp.modelo.instancia import ler_csv
from bpp.modelo.limitantes import custo, limitantes_inferiores, melhor_guloso, verificar

RAIZ = Path(__file__).resolve().parents[1]
TESTE_12 = RAIZ / "data/instancias/teste/teste_12_1.csv"
TESTE_500 = RAIZ / "data/instancias/teste/teste_500_1.csv"


@pytest.fixture(scope="module")
def inst500():
    return ler_csv(str(TESTE_500))


def test_solucao_valida_e_entre_limitantes(inst500):
    sol0 = melhor_guloso(inst500)
    res = simulated_annealing(inst500, sol0, ParametrosSA(iteracoes=20_000))
    assert verificar(inst500, res.solucao) == []
    assert res.custo == custo(inst500, res.solucao)
    assert limitantes_inferiores(inst500)["lb3"] - 1e-6 <= res.custo <= custo(inst500, sol0)
    assert sum(res.tentados.values()) == res.iteracoes


def test_mesma_semente_mesma_solucao(inst500):
    sol0 = melhor_guloso(inst500)
    par = ParametrosSA(iteracoes=5_000, semente=7)
    a, b = simulated_annealing(inst500, sol0, par), simulated_annealing(inst500, sol0, par)
    assert a.solucao == b.solucao


def test_para_no_limitante():
    inst = ler_csv(str(TESTE_12))
    sol0 = melhor_guloso(inst)
    res = simulated_annealing(inst, sol0, ParametrosSA(iteracoes=10_000), lb=custo(inst, sol0))
    assert res.parada == "limitante" and res.iteracoes == 0


def test_runner_csv_json_e_tabela(tmp_path):
    par = ParametrosSA(iteracoes=2_000)
    linha = rodar_instancia_sa(str(TESTE_12), par, str(tmp_path / "sol"))
    assert linha["valida"] and linha["custo"] <= linha["ub_guloso"]
    anexar_csv(linha, str(tmp_path / "sa.csv"), COLUNAS_SA)

    with open(tmp_path / "sol" / "teste_12_1__sa+s0.json") as f:
        rel = validar(json.load(f), ler_vms(TESTE_12))
    assert rel.valida, rel.erros

    ref = tmp_path / "ref.csv"
    with open(ref, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["instancia", "metodo", "reforcos", "status", "custo",
                                          "tempo"])
        w.writeheader()
        w.writerow(dict(instancia="teste_12_1", metodo="gurobi", reforcos="simetria",
                        status="otimo", custo=linha["custo"], tempo=0.5))
    md = tabela_sa(str(tmp_path / "sa.csv"), [str(ref)])
    assert "| 12 |" in md and "0.00%" in md and "1/1" in md
    assert "\\begin{tabular}" in tabela_sa(str(tmp_path / "sa.csv"), [str(ref)], latex=True)
