"""
La cartella esportata dalla cella 10 (docs/103 §3), riletta dal bot.

    esp = leggi(cartella)      # profilo, simboli, timeframe, blocchi, strategie, rischio, leva, finestra, modelli ML

- Le strategie si rifanno dalla config della ricerca e dai valori della scheda con le funzioni della fabbrica
  (selezione.strategia_da_riga, che si ferma se l'id non torna dai valori); i blocchi con blocchi_da_config (per le
  strategie ML con ml.config_con_ml, con l'impronta del modello provato: il valore della strategia).
- Il tipo dell'uscita (richiesta di Mattia del 19/12): il bot conosce solo «tempo_e_stop» (l'uscita a N barre con lo
  stop di emergenza). Se una strategia ha un altro tipo, il bot non parte e dice quale, e di quale strategia.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

import pandas as pd

from engine.fabbrica import ml as ml_mod
from engine.fabbrica.blocchi import MINUTI_TIMEFRAME, blocchi_da_config
from engine.fabbrica.esporta import FILE_BOT, TIPI_USCITA, VERSIONE_BOT
from engine.fabbrica.selezione import strategia_da_riga
from engine.fabbrica.valutatore import Strategia
from engine.profili import controlla_profilo


@dataclass(frozen=True)
class StrategiaBot:
    numero: int
    id_strategia: str
    magic: int
    lato: int                      # 1 long, -1 short
    strategia: Strategia
    durata: int                    # N: si chiude quando k − e ≥ N (barre contate come righe dei dati)
    tipo: str
    regole: str
    soglia_ml: float | None        # solo le strategie ML

    @property
    def ml(self) -> bool:
        return self.soglia_ml is not None


@dataclass
class Esportazione:
    cartella: str
    dati: dict
    profilo: dict
    config: dict
    simboli: list                  # nomi interi, nell'ordine della lista
    mt5: dict                      # nome intero -> nome nel terminale (anche i simboli del cambio)
    simboli_cambio: list
    timeframe: str
    minuti: int
    finestra: int | None           # None = storico intero
    inizio_dati: pd.Timestamp
    fine_dati: pd.Timestamp
    rischio: float                 # frazione del saldo a trade
    modello_mm: str
    leva: dict                     # {simbolo: leva}
    blocchi: list
    strategie: list                # [StrategiaBot]
    ml: dict = field(default_factory=dict)       # {"long"/"short": modello riaddestrato e tenuti fuori}
    commit: str = ""

    def per_magic(self) -> dict:
        return {s.magic: s for s in self.strategie}

    def per_numero(self) -> dict:
        return {s.numero: s for s in self.strategie}


class EsportazioneNonValida(ValueError):
    """La cartella esportata non va bene per questo bot: il messaggio dice perché."""


def leggi(cartella: str) -> Esportazione:
    """La cartella esportata dalla cella 10, controllata (versione, tipo dell'uscita, id delle strategie)."""
    percorso = os.path.join(str(cartella), FILE_BOT)
    if not os.path.exists(percorso):
        raise EsportazioneNonValida(f"Non trovo {percorso}: scrivi nel .bat la cartella che la cella 10 ha creato "
                                    "(bot_<data>_<numeri>).")
    with open(percorso, encoding="utf-8") as f:
        d = json.load(f)
    if d.get("versione") != VERSIONE_BOT:
        raise EsportazioneNonValida(f"{percorso}: versione {d.get('versione')!r}, questo bot legge la {VERSIONE_BOT}: "
                                    "rifai l'esportazione con la cella 10.")
    sconosciuti = [(s["numero"], s["uscita"]["tipo"]) for s in d["strategie"] if s["uscita"]["tipo"] not in TIPI_USCITA]
    if sconosciuti:
        elenco = "; ".join(f"strategia {n}: uscita di tipo «{t}»" for n, t in sconosciuti)
        raise EsportazioneNonValida(f"Il bot non conosce questo tipo di uscita ({elenco}). Conosce solo "
                                    f"{', '.join(TIPI_USCITA)} (l'uscita a N barre con lo stop di emergenza): il bot "
                                    "non parte.")
    file_profilo = os.path.join(str(cartella), d["file_profilo"])
    with open(file_profilo, encoding="utf-8") as f:
        profilo = controlla_profilo(json.load(f))
    config = d["config"]
    monete, timeframe = list(config["monete"]), config["timeframe"]
    soglie = [s["ml"]["soglia"] for s in d["strategie"] if "ml" in s]
    if soglie:
        provati = {nome: {"impronta": info["impronta_provato"]} for nome, info in d["ml"].items()}
        cfg = ml_mod.config_con_ml(config, {"modelli": provati}, soglie)
    else:
        cfg = config
    strategie = []
    for s in d["strategie"]:
        st = strategia_da_riga({"teoria": s["teoria"], "valori": s["valori"], "id_strategia": s["id_strategia"]},
                               monete, timeframe)
        if int(st.valori_di(st.uscita)["durata_barre"]) != int(s["uscita"]["durata_barre"]):
            raise EsportazioneNonValida(f"strategia {s['numero']}: la durata scritta non è quella dei valori.")
        strategie.append(StrategiaBot(int(s["numero"]), s["id_strategia"], int(s["magic"]), int(st.lato), st,
                                      int(s["uscita"]["durata_barre"]), s["uscita"]["tipo"], s.get("regole", ""),
                                      float(s["ml"]["soglia"]) if "ml" in s else None))
    magici = [s.magic for s in strategie]
    if len(set(magici)) != len(magici):
        raise EsportazioneNonValida("due strategie hanno lo stesso magic number: rifai l'esportazione.")
    for nome, info in d["ml"].items():
        if ml_mod.impronta_modello(info["modello"]) != info["modello"]["impronta"]:
            raise EsportazioneNonValida(f"il modello ML {nome} non torna dal suo testo: il file è stato toccato.")
    mt5 = {x["nome"]: x["mt5"] for x in [*d["simboli"], *d["simboli_cambio"]]}
    return Esportazione(
        cartella=str(cartella), dati=d, profilo=profilo, config=config, simboli=monete, mt5=mt5,
        simboli_cambio=[x["nome"] for x in d["simboli_cambio"]], timeframe=timeframe,
        minuti=int(MINUTI_TIMEFRAME[timeframe]), finestra=d["finestra"]["barre"],
        inizio_dati=pd.Timestamp(d["inizio_dati"]), fine_dati=pd.Timestamp(d["fine_dati"]),
        rischio=float(d["mm"]["rischio"]), modello_mm=d["mm"]["modello"],
        leva={m: float(x) for m, x in d["mm"]["leva"].items()}, blocchi=blocchi_da_config(cfg), strategie=strategie,
        ml=d["ml"], commit=d["commit"])
