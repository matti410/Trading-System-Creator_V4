"""
I dati della fabbrica in tre pezzi (docs/82 P1, lavoro L3a).

    confini = Confini.da_config(config["confini"])
    lista = carica_pezzi(["BINANCE_PERP_BTCUSDT", "BINANCE_PERP_ETHUSDT"], "M15", confini, "dati", profilo)
    pezzi = lista["BINANCE_PERP_BTCUSDT"]  # i pezzi di una moneta (Pezzi)
    pezzi.ricerca, pezzi.selezione        # OHLCV con indice UTC, già tagliati
    pezzi.funding["ricerca"]              # il funding del pezzo (None sullo spot)
    pezzi.costi("ricerca")                # i costi del profilo (profili.costi_profilo) sul pezzo tagliato
    pezzi.apri_cassaforte(permesso)       # solo con il permesso che crea cassaforte.py (L4)
    orologio({m: df.index for m, df in ...}, minuti)   # docs/82 §14.2: il numero della barra dall'ora

- I confini sono una data di inizio e tre durate in ore (docs/82 §6): ricerca, selezione e cassaforte sono intervalli
  di tempo chiusi a sinistra e aperti a destra, gli stessi su ogni timeframe. Una barra sta nel pezzo in cui cade il
  suo inizio. Le barre prima dell'inizio e dopo la fine della cassaforte restano fuori.
- Si legge con exchange.leggi_csv e gli stessi controlli di vetrina.carica_storico, che però accetta solo da M5 a H4:
  la fabbrica va da M1 a D1 (decisione del 07/11, docs/82 §8). Solo symbol da exchange.
- La cassaforte è sigillata: alla lettura le sue barre si buttano subito e in memoria non resta nulla. Si rilegge dal
  disco solo con un PermessoCassaforte, che crea cassaforte.py (L4) dopo aver congelato l'elenco delle strategie.
- Nessun limite agli ingressi in cassaforte (10/11, docs/81 §2): niente finestra scorrevole né controllo delle
  sovrapposizioni.
- Più monete (20/11, docs/82 §14.1): le stesse date di calendario per tutte le monete della lista; una moneta più
  giovane ha solo meno barre (i suoi dati possono partire dopo l'inizio della ricerca). Ogni pezzo di ogni moneta deve
  avere almeno due barre. L'orologio comune (§14.2): il numero della barra viene dall'ora, (ora − prima ora della
  lista) / durata della barra, così una moneta più giovane o con barre mancanti resta allineata per ora.
- Flusso nuovo (docs/89 §3 passo 1, 08/12): i pezzi hanno anche il volume comprato a mercato (TakerBuyVolume, NaN dove
  manca e su Bybit), che entra nell'impronta del pezzo (D12). indicatori_fabbrica(grezzo) = gli indicatori di sempre
  (aggiungi_indicatori sulle sole 5 colonne OHLCV) più le colonne di flusso (indicatori.colonne_flusso, finestre
  FINESTRE_ML), agganciate per data e ora: la usano ricerca, selezione, cassaforte e in-sample.
- Il profilo di mercato (docs/95 §1, K1, 13/12): carica_pezzi riceve il profilo (di base quello di oggi in profili/,
  dal nome dei symbol; le celle passano la copia della ricerca, profili.copia_profilo). I pezzi lo tengono
  (Pezzi.profilo): costi, specifiche, rollover e giornata vengono da lì (profili.costi_profilo, imposta_mercato). Un
  symbol che non è nel profilo si ferma. (14/12, K3) Anche i CSV dei CFD (dati/PEPPERSTONE_RAZOR_<SIMBOLO>_<TF>.csv, ora
  UTC, con la colonna spread che exchange.leggi_csv non legge): il pip con il nome corto (profili.nome_tabella), il
  volume comprato vuoto (NaN), come su Bybit.
- Indicatori salvati su disco (docs/91 §2, F1, 11/12): tutti passano da indicatori_pezzo(pezzi, tipo), tipo =
  "ricerca", "ricerca+selezione" (anche l'in-sample della cella 8) o "tutto" (solo con le barre della cassaforte, cioè
  dopo il permesso). Un file per moneta, timeframe e tipo in dati_indicatori/ del progetto, con dentro l'impronta delle
  barre e del codice (impronta_codice: i file di engine/, le versioni, giornata e rollover attivi): impronta uguale =
  si rilegge, diversa o file rotto = si ricalcola e si sovrascrive. Stesso DataFrame, al bit.
"""
from __future__ import annotations

