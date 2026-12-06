"""Simulated Annealing a partir do FFD, com as vizinhanças da seção 5 do relatório.

Decisões e parâmetros: docs/heuristica.md.
"""

from __future__ import annotations

import itertools
import math
import random
import time
from dataclasses import dataclass, field

from bpp.modelo.comum import mdc_custos
from bpp.modelo.instancia import Instancia
from bpp.modelo.limitantes import Solucao, escolher_tipo, tipo_mais_barato_que_comporta

TOL = 1e-9
OPERADORES = ("shift", "swap", "retype", "ruin_recreate")


@dataclass
class ParametrosSA:
    iteracoes: int = 200_000
    tempo_limite: float = 60.0
    t0: float | None = None         # None: g / ln(20), um degrau de custo aceito com p = 5%
    t_min: float | None = None      # None: eps / 1000
    probs: tuple[float, ...] = (0.35, 0.30, 0.10, 0.25)  # na ordem de OPERADORES
    semente: int = 0


@dataclass
class ResultadoSA:
    solucao: Solucao
    custo: float
    custo_inicial: float
    tempo: float
    tempo_melhor: float
    iteracoes: int
    parada: str                     # limitante | iteracoes | tempo
    eps: float
    t0: float
    t_min: float
    alfa: float
    tentados: dict[str, int] = field(default_factory=dict)
    aceitos: dict[str, int] = field(default_factory=dict)


class _Servidor:
    __slots__ = ("k", "vms", "cpu", "ram", "pos")

    def __init__(self, k: int, vms: list[int], cpu: float, ram: float, pos: int):
        self.k, self.vms, self.cpu, self.ram, self.pos = k, vms, cpu, ram, pos


