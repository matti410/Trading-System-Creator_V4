"""
L'adattatore della Sessione del Lab per la fabbrica (docs/82 P9, lavoro L4b; più monete dal 20/11, §14.4): money
management, stress test e verifica dei trade di una strategia entrata in cassaforte, con le funzioni del Lab, senza
cambiarle.

    esito = cassaforte.esito_cassaforte(cartella_dati, id_ricerca)     # o quello di cassaforte.entra
    with sessioni(esito, id_strategia) as ss:         # {symbol: vetrina.Sessione}, una per moneta (apri_sessione)
    with sessioni_portafoglio(esito, ids) as gg:      # {id_strategia: {symbol: Sessione}} (docs/92, il portafoglio)
        money_management(ss)                          # schermata 7 su tutte le monete insieme (money_management_trade)
        stress_test(ss, mm)                           # schermata 9 su tutte le monete insieme, giorni interi
        verifica_trade(ss)                            # schermata 8a, moneta per moneta
        vetrina_verifica.lente(ss[symbol], mostra_trigger=False)    # 8b, su una moneta
    # all'uscita (anche dopo un errore) le condizioni temporanee escono dal catalogo: chiudi(s)

- In-sample = ricerca + selezione (gli indicatori su quei due pezzi, dati.indicatori_pezzo, i trade finiscono
  all'ultima barra della selezione); out-of-sample = la cassaforte, con i trade della cassaforte
  (cassaforte.EsitoCassaforte.trade) e le barre del pezzo di cassaforte, che ha gli indicatori calcolati su tutti e tre
  i pezzi. Così per la verifica e per lo stress test.
- Il money management (D17, docs/88 §4, 08/12): la percentuale si sceglie con il Monte Carlo sui SOLI trade della
  selezione (quelli dall'inizio della selezione in poi, presi dai trade in-sample, calcolati come sempre) e si applica
  al fuori campione = selezione + cassaforte, una curva sola; la cassaforte è la verifica pulita. Nella funzione del
  Lab «in-sample» = la selezione, «out-of-sample» = selezione + cassaforte (tabella_lista).
- Più monete (docs/82 §14.4): il money management è quello del Lab (vetrina.money_management_trade) sulla tabella dei
  trade di TUTTE le monete, in ordine d'ingresso, con le colonne ingresso, uscita e giorno e i lotti di ogni moneta
  (money_management.py, colonne facoltative): ogni trade prende i lotti dal capitale dei trade già chiusi in quel
  momento, la leva somma le posizioni aperte su tutte le monete, il Monte Carlo pesca giorni interi. La tabella
  della lista si passa alla funzione del Lab sostituendo per il tempo della chiamata le tre funzioni di
  engine/mm_adattatore.py che la costruiscono (_tabelle_lista); il Lab non cambia. Lo stress test pesca giorni interi
  (montecarlo.py, `giorni`) sui bp di tutte le monete. La verifica dei trade è quella del Lab, moneta per moneta.
- La verifica dei trade del Lab cerca trigger e filtri per nome nel catalogo (engine.registry). I blocchi della fabbrica
  si registrano per il tempo della Sessione con nomi FAB_SES_<n>_<blocco>: ogni nome restituisce la maschera già
  calcolata dalla fabbrica, letta per data, così non riparte da zero all'inizio della cassaforte. chiudi(s) li toglie.
- Il buy & hold sul grafico del conto (10/12, Mattia; buy_hold): il capitale diviso a parti uguali fra le monete,
  comprate alla chiusura della barra del primo trade fuori campione e tenute, letto alla data di uscita di ogni trade
  (la chiusura dell'ultima barra fino a quella data), senza costi né funding. Solo da leggere.
- Il portafoglio (docs/92 §3, 11/12): più strategie della stessa ricerca, entrate in cassaforte. sessioni_portafoglio
  apre una Sessione per strategia e moneta, con una MemoriaComune sola e gli indicatori dell'in-sample letti UNA volta
  per moneta (le stesse barre per tutte le strategie: lo stesso DataFrame, mai modificato); sessioni(esito, id) è il
  portafoglio di una strategia. money_management, stress_test, tabella_lista e bp_lista lavorano su un dizionario
  qualunque di Sessioni (le chiavi non contano: la moneta è s.symbol, la strategia s.fabbrica["id_strategia"]): i
  trade di tutte in un elenco solo, con la regola di più monete (P1 = A: due strategie aprono tutte e due, il tetto
  della leva somma tutte le posizioni aperte; P2 = A: una percentuale sola). A parità d'ingresso conta l'ordine del
  dizionario (strategie per numero, poi monete). Con una strategia sola, tutto come prima, al bit.
- La finestra delle soglie adattive della fabbrica va al money management (money_management_trade, finestra) e alla
  verifica (verifica_trade, finestra). Dal 29/11 (docs/82 §16, D4 = A) è di 500 barre su ogni timeframe, come le
  schermate del Lab (prima 125 ore, che sono 500 barre solo su M15).
"""
from __future__ import annotations