import hashlib
import math
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.exchange import controlla_storico, copertura_funding, leggi_csv, leggi_volume_comprato
from engine.livelli import GIORNATA_UTC, imposta_giornata
from engine.profili import costi_profilo, ha_tenuta, imposta_mercato, leggi_profilo, nome_profilo, specifiche
from engine.quarantena import imposta_rollover, passo_barre

from .blocchi import MINUTI_TIMEFRAME

PEZZI = ("ricerca", "selezione", "cassaforte")
APERTI = ("ricerca", "selezione")
COLONNE = ("Open", "High", "Low", "Close", "Volume")
COMPRATO = "TakerBuyVolume"                     # exchange.COLONNA_COMPRATO: il volume comprato a mercato
COLONNE_FLUSSO = ("sbil", "accordo", "assorb", "pct")   # da indicatori.colonne_flusso; «delta» no: è in monete


def _utc(t) -> pd.Timestamp:
    t = pd.Timestamp(t)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _durata(ore, nome: str) -> pd.Timedelta:
    if isinstance(ore, bool) or not isinstance(ore, (int, float)) or not math.isfinite(ore) or not ore > 0:
        raise ValueError(f"confini: {nome} deve essere un numero di ore maggiore di zero, non {ore!r}")
    return pd.Timedelta(seconds=round(float(ore) * 3600.0))


@dataclass(frozen=True)
class Confini:
    """Una data di inizio (UTC) e le durate dei tre pezzi, in ore."""
    inizio: pd.Timestamp
    ricerca_ore: float
    selezione_ore: float
    cassaforte_ore: float

    @classmethod
    def da_config(cls, c: dict) -> "Confini":
        attesi = {"inizio", "ricerca_ore", "selezione_ore", "cassaforte_ore"}
        if not isinstance(c, dict) or set(c) != attesi:
            raise ValueError(f"confini: servono esattamente {sorted(attesi)}, non {sorted(c) if isinstance(c, dict) else c!r}")
        try:
            inizio = _utc(c["inizio"])
        except (ValueError, TypeError) as e:
            raise ValueError(f"confini: inizio {c['inizio']!r} non è una data") from e
        for nome in ("ricerca_ore", "selezione_ore", "cassaforte_ore"):
            _durata(c[nome], nome)
        return cls(inizio, float(c["ricerca_ore"]), float(c["selezione_ore"]), float(c["cassaforte_ore"]))

    def limiti(self) -> dict:
        """{pezzo: (da, a)}: ogni pezzo va da `da` compreso ad `a` escluso."""
        a = self.inizio
        b = a + _durata(self.ricerca_ore, "ricerca_ore")
        c = b + _durata(self.selezione_ore, "selezione_ore")
        d = c + _durata(self.cassaforte_ore, "cassaforte_ore")
        return {"ricerca": (a, b), "selezione": (b, c), "cassaforte": (c, d)}

    @property
    def tratto_cassaforte(self) -> tuple:
        return self.limiti()["cassaforte"]


class PermessoCassaforte:
    """
    Il permesso di leggere la cassaforte di un tratto. Lo crea solo cassaforte.py (L4), dopo che l'elenco delle
    strategie che entrano è congelato e scritto nel registro. Qui serve solo a riconoscerlo.
    """

    def __init__(self, symbol: str, timeframe: str, tratto: tuple):
        self.symbol, self.timeframe, self.tratto = symbol, timeframe, (_utc(tratto[0]), _utc(tratto[1]))