class _Busca:
    def __init__(self, inst: Instancia, sol0: Solucao, par: ParametrosSA):
        self.inst = inst
        self.wc, self.wr = inst.cpu, inst.ram
        self.cap = {t.k: (t.cpu, t.ram) for t in inst.tipos}
        self.p = {t.k: t.custo for t in inst.tipos}
        self.cmax = max(t.cpu for t in inst.tipos)
        self.rmax = max(t.ram for t in inst.tipos)
        self.rng = random.Random(par.semente)
        self.ativos: list[_Servidor] = []
        for k, vms in sol0:
            self._abrir(k, list(vms))
        self.custo = sum(self.p[s.k] for s in self.ativos)
        # Teto de custo = UB do FFD: limita o nº de servidores e assim garante o eps abaixo.
        self.ub = self.custo
        g = mdc_custos(inst)
        m_max = math.floor(self.ub / min(self.p.values()) + TOL)
        # Termo de ocupação total < 2·m_max·eps < g: nunca supera um degrau de custo.
        self.eps = g / (2 * m_max + 1)
        self.t0 = par.t0 if par.t0 is not None else g / math.log(20)
        self.t_min = par.t_min if par.t_min is not None else self.eps / 1000

    def _termo(self, k: int, cpu: float, ram: float) -> float:
        c, r = self.cap[k]
        return (cpu / c) ** 2 + (ram / r) ** 2

    def _abrir(self, k: int, vms: list[int]) -> None:
        cpu = sum(self.wc[i] for i in vms)
        ram = sum(self.wr[i] for i in vms)
        self.ativos.append(_Servidor(k, vms, cpu, ram, len(self.ativos)))

    def _fechar(self, s: _Servidor) -> None:
        ultimo = self.ativos.pop()
        if ultimo is not s:
            ultimo.pos = s.pos
            self.ativos[s.pos] = ultimo

    def _aceita(self, delta: float, T: float) -> bool:
        return delta <= 0 or self.rng.random() < math.exp(-delta / T)

    def _pouco_ocupado(self) -> _Servidor:
        a, b = self.rng.choice(self.ativos), self.rng.choice(self.ativos)
        return a if self._termo(a.k, a.cpu, a.ram) <= self._termo(b.k, b.cpu, b.ram) else b

    def shift(self, T: float) -> bool:
        if len(self.ativos) < 2:
            return False
        src = self._pouco_ocupado()
        i = self.rng.choice(src.vms)
        wc, wr = self.wc[i], self.wr[i]
        for _ in range(10):
            dst = self.rng.choice(self.ativos)
            c, r = self.cap[dst.k]
            if dst is not src and dst.cpu + wc <= c + TOL and dst.ram + wr <= r + TOL:
                break
        else:
            return False
        antes = self._termo(src.k, src.cpu, src.ram) + self._termo(dst.k, dst.cpu, dst.ram)
        esvazia = len(src.vms) == 1
        depois = self._termo(dst.k, dst.cpu + wc, dst.ram + wr)
        if not esvazia:
            depois += self._termo(src.k, src.cpu - wc, src.ram - wr)
        dcusto = -self.p[src.k] if esvazia else 0.0
        if not self._aceita(dcusto - self.eps * (depois - antes), T):
            return False
        src.vms.remove(i)
        src.cpu -= wc
        src.ram -= wr
        dst.vms.append(i)
        dst.cpu += wc
        dst.ram += wr
        if esvazia:
            self._fechar(src)
        self.custo += dcusto
        return True

    def swap(self, T: float) -> bool:
        if len(self.ativos) < 2:
            return False
        a, b = self.rng.sample(self.ativos, 2)
        i, j = self.rng.choice(a.vms), self.rng.choice(b.vms)
        dc, dr = self.wc[j] - self.wc[i], self.wr[j] - self.wr[i]
        (ca, ra), (cb, rb) = self.cap[a.k], self.cap[b.k]
        if (a.cpu + dc > ca + TOL or a.ram + dr > ra + TOL
                or b.cpu - dc > cb + TOL or b.ram - dr > rb + TOL):
            return False
        antes = self._termo(a.k, a.cpu, a.ram) + self._termo(b.k, b.cpu, b.ram)
        depois = (self._termo(a.k, a.cpu + dc, a.ram + dr)
                  + self._termo(b.k, b.cpu - dc, b.ram - dr))
        if not self._aceita(-self.eps * (depois - antes), T):
            return False
        a.vms[a.vms.index(i)] = j
        b.vms[b.vms.index(j)] = i
        a.cpu += dc
        a.ram += dr
        b.cpu -= dc
        b.ram -= dr
        return True

    def retype(self, T: float) -> bool:
        s = self.rng.choice(self.ativos)
        t = tipo_mais_barato_que_comporta(self.inst, s.cpu, s.ram)
        if t.k == s.k or t.custo >= self.p[s.k]:
            return False
        dcusto = t.custo - self.p[s.k]
        daux = self._termo(t.k, s.cpu, s.ram) - self._termo(s.k, s.cpu, s.ram)
        if not self._aceita(dcusto - self.eps * daux, T):
            return False
        s.k = t.k
        self.custo += dcusto
        return True

    def _encher(self, k: int, cpu: float, ram: float, pool: dict[tuple[float, float], list[int]],
                peso: dict[tuple[float, float], float]) -> list[int]:
        """DotProduct (Panigrahy et al.): põe a VM mais alinhada com a folga, até não caber.

        O pool é agrupado por tamanho (cpu, ram): as VMs do Azure têm poucos tamanhos
        distintos. `peso` é um ruído leve na nota de cada tamanho.
        """
        c, r = self.cap[k]
        entram = []
        while pool:
            fc, fr = c - cpu, r - ram
            melhor, nota = None, -1.0
            for forma in pool:
                wc, wr = forma
                if wc <= fc + TOL and wr <= fr + TOL:
                    v = ((wc * fc) / (c * c) + (wr * fr) / (r * r)) * peso[forma]
                    if v > nota:
                        melhor, nota = forma, v
            if melhor is None:
                break
            ids = pool[melhor]
            entram.append(ids.pop())
            if not ids:
                del pool[melhor]
            cpu += melhor[0]
            ram += melhor[1]
        return entram

    def _retipado(self, vms: list[int]) -> tuple[int, list[int], float, float]:
        cpu, ram = sum(self.wc[i] for i in vms), sum(self.wr[i] for i in vms)
        return tipo_mais_barato_que_comporta(self.inst, cpu, ram).k, vms, cpu, ram

    def _cobertura(self, dc: float, dr: float) -> list[int]:
        """Tipos (com repetição) de menor custo cuja capacidade somada cobre (dc, dr): LB3 local."""
        *tipos, ultimo = self.inst.tipos
        limites = [math.ceil(max(dc / t.cpu, dr / t.ram) - TOL) for t in tipos]
        melhor, custo_m = [], math.inf
        for z in itertools.product(*(range(lim + 1) for lim in limites)):
            rc = dc - sum(n * t.cpu for n, t in zip(z, tipos))
            rr = dr - sum(n * t.ram for n, t in zip(z, tipos))
            z = (*z, max(0, math.ceil(max(rc / ultimo.cpu, rr / ultimo.ram) - TOL)))
            c = sum(n * t.custo for n, t in zip(z, self.inst.tipos))
            if c < custo_m - TOL or (c <= custo_m + TOL and self.rng.random() < 0.5):
                melhor = [t.k for n, t in zip(z, self.inst.tipos) for _ in range(n)]
                custo_m = c
        self.rng.shuffle(melhor)
        return melhor

    def ruin_recreate(self, T: float) -> bool:
        rng = self.rng
        removidos = [self._pouco_ocupado()]
        for _ in range(rng.choice((0, 1, 2))):
            # Mesmo tipo do primeiro: troca de combinação de tipos (ex.: 3 T1 -> T2 + T3).
            mesmo = [s for s in self.ativos if s.k == removidos[0].k and s not in removidos]
            resto = [s for s in self.ativos if s not in removidos]
            cands = mesmo if mesmo and rng.random() < 0.5 else resto
            if cands:
                removidos.append(rng.choice(cands))
        pool = [i for s in removidos for i in s.vms]
        dc, dr = sum(s.cpu for s in removidos), sum(s.ram for s in removidos)
        outros = [s for s in self.ativos if s not in removidos]
        # Ruína parcial: abre folga nas duas dimensões em servidores que vão receber carga.
        estado = {}  # servidor existente alterado -> (vms, cpu, ram) propostos
        for s in rng.sample(outros, min(len(outros), rng.choice((0, 1, 2, 3)))):
            tirar = {i for i in s.vms if rng.random() < 0.3}
            if tirar and len(tirar) < len(s.vms):
                pool += tirar
                estado[s] = ([i for i in s.vms if i not in tirar],
                             s.cpu - sum(self.wc[i] for i in tirar),
                             s.ram - sum(self.wr[i] for i in tirar))
        formas: dict[tuple[float, float], list[int]] = {}
        for i in pool:
            formas.setdefault((self.wc[i], self.wr[i]), []).append(i)
        peso = {f: rng.uniform(0.9, 1.1) for f in formas}

        novos = []
        # Metade das vezes recria primeiro com a combinação de tipos mais barata que cobre a
        # carga dos servidores removidos (ex.: 3 T1 -> T2 + T3).
        if rng.random() < 0.5:
            for k in self._cobertura(dc, dr):
                vms = self._encher(k, 0.0, 0.0, formas, peso)
                if vms:
                    novos.append(vms)
        rng.shuffle(outros)
        for s in outros:
            if not formas:
                break
            vms, cpu, ram = estado.get(s, (s.vms, s.cpu, s.ram))
            entram = self._encher(s.k, cpu, ram, formas, peso)
            if entram:
                estado[s] = (vms + entram, cpu + sum(self.wc[i] for i in entram),
                             ram + sum(self.wr[i] for i in entram))
        while formas:
            maior = max(formas, key=lambda f: max(f[0] / self.cmax, f[1] / self.rmax))
            i = formas[maior][0]
            if rng.random() < 0.5:
                t = rng.choice([t for t in self.inst.tipos if self.inst.cabe(i, t)])
            else:
                t = escolher_tipo(self.inst, i, sum(f[0] * len(v) for f, v in formas.items()),
                                  sum(f[1] * len(v) for f, v in formas.items()), "agregado")
            novos.append(self._encher(t.k, 0.0, 0.0, formas, peso))
        novos = [self._retipado(vms) for vms in novos]

        dcusto = sum(self.p[k] for k, *_ in novos) - sum(self.p[s.k] for s in removidos)
        if self.custo + dcusto > self.ub + TOL:
            return False
        daux = sum(self._termo(k, c, r) for k, _, c, r in novos)
        daux -= sum(self._termo(s.k, s.cpu, s.ram) for s in removidos)
        for s, (_, c, r) in estado.items():
            daux += self._termo(s.k, c, r) - self._termo(s.k, s.cpu, s.ram)
        if not self._aceita(dcusto - self.eps * daux, T):
            return False

        for s in removidos:
            self._fechar(s)
        for s, (vms, c, r) in estado.items():
            s.vms, s.cpu, s.ram = vms, c, r
        for k, vms, _, _ in novos:
            self._abrir(k, vms)
        self.custo += dcusto
        return True

    def solucao(self) -> Solucao:
        return [(s.k, list(s.vms)) for s in self.ativos]