import contextlib
import itertools
from types import SimpleNamespace

import numpy as np
import pandas as pd

from engine import registry as reg
from engine.exchange import solo_long

from .blocchi import MINUTI_TIMEFRAME, blocchi_da_config
from .cache import BARRE_FINESTRA_SOGLIE, LAG_SOGLIE, Cache, MemoriaComune
from .dati import Confini, imposta_mercato_crypto, indicatori_pezzo
from .selezione import strategia_da_riga
from .valutatore import Costi, Valutatore, trade_completi

PREFISSO = "FAB_SES_"
LIMITE_CACHE_MB = 800           # docs/91 §3, D5: il tetto di TUTTE le cache delle sessioni aperte insieme (sessioni)
_CONTATORE = itertools.count(1)


def _serie(maschere: list[tuple[pd.Index, object]]) -> pd.Series:
    """Una serie booleana per data dai pezzi (indice, maschera)."""
    return pd.concat([pd.Series(m, index=i, dtype=bool) for i, m in maschere])


def _registra(prefisso: str, strategia, cache_is: Cache, cache_tutto: Cache, inizio: int, blocchi: dict) -> dict:
    """Trigger e filtri della strategia nel catalogo, con le maschere della fabbrica lette per data."""
    lato = strategia.lato
    nomi = {}
    df_is, df_tutto = cache_is.df, cache_tutto.df
    for nome_blocco in (strategia.trigger, *strategia.filtri):
        b = blocchi[nome_blocco]
        valori = strategia.valori_di(nome_blocco) or None
        serie = _serie([(df_is.index, b.maschera(cache_is, lato, valori)),
                        (df_tutto.index[inizio:], b.maschera(cache_tutto, lato, valori)[inizio:])])
        nome = f"{prefisso}{nome_blocco}"

        def funzione(d, _s=serie):
            return _s.reindex(d.index, fill_value=False).astype(bool)

        if nome_blocco == strategia.trigger:
            reg.register_entry(nome, direction=lato)(funzione)
        else:
            reg.register_filter(nome, direction=0 if b.neutro else lato)(funzione)
        nomi[nome_blocco] = nome
    return nomi


def chiudi(s) -> None:
    """Toglie dal catalogo le condizioni temporanee della Sessione. Si può chiamare più volte."""
    prefisso = getattr(s, "fabbrica", {}).get("prefisso")
    if prefisso:
        reg.remove_entries(prefisso)
        reg.remove_filters(prefisso)


def in_sample(config: dict, pezzi, strategia, blocchi: dict | None = None,
              segnali_ml: pd.Series | None = None, comune: MemoriaComune | None = None,
              df_is: pd.DataFrame | None = None) -> SimpleNamespace:
    """
    L'in-sample di una strategia su una moneta (`pezzi` = i Pezzi di quella moneta): ricerca + selezione attaccate, con
    i loro indicatori e i loro costi; i trade del motore completo finiscono all'ultima barra della selezione. Ritorna
    df, cache, costi, trades. La usano la Sessione e la scheda (schede.trade_da_scheda), così i trade sono gli stessi
    al bit. `segnali_ml` (docs/89 §3 passo 16): per una strategia ML, i sì/no del blocco ML di questa moneta per data,
    calcolati su tutte le monete insieme (cassaforte.EsitoCassaforte.segnali_ml); si agganciano per data. `comune`
    (docs/91 D5): la memoria con il tetto delle sessioni aperte insieme; senza, la cache ha la sua. `df_is` (docs/92
    §5): gli indicatori di ricerca + selezione di questa moneta già letti (indicatori_pezzo), condivisi fra le strategie
    di un portafoglio e mai modificati; None = si leggono qui, come prima.
    """
    from engine.vetrina import costi_storico
    symbol = pezzi.symbol
    blocchi = blocchi or {b.nome: b for b in blocchi_da_config(config)}
    imposta_mercato_crypto()
    grezzo_is = pd.concat([pezzi.ricerca, pezzi.selezione])
    funding_is = [f for f in (pezzi.funding["ricerca"], pezzi.funding["selezione"]) if f is not None]
    costi_is = dict(costi_storico(symbol, grezzo_is, funding=pd.concat(funding_is) if funding_is else None,
                                  df_prezzo=grezzo_is)[0])
    if df_is is None:
        df_is = indicatori_pezzo(pezzi, "ricerca+selezione")   # le barre di grezzo_is, dal file se c'è
    cache_is = Cache(df_is, LIMITE_CACHE_MB, comune)
    if segnali_ml is not None:
        from .ml import metti_maschera
        metti_maschera(cache_is, strategia, segnali_ml)
    v_is = Valutatore(list(blocchi.values()), cache_is, Costi(df_is, costi_is))
    return SimpleNamespace(df=df_is, cache=cache_is, costi=costi_is, trades=trade_completi(strategia, v_is, costi_is))


