"""
I segnali del bot (docs/103 §4): le stesse funzioni della ricerca, su una finestra di barre.

    da = inizio_finestra(indice, k, 4000)            # il lunedì 00:00 UTC più recente con 4000 barre prima della barra k
    calc = Calcolo(esp, simbolo, barre, cartella)     # indicatori, cache, costi e valutatore della finestra
    s = segnale(calc, strategia_bot, t_k)             # il Segnale della barra appena chiusa, o None
    f = FinestraML(simboli, trigger)                  # i casi ML degli ultimi 500 per lato, per il percentile

- La finestra parte sempre da un lunedì alle 00:00 UTC (decisione 2 di Mattia): il più recente che lascia almeno
  `finestra` barre prima della barra nuova k. Con «storico intero» (finestra None) parte dall'inizio dei dati della
  ricerca. È la stessa funzione nel bot e nella misura della cella 10, così il bot fa esattamente il calcolo provato.
- Le barre della finestra si scrivono come la cella 1 (dati_mt5.scrivi_csv: Date in UTC, Open, High, Low, Close,
  Volume, spread; più il volume comprato a mercato dei CSV di Binance) e si rileggono con il lettore della ricerca
  (fabbrica.dati._leggi): gli stessi numeri della ricerca.
  Poi gli indicatori della fabbrica (indicatori_fabbrica), la Cache, i costi del profilo (costi_profilo, dai CSV
  della finestra) e il Valutatore: segnali, stop e quarantena sono Valutatore.segnali, la riga di codice della ricerca.
- La barra k (quella appena cominciata, di cui si conosce solo il primo prezzo) sta nella finestra: serve alla
  quarantena della barra d'ingresso e a dire che la barra del segnale j = k − 1 non è l'ultima. Nessun valore fino a j
  dipende dalla barra k (collaudo del lookahead, test_bot).
- Le strategie ML: il segnale è quello del blocco ML (trigger ML, nessun filtro): Valutatore.segnali con la maschera
  ML tutta vera dà la parte comune (quarantena, stop noto), e alla barra j si entra se almeno un caso del lato ha il
  percentile alla soglia o sopra. I casi sono ml.casi sulla finestra del simbolo, le feature ml.feature, la
  probabilità ml.probabilita con il modello esportato.
- FinestraML: per lato gli ultimi casi (tutti i simboli insieme), in ordine di barra, poi di simbolo (ordine della
  lista) e di trigger (ordine del portafoglio), come ml.percentile_rolling: il percentile di un caso alla barra t è la
  quota, fra le probabilità degli ultimi 500 casi con barra prima di t, di quelle non più alte della sua, in percento.
"""
from __future__ import annotations

import bisect
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.dati_mt5 import COLONNE as COLONNE_MT5
from engine.fabbrica import ml as ml_mod
from engine.fabbrica.cache import Cache
from engine.fabbrica.dati import _leggi, indicatori_fabbrica
from engine.fabbrica.valutatore import Costi, Valutatore, ValutatoreLista
from engine.indicatori import atr_giornaliero_chiuso
from engine.profili import costi_profilo, in_dollari, simbolo_intero, specifiche
from engine.simboli import VALUTE_IN_DOLLARI

LIMITE_CACHE_MB = 400
FINESTRA_ML = ml_mod.FINESTRA


# ------------------------------------------------------------------ la finestra
def lunedi(t) -> pd.Timestamp:
    """Il lunedì alle 00:00 UTC della settimana di `t` (t stesso, se è già un lunedì alle 00:00)."""
    t = pd.Timestamp(t)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    giorno = t.normalize()
    return giorno - pd.Timedelta(days=int(giorno.weekday()))


def inizio_finestra(indice, k: int, finestra: int | None, inizio_dati=None) -> pd.Timestamp:
    """
    L'inizio della finestra per la barra nuova k (posizione in `indice`, l'indice UTC delle barre del simbolo): il
    lunedì 00:00 UTC più recente che lascia almeno `finestra` barre prima di k, cioè il lunedì della settimana della
    barra k − finestra. `finestra` None = storico intero: l'inizio dei dati della ricerca (`inizio_dati`). Si ferma se
    prima di k non ci sono abbastanza barre.
    """
    if finestra is None:
        t = pd.Timestamp(inizio_dati)
        return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    if int(k) - int(finestra) < 0:
        raise ValueError(f"prima della barra {k} ci sono {k} barre, la finestra ne vuole {finestra}.")
    return lunedi(pd.DatetimeIndex(indice)[int(k) - int(finestra)])


