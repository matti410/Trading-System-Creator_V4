"""
Le funzioni chiamate dalle celle del notebook della fabbrica (docs/82 §7; dal 08/12 il flusso nuovo, docs/89 §1),
una per cella:

    avvio(cartella_dati, macchina="pc")                     # Avvio: dati trovati, ricerche, ultima cassaforte usata
    st = classifica(cartella_dati, "BINANCE", "PERP", "BTC, ETH, XRP, SOL, ADA", "H1", orizzonte=21)  # 1 · Dati e classifica
    pf = curva(st, quanti_long=10, quanti_short=10)          # 2 · Portafoglio e curva
    r = ricerca(pf, orizzonte_long=21, orizzonte_short=21)   # 3 · La ricerca (riprende se interrotta)
    imbuto(r)                                                # 4 · L'imbuto
    strategie_rimaste(r)                                     # 5 · Le strategie rimaste (numerate)
    esito_ml = ml(r, soglia_long=70, soglia_short=None)        # 6 · Il ML (docs/89 §3 passi 12–16)
    cassaforte(r, strategie="1, 3")                          # 7 · La cassaforte
    mm_e_stress(r, numero=1, capitale=10_000, ...)           # 8 · MM, stress test e verifica dei trade
    schede(r)                                                # 9 · Le schede
    esporta_per_bot(r, "1, 3", rischio_pct="0,5")            # 10 · Esporta per il bot (docs/103)

- Come il Lab, le celle non hanno codice: chiamano queste funzioni. Nessuna ricalcola niente che la fabbrica non abbia
  già fatto: le regole sono quelle di engine/fabbrica/ (ricerca, classifica, selezione, cassaforte, sessione, schede).
- Cella 1: a ogni avvio aggiorna i CSV dall'exchange (senza rete: avviso e i CSV che ci sono); confini dal 02/01/2020
  (o dalla prima mezzanotte UTC con i dati) all'ultima mezzanotte UTC chiusa, nelle proporzioni della config standard;
  i confini dei filtri di flusso sul pezzo di ricerca di tutte le monete (config.soglie_flusso); poi la classifica dei
  trigger all'H teorico scritto da Mattia (ricerca.studia), salvata con le sue prove nella cartella studio_<impronta>.
  I blocchi tolti sul timeframe si elencano con il motivo.
  (14/12, docs/95 §2–§5, K3) Su un profilo MT5 (i CFD) i dati vengono da MetaTrader 5 (engine/dati_mt5.py), in sola
  lettura: per ogni simbolo della lista, più quelli per il cambio in dollari, scarica dal campo «inizio» a oggi,
  converte l'ora del server in UTC e sovrascrive dati/<PROFILO>_<SIMBOLO>_<TF>.csv; i controlli in una sezione chiusa;
  MT5 chiuso o Colab: l'ultimo CSV, con l'avviso. I pezzi finiscono alla fine dell'ultima giornata chiusa del profilo
  (17:00 di New York sui CFD), timeframe da M1 a H1, i 10 filtri di flusso fuori con il motivo del profilo. (15/12,
  K4) I costi dei CFD sono nei trade (commissione per lotto, spread di ogni barra, swap: engine/profili.py): il profilo
  MT5 va avanti fino alla classifica come le crypto.
- Cella 2: i primi trigger della classifica per lato (il portafoglio) e la curva dell'orizzonte, da 1 a 2 × H teorico,
  con il costo accanto.
- Cella 3: la config con portafoglio e durata dei due lati, il tetto del budget, poi la ricerca (turno 1, turno 2,
  altopiano, selezione); interrotta, si rilancia e riprende.
- Cella 6 (docs/89 §3 passi 12–16, lavoro B): la prima volta addestra i due modelli sul pezzo di ricerca e li salva in
  <ricerca>/ml.json; poi, sulla selezione, la tabella dei 10 decili per lato (solo da leggere) e, per ogni lato con la
  soglia scritta, la strategia ML con i trade veri del motore. Le strategie ML prendono i numeri dopo quelli della 5.
- Cella 7: i numeri scritti entrano in cassaforte, ogni volta che la cella si lancia, anche se sono già entrati; vuoto
  = nessun ingresso: la cella mostra l'esito di quelle già entrate, se ce ne sono.
- Cella 8: money management (D17: percentuale scelta sui trade della selezione, curva fuori campione = selezione +
  cassaforte, con e senza MM), stress test e sempre la verifica dei trade; la lente su un trade è facoltativa. Il
  riassunto va in <ricerca>/mm/<id_strategia>.json, e da lì nella scheda.
- Cella 10 (docs/103): la cartella per il bot (bot/) dentro la cartella della ricerca, con bot.json e la copia del
  profilo (engine/fabbrica/esporta.py: strategie, rischio e leva del riassunto della 8, finestra misurata, ML
  riaddestrato). Con «id_ricerca» lavora su una ricerca già fatta, letta dal disco.
- Le celle 4–9 su una ricerca di una versione precedente si fermano con «ricerca non trovata».
"""
from __future__ import annotations

import contextlib
import json
import os
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from engine.fabbrica import cassaforte as cas_mod
from engine.fabbrica import registro
from engine.fabbrica.schede import nome_monete
from engine.fabbrica.sessione import apri_sessione
from engine.fabbrica.valutatore import costo_massimo_trade

ORDINE_ESITI = {"scelta": 0, "stessa famiglia": 1, "scartata": 2}
FILE_RIEPILOGO = "riepilogo.json"
# La velocità vera di due ricerche della versione 3 (valori standard, docs/82 §12, D6) del 15/11, config standard, 3
# processi, cella della ricerca intera (preparazione e selezione comprese): (prove, secondi, barre del pezzo di ricerca).
# BINANCE_PERP_BTCUSDT M15, ricerca 20261115_3b11a4f4c9ac: 487 prove al secondo; BINANCE_PERP_ETHUSDT H1, ricerca
# 20261115_c293a834a50b: 1.064 prove al secondo (prima erano le ricerche C2 del 14/11, con i parametri ottimizzati).
# Serve solo per la stima della cella 3: il tempo vero si vede mentre gira.
RICERCHE_VERE = ((268_322, 551.494, 123_801), (221_703, 208.287, 30_950))
PROCESSI_VERI = 3
FATTORE_PROCESSI = {1: 0.7, 2: 0.85}         # docs/82 §5: 380 / 543 valutazioni al secondo con 1 e 3 processi
# docs/82 §12, D4 = A: anche le ricerche della versione 2 (parametri dei quattro blocchi ottimizzati) si fermano così
VERSIONE_VECCHIA = ("ricerca non trovata: è una ricerca di una versione precedente della fabbrica, rilancia le celle "
                    "1–3 per una ricerca nuova")

_ESITI_CASSAFORTE: dict = {}                 # id_ricerca -> l'ultimo esito della cassaforte letto in questa sessione


def sessione_da_strategia(cartella_dati, id_ricerca: str, id_strategia: str, moneta: str, esito=None):
    """
    La Sessione del Lab (vetrina.Sessione) per una strategia entrata in cassaforte, su una moneta della lista, per le
    schermate 7, 9 e 8: in-sample = ricerca + selezione, out-of-sample = la cassaforte (engine/fabbrica/sessione.py).
    `esito` = quello di cassaforte.entra, se c'è già; altrimenti si rifà con cassaforte.esito_cassaforte (nessun
    ingresso nuovo). Le condizioni temporanee nel catalogo si tolgono con engine.fabbrica.sessione.chiudi(s).
    """
    if esito is None:
        esito = cas_mod.esito_cassaforte(cartella_dati, id_ricerca)
    return apri_sessione(esito, id_strategia, moneta)


# ------------------------------------------------------------------ la presentazione (quella del Lab)
def _v():
    from engine import vetrina
    return vetrina


def _titolo(t):
    _v()._titolo(t)


def _nota(t):
    _v()._nota(t)


def _avviso(t):
    _v()._avviso(t)


DECIMALI = 4             # (18/12, docs/102) i numeri in ATR e in % del prezzo si leggono a 4 decimali, per tutti i mercati
CONTO = ("in comune (%)", "drawdown da sola (%)")        # percentuali del conto o di barre: restano come sono


def _decimali(tabelle, decimali=None) -> dict:
    """Le colonne «(ATR)» e «(%)» delle tabelle a 4 decimali; chi chiama può scrivere altri decimali per una colonna."""
    d = {c: DECIMALI for _, df in tabelle for c in df.columns
         if isinstance(c, str) and (c.endswith("(ATR)") or c.endswith("(%)")) and c not in CONTO}
    return {**d, **(decimali or {})}


def _mostra(*tabelle, decimali=None):
    _v()._mostra(*tabelle, decimali=_decimali(tabelle, decimali))


def _dettaglio(titolo, *tabelle, decimali=None):
    _v()._dettaglio(titolo, *tabelle, decimali=_decimali(tabelle, decimali))


def _f(x, d=2):
    return _v()._fmt(x, d)


def _data(t) -> str:
    return pd.Timestamp(t).tz_convert("UTC").strftime("%d/%m/%Y %H:%M") if pd.Timestamp(t).tzinfo else \
        pd.Timestamp(t).strftime("%d/%m/%Y %H:%M")


def _pct(bp):
    """(docs/93 D1) bp → % (il valore ÷ 100); il formato a 4 decimali lo fa la tabella."""
    return np.asarray(bp, dtype=float) / 100.0


def _corta(symbol: str) -> str:
    """BINANCE_PERP_BTCUSDT → BTC."""
    return symbol.rsplit("_", 1)[1].removesuffix("USDT")


def _durata_testo(da, a) -> str:
    """Quanto dura un pezzo di dati, in parole: «2 anni», «1 anno», «8 mesi», «12 giorni»."""
    giorni = (pd.Timestamp(a) - pd.Timestamp(da)).total_seconds() / 86400.0
    if giorni >= 0.95 * 365.25:
        anni = round(giorni / 365.25, 1)
        return "1 anno" if anni == 1 else f"{_f(anni, 1).removesuffix(',0')} anni"
    if giorni >= 60:
        return f"{int(round(giorni / 30.44))} mesi"
    return "1 giorno" if round(giorni) == 1 else f"{int(round(giorni))} giorni"


class _RigaCheCambia:
    """
    (docs/93 §2) Una riga che dice cosa sta facendo la cella mentre lavora: nel notebook si aggiorna al suo posto e alla
    fine resta il testo di chiudi (o niente); fuori dal notebook ogni testo si stampa.
    """

    def __init__(self):
        self.maniglia = None

    def _vista(self, testo: str):
        import html
        from IPython.display import HTML
        return HTML(_v()._CSS + f"<div class='vt-nota'>{html.escape(testo)}</div>" if testo else "")

    def scrivi(self, testo: str) -> None:
        if not _v()._in_notebook():
            print(testo, flush=True)
            return
        from IPython.display import display
        if self.maniglia is None:
            self.maniglia = display(self._vista(testo), display_id=True)
        else:
            self.maniglia.update(self._vista(testo))

    def chiudi(self, testo: str = "") -> None:
        if not _v()._in_notebook():
            if testo:
                print(testo, flush=True)
        elif self.maniglia is not None:
            self.maniglia.update(self._vista(testo))
        elif testo:
            _nota(testo)


# ------------------------------------------------------------------ Avvio
def _prima_data_csv(percorso: str) -> pd.Timestamp | None:
    """(14/11) La data della prima barra di un CSV di scarica_dati_crypto.py, leggendo solo l'inizio del file."""
    with open(percorso, encoding="utf-8", errors="replace") as f:
        f.readline()                                    # l'intestazione
        riga = f.readline()
    try:
        return pd.Timestamp(riga.split(",")[0], tz="UTC") if riga.strip() else None
    except ValueError:
        return None


def _ultima_data_csv(percorso: str) -> pd.Timestamp | None:
    """La data dell'ultima riga di un CSV di scarica_dati_crypto.py, leggendo solo la coda del file."""
    with open(percorso, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - 4096))
        righe = [r for r in f.read().decode("utf-8", "replace").splitlines() if r.strip()]
    if not righe:
        return None
    try:
        return pd.Timestamp(righe[-1].split(",")[0], tz="UTC")
    except ValueError:
        return None


AVVISO_FILE_RECENTI = "In dati/ ci sono "
# docs/95 §13: la fabbrica non ha copia_su_drive (è un campo del Lab): la seconda frase dell'avviso si riscrive qui
FRASE_LAB_RECENTI = "Per copiarli accendi copia_su_drive e riesegui l'Avvio."
FRASE_FABBRICA_RECENTI = ("La fabbrica legge quelli su Drive: se ti servono i più recenti, copiali a mano da dati/ "
                          "nella cartella di Drive.")


def cartella_dati_pc(progetto) -> str:
    """
    (docs/94 voce 8) Avvio sul PC: la cartella dei dati di vetrina.cartella_dati_avvio, com'è (Google Drive per desktop
    se c'è, altrimenti dati/ del progetto), senza le sue righe (docs/93 voce 8); resta solo l'avviso «In dati/ ci sono
    N file più recenti di quelli su Drive…», quando è vero. (docs/95 §13) La seconda frase dell'avviso è quella della
    fabbrica (FRASE_FABBRICA_RECENTI): il Lab dice di accendere copia_su_drive, che qui non c'è.
    """
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cartella = _v().cartella_dati_avvio(progetto, False, None, False)
    for riga in buf.getvalue().splitlines():
        if riga.startswith(AVVISO_FILE_RECENTI):
            _avviso(riga.replace(FRASE_LAB_RECENTI, FRASE_FABBRICA_RECENTI))
    return cartella


