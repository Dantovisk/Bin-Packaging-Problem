# Método alternativo — Simulated Annealing

Implementação da seção 5 do relatório: *Simulated Annealing* (SA) partindo da solução
gulosa FFD, com quatro vizinhanças e a função auxiliar de Falkenauer. Tudo em Python
puro, sem solver.

| Arquivo | O que faz |
|---|---|
| `src/bpp/heuristica/sa.py` | `simulated_annealing(inst, sol0, ParametrosSA, lb)`: o SA, as vizinhanças e a função auxiliar |
| `src/bpp/experimentos/rodar_sa.py` | `bpp-sa`: roda o SA (uma linha por semente) e grava `resultados/sa.csv` + JSONs das soluções |
| `src/bpp/experimentos/tabela.py` | `bpp-tabela --sa`: tabela da seção 5 (SA × ótimo z* dos solvers) |
| `tests/test_sa.py` | Validade, determinismo por semente, parada no limitante, CSV/JSON/tabela |

## Como rodar

```bash
make sa                                   # NS x SEMENTES (padrão: 50..2000 VMs, sementes 0..4)
make sa NS_SA="500 2000" SEMENTES="0 1"   # subconjunto
make sa SA_ARGS="--t0 2 --probs 0.4 0.3 0.1 0.2"
make tabela-sa                            # tabela LaTeX da seção 5 (TABELA_SA_ARGS= para Markdown)
make validador JSONS=resultados/solucoes/sa

uv run bpp-sa data/instancias/instancia_500_vms.csv --sementes 0 1 2 --iteracoes 400000
```

`make sa` não faz parte de `make experimentos`: as 25 execuções levam cerca de
3 min numa máquina comum.

## Algoritmo

1. **Solução inicial**: `melhor_guloso` (o mesmo FFD adaptado que os solvers recebem
   como *warm start*, seção 4.2). Seu custo é o **UB**.
2. **Função de avaliação** (Falkenauer):
   `f(S) = Σ p_k(j) − ε Σ_j [(u_j^cpu / C^cpu)² + (u_j^ram / C^ram)²]`.
3. **Aceitação**: Metropolis. Δf ≤ 0 é aceito; senão, aceito com probabilidade
   `exp(−Δf / T)`.
4. **Resfriamento**: geométrico, `T ← α T`, de `t0` a `t_min` em `iteracoes` passos
   (`α = (t_min / t0)^(1/iteracoes)`).
5. **Parada**: fim das iterações, `tempo_limite`, ou custo = LB3. LB3 é limitante
   inferior, então esse custo é ótimo provado.
6. **Saída**: a melhor solução pelo custo real. No fim, cada servidor vira o tipo mais
   barato que comporta sua carga.

Todas as vizinhanças mantêm a viabilidade: capacidade de CPU e RAM, e cada VM em
exatamente um servidor.

### Vizinhanças

| Operador | Peso | O que faz |
|---|---|---|
| *Shift* | 0,35 | Escolhe a origem por torneio de 2 (a menos ocupada). Move uma VM dela para outro servidor com folga (até 10 tentativas). Se a origem esvazia, ela é desligada. |
| *Swap* | 0,30 | Troca uma VM de A por uma de B, se couber nos dois. |
| *Retype* | 0,10 | Troca o tipo de um servidor pelo tipo mais barato que comporta sua carga, só se for mais barato. |
| *Ruin-and-Recreate* | 0,25 | Ver abaixo. |

**Ruin-and-Recreate.** É o operador que faz a busca avançar.

- **Ruína**: remove 1 a 3 servidores inteiros. O primeiro sai por torneio de ocupação.
  Cada servidor seguinte tem 50% de chance de ser do mesmo tipo do primeiro. Também tira
  ~30% das VMs de 0 a 3 outros servidores (**ruína parcial**).
- **Recriação**:
  1. Em metade das chamadas, abre primeiro a **combinação de tipos mais barata cuja
     capacidade somada cobre a carga removida** (um LB3 local, por enumeração).
     Exemplo: 3 × T1 (192 núcleos, 768 GB, custo 300) → T2 + T3 (mesma capacidade,
     custo 260).
  2. Enche os servidores existentes em ordem aleatória.
  3. A sobra vai para servidores novos. O tipo de cada um é sorteado (50%) ou vem da
     regra de custo por capacidade do FFD (50%).
  4. Os servidores novos viram o tipo mais barato que comporta a carga.
