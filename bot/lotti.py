"""
I lotti di un ingresso del bot (docs/103 §4, «I lotti»): la formula del MM della V4, money_management.
lotti_rischio_fisso, con i numeri noti alla chiusura della barra del segnale.

    lt, esito, d = lotti(capitale, rischio, segnale, spec, modello, leva, aperto)

- Capitale del bot = il saldo del conto (i trade chiusi, come il MM) ÷ i bot attivi (docs/104 §2.2): lo calcola ciclo.py.
- Rischio del trade in pips, con il modello del riassunto della cella 8 (mm_adattatore.tabella_trade):
  «rischio fisso» = distanza dallo stop (frazione × Close del segnale) + i costi noti prima dell'ingresso (commissione
  in % dei due lati sul Close del segnale, commissione per lotto dei due lati e spread della barra del segnale);
  «volatilità» = l'ATR giornaliero noto al segnale, senza costi. Lo swap non entra, come nel MM.
- Valore di un pip per un lotto = contratto × pip × dollari per unità; nozionale di un lotto = contratto × Close ×
  dollari (mm_adattatore.tabella_trade con le specifiche del profilo).
- Limiti: lotto minimo, passo e massimo del profilo, la leva scelta nella cella 8 (tetto sul nozionale delle posizioni
  aperte del bot, `aperto`). Per difetto al passo; sotto il minimo il trade salta (esito «saltato: …»).
"""
from __future__ import annotations

from engine.money_management import lotti_rischio_fisso

SALTATO = "saltato"


def rischio_pips(segnale, pip: float, modello: str) -> float:
    """Il rischio del trade in pips, con il modello del MM (testa del file)."""
    if str(modello).lower().startswith("volatilit"):
        return float(segnale.atr) / float(pip)
    costo = (2.0 * float(segnale.commissione_pct) * float(segnale.close) / float(pip)
             + 2.0 * float(segnale.commissione_pips) + float(segnale.spread_pips))
    return float(segnale.frazione_stop) * float(segnale.close) / float(pip) + costo


def lotti(capitale: float, rischio: float, segnale, spec: dict, modello: str, leva: float,
          aperto: float = 0.0) -> tuple[float, str, dict]:
    """
    (lotti, esito, dettagli) di un ingresso. `spec` = profili.specifiche del simbolo (pip, contratto, lotti); `leva` =
    la leva del simbolo; `aperto` = il nozionale in dollari delle posizioni già aperte del bot. Esito = quello di
    money_management («ok», «ridotto dalla leva», «saltato: sotto il lotto minimo», …).
    """
    pip = float(spec["pip"])
    r = rischio_pips(segnale, pip, modello)
    valore = float(spec["contratto"]) * pip * float(segnale.dollari)
    nozionale = float(spec["contratto"]) * float(segnale.close) * float(segnale.dollari)
    lim = {"minimo": spec["lotti"]["minimo"], "passo": spec["lotti"]["passo"], "massimo": spec["lotti"]["massimo"],
           "leva": float(leva)}
    lt, esito = lotti_rischio_fisso(float(capitale), float(rischio), r, valore, lim, nozionale, float(aperto))
    return lt, esito, {"rischio_pips": r, "valore_pip_lotto": valore, "nozionale_lotto": nozionale, "limiti": lim}


def saltato(esito: str) -> bool:
    return str(esito).startswith(SALTATO)