def impronta_pezzo(df: pd.DataFrame) -> str:
    """L'impronta (sha256) di un pezzo: istanti delle barre, prezzi OHLCV e volume comprato a mercato (D12), byte per
    byte."""
    h = hashlib.sha256()
    h.update(np.ascontiguousarray(pd.DatetimeIndex(df.index).as_unit("ns").asi8).tobytes())
    for col in (*COLONNE, COMPRATO):
        h.update(col.encode("utf-8"))
        h.update(np.ascontiguousarray(df[col].to_numpy(dtype=np.float64)).tobytes())
    return h.hexdigest()


def indicatori_fabbrica(grezzo: pd.DataFrame) -> pd.DataFrame:
    """
    (docs/89 §2 e §3 passo 1) Gli indicatori della fabbrica: aggiungi_indicatori sulle sole colonne OHLCV (se vedesse il
    volume comprato toglierebbe le barre dove manca), più le colonne di flusso sbil_W, accordo_W, assorb_W, pct_W con W
    in FINESTRE_ML, calcolate sul grezzo intero e agganciate PER DATA E ORA alle barre rimaste (aggiungi_indicatori
    toglie il riscaldamento in testa). Senza la colonna del volume comprato le colonne di flusso sono vuote (NaN). Il
    volume comprato resta accanto (serve all'impronta dei pezzi, impronta_pezzo).
    """
    from engine.indicatori import FINESTRE_ML, aggiungi_indicatori, colonne_flusso
    df = aggiungi_indicatori(grezzo[list(COLONNE)])
    sorgente = grezzo[["Close", "Volume"]].copy()
    sorgente[COMPRATO] = grezzo[COMPRATO] if COMPRATO in grezzo.columns else np.nan
    flusso = colonne_flusso(sorgente, FINESTRE_ML)
    nomi = [f"{c}_{w}" for w in FINESTRE_ML for c in COLONNE_FLUSSO]
    return df.join(sorgente[[COMPRATO]], how="left").join(flusso[nomi], how="left")


def _taglia(df: pd.DataFrame, da: pd.Timestamp, a: pd.Timestamp) -> pd.DataFrame:
    idx = pd.DatetimeIndex(df.index)
    return df.iloc[idx.searchsorted(da, side="left"): idx.searchsorted(a, side="left")].copy()


def imposta_mercato_crypto() -> None:
    """Mercato 24/7, prezzi degli scambi: nessun rollover e giornata delle 00:00 UTC (le impostazioni di ogni profilo
    crypto; la fabbrica chiama profili.imposta_mercato con il suo profilo, i collaudi anche questa). Sono impostazioni
    globali del motore: ogni processo della ricerca le rifà da sé, se no quarantena e livelli cambierebbero con i
    processi."""
    imposta_rollover(None)
    imposta_giornata(GIORNATA_UTC)


def percorso_storico(symbol: str, timeframe: str, cartella) -> str:
    return os.path.join(str(cartella), f"{symbol}_{timeframe}.csv")


def _leggi(symbol: str, timeframe: str, cartella, profilo: dict) -> pd.DataFrame:
    """Lo storico intero, con i controlli di vetrina.carica_storico per i symbol da exchange, e il volume comprato a
    mercato (exchange.leggi_volume_comprato: NaN dove manca). Si ferma se il symbol non è nel profilo."""
    try:
        specifiche(symbol, profilo)          # con il pip di engine/simboli.py (14/12, K3: anche per i CFD, nome corto)
    except KeyError as e:
        raise ValueError(str(e).strip('"')) from e
    if timeframe not in MINUTI_TIMEFRAME:
        raise ValueError(f"timeframe {timeframe!r} non previsto: {sorted(MINUTI_TIMEFRAME)}")
    percorso = percorso_storico(symbol, timeframe, cartella)
    if not os.path.exists(percorso):
        raise FileNotFoundError(f"Non trovo {percorso}: serve il CSV dello storico {timeframe} di {symbol} "
                                "(scaricalo con scarica_dati_crypto.py).")
    imposta_mercato(profilo)
    df = leggi_csv(percorso)
    attesa = pd.Timedelta(minutes=MINUTI_TIMEFRAME[timeframe])
    if len(df) < 2 or passo_barre(df.index) != attesa:
        raise ValueError(f"{percorso}: le barre non sono da {timeframe}.")
    df[COMPRATO] = leggi_volume_comprato(percorso).reindex(df.index)
    return df