def apri_sessione(esito, id_strategia: str, moneta: str, comune: MemoriaComune | None = None,
                  df_is: pd.DataFrame | None = None):
    """
    Una vetrina.Sessione per una strategia entrata in cassaforte, su una moneta della lista (`esito` di cassaforte.entra
    o esito_cassaforte). Campi riempiti: symbol, timeframe, cartella, df, df_is, df_oos, trades_is, trades_oos, pip,
    spread_pips, costi, uscite, fs (pip_size, commission, risultati), filtro, filtri_scelti, trigger_long/short,
    entry_long/short, da_exchange, solo_long, unita, oos, H. In più `s.fabbrica`: prefisso, finestra, lag, strategia,
    id_ricerca, moneta. `comune` (docs/91 D5): la memoria con un tetto solo, LIMITE_CACHE_MB, per le cache di tutte le
    sessioni aperte insieme (sessioni); senza, le due cache di questa sessione ne hanno una loro, con lo stesso tetto.
    Una cache piena butta i valori usati meno di recente e li ricalcola se servono: i risultati non cambiano.
    `df_is` (docs/92 §5): gli indicatori dell'in-sample di questa moneta già letti, condivisi (in_sample).
    """
    from engine.vetrina import Sessione, impostazioni_uscite

    if id_strategia not in esito.trade:
        raise ValueError(f"la strategia {id_strategia} non è entrata in cassaforte in questo tratto: niente Sessione.")
    config = esito.config
    if moneta not in config["monete"]:
        raise ValueError(f"{moneta} non è nella lista di questa ricerca: {config['monete']}.")
    riga = next(x for e in esito.ingressi for x in e["strategie"] if x["id_strategia"] == id_strategia)
    pezzi, pezzo = esito.pezzi[moneta], esito.pezzo[moneta]
    timeframe = config["timeframe"]
    st = strategia_da_riga(riga, config["monete"], timeframe)
    segnali = None
    if st.trigger == "ML":                    # docs/89 §3 passo 16: i sì/no del blocco ML calcolati dalla cassaforte
        from .ml import config_con_ml
        config = config_con_ml(config, esito.ml, [st.valori_di("ML")["soglia"]])
        segnali = esito.segnali_ml[id_strategia][moneta]
    blocchi = {b.nome: b for b in blocchi_da_config(config)}

    # l'in-sample: ricerca + selezione, i trade finiscono all'ultima barra della selezione
    comune = comune if comune is not None else MemoriaComune(LIMITE_CACHE_MB)
    ins = in_sample(config, pezzi, st, blocchi, segnali, comune, df_is)
    df_is, cache_is, trades_is = ins.df, ins.cache, ins.trades

    # l'out-of-sample: la cassaforte, con i suoi trade riportati alle barre del suo pezzo
    df_oos = pezzo.df.iloc[pezzo.inizio:]
    trades_oos = esito.trade[id_strategia][moneta].copy()
    for c in ("EntryBar", "ExitBar"):
        trades_oos[c] = trades_oos[c] - pezzo.inizio
    if len(trades_oos) and not (pd.DatetimeIndex(df_oos.index[trades_oos["EntryBar"].to_numpy()])
                                .equals(pd.DatetimeIndex(trades_oos["EntryTime"]))):
        raise ValueError("i trade della cassaforte non tornano con le sue barre.")
    cache_tutto = Cache(pezzo.df, LIMITE_CACHE_MB, comune)
    if segnali is not None:
        from .ml import metti_maschera
        metti_maschera(cache_tutto, st, segnali)

    s = Sessione()
    prefisso = f"{PREFISSO}{next(_CONTATORE)}_"
    finestra = BARRE_FINESTRA_SOGLIE                # docs/82 §16, D4 = A: 500 barre su ogni timeframe
    s.fabbrica = {"prefisso": prefisso, "finestra": finestra, "lag": LAG_SOGLIE, "strategia": st,
                  "id_strategia": id_strategia, "id_ricerca": esito.ingressi[0]["id_ricerca"], "tratto": esito.tratto,
                  "moneta": moneta, "inizio_selezione": Confini.da_config(config["confini"]).limiti()["selezione"][0]}
    try:
        nomi = _registra(prefisso, st, cache_is, cache_tutto, pezzo.inizio, blocchi)
        s.fabbrica["nomi"] = dict(nomi)          # blocco -> nome temporaneo nel catalogo (L5b: per i nomi brevi)
        u = st.valori_di(st.uscita)
        lato = "long" if st.lato == 1 else "short"
        s.symbol, s.timeframe, s.cartella = moneta, timeframe, pezzi.cartella
        s.df, s.df_is, s.df_oos = pezzo.df, df_is, df_oos
        s.trades_is, s.trades_oos = trades_is, trades_oos
        s.costi = dict(pezzo.costi)
        s.pip = float(pezzo.costi["pip_size"])
        s.spread_pips = 0.0                 # sui symbol da exchange lo spread è fuori dal prezzo di fill (docs/71)
        s.da_exchange, s.solo_long, s.unita = True, solo_long(moneta), "bp"
        s.H = int(u["durata_barre"])
        s.uscite = impostazioni_uscite(s.H, s.H, u["perc_stop"] or 0.0, u["target"] or 0.0, st.uscita)
        trigger = nomi[st.trigger]
        s.trigger_long, s.trigger_short = ((trigger,), ()) if st.lato == 1 else ((), (trigger,))
        s.entry_long, s.entry_short = (trigger, None) if st.lato == 1 else (None, trigger)
        s.filtri_scelti = list(st.filtri)
        s.fs = SimpleNamespace(pip_size=s.pip, commission=float(pezzo.costi["commission"]), risultati=pd.DataFrame({
            "filtro": list(st.filtri),
            "filtro_long": [nomi[f] if lato == "long" else "—" for f in st.filtri],
            "filtro_short": [nomi[f] if lato == "short" else "—" for f in st.filtri]}))
        s.filtro = st.teoria_id
        s.oos = {"fabbrica": True, "tratto": esito.tratto["id"]}
    except Exception:
        chiudi(s)
        raise
    return s