- **Escolha da VM**: os servidores são enchidos pelo critério **DotProduct**
  (Panigrahy et al.). A VM escolhida é a que maximiza
  `(w^cpu · folga^cpu) / C^cpu² + (w^ram · folga^ram) / C^ram²`. A nota leva um ruído
  de ±10% por tamanho de VM: é a "leve perturbação" do relatório.
- **Teto de custo**: o movimento é rejeitado se o custo passar do UB.

### Parâmetros e o ε

| Parâmetro | Padrão | Por quê |
|---|---|---|
| `ε` | `g / (2·m_max + 1)` | g = MDC dos custos (20). `m_max = ⌊UB / p_min⌋` limita o nº de servidores, pois o custo nunca passa do UB. Assim o termo de ocupação total (< 2·m_max·ε) nunca supera um degrau de custo: reduzir o custo real sempre domina. |
| `t0` | `g / ln 20` ≈ 6,7 | Aumento de custo de um degrau (20) aceito com p = 5% no início. |
| `t_min` | `ε / 1000` | No fim, só melhoras no termo de ocupação são aceitas. |
| `iteracoes` | 200 000 | Nas execuções reportadas, encontrou o ótimo em 23 das 25 sementes; ~10 s com 2000 VMs. Escolhido nessas instâncias ([Limitação](#limitação-ajuste-nas-instâncias-de-teste)). |
| `tempo_limite` | 60 s | Proteção; não é atingido com os padrões. |
| `probs` | 0,35 / 0,30 / 0,10 / 0,25 | Calibrados nas instâncias do relatório ([Limitação](#limitação-ajuste-nas-instâncias-de-teste)). |

## Por que essa versão do *Ruin-and-Recreate*

O rascunho inicial da seção 5 descrevia o *Ruin-and-Recreate* como "remove 1 ou 2
servidores e reinsere suas VMs via heurística construtiva com leve perturbação na
ordem". Essa primeira versão, com pesos 0,45/0,35/0,10/0,10, **travava** em 2160 na
instância de 500 VMs (ótimo 2120) e ficava em 4420–4460 na de 2000 (ótimo 4340). Na de
1000 VMs, atingiu o ótimo (2900) em uma de duas sementes e parou em 2940 na outra.

O motivo está na solução travada da instância de 500. Ela tinha 3 T1 + 9 T2 + 5 T3. Os
servidores T2 estavam cheios de CPU e os T3 cheios de RAM. Nenhuma realocação abria
espaço, e o FFD recriava sempre os mesmos tipos. O ótimo (10 T2 + 6 T3) tem a mesma
capacidade agregada; só troca 3 T1 por T2 + T3. Para chegar lá, entraram quatro mudanças:

1. ruína de até 3 servidores, com preferência pelo mesmo tipo;
2. recriação pela combinação de tipos que cobre a carga (LB3 local);
3. ruína parcial de outros servidores, para abrir folga nas duas dimensões;
4. tipo de servidor novo sorteado em metade das vezes.

Depois disso, os pesos foram recalibrados (mais *Ruin-and-Recreate*). O *Retype* ficou
como no texto, só para tipos mais baratos: na prática quase nunca muda nada, porque o
*Ruin-and-Recreate* já retipa os servidores que cria. A seção 5.3 do relatório já
descreve a versão final e esse histórico.

Desempenho: as VMs do Azure têm poucos tamanhos distintos, por isso o pool do
*Ruin-and-Recreate* é agrupado por tamanho `(cpu, ram)`. Isso deixou o SA ~11× mais
rápido (2000 VMs: de 113 s para 10 s com 200 000 iterações).

## Saída

`resultados/sa.csv`, uma linha por (instância, semente). As execuções **acrescentam**
linhas, sem sobrescrever. Colunas:

- identificação e resultado: `instancia`, `n_vms`, `metodo`, `semente`, `status`,
  `custo`, `ub_guloso`, `lb3`, `gap_lb3`;
- tempo e parada: `tempo`, `tempo_melhor`, `iteracoes`, `parada`;
- servidores: `servidores_tipo1/2/3`;
- parâmetros: `iteracoes_max`, `tempo_limite`, `t0`, `t_min`, `alfa`, `eps`, `probs`;
- `aceitos`: aceitos/tentados por operador;
- `valida`, `mensagem`, `maquina`, `data`.

Valores de `status`:

- `otimo`: custo = LB3, ótimo provado (só acontece em 50 VMs);
- `heuristica`: nos outros casos.

`resultados/solucoes/sa/<instancia>__sa+s<semente>.json`: mesmo formato dos solvers
(ver [`modelo.md`](modelo.md#saída)), lido pelo `bpp-validador`.

## Resultados

Cinco sementes, 200 000 iterações, um núcleo (`make sa`, dez/2026; última execução
de cada semente: o `bpp-tabela` deduplica por (instância, método, reforços, semente)
e avisa quantas linhas descartou). Gurobi+R2 vem de `resultados/reforcos.csv`. As 25 soluções passam
no validador. A tabela do relatório (seção 5.4) usa a repetição em
`resultados/maquina_i5-1035G1/` (SA, Gurobi+R2 e SCIP+R2 na mesma máquina): os custos por
semente são os mesmos, só os tempos mudam. Leia junto com a [Limitação](#limitação-ajuste-nas-instâncias-de-teste).

| n | Guloso (UB) | LB3 | Ótimo z* | SA melhor | SA média | Gap z* (média) | Atingiu z* | Tempo até a melhor (s) | Tempo total (s) | Gurobi+R2 (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 480 | 480 | 480 | 480 | 480 | 0,00% | 5/5 | 0,00 | 0,00 | 0,02 (sem R2) |
| 100 | 940 | 820 | 900 | 900 | 900 | 0,00% | 5/5 | 0,00 | 4,42 | 0,38 |
| 500 | 2240 | 2040 | 2120 | 2120 | 2128 | 0,38% | 4/5 | 0,73 | 6,74 | 2,59 |
| 1000 | 2980 | 2780 | 2900 | 2900 | 2900 | 0,00% | 5/5 | 4,34 | 8,28 | 16,55 |
| 2000 | 4520 | 4200 | 4340 | 4340 | 4348 | 0,18% | 4/5 | 7,28 | 10,25 | 152,84 |

- Em 23 das 25 execuções, o SA chega ao ótimo z*. As outras duas ficam um degrau acima:
  2160 (+1,9%) com 500 VMs e 4380 (+0,9%) com 2000.
- O SA não prova otimalidade, exceto quando o custo bate o LB3 (50 VMs). Por isso o
  tempo total é o orçamento de iterações, e o tempo até a melhor solução só é conhecido
  depois.
- Com 2000 VMs, o SA leva ~10 s e o Gurobi+R2, cerca de 153 s nas execuções
  registradas. O SCIP não resolve essa instância nem com R2.
- Com 100 e 500 VMs, o Gurobi+R2 é mais rápido que o SA e ainda prova o ótimo.
- Os tempos são os registrados em execuções independentes, não em um benchmark
  controlado; trate a comparação de velocidade como indicativa.

O consumo de memória não é registrado nos CSVs do projeto e, portanto, não é
comparado quantitativamente aqui.

## Limitação: ajuste nas instâncias de teste

O SA foi desenvolvido e calibrado nas **mesmas cinco instâncias** em que é avaliado,
porque eram as únicas com ótimo conhecido. Não houve conjunto separado de ajuste.

| Escolha | Como foi feita | Depende das instâncias? |
|---|---|---|
| Redesenho do *Ruin-and-Recreate* | Análise da solução em que o SA travava com 500 VMs | O diagnóstico, sim. O mecanismo (recriar pela combinação de tipos mais barata que cobre a carga, ruína parcial) vale para qualquer conjunto de tipos de servidor. |
| `probs` | Dois conjuntos de pesos comparados em 500 e 2000 VMs, sementes 0–3 | Sim |
| `t0` | Três valores testados em 500 e 2000 VMs, sem diferença clara; ficou a regra `g / ln 20` | Pouco |
| `iteracoes` | Mantido porque encontrou o ótimo em 23 das 25 execuções reportadas | Sim |
| `ε`, `t_min` | Regras derivadas do degrau de custo | Não |

Consequências:

- A taxa de acerto de **23 em 25 é otimista**, como avaliar um modelo nos próprios
  dados de treino. As sementes 0–3 usadas na calibração estão entre as cinco
  reportadas.
- A redução de custo sobre o FFD (2,7–5,4%) também vem da versão calibrada. A primeira
  versão, antes de qualquer ajuste, reduzia menos: 2240 → 2160 (3,6%) com 500 VMs,
  2980 → 2900–2940 (1,3–2,7%) com 1000 e 4520 → 4420–4460 (1,3–2,2%) com 2000.
- O desempenho em instâncias novas **não foi medido**.

Para uma avaliação justa, rode o SA **sem alterar nada** em instâncias que não
entraram no ajuste. Exemplos: outros tamanhos (`make sa NS_SA="300 750 1500"`, que
gera as instâncias) ou outros trechos do vmtable. Obtenha o ótimo de cada uma com
`bpp-solvers --solver gurobi --reforcos simetria` e compare.