def _funding(symbol: str, df: pd.DataFrame, da: pd.Timestamp, a: pd.Timestamp, cartella,
             profilo: dict) -> pd.DataFrame | None:
    """Il funding che copre le barre di `df`, tagliato al pezzo (da `da` compreso ad `a` escluso): None se il profilo
    non ha il funding (spot; i CFD pagano lo swap, che i costi contano dal profilo: profili.tabella_swap, K4)."""
    if not ha_tenuta(profilo) or profilo["mercato"]["tenuta"]["valore"] != "funding":
        return None
    from engine.vetrina import carica_funding
    f = carica_funding(symbol, df, cartella)
    istanti = pd.DatetimeIndex(f.index)
    f = f[(istanti >= da) & (istanti < a)].copy()
    motivo = copertura_funding(f, df)
    if motivo is not None:
        raise ValueError(f"il funding di {symbol} non copre il pezzo: {motivo}")
    return f


class Pezzi:
    """Ricerca e selezione aperte, la cassaforte sigillata (vedi la testa del file)."""

    def __init__(self, symbol, timeframe, confini: Confini, cartella, ricerca, selezione, funding, controlli,
                 profilo: dict):
        self.symbol, self.timeframe, self.confini, self.cartella = symbol, timeframe, confini, str(cartella)
        self.profilo = profilo
        self.ricerca, self.selezione = ricerca, selezione
        self.funding = funding
        self.controlli = controlli
        self.impronte = {nome: impronta_pezzo(getattr(self, nome)) for nome in APERTI}

    def df(self, nome: str) -> pd.DataFrame:
        if nome not in APERTI:
            raise ValueError(f"pezzo {nome!r}: aperti sono solo {APERTI}; la cassaforte si apre con apri_cassaforte")
        return getattr(self, nome)

    def costi(self, nome: str) -> dict:
        """I costi del pezzo, dal profilo (profili.costi_profilo), calcolati sul pezzo tagliato."""
        return costi_profilo(self.profilo, self.symbol, self.df(nome), self.funding[nome], self.cartella, self.timeframe)

    def verifica_impronte(self) -> None:
        """Si ferma se un pezzo aperto è cambiato dopo la lettura."""
        for nome in APERTI:
            if impronta_pezzo(getattr(self, nome)) != self.impronte[nome]:
                raise ValueError(f"il pezzo {nome} è cambiato dopo la lettura: la ricerca si ferma.")

    def apri_cassaforte(self, permesso) -> dict:
        """{"df", "funding"} della cassaforte, riletti dal disco. Senza il permesso del tratto giusto si ferma."""
        if not isinstance(permesso, PermessoCassaforte):
            raise PermissionError("la cassaforte si apre solo con il permesso creato da cassaforte.py (docs/82 P8).")
        if (permesso.symbol, permesso.timeframe, permesso.tratto) != (self.symbol, self.timeframe,
                                                                        self.confini.tratto_cassaforte):
            raise PermissionError("il permesso è di un'altra cassaforte (symbol, timeframe o tratto diversi).")
        da, a = self.confini.tratto_cassaforte
        df = _taglia(_leggi(self.symbol, self.timeframe, self.cartella, self.profilo), da, a)
        return {"df": df, "funding": _funding(self.symbol, df, da, a, self.cartella, self.profilo)}