@contextlib.contextmanager
def sessioni_portafoglio(esito, ids):
    """
    (docs/92 §3) {id_strategia: {symbol: Sessione}} per le strategie `ids` (nell'ordine dato) e tutte le monete della
    lista, dentro un blocco `with`: all'uscita, anche dopo un errore, chiudi(s) per ognuna. Le cache di tutte le
    sessioni hanno un tetto solo, LIMITE_CACHE_MB in tutto (docs/91 D5). Gli indicatori dell'in-sample si leggono una
    volta per moneta e tutte le strategie usano lo stesso DataFrame (docs/92 §5).
    """
    aperte = {}
    comune = MemoriaComune(LIMITE_CACHE_MB)
    try:
        imposta_mercato_crypto()
        condivisi = {}
        for i in ids:
            aperte[i] = {}
            for m in esito.config["monete"]:
                if m not in condivisi:
                    condivisi[m] = indicatori_pezzo(esito.pezzi[m], "ricerca+selezione")
                aperte[i][m] = apri_sessione(esito, i, m, comune, condivisi[m])
        yield aperte
    finally:
        for g in aperte.values():
            for s in g.values():
                chiudi(s)


@contextlib.contextmanager
def sessioni(esito, id_strategia: str):
    """{symbol: Sessione} per tutte le monete della lista: il portafoglio di una strategia (sessioni_portafoglio)."""
    with sessioni_portafoglio(esito, [id_strategia]) as gg:
        yield gg[id_strategia]


# ------------------------------------------------------------------ money management (schermata 7, §14.4)
def _tabella_moneta(s, m: str, misura: str, trades, df) -> pd.DataFrame:
    """engine/mm_adattatore.tabella_trade dei trade di una moneta, con i suoi pip, costi, lotti e ATR sullo storico
    intero (s.df, come il Lab con storia=s.df)."""
    from engine.indicatori import atr_giornaliero_chiuso
    from engine.simboli import lotti_symbol
    u = s.uscite
    t = _originali["tabella_trade"](trades, df, symbol=m, pip=s.fs.pip_size, commission=s.fs.commission or 0.0,
                                     spread_pips=0.0, perc_sl=u["perc_sl"], n_barre_long=u["n_barre_long"],
                                     n_barre_short=u["n_barre_short"], finestra=s.fabbrica["finestra"],
                                     lag=s.fabbrica["lag"], cartella=s.cartella, misura=misura,
                                     atr=atr_giornaliero_chiuso(s.df))
    lim = lotti_symbol(m)
    return t.assign(moneta=m, lotto_minimo=float(lim["minimo"]), lotto_passo=float(lim["passo"]),
                    lotto_massimo=float(lim["massimo"]))