def _retipar(inst: Instancia, sol: Solucao) -> Solucao:
    """Cada servidor vira o tipo mais barato que comporta a carga (só reduz custo)."""
    p = {t.k: t.custo for t in inst.tipos}
    saida = []
    for k, vms in sol:
        t = tipo_mais_barato_que_comporta(inst, sum(inst.cpu[i] for i in vms),
                                          sum(inst.ram[i] for i in vms))
        saida.append((t.k if t.custo < p[k] else k, vms))
    return saida


def simulated_annealing(inst: Instancia, sol0: Solucao, par: ParametrosSA | None = None,
                        lb: float | None = None) -> ResultadoSA:
    """SA com resfriamento geométrico de t0 a t_min em `par.iteracoes` passos.

    Para antes se o custo atingir `lb` (ótimo provado) ou estourar o tempo.
    """
    par = par or ParametrosSA()
    t_ini = time.perf_counter()
    b = _Busca(inst, sol0, par)
    ops = [getattr(b, nome) for nome in OPERADORES]
    acum = list(math.fsum(par.probs[:i + 1]) / math.fsum(par.probs) for i in range(len(ops)))
    alfa = (b.t_min / b.t0) ** (1 / max(par.iteracoes, 1))
    tentados = dict.fromkeys(OPERADORES, 0)
    aceitos = dict.fromkeys(OPERADORES, 0)

    melhor, custo_melhor, t_melhor = b.solucao(), b.custo, 0.0
    T, parada, it = b.t0, "iteracoes", 0
    if lb is not None and b.custo <= lb + TOL:
        parada = "limitante"
    while parada == "iteracoes" and it < par.iteracoes:
        if it & 1023 == 0 and time.perf_counter() - t_ini > par.tempo_limite:
            parada = "tempo"
            break
        u = b.rng.random()
        o = next(x for x, a in enumerate(acum) if u < a or x == len(acum) - 1)
        tentados[OPERADORES[o]] += 1
        if ops[o](T):
            aceitos[OPERADORES[o]] += 1
            if b.custo < custo_melhor - TOL:
                melhor, custo_melhor = b.solucao(), b.custo
                t_melhor = time.perf_counter() - t_ini
                if lb is not None and custo_melhor <= lb + TOL:
                    parada = "limitante"
        T *= alfa
        it += 1

    melhor = _retipar(inst, melhor)
    custo_final = sum(b.p[k] for k, _ in melhor)
    return ResultadoSA(melhor, custo_final, b.ub, time.perf_counter() - t_ini, t_melhor, it,
                       parada, b.eps, b.t0, b.t_min, alfa, tentados, aceitos)
