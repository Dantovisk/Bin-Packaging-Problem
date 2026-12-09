# Guia de estudo — Alocação de VMs em servidores heterogêneos

Guia para quem vai apresentar a 2ª entrega e responder perguntas sobre o domínio e a
implementação. A fonte dos números é o relatório final ([`relatorio.pdf`](relatorio.pdf)),
com todos os experimentos rodados numa mesma máquina (AMD Ryzen 5 3500X).

A apresentação está em [`apresentacao-2/Apresentação 2 - Prog Mat.pptx`](apresentacao-2/).
O roteiro de fala e o tempo de cada slide estão nas notas do apresentador.

**Ordem de leitura sugerida:** seções 1 a 3 (o problema), 7 e 8 (o SA, foco da 2ª entrega),
9 (resultados), 13 (números para decorar) e 12 (perguntas prováveis). As outras seções
servem de consulta.

---

## Sumário

1. [O problema em um minuto](#1-o-problema-em-um-minuto)
2. [O domínio: bin packing e suas variantes](#2-o-domínio-bin-packing-e-suas-variantes)
3. [Dados e tipos de servidor](#3-dados-e-tipos-de-servidor)
4. [Modelo de programação inteira](#4-modelo-de-programação-inteira)
5. [Limitantes, guloso e validador](#5-limitantes-guloso-e-validador)
6. [Entrega 1: solvers](#6-entrega-1-solvers)
7. [Entrega 2: Simulated Annealing, a ideia](#7-entrega-2-simulated-annealing-a-ideia)
8. [Simulated Annealing, a implementação](#8-simulated-annealing-a-implementação)
9. [Resultados do SA](#9-resultados-do-sa)
10. [Limitações e trabalhos futuros](#10-limitações-e-trabalhos-futuros)
11. [Mapa do código e como rodar](#11-mapa-do-código-e-como-rodar)
12. [Perguntas prováveis e respostas](#12-perguntas-prováveis-e-respostas)
13. [Números para decorar](#13-números-para-decorar)
14. [Glossário](#14-glossário)
15. [Cuidados na apresentação](#15-cuidados-na-apresentação)

---

## 1. O problema em um minuto

Um provedor de nuvem recebe máquinas virtuais (VMs). Cada VM pede um número de núcleos
de CPU e uma quantidade de RAM. O provedor tem três tipos de servidor físico, cada um
com capacidades e custo próprios. A pergunta é: **em que servidores colocar cada VM para
que o custo total dos servidores ligados seja o menor possível**, sem estourar a CPU nem
a RAM de nenhum servidor?

Por que importa: data centers consomem cerca de 1% da eletricidade mundial, e um
servidor ligado e ocioso ainda gasta boa parte da sua potência de pico. Concentrar as
VMs em menos servidores, ou nos mais baratos, permite desligar os outros.

O trabalho resolve o problema de duas formas:

- **Entrega 1, exata:** modelo de programação inteira resolvido por Gurobi (comercial) e
  SCIP (livre). Dá a solução ótima com prova, mas o tempo cresce rápido com o número de VMs.
- **Entrega 2, heurística:** Simulated Annealing (SA) em Python puro. Não prova
  otimalidade, mas acha o ótimo (ou chega perto) em segundos.

---

## 2. O domínio: bin packing e suas variantes

| Problema | O que é | Onde aparece aqui |
|---|---|---|
| **Bin Packing (BPP)** clássico | Itens de um tamanho, recipientes iguais; minimizar o número de recipientes | Base do problema. É **NP-difícil**: não se conhece algoritmo polinomial exato |
| **Vector Bin Packing** | Cada item tem um *vetor* de demandas (aqui, CPU e RAM). O item só cabe se houver folga em **todas** as dimensões | As VMs têm 2 dimensões, então é *2D vector packing*. Não confundir com empacotamento geométrico 2D: não há forma nem posição |
| **Variable Sized BPP (VSBPP)** | Recipientes de tipos diferentes, com capacidades e custos diferentes; minimizar o custo total | Os 3 tipos de servidor |

O problema do trabalho junta as duas generalizações: **vector bin packing 2D com
recipientes heterogêneos**, minimizando custo.

**Por que o custo muda tudo.** Com custo, não basta usar poucos servidores; importa *quais*.
Exemplo central do trabalho: 3 servidores T1 têm 192 núcleos e 768 GB e custam 300. Um T2
mais um T3 têm **a mesma capacidade somada** (64+128 núcleos, 512+256 GB) e custam 260.
Só que a troca só é viável se as VMs puderem ser redistribuídas entre um servidor com
muita RAM e outro com muita CPU sem estourar nenhum dos dois.

**Heurísticas clássicas citadas:** First-Fit Decreasing (FFD) e Best-Fit Decreasing (BFD).
O FFD ordena os itens do maior para o menor e põe cada um no primeiro recipiente em que
cabe. Panigrahy et al. (Microsoft Research, 2011) estudaram adaptações do FFD para vetores,
incluindo o critério **DotProduct** usado no SA.

**Referências-chave (para citar se perguntarem):** Kirkpatrick, Gelatt e Vecchi (1983,
*Science*) criaram o SA. Falkenauer (1998) propôs a função de avaliação por ocupação ao
quadrado. Shaw (1998) introduziu a Large Neighborhood Search (LNS); Ropke e Pisinger (2006)
popularizaram a versão adaptativa. Friesen e Langston (1986) definiram o VSBPP. Cortez et
al. (SOSP 2017) publicaram o dataset da Azure.

---

## 3. Dados e tipos de servidor

### Dataset

- **Fonte:** Azure Public Dataset v1, arquivo `trace_data_vmtable_vmtable.csv.gz`
  (~155 MB), traces reais de VMs da Microsoft.
- **Colunas usadas:** id anonimizado (coluna 0), `vmcorecount` (núcleos, coluna 9) e
  `vmmemory` (GB, coluna 10).
- **Instâncias:** as **primeiras n linhas** do arquivo, n ∈ {50, 100, 500, 1000, 2000}.
  Geradas automaticamente por [`dados/azure.py`](../src/bpp/dados/azure.py) se faltarem.

Poucos tamanhos distintos de VM. Esse detalhe importa duas vezes: para a simetria no
modelo e para a velocidade do SA.

| n | Tamanhos distintos | Mais comum | Núcleos totais | RAM total (GB) | GB por núcleo |
|---|---|---|---|---|---|
| 50 | 3 | 1 núcleo / 1,75 GB (25 VMs) | 218 | 1 388,5 | ≈ 6,4 |
| 100 | 4 | 1 / 1,75 (50 VMs) | 411 | 2 608,25 | ≈ 6,3 |
| 500 | 7 | 1 / 1,75 (226 VMs) | 1 346 | 6 007,5 | ≈ 4,5 |
| 1000 | 8 | 1 / 1,75 (545 VMs) | 2 211 | 7 534,75 | ≈ 3,4 |
| 2000 | 9 | 1 / 1,75 (1 246 VMs) | 3 816 | 10 337,5 | ≈ 2,7 |

**Limitações dos dados (o relatório admite):**

1. As colunas `vmcreated`/`vmdeleted` foram descartadas. As n primeiras VMs não
   necessariamente existiram ao mesmo tempo: a instância é um *conjunto de demandas*, não
   uma foto do data center.
2. As primeiras linhas não são uma amostra aleatória, e há só uma instância por tamanho.

### Tipos de servidor (hipotéticos)

O dataset não traz servidores nem preços. Os perfis foram **estipulados**, inspirados em
Azure Dedicated Host e nas famílias geral/memória/computação do EC2. **Não** são SKUs nem
preços reais.

| Tipo | Nome | CPU (núcleos) | RAM (GB) | Custo |
|---|---|---|---|---|
| T1 | Uso geral | 64 | 256 | 100 |
| T2 | Memória | 64 | 512 | 140 |
| T3 | Computação | 128 | 256 | 120 |

Definidos em `TIPOS_PADRAO` ([`modelo/instancia.py`](../src/bpp/modelo/instancia.py)).
Os três custos são múltiplos de 20 (MDC = 20). Daí todo custo viável é múltiplo de 20, e
isso é usado em dois lugares: o arredondamento do bound dos solvers e o ε do SA. Não houve
análise de sensibilidade com outros custos.

---

## 4. Modelo de programação inteira

**Conjuntos:** I = VMs (i), K = tipos (k), J_k = {1..S_k} servidores candidatos do tipo k (j).

**Parâmetros:** w_i^cpu, w_i^ram (demanda da VM i); C_k^cpu, C_k^ram (capacidade do tipo k);
p_k (custo do tipo k).

**Variáveis binárias:**

- `y_jk = 1` se o servidor j do tipo k está ligado;
- `x_ijk = 1` se a VM i está no servidor j do tipo k.

**Modelo:**

```
min  Σ_k Σ_j p_k · y_jk                              (1) custo dos servidores ligados
s.a. Σ_k Σ_j x_ijk = 1                ∀ i            (2) cada VM em exatamente um servidor
     Σ_i w_i^cpu · x_ijk ≤ C_k^cpu · y_jk   ∀ k, j   (3) capacidade de CPU
     Σ_i w_i^ram · x_ijk ≤ C_k^ram · y_jk   ∀ k, j   (4) capacidade de RAM
     x, y ∈ {0, 1}                                   (5)(6)
```

As restrições (3) e (4) fazem duas coisas: limitam a carga e impedem VM em servidor
desligado (se y = 0, o lado direito é 0).

**Reforços testados** (não mudam o conjunto de soluções nem o ótimo):

- **R1:** `x_ijk ≤ y_jk` para cada par. Desagregação que aperta a relaxação linear, mas
  adiciona uma restrição por tripla: com 500 VMs, 28 000 restrições num modelo de 612.
  **Só atrapalhou.**
- **R2 (quebra de simetria):** `y_jk ≥ y_(j+1)k`. Servidores do mesmo tipo são idênticos,
  então renumerá-los gera cópias da mesma solução. R2 obriga a ligar em ordem. Acrescenta
  só de 8 a 111 restrições (53 com 500 VMs). **Foi o ajuste que mais ajudou**, e é a
  configuração final.

**Simetria que R2 não resolve:** trocar de lugar duas VMs *idênticas* também gera cópias.
Como há poucos tamanhos de VM, isso pesa muito. Por isso o relatório sugere uma
**formulação agregada** (inteiros que contam quantas VMs de cada tamanho vão para cada
servidor) como trabalho futuro.

---

## 5. Limitantes, guloso e validador

### Limitantes inferiores (LB)

Todos ignoram que as VMs são indivisíveis e usam só a demanda total W^d = Σ_i w_i^d.
Código: [`modelo/limitantes.py`](../src/bpp/modelo/limitantes.py).

| LB | Definição | Como se calcula |
|---|---|---|
| LB1 | max_d W^d · min_k (p_k / C_k^d) | Cada dimensão isolada, pelo tipo de menor custo por unidade |
| LB2 | min Σ p_k z_k com Σ_k C_k^d z_k ≥ W^d, z ≥ 0 | LP com 2 restrições: enumera vértices (1 ou 2 tipos ativos) |
| **LB3** | o mesmo, com z_k **inteiro** | Enumeração (3 tipos ⇒ desprezível) |

LB1 ≤ LB2 ≤ LB3 ≤ z*. **O relatório chama LB3 só de "LB"**, e é ele que vale. Por que
LB3 ≤ z*: toda solução viável usa um conjunto de servidores cuja capacidade somada cobre a
demanda total, então é uma solução viável do problema agregado.

| n | LB1 | LB2 | LB3 | z* | Gap LB = (z* − LB)/LB |
|---|---|---|---|---|---|
| 50 | 379,7 | 402,8 | 480 | 480 | 0,00% |
| 100 | 713,2 | 757,4 | 820 | 900 | 9,76% |
| 500 | 1 642,7 | 1 952,6 | 2 040 | 2 120 | 3,92% |
| 1000 | 2 072,8 | 2 721,3 | 2 780 | 2 900 | 4,32% |
| 2000 | 3 577,5 | 4 141,1 | 4 200 | 4 340 | 3,33% |

**Dois "gaps" diferentes — não confundir:**

- **Gap do solver** = (z − bound) / z, dividido pelo custo da solução. Gap 0 = ótimo provado.
- **Gap em relação ao LB** = (z − LB) / LB, dividido pelo LB. Serve para heurísticas, que
  não produzem bound.
- **Desvio do SA** = (z_SA − z*) / z*, usado nos resultados porque z* é conhecido.

### Guloso (FFD adaptado) — o UB

`melhor_guloso` em [`limitantes.py`](../src/bpp/modelo/limitantes.py):

1. Ordena as VMs da maior para a menor. Duas ordenações: `max(cpu/128, ram/512)` ou
   `cpu/128 + ram/512`.
2. Cada VM vai para o primeiro servidor aberto em que cabe.
3. Se não cabe em nenhum, abre um novo. O tipo vem de uma de cinco regras: menor custo por
   capacidade em relação à demanda restante (`agregado`), em relação ao perfil da VM
   (`vm`), ou tipo fixo 1, 2 ou 3.
4. No fim, cada servidor vira o tipo mais barato que comporta sua carga.
5. Roda as 2 × 5 = **10 variantes** e fica com a mais barata.

Fica de 0% a 5,7% acima do ótimo, em frações de segundo. A solução gulosa tem três usos:
**UB** para calcular S_k, **warm start** dos solvers e **solução inicial do SA**.

### Validador independente

[`experimentos/validador.py`](../src/bpp/experimentos/validador.py), comando `bpp-validador`.
Lê o JSON de solução de **qualquer** método e confere contra o CSV da instância. Para ser
independente, **não importa nada** de `bpp.modelo` nem de `bpp.heuristica`: lê o CSV com
o módulo `csv` e tem a sua própria tabela de tipos. Há um teste que garante isso.

Três testes obrigatórios:

1. cada VM aparece em exatamente um servidor (nenhuma faltando, duplicada ou inexistente);
2. em cada servidor, a soma de CPU e a de RAM não passam da capacidade do tipo;
3. o custo declarado bate com Σ p_k recalculado.

Servidor ligado sem VMs é só aviso. As 25 soluções do SA e todas as dos solvers passaram.

---

## 6. Entrega 1: solvers

**Configuração:** Gurobi 14.0 (licença acadêmica) e SCIP 10.0 (via PySCIPOpt 6.3); mesmo
modelo; **1 núcleo** (o SCIP é sequencial, dar mais núcleos ao Gurobi seria injusto);
600 s de limite; tolerância de gap 10⁻⁴; tempo de relógio. Até 6 execuções simultâneas no
servidor, cada uma num núcleo.

### Ajustes de implementação

- **S_k = ⌊UB / p_k⌋** (também limitado ao nº de VMs que cabem no tipo k). Por que não perde
  o ótimo: o ótimo custa ≤ UB e cada servidor do tipo k custa p_k, então ele não liga mais
  que UB/p_k servidores desse tipo. Com 100 VMs: S = 9, 6, 7 em vez de 100, 100, 100.

  | n | Variáveis com S_k = n | Reduzido | Tempo SCIP (S_k=n → red.) | Tempo Gurobi |
  |---|---|---|---|---|
  | 50 | 7 650 | 561 | 1,45 → 0,29 s | 1,67 → 0,03 s |
  | 100 | 30 300 | 2 222 | 239,2 → 1,36 s | 141,4 → 0,39 s |
  | 500 | 751 500 | 28 056 | — | — |
  | 1000 | ≈ 3 mi | 74 074 | — | — |
  | 2000 | ≈ 12 mi | 228 114 | — | — |

- `x_ijk` só é criada se a VM i cabe sozinha no tipo k.
- **Warm start:** o guloso entra como solução inicial; mesmo sem tempo há sempre solução.
- **Bound arredondado:** como todo custo é múltiplo de 20, o bound pode subir ao próximo
  múltiplo (SCIP, 1000 VMs: 2 851 → 2 860, gap 4,33% → 4,03%).
- O SCIP usa relógio de parede (`timing/clocktype = 2`); antes media tempo de CPU.

### Resultados sem reforços

| n | Solver | Ótimo? | Custo | Bound | Gap | Tempo (s) | T1/T2/T3 |
|---|---|---|---|---|---|---|---|
| 50 | Gurobi / SCIP | Sim | 480 | 480 | 0% | 0,03 / 0,29 | 2/2/0 |
| 100 | Gurobi / SCIP | Sim | 900 | 900 | 0% | 0,39 / 1,36 | 2/5/0 |
| 500 | Gurobi / SCIP | Sim | 2 120 | 2 120 | 0% | 21,30 / 296,47 | 0/10/6 |
| 1000 | Gurobi | Não | 2 900 | 2 880 | 0,69% | 600,37 | 2/9/12 |
| 1000 | SCIP | Não | 2 980 | 2 851 | 4,33% | 600,01 | 0/11/12 |
| 2000 | Gurobi | Não | 4 340 | 4 260 | 1,84% | 601,25 | 1/8/26 |
| 2000 | SCIP | Não | 4 520 | — | — | 1 189,78 | 1/11/24 |

O SCIP com 2000 VMs não terminou nem a raiz (o limite de 600 s só é checado entre etapas)
e não melhorou o guloso em 1000 nem 2000.

### Reforços (tempo até o ótimo, s)

| n | Solver | Sem | R1 | R2 | R1+R2 |
|---|---|---|---|---|---|
| 100 | Gurobi | 0,39 | 1,52 | 0,42 | 1,76 |
| 100 | SCIP | 1,36 | 15,01 | 0,95 | 2,00 |
| 500 | Gurobi | 21,30 | 45,35 | **2,83** | 33,32 |
| 500 | SCIP | 296,47 | > 600 | **82,10** | 380,62 |

Com R2, nós explorados com 500 VMs: Gurobi 47 → 3, SCIP 2 266 → 94.

| n | Solver | Sem reforço | Com R2 |
|---|---|---|---|
| 1000 | Gurobi | > 600 (gap 0,69%) | **18,25 s, ótimo** |
| 1000 | SCIP | > 600 (gap 4,33%) | **317,24 s, ótimo** |
| 2000 | Gurobi | > 600 (gap 1,84%) | **154,63 s, ótimo** |
| 2000 | SCIP | > 600 | > 600 (gap 5,89%, fica no guloso 4 520) |

**Conclusão da entrega 1:** Gurobi prova tudo até 2000 VMs com R2; SCIP até 1000. O
ótimo z* de **todas** as instâncias é conhecido, e por isso o SA pode ser medido direto
contra ele.

**Tipos escolhidos pelo ótimo:** instâncias pequenas (≈ 6,4 GB/núcleo) usam T1 e T2, sem
T3. A de 500 (4,5 GB/núcleo) usa 10 T2 + 6 T3. As grandes (3,4 e 2,7 GB/núcleo, muitas
VMs de 1 núcleo/1,75 GB) usam mais T3: 12 de 23 servidores com 1000 VMs, 26 de 35 com 2000.

---

## 7. Entrega 2: Simulated Annealing, a ideia

### Motivação

A formulação por VM escala mal: com Gurobi+R2, 2,8 s (500) → 18,3 s (1000) → 155 s (2000).
O SCIP não prova 2000. O dataset da Azure tem ~2 milhões de VMs. Queremos boas alocações
em segundos e sem licença comercial.

O relatório tem o cuidado de dizer que **uma heurística não substitui uma formulação exata
melhor** (a agregada). Ela é útil quando há muitos tamanhos distintos de VM, instâncias
muito maiores ou necessidade de resposta em segundos.

### Por que SA (e não algoritmo genético ou busca local pura)

1. **Pouca memória:** guarda demandas, solução atual, melhor solução e estruturas
   temporárias. Tudo linear em n. Não há árvore de branch-and-bound.
2. **Escapa de ótimos locais:** melhorar costuma exigir mexer em vários servidores ao mesmo
   tempo, passando por passos que pioram o custo. A busca local que só aceita melhora trava;
   o SA aceita piora com probabilidade controlada (critério de **Metropolis**).
3. **Bom ponto de partida:** o FFD já está a 0–5,7% do ótimo. Começar dele com temperatura
   moderada evita gastar iterações construindo uma solução do zero.

### Como o SA funciona (geral)

Analogia com o recozimento de metais: aquecido, o material aceita rearranjos; resfriado
devagar, se acomoda num estado de baixa energia. No algoritmo:

```
S ← solução inicial;  T ← T0
repita:
    S' ← vizinho de S
    Δ ← f(S') − f(S)
    se Δ ≤ 0: aceita
    senão:    aceita com probabilidade exp(−Δ / T)
    T ← α · T
    guarda a melhor solução vista
```

Temperatura alta ⇒ aceita quase tudo (exploração). Temperatura baixa ⇒ só aceita melhoras
(refinamento). O SA devolve a **melhor** solução vista, não a última.

### Representação da solução

Lista de servidores ligados. Cada servidor guarda o tipo k, a lista de VMs e as cargas
acumuladas u^cpu e u^ram (classe `_Servidor`). **Todo operador preserva a viabilidade**:
nunca existe solução inválida durante a busca, e qualquer uma pode ser gravada no JSON do
validador.

### O problema dos platôs e a função de Falkenauer

O custo só muda quando um servidor liga, desliga ou troca de tipo. Mover uma VM entre dois
servidores ligados, sem esvaziar nenhum, dá Δz = 0. Sem desempate, a busca anda sem
direção. A solução:

```
f(S) = Σ_j p_k(j)  −  ε · Σ_j [ (u_j^cpu / C^cpu)²  +  (u_j^ram / C^ram)² ]
```

O segundo termo premia servidores **cheios** (o quadrado favorece concentrar carga: um
servidor a 100% e outro a 0% somam mais que dois a 50%). Isso empurra a busca a esvaziar
os servidores pouco ocupados, até poder desligá-los.

**Escolha do ε:** o prêmio total nunca pode valer um degrau de custo (20). Como o custo
nunca passa do UB, há no máximo m_max = ⌊UB / min_k p_k⌋ servidores. Cada um contribui no
máximo 2 (1² + 1²). Com ε = 20 / (2·m_max + 1), o prêmio total é < 2·m_max·ε < 20.
Assim, **reduzir o custo real sempre ganha**, e o prêmio só desempata soluções de mesmo
custo.

---

## 8. Simulated Annealing, a implementação

Arquivo: [`src/bpp/heuristica/sa.py`](../src/bpp/heuristica/sa.py). Entrada:
`simulated_annealing(inst, sol0, ParametrosSA, lb)`. Runner: `bpp-sa`
([`experimentos/rodar_sa.py`](../src/bpp/experimentos/rodar_sa.py)).

### Parâmetros

| Parâmetro | Valor | Por quê |
|---|---|---|
| ε | 20 / (2·m_max + 1) | Prêmio de ocupação < 1 degrau |
| T0 | 20 / ln 20 ≈ **6,68** | Aumento de 20 aceito com p = e^(−20/T0) = 1/20 = **5%** no início |
| T_min | ε / 1000 | No fim, só melhoras no termo de ocupação passam |
| iterações | **200 000** | α = (T_min / T0)^(1/200 000), resfriamento geométrico |
| tempo_limite | 60 s | Proteção; não foi atingido |
| pesos (probs) | 0,35 / 0,30 / 0,10 / 0,25 | Shift / Swap / Retype / Ruin-and-Recreate |
| parada antecipada | custo = LB3 | Se bate o limitante inferior, é ótimo |

Valores concretos por instância (de `resultados/server/sa.csv`):

| n | UB | m_max | ε | T_min | α |
|---|---|---|---|---|---|
| 50 | 480 | 4 | 2,222 | 0,00222 | 0,99996 |
| 100 | 940 | 9 | 1,053 | 0,00105 | 0,99996 |
| 500 | 2 240 | 22 | 0,444 | 0,00044 | 0,99995 |
| 1000 | 2 980 | 29 | 0,339 | 0,00034 | 0,99995 |
| 2000 | 4 520 | 45 | 0,220 | 0,00022 | 0,99995 |

### Os quatro operadores

| Operador | Peso | Mecânica (código) | Papel |
|---|---|---|---|
| **Shift** | 35% | `shift`: escolhe a origem por torneio de 2 (a menos ocupada de dois sorteados); tenta até 10 destinos com folga; move uma VM. Se a origem esvazia, ela é desligada (Δcusto = −p_k) | Esvaziar servidores quase ociosos |
| **Swap** | 30% | `swap`: troca uma VM de A por uma de B, se couber nos dois | Equilibrar CPU × RAM entre T2 e T3 |
| **Retype** | 10% | `retype`: troca o tipo pelo mais barato que comporta a carga, só se for mais barato | Reduzir custo após realocações |
| **Ruin-and-Recreate** | 25% | `ruin_recreate` (abaixo) | Saltos estruturais |

O **Retype** quase nunca é aceito: no máximo 1 vez em ~20 mil tentativas por execução.
Motivo: o FFD e a recriação já escolhem o tipo mais barato de cada servidor que criam.

Taxa de aceitação típica (2000 VMs, semente 0): Shift 4 239/69 961, Swap 16 146/60 115,
Retype 1/19 887, Ruin-and-Recreate 15 833/50 037.

### Ruin-and-Recreate em detalhe

Inspirado em LNS: em vez de mexer numa VM por vez, desmonta uma parte e remonta.

**Ruína:**

1. Remove o servidor menos ocupado entre dois sorteados.
2. Remove mais 0, 1 ou 2 servidores. Cada um tem 50% de chance de ser do **mesmo tipo** do
   primeiro (é o que permite trocar "3 T1" por "T2 + T3").
3. **Ruína parcial:** tira ~30% das VMs de 0 a 3 outros servidores, para abrir folga nas
   duas dimensões nos servidores que vão receber carga.

**Recriação:**

1. Em metade das chamadas, abre antes a **combinação de tipos mais barata cuja capacidade
   somada cobre a carga removida** (`_cobertura`: é o LB3 aplicado só a essa carga, por
   enumeração).
2. Enche os servidores existentes, em ordem aleatória.
3. A sobra vai para servidores novos. O tipo é sorteado (50%) ou vem da regra de custo por
   capacidade do FFD (50%).
4. Cada servidor novo vira o tipo mais barato que comporta a carga.

**Como cada servidor é enchido (`_encher`, critério DotProduct):** entra a VM que maximiza

```
(w^cpu · folga^cpu) / (C^cpu)²  +  (w^ram · folga^ram) / (C^ram)²
```

isto é, a VM mais "alinhada" com a folga do servidor nas duas dimensões. Cada tamanho de
VM leva um ruído multiplicativo de ±10% (0,9 a 1,1), para que duas reconstruções do mesmo
conjunto raramente saiam iguais.

**Teto de custo:** se o movimento deixaria o custo acima do UB, é rejeitado. Isso mantém
válido o m_max usado no ε.

### Por que essa versão (a história do diagnóstico)

A **primeira versão** do Ruin-and-Recreate removia 1 ou 2 servidores sorteados e reinseria
com o próprio FFD, com pesos 0,45/0,35/0,10/0,10. Ela travava:

- 500 VMs: em 2 160 (ótimo 2 120);
- 1000 VMs: 2 900 numa semente, 2 940 na outra;
- 2000 VMs: entre 4 420 e 4 460 (ótimo 4 340).

**Diagnóstico** da solução presa de 500 VMs: 3 T1 + 9 T2 + 5 T3 = 2 160. Os T2 estavam com
a CPU cheia e os T3 com a RAM cheia; nenhuma realocação abria espaço, e o FFD recriava
sempre os mesmos tipos. O ótimo (10 T2 + 6 T3 = 2 120) tem **exatamente a mesma capacidade
total**: troca 3 T1 (300) por um T2 + um T3 (260). Chegar lá exige mexer em vários
servidores de uma vez.

**Quatro mudanças resolveram:** até 3 servidores removidos; preferência pelo mesmo tipo;
ruína parcial; recriação pela combinação de tipos que cobre a carga. Depois os pesos foram
recalibrados, dando mais espaço ao Ruin-and-Recreate (de 10% para 25%).

**Lição do relatório:** mexer nas temperaturas não resolveu. O que resolveu foi olhar a
estrutura da solução presa. "Meta-heurísticas exigem diagnóstico, não só ajuste de
parâmetros."

Curiosidade útil: a única execução que não achou o ótimo com 500 VMs (semente 0) parou
justamente em 2 160 com 3 T1 + 9 T2 + 5 T3, a mesma estrutura do diagnóstico.

### Desempenho

As VMs da Azure têm poucos tamanhos, então o pool do Ruin-and-Recreate é agrupado por
tamanho `(cpu, ram)`. O `_encher` avalia cada *tamanho*, não cada VM. Isso deixou o SA
cerca de **11× mais rápido** (2000 VMs: de 113 s para 10 s com 200 000 iterações).

### Laço principal (`simulated_annealing`)

1. Se o custo inicial já é ≤ LB: para na hora (`parada = "limitante"`). Acontece com 50 VMs.
2. A cada iteração: sorteia o operador pelos pesos; se aceito e o custo real melhorou,
   guarda a melhor solução e o tempo em que ela apareceu; se bate o LB, para.
3. A cada 1 024 iterações checa o tempo limite.
4. T ← α·T.
5. No fim, passa a melhor solução por `_retipar` (cada servidor vira o tipo mais barato que
   comporta a carga, só se baixar o custo).

A melhor solução é escolhida pelo **custo real**, não por f(S).

**Determinismo:** o gerador aleatório é `random.Random(semente)`. Mesma semente ⇒ mesma
solução (há teste para isso).

---

## 9. Resultados do SA

5 sementes (0 a 4) por instância, 200 000 iterações, 1 núcleo, mesma máquina dos solvers.
As 25 soluções passaram no validador.

| n | Guloso | LB | z* | SA melhor | SA média | Desvio z* | Atingiu z* | Até a melhor (s) | Total SA (s) | Gurobi+R2 (s) | SCIP+R2 (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 480 | 480 | 480 | 480 | 480,0 | 0,00% | 5/5 | 0,00 | 0,00 | 0,01 | 0,20 |
| 100 | 940 | 820 | 900 | 900 | 900,0 | 0,00% | 5/5 | 0,00 | 4,91 | 0,42 | 0,95 |
| 500 | 2 240 | 2 040 | 2 120 | 2 120 | 2 128,0 | 0,38% | 4/5 | 0,79 | 7,49 | 2,83 | 82,10 |
| 1000 | 2 980 | 2 780 | 2 900 | 2 900 | 2 900,0 | 0,00% | 5/5 | 4,84 | 9,21 | 18,25 | 317,24 |
| 2000 | 4 520 | 4 200 | 4 340 | 4 340 | 4 348,0 | 0,18% | 4/5 | 8,12 | 11,41 | 154,63 | > 600 |

**Como ler:**

- **23 de 25 execuções no ótimo.** As duas restantes ficaram **40 acima** (dois degraus de
  20): 2 160 (+1,9%) com 500 VMs, semente 0; 4 380 (+0,9%) com 2000 VMs, semente 2.
- **Ganho sobre o guloso:** 940 → 900 (4,3%), 2 240 → 2 120 (5,4%), 2 980 → 2 900 (2,7%),
  4 520 → 4 340 (4,0%). Com 50 VMs o FFD já é ótimo.
- **50 VMs:** o FFD já bate o LB, então o SA para sem iterar e *sabe* que é ótimo. Nas
  demais, o ótimo fica acima do LB e o SA não tem como provar nada.
- **Tempo:** depende quase só do número de iterações: 4,9 s (100) a 11,4 s (2000). A melhor
  solução aparece, em média, antes de 75% do tempo total.
- **Até 500 VMs** o Gurobi+R2 é mais rápido *e* prova o ótimo (0,42 s × 4,9 s; 2,8 s × 7,5 s).
- **1000 VMs:** SA 9,2 s × Gurobi+R2 18,3 s.
- **2000 VMs:** SA 11,4 s × Gurobi+R2 154,6 s, **cerca de 14× menos**. SCIP+R2 não prova
  em 600 s.
- Os tempos vêm de até 6 execuções simultâneas no mesmo servidor, então podem ser um pouco
  maiores que numa máquina ociosa.
- **Memória não foi medida** e não é comparada.

---

## 10. Limitações e trabalhos futuros

### Limitações do SA (sabê-las de cor; a banca vai perguntar)

1. **Calibrado nas instâncias de teste.** Não houve conjunto de ajuste separado: as cinco
   instâncias eram as únicas com ótimo conhecido. O que foi ajustado nelas: o redesenho do
   Ruin-and-Recreate (diagnóstico na de 500), os pesos (dois conjuntos comparados em 500 e
   2000, sementes 0–3), três T0 testados (sem diferença clara) e o orçamento de iterações.
   As sementes 0–3 da calibração estão entre as cinco reportadas. **Logo, 23/25 é uma
   estimativa otimista**, como avaliar um modelo nos dados de treino.
2. **O que não depende das instâncias:** ε e T0 (vêm do degrau de custo) e o mecanismo de
   recriar pela combinação de tipos (vale para qualquer catálogo de servidores).
3. **Não prova otimalidade.** Só sabemos que acertou o ótimo porque os solvers o provaram.
   Sem solver, a referência é o gap ao LB, que chegou a 9,8% para o *próprio ótimo*
   (100 VMs). Ou seja, um SA a 5% do LB pode já ser ótimo, mas não dá para saber.
4. **Desempenho em instâncias novas não foi medido.**
5. **Sem ablação:** não foi medida a contribuição de cada componente, nem comparado com um
   FFD de partidas aleatórias no mesmo tempo.

### Limitações do projeto como um todo

- Servidores e custos hipotéticos, sem análise de sensibilidade.
- Problema estático (criação e remoção de VMs ignoradas); instâncias = primeiras linhas,
  uma por tamanho.
- Uma execução por configuração nos solvers.

### Trabalhos futuros (seção 6.3)

- Rodar o SA, **sem alterações**, em instâncias novas (outros tamanhos, outros trechos do
  vmtable) e comparar com o ótimo do Gurobi+R2. Ex.: `make sa NS_SA="300 750 1500"`.
- **Formulação agregada por tamanho de VM:** inteiros contando quantas VMs de cada tamanho
  vão para cada servidor. Elimina a simetria entre VMs idênticas e tem muito menos
  variáveis. Pode mudar até a comparação Gurobi × SCIP.
- **Híbridos:** SA como warm start do solver; resolver a recriação do Ruin-and-Recreate com
  o solver (matheurística); formulações mais fortes (fluxo em arcos, geração de colunas).
- Mais tipos de servidor (aí LB e `_cobertura` deixam de ser enumeráveis e viram um pequeno
  problema inteiro), mais dimensões (disco, rede, GPU), versão dinâmica/online com
  migração, sensibilidade a custos.

### Aplicações fora da nuvem

Carregar caminhões/contêineres com limite de peso **e** volume é vector bin packing 2D;
com frota de veículos diferentes, é VSBPP. Também: pedidos em turnos de máquina (tempo e
material), lotes em armazéns (área e carga). Recomendação do relatório: solver exato com
formulação reforçada para planejamento (há horas), meta-heurística para operação (resposta
em segundos).

---

## 11. Mapa do código e como rodar

| Arquivo | Responsabilidade | Funções-chave |
|---|---|---|
| [`modelo/instancia.py`](../src/bpp/modelo/instancia.py) | Lê o CSV e define os tipos | `TipoServidor`, `TIPOS_PADRAO`, `Instancia.cabe`, `ler_csv` |
| [`modelo/limitantes.py`](../src/bpp/modelo/limitantes.py) | Guloso, LB1/2/3, S_k | `guloso`, `melhor_guloso`, `limitantes_inferiores`, `calcular_S`, `tipo_mais_barato_que_comporta` |
| [`modelo/comum.py`](../src/bpp/modelo/comum.py) | Opções, resultado, gap | `Opcoes` (gap 1e-4, R1, R2, warm start), `calcular_gap` |
| [`modelo/solver.py`](../src/bpp/modelo/solver.py) | Classe base, índices do modelo | `Solver.resolver`, `obter_solver` |
| [`modelo/gurobi.py`](../src/bpp/modelo/gurobi.py), [`scip.py`](../src/bpp/modelo/scip.py) | O mesmo MIP em cada API | `_otimizar` |
| [`heuristica/sa.py`](../src/bpp/heuristica/sa.py) | Simulated Annealing | `ParametrosSA`, `_Busca` (`shift`, `swap`, `retype`, `ruin_recreate`, `_encher`, `_cobertura`), `simulated_annealing` |
| [`experimentos/rodar.py`](../src/bpp/experimentos/rodar.py) | CLI dos solvers (`bpp-solvers`) | grava CSV + JSON |
| [`experimentos/rodar_sa.py`](../src/bpp/experimentos/rodar_sa.py) | CLI do SA (`bpp-sa`) | grava `sa.csv` + JSON |
| [`experimentos/tabela.py`](../src/bpp/experimentos/tabela.py) | Tabelas do relatório (`bpp-tabela`) | deduplica por (instância, método, reforços, semente) |
| [`experimentos/validador.py`](../src/bpp/experimentos/validador.py) | Validação independente | `bpp-validador` |
| [`dados/azure.py`](../src/bpp/dados/azure.py) | Download do dataset e geração das instâncias | `bpp-dataset` |

Formato de uma solução em memória: `list[tuple[int, list[int]]]`, ou seja, `(tipo k, índices
das VMs)` por servidor ligado. Em disco: JSON com `instancia`, `metodo`, `status`, `custo`
e `servidores` (cada um com `tipo` e lista de ids de VM).

Resultados do relatório: `resultados/server/` (Ryzen 5 3500X). Os CSVs são *append-only*:
cada execução acrescenta linhas.

```bash
make setup                                   # uv sync
make test                                    # pytest
make sa NS_SA="500" SEMENTES="0 1"           # SA rápido
uv run bpp-sa data/instancias/instancia_500_vms.csv --sementes 0 --iteracoes 200000
make solvers NS="50 100" SOLVERS=scip TEMPO=60
make validador JSONS=resultados/solucoes/sa
make tabela-sa TABELA_SA_ARGS=               # tabela da seção 5 em Markdown
```

O Gurobi que vem com o `gurobipy` tem licença restrita (2000 variáveis e 2000 restrições):
só roda 50 VMs. Para o resto é preciso a licença acadêmica.

Testes do SA ([`tests/test_sa.py`](../tests/test_sa.py)): solução válida e entre LB e UB;
mesma semente ⇒ mesma solução; para no limitante; runner grava CSV/JSON/tabela.

---

## 12. Perguntas prováveis e respostas

### Domínio e modelagem

**Por que não minimizar só o número de servidores?**
Porque os servidores têm custos diferentes. Com custo, a escolha do *tipo* importa: três T1
(300) e um T2 + um T3 (260) têm a mesma capacidade total, mas custos diferentes.

**De onde vieram capacidades e custos?**
São hipóteses do estudo, inspiradas em Azure Dedicated Host e nas famílias do EC2. Não são
preços reais. Não fizemos análise de sensibilidade; com outros custos, os tipos escolhidos
e o ótimo podem mudar.

**É bin packing 2D geométrico?**
Não. É *vector* packing: CPU e RAM somam separadamente, não há posição nem forma.

**Por que é NP-difícil?**
Contém o bin packing clássico como caso particular (uma dimensão, um tipo), que já é
NP-difícil.

**Por que o modelo precisa de S_k?**
O modelo precisa de uma lista fixa de servidores candidatos. S_k = n deixa o modelo enorme
(751 500 variáveis com 500 VMs). Com S_k = ⌊UB/p_k⌋: 28 056.

**S_k = ⌊UB/p_k⌋ pode cortar o ótimo?**
Não. O ótimo custa no máximo UB, e cada servidor do tipo k custa p_k > 0; então ele usa no
máximo ⌊UB/p_k⌋ servidores do tipo k.

**Por que R1 atrapalhou se aperta a relaxação?**
Adiciona uma restrição por tripla (28 000 num modelo de 612 com 500 VMs). Cada subproblema
fica muito mais caro, e o ganho na relaxação não compensou. Os solvers já deduzem esses
cortes quando são úteis. Não medimos o bound da raiz com e sem R1.

**Por que R2 ajudou tanto?**
Servidores do mesmo tipo são intercambiáveis; sem R2, o branch-and-bound explora cópias
renumeradas da mesma solução. R2 elimina essas cópias com pouquíssimas restrições.

**Qual a diferença entre o gap do solver e o gap em relação ao LB?**
Gap do solver = (z − bound)/z, com o bound que o solver calcula. Gap ao LB = (z − LB)/LB,
com o nosso limitante agregado, que serve para quem não tem bound (a heurística).

**Por que o LB é tão fraco em 100 VMs (9,8%)?**
Ele ignora que as VMs são indivisíveis: supõe que a demanda total pode ser dividida
livremente entre servidores. Com poucas VMs grandes (8 núcleos/56 GB), a perda por
fragmentação é proporcionalmente maior.

### Simulated Annealing

**Por que SA e não algoritmo genético?**
Memória linear (só solução atual e melhor), simplicidade, e o critério de Metropolis dá um
jeito controlado de sair de ótimos locais. Partir do FFD aproveita uma solução já boa; um
AG precisaria de uma população inteira.

**O que é o critério de Metropolis?**
Aceitar uma solução pior com probabilidade exp(−Δ/T). Com T alto, aceita quase tudo; com
T baixo, quase nada. Permite atravessar "barreiras" de custo no começo e refinar no fim.

**Por que precisa da função auxiliar f?**
Platôs: mover uma VM sem esvaziar servidor não muda o custo. Sem desempate, o SA anda a
esmo. O termo de Falkenauer premia servidores cheios e dá direção: esvaziar os vazios.

**Por que ocupação ao *quadrado*?**
O quadrado é convexo: concentrar carga num servidor vale mais que espalhar. 1² + 0² = 1 >
0,5² + 0,5² = 0,5. Isso empurra a esvaziar servidores.

**Como garantem que o termo auxiliar não "vence" o custo real?**
ε = 20/(2·m_max + 1). Cada servidor contribui no máximo 2 e há no máximo m_max servidores
(o custo nunca passa do UB), então o prêmio total é < 20, menor que o menor degrau de custo.

**Como escolheram T0?**
T0 = 20/ln 20 ≈ 6,7, para que um aumento de um degrau (20) seja aceito com 5% de chance no
início: e^(−20/T0) = e^(−ln 20) = 1/20.

**Por que resfriamento geométrico?**
É o padrão e simples: α fixo calculado para ir de T0 a T_min em exatamente 200 000 passos.

**O que o Ruin-and-Recreate faz que os outros não fazem?**
Muda a *combinação de tipos* de vários servidores ao mesmo tempo. Shift e Swap mexem em
uma VM; Retype em um servidor. Trocar 3 T1 por T2 + T3 exige reorganizar várias VMs entre
vários servidores numa só jogada.

**O que é o DotProduct?**
Critério de Panigrahy et al. para vector packing: escolhe o item mais alinhado com a folga
do recipiente, ponderando cada dimensão pela capacidade. Preenche CPU e RAM de forma
equilibrada.

**Para que serve o ruído de ±10%?**
Para que duas reconstruções do mesmo conjunto raramente saiam iguais: diversificação.

**Por que o Retype quase nunca é aceito?**
Os servidores criados pelo FFD e pelo Ruin-and-Recreate já são retipados para o mais
barato. Quase nunca sobra um servidor de tipo "caro demais" para a carga.

**O SA pode gerar solução inválida?**
Não. Todo operador só aplica movimentos que respeitam CPU, RAM e alocação única. E as 25
soluções passaram no validador independente.

**Quando o SA para?**
200 000 iterações, 60 s de tempo (nunca atingido) ou custo igual ao LB (só em 50 VMs).

**O SA é determinístico?**
Dada a semente, sim: usa `random.Random(semente)`.

**Por que ficou 11× mais rápido?**
As VMs têm poucos tamanhos. O pool da recriação é agrupado por tamanho, então o
`_encher` compara 3 a 9 tamanhos em vez de centenas de VMs.

### Resultados e crítica

**23/25 no ótimo não é bom demais?**
É otimista, e o relatório diz isso: o SA foi desenvolvido e calibrado nessas mesmas
instâncias, com sementes que aparecem na tabela. É como avaliar um modelo nos dados de
treino. Falta testar em instâncias novas.

**Por que não separaram instâncias de ajuste e de teste?**
Eram as únicas com ótimo conhecido. Gerar outras exige rodar o Gurobi+R2 para obter o
ótimo. É o primeiro trabalho futuro listado.

**O SA é melhor que o Gurobi?**
Depende. Até 500 VMs, o Gurobi+R2 é mais rápido e prova o ótimo. Com 2000 VMs, o SA chega
ao ótimo em 4 de 5 execuções em ~11 s, contra 155 s do Gurobi. Os dois se complementam:
garantia × velocidade.

**Como saber se o SA acertou numa instância sem solver?**
Não dá para saber. Só há o gap ao LB, que é uma garantia fraca: o ótimo ficou até 9,8%
acima do LB.

**A comparação de tempo é justa?**
Mesma máquina, um núcleo para todos. Mas o SA é Python puro e os solvers são C. Até 6
execuções simultâneas disputavam memória e cache. Uma execução por configuração nos
solvers. Trate a razão de 14× como ordem de grandeza.

**E memória?**
Não foi medida nos experimentos finais, por isso não é comparada. (A apresentação 1 citava
números de memória do SCIP; o relatório final não os usa.)

**Por que o SA leva 5 s em 100 VMs se já achou o ótimo em 0 s?**
O SA não sabe que achou o ótimo: o ótimo (900) fica acima do LB (820). Ele roda as 200 000
iterações. O tempo total é o orçamento; o "tempo até a melhor" só se conhece depois.

**Uma formulação melhor não tornaria o SA desnecessário?**
Possivelmente, nestas instâncias, e o relatório admite isso. A heurística continua útil com
muitos tamanhos distintos de VM, instâncias muito maiores ou necessidade de resposta em
segundos.

**O que mudaria com mais tipos de servidor?**
O modelo e o SA aceitam qualquer número de tipos. Mas LB3 e `_cobertura` são enumeração,
que explode com muitos tipos; viram um pequeno problema inteiro.

---

## 13. Números para decorar

| Fato | Valor |
|---|---|
| Tipos | T1 64c/256 GB/100 · T2 64c/512 GB/140 · T3 128c/256 GB/120 |
| Troca-chave | 3 T1 (300) = T2 + T3 (260) em capacidade: 192 núcleos, 768 GB |
| Instâncias | 50, 100, 500, 1000, 2000 VMs; 3 a 9 tamanhos distintos |
| Ótimos z* | 480 · 900 · 2 120 · 2 900 · 4 340 |
| Guloso (UB) | 480 · 940 · 2 240 · 2 980 · 4 520 (0 a 5,7% acima de z*) |
| LB | 480 · 820 · 2 040 · 2 780 · 4 200 (z* até 9,8% acima) |
| Redução de S_k | 500 VMs: 751 500 → 28 056 variáveis |
| Gurobi+R2 | 2,83 s (500) · 18,25 s (1000) · 154,63 s (2000) |
| SCIP+R2 | 82,10 s (500) · 317,24 s (1000) · > 600 s (2000, gap 5,89%) |
| SA: parâmetros | 200 000 iterações · T0 ≈ 6,7 · T_min = ε/1000 · ε = 20/(2·m_max+1) |
| SA: pesos | Shift 35 · Swap 30 · Retype 10 · Ruin-and-Recreate 25 (%) |
| SA: resultado | 23/25 no ótimo; as outras 2 a +40 (2 160 e 4 380) |
| SA: tempo | 4,9 s (100) a 11,4 s (2000); ~14× menos que Gurobi+R2 em 2000 |
| SA: ganho sobre o guloso | 2,7% a 5,4% |
| Aceleração por agrupar tamanhos | ~11× |
| Máquina | AMD Ryzen 5 3500X, 30 GB, Ubuntu 26.04, Python 3.12 |

---

## 14. Glossário

- **UB (upper bound):** custo da melhor solução gulosa; limite superior para o ótimo.
- **LB (lower bound):** limitante inferior; nenhuma solução custa menos. No relatório, LB = LB3.
- **z\*:** custo ótimo.
- **Bound do solver:** limite inferior que o solver calcula durante o branch-and-bound.
- **Gap:** distância relativa entre solução e bound (ver seção 5).
- **Warm start:** solução inicial entregue ao solver.
- **Branch-and-bound:** divide o problema em subproblemas (nós) e descarta os que não podem
  conter solução melhor.
- **Relaxação linear:** o mesmo modelo com variáveis contínuas; dá bounds.
- **Quebra de simetria:** restrição que elimina cópias equivalentes de uma solução (R2).
- **FFD:** First-Fit Decreasing.
- **Metropolis:** regra de aceitação exp(−Δ/T).
- **Platô:** região onde movimentos não mudam o objetivo.
- **LNS:** Large Neighborhood Search; destruir e reconstruir uma parte grande da solução.
- **Ruína parcial:** retirar só algumas VMs de servidores que continuam ligados.
- **DotProduct:** critério de escolha de VM pelo alinhamento com a folga do servidor.
- **Semente:** inicializa o gerador aleatório; torna a execução reprodutível.
- **Degrau de custo:** 20, o MDC dos custos; a menor diferença possível entre dois custos.

---

## 15. Cuidados na apresentação

- **Não citar memória** (4,2 GB, 0,9 GB, "4,7×") da apresentação 1. O relatório final
  não mediu memória sistematicamente.
- **Use os tempos da versão final** (Ryzen 5 3500X): 21,3 s / 296,5 s sem reforços em 500
  VMs, não 17,5 s / 211,8 s da apresentação 1. A razão Gurobi × SCIP em 500 VMs é ~14×.
- **As duas execuções que erraram ficaram 40 acima**, ou seja, dois degraus de 20, não um.
- Ao falar de 23/25, **diga logo a ressalva** da calibração. É melhor que a banca ouvir de
  vocês do que perguntar.
- **Transição A → B (fim do slide 6):** "a pergunta da segunda entrega é: como achar
  alocações boas em segundos, sem licença comercial?"
- Tempo-alvo: Pessoa A ~3:00 (slides 1–6), Pessoa B ~4:00 (slides 7–15). Se atrasar, a
  Pessoa B pode passar rápido pelo slide 10 (operadores) e gastar o tempo no 11
  (diagnóstico), que é o ponto mais forte.