def _dalla_selezione(t: pd.DataFrame, inizio) -> pd.DataFrame:
    """Le righe della tabella con l'ingresso dall'inizio della selezione in poi."""
    return t[pd.DatetimeIndex(t["entrata"]) >= inizio] if len(t) else t


def tabella_lista(ss: dict, misura: str, periodo: str) -> pd.DataFrame:
    """
    La tabella dei trade di tutte le Sessioni di `ss` (tutte le monete; con il portafoglio, docs/92, tutte le strategie)
    per money_management.py (_tabella_moneta per ogni Sessione), in ordine d'ingresso (a parità, nell'ordine di `ss`),
    con le colonne facoltative di §14.4: ingresso, uscita, giorno (UTC) e i lotti della moneta di ogni trade. `periodo`
    (D17, docs/88 §4): "is" = i trade della selezione (dall'inizio della selezione, fra i trade in-sample), su cui si
    sceglie la percentuale; "oos" = selezione + cassaforte.
    """
    return _lista(ss, misura, periodo)[0]


def _lista(ss: dict, misura: str, periodo: str) -> tuple[pd.DataFrame, np.ndarray]:
    """tabella_lista e, riga per riga, l'id della strategia del trade (docs/92 §3.5): fuori dalla tabella, che resta
    quella di prima."""
    _salva_originali()
    parti = []
    for s in ss.values():
        m, i = s.symbol, s.fabbrica["id_strategia"]
        selezione = _dalla_selezione(_tabella_moneta(s, m, misura, s.trades_is, s.df_is), s.fabbrica["inizio_selezione"])
        parti.append((selezione, i))
        if periodo == "oos":
            parti.append((_tabella_moneta(s, m, misura, s.trades_oos, s.df_oos), i))
    parti = [p for p in parti if len(p[0])] or parti[:1]
    tab = pd.concat([p for p, _ in parti], ignore_index=True) if parti else pd.DataFrame()
    chi = (np.concatenate([np.full(len(p), i, dtype=object) for p, i in parti]) if parti
           else np.empty(0, dtype=object))
    if len(tab):
        tab = tab.sort_values("entrata", kind="mergesort")
        chi = chi[tab.index.to_numpy()]
        tab = tab.reset_index(drop=True)
    tab["ingresso"] = tab["entrata"] if len(tab) else pd.Series(dtype="datetime64[ns, UTC]")
    tab["giorno"] = pd.DatetimeIndex(tab["entrata"]).floor("D") if len(tab) else pd.Series(dtype="datetime64[ns, UTC]")
    return tab, chi


_originali: dict = {}


def _salva_originali() -> None:
    from engine import mm_adattatore as ad
    if not _originali:
        _originali.update(tabella_trade=ad.tabella_trade, trade_per_anno=ad.trade_per_anno,
                          limiti_symbol=ad.limiti_symbol)


@contextlib.contextmanager
def _tabelle_lista(ss: dict):
    """
    Per il tempo del blocco, le tre funzioni di engine/mm_adattatore.py che money_management_trade chiama danno la lista
    (§14.4): tabella_trade la tabella di tutte le monete (tabella_lista; il primo argomento è «is» o «oos»),
    trade_per_anno i trade della selezione di tutte le monete diviso gli anni della selezione (D17), limiti_symbol i
    limiti della prima moneta per la leva (i lotti di ogni trade vengono dalle colonne lotto_*). All'uscita tornano
    quelle di prima.
    """
    from engine import mm_adattatore as ad
    _salva_originali()
    tabelle, strategie = {}, {}

    def tabella(trades, df, **k):
        chiave = ("volatilita" if str(k["misura"]).lower().startswith("volatilit") else "stop", trades)
        if chiave not in tabelle:
            tabelle[chiave], strategie[chiave] = _lista(ss, chiave[0], trades)
        return tabelle[chiave]

    def per_anno(trades, df):
        primo = next(iter(ss.values()))
        inizio = primo.fabbrica["inizio_selezione"]
        anni = (primo.df_is.index[-1] - inizio).total_seconds() / (365.25 * 86400)
        n = sum(int((pd.DatetimeIndex(s.trades_is["EntryTime"]) >= inizio).sum()) for s in ss.values())
        return n / anni if anni > 0 else float("nan")

    def limiti(symbol, leva=True, valore_leva=None):
        return _originali["limiti_symbol"](next(iter(ss.values())).symbol, leva=leva, valore_leva=valore_leva)

    ad.tabella_trade, ad.trade_per_anno, ad.limiti_symbol = tabella, per_anno, limiti
    try:
        yield SimpleNamespace(tabelle=tabelle, strategie=strategie)
    finally:
        ad.tabella_trade = _originali["tabella_trade"]
        ad.trade_per_anno = _originali["trade_per_anno"]
        ad.limiti_symbol = _originali["limiti_symbol"]