def avvio(cartella_dati, macchina: str = "pc") -> dict:
    """
    Avvio: il nome della macchina nei file della fabbrica, i dati trovati (symbol, timeframe, ultima barra) e, per
    ogni symbol e timeframe con ricerche, le ricerche fatte e la fine dell'ultima cassaforte usata. Non scarica niente:
    i dati si aggiornano alla cella 1 (09/11). Ritorna {"macchina", "dati", "ricerche"}.
    (14/12, K3) I dati trovati sono quelli dei simboli di tutti i profili (anche i CSV dei CFD); sul PC con MetaTrader 5
    aperto, in una sezione chiusa, i simboli del broker (nome, descrizione, gruppo: docs/95 §2, decisione 3 del 12/12).
    """
    from engine.exchange import simboli_exchange
    from engine.fabbrica.blocchi import MINUTI_TIMEFRAME
    from engine.profili import leggi_profilo, profili_disponibili
    nome = registro.imposta_macchina(macchina)
    cartella = str(cartella_dati)
    simboli = list(simboli_exchange())
    for profilo in profili_disponibili():
        simboli += [s for s in leggi_profilo(profilo)["simboli"] if s not in simboli]
    righe = []
    for sym in simboli:
        for tf in MINUTI_TIMEFRAME:
            p = os.path.join(cartella, f"{sym}_{tf}.csv")
            if os.path.exists(p):
                righe.append({"symbol": sym, "timeframe": tf, "ultima barra (UTC)": _ultima_data_csv(p)})
    dati = pd.DataFrame(righe, columns=["symbol", "timeframe", "ultima barra (UTC)"])
    ricerche = []
    base = os.path.join(cartella, "fabbrica")
    for asset in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        ca = os.path.join(base, asset)
        ids = sorted(d for d in os.listdir(ca) if os.path.isfile(os.path.join(ca, d, "config.json")))
        if not ids:
            continue
        eventi = registro.leggi_registro(ca)
        tratti = cas_mod.tratti_usati(ca)
        for id_r in ids:
            with open(os.path.join(ca, id_r, "config.json"), encoding="utf-8") as f:
                config = json.load(f)
            stato = {}
            ps = os.path.join(ca, id_r, "stato.json")
            if os.path.exists(ps):
                with open(ps, encoding="utf-8") as f:
                    stato = json.load(f)
            entrate = {s["id_strategia"] for e in eventi if e.get("tipo") == cas_mod.INGRESSO
                       and e.get("id_ricerca") == id_r for s in e["strategie"]}
            # docs/82 §14.5: le ricerche per lista; quelle delle versioni prima hanno un symbol solo
            monete = nome_monete(config["monete"]) if "monete" in config else nome_monete([config.get("symbol", "?_?_?")])
            ricerche.append({"monete": monete, "timeframe": config["timeframe"], "ricerca": id_r,
                             "a che punto": {"finita": "finita"}.get(stato.get("fase"), stato.get("fase", "—")),
                             "entrate in cassaforte": len(entrate),
                             "ultima cassaforte usata fino al": _data(tratti[-1][1]) if tratti else "nessuna"})
    ric = pd.DataFrame(ricerche)
    # docs/93 §2 (voci 8–10): niente riga «Fabbrica pronta», i dati trovati in una sezione chiusa, le ricerche fatte
    # solo nel risultato (ogni run è l'ultima)
    if len(dati):
        vista = dati.copy()
        vista["ultima barra (UTC)"] = [_data(t) if t is not None else "—" for t in vista["ultima barra (UTC)"]]
        _dettaglio(f"Dati trovati: {len(dati)} file", ("", vista))
    else:
        _avviso(f"Nella cartella {cartella} non ci sono ancora CSV dei symbol da exchange: la cella 1 scarica quelli "
                "dei simboli e del timeframe scelti.")
    _simboli_del_broker()
    return {"macchina": nome, "dati": dati, "ricerche": ric}


def _simboli_del_broker() -> None:
    """(docs/95 §2, K3) Sul PC con MetaTrader 5 aperto: i simboli del broker in una sezione chiusa; se no niente."""
    from engine import dati_mt5
    tab = dati_mt5.simboli_broker()
    if tab is None:
        return
    dati_mt5.scollega()
    _dettaglio(f"Simboli del broker (server {tab.attrs.get('server', '?')}, {_f(len(tab))})", ("", tab))


# ------------------------------------------------------------------ 1 · Dati e classifica
def stima_minuti(budget: int, barre_ricerca: int, processi: int) -> tuple[float, float]:
    """
    (da, a) minuti per `budget` prove, dalla velocità vera delle due ricerche di RICERCHE_VERE (3 processi), in
    proporzione alle barre del pezzo di ricerca (con più monete la somma delle loro barre, docs/82 §14.7); con 1 o 2
    processi più lenta (FATTORE_PROCESSI).
    """
    fattore = FATTORE_PROCESSI.get(int(processi), 1.0)
    minuti = [budget / (prove / secondi * barre / max(int(barre_ricerca), 1) * fattore) / 60.0
              for prove, secondi, barre in RICERCHE_VERE]
    return min(minuti), max(minuti)


ATTESA_TENTATIVI = 1.0      # secondi fra i tentativi del download (1, 2, 4, 8, 16): senza rete la cella aspetta poco


def _scarica(symbol: str, timeframe: str, cartella: str) -> dict:
    """
    Il download della cella 1: engine/aggiorna_dati.aggiorna_per_lab (candele e, sui perpetual, funding), lo stesso
    codice del Lab e di scarica_dati_crypto.py. I collaudi lo sostituiscono con un exchange finto: la suite non va in rete.
    """
    from engine.aggiorna_dati import aggiorna_per_lab
    return aggiorna_per_lab(symbol, timeframe, cartella, verbose=False, attesa=ATTESA_TENTATIVI)


def aggiorna_dati(cartella_dati, symbol: str, timeframe: str, riga: _RigaCheCambia | None = None) -> dict:
    """
    (09/11) Cella 1, prima della config: aggiorna i CSV dall'exchange e dice fin dove arrivano i dati. Nessun
    interruttore. Se l'exchange non risponde o ccxt manca: un avviso e si usano i CSV fino all'ultimo salvataggio. Si
    ferma (ValueError «La cella si ferma») solo se il CSV non c'è e il download non riesce. Crea la cartella se manca.
    (05/12, docs/87 §2) Se il CSV non ha ancora il volume comprato a mercato (su Binance), prima del download dice che
    riscarica la storia per prenderlo, con il tempo stimato: succede una volta sola per moneta e timeframe.
    Ritorna {"aggiornati": bool, "ultima_barra": inizio dell'ultima barra chiusa, "fine": la sua chiusura, "esito",
    "prima_barra": inizio della prima barra del CSV (14/11), "volume_comprato": i controlli della colonna (None se il CSV
    non c'è), "ohlcv_diversi": le barre con prezzi diversi sull'exchange viste nel riscaricamento}.
    (12/12, docs/93 §2, voce 12) Cosa sta facendo lo dice la riga che cambia (`riga`; senza, una sua); «dati aggiornati
    fino a …» lo dice la cella 1 in una riga sola per tutte le monete. Gli avvisi restano.
    """
    from engine.aggiorna_dati import minuti_volume_comprato
    from engine.fabbrica.blocchi import MINUTI_TIMEFRAME
    riga = riga or _RigaCheCambia()
    cartella = str(cartella_dati)
    os.makedirs(cartella, exist_ok=True)
    percorso = os.path.join(cartella, f"{symbol}_{timeframe}.csv")
    riga.scrivi(f"Aggiorno {symbol} {timeframe} dall'exchange"
                + ("" if os.path.exists(percorso) else " (il file non c'è: lo scarico tutto dal 02/01/2020, ci vuole "
                                                       "un po')") + "…")
    riscarico = minuti_volume_comprato(symbol, timeframe, cartella)
    if riscarico > 0:
        riga.scrivi(f"Aggiorno {symbol} {timeframe}: riscarico la storia per il volume comprato a mercato, "
                    f"{_minuti(riscarico)} (una volta sola; prezzi e volume del file non cambiano)…")
    try:
        esito = _scarica(symbol, timeframe, cartella)
    except FileNotFoundError as e:
        raise ValueError(f"La cella si ferma: {e}") from e
    ultima = _ultima_data_csv(percorso) if os.path.exists(percorso) else None
    if ultima is None:
        raise ValueError(f"La cella si ferma: non riesco a leggere l'ultima barra di {percorso}.")
    fine = ultima + pd.Timedelta(minutes=MINUTI_TIMEFRAME[timeframe])
    candele, funding = esito["candele"], esito.get("funding")
    aggiornati = candele["esito"] == "aggiornato"
    if aggiornati:
        if funding is not None and funding["esito"] != "aggiornato":
            fino = f" fino al {_data(funding['al'])} UTC" if funding.get("al") is not None else ""
            _avviso(f"Il funding non si è aggiornato: uso quello che c'è{fino}. Motivo: {funding.get('errore')}")
    else:
        _avviso(f"Exchange non raggiungibile: uso i dati fino a {_data(fine)} UTC.")
        _nota(f"Motivo: {candele.get('errore')}")
    return {"aggiornati": aggiornati, "ultima_barra": ultima, "fine": fine, "esito": esito,
            "prima_barra": _prima_data_csv(percorso), "volume_comprato": candele.get("volume_comprato"),
            "ohlcv_diversi": candele.get("ohlcv_diversi", 0)}


def _simboli_mt5(profilo: dict, testo: str) -> list[str]:
    """
    (docs/95 §2, decisione 3 del 12/12, K3) I simboli scritti nella cella 1 su un profilo MT5 (vuoto = la lista di base):
    un nome che non è nel profilo ferma la cella. Con MetaTrader 5 aperto: se il broker ce l'ha, il comando dello script
    dei costi per aggiungerlo; se no i nomi vicini del broker. Senza MT5 i nomi vicini del profilo.
    """
    import re
    from engine import dati_mt5
    from engine.profili import simbolo_intero, simboli_da_testo
    nomi = [n for n in re.split(r"[,\s;]+", str(testo or "").upper()) if n]
    fuori = []
    for n in nomi:
        try:
            simbolo_intero(profilo, n)
        except ValueError:
            fuori.append(n)
    if fuori:
        nome, p = fuori[0], profilo["profilo"]
        broker = dati_mt5.simboli_broker()
        dati_mt5.scollega()
        if broker is not None and nome in set(broker["nome"].str.upper()):
            raise ValueError(f"{nome} non è nel profilo {p}: va aggiunto con lo script dei costi (scrivilo nei "
                             f"«simboli» di profili/{p}_a_mano.json, poi nel terminale: python compila_profilo.py {p}).")
        corti = [r["corto"] for r in profilo["simboli"].values()]
        dove, elenco = ("nel broker", list(broker["nome"])) if broker is not None else (f"nel profilo {p}", corti)
        vicini = dati_mt5.nomi_vicini(nome, elenco)
        raise ValueError(f"{nome} non c'è {dove}: " + (f"forse {', '.join(vicini)}." if vicini else
                                                       f"i simboli del profilo sono {', '.join(corti)}."))
    return simboli_da_testo(profilo, testo)