def simbolo_del_cambio(profilo: dict, simbolo: str) -> str | None:
    """
    Il simbolo (nome intero) da cui viene il cambio in dollari della valuta di profitto di `simbolo`, come in
    profili.in_dollari (il campo cambio_dollari del profilo); None se la valuta è il dollaro, se il cambio è il simbolo
    stesso (USDJPY per lo yen) o se il profilo non lo dice (allora si ferma costi_profilo, con il suo messaggio).
    """
    valuta = specifiche(simbolo, profilo)["valuta"]
    if valuta in VALUTE_IN_DOLLARI:
        return None
    cambio = next((r["cambio_dollari"]["valore"] for r in profilo["simboli"].values()
                   if r["valuta"]["valore"] == valuta and (r.get("cambio_dollari") or {}).get("valore")), None)
    if cambio is None:
        return None
    intero = simbolo_intero(profilo, cambio["simbolo"])
    return None if intero == simbolo else intero


MARGINE_CAMBIO = pd.Timedelta(days=7)
COMPRATO = "TakerBuyVolume"            # il volume comprato a mercato (Binance): serve ai filtri di flusso


def scrivi_barre(percorso: str, df: pd.DataFrame) -> None:
    """Le barre come la cella 1 (dati_mt5.scrivi_csv: Date in UTC senza fuso, Open, High, Low, Close, Volume, spread),
    più il volume comprato a mercato se c'è (i CSV di Binance): prima nome.tmp, poi lo rinomina."""
    out = df[[c for c in (*COLONNE_MT5, COMPRATO) if c in df.columns]].copy()
    out.index = pd.DatetimeIndex(out.index).tz_convert("UTC").tz_localize(None)
    out.index.name = "Date"
    os.makedirs(os.path.dirname(os.path.abspath(str(percorso))), exist_ok=True)
    out.to_csv(str(percorso) + ".tmp")
    os.replace(str(percorso) + ".tmp", str(percorso))


