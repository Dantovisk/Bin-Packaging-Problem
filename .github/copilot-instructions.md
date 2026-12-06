# Copilot Instructions

## Comandos

- Execute os comandos a partir da raiz do repositório.
- Ambiente: `make setup` (`uv sync`) cria o `.venv`; `make uv` instala o `uv` em `~/.local/bin` se necessário.
- Testes completos: `make test` (equivalente a `uv run pytest -q`).
- Um teste específico: `uv run pytest -q tests/test_smoke.py::test_guloso_e_limitantes`.
  Para outro arquivo ou caso, use `uv run pytest -q tests/test_sa.py::test_mesma_semente_mesma_solucao`.
- Não há alvo de lint nem configuração de formatter/linter no projeto.
- Experimentos rápidos locais:
  - `make solvers NS="50 100" SOLVERS=scip TEMPO=60`
  - `make sa NS_SA="50" SEMENTES="0"`
  - `make teste-sintetico`
  - `make validador JSONS="resultados/solucoes/instancia_50_vms__scip.json"`
- `make help` lista os alvos e todas as variáveis configuráveis.
- Configuração local persistente: copie `config.mk.example` para `config.mk`. Use `config.mk` para caminhos, threads, licença Gurobi e recursos SLURM; ele é ignorado pelo Git.
- Gurobi exige licença adequada para instâncias grandes. SCIP é a opção sem licença especial. Em clusters, consulte `docs/cluster.md` antes de alterar SLURM ou licenciamento.

## Arquitetura

- `src/bpp/modelo/instancia.py`: define `TipoServidor` e `Instancia`, lê CSVs e normaliza colunas e valores do Azure.
- `src/bpp/modelo/limitantes.py`: FFD, limitantes LB1/LB2/LB3, cálculo de `S_k` e validação interna de uma solução.
- `src/bpp/modelo/comum.py`: tipos `Opcoes`/`Resultado` e partes compartilhadas do modelo.
- `src/bpp/modelo/solver.py`: classe abstrata `Solver`, montagem dos índices `x_ijk/y_jk` e registro via `obter_solver()`.
- `src/bpp/modelo/gurobi.py` e `src/bpp/modelo/scip.py`: traduções do mesmo modelo MIP para Gurobi e SCIP. Implementar outro solver normalmente significa criar uma subclasse de `Solver` e registrar em `obter_solver()`.
- `src/bpp/heuristica/sa.py`: implementação Python pura do Simulated Annealing.
- `src/bpp/experimentos/rodar.py` e `rodar_sa.py`: CLIs dos experimentos, escrita das linhas de CSV e dos JSONs de solução.
- `src/bpp/dados/azure.py`: download do Azure Public Dataset e geração das instâncias reais sob demanda.
- `src/bpp/experimentos/validador.py`: validação independente das soluções contra os CSVs de instância.
- `src/bpp/experimentos/slurm.py`: planejamento, submissão e junção dos experimentos em cluster.

Os comandos instalados pelo projeto são `bpp-dataset`, `bpp-sintetico`, `bpp-solvers`, `bpp-sa`, `bpp-tabela`, `bpp-validador`, `bpp-slurm` e `bpp-juntar`; `make` é a interface principal para experimentos.

## Convenções específicas

- O modelo usa três tipos de servidor definidos em `TIPOS_PADRAO` (`TipoServidor(k, nome, cpu, ram, custo)`) e partições 2D nas dimensões CPU/RAM. Preservar a convenção `k=1,2,3` é importante para saída e validação.
- `Solucao` é sempre `list[tuple[int, list[int]]]`: `(tipo_k, índices das VMs)`. Toda solução deve colocar cada índice de VM exatamente uma vez e respeitar CPU/RAM.
- A heurística gulosa é também UB e warm start dos solvers e solução inicial do SA. Não altere o formato ou a validação dessa solução sem atualizar os dois caminhos.
- `S_k = floor(UB/p_k)`, limitado pelo número de VMs que cabem no tipo k, reduz os índices candidatos sem cortar o ótimo. Preserve esse cálculo em alterações do modelo.
- R1 (`reforco_xy`) e R2 (`simetria`) são os reforços `x_ijk <= y_jk` e `y_jk >= y_(j+1)k`. A CLI aceita `nenhum`, `xy`, `simetria`, `ambos` e `todos`.
- Resultados experimentais são append-only: cada execução acrescenta uma linha aos CSVs. Não use sobrescrita nem refatore o esquema de CSV sem atualizar `COLUNAS` e os consumidores/testes correspondentes.
- Soluções válidas são JSON em `{"instancia", "metodo", "status", "custo", "servidores"}`. O validador independente deve continuar detectando VMs faltantes, duplicadas ou inexistentes, tipos inválidos e excesso de capacidade.
- Instâncias reais ficam em `data/instancias/instancia_<N>_vms.csv`; instâncias sintéticas em `data/instancias/teste/` são apenas para testes e não fazem parte do relatório. O dataset bruto em `data/raw/` é baixado sob demanda e não é versionado.
- Os arquivos em `resultados/`, especialmente `solvers.csv`, `reforcos.csv`, `s_ingenuo.csv`, `sa.csv` e JSONs em `resultados/solucoes/`, são artefatos/versionados do relatório. Mudanças de esquema ou nomenclatura exigem atualização de `bpp-tabela`, `bpp-validador` e testes.
- Use tolerância numérica existente (aprox. `1e-6` a `1e-9`) e `TOL=1e-9` no SA; valores de custo usam múltiplos inteiros derivados dos tipos.