def _pezzi_moneta(symbol: str, timeframe: str, confini: Confini, cartella, profilo: dict) -> Pezzi:
    """I pezzi di una moneta: legge lo storico, lo taglia subito, la cassaforte resta sigillata."""
    df = _leggi(symbol, timeframe, cartella, profilo)
    limiti = confini.limiti()
    idx = pd.DatetimeIndex(df.index)
    passo = pd.Timedelta(minutes=MINUTI_TIMEFRAME[timeframe])
    fine = limiti["cassaforte"][1]
    if idx[-1] < fine - passo:
        raise ValueError(f"{symbol}: la cassaforte finisce il {fine:%d/%m/%Y %H:%M} UTC, i dati il "
                         f"{idx[-1]:%d/%m/%Y %H:%M}: aggiorna lo storico o accorcia i confini.")
    pezzi = {nome: _taglia(df, *limiti[nome]) for nome in APERTI}
    cassaforte = _taglia(df, *limiti["cassaforte"])
    del df, idx                       # la cassaforte non resta in memoria
    for nome, p in (*pezzi.items(), ("cassaforte", cassaforte)):
        if len(p) < 2:
            raise ValueError(f"{symbol}: il pezzo {nome} è vuoto (i dati partono dopo, o i confini sono sbagliati).")
    del cassaforte
    funding = {nome: _funding(symbol, pezzi[nome], *limiti[nome], cartella, profilo) for nome in APERTI}
    controlli = {nome: controlla_storico(pezzi[nome], timeframe) for nome in APERTI}
    return Pezzi(symbol, timeframe, confini, cartella, pezzi["ricerca"], pezzi["selezione"], funding, controlli,
                 profilo)


class PezziLista:
    """I pezzi di ogni moneta della lista (docs/82 §14.1), con le stesse date di calendario: lista[symbol] = Pezzi."""

    def __init__(self, monete, timeframe, confini: Confini, cartella, per_moneta: dict, profilo: dict):
        self.monete, self.timeframe, self.confini, self.cartella = list(monete), timeframe, confini, str(cartella)
        self.per_moneta = dict(per_moneta)
        self.profilo = profilo

    def __getitem__(self, symbol: str) -> Pezzi:
        return self.per_moneta[symbol]

    def __iter__(self):
        return iter(self.monete)

    @property
    def impronte(self) -> dict:
        """{symbol: {ricerca, selezione}}: le impronte dei pezzi aperti di ogni moneta."""
        return {m: dict(self.per_moneta[m].impronte) for m in self.monete}

    def barre(self, nome: str) -> dict:
        """{symbol: barre del pezzo `nome`}."""
        return {m: len(self.per_moneta[m].df(nome)) for m in self.monete}

    def verifica_impronte(self) -> None:
        for m in self.monete:
            self.per_moneta[m].verifica_impronte()

    def usa_profilo(self, profilo: dict) -> None:
        """Il profilo da usare da qui in poi, per tutte le monete (la copia della ricerca, profili.copia_profilo)."""
        self.profilo = profilo
        for m in self.monete:
            self.per_moneta[m].profilo = profilo


def carica_pezzi(monete, timeframe: str, confini: Confini, cartella="dati", profilo: dict | None = None) -> PezziLista:
    """
    I pezzi di ogni moneta della lista (docs/82 §14.1): legge lo storico, lo taglia subito e tiene ricerca e selezione
    con il loro funding; la cassaforte resta sigillata. Si ferma se i dati di una moneta non arrivano alla fine della
    cassaforte o se un suo pezzo resta senza barre. Una moneta più giovane ha solo meno barre. `profilo` (docs/95, K1):
    il profilo di mercato da usare (le celle passano la copia della ricerca); senza, quello di oggi in profili/, dal
    nome dei symbol.
    """
    if isinstance(monete, str):
        raise ValueError("carica_pezzi vuole la lista delle monete (docs/82 §14), anche di una moneta sola.")
    profilo = profilo if profilo is not None else leggi_profilo(nome_profilo(monete))
    return PezziLista(monete, timeframe, confini, cartella,
                      {m: _pezzi_moneta(m, timeframe, confini, cartella, profilo) for m in monete}, profilo)