def _durata_buco(t) -> str:
    """«2h15m»; «—» senza buchi (come scarica_dati.py)."""
    if t is None or pd.Timedelta(t) == pd.Timedelta(0):
        return "—"
    ore, resto = divmod(int(pd.Timedelta(t).total_seconds()) // 60, 60)
    return f"{ore}h{resto:02d}m"


def _controlli_mt5(dati: dict, timeframe: str) -> None:
    """(docs/95 §2, K3) I controlli di docs/10 e docs/11 dei dati appena scaricati, una riga per simbolo, chiusi."""
    righe = []
    for m, d in dati.items():
        r = d.get("controlli")
        if r is None:
            continue
        righe.append({"simbolo": _corta(m), "prima barra (UTC)": _data(d["prima_barra"]),
                      "ultima barra (UTC)": _data(d["ultima_barra"]), "barre": _f(d["barre"]),
                      "pause regolari": _f(r["pause_ricorrenti"]), "pausa tipica (New York)": r["pausa_tipica"],
                      "buchi oltre 1 ora": _f(r["buchi"]), "buco più lungo": _durata_buco(r["buco_max"]),
                      "fuso (diagnosi)": r["fuso"], "match": "—" if r["match"] is None else f"{_f(100 * r['match'], 1)}%",
                      "tolte nei cambi d'ora": _f(r["scartate_dst"]),
                      "in quarantena": f"{_f(r['quarantena_pct'])}%"})
    if righe:
        _dettaglio(f"Controlli dei dati ({timeframe}, {len(righe)} simboli; docs/10 e docs/11)",
                   ("", pd.DataFrame(righe)))


def _dati_mt5(cartella_dati, simboli: list, timeframe: str, inizio, profilo: dict, riga: _RigaCheCambia) -> dict:
    """
    (docs/95 §2, K3) Cella 1 su un profilo MT5: per ogni simbolo della lista e del cambio in dollari
    (profili.simboli_cambio) dati_mt5.aggiorna_mt5 (scarica da `inizio`, UTC, sovrascrive il CSV). MT5 non
    raggiungibile (Colab, terminale chiuso, un altro server): l'ultimo CSV e la riga «MT5 non raggiungibile: uso i dati
    fino al …»; si ferma solo se il CSV non c'è. Poi, da leggere: la storia più corta di `inizio`, le barre del passato
    cambiate dal broker, i «Controlli dei dati» chiusi e la riga «Dati aggiornati al …». Nessun controllo ferma la
    cella. Ritorna, per i simboli della lista, i campi di aggiorna_dati usati dalla cella 1 (prima_barra, ultima_barra,
    fine, aggiornati) più barre_cambiate e controlli.
    """
    from engine import dati_mt5
    from engine.fabbrica.blocchi import MINUTI_TIMEFRAME
    from engine.profili import simboli_cambio
    cartella = str(cartella_dati)
    os.makedirs(cartella, exist_ok=True)
    passo = pd.Timedelta(minutes=MINUTI_TIMEFRAME[timeframe])
    da = pd.Timestamp(str(inizio or "2020-01-02").strip(), tz="UTC")
    dati, motivo = {}, None
    try:
        for m in list(simboli) + simboli_cambio(profilo, simboli):
            if motivo is None:
                riga.scrivi(f"Scarico {_corta(m)} {timeframe} da MT5 dal {da:%d/%m/%Y}…")
                try:
                    dati[m] = dati_mt5.aggiorna_mt5(m, timeframe, cartella, inizio, profilo)
                    continue
                except dati_mt5.MT5NonRaggiungibile as e:
                    motivo = str(e)
            percorso = os.path.join(cartella, f"{m}_{timeframe}.csv")
            if not os.path.exists(percorso):
                raise ValueError(f"La cella si ferma: MT5 non raggiungibile ({motivo}) e non c'è {percorso}. Apri "
                                 "MetaTrader 5 sul PC, collegato al conto del profilo, e rilancia la cella.")
            ultima = _ultima_data_csv(percorso)
            if ultima is None:
                raise ValueError(f"La cella si ferma: non riesco a leggere l'ultima barra di {percorso}.")
            prima = _prima_data_csv(percorso)
            dati[m] = {"aggiornati": False, "prima_barra": prima, "ultima_barra": ultima, "fine": ultima + passo,
                       "barre_cambiate": None, "controlli": None,
                       "storia_corta": prima is not None and prima > da + dati_mt5.STORIA_TOLLERANZA}
    finally:
        dati_mt5.scollega()
    fine = min(dati[m]["fine"] for m in simboli)
    if motivo is not None:
        _avviso(f"MT5 non raggiungibile: uso i dati fino al {_data(fine)} UTC.")
        _nota(f"Motivo: {motivo}")
    corte = [m for m in dati if dati[m]["storia_corta"]]
    for m in corte:
        _avviso(f"{_corta(m)}: il broker ha le barre {timeframe} dal {_data(dati[m]['prima_barra'])} UTC (chiesto il "
                f"{da:%d/%m/%Y}).")
    if corte:
        _nota(f"Se il broker ha più storia: {dati_mt5.AIUTO_STORIA}, poi rilancia la cella.")
    cambiate = {m: d["barre_cambiate"] for m, d in dati.items() if d["barre_cambiate"] is not None}
    if cambiate:
        diverse = [f"{_corta(m)} {_f(n)}" for m, n in cambiate.items() if n]
        _nota("Barre del passato cambiate dal broker dall'ultimo download: "
              + (", ".join(diverse) if diverse else "nessuna") + " (il file ha i valori di oggi).")
    _controlli_mt5(dati, timeframe)
    n = f"{len(simboli)} {'simbolo' if len(simboli) == 1 else 'simboli'}"
    riga.chiudi(f"Dati aggiornati al {_data(fine)} UTC, {n}." if motivo is None
                else f"Dati fino al {_data(fine)} UTC, {n} (MT5 non ha risposto: vedi sopra).")
    return {m: dati[m] for m in simboli}


def _volume_comprato(dati: dict) -> None:
    """
    (05/12, docs/87 §2) Cella 1, una riga: il volume comprato a mercato delle monete (la colonna TakerBuyVolume dei
    CSV), con le barre senza valore; un avviso se qualche barra non torna (comprato sopra il volume o negativo) o se il
    riscaricamento ha visto prezzi diversi sull'exchange (contati, il file resta com'è). Bybit non lo dà.
    """
    from engine.exchange import ha_volume_comprato
    corte = {m: m.rsplit("_", 1)[1].removesuffix("USDT") for m in dati}
    binance = [m for m in dati if ha_volume_comprato(m)]
    if not binance:
        _nota("Volume comprato a mercato: Bybit non lo dà (la colonna dei CSV resta vuota).")
        return
    pezzi, strani = [], []
    for m in binance:
        v = dati[m].get("volume_comprato") or {}
        senza = v.get("senza_valore")
        pezzi.append(f"{corte[m]} " + ("non letto" if senza is None else "completo" if senza == 0
                                       else f"{_f(senza)} barre senza valore"))
        if v.get("sopra_volume") or v.get("negativi"):
            strani.append(f"{corte[m]}: {_f(v.get('sopra_volume', 0))} barre con il comprato sopra il volume, "
                          f"{_f(v.get('negativi', 0))} negative")
        if dati[m].get("ohlcv_diversi"):
            strani.append(f"{corte[m]}: {_f(dati[m]['ohlcv_diversi'])} barre hanno oggi sull'exchange prezzi o volume "
                          "diversi dal file (il file resta com'è)")
    if not all(p.endswith(" completo") for p in pezzi):        # docs/93 voce 13: completo = nessuna riga
        _nota("Volume comprato a mercato: " + "; ".join(pezzi) + ".")
    for s_ in strani:
        _avviso(f"Volume comprato a mercato, {s_}.")


def _riga_inizio(config: dict, prima_barra, inizio_cella=None) -> str:
    """(14/11) Il titolo della tabella dei tre pezzi (docs/93 voce 15: l'inizio della ricerca è il «da» della ricerca);
    se l'inizio non è quello del campo «inizio» della cella 1 (di base il 02/01/2020), il perché (i dati partono dopo)."""
    from engine.fabbrica.config import inizio_dati, testo_giornata
    from engine.livelli import giornata_attiva
    giornata = giornata_attiva()               # (14/12, K3) la giornata del profilo, da profili.imposta_mercato
    inizio = pd.Timestamp(config["confini"]["inizio"], tz="UTC")
    testo = "I tre pezzi (UTC), le stesse date per tutti i simboli"
    if config["confini"]["inizio"] != inizio_dati(None, inizio_cella, giornata) and prima_barra is not None:
        quando = f"{inizio:%d/%m/%Y}" if (inizio.hour, inizio.minute) == (0, 0) else _data(inizio)
        testo += (f"; i dati partono dal {_data(prima_barra)} UTC: la ricerca parte dal {quando}, la prima "
                  f"{testo_giornata(giornata)} con i dati")
    if len(config["monete"]) > 1:
        testo += "; un simbolo più giovane ha solo meno barre"
    return testo


def _minuti_da_a(da: float, a: float) -> str:
    """«circa 15–18 minuti»; se arrotondati sono uguali, come _minuti."""
    if round(da) == round(a) or a < 1.5:
        return _minuti(a)
    return f"circa {_f(da, 0)}–{_f(a, 0)} minuti"


def _minuti(m: float) -> str:
    """«circa 8 minuti», «circa un minuto», «meno di un minuto»."""
    if m < 0.75:
        return "meno di un minuto"
    if m < 1.5:
        return "circa un minuto"
    return f"circa {_f(m, 0)} minuti"


def _blocchi_esclusi(esclusi: list, timeframe: str) -> None:
    """I blocchi tolti sul timeframe, con il motivo, in una sezione chiusa (docs/93 voce 20)."""
    if esclusi:
        _dettaglio(f"Blocchi tolti su {timeframe} ({len(esclusi)})", ("", pd.DataFrame(esclusi)))
    else:
        _nota(f"Su {timeframe} ci sono tutti i blocchi della lista.")


def _stampa_avanzamento():
    """La riga che si aggiorna: fase, teoria n di N, prove, minuti che mancano al massimo (dal ritmo di adesso)."""
    v = _v()
    maniglia = [None]

    def avanza(a: dict):
        ritmo = a["prove_ora"] / a["secondi"] if a["secondi"] > 0 and a["prove_ora"] > 0 else None
        manca = (f"mancano al massimo {_minuti(max(a['budget_massimo'] - a['prove'], 0) / ritmo / 60)}"
                 if ritmo else "")
        testo = (f"{a['fase']}: teoria {_f(a['numero'])} di {_f(a['totale'])} · {_f(a['prove'])} prove"
                 + (f" · {manca}" if manca else ""))
        if v._in_notebook():
            from IPython.display import display
            if maniglia[0] is None:
                maniglia[0] = display(testo, display_id=True)
            else:
                maniglia[0].update(testo)
        elif a["numero"] % 50 == 0 or a["numero"] == a["totale"]:
            print("  " + testo, flush=True)

    return avanza


def _studio(cartella_dati, simboli: list, timeframe: str, orizzonte: int, processi: int, prima, ultima,
            profilo: dict, inizio=None, riga: _RigaCheCambia | None = None):
    """Confini, pezzi, indicatori, confini del flusso e config della cella 1 (docs/89 §3 passi 1, 2 e 8), con il
    profilo di mercato (docs/95) e il campo «inizio». (14/12, K3) I confini con la giornata del profilo
    (livelli.giornata_attiva, dopo profili.imposta_mercato)."""
    from engine.fabbrica.config import (config_standard, confini_standard, controlla_config, controlla_tipi_rimasti,
                                        soglie_flusso)
    from engine.fabbrica.dati import Confini, carica_pezzi, indicatori_pezzo
    from engine.livelli import giornata_attiva
    confini = confini_standard(timeframe, ultima, prima, inizio, giornata_attiva())
    config = config_standard(simboli, timeframe, processi=int(processi), confini=confini, orizzonte=int(orizzonte))
    try:
        pezzi = carica_pezzi(simboli, timeframe, Confini.da_config(confini), cartella_dati, profilo)
    except (FileNotFoundError, ValueError) as e:
        raise ValueError(f"La cella si ferma: {e}") from e
    if riga is not None:
        riga.scrivi("Indicatori e colonne di flusso sul pezzo di ricerca, un simbolo alla volta…")
    dfs = {m: indicatori_pezzo(pezzi[m], "ricerca") for m in simboli}
    if profilo["mercato"]["volume_comprato"]["valore"]:
        config = config_standard(simboli, timeframe, processi=int(processi), confini=confini, orizzonte=int(orizzonte),
                                 flusso=soglie_flusso(dfs))
    config = controlla_config(config)
    controlla_tipi_rimasti(config)
    return config, pezzi, dfs


def classifica(cartella_dati, profilo: str, simboli: str, timeframe: str, orizzonte: int = 21, processi: int = 3,
               inizio: str = "2020-01-02"):
    """
    Cella 1 · Dati e classifica (docs/89 §3 passi 1–4). Con il profilo di mercato `profilo` (docs/95 §1: il file
    profili/<profilo>.json, costi e specifiche) e i `simboli` scritti (vuoto = la lista di base del profilo), aggiorna i
    dati di ogni simbolo della lista (aggiorna_dati), prepara i tre pezzi (stesse date per tutte le monete, dal campo
    `inizio` o dalla prima mezzanotte con i dati), i confini dei filtri di flusso sul pezzo di ricerca, e la classifica
    dei trigger all'H teorico `orizzonte` (in barre): per lato, il guadagno medio prima dei costi a H barre, dal più
    alto (ricerca.studia, salvata nella cartella studio_<impronta> con le sue prove e la copia del profilo). Si ferma
    solo se mancano i dati o se non resta un trigger o un'uscita. Ritorna lo Studio, che la cella 2 usa.
    """
    from engine.fabbrica.blocchi import MINUTI_TIMEFRAME
    from engine.fabbrica.config import blocchi_esclusi, inizio_dati
    from engine.fabbrica.ricerca import studia
    from engine.profili import (MOTIVO_TIMEFRAME_MT5, TIMEFRAME_MT5, da_mt5, imposta_mercato, leggi_profilo,
                                profili_disponibili, simboli_da_testo)
    if str(profilo).upper() not in profili_disponibili():
        raise ValueError(f"profilo {profilo!r}: usa uno di {', '.join(profili_disponibili())}.")
    attuale = leggi_profilo(profilo)
    mt5 = da_mt5(attuale)                    # (14/12, K3) i dati da MetaTrader 5 (i CFD) o da ccxt (le crypto)
    simboli = _simboli_mt5(attuale, simboli) if mt5 else simboli_da_testo(attuale, simboli)
    if timeframe not in MINUTI_TIMEFRAME:
        raise ValueError(f"timeframe {timeframe!r}: usa uno di {list(MINUTI_TIMEFRAME)}.")
    if mt5 and timeframe not in TIMEFRAME_MT5:
        raise ValueError(f"timeframe {timeframe}: {MOTIVO_TIMEFRAME_MT5}. Usa uno di {', '.join(TIMEFRAME_MT5)}.")
    if isinstance(orizzonte, bool) or int(orizzonte) != orizzonte or int(orizzonte) < 1:
        raise ValueError(f"H teorico {orizzonte!r}: un numero intero di barre, da 1 in su.")
    inizio_dati(inizio=inizio)               # il campo «inizio» si controlla prima di scaricare
    imposta_mercato(attuale)                 # (14/12, K3) giornata e rollover del profilo: i confini dei pezzi li usano
    riga = _RigaCheCambia()
    if mt5:
        dati = _dati_mt5(cartella_dati, simboli, timeframe, inizio, attuale, riga)
        riga = _RigaCheCambia()              # la riga dei dati resta («Dati aggiornati al …»): una nuova per il resto
    else:
        dati = {m: aggiorna_dati(cartella_dati, m, timeframe, riga) for m in simboli}
        _volume_comprato(dati)
    prima = min(d["prima_barra"] for d in dati.values() if d["prima_barra"] is not None)
    config, pezzi, dfs = _studio(cartella_dati, simboli, timeframe, orizzonte, processi, prima,
                                 min(d["ultima_barra"] for d in dati.values()), attuale, inizio, riga)
    riga.scrivi("Valori degeneri e classifica dei trigger, un simbolo alla volta…")
    st = studia(config, pezzi, cartella_dati, dfs)
    st.cartella_dati, st.esclusi = str(cartella_dati), blocchi_esclusi(timeframe, simboli)
    _titolo(f"{nome_monete(simboli)} · {timeframe} · classifica a {int(orizzonte)} barre "
            f"({'riletta' if st.letto else 'nuova'})")
    _profilo(st, attuale)
    _pezzi(config, pezzi, _riga_inizio(config, prima, inizio))
    _mostra_classifica(st, riga)
    _flusso(config)
    _blocchi_esclusi(st.esclusi, timeframe)
    # docs/93 voce 12: una riga sola per i dati di tutti i simboli; sui CFD l'ha già scritta _dati_mt5
    if mt5:
        riga.chiudi()
    else:
        fine = min(d["fine"] for d in dati.values())
        n = f"{len(simboli)} {'simbolo' if len(simboli) == 1 else 'simboli'}"
        riga.chiudi(f"Dati aggiornati al {_data(fine)} UTC, {n}." if all(d["aggiornati"] for d in dati.values())
                    else f"Dati fino al {_data(fine)} UTC, {n} (l'exchange non ha risposto: vedi sopra).")
    return st


def _profilo(st, attuale: dict) -> None:
    """
    (docs/95 §1 e §14, K1) Il profilo di mercato della classifica in una sezione chiusa: per simbolo il costo tipico di
    andata e ritorno in % (commissione sui due lati, il pavimento dello spread e, dal 15/12 (K4), la commissione per
    lotto sui due lati con il cambio mediano in dollari, al prezzo mediano del pezzo di ricerca),
    la leva massima e la data dei valori. Se il file del profilo è cambiato dopo la copia salvata, una riga di avviso:
    la classifica usa la copia. Non ferma niente.
    """
    from engine.profili import costo_tipico_pct, data_simbolo, in_dollari, specifiche
    copia = st.profilo
    if copia != attuale:
        _avviso(f"Il profilo è cambiato dal {attuale['data']}: questa ricerca usa la copia salvata "
                f"({copia['profilo']}, valori del {copia['data']}).")

    def dollari(m):                          # i dollari per 1 unità della valuta di profitto, mediani sulla ricerca
        ricerca = st.pezzi[m].ricerca
        d = in_dollari(specifiche(m, copia)["valuta"], copia, getattr(st, "cartella_dati", None),
                       st.config.get("timeframe"))
        return None if d is None else float(d.loc[ricerca.index[0]:ricerca.index[-1]].median())

    righe = [{"simbolo": _corta(m),
              "costo andata e ritorno (%)": costo_tipico_pct(copia, m, float(st.pezzi[m].ricerca["Close"].median()),
                                                             dollari(m)),
              "leva massima": specifiche(m, copia)["leva"], "valori del": data_simbolo(copia, m)}
             for m in st.config["monete"]]
    _dettaglio(f"Profilo {copia['profilo']}, valori del {copia['data']}", ("", pd.DataFrame(righe)),
               decimali={"costo andata e ritorno (%)": DECIMALI})


def _pezzi(config: dict, pezzi, titolo: str = "I tre pezzi (UTC), le stesse date per tutti i simboli") -> None:
    """La tabella dei tre pezzi, con le barre di ogni moneta; `titolo` dice anche l'inizio usato (_riga_inizio)."""
    from engine.fabbrica.dati import Confini
    lim = Confini.da_config(config["confini"]).limiti()
    barre = {"ricerca": pezzi.barre("ricerca"), "selezione": pezzi.barre("selezione")}
    corte = {m: m.rsplit("_", 1)[1].removesuffix("USDT") for m in config["monete"]}
    righe = []
    for pezzo, stato in (("ricerca", "aperto"), ("selezione", "aperto"), ("cassaforte", "chiusa")):
        riga = {"pezzo": pezzo, "da": _data(lim[pezzo][0]), "a": _data(lim[pezzo][1]), "stato": stato}
        for m in config["monete"]:
            riga[f"barre {corte[m]}"] = _f(barre[pezzo][m]) if pezzo in barre else "—"
        righe.append(riga)
    _mostra((titolo, pd.DataFrame(righe)))


def _flusso(config: dict) -> None:
    """(docs/89 §3 passo 8) I confini dei filtri di flusso in una riga, o perché non ci sono."""
    from engine.fabbrica.blocchi import FILTRI_FLUSSO, MOTIVO_SENZA_FLUSSO
    from engine.fabbrica.config import profilo_lista
    from engine.profili import motivo_senza_flusso
    b = config["blocchi"]
    if "FLUSSO_SBIL_BASSO" not in b:                 # (14/12, K3) il motivo del profilo: Bybit, o il broker MT5
        _nota(f"Filtri di flusso: non ci sono "
              f"({motivo_senza_flusso(profilo_lista(config['monete'])) or MOTIVO_SENZA_FLUSSO}).")
        return
    v = lambda x: _f(float(x), 3)          # noqa: E731
    confini = pd.DataFrame({
        "filtro": ["sbilancio", "percentile dello sbilancio", "accordo", "assorbimento"],
        "confini": [f"sotto {v(b['FLUSSO_SBIL_MEDIO']['da'][0])} / fino a {v(b['FLUSSO_SBIL_MEDIO']['a'][0])} / sopra",
                    f"sotto {v(b['FLUSSO_PCT_MEDIO']['da'][0])} / fino a {v(b['FLUSSO_PCT_MEDIO']['a'][0])} / sopra",
                    "sì / no", f"sopra / sotto {v(b['FLUSSO_ASSORB_ALTO']['da'][0])}"]})
    _dettaglio(f"I confini dei filtri di flusso ({len(FILTRI_FLUSSO)}), dal pezzo di ricerca di tutti i simboli",
               ("", confini))


def _vista_classifica(tab: pd.DataFrame) -> pd.DataFrame:
    """Le righe della classifica: posto, trigger, eventi, guadagno lordo in ATR e in % e costo, barre in comune. La
    regola in parole sta a parte (_regole_trigger, docs/93 voce 17)."""
    return pd.DataFrame({
        "posto": tab["posto"].to_numpy(), "trigger": tab["blocco"].to_numpy(),
        "eventi": tab["eventi"].to_numpy(), "lordo (ATR)": tab["lordo_atr"].round(4).to_numpy(),
        "lordo (%)": _pct(tab["lordo_bp"]), "costo (ATR)": tab["costo_atr"].round(4).to_numpy(),
        "in comune (%)": (100 * tab["in_comune"].astype(float)).round(0).to_numpy(),
        "con": tab["simile"].to_numpy()})


def _regole_trigger(tab: pd.DataFrame, config: dict) -> pd.DataFrame:
    """(docs/93 voce 17) La sigla di ogni trigger di `tab` e la sua regola in parole (con i valori centrali)."""
    from engine.fabbrica.blocchi import blocchi_da_config
    from engine.fabbrica.schede import nome_breve
    centrali = {b.nome: b.centrali() for b in blocchi_da_config(config) if b.tipo == "trigger"}
    return pd.DataFrame({
        "trigger": tab["blocco"].to_numpy(),
        "regola": [nome_breve(n, centrali.get(n, {}), config["timeframe"]).split(" · ", 1)[-1] for n in tab["blocco"]]})


MOSTRATI = 20            # le prime righe della classifica per lato, aperte; le altre nella sezione chiusa
NEI_GRAFICI = 10         # docs/93 voci 70–71: i primi trigger per lato nei grafici della cella 1


def _mostra_classifica(st, riga: _RigaCheCambia | None = None) -> None:
    """Cella 1: quanti trigger misurati e sopra zero per lato, le prime righe per lato (senza la regola), le regole dei
    trigger in una sezione chiusa, i grafici dei primi 10 per lato, la classifica intera chiusa."""
    from engine.fabbrica.generatore import NOME_LATO, lati_config
    tab, config = st.classifica, st.config
    H = config["classifica"]["orizzonte"]
    lati = [NOME_LATO[x] for x in lati_config(config)]
    sopra = {lato: tab[(tab["lato"] == lato) & (tab["posto"] > 0)] for lato in lati}
    _nota(f"Classifica a {_f(H)} barre, pezzo di ricerca, prima dei costi: {_f(len(tab))} trigger e lati misurati "
          f"(almeno {_f(config['classifica']['min_eventi'])} eventi sommando i simboli; una prova ciascuno, scritta nel "
          "conto); sopra zero " + " e ".join(f"{_f(len(sopra[lato]))} {lato}" for lato in lati) + ".")
    for lato in lati:
        if len(sopra[lato]):
            _mostra((f"I primi {min(MOSTRATI, len(sopra[lato]))} {lato}", _vista_classifica(sopra[lato].head(MOSTRATI))))
        else:
            _avviso(f"{lato}: nessun trigger sopra zero: alla cella 2 il lato {lato} resta vuoto.")
    if any(len(sopra[lato]) for lato in lati):
        _dettaglio("Le regole dei trigger", *[(f"I primi {min(MOSTRATI, len(sopra[lato]))} {lato}",
                                               _regole_trigger(sopra[lato].head(MOSTRATI), config))
                                              for lato in lati if len(sopra[lato])])
    _nota("«Lordo» = in media quanto si muove il prezzo a favore in H barre, prima dei costi, in ATR (0,05 = un "
          "ventesimo di una giornata tipica del simbolo) e in %; il costo (commissione e spread) è solo da "
          "leggere. «In comune» = quante delle sue barre sono anche barre del trigger più simile fra quelli sopra "
          "(«con»). Pochi eventi = media meno stabile. Nei grafici, i primi 10 per lato a ogni durata.")
    _grafici_classifica(st, {x: list(sopra[NOME_LATO[x]]["blocco"].head(NEI_GRAFICI)) for x in lati_config(config)},
                        riga)
    _dettaglio(f"La classifica intera ({len(tab)} righe)", *[(lato, _vista_classifica(tab[tab["lato"] == lato]))
                                                             for lato in lati])


def _grafici_classifica(st, trigger: dict, riga: _RigaCheCambia | None = None) -> list:
    """
    (docs/93 voci 70–71) I grafici della cella 1, uno per lato: per ognuno dei primi trigger della classifica
    (`trigger` = {1: [...], -1: [...]}) il guadagno medio lordo in ATR a 1, 2, … 2 × H teorico barre, sul pezzo di
    ricerca (ricerca.curve_trigger, come la curva della cella 2 ma trigger per trigger); la tratteggiata del costo medio
    dei trigger del lato insieme (commissione, spread e funding / swap, come la cella 2); la riga verticale all'H teorico. Non è
    una prova. Ritorna le figure.
    """
    import matplotlib.pyplot as plt
    from engine.fabbrica.generatore import NOME_LATO
    from engine.fabbrica.ricerca import curve_trigger
    trigger = {lato: nomi for lato, nomi in trigger.items() if nomi}
    if not trigger:
        return []
    if riga is not None:
        riga.scrivi("I grafici dei primi trigger della classifica…")
    c = curve_trigger(st, trigger)
    H = st.config["classifica"]["orizzonte"]
    figure = []
    for lato, nomi in trigger.items():
        x = c[c["lato"] == NOME_LATO[lato]]
        fig, ax = plt.subplots(figsize=(11, 4.6))
        for n in nomi:
            t = x[x["trigger"] == n]
            ax.plot(t["H"], t["lordo_atr"], lw=1.3, label=n)
        tutti = x[x["trigger"] == "tutti"]
        ax.plot(tutti["H"], tutti["costo_atr"] + tutti["funding_atr"], lw=1.6, ls="--", color="#c26a1b",
                label="costo medio: commissione, spread e funding / swap")
        ax.axvline(H, color="grey", lw=1, ls=":", label=f"H teorico: {H} barre")
        ax.axhline(0, color="black", lw=.8)
        ax.set_title(f"{NOME_LATO[lato]} · i primi {len(nomi)} trigger della classifica, guadagno medio prima dei costi")
        ax.set_xlabel("barre in posizione")
        ax.set_ylabel("ATR")
        ax.grid(alpha=.3)
        ax.legend(fontsize=7, ncol=2, loc="best")
        plt.tight_layout()
        plt.show()
        figure.append(fig)
    return figure


# ------------------------------------------------------------------ 2 · Portafoglio e curva
@dataclass
class Portafoglio:
    studio: object
    portafoglio: dict                         # {1: [trigger], -1: [trigger]}, in ordine di classifica
    curva: pd.DataFrame                       # classifica.COLONNE_CURVA


def curva(studio, quanti_long: int = 10, quanti_short: int = 10) -> Portafoglio:
    """
    Cella 2 · Portafoglio e curva (docs/89 §3 passi 4 e 5). Il portafoglio = i primi `quanti_long` e `quanti_short`
    della classifica sopra zero (generatore.scegli_portafoglio: 0 = quel lato non si usa, un numero più grande = tutti
    quelli sopra zero); poi la curva dell'orizzonte: per lato, il guadagno medio prima dei costi di tutti gli eventi del
    portafoglio insieme, da 1 a 2 × H teorico barre, con il costo (commissione, spread e funding / swap medio) tratteggiato.
    Salvata come CSV nella cartella dello studio.
    """
    import matplotlib.pyplot as plt
    from engine.fabbrica.generatore import NOME_LATO, lati_config, scegli_portafoglio
    from engine.fabbrica.ricerca import curva_portafoglio
    config = studio.config
    lati = lati_config(config)
    quanti = {lato: int(quanti_long if lato == 1 else quanti_short) for lato in lati}
    port = scegli_portafoglio(studio.classifica, quanti)
    if not any(port.values()):
        raise ValueError("il portafoglio è vuoto: scrivi almeno un trigger per lato (o la classifica non ha trigger "
                         "sopra zero).")
    riga = _RigaCheCambia()
    riga.scrivi("Curva dell'orizzonte…")
    c = curva_portafoglio(studio, port)
    riga.chiudi()
    c.to_csv(os.path.join(studio.cartella, f"curva_L{len(port.get(1, []))}_S{len(port.get(-1, []))}.csv"),
             index=False)
    H = config["classifica"]["orizzonte"]
    _titolo(f"Portafoglio · " + " · ".join(f"{len(port[lato])} {NOME_LATO[lato]}" for lato in lati))
    for lato in lati:
        t = studio.classifica
        t = t[(t["lato"] == NOME_LATO[lato]) & t["blocco"].isin(port[lato])]
        if len(t):
            _mostra((f"Il portafoglio {NOME_LATO[lato]}", _vista_classifica(t)))
        else:
            _nota(f"{NOME_LATO[lato]}: nessun trigger, il lato non si usa.")
    fig, assi = plt.subplots(1, len(lati), figsize=(6 * len(lati), 4.2), squeeze=False)
    for ax, lato in zip(assi[0], lati):
        x = c[c["lato"] == NOME_LATO[lato]]
        if port[lato]:
            ax.plot(x["H"], x["lordo_atr"], lw=2, color="#1f5f99", label="guadagno medio prima dei costi")
            ax.plot(x["H"], x["costo_atr"] + x["funding_atr"], lw=1.4, ls="--", color="#c26a1b",
                    label="costo: commissione, spread e funding / swap")
        ax.axvline(H, color="grey", lw=1, ls=":", label=f"H teorico: {H} barre")
        ax.axhline(0, color="black", lw=.8)
        ax.set_title(f"{NOME_LATO[lato]} · {len(port[lato])} trigger")
        ax.set_xlabel("barre in posizione (H)")
        ax.set_ylabel("ATR")
        ax.grid(alpha=.3)
        ax.legend(fontsize=8)
    plt.tight_layout()
    plt.show()
    # docs/93 voce 25: tre colonne, una tabella per lato; netto = lordo − costo − funding / swap (gli stessi numeri)
    _dettaglio("La curva in numeri", *[
        (NOME_LATO[lato], pd.DataFrame({
            "barre": x["H"].to_numpy(),
            "netto (ATR)": (x["lordo_atr"] - x["costo_atr"] - x["funding_atr"]).to_numpy(),
            "netto (%)": _pct(x["lordo_bp"] - x["costo_bp"] - x["funding_bp"])}))
        for lato in lati if port[lato] for x in [c[c["lato"] == NOME_LATO[lato]]]])
    return Portafoglio(studio, port, c)


# ------------------------------------------------------------------ 3 · La ricerca
def config_ricerca(pf: Portafoglio, orizzonte_long: int, orizzonte_short: int) -> dict:
    """
    (docs/89 §4) La config della ricerca: quella dello studio con il portafoglio (i nomi), la durata dei due lati e il
    tetto del budget (D6: il massimo dei blocchi tenuti, ricerca.conti_ricerca, arrotondato in su ai 10.000).
    """
    import copy
    from engine.fabbrica.config import controlla_config, tetto_budget
    from engine.fabbrica.generatore import NOME_LATO
    from engine.fabbrica.ricerca import conti_ricerca
    config = copy.deepcopy(pf.studio.config)
    for nome, h in (("long", orizzonte_long), ("short", orizzonte_short)):
        if isinstance(h, bool) or int(h) != h or int(h) < 1:
            raise ValueError(f"H {nome} {h!r}: un numero intero di barre, da 1 in su.")
    config["portafoglio"] = {NOME_LATO[lato]: list(pf.portafoglio.get(lato, [])) for lato in (1, -1)}
    config["durata"] = {"long": int(orizzonte_long), "short": int(orizzonte_short)}
    config["budget"]["totale"] = tetto_budget(conti_ricerca(config, pf.studio.blocchi, pf.studio.rimaste)["massimo"])
    return controlla_config(config)


def ricerca(pf: Portafoglio, orizzonte_long: int, orizzonte_short: int, data: str | None = None):
    """
    Cella 3 · La ricerca (docs/89 §3 passi 6–10). La config con portafoglio e durata, poi la ricerca (turno 1, turno 2,
    altopiano, selezione) o la ripresa da dove era. Alla fine il riepilogo, che si scrive anche in
    <ricerca>/riepilogo.json con i blocchi tolti sul timeframe. Interrotta (■), dice di rilanciare la cella e ritorna
    None.
    """
    from engine.fabbrica.ricerca import conti_ricerca, lancia
    st = pf.studio
    config = config_ricerca(pf, orizzonte_long, orizzonte_short)
    conti = conti_ricerca(config, st.blocchi, st.rimaste)
    barre = sum(st.pezzi.barre("ricerca").values())
    da, a = stima_minuti(conti["massimo"], barre, config["processi"])
    _nota(f"Durata {_f(config['durata']['long'])} barre long, {_f(config['durata']['short'])} short · "
          f"{_minuti_da_a(da, a)}")
    try:
        r = lancia(config, st.cartella_dati, verbose=False, data=data, avanzamento=_stampa_avanzamento(),
                   profilo=st.profilo)
    except KeyboardInterrupt:
        _avviso("Ricerca interrotta. Rilancia questa cella: riparte da dove era, senza rifare le teorie già finite.")
        return None
    riepilogo = {"id_ricerca": r.id_ricerca, "monete": config["monete"], "timeframe": config["timeframe"],
                 "finita": r.finita, "durata_s": r.durata_s, "prove": r.prove, "budget_massimo": r.budget_massimo,
                 "imbuto": r.imbuto, "conto": r.conto, "blocchi_esclusi": st.esclusi,
                 "classifica": {"orizzonte": config["classifica"]["orizzonte"], "misurati": len(r.classifica)},
                 "portafoglio": config["portafoglio"], "durata": config["durata"],
                 "valori_degeneri_avvio": len(r.degeneri_avvio),
                 "valori_degeneri_altopiano": len(r.degeneri_altopiano)}
    with open(os.path.join(r.cartella, FILE_RIEPILOGO + ".tmp"), "w", encoding="utf-8") as f:
        f.write(registro.json_riga(riepilogo) + "\n")
    os.replace(os.path.join(r.cartella, FILE_RIEPILOGO + ".tmp"), os.path.join(r.cartella, FILE_RIEPILOGO))
    _nota(f"Ricerca {'finita' if r.finita else 'non finita'}: {_f(r.prove)} prove in questa ricerca, "
          f"{_f(r.durata_s / 60, 1)} minuti.")
    r.esclusi = st.esclusi
    return r


# ------------------------------------------------------------------ 4 · L'imbuto
def _cassaforte_dal_registro(r) -> dict:
    """Entrate e passate in cassaforte di questa ricerca, dal registro (la cassaforte non si riapre)."""
    base = os.path.dirname(r.cartella)
    eventi = registro.leggi_registro(base)
    entrate = list(dict.fromkeys(s["id_strategia"] for e in eventi if e.get("tipo") == cas_mod.INGRESSO
                                 and e.get("id_ricerca") == r.id_ricerca for s in e["strategie"]))
    esiti = {x["id_strategia"]: x["esito"] for e in eventi if e.get("tipo") == cas_mod.ESITO
             and e.get("id_ricerca") == r.id_ricerca for x in e["risultati"]}
    return {"entrate": entrate, "passano": [i for i in entrate if esiti.get(i) == "passa"],
            "date": {s["id_strategia"]: e.get("quando") for e in eventi if e.get("tipo") == cas_mod.INGRESSO
                     and e.get("id_ricerca") == r.id_ricerca for s in e["strategie"]}}


COLORI_PEZZI = {"ricerca": "#2b7bba", "selezione": "#d98c1f", "cassaforte": "#2e8b57"}


def livelli_imbuto(r) -> list[tuple]:
    """
    (docs/93 voce 32) I livelli dell'imbuto, dall'alto: (passo, quante, frase, pezzo di dati). Gli stessi passi e numeri
    della tabella di sempre; la frase dice in parole semplici cosa succede a quel passo.
    """
    from engine.fabbrica.dati import Confini
    i = r.imbuto
    c = _cassaforte_dal_registro(r)
    lim = Confini.da_config(_config_ricerca(r)["confini"]).limiti()
    sel, scelte = i.get("selezione", 0), i.get("scelte", 0)
    return [
        ("classifica: trigger misurati", i["classifica"], "trigger misurati nella classifica", "ricerca"),
        ("portafoglio: trigger", i["portafoglio"], f"si tengono i {_f(int(i['portafoglio']))} migliori trigger",
         "ricerca"),
        ("turno 1: teorie", i["turno_1"], "teorie provate: il trigger da solo o con un filtro", "ricerca"),
        ("turno 1: tenute", i["turno_1_tenute"], "passano la condizione di qualità 1", "ricerca"),
        ("turno 2: teorie", i["turno_2"], "teorie con un secondo filtro", "ricerca"),
        ("turno 2: tenute", i["turno_2_tenute"], "passano la condizione di qualità 1", "ricerca"),
        ("altopiano: teorie", i["passo_2"], "le migliori, con i numeri spostati un po'", "ricerca"),
        ("altopiano: reggono", i["altopiano"], "reggono anche con i numeri spostati", "ricerca"),
        ("selezione: passano", sel, f"{_durata_testo(*lim['selezione'])} di dati nuovi: passano", "selezione"),
        ("scelte (una per famiglia)", scelte, f"{_f(int(sel))} strategie = {_f(int(scelte))} idee diverse",
         "selezione"),
        ("cassaforte: entrate", len(c["entrate"]),
         f"entrano in cassaforte ({_durata_testo(*lim['cassaforte'])} di dati mai visti)", "cassaforte"),
        ("cassaforte: passano", len(c["passano"]), "passano anche in cassaforte", "cassaforte")]


def _figura_imbuto(livelli: list[tuple]):
    """(docs/93 voce 32) L'imbuto a trapezi: a ogni livello il numero grande e la frase; il colore dice il pezzo di
    dati; le larghezze scendono a gradini uguali (in proporzione i numeri piccoli sarebbero invisibili)."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch, Polygon
    n = len(livelli)
    larghezza = np.linspace(1.0, 0.3, n + 1)
    fig, ax = plt.subplots(figsize=(11, 0.55 * n + 1.2))
    for k, (_, quante, frase, pezzo) in enumerate(livelli):
        alto, basso, y = n - k, n - k - 1, n - k - 0.5
        a, b = larghezza[k] / 2, larghezza[k + 1] / 2
        ax.add_patch(Polygon([(-a, alto - 0.04), (a, alto - 0.04), (b, basso + 0.04), (-b, basso + 0.04)],
                             closed=True, color=COLORI_PEZZI[pezzo]))
        ax.text(0, y, _f(int(quante)), ha="center", va="center", fontsize=14, fontweight="bold", color="white")
        ax.text(0.56, y, frase, ha="left", va="center", fontsize=10.5)
    ax.set_xlim(-0.55, 1.9)
    ax.set_ylim(0, n)
    ax.axis("off")
    ax.legend(handles=[Patch(color=c, label=f"pezzo di {p}") for p, c in COLORI_PEZZI.items()], loc="lower right",
              fontsize=9, frameon=False)
    ax.set_title("L'imbuto: quante restano a ogni passo", fontsize=13)
    plt.tight_layout()
    return fig


def imbuto(r) -> pd.DataFrame:
    """Cella 4. Quante strategie restano a ogni passo, nella figura a trapezi; i motivi di scarto in una sezione chiusa.
    Ritorna la tabella dei passi (passo, quante), che non si mostra più (docs/93 voce 33)."""
    import matplotlib.pyplot as plt
    livelli = livelli_imbuto(r)
    tab = pd.DataFrame([(p, q) for p, q, _, _ in livelli], columns=["passo", "quante"])
    _figura_imbuto(livelli)
    plt.show()
    _nota("Un imbuto che resta vuoto non è un errore: è una risposta.")
    scarti = []
    for turno in (1, 2):
        p1 = r.passo_1[r.passo_1["turno"] == turno] if len(r.passo_1) else r.passo_1
        if len(p1):
            scarti.append({"passo": f"turno {turno}", "motivo": "nessuna strategia passa la condizione 1",
                           "quante": int((~p1["tenuta"].astype(bool)).sum())})
    # (15/11) una riga per tipo di motivo, con il numero: i valori di ogni strategia stanno nella 5, fra le scartate
    if len(r.passo_2):
        tipi = r.passo_2[r.passo_2["esito"] != "regge"]["motivo"].map(tipo_motivo)
        for m, n in tipi.value_counts().items():
            scarti.append({"passo": "altopiano", "motivo": m, "quante": int(n)})
    if r.selezione is not None:
        t = r.selezione.tabella
        for m, n in t[t["esito"] == "scartata"]["motivo"].map(tipo_motivo).value_counts().items():
            scarti.append({"passo": "selezione", "motivo": m, "quante": int(n)})
    _dettaglio("I motivi di scarto", ("", pd.DataFrame(scarti, columns=["passo", "motivo", "quante"])))
    return tab


# (15/11) Il tipo di un motivo di scarto, senza i numeri della singola strategia: (schema, testo). Il primo schema che
# combacia decide; i gruppi tra parentesi dello schema riempiono il testo (le soglie della config, uguali per tutte).
# Dal 20/11 (docs/82 §14.3) la condizione 2 non ha più il verdetto con P(EV<0).
_TIPI_MOTIVO = (
    (r"^condizione 2: \d+ trade, meno di (\d+)$", "condizione 2, meno di {0} trade"),
    (r"^condizione 2: il trade migliore pesa il \S+ dei guadagni, oltre il (\S+)$",
     "condizione 2, il trade migliore pesa oltre il {0} dei guadagni"),
    (r"^condizione 2: totale / drawdown \S+, sotto (\S+)$", "condizione 2, totale / drawdown sotto {0}"),
    (r"^EV netto \S+ ATR, non sopra zero$", "EV netto in ATR non sopra zero"),
    (r"^nessuna delle \d+ candidate regge l'altopiano$", "nessuna candidata regge l'altopiano"),
    (r"^budget dell'altopiano finito \((\d+) prove\)$", "budget dell'altopiano finito ({0} prove)"),
    (r"^nessuna strategia passa la condizione 1$", "nessuna strategia passa la condizione 1"),
)


def tipo_motivo(motivo) -> str:
    """
    Il tipo di un motivo di scarto (cella 4, 15/11): «condizione 2: verdetto SCARTATA: EV netto -5.587 bp <= 0» →
    «condizione 2, EV netto ≤ 0». Un motivo che non combacia con nessuno schema resta com'è, con i numeri tolti («…»).
    """
    import re
    testo = str(motivo or "")
    for schema, tipo in _TIPI_MOTIVO:
        m = re.search(schema, testo)
        if m:
            return tipo.format(*[g.replace(".", ",") for g in m.groups()])
    return re.sub(r"-?\d+(?:[.,]\d+)*", "…", testo)


# ------------------------------------------------------------------ 5 · Le strategie rimaste
def _controlla_versione(r) -> None:
    """Celle 4–9 (D5 = B; docs/82 §12, D4 = A; §13; §14): una ricerca di una versione precedente si ferma con
    «ricerca non trovata» e dice di rilanciare le celle 1–3."""
    from engine.fabbrica.config import VERSIONE
    if _config_ricerca(r).get("versione") != VERSIONE:
        raise ValueError(VERSIONE_VECCHIA)


def numerate(r) -> pd.DataFrame:
    """La tabella della selezione numerata: prima le scelte, poi «stessa famiglia», poi le scartate; t più alto prima."""
    _controlla_versione(r)
    if r.selezione is None:
        raise ValueError("la ricerca non è finita: rilancia la 3 fino in fondo.")
    from engine.fabbrica import ml as ml_mod
    t = r.selezione.tabella.copy()
    t["_o"] = t["esito"].map(ORDINE_ESITI)
    t = t.sort_values(["_o", "t", "id_strategia"], ascending=[True, False, True]).drop(columns="_o")
    t.insert(0, "numero", range(1, len(t) + 1))
    t = t.reset_index(drop=True)
    dati = ml_mod.leggi(r.cartella)            # docs/89 §3 passo 16: le strategie ML dopo, nell'ordine della cella 6
    if dati and dati["strategie"]:
        extra = pd.DataFrame(dati["strategie"])
        extra.insert(0, "numero", range(len(t) + 1, len(t) + 1 + len(extra)))
        t = pd.concat([t, extra], ignore_index=True)
    return t


def _avviso_ml_vecchio(r) -> None:
    """(docs/107 §3) La riga di avviso delle celle 5–10 se il ML della ricerca è della versione di prima."""
    from engine.fabbrica import ml as ml_mod
    if ml_mod.vecchio(r.cartella):
        _avviso("Il ML di questa ricerca è della versione di prima: vale come non fatto e le sue strategie non compaiono. "
                "Le altre strategie non cambiano. Per rifarlo lancia la cella 6.")


def _regola_breve(riga, config) -> str:
    from engine.fabbrica.schede import regole_in_parole
    from engine.fabbrica.selezione import strategia_da_riga
    st = strategia_da_riga(riga, config["monete"], config["timeframe"])
    return " ".join(regole_in_parole(st, config["timeframe"])["righe"])


def _config_ricerca(r) -> dict:
    with open(os.path.join(r.cartella, "config.json"), encoding="utf-8") as f:
        return json.load(f)


def strategie_rimaste(r) -> pd.DataFrame:
    """
    Cella 5. Una riga per strategia, numerata (il numero serve alla 7 e alla 8), con la regola in parole e i numeri
    della selezione. Si mostrano solo le «scelta» (docs/92 §2), con la colonna «simili»: quante ALTRE strategie della
    sua famiglia passano la selezione (D1; le ML non hanno famiglia: 0). Dal 12/12 (docs/93 §6) niente «stessa
    famiglia», scartate e conto delle prove (restano nel risultato, nell'imbuto e nella scheda). Ritorna tutte le righe,
    come prima, con «simili» e i numeri della ricerca.
    """
    _controlla_versione(r)
    _avviso_ml_vecchio(r)
    config = _config_ricerca(r)
    t = numerate(r)
    p2 = r.passo_2.set_index("teoria")
    famiglia = t["famiglia"].where(t["famiglia"].notna(), None)
    membri = famiglia.dropna().value_counts()
    righe = []
    for x, fam in zip(t.to_dict("records"), famiglia):
        ric = p2.loc[x["teoria"]] if x["teoria"] in p2.index else {}
        righe.append({"numero": x["numero"], "lato": x["lato"], "regola": _regola_breve(x, config),
                      "trade ricerca": ric.get("trade"), "EV ricerca (ATR)": ric.get("ev_atr"),
                      "t ricerca": ric.get("t"), "trade selezione": x["trade"], "EV selezione (ATR)": x["ev_atr"],
                      "EV selezione (bp)": x["ev_bp"], "t selezione": x["t"], "esito": x["esito"],
                      "motivo": x["motivo"], "id_strategia": x["id_strategia"]})
    tab = pd.DataFrame(righe)
    tab.insert(tab.columns.get_loc("esito"), "simili",
               [int(membri.get(f, 1)) - 1 if f is not None else 0 for f in famiglia])
    scelte = tab[tab["esito"] == "scelta"]
    _titolo("Le strategie rimaste")
    if len(scelte):
        # docs/93 voce 38: senza «esito» e senza i numeri della ricerca (decide la selezione); EV anche in %
        _mostra(("", pd.DataFrame({
            "numero": scelte["numero"], "lato": scelte["lato"], "regola": scelte["regola"],
            "trade selezione": scelte["trade selezione"], "EV selezione (ATR)": scelte["EV selezione (ATR)"],
            "EV selezione (%)": _pct(scelte["EV selezione (bp)"]), "t selezione": scelte["t selezione"],
            "simili": scelte["simili"]})))
    else:
        _nota("Nessuna strategia è arrivata viva alla fine della selezione.")
    _nota("Passa chi supera la condizione 2 con EV netto sopra zero. «Simili» = quante altre strategie entrano quasi "
          "negli stessi momenti: questa le rappresenta.")
    _per_moneta(r.selezione.per_moneta, t.loc[t["esito"] == "scelta", ["id_strategia", "numero"]], "selezione")
    return tab


def _per_moneta(tab, numeri: pd.DataFrame, pezzo: str) -> None:
    """(docs/82 §14.5) La tabella per moneta (trade, EV, t), chiusa, solo da leggere."""
    if tab is None or not len(tab):
        return
    v = tab.merge(numeri, on="id_strategia").sort_values(["numero"], kind="mergesort")
    v = pd.DataFrame({"numero": v["numero"], "simbolo": v["moneta"].map(_corta),
                      f"trade {pezzo}": v["trade"], f"EV {pezzo} (ATR)": v["ev_atr"], f"EV {pezzo} (%)": _pct(v["ev_bp"]),
                      f"t {pezzo}": v["t"]})
    _dettaglio("Simbolo per simbolo (solo da leggere: la strategia vale per tutta la lista)", ("", v))


# ------------------------------------------------------------------ 6 · Il ML
def _soglia(x, lato: str):
    """La soglia di percentile scritta nella cella 6: vuoto o None = nessuna strategia su quel lato."""
    if x is None or (isinstance(x, str) and not x.strip()):
        return None
    try:
        v = float(str(x).replace(",", "."))
    except ValueError:
        raise ValueError(f"soglia {lato} {x!r}: un percentile da 0 a 100 (per esempio 70), o vuoto.") from None
    if not 0.0 <= v <= 100.0:
        raise ValueError(f"soglia {lato} {x!r}: un percentile da 0 a 100 (per esempio 70), o vuoto.")
    return v


def ml(r, soglia_long=None, soglia_short=None) -> dict:
    """
    Cella 6 · Il ML (docs/89 §3 passi 12–16, docs/88 §4). La prima volta addestra un LightGBM per lato sui casi del
    pezzo di ricerca e lo salva in <ricerca>/ml.json (poi si rilegge). Sulla selezione: ogni caso (un evento di un trigger
    del portafoglio) ha la probabilità del modello e il percentile fra gli ultimi 500 casi del lato (le monete insieme,
    solo casi precedenti; nei primi 500 non si entra); la tabella dei 10 decili, solo da leggere (si mostra in percentili
    con «da qui in su», ml.tabella_percentili, docs/93 D5; nel risultato resta quella dei decili). Per ogni lato con la
    soglia scritta (un percentile; vuoto = nessuna strategia): la strategia ML, con i trade veri del motore, uno alla volta
    per moneta, e i costi veri; nessun controllo di qualità, nessun altopiano. Le strategie ML si aggiungono a ml.json
    con il numero dopo quelli della 5 (i numeri già dati non cambiano) e contano una prova ciascuna (pezzo «selezione»).
    Ritorna {"decili": {lato: tabella}, "strategie": tabella delle strategie ML numerate, "dati": ml.json}.
    """
    from engine.fabbrica import ml as ml_mod
    from engine.fabbrica.dati import Confini, carica_pezzi
    from engine.fabbrica.generatore import NOME_LATO
    from engine.fabbrica.selezione import pezzo_selezione, valutatore_lista
    from engine.profili import profilo_ricerca
    _controlla_versione(r)
    if r.selezione is None:
        raise ValueError("la ricerca non è finita: rilancia la 3 fino in fondo.")
    _avviso_ml_vecchio(r)
    config = _config_ricerca(r)
    soglie = {1: _soglia(soglia_long, "long"), -1: _soglia(soglia_short, "short")}
    pezzi = carica_pezzi(config["monete"], config["timeframe"], Confini.da_config(config["confini"]),
                         _cartella_dati(r), profilo_ricerca(r.cartella, config["monete"]))
    riga = _RigaCheCambia()                  # docs/93 voce 44: le righe di attesa non restano
    dati = ml_mod.leggi(r.cartella)
    if dati is None:
        riga.scrivi("Addestramento dei modelli sul pezzo di ricerca…")
        dati = ml_mod.costruisci(config, pezzi, r.id_ricerca)
        ml_mod.scrivi(r.cartella, dati)
    lati = [lato for lato in (1, -1) if NOME_LATO[lato] in dati["modelli"]]
    for lato in (1, -1):
        if soglie[lato] is not None and lato not in lati:
            raise ValueError(f"soglia {NOME_LATO[lato]}: il portafoglio {NOME_LATO[lato]} è vuoto, non c'è il modello.")
    nuove = [ml_mod.strategia(dati, config, lato, soglie[lato]) for lato in lati if soglie[lato] is not None]
    cfg = ml_mod.config_con_ml(config, dati, [s.valori_di("ML")["soglia"] for s in nuove])
    riga.scrivi("Probabilità e percentili sulla selezione…")
    vl = valutatore_lista(cfg, {m: pezzo_selezione(pezzi[m]) for m in config["monete"]})
    inizio = ml_mod.inizio_selezione(config)
    decili = {}
    for lato in lati:
        mod = dati["modelli"][NOME_LATO[lato]]
        c = ml_mod.valuta_casi(vl, mod, inizio)
        decili[NOME_LATO[lato]] = tab = ml_mod.tabella_decili(c["percentile"], c["netto_atr"], c["netto_bp"])
        con_p = int(np.isfinite(c["percentile"].to_numpy(dtype=float)).sum())
        if lato == lati[0]:
            riga.chiudi()
        _titolo(f"Il ML {NOME_LATO[lato]}")
        _nota(f"Ha imparato su {_f(mod['casi_addestramento'])} eventi della ricerca; in selezione {_f(con_p)} eventi "
              "con un voto.")
        _mostra((f"I percentili sulla selezione, {NOME_LATO[lato]} (solo da leggere)",
                 ml_mod.tabella_percentili(c["percentile"], c["netto_atr"], c["netto_bp"])))
    prove = registro.FileProve(r.cartella)
    if nuove:
        riga.scrivi("Trade delle strategie ML con il motore…")
        ml_mod.metti_segnali(vl, cfg, nuove, inizio)
        gia = {x["id_strategia"] for x in dati["strategie"]}
        for s in nuove:
            strat = ml_mod.riga_strategia(s, vl.valuta(s), config)
            if strat["id_strategia"] not in gia:
                dati["strategie"].append(strat)
                gia.add(strat["id_strategia"])
            prove.aggiungi([{"id_ricerca": r.id_ricerca, "pezzo": "selezione", "fase": ml_mod.FASE,
                             "teoria": strat["teoria"], "id_strategia": strat["id_strategia"], "trade": strat["trade"],
                             "ev_atr": strat["ev_atr"], "t": strat["t"]}])
        ml_mod.scrivi(r.cartella, dati)
    riga.chiudi()
    num = numerate(r)
    strategie = num[num["teoria"].astype(str).str.contains(r"\|ML\|")]
    if len(strategie):
        vista = pd.DataFrame({"numero": strategie["numero"], "lato": strategie["lato"],
                              "soglia (percentile)": [json.loads(v)["ML"]["soglia"] for v in strategie["valori"]],
                              "trade selezione": strategie["trade"], "EV selezione (ATR)": strategie["ev_atr"],
                              "EV selezione (%)": _pct(strategie["ev_bp"]), "t selezione": strategie["t"],
                              "drawdown (ATR)": strategie["dd_atr"]})
        _titolo("Le strategie ML")
        _mostra(("", vista))
        _nota("Il numero serve alla 7 e alla 8, come quelli della 5. Cambiare la soglia = una strategia nuova, con lo "
              "stesso modello.")
    elif not nuove:
        _nota("Nessuna soglia scritta: nessuna strategia ML. Scrivi la soglia di un lato (per esempio 70) e rilancia.")
    _avviso("La soglia l'hai scelta guardando la selezione, quindi quei numeri non sono più «mai visti». Il giudizio è la "
            "cassaforte.")
    return {"decili": decili, "strategie": strategie, "dati": dati}


# ------------------------------------------------------------------ 7 · La cassaforte
def numeri_strategie(r, testo: str) -> list[str]:
    """Dal campo della 7 agli id: «» = nessuna; «tutte le scelte»; oppure numeri della 5 separati da virgole."""
    t = numerate(r)
    testo = (testo or "").strip().lower()
    if not testo:
        return []
    if testo in ("tutte", "tutte le scelte"):
        return list(t[t["esito"] == "scelta"]["id_strategia"])
    pezzi = [p for p in re.split(r"[,\s;]+", testo) if p]
    if not all(p.isdigit() for p in pezzi):
        raise ValueError(f"strategie {testo!r}: scrivi i numeri della 5 separati da virgole (es. «1, 3»), oppure "
                         "«tutte le scelte».")
    numeri = [int(p) for p in pezzi]
    fuori = [n for n in numeri if not 1 <= n <= len(t)]
    if fuori:
        raise ValueError(f"numeri {fuori}: la tabella della 5 va da 1 a {len(t)}.")
    return list(dict.fromkeys(t.set_index("numero").loc[n, "id_strategia"] for n in numeri))


def esito_cassaforte(r):
    """L'esito della cassaforte di questa ricerca (quello già letto in questa sessione, o rifatto senza ingressi)."""
    c = _ESITI_CASSAFORTE.get(r.id_ricerca)
    if c is None:
        c = cas_mod.esito_cassaforte(_cartella_dati(r), r.id_ricerca)
        _ESITI_CASSAFORTE[r.id_ricerca] = c
    return c


def _cartella_dati(r) -> str:
    """dati/fabbrica/<SYMBOL>_<TF>/<id> -> dati."""
    return os.path.dirname(os.path.dirname(os.path.dirname(r.cartella)))


def cassaforte(r, strategie: str = ""):
    """
    Cella 7. Le strategie scelte (numeri della 5 o «tutte le scelte») entrano in cassaforte e si provano sull'ultimo
    pezzo, anche se erano già entrate (10/11): ogni lancio è un ingresso nel registro, da leggere. Vuoto = nessun
    ingresso: si mostra l'esito di quelle già entrate, se ce ne sono. La tabella ha tutte le strategie entrate in
    questa ricerca, una riga ciascuna.
    """
    _controlla_versione(r)
    _avviso_ml_vecchio(r)
    cartella = _cartella_dati(r)
    ids = numeri_strategie(r, strategie)
    gia = _cassaforte_dal_registro(r)
    if not ids and not gia["entrate"]:
        _nota("Nessuna strategia scelta: in cassaforte non è entrato niente.")
        return None
    if ids:
        c = cas_mod.entra(cartella, r.id_ricerca, ids)
        if set(gia["entrate"]) - set(ids):
            c = cas_mod.esito_cassaforte(cartella, r.id_ricerca)
    else:
        c = cas_mod.esito_cassaforte(cartella, r.id_ricerca)
    _ESITI_CASSAFORTE[r.id_ricerca] = c
    num = numerate(r).set_index("id_strategia")["numero"]
    tab = c.tabella
    costi = [costo_massimo_trade(c.trade[i]) for i in tab["id_strategia"]]     # docs/94 voce 1: solo da leggere
    vista = pd.DataFrame({"numero": [num.get(i) for i in tab["id_strategia"]], "lato": tab["lato"],
                          "t selezione": tab["t_selezione"], "EV selezione (ATR)": tab["ev_atr_selezione"],
                          "trade cassaforte": tab["trade"], "EV cassaforte (ATR)": tab["ev_atr"],
                          "EV cassaforte (%)": _pct(tab["ev_bp"]),
                          "costo pagato (%)": [x["pagato"] for x in costi],
                          "costo massimo (%)": [x["massimo"] for x in costi],
                          "t cassaforte": tab["t"], "esito": tab["esito"]})
    _titolo(f"La cassaforte · dal {pd.Timestamp(c.tratto['da']):%d/%m/%Y} al {pd.Timestamp(c.tratto['a']):%d/%m/%Y}")
    _mostra(("", vista.sort_values("numero")))
    _per_moneta(c.per_moneta, numerate(r)[["id_strategia", "numero"]], "cassaforte")
    if tab["teoria"].astype(str).str.contains(r"\|ML\|").any():       # D10: accanto al ML solo il buy & hold
        from engine.fabbrica.ml import buy_and_hold
        bh = buy_and_hold({m: c.pezzo[m].df.iloc[c.pezzo[m].inizio:] for m in c.config["monete"]})
        _mostra(("Accanto alle strategie ML: il buy & hold in cassaforte (%), solo da leggere",
                 pd.DataFrame({"simbolo": [x if x == "media" else _corta(x) for x in bh["moneta"]],
                               "buy & hold (%)": _pct(bh["rendimento_bp"])})))
    _nota("Passa chi ha EV netto sopra zero.")     # docs/93 voce 52: entrate, prove e soglia del t nel registro e nella scheda
    return c


# ------------------------------------------------------------------ 8 · MM, stress test e verifica dei trade
# I riquadri del Lab rimandano alle sue schermate; nella fabbrica quelle schermate non ci sono (Mattia, 08/11, nota per
# L5b). Durante la cella 8 i testi passano da qui: rimandi riscritti, nomi temporanei FAB_SES_… al posto del nome breve
# del blocco. Il Lab non cambia: le sue funzioni sono le stesse, si sostituisce solo il testo che mostrano, e solo
# dentro _testi_fabbrica.
RIMANDI = (
    (r"Poi vai alla schermata 8 \(verifica dei trade\) e alla 9 \(stress test\)\.",
     "In questa cella seguono lo stress test e la verifica dei trade."),
    (r"Usa la scheda della 6 di adesso: ([^,]+ trade in-sample e [^,]+ out-of-sample), .*?Se rifai la 6, rifai anche "
     r"questa schermata\.", r"Usa i trade della strategia: \1 (in-sample = selezione, out-of-sample = selezione + "
                            r"cassaforte)."),
    (r"Drawdown che accetti, dalla schermata 7:", "Drawdown che accetti, dal money management qui sopra:"),
    # docs/92 D5: una frase sola sul rischio, che vale per ogni strategia del portafoglio (solo testo)
    (r"rischio fisso: rischio = (?:distanza dallo stop \+ costi|stop di calcolo \(stop spento: la soglia al 90° "
     r"percentile, letta come rischio tipico\) \+ costi)\.",
     "rischio fisso: rischio = distanza dallo stop di ogni strategia (con lo stop spento, la soglia al 90° percentile, "
     "letta come rischio tipico) + costi."),
    (r"Apri la lente qui sotto per vedere un trade sul grafico, poi vai alla schermata 9\.",
     "Per vedere un trade sul grafico scrivi il suo numero in «trade da vedere» e rilancia la cella; poi vai alla 9."),
    (r"Cambia numero o data per guardare altri trade, o lascia il numero a 0 per pescarne uno a caso\.",
     "Per guardare un altro trade cambia il numero in «trade da vedere» e rilancia la cella."),
    (r"[Pp]oi vai alla schermata \d+\.", "Poi vai alla 9 · Le schede."),
    (r"[^.;]*\bschermat[ae]\b[^.;]*[.;]", ""),          # ogni altra frase che rimanda a una schermata del Lab
    # docs/82 §14.4: con più monete i lotti sono quelli della moneta di ogni trade
    (r"lotti da [\d.,]+ a passi di [\d.,]+, massimo [\d.,]+, ",
     "lotti con il minimo, il passo e il massimo del simbolo di ogni trade, "),
    (r"Esempio: con [^.]*?(?:pips|\$ per pip\)) sono [\d.,]+ lotti\. Sotto [\d.,]+ lotti il trade si salta;",
     "Il lotto minimo e il passo sono quelli del simbolo di ogni trade: sotto il minimo il trade si salta;"),
    # (15/12, docs/95 §7) la leva è quella del simbolo di ogni trade (i CFD di categorie diverse ne hanno diverse)
    (r"il nozionale non supera [\d.,]+ volte il capitale\.",
     "il nozionale non supera il capitale per la leva del simbolo di ogni trade."),
)
_AIUTANTI = ("_riquadro", "_nota", "_avviso", "_spiegazione", "_titolo", "_mostra", "_dettaglio")


def _riscrivi(testo, nomi: dict):
    """Un testo del Lab con i nomi brevi dei blocchi e i rimandi della fabbrica (vedi RIMANDI)."""
    if not isinstance(testo, str):
        return testo
    prima = testo
    for vecchio in sorted(nomi, key=len, reverse=True):
        testo = testo.replace(vecchio, nomi[vecchio])
    for schema, nuovo in RIMANDI:
        testo = re.sub(schema, nuovo, testo)
    return testo if testo == prima else re.sub(r" {2,}", " ", testo).strip()


def _riscrivi_tabella(df, nomi: dict):
    if not isinstance(df, pd.DataFrame):
        return df
    out = df.copy()
    out.columns = [_riscrivi(c, nomi) for c in out.columns]
    for c in out.columns:
        if out[c].dtype == object or pd.api.types.is_string_dtype(out[c]):
            out[c] = [_riscrivi(x, nomi) for x in out[c]]
    return out


@contextlib.contextmanager
def _testi_fabbrica(ss: dict):
    """Dentro il blocco, i testi che le funzioni del Lab mostrano sono quelli della fabbrica (vedi RIMANDI). `ss` = le
    Sessioni delle monete ({symbol: Sessione}): i nomi temporanei di tutte diventano i nomi brevi dei blocchi."""
    from engine.fabbrica.schede import nome_breve
    v = _v()
    nomi = {}
    for s in ss.values():
        st = s.fabbrica["strategia"]
        nomi.update({temp: nome_breve(blocco, st.valori_di(blocco), s.timeframe) for blocco, temp in
                     s.fabbrica.get("nomi", {}).items()})
        nomi[s.filtro] = " + ".join(nome_breve(b, st.valori_di(b), s.timeframe) for b in st.blocchi)
    orig = {n: getattr(v, n) for n in _AIUTANTI}

    def testo(nome):
        return lambda *a, **k: orig[nome](*[_riscrivi(x, nomi) for x in a], **k)

    def tabelle(nome, prime: int):
        def f(*a, **k):
            a = list(a)
            for i in range(prime):
                if i < len(a):
                    a[i] = _riscrivi(a[i], nomi)
            a[prime:] = [(_riscrivi(t, nomi), _riscrivi_tabella(df, nomi)) for t, df in a[prime:]]
            return orig[nome](*a, **k)
        return f

    for n in ("_riquadro", "_nota", "_avviso", "_spiegazione", "_titolo"):
        setattr(v, n, testo(n))
    v._mostra, v._dettaglio = tabelle("_mostra", 0), tabelle("_dettaglio", 1)
    try:
        yield nomi
    finally:
        for n, f in orig.items():
            setattr(v, n, f)

def _riassunto(x):
    from engine.fabbrica.schede import _pulito
    return _pulito(x)


def trade_da_vedere_in(testo: str, monete: list, numeri: list | None = None) -> tuple | None:
    """
    (docs/82 §14.5; docs/92 §3.5) Il campo «trade da vedere» della 8: «ETH 3» = il trade 3 di ETH in cassaforte,
    «in-sample ETH 5» = il trade 5 di ETH nell'in-sample; con una moneta sola basta il numero («3», «in-sample 5»). Con
    più strategie (`numeri` = i numeri della 5 del portafoglio) davanti alla moneta il numero della strategia: «3 ETH 2»,
    «in-sample 3 ETH 5»; con una strategia sola si può non scriverlo, come la moneta con una moneta sola. Ritorna
    (numero della strategia, symbol, periodo, numero del trade) o None se vuoto.
    """
    numeri = [int(n) for n in (numeri or [])]
    testo = (testo or "").strip().upper()
    if not testo:
        return None
    m = re.fullmatch(r"(IN-SAMPLE\s+)?(?:(\d+)\s+)?(?:([A-Z]+)\s+)?(\d+)", testo)
    corte = {x.rsplit("_", 1)[1].removesuffix("USDT"): x for x in monete}
    esempio = f"{numeri[0]} " if len(numeri) > 1 else ""
    if (not m or (m.group(3) is None and len(monete) > 1) or (m.group(3) is not None and m.group(3) not in corte)
            or (m.group(2) is None and len(numeri) > 1)
            or (m.group(2) is not None and numeri and int(m.group(2)) not in numeri)):
        chi = (f"il numero della strategia ({', '.join(map(str, numeri))}), " if len(numeri) > 1 else "")
        raise ValueError(f"trade da vedere {testo!r}: scrivi {chi}il simbolo e il numero (es. «{esempio}"
                         f"{next(iter(corte))} 3»), o «in-sample {esempio}{next(iter(corte))} 5»; simboli della lista: "
                         f"{', '.join(corte)}.")
    moneta = corte[m.group(3)] if m.group(3) else monete[0]
    numero = int(m.group(2)) if m.group(2) else (numeri[0] if numeri else None)
    return numero, moneta, ("in-sample" if m.group(1) else "out-of-sample"), int(m.group(4))


def numeri_portafoglio(r, testo) -> list[tuple[int, str]]:
    """
    (docs/92 §3.1) Dal campo `numeri` della 8 ai membri del portafoglio, [(numero della 5, id_strategia)], ordinati per
    numero e senza doppi: «153», «1, 3, 5, 153» («3, 1» = «1, 3»), oppure «tutte» = le strategie entrate in cassaforte
    in questo tratto (D4). Si ferma su un numero fuori tabella o non entrato in cassaforte.
    """
    t = numerate(r).set_index("numero")["id_strategia"]
    c = esito_cassaforte(r)
    testo = str(testo if testo is not None else "").strip().lower()
    if testo == "tutte":
        membri = [(int(n), i) for n, i in t.items() if i in c.trade]
        if not membri:
            raise ValueError("nessuna strategia è entrata in cassaforte: falla entrare alla 7.")
        return sorted(membri)
    pezzi = [x for x in re.split(r"[,\s;]+", testo) if x]
    if not pezzi or not all(x.isdigit() for x in pezzi):
        raise ValueError(f"numeri {testo!r}: scrivi i numeri della 5 separati da virgole (es. «1, 3»), oppure «tutte».")
    numeri = sorted({int(x) for x in pezzi})
    fuori = [n for n in numeri if n not in t.index]
    if fuori:
        raise ValueError(f"numero {', '.join(map(str, fuori))}: la tabella della 5 va da 1 a {len(t)}.")
    for n in numeri:
        if t.loc[n] not in c.trade:
            raise ValueError(f"la strategia {n} non è entrata in cassaforte: falla entrare alla 7.")
    return [(n, t.loc[n]) for n in numeri]


def nome_riassunto(membri) -> str:
    """(docs/92 §3.7, D3) Il nome del riassunto in <ricerca>/mm/: l'id con una strategia (come prima, la cella 9 lo
    legge), «portafoglio_1-3-5-153» con più strategie (la 9 non lo legge)."""
    if len(membri) == 1:
        return membri[0][1]
    return "portafoglio_" + "-".join(str(n) for n, _ in membri)


def _drawdown_pct(guadagni, capitale: float) -> float:
    """Il calo massimo della curva capitale + guadagni cumulati dal suo picco, in % del picco (come il «Drawdown massimo» del conto)."""
    g = np.asarray(guadagni, dtype=float)
    if not len(g):
        return 0.0
    curva = capitale + np.cumsum(g)
    picco = np.maximum.accumulate(np.r_[capitale, curva])[1:]
    with np.errstate(invalid="ignore", divide="ignore"):
        return float(np.max(np.where(picco > 0, (picco - curva) / picco, 0.0)) * 100.0)


def contributi(mm: dict, membri, r, c) -> pd.DataFrame:
    """
    (docs/92 §3.5) La tabella dei contributi, solo da leggere: una riga per strategia del portafoglio, più la riga
    «portafoglio». trade = i suoi trade nella curva fuori campione (selezione + cassaforte); EV in selezione e in
    cassaforte = i numeri delle celle 5 e 7; dollari con MM / senza MM = la somma dei suoi guadagni nelle due curve;
    drawdown da sola = il calo massimo della curva senza MM fatta con i soli suoi trade, dal picco in % del picco (come il «Drawdown massimo» del conto); toccati
    dalla leva = i suoi trade ridotti o saltati dal tetto della leva. Senza percentuale (nessuna rispetta il drawdown)
    le colonne del conto restano vuote.
    """
    from engine.money_management import RIDOTTO_LEVA, SALTATO_LEVA
    chi = np.asarray(mm.get("strategia_oos", []), dtype=object)
    capitale = float(mm["capitale"])
    p, fissi = mm.get("percorso_oos"), mm.get("senza_mm")
    con_mm = p["guadagno"].to_numpy(dtype=float) if p is not None else None
    leva = p["esito"].isin([RIDOTTO_LEVA, SALTATO_LEVA]).to_numpy() if p is not None else None
    senza = np.asarray(fissi["guadagni"], dtype=float) if fissi is not None else None
    num = numerate(r).set_index("id_strategia")
    ev_cas = c.tabella.drop_duplicates("id_strategia", keep="last").set_index("id_strategia")["ev_atr"]
    nan = float("nan")

    def riga(numero, lato, q, ev_sel, ev_c):
        return {"numero": numero, "lato": lato, "trade": int(q.sum()), "EV selezione (ATR)": ev_sel,
                "EV cassaforte (ATR)": ev_c,
                "dollari con MM": float(con_mm[q].sum()) if con_mm is not None else nan,
                "dollari senza MM": float(senza[q].sum()) if senza is not None else nan,
                "drawdown da sola (%)": _drawdown_pct(senza[q], capitale) if senza is not None else nan,
                "toccati dalla leva": int(leva[q].sum()) if leva is not None else None}

    righe = [riga(n, num.loc[i, "lato"], chi == i, float(num.loc[i, "ev_atr"]), float(ev_cas.get(i, nan)))
             for n, i in membri]
    righe.append(riga("portafoglio", "", np.ones(len(chi), dtype=bool), nan, nan))
    return pd.DataFrame(righe)


def mm_e_stress(r, numeri, capitale: float = 10_000.0, drawdown_max_pct: float = 20.0, anni: float = 1.0,
                modello: str = "rischio fisso", leva: float = 0, trade_da_vedere: str = "",
                simulazioni: int | None = None, simulazioni_stress: int | None = None) -> dict:
    """
    Cella 8. Per le strategie `numeri` della 5 (docs/92: uno o più numeri, o «tutte»; un intero vale come il suo
    testo), entrate in cassaforte, un portafoglio: i trade di tutte, su tutte le monete, in un elenco solo. Money
    management (schermata 7 del Lab; D17: la percentuale si sceglie sui trade della selezione e la curva fuori campione
    va dall'inizio della selezione alla fine della cassaforte, con e senza MM; D18: senza MM = la stessa cifra in
    dollari a ogni trade) e stress test (schermata 9) su tutto il portafoglio (docs/82 §14.4), la tabella dei contributi,
    e sempre la verifica dei trade (schermata 8), strategia per strategia e moneta per moneta. `trade_da_vedere`
    (facoltativo): «ETH 3», «in-sample ETH 5», con più strategie «3 ETH 2» (trade_da_vedere_in). Con un numero solo è la
    cella 8 di prima, al bit. Il riassunto va in <ricerca>/mm/<nome_riassunto>.json: per una strategia il file che la
    scheda legge; per un portafoglio «portafoglio_1-3.json», con «membri» al posto di «id_strategia», la colonna
    «numero» nella verifica e i «contributi» (D2). simulazioni*: meno solo nei collaudi.
    """
    from engine import vetrina_verifica
    from engine.fabbrica import sessione as ses
    _controlla_versione(r)
    _avviso_ml_vecchio(r)
    membri = numeri_portafoglio(r, numeri)
    c = esito_cassaforte(r)
    numeri_m = [n for n, _ in membri]
    vista = trade_da_vedere_in(trade_da_vedere, list(c.config["monete"]), numeri_m)
    chi = (f"Strategia {numeri_m[0]}" if len(membri) == 1 else f"Portafoglio {', '.join(map(str, numeri_m))}")
    monete = nome_monete(c.config["monete"])
    with ses.sessioni_portafoglio(c, [i for _, i in membri]) as gg:
        tutte = {(i, m): s for i, g in gg.items() for m, s in g.items()}
        with _testi_fabbrica(tutte):
            _titolo(f"{chi} · money management, {monete} insieme")
            mm = ses.money_management(tutte, capitale=capitale, drawdown_max_pct=drawdown_max_pct, anni=anni,
                                      modello=modello, leva=leva, simulazioni=simulazioni)
            # docs/93 voce 64: due righe
            _nota("La percentuale si sceglie sui trade della selezione; la curva fuori campione va dall'inizio della "
                  "selezione alla fine della cassaforte, con il MM e senza (la stessa cifra in dollari a ogni trade); la "
                  "linea verde è il buy & hold a parti uguali, solo prezzi (senza funding né swap), solo da leggere.")
            if len(tutte) > 1:
                _nota("Più simboli o strategie insieme: tutti i trade in un conto solo; la leva somma le posizioni aperte "
                      "e il suo tetto taglia l'eccesso.")
            _titolo(f"{chi} · stress test, {monete} insieme")
            st = (ses.stress_test(tutte, mm) if simulazioni_stress is None
                  else ses.stress_test(tutte, mm, simulazioni=int(simulazioni_stress)))
            contr = contributi(mm, membri, r, c)
            if len(membri) > 1:                       # docs/93 voce 66: con una strategia ripete il conto
                _titolo(f"{chi} · quanto ha portato ogni strategia (solo da leggere)")
                _mostra(("", contr))
                _nota("Una riga per strategia, sulla curva fuori campione (selezione + cassaforte): i suoi trade, l'EV "
                      "delle celle 5 e 7, i dollari che ha portato con il money management e senza, il calo massimo "
                      "della curva senza MM fatta con i soli suoi trade (dal picco, in % del picco, come il «Drawdown "
                      "massimo» del conto), i trade che il tetto della leva ha ridotto o saltato. I dollari sommano al "
                      "risultato del portafoglio.")
            _avviso("I membri del portafoglio si scelgono senza guardare la cassaforte (per esempio «tutte»: tutte le "
                    "strategie entrate). Togliere quelle che in cassaforte «non passano» migliora la curva per "
                    "costruzione: è come guardare il risultato e poi scegliere, e la curva non è più una prova.")
            verifiche = {}
            for n, i in membri:                       # docs/93 voce 67: una riga per strategia
                verifiche[n] = ses.verifica_trade(gg[i], "Verifica" if len(membri) == 1 else f"Strategia {n} · verifica")
            if vista is not None:
                vetrina_verifica.lente(gg[dict(membri)[vista[0]]][vista[1]], periodo=vista[2], numero=vista[3],
                                       mostra_trigger=False, in_percento=True)      # docs/94 voce 7
    if len(membri) == 1:
        ver = verifiche[numeri_m[0]]
        testa = {"id_strategia": membri[0][1]}
    else:
        ver = {k: pd.concat([v[k].assign(numero=n) for n, v in verifiche.items()], ignore_index=True)
               for k in ("regole", "uscite")}
        ver["per_strategia"] = verifiche
        testa = {"membri": [{"numero": n, "id_strategia": i} for n, i in membri]}
    riassunto = {
        "quando": registro.adesso(), **testa,
        "parametri": {"capitale": float(capitale), "drawdown_max_pct": float(drawdown_max_pct), "anni": float(anni),
                      "modello": modello, "leva": float(leva)},
        "mm": {"modello": mm["modello"], "percentuale": mm["f"], "deciso": mm.get("riga_deciso"),
               "sintesi": _sintesi(mm.get("sintesi"))},
        "stress": {"drawdown_max_usd": st.get("drawdown_max_usd"), "unita": st.get("unita"),
                   "sizing": st.get("sizing"), "controllo": st.get("controllo")},
        "verifica": {"regole": ver["regole"], "uscite": ver["uscite"]},
    }
    if len(membri) > 1:
        riassunto["contributi"] = contr
    riassunto = _riassunto(riassunto)
    cartella = os.path.join(r.cartella, "mm")
    os.makedirs(cartella, exist_ok=True)
    percorso = os.path.join(cartella, f"{nome_riassunto(membri)}.json")
    with open(percorso + ".tmp", "w", encoding="utf-8") as f:
        json.dump(riassunto, f, ensure_ascii=False, indent=2, allow_nan=False)
    os.replace(percorso + ".tmp", percorso)
    return {"mm": mm, "stress": st, "verifica": ver, "riassunto": riassunto, "percorso": percorso,
            "contributi": contr, "membri": membri}


def _sintesi(t):
    """La tabella di sintesi del money management con nomi di colonna stabili (la prima è senza nome)."""
    if t is None:
        return None
    t = t.copy()
    t.columns = ["voce", *[str(c) for c in t.columns[1:]]]
    return t


def leggi_mm(r, id_s: str) -> dict | None:
    """Il riassunto della cella 8 per una strategia, se c'è."""
    p = os.path.join(r.cartella, "mm", f"{id_s}.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ 9 · Le schede
def schede(r) -> list[tuple[str, str]]:
    """
    Cella 9. Un .md e un .json in <ricerca>/schede/ per ogni strategia entrata in cassaforte; mostra la prima. Nel .md
    (docs/94 voce 3) il costo massimo di selezione e cassaforte, solo da leggere: i trade della selezione sono quelli
    della cella 8 (le Sessioni, dall'inizio della selezione), quelli della cassaforte quelli della 7.
    """
    from engine.fabbrica import sessione as ses
    from engine.fabbrica.schede import componi_scheda, scrivi_scheda, testo_md
    _controlla_versione(r)
    _avviso_ml_vecchio(r)
    entrate = _cassaforte_dal_registro(r)["entrate"]
    if not entrate:
        _nota("Nessuna strategia è entrata in cassaforte: nessuna scheda.")
        return []
    c = esito_cassaforte(r)
    cartella = os.path.join(r.cartella, "schede")
    num = numerate(r).set_index("id_strategia")["numero"]
    ids = sorted(c.trade, key=lambda i: num.get(i, 0))
    costi = {}
    with ses.sessioni_portafoglio(c, ids) as gg:
        for i, g in gg.items():
            costi[i] = {"selezione": costo_massimo_trade({m: ses.trade_selezione(s) for m, s in g.items()}),
                        "cassaforte": costo_massimo_trade(c.trade[i])}
    fatte, prima = [], None
    for id_s in ids:
        sc = componi_scheda(r, c, id_s, leggi_mm(r, id_s))
        fatte.append(scrivi_scheda(sc, cartella, costi[id_s]))
        prima = prima or (sc, costi[id_s])
    _titolo(f"Le schede · {len(fatte)} strategie")
    _mostra(("", pd.DataFrame([{"numero": num.get(os.path.basename(m)[:-3]), "scheda": os.path.basename(m)}
                               for m, _ in fatte])))
    if _v()._in_notebook():
        from IPython.display import Markdown, display
        display(Markdown(testo_md(*prima)))
    else:
        print(testo_md(*prima))
    return fatte


# ------------------------------------------------------------------ 10 · Esporta per il bot
def _ricerca_per_id(cartella_dati, id_ricerca: str):
    """(docs/103 §3) Una ricerca già fatta, letta dal disco per id: quello che serve alle funzioni delle celle 5–8
    (id, cartella, tabella della selezione), senza rilanciare le celle 1–3."""
    from types import SimpleNamespace

    from engine.fabbrica.selezione import COLONNE
    _, _, cartella, _ = cas_mod._ricerca(cartella_dati, id_ricerca)
    with open(os.path.join(cartella, "selezione.json"), encoding="utf-8") as f:
        tabella = pd.DataFrame(json.loads(f.read())["tabella"], columns=COLONNE)
    return SimpleNamespace(id_ricerca=id_ricerca, cartella=cartella, selezione=SimpleNamespace(tabella=tabella))


def _rischio(testo) -> float | None:
    """Il campo «rischio_pct» (per esempio «0,5» = 0,50% del conto) come frazione; vuoto = None."""
    t = str(testo if testo is not None else "").strip().replace(",", ".").removesuffix("%").strip()
    if not t:
        return None
    try:
        x = float(t)
    except ValueError:
        raise ValueError(f"rischio_pct {testo!r}: scrivi un numero, per esempio «0,5» per lo 0,50% del conto.") from None
    if not 0.0 < x <= 100.0:
        raise ValueError(f"rischio_pct {testo!r}: deve stare sopra 0 e fino a 100.")
    return x / 100.0


def esporta_per_bot(r, numeri, rischio_pct="", id_ricerca: str = "", cartella_dati=None) -> str:
    """
    Cella 10 (docs/103 §3). Per le strategie `numeri` della 5 (come la 8: «1, 3, 5» o «tutte»), entrate in
    cassaforte, scrive <ricerca>/bot_<AAAAMMGG_HHMM>_<numeri>/ con bot.json e la copia del profilo: tutto quello che
    serve al bot (bot/). `id_ricerca` vuoto = la ricerca aperta (`r`); scritto = una ricerca già fatta, letta dal disco
    (`cartella_dati` = la cartella dei dati dell'Avvio). `rischio_pct` vuoto = la percentuale scelta dal Monte Carlo
    della 8 lanciata con gli stessi numeri; modello del MM e leva sono quelli dello stesso riassunto. Ritorna la
    cartella scritta.
    """
    import tempfile

    from engine.fabbrica import esporta as esp_mod
    id_ricerca = str(id_ricerca or "").strip()
    if id_ricerca and (r is None or getattr(r, "id_ricerca", None) != id_ricerca):
        if cartella_dati is None:
            if r is None:
                raise ValueError("scrivi anche la cartella dei dati (lancia l'Avvio).")
            cartella_dati = _cartella_dati(r)
        r = _ricerca_per_id(cartella_dati, id_ricerca)
    elif r is None:
        raise ValueError("nessuna ricerca aperta: lancia le celle 1–3, o scrivi l'id della ricerca in «id_ricerca».")
    _controlla_versione(r)
    _avviso_ml_vecchio(r)
    cartella_dati = _cartella_dati(r)
    membri = numeri_portafoglio(r, numeri)
    percorso = os.path.join(r.cartella, "mm", f"{nome_riassunto(membri)}.json")
    riassunto = None
    if os.path.exists(percorso):
        with open(percorso, encoding="utf-8") as f:
            riassunto = json.load(f)
    rischio = _rischio(rischio_pct)
    numeri_testo = ", ".join(str(n) for n, _ in membri)
    if rischio is None:
        rischio = ((riassunto or {}).get("mm") or {}).get("percentuale")
        if rischio is None:
            raise ValueError(f"manca il rischio a trade: lancia la cella 8 con numeri «{numeri_testo}» (e una "
                             "percentuale che rispetta il drawdown), oppure scrivi il rischio in «rischio_pct».")
    parametri = (riassunto or {}).get("parametri") or {}
    modello_mm, leva = parametri.get("modello", "rischio fisso"), float(parametri.get("leva", 0.0) or 0.0)
    c = esito_cassaforte(r)
    config = c.config
    t = numerate(r).set_index("id_strategia")
    righe = [{"numero": int(n), "id_strategia": i, "teoria": t.loc[i, "teoria"], "valori": t.loc[i, "valori"],
              "regole": _regola_breve({"teoria": t.loc[i, "teoria"], "valori": t.loc[i, "valori"],
                                       "id_strategia": i}, config)} for n, i in membri]
    riga = _RigaCheCambia()
    with tempfile.TemporaryDirectory() as lavoro:
        cartella, dati = esp_mod.esporta(c, r.cartella, cartella_dati, r.id_ricerca, righe, float(rischio),
                                         modello_mm, leva, lavoro, avanzamento=riga.scrivi)
    riga.chiudi()
    w = dati["finestra"]["barre"]
    _titolo(f"Esporta per il bot · {os.path.basename(cartella)}")
    _mostra(("", pd.DataFrame([{"numero": s["numero"], "lato": s["lato"], "magic": s["magic"],
                                "uscita": s["uscita"]["tipo"], "regola": s["regole"]} for s in dati["strategie"]])))
    _nota(f"Rischio {_f(100.0 * float(rischio), DECIMALI)}% del conto a trade ({modello_mm}"
          + ("" if riassunto is None or _rischio(rischio_pct) is not None else ", dalla cella 8") + "); leva "
          + ("la massima di ogni simbolo" if not leva else _f(leva)) + ". Finestra: "
          + ("storico intero, perché nessuna finestra provata è identica allo storico intero" if w is None else
             f"{_f(w, 0)} barre prima della barra nuova, identica allo storico intero su selezione e cassaforte")
          + f"; calcolo misurato su questo PC: {_f(dati['finestra']['secondi_per_simbolo'], 1)} secondi per simbolo a "
            "barra.")
    for nome, info in dati["ml"].items():
        _avviso(f"ML {nome}: {info['avviso']}. Addestrato su {_f(info['addestramento']['casi'], 0)} casi; i "
                f"{len(info['tenuti_fuori'])} casi tenuti fuori vanno dal {info['tenuti_fuori'][0]['data'][:16]} al "
                f"{info['tenuti_fuori'][-1]['data'][:16]} UTC.")
    _dettaglio("Le finestre provate", ("", pd.DataFrame(dati["finestra"]["prove"])))
    from bot.ciclo import avviso_non_salvati        # la regola della decisione 7, solo come avviso
    non_salvati = avviso_non_salvati()
    if non_salvati:
        _avviso(non_salvati)
    _nota(f"Cartella scritta: {cartella}. Copiala sulla VM e scrivi il suo percorso in bot\\avvia_bot.bat (guida in "
          "docs/103_GUIDA_VM_BOT.md).")
    return cartella
