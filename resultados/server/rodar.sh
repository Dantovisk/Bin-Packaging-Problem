#!/bin/bash
# 6 jobs independentes, 1 thread cada, CSV próprio por job (sem escrita concorrente)
cd ~/progs/Bin-Packaging-Problem
D=resultados/server; I=data/instancias; mkdir -p $D
ALL="$I/instancia_50_vms.csv $I/instancia_100_vms.csv $I/instancia_500_vms.csv $I/instancia_1000_vms.csv $I/instancia_2000_vms.csv"
S="--tempo 600 --threads 1"
nohup uv run bpp-solvers $ALL --solver gurobi $S --reforcos nenhum --saida $D/solvers_gurobi.csv --solucoes $D/solucoes/solvers > $D/A.log 2>&1 &
nohup uv run bpp-solvers $ALL --solver scip $S --reforcos nenhum --saida $D/solvers_scip.csv --solucoes $D/solucoes/solvers > $D/B.log 2>&1 &
nohup bash -c "uv run bpp-solvers $I/instancia_100_vms.csv $I/instancia_500_vms.csv --solver gurobi scip $S --reforcos xy --saida $D/reforcos_r1.csv --solucoes $D/solucoes/reforcos && uv run bpp-solvers $I/instancia_100_vms.csv $I/instancia_500_vms.csv --solver gurobi scip $S --reforcos ambos --saida $D/reforcos_r1.csv --solucoes $D/solucoes/reforcos" > $D/C.log 2>&1 &
nohup uv run bpp-solvers $ALL --solver gurobi scip $S --reforcos simetria --saida $D/reforcos_r2.csv --solucoes $D/solucoes/reforcos > $D/D.log 2>&1 &
nohup uv run bpp-solvers $I/instancia_50_vms.csv $I/instancia_100_vms.csv --solver gurobi scip $S --s-ingenuo --saida $D/s_ingenuo.csv --solucoes $D/solucoes/s_ingenuo > $D/E.log 2>&1 &
nohup uv run bpp-sa $ALL --sementes 0 1 2 3 4 --iteracoes 200000 --tempo 60 --saida $D/sa.csv --solucoes $D/solucoes/sa > $D/F.log 2>&1 &
lscpu | grep "Model name" > $D/maquina.txt; free -h | sed -n 2p >> $D/maquina.txt; grep PRETTY /etc/os-release >> $D/maquina.txt; date >> $D/maquina.txt