def money_management(ss: dict, capitale: float = 10_000.0, drawdown_max_pct: float = 20.0, anni: float = 1.0,
                     modello: str = "volatilità", leva: float | None = None, simulazioni: int | None = None) -> dict:
    """
    Schermata 7 per la fabbrica, su tutte le monete insieme (docs/82 §14.4): vetrina.money_management_trade (la funzione
    che la schermata del Lab chiama) sulla tabella della lista (_tabelle_lista), con la finestra delle soglie in barre
    del timeframe e il lag della fabbrica. D17: «in-sample» = la selezione, «out-of-sample» = selezione + cassaforte
    (le date passate vanno dall'inizio della selezione). Sul grafico del conto la linea del buy & hold (buy_hold), solo
    da leggere. Salva in s.mm di ogni Sessione, come il Lab. `ss` = un dizionario di Sessioni: una strategia
    ({symbol: Sessione}) o un portafoglio (docs/92, una Sessione per strategia e moneta). In più, fuori dalle tabelle di
    prima, "strategia_oos": l'id della strategia di ogni riga di tabella_oos (docs/92 §3.5).
    simulazioni: None = quelle del Lab (vetrina.SIMULAZIONI_MM); meno solo nei collaudi.
    """
    from engine.vetrina import SIMULAZIONI_MM, money_management_trade
    if leva is not None and float(leva) == 0:
        leva = None
    primo = next(iter(ss.values()))
    u = primo.uscite
    monete = list(dict.fromkeys(s.symbol for s in ss.values()))
    titolo = ", ".join(m.rsplit("_", 1)[1][:-4] for m in monete)      # solo le monete: le strategie non vanno sui grafici
    chiusure = {s.symbol: s.df["Close"] for s in ss.values()}
    with _tabelle_lista(ss) as lista:
        out = money_management_trade(
            primo.symbol, "is", primo.df_is.loc[primo.fabbrica["inizio_selezione"]:], "oos",
            primo.df.loc[primo.fabbrica["inizio_selezione"]:], pip=primo.fs.pip_size,
            commission=primo.fs.commission or 0.0, spread_pips=0.0, perc_sl=u["perc_sl"],
            n_barre_long=u["n_barre_long"], n_barre_short=u["n_barre_short"], finestra=primo.fabbrica["finestra"],
            lag=primo.fabbrica["lag"], cartella=primo.cartella, capitale=capitale, drawdown_max_pct=drawdown_max_pct,
            anni=anni, titolo=titolo, modello=modello, storia=None, leva=leva,
            inizio_cassaforte=primo.df_oos.index[0],
            simulazioni=SIMULAZIONI_MM if simulazioni is None else int(simulazioni),
            buy_hold=lambda tab: buy_hold(chiusure, tab["entrata"], tab["uscita"], capitale))
    out["strategia_oos"] = next((lista.strategie[k] for k, t in lista.tabelle.items() if t is out["tabella_oos"]),
                                np.empty(0, dtype=object))
    for s in ss.values():
        s.mm = out
        s.tabelle["money_management"] = {"rischio": out["rischio"], "sintesi": out["sintesi"]}
    return out


def buy_hold(chiusure: dict, entrate, uscite, capitale: float) -> np.ndarray:
    """
    (10/12) La linea del buy & hold sul grafico del conto della cella 8, solo da leggere. `chiusure` = {moneta: serie
    Close con le date}: `capitale` diviso a parti uguali fra le monete, comprate alla chiusura della barra del primo
    trade (la prima di `entrate`) e tenute. Il valore in dollari alla data di ogni uscita (`uscite`, nell'ordine dei
    trade): la chiusura dell'ultima barra fino a quella data. Senza costi né funding.
    """
    uscite = pd.DatetimeIndex(uscite)
    if not len(uscite):
        return np.zeros(0)
    inizio = pd.DatetimeIndex(entrate).min()
    quota = float(capitale) / len(chiusure)
    valore = np.zeros(len(uscite))
    for m, c in chiusure.items():
        prezzi = c.to_numpy(dtype=float)
        i0 = int(c.index.searchsorted(inizio, side="right")) - 1
        if i0 < 0:
            raise ValueError(f"{m}: nessuna barra fino al primo trade ({inizio}).")
        valore += quota * prezzi[c.index.searchsorted(uscite, side="right") - 1] / prezzi[i0]
    return valore


