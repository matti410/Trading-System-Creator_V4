"""
I tipi dei parametri della fabbrica (docs/82 §4, lavoro L1): lo spazio dei valori di un blocco.

    spazio = Spazio([Intero("periodo", 2, 48, 2), Reale("soglia", 0.5, 3.0, 0.25),
                     Categoria("target", (None, 90))])
    spazio.punto((0, 1, 1))        # {"periodo": 2, "soglia": 0.75, "target": 90}

Un punto è una lista di INDICI, uno per parametro (così i reali non accumulano errori di arrotondamento); fuori è un
dizionario {nome: valore}. Dal 08/12 (docs/89, decisione D15 di Mattia) il genetico non c'è più: ogni teoria ha un
punto solo, e le combinazioni trigger/filtro le provano i due turni. Restano i tipi, usati dai blocchi.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Integral, Real
from typing import Any


@dataclass(frozen=True)
class Intero:
    """Interi da `minimo` a `massimo`, a passo `passo`."""
    nome: str
    minimo: int
    massimo: int
    passo: int = 1

    def __post_init__(self):
        if not all(isinstance(v, Integral) and not isinstance(v, bool) for v in (self.minimo, self.massimo, self.passo)):
            raise ValueError(f"{self.nome}: Intero vuole minimo, massimo e passo interi")
        if self.passo <= 0 or self.minimo > self.massimo:
            raise ValueError(f"{self.nome}: serve passo > 0 e minimo <= massimo")

    @property
    def n(self) -> int:
        return (int(self.massimo) - int(self.minimo)) // int(self.passo) + 1

    @property
    def ordinato(self) -> bool:
        return True

    def valore(self, i: int) -> int:
        return int(self.minimo) + i * int(self.passo)

    def descrizione(self) -> list:
        return ["intero", self.nome, int(self.minimo), int(self.massimo), int(self.passo)]


@dataclass(frozen=True)
class Reale:
    """Reali da `minimo` a `massimo`, a passo `passo`. L'ultimo valore non supera mai `massimo`."""
    nome: str
    minimo: float
    massimo: float
    passo: float

    def __post_init__(self):
        if not all(isinstance(v, Real) and math.isfinite(v) for v in (self.minimo, self.massimo, self.passo)):
            raise ValueError(f"{self.nome}: Reale vuole minimo, massimo e passo finiti")
        if self.passo <= 0 or self.minimo > self.massimo:
            raise ValueError(f"{self.nome}: serve passo > 0 e minimo <= massimo")

    @property
    def n(self) -> int:
        return math.floor((float(self.massimo) - float(self.minimo)) / float(self.passo) + 1e-9) + 1

    @property
    def ordinato(self) -> bool:
        return True

    def valore(self, i: int) -> float:
        # arrotondato: 0,8 + 4 × 0,1 è 1,2 e non 1,2000000000000002, così lo stesso valore ha sempre la stessa impronta
        return min(float(self.massimo), round(float(self.minimo) + i * float(self.passo), 10))

    def descrizione(self) -> list:
        return ["reale", self.nome, float(self.minimo), float(self.massimo), float(self.passo)]


@dataclass(frozen=True)
class Categoria:
    """Una scelta fra valori senza ordine (anche None, per esempio «target spento»)."""
    nome: str
    valori: tuple

    def __post_init__(self):
        if not self.valori or len({repr(v) for v in self.valori}) != len(self.valori):
            raise ValueError(f"{self.nome}: Categoria vuole almeno un valore e nessun doppione")

    @property
    def n(self) -> int:
        return len(self.valori)

    @property
    def ordinato(self) -> bool:
        return False

    def valore(self, i: int) -> Any:
        return self.valori[i]

    def descrizione(self) -> list:
        return ["categoria", self.nome, [repr(v) for v in self.valori]]


class Spazio:
    """L'elenco dei parametri. `totale` è il numero di punti dello spazio."""

    def __init__(self, parametri):
        self.parametri = tuple(parametri)
        if not self.parametri:
            raise ValueError("uno spazio vuole almeno un parametro")
        nomi = [p.nome for p in self.parametri]
        if len(set(nomi)) != len(nomi):
            raise ValueError(f"nomi di parametro doppi: {nomi}")
        self.dimensioni = tuple(p.n for p in self.parametri)
        self.totale = math.prod(self.dimensioni)

    def punto(self, indici) -> dict:
        return {p.nome: p.valore(i) for p, i in zip(self.parametri, indici)}

    def descrizione(self) -> list:
        return [p.descrizione() for p in self.parametri]