def orologio(indici: dict, minuti: float) -> dict:
    """
    L'orologio comune della lista (docs/82 §14.2): per ogni moneta il numero di ogni barra, (ora − prima ora della
    lista) / durata della barra, contato dalla prima barra di tutte le monete. Una moneta più giovane o con barre
    mancanti resta allineata per ora. `indici` = {symbol: DatetimeIndex}; ritorna {symbol: array di interi}.
    """
    passo = int(pd.Timedelta(minutes=float(minuti)).value)
    asi8 = {m: pd.DatetimeIndex(i).as_unit("ns").asi8 for m, i in indici.items()}
    origine = min(int(a[0]) for a in asi8.values() if len(a))
    out = {}
    for m, a in asi8.items():
        if ((a - origine) % passo).any():
            raise ValueError(f"{m}: una barra non cade all'inizio di una barra contata dalla prima ora della lista.")
        out[m] = (a - origine) // passo
    return out



# ------------------------------------------------------------------ gli indicatori salvati su disco (docs/91 §2, F1)
TIPI_INDICATORI = {"ricerca": "ricerca", "ricerca+selezione": "ricerca_selezione", "tutto": "tutto"}
PROGETTO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VARIABILE_CARTELLA = "TSC_INDICATORI"            # solo i collaudi la impostano: ogni suite la sua cartella


def cartella_indicatori() -> str:
    """dati_indicatori/ nella cartella del progetto, sulla macchina dove gira il notebook (docs/91 D1): fuori da
    Google Drive e da GitHub. I collaudi ne usano una loro (variabile d'ambiente TSC_INDICATORI, suite_rapida.py)."""
    return os.environ.get(VARIABILE_CARTELLA) or os.path.join(PROGETTO, "dati_indicatori")


def percorso_indicatori(symbol: str, timeframe: str, tipo: str) -> str:
    """Il file degli indicatori di una moneta, un timeframe e un tipo di pezzo: uno solo, sovrascritto (docs/91 §2)."""
    if tipo not in TIPI_INDICATORI:
        raise ValueError(f"tipo di pezzo {tipo!r}: usa uno di {list(TIPI_INDICATORI)}")
    return os.path.join(cartella_indicatori(), f"{symbol}_{timeframe}_{TIPI_INDICATORI[tipo]}.pkl")


def impronta_codice() -> str:
    """
    L'impronta del codice che calcola gli indicatori (docs/91 §2, D2 = A): sha256 di tutti i file .py di engine/
    (nome e contenuto, in ordine), delle versioni di numpy, pandas, TA-Lib e numba, e delle impostazioni globali del
    motore che cambiano gli indicatori: la giornata attiva (livelli) e il rollover attivo (quarantena). Un file calcolato
    con un altro codice o con altre impostazioni non si rilegge mai.
    """
    import numba
    import talib

    from engine.livelli import giornata_attiva
    from engine.quarantena import rollover_attivo
    radice = os.path.join(PROGETTO, "engine")
    h = hashlib.sha256()
    for cartella, sotto, nomi in os.walk(radice):
        sotto[:] = sorted(d for d in sotto if d != "__pycache__")
        for nome in sorted(nomi):
            if nome.endswith(".py"):
                percorso = os.path.join(cartella, nome)
                h.update(os.path.relpath(percorso, radice).replace(os.sep, "/").encode("utf-8") + b"\0")
                with open(percorso, "rb") as f:
                    h.update(f.read() + b"\0")
    altro = {"numpy": np.__version__, "pandas": pd.__version__, "talib": talib.__version__,
             "numba": numba.__version__, "giornata": giornata_attiva(), "rollover": rollover_attivo()}
    h.update(repr(sorted(altro.items())).encode("utf-8"))
    return h.hexdigest()