def _una_per_moneta(ss: dict) -> dict:
    """{symbol: la prima Sessione di quella moneta}, nell'ordine di `ss` (docs/92: le monete una volta sola)."""
    out = {}
    for s in ss.values():
        out.setdefault(s.symbol, s)
    return out


# ------------------------------------------------------------------ stress test (schermata 9, §14.4)
def bp_lista(ss: dict) -> pd.DataFrame:
    """I bp netti di tutti i trade (in-sample poi cassaforte), in ordine d'ingresso, con moneta e giorno d'ingresso.
    `ss` = un dizionario di Sessioni (una strategia, o il portafoglio di docs/92)."""
    from engine.metriche import bp_per_trade
    righe = []
    for periodo in ("is", "oos"):
        parti = []
        for s in ss.values():
            m = s.symbol
            t = s.trades_is if periodo == "is" else s.trades_oos
            if len(t):
                _, netti = bp_per_trade(t, s.fs.pip_size, s.fs.commission or 0.0)
                parti.append(pd.DataFrame({"ingresso": pd.DatetimeIndex(t["EntryTime"]), "moneta": m,
                                           "bp": netti.to_numpy(dtype=float)}))
        if parti:
            righe.append(pd.concat(parti, ignore_index=True).sort_values("ingresso", kind="mergesort"))
    tab = pd.concat(righe, ignore_index=True) if righe else pd.DataFrame(columns=["ingresso", "moneta", "bp"])
    tab = tab[np.isfinite(tab["bp"].to_numpy(dtype=float))].reset_index(drop=True)
    tab["giorno"] = pd.DatetimeIndex(tab["ingresso"]).floor("D")
    return tab