def leggi_barre(percorso: str) -> pd.DataFrame:
    """Un CSV dei dati con tutte le sue colonne (indice UTC, ordinato, senza barre doppie): quello che scrivi_barre
    riscrive identico."""
    df = pd.read_csv(percorso, index_col="Date")
    idx = pd.DatetimeIndex(pd.to_datetime(df.index))
    df.index = (idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")).as_unit("ns")
    df.index.name = "Date"
    return df[~df.index.duplicated(keep="first")].sort_index()


def pezzo_cambio(cambio: pd.DataFrame | None, barre: pd.DataFrame) -> pd.DataFrame | None:
    """Le barre del simbolo del cambio che servono alla finestra `barre`: da una settimana prima della sua prima barra
    (il cambio di una barra è il Close dell'ultima barra del cambio iniziata entro lei) alla sua ultima."""
    if cambio is None:
        return None
    idx = pd.DatetimeIndex(cambio.index)
    return cambio[(idx >= barre.index[0] - MARGINE_CAMBIO) & (idx <= barre.index[-1])]


# ------------------------------------------------------------------ il calcolo su una finestra
class Calcolo:
    """
    Indicatori, Cache, costi e Valutatore di un simbolo su una finestra di barre (testa del file). `barre`: OHLCV e
    spread con indice UTC, l'ultima riga è la barra in corso; `cartella`: dove si scrivono i CSV della finestra (i
    costi li leggono da lì); `cambio`: le barre del simbolo del cambio in dollari, se è un altro simbolo
    (simbolo_del_cambio), scritte accanto prima dei costi.
    """

    def __init__(self, esp, simbolo: str, barre: pd.DataFrame, cartella: str, cambio: pd.DataFrame | None = None):
        self.esp, self.simbolo = esp, simbolo
        os.makedirs(cartella, exist_ok=True)
        altro = simbolo_del_cambio(esp.profilo, simbolo)
        if altro is not None:
            if cambio is None:
                raise ValueError(f"{simbolo}: servono le barre di {altro} per il cambio in dollari.")
            scrivi_barre(os.path.join(cartella, f"{altro}_{esp.timeframe}.csv"), cambio)
        scrivi_barre(os.path.join(cartella, f"{simbolo}_{esp.timeframe}.csv"), barre)
        grezzo = _leggi(simbolo, esp.timeframe, cartella, esp.profilo)
        self.grezzo = grezzo
        self.df = indicatori_fabbrica(grezzo)
        self.indice = pd.DatetimeIndex(self.df.index)
        self.cache = Cache(self.df, LIMITE_CACHE_MB)
        self.costi_dict = costi_profilo(esp.profilo, simbolo, grezzo, None, cartella, esp.timeframe)
        self.costi = Costi(self.df, self.costi_dict)
        self.v = Valutatore(esp.blocchi, self.cache, self.costi)
        self.atr = atr_giornaliero_chiuso(self.df).to_numpy(dtype=float)
        dollari = in_dollari(specifiche(simbolo, esp.profilo)["valuta"], esp.profilo, cartella, esp.timeframe)
        if dollari is None:
            self.dollari = np.ones(len(self.df))
        else:                                      # il Close dell'ultima barra iniziata entro ogni barra (mm_adattatore)
            pos = pd.DatetimeIndex(dollari.index).searchsorted(self.indice, side="right") - 1
            self.dollari = np.where(pos >= 0, dollari.to_numpy(dtype=float)[np.maximum(pos, 0)], np.nan)
        self._colonne: dict = {}
        self._vl = None

    def posizione(self, t) -> int:
        """La riga della barra che inizia a `t`; -1 se nella finestra non c'è."""
        i = int(self.indice.searchsorted(pd.Timestamp(t)))
        return i if i < len(self.indice) and self.indice[i] == pd.Timestamp(t) else -1

    def colonne(self, sb) -> dict:
        """Valutatore.segnali della strategia (per una ML, con la maschera del blocco ML tutta vera: la parte comune)."""
        if sb.numero not in self._colonne:
            s = sb.strategia
            if s.trigger == "ML":
                tutta = np.ones(len(self.df), dtype=bool)
                tutta.flags.writeable = False
                self.cache.segnali_ml[ml_mod.chiave(s)] = tutta
            self._colonne[sb.numero] = self.v.segnali(s)
        return self._colonne[sb.numero]

    def lista(self) -> ValutatoreLista:
        """La lista di un simbolo solo, sulla Cache della finestra: quella che ml.casi e ml.feature vogliono."""
        if self._vl is None:
            self._vl = ValutatoreLista(self.esp.blocchi, {self.simbolo: self.cache}, {self.simbolo: self.costi})
        return self._vl

    def casi_ml(self, info: dict, da, a=None) -> pd.DataFrame:
        """
        I casi ML del lato di `info` (il modello esportato) con barra da `da` ad `a` compresi (None = fino in fondo),
        con la probabilità del modello: ml.casi, ml.feature, ml.probabilita. La barra in corso non ha casi (è l'ultima).
        """
        m = info["modello"]
        vl = self.lista()
        c = ml_mod.casi(vl, m["trigger"], int(m["lato"]), int(m["durata"]), da=pd.Timestamp(da))
        if a is not None:
            c = c[pd.DatetimeIndex(c["data"]) <= pd.Timestamp(a)].reset_index(drop=True)
        X, _ = ml_mod.feature(vl, c, m["filtri"], m["trigger"])
        c["probabilita"] = ml_mod.probabilita(m["testo"], X)
        return c


@dataclass(frozen=True)
class Segnale:
    """Il segnale di una strategia alla barra j, con quello che serve a lotti e registro, tutto noto all'Open di k."""
    numero: int
    simbolo: str
    barra_segnale: pd.Timestamp      # j
    barra_ingresso: pd.Timestamp     # k
    frazione_stop: float             # la frazione dello stop alla barra d'ingresso (Valutatore.segnali()["sl"][k])
    close: float                     # il Close della barra del segnale
    atr: float                       # l'ATR giornaliero noto al segnale (in prezzo)
    spread_pips: float               # lo spread della barra del segnale (profili.spread_barre)
    commissione_pips: float          # la commissione per lotto per lato alla barra del segnale, in pips
    commissione_pct: float           # la commissione in % per lato del profilo (0 sui CFD), come frazione
    dollari: float                   # i dollari per 1 unità della valuta di profitto alla barra del segnale


def segnale(calc: Calcolo, sb, t_k, ml_si: bool | None = None) -> Segnale | None:
    """
    Il Segnale della strategia `sb` alla barra appena chiusa j (la riga prima della barra nuova t_k), o None. Per una
    strategia ML `ml_si` dice se almeno un caso del lato a j ha il percentile alla soglia (None = no).
    """
    k = calc.posizione(t_k)
    if k < 1:
        raise ValueError(f"{calc.simbolo}: la barra {t_k} non è nella finestra (o è la prima).")
    j = k - 1
    g = calc.colonne(sb)
    si = bool(g["segnale"][j])
    if sb.strategia.trigger == "ML":
        si = si and bool(ml_si)
    if not si:
        return None
    return Segnale(sb.numero, calc.simbolo, calc.indice[j], calc.indice[k], float(g["sl"][k]),
                   float(calc.df["Close"].iloc[j]), float(calc.atr[j]), float(calc.costi.spread_barre[j]),
                   float(calc.costi.commissione_barre[j]), float(calc.costi.commission), float(calc.dollari[j]))


# ------------------------------------------------------------------ il percentile del ML
class FinestraML:
    """
    I casi di un lato per il percentile (testa del file). `simboli` e `trigger` danno l'ordine dentro la stessa barra.
    Ogni caso: (data, simbolo, trigger, probabilità).
    """

    def __init__(self, simboli, trigger, finestra: int = FINESTRA_ML):
        self.ordine_s = {s: i for i, s in enumerate(simboli)}
        self.ordine_t = {t: i for i, t in enumerate(trigger)}
        self.finestra = int(finestra)
        self.chiavi: list[tuple] = []        # (ns, simbolo, trigger) in ordine
        self.prob: list[float] = []
        self.visti: set = set()

    def _chiave(self, data, simbolo, trigger) -> tuple:
        t = pd.Timestamp(data)
        t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
        return int(t.value), self.ordine_s[simbolo], self.ordine_t[trigger]

    def aggiungi(self, casi) -> int:
        """Aggiunge i casi (righe con data, moneta o simbolo, trigger, probabilita) al loro posto; un caso già visto (stessa
        barra, simbolo e trigger) non si aggiunge due volte. Ritorna quanti ne ha aggiunti."""
        n = 0
        for r in casi:
            simbolo = r.get("simbolo", r.get("moneta"))
            k = self._chiave(r["data"], simbolo, r["trigger"])
            if k in self.visti:
                continue
            i = bisect.bisect_right(self.chiavi, k)
            self.chiavi.insert(i, k)
            self.prob.insert(i, float(r["probabilita"]))
            self.visti.add(k)
            n += 1
        return n

    def percentile(self, probabilita: float, data) -> float:
        """Il percentile di una probabilità alla barra `data`: fra gli ultimi `finestra` casi con barra prima, la quota
        di quelli non più alti, in percento; NaN se prima ce ne sono meno di `finestra`."""
        t = self._chiave(data, next(iter(self.ordine_s)), next(iter(self.ordine_t)))[0]
        s = bisect.bisect_left(self.chiavi, (t, -1, -1))
        if s < self.finestra:
            return float("nan")
        w = np.sort(np.asarray(self.prob[s - self.finestra: s], dtype=float))
        return float(100.0 * np.searchsorted(w, float(probabilita), side="right") / self.finestra)

    def __len__(self) -> int:
        return len(self.prob)

    def ultima_data(self) -> pd.Timestamp | None:
        return pd.Timestamp(self.chiavi[-1][0], tz="UTC") if self.chiavi else None

    def taglia(self, tenere: int) -> None:
        """Tiene in memoria solo gli ultimi `tenere` casi (bastano per il percentile)."""
        if len(self.chiavi) > tenere:
            via = len(self.chiavi) - tenere
            del self.chiavi[:via], self.prob[:via]