def _barre_pezzo(pezzi, tipo: str, cassaforte: pd.DataFrame | None) -> pd.DataFrame:
    """Le barre grezze del tipo di pezzo, attaccate come le attaccano ricerca, selezione, in-sample e cassaforte."""
    if tipo == "ricerca":
        return pezzi.ricerca
    if tipo == "ricerca+selezione":
        return pd.concat([pezzi.ricerca, pezzi.selezione])
    if tipo == "tutto":
        if cassaforte is None:
            raise PermissionError("gli indicatori «tutto» vogliono le barre della cassaforte, che si aprono solo con "
                                  "il permesso (Pezzi.apri_cassaforte).")
        return pd.concat([pezzi.ricerca, pezzi.selezione, cassaforte])
    raise ValueError(f"tipo di pezzo {tipo!r}: usa uno di {list(TIPI_INDICATORI)}")


def impronta_indicatori(pezzi, tipo: str, cassaforte: pd.DataFrame | None = None) -> dict:
    """{dati, codice}: l'impronta del file degli indicatori del tipo di pezzo (barre attaccate e codice)."""
    return {"dati": impronta_pezzo(_barre_pezzo(pezzi, tipo, cassaforte)), "codice": impronta_codice()}


def leggi_indicatori(percorso: str, impronta: dict) -> pd.DataFrame | None:
    """Il DataFrame del file, se c'è e ha esattamente quell'impronta; None se manca, è rotto o è di altri dati o codice."""
    import pickle
    if not os.path.exists(percorso):
        return None
    try:
        with open(percorso, "rb") as f:
            contenuto = pickle.load(f)
    except Exception:                                   # file troncato, pandas cambiato: si ricalcola
        return None
    if (not isinstance(contenuto, dict) or not isinstance(contenuto.get("df"), pd.DataFrame)
            or contenuto.get("impronta_dati") != impronta["dati"]
            or contenuto.get("impronta_codice") != impronta["codice"]):
        return None
    return contenuto["df"]


def scrivi_indicatori(percorso: str, impronta: dict, df: pd.DataFrame) -> None:
    """Scrive il file: prima nome.tmp, poi lo rinomina (un'interruzione a metà non lascia un file mezzo scritto)."""
    import pickle
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso + ".tmp", "wb") as f:
        pickle.dump({"impronta_dati": impronta["dati"], "impronta_codice": impronta["codice"], "df": df}, f,
                    protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(percorso + ".tmp", percorso)


def indicatori_pezzo(pezzi, tipo: str, cassaforte: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    (docs/91 §2, F1) Gli indicatori di un tipo di pezzo di una moneta (`pezzi` = i suoi Pezzi): "ricerca",
    "ricerca+selezione" (anche l'in-sample della cella 8: stesse barre, stesso file) o "tutto" (con `cassaforte` = le
    barre della cassaforte, che dà apri_cassaforte, cioè solo dopo il permesso: senza, si ferma). Si calcolano una volta
    con indicatori_fabbrica e si salvano; le volte dopo si rileggono se l'impronta (barre e codice) è la stessa.
    Impronta diversa o file rotto: si ricalcola e si sovrascrive. Il DataFrame è lo stesso, al bit.
    """
    grezzo = _barre_pezzo(pezzi, tipo, cassaforte)
    percorso = percorso_indicatori(pezzi.symbol, pezzi.timeframe, tipo)
    impronta = {"dati": impronta_pezzo(grezzo), "codice": impronta_codice()}
    df = leggi_indicatori(percorso, impronta)
    if df is None:
        df = indicatori_fabbrica(grezzo)
        scrivi_indicatori(percorso, impronta, df)
    return df