def stress_test(ss: dict, mm: dict | None = None, drawdown_max_usd: float = 10_000.0,
                simulazioni: int = 20_000) -> dict:
    """
    Schermata 9 per la fabbrica, su tutte le monete insieme (docs/82 §14.4): il Monte Carlo del Lab (montecarlo.py) sui
    bp netti di tutti i trade, in-sample e cassaforte, pescando GIORNI interi (tutti i trade che si aprono quel giorno,
    su qualunque moneta). In bp vuol dire lo stesso valore in dollari a ogni trade: l'esposizione consigliata per trade
    viene dal drawdown sfortunato in bp, e i lotti di ogni moneta dal prezzo della sua ultima barra.
    `mm` = il money management della 7: il drawdown che accetti è capitale × drawdown %.
    Ritorna {"controllo", "montecarlo", "sizing", "drawdown_max_usd", "unita"}.
    """
    from engine import vetrina as v
    from engine.montecarlo import grafici_montecarlo, montecarlo_completo, yardstick
    from engine.simboli import info_symbol, lotti_symbol
    if mm is not None:
        drawdown_max_usd = mm["capitale"] * mm["drawdown_max_pct"] / 100.0
        origine = (f"dal money management qui sopra: {v._fmt(mm['capitale'], 0)} $ × "
                   f"{v._fmt(mm['drawdown_max_pct'], 1)} % = {v._fmt(drawdown_max_usd, 0)} $")
    else:
        origine = f"{v._fmt(float(drawdown_max_usd), 0)} $"
    tab = bp_lista(ss)
    valori, giorni = tab["bp"].to_numpy(dtype=float), tab["giorno"]
    with v._zitto():
        orizzonti = tuple(h for h in v.ORIZZONTI_MC if h <= max(len(valori), 10))
        yard = yardstick(valori, orizzonti=orizzonti, n_sim=simulazioni, giorni=giorni)
        mc = montecarlo_completo(valori, n_sim=simulazioni, giorni=giorni)
    esposizione = float(drawdown_max_usd) / mc["dd_p95"] * 10_000.0 if mc["dd_p95"] > 0 else float("nan")
    lotti = []
    for m, s in _una_per_moneta(ss).items():
        prezzo = float(s.df["Close"].iloc[-1])
        passo = float(lotti_symbol(m)["passo"])
        grezzi = esposizione / (prezzo * float(info_symbol(m)["contratto"])) if np.isfinite(esposizione) else np.nan
        consigliati = (round(np.floor(grezzi / passo + 1e-9) * passo, max(0, int(round(-np.log10(passo))) + 2))
                       if np.isfinite(grezzi) else np.nan)
        lotti.append({"moneta": m, "prezzo dell'ultima barra ($)": prezzo,
                      "ultima barra (UTC)": s.df.index[-1].strftime("%d/%m/%Y %H:%M"), "lotti consigliati": consigliati})
    sz = {"percentile": 95, "dd_bp": mc["dd_p95"], "esposizione_usd": esposizione, "lotti": lotti}
    controllo = pd.DataFrame({
        "Dopo quanti trade": [int(h) for h in yard.index],
        "Risultato tipico (bp)": yard["pnl_p50"].to_numpy(),
        "Drawdown tipico (bp)": yard["dd_p50"].to_numpy(),
        "Drawdown da allarme (bp)": yard["dd_p95"].to_numpy(),
        "Probabilità di essere in perdita (%)": yard["p_pnl_negativo"].to_numpy(),
    })
    sintesi = pd.DataFrame({"": ["Trade simulati", "Giorni con trade", "Drawdown realmente visto", "Drawdown tipico",
                                 "Drawdown nel caso sfortunato (1 su 20)", "Probabilità di chiudere in perdita",
                                 "Drawdown che accetti", "Esposizione consigliata per trade"],
                            " ": [v._fmt(mc["n_trade"]), v._fmt(int(pd.Series(giorni).nunique())),
                                  f"{v._fmt(mc['dd_reale'], 0)} bp", f"{v._fmt(mc['dd_p50'], 0)} bp",
                                  f"{v._fmt(mc['dd_p95'], 0)} bp", f"{v._fmt(mc['p_pnl_negativo'], 1)} %",
                                  f"{v._fmt(float(drawdown_max_usd), 0)} $", f"{v._fmt(esposizione, 0)} $"]})
    for s in ss.values():
        s.tabelle["stress"] = {"controllo": controllo, "sintesi": sintesi}
    v._nota(f"Drawdown che accetti, {origine}.")
    v._nota("Il Monte Carlo lavora sui bp netti di tutti i trade, su tutte le monete: è come mettere lo stesso valore in "
            "dollari a ogni trade. Pesca giorni interi (tutti i trade che si aprono quel giorno, su qualunque moneta): "
            "un giorno brutto su più monete resta un giorno brutto. L'esposizione consigliata viene dal drawdown "
            "sfortunato in bp; i lotti di ogni moneta dal prezzo della sua ultima barra dei dati (il tool non legge il "
            "prezzo dal vivo).")
    v._mostra(("Stress test · in sintesi", sintesi), ("Lotti consigliati per moneta", pd.DataFrame(lotti)),
              ("Tabella di controllo per il live", controllo),
              decimali={"Dopo quanti trade": 0, "Risultato tipico (bp)": 0, "Drawdown tipico (bp)": 0,
                        "Drawdown da allarme (bp)": 0, "Probabilità di essere in perdita (%)": 1})
    grafici_montecarlo(valori, mc=mc, orizzonti=orizzonti, titolo=f"{len(_una_per_moneta(ss))} monete", unita="bp",
                       giorni=giorni)
    import matplotlib.pyplot as plt
    plt.show()
    v._riquadro(
        "Migliaia di storie alternative, costruite ripescando a caso giornate intere della strategia, su tutte le monete. "
        "Il backtest te ne mostra una sola; qui ne vedi migliaia.",
        "Guarda il drawdown nel caso sfortunato: è quello su cui dimensionare il conto, non quello del backtest. "
        "L'esposizione consigliata è calcolata perché quel drawdown resti dentro la cifra che hai detto di accettare.",
        "Dal vivo usa la tabella di controllo: se dopo 20 trade il drawdown supera quello «da allarme» della riga 20, "
        "la strategia sta facendo qualcosa che nelle simulazioni è capitato meno di 1 volta su 20.")
    return {"controllo": controllo, "montecarlo": mc, "sizing": sz, "drawdown_max_usd": float(drawdown_max_usd),
            "unita": "bp"}


# ------------------------------------------------------------------ verifica dei trade (schermata 8)
def verifica_trade(ss: dict) -> dict:
    """
    Schermata 8a per la fabbrica: vetrina_verifica.verifica_trade di ogni moneta, con la finestra delle soglie in barre.
    Ritorna {"regole", "uscite"} con la colonna «moneta», e "per_moneta" = {symbol: l'esito del Lab}.
    """
    from engine import vetrina as v
    from engine.vetrina_verifica import verifica_trade as verifica_lab
    per, regole, uscite = {}, [], []
    for s in ss.values():
        m = s.symbol
        if len(ss) > 1:
            v._titolo(f"{m} · verifica dei trade")
        r = verifica_lab(s, finestra=s.fabbrica["finestra"])
        per[m] = r
        regole.append(r["regole"].assign(moneta=m))
        uscite.append(r["uscite"].assign(moneta=m))
    return {"regole": pd.concat(regole, ignore_index=True), "uscite": pd.concat(uscite, ignore_index=True),
            "per_moneta": per}
