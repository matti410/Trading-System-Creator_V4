"""
Le decisioni del bot a una barra nuova k di un simbolo (docs/103 §4), come il motore all'Open di quella barra
(motore_veloce._ciclo): una funzione pura, senza broker.

    azioni = decidi(aperte, a_fine_j, segnali, strategie, indice, k)    # prima le Chiudi, poi le Apri

- Chiude le posizioni arrivate a N barre: con e la barra d'ingresso, quando k − e ≥ N, contando le barre come righe
  dei dati (un weekend non conta), come il motore (la chiusura messa in coda alla barra e + N − 1 si riempie all'Open
  di e + N).
- Apre per ogni strategia con il segnale alla barra j = k − 1 e senza posizione su quel simbolo alla fine della barra
  j (`a_fine_j`): una posizione aperta adesso, o chiusa dopo l'inizio della barra k, c'era alla fine di j. Così una
  strategia che chiude per tempo a k non riapre a k (il motore ignora i segnali con la posizione aperta), e una chiusa
  dallo stop durante la barra j sì (come il motore).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class PosizioneBot:
    """Una posizione aperta del bot, come la sa il bot (dal broker: magic, simbolo, ticket; dal commento: la barra
    d'ingresso)."""
    numero: int
    simbolo: str
    lato: int
    ticket: int
    barra_ingresso: pd.Timestamp
    lotti: float
    prezzo: float


@dataclass(frozen=True)
class Chiudi:
    posizione: PosizioneBot
    barre: int                       # k − e


@dataclass(frozen=True)
class Apri:
    numero: int
    segnale: object                  # bot.segnali.Segnale


def barre_da(indice, barra_ingresso, k: int) -> int:
    """k − e: le righe dei dati dalla barra d'ingresso e alla barra k (posizione in `indice`)."""
    return int(k) - int(pd.DatetimeIndex(indice).searchsorted(pd.Timestamp(barra_ingresso), side="left"))


def decidi(aperte, a_fine_j, segnali: dict, durate: dict, indice, k: int) -> list:
    """
    Le azioni della barra k per un simbolo. `aperte` = le PosizioneBot del simbolo; `a_fine_j` = i numeri delle
    strategie con una posizione sul simbolo alla fine della barra j; `segnali` = {numero: Segnale} della barra j;
    `durate` = {numero: N}; `indice` = l'indice delle barre del simbolo, k = la posizione della barra nuova.
    """
    azioni = []
    for p in sorted(aperte, key=lambda x: (x.numero, x.ticket)):
        n = barre_da(indice, p.barra_ingresso, k)
        if n >= int(durate[p.numero]):
            azioni.append(Chiudi(p, n))
    occupate = set(a_fine_j) | {p.numero for p in aperte}
    for numero in sorted(segnali):
        if segnali[numero] is not None and numero not in occupate:
            azioni.append(Apri(numero, segnali[numero]))
    return azioni
