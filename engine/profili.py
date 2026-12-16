"""
Il profilo di mercato (docs/95 §1, lavoro K1): un file che dice da dove vengono i dati, quanto costa un trade, a che ora
finisce la giornata e quanto si può tenere di leva. La fabbrica legge costi e specifiche solo da qui.

    profili_disponibili()                          # ["BINANCE_PERP", …, "PEPPERSTONE_RAZOR"] (mai i *_a_mano.json)
    p = leggi_profilo("BINANCE_PERP")              # profili/BINANCE_PERP.json, controllato
    simbolo_intero(p, "BTC")                       # «BINANCE_PERP_BTCUSDT»
    specifiche("BINANCE_PERP_BTCUSDT", p)          # pip, contratto, cifre, passo, lotti, leva, categoria, valuta
    imposta_mercato(p)                             # rollover e giornata del profilo, in ogni processo
    costi_profilo(p, symbol, df, funding)          # il dizionario dei costi dei motori, dal profilo
    copia_profilo(cartella_ricerca, p)             # la copia nella ricerca: se manca si scrive, se c'è si usa

- Un file per exchange (o broker) e mercato, in profili/<PROFILO>.json nella radice del repo (Colab lo trova dopo il
  clone). Ogni voce ha il valore, la fonte e la data; quello che il mercato non prevede vale 0 con la nota «non
  previsto». Il notebook legge solo il file finito: non lo scrive e non lo corregge.
- I quattro profili crypto si scrivono da qui (scrivi_profili_crypto, `python -m engine.profili`) con i valori delle
  tabelle di oggi: COMMISSIONI e SPREAD_PASSI in engine/exchange.py, SIMBOLI_EXCHANGE, LOTTI_EXCHANGE e LEVA_EXCHANGE
  in engine/simboli.py. Le tabelle restano: le usa il Lab, e sono la fonte del file. Lo script dei costi
  (compila_profilo.py, docs/95 §8, lavoro K2) riusa profilo_crypto per i crypto e scrive i profili MT5 da MT5 (tenuta
  «swap»).
- Il pip NON sta nel file: resta fisso in engine/simboli.py, unica fonte (regola del progetto); specifiche lo legge da lì.
- La ricerca si porta dietro il suo profilo (copia_profilo): la cella 1 lo copia nella cartella della classifica, la
  cella 3 in quella della ricerca, le celle dopo leggono la copia. Una regola sola, anche per le ricerche fatte prima
  di K1: se la copia manca si scrive dal profilo dato, se c'è si usa.
- Il pip di un simbolo MT5 (14/12, K3) si legge in engine/simboli.py con il nome corto: per PEPPERSTONE_RAZOR_EURUSD la
  riga EURUSD di SIMBOLI (docs/95 §1); un symbol crypto ha la sua riga con il nome intero (nome_tabella).
- Da dove vengono i dati (14/12, K3): `mercato.dati` del file; da_mt5 = i dati vengono da MetaTrader 5
  (engine/dati_mt5.py), se no da ccxt (engine/aggiorna_dati.py). Sui CFD i timeframe vanno da M1 a H1 (TIMEFRAME_MT5,
  docs/95 §14 voce 5).
- I costi per trade (docs/95 §4): commissione in % per lato, commissione per lotto (0 sul crypto), spread per barra (sul
  crypto un passo a ogni barra: spread_barre), tenuta con una colonna per lato (il funding: long = + importo, short =
  − importo; tenuta). Sul crypto i numeri sono quelli di prima, al bit.
- (15/12, K4) I costi dei CFD, con le stesse colonne: commissione per lotto per lato dal profilo (per categoria), in
  prezzo con il cambio in dollari al momento di ogni lato (in_dollari, commissione_barre); spread di ogni barra = il più
  alto fra la colonna spread del CSV MT5 e il pavimento spread_passi (spread_barre: il long paga quello della barra
  d'ingresso, lo short quello della barra d'uscita); swap nelle notti delle 17:00 di New York, il giorno triplo vale 3
  (tabella_swap, nella colonna della tenuta). Leva del money management per simbolo (leva_scelta).
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

PROGETTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARTELLA_PROFILI = os.path.join(PROGETTO, "profili")
COMANDO = "python -m engine.profili"           # riscrive i quattro profili crypto dalle tabelle
NON_PREVISTO = "non previsto"
CAMPI_VOCE = ("valore", "fonte", "data")
CAMPI_MERCATO = ("dati", "ora_barre", "giornata", "rollover", "volume_comprato", "tenuta", "solo_long", "lista_base",
                 "commissione_lotto_lato")
CAMPI_SIMBOLO = ("categoria", "valuta", "contratto", "cifre", "passo", "lotti", "leva", "commissione_pct_lato",
                 "spread_passi")
TENUTE = ("funding", "nessuna", "swap")      # swap: i CFD di MT5 (docs/95 §4, lavoro K2: il file del profilo)

# ------------------------------------------------------------------ le fonti dei valori crypto (dalle tabelle di oggi)
_FONTE_COMMISSIONI = {
    ("BINANCE", "SPOT"): "binance.com/en/fee/schedule, Regular User, taker (engine/exchange.py, COMMISSIONI)",
    ("BINANCE", "PERP"): "binance.com/en/support/articles/360033544231, agg. 1/5/2026, Regular User, taker "
                         "(engine/exchange.py, COMMISSIONI)",
    ("BYBIT", "SPOT"): "bybit.com/en/help-center/article/Trading-Fee-Structure, agg. 2/9/2026, VIP 0, taker "
                       "(engine/exchange.py, COMMISSIONI)",
    ("BYBIT", "PERP"): "bybit.com/en/help-center/article/Trading-Fee-Structure, agg. 2/9/2026, VIP 0, taker "
                       "(engine/exchange.py, COMMISSIONI)",
}
_DATA_TABELLE = "19/10/2026"          # commissioni verificate, mercati letti con ccxt (load_markets), leva decisa
_DATA_ADA = "20/11/2026"              # BINANCE_PERP_ADAUSDT letto con load_markets (docs/82 §14)
_FONTE_LEVA = ("Consob, delibera n. 20976 del 2019, allegato I (crypto: margine 50%, leva 2); ESMA, dichiarazione del "
               "24/2/2026 sui perpetual; spot 1: si compra con i soldi del conto (engine/simboli.py, LEVA_EXCHANGE)")


def _voce(valore, fonte: str, data: str, nota: str | None = None) -> dict:
    v = {"valore": valore, "fonte": fonte, "data": data}
    if nota:
        v["nota"] = nota
    return v


def _data_iso(data: str) -> str:
    g, m, a = data.split("/")
    return f"{a}-{m}-{g}"


def nomi_crypto() -> list[str]:
    """I profili crypto: EXCHANGE_MERCATO dei symbol di SIMBOLI_EXCHANGE, nell'ordine della tabella."""
    from engine.simboli import SIMBOLI_EXCHANGE
    return sorted(dict.fromkeys(s.rsplit("_", 1)[0] for s in SIMBOLI_EXCHANGE))


def profilo_crypto(nome: str) -> dict:
    """
    Il profilo crypto `nome` (es. «BINANCE_PERP») dalle tabelle di oggi: COMMISSIONI e SPREAD_PASSI
    (engine/exchange.py), SIMBOLI_EXCHANGE, LOTTI_EXCHANGE, LEVA_EXCHANGE (engine/simboli.py), con fonte e data per
    ogni voce.
    """
    from engine.exchange import CCXT_ID, COMMISSIONI, SPREAD_PASSI
    from engine.fabbrica.config import MONETE_STANDARD
    from engine.simboli import LEVA_EXCHANGE, LOTTI_EXCHANGE, SIMBOLI_EXCHANGE
    exchange, mercato = nome.split("_", 1)
    simboli = [s for s in SIMBOLI_EXCHANGE if s.rsplit("_", 1)[0] == nome]
    if not simboli or (exchange, mercato) not in COMMISSIONI:
        raise KeyError(f"{nome!r} non è un profilo crypto: usa uno di {nomi_crypto()}")
    perp = mercato == "PERP"
    tabelle = "engine/simboli.py"
    corti = {s: s.rsplit("_", 1)[1].removesuffix(SIMBOLI_EXCHANGE[s][3]) for s in simboli}
    base = [c for c in MONETE_STANDARD if c in corti.values()]
    out_simboli = {}
    for s in simboli:
        classe, _, contratto, valuta, cifre = SIMBOLI_EXCHANGE[s]
        minimo, passo_lotti, massimo = LOTTI_EXCHANGE[s]
        data = _DATA_ADA if s == "BINANCE_PERP_ADAUSDT" else _DATA_TABELLE
        mercati = f"ccxt load_markets, {CCXT_ID[(exchange, mercato)]} ({tabelle}"
        out_simboli[s] = {
            "corto": corti[s],
            "categoria": _voce(classe, f"{tabelle}, SIMBOLI_EXCHANGE", data),
            "valuta": _voce(valuta, f"{mercati}, SIMBOLI_EXCHANGE)", data),
            "contratto": _voce(float(contratto), f"{mercati}, SIMBOLI_EXCHANGE): 1 lotto = 1 moneta", data),
            "cifre": _voce(int(cifre), f"{mercati}, SIMBOLI_EXCHANGE): decimali del passo di prezzo", data),
            "passo": _voce(10.0 ** -int(cifre), f"{mercati}, SIMBOLI_EXCHANGE): 10^-cifre", data),
            "lotti": _voce({"minimo": float(minimo), "passo": float(passo_lotti), "massimo": float(massimo)},
                           f"{mercati}, LOTTI_EXCHANGE): ordine a mercato", data),
            "leva": _voce(int(LEVA_EXCHANGE[s]), _FONTE_LEVA, _DATA_TABELLE),
            "commissione_pct_lato": _voce(float(COMMISSIONI[(exchange, mercato)]["taker"]),
                                          _FONTE_COMMISSIONI[(exchange, mercato)], _DATA_TABELLE,
                                          "frazione del controvalore per lato (0.0005 = 0,05%): taker, livello base"),
            "spread_passi": _voce(int(SPREAD_PASSI), "engine/exchange.py, SPREAD_PASSI: il libro è quasi sempre largo "
                                                     "un passo", _DATA_TABELLE, "lo spread è un passo a ogni barra"),
        }
    mercato_ = {
        "dati": _voce(f"ccxt, exchange {CCXT_ID[(exchange, mercato)]}", "engine/exchange.py, CCXT_ID; "
                      "scarica_dati_crypto.py", _DATA_TABELLE),
        "ora_barre": _voce("UTC", "engine/exchange.py: le candele dell'exchange hanno già l'ora UTC", _DATA_TABELLE),
        "giornata": _voce("utc", "engine/livelli.py, GIORNATA_UTC: la giornata finisce alle 00:00 UTC", _DATA_TABELLE),
        "rollover": _voce(None, "engine/quarantena.py, imposta_rollover(None)", _DATA_TABELLE,
                          "nessuno: mercato 24/7, prezzi degli scambi"),
        "volume_comprato": _voce(exchange == "BINANCE", "engine/exchange.py, ha_volume_comprato (docs/87 §2): "
                                 + ("la candela di Binance ha il volume comprato a mercato" if exchange == "BINANCE"
                                    else "Bybit non lo dà"), "05/12/2026"),
        "tenuta": _voce("funding" if perp else "nessuna", "engine/exchange.py, ha_funding (docs/63 §5)" if perp else
                        "spot: si compra la moneta, niente funding", "21/10/2026" if perp else _DATA_TABELLE),
        "solo_long": _voce(not perp, "engine/exchange.py, solo_long: sullo spot lo short non esiste", _DATA_TABELLE),
        "lista_base": _voce(base, "engine/fabbrica/config.py, MONETE_STANDARD (docs/82 §14.1), le monete del profilo",
                            _DATA_ADA),
        "commissione_lotto_lato": _voce(0.0, _FONTE_COMMISSIONI[(exchange, mercato)], _DATA_TABELLE, NON_PREVISTO),
    }
    profilo = {"profilo": nome, "data": "", "mercato": mercato_, "simboli": out_simboli}
    profilo["data"] = data_profilo(profilo)
    return profilo


def _date(voci) -> list[str]:
    return [v["data"] for v in voci if isinstance(v, dict) and "data" in v]


def data_profilo(profilo: dict) -> str:
    """La data più recente fra le voci del profilo (gg/mm/aaaa)."""
    date = _date(profilo["mercato"].values()) + [d for s in profilo["simboli"].values() for d in _date(s.values())]
    return max(date, key=_data_iso)


def data_simbolo(profilo: dict, symbol: str) -> str:
    """La data più recente fra le voci di un simbolo."""
    return max(_date(_riga(profilo, symbol).values()), key=_data_iso)


def scrivi_profilo(profilo: dict, percorso) -> None:
    """Il file finito: prima nome.tmp, poi lo rinomina (un'interruzione a metà non lascia un file mezzo scritto)."""
    controlla_profilo(profilo)
    os.makedirs(os.path.dirname(os.path.abspath(percorso)), exist_ok=True)
    with open(str(percorso) + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(profilo, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    os.replace(str(percorso) + ".tmp", percorso)


def scrivi_profili_crypto(cartella=CARTELLA_PROFILI) -> list[str]:
    """I quattro profili crypto dalle tabelle di oggi, in `cartella` (di base profili/ del repo). Ritorna i percorsi."""
    fatti = []
    for nome in nomi_crypto():
        percorso = os.path.join(str(cartella), f"{nome}.json")
        scrivi_profilo(profilo_crypto(nome), percorso)
        fatti.append(percorso)
    return fatti


# ------------------------------------------------------------------ leggere e controllare
def _errore(testo: str):
    raise ValueError(f"profilo: {testo} (il file si riscrive con «{COMANDO}»)")


def controlla_profilo(profilo: dict) -> dict:
    """Tutti i campi presenti, ogni voce con valore, fonte e data; si ferma con il campo che manca."""
    if not isinstance(profilo, dict):
        _errore("il file non è un dizionario")
    for k in ("profilo", "data", "mercato", "simboli"):
        if k not in profilo:
            _errore(f"manca il campo «{k}»")

    def voce(v, dove):
        if not isinstance(v, dict) or any(c not in v for c in CAMPI_VOCE):
            _errore(f"«{dove}» deve avere {', '.join(CAMPI_VOCE)}")
    for k in CAMPI_MERCATO:
        if k not in profilo["mercato"]:
            _errore(f"manca «mercato.{k}» in {profilo['profilo']}")
        voce(profilo["mercato"][k], f"mercato.{k}")
    if profilo["mercato"]["tenuta"]["valore"] not in TENUTE:
        _errore(f"tenuta {profilo['mercato']['tenuta']['valore']!r}: usa una di {TENUTE}")
    if not isinstance(profilo["simboli"], dict) or not profilo["simboli"]:
        _errore(f"{profilo['profilo']} non ha simboli")
    for s, riga in profilo["simboli"].items():
        if "corto" not in riga:
            _errore(f"manca «simboli.{s}.corto»")
        for k in CAMPI_SIMBOLO:
            if k not in riga:
                _errore(f"manca «simboli.{s}.{k}» in {profilo['profilo']}")
            voce(riga[k], f"simboli.{s}.{k}")
    return profilo


def percorso_profilo(nome: str, cartella=None) -> str:
    return os.path.join(str(cartella or CARTELLA_PROFILI), f"{nome}.json")


A_MANO = "_a_mano.json"      # i valori a mano dello script dei costi (compila_profilo.py): non sono un profilo


def profili_disponibili(cartella=None) -> list[str]:
    """I nomi dei file finiti in profili/ (senza .json), in ordine; mai i file dei valori a mano (*_a_mano.json)."""
    c = str(cartella or CARTELLA_PROFILI)
    return sorted(n[:-5] for n in os.listdir(c) if n.endswith(".json") and not n.endswith(A_MANO)) \
        if os.path.isdir(c) else []


def leggi_profilo(nome: str, cartella=None) -> dict:
    """Il file del profilo `nome` (in profili/, o in `cartella`: la copia di una ricerca), controllato."""
    percorso = percorso_profilo(str(nome).upper(), cartella)
    if not os.path.exists(percorso):
        raise FileNotFoundError(f"profilo {nome!r}: non trovo {percorso}. Profili disponibili: "
                                f"{', '.join(profili_disponibili()) or 'nessuno'}.")
    with open(percorso, encoding="utf-8") as f:
        return controlla_profilo(json.load(f))


def nome_profilo(monete) -> str:
    """Il profilo dal nome intero del simbolo (o della prima moneta di una lista): «BINANCE_PERP_BTCUSDT» → «BINANCE_PERP»."""
    primo = monete if isinstance(monete, str) else list(monete)[0]
    return str(primo).rsplit("_", 1)[0]


def _riga(profilo: dict, symbol: str) -> dict:
    riga = profilo["simboli"].get(str(symbol).upper())
    if riga is None:
        raise KeyError(f"{symbol} non è nel profilo {profilo['profilo']}: simboli del profilo "
                       f"{', '.join(r['corto'] for r in profilo['simboli'].values())}.")
    return riga


def simbolo_intero(profilo: dict, corto: str) -> str:
    """«BTC» (o «BTCUSDT») → «BINANCE_PERP_BTCUSDT»: il nome intero è PROFILO_NOME. Si ferma se non è nel profilo."""
    c = str(corto).strip().upper()
    for s, riga in profilo["simboli"].items():
        if c in (riga["corto"], s.rsplit("_", 1)[1], s):
            return s
    raise ValueError(f"{c}: non è nel profilo {profilo['profilo']} (simboli: "
                     f"{', '.join(r['corto'] for r in profilo['simboli'].values())}).")


def simboli_da_testo(profilo: dict, testo: str) -> list[str]:
    """«BTC, ETH, XRP» → i nomi interi, nell'ordine scritto; vuoto = la lista di base del profilo."""
    import re
    nomi = [p for p in re.split(r"[,\s;]+", str(testo or "").upper()) if p] or list(
        profilo["mercato"]["lista_base"]["valore"])
    simboli = [simbolo_intero(profilo, n) for n in nomi]
    if len(set(simboli)) != len(simboli):
        raise ValueError(f"simboli {testo!r}: un simbolo è scritto due volte.")
    return simboli


def nome_tabella(symbol: str, profilo: dict) -> str:
    """
    (14/12, K3) Il nome con cui il simbolo sta in engine/simboli.py (unica fonte del pip): il nome intero se c'è
    (i crypto, «BINANCE_PERP_BTCUSDT»), se no il nome corto del profilo (i CFD: PEPPERSTONE_RAZOR_EURUSD → «EURUSD»,
    docs/95 §1). Un simbolo che non c'è in nessuno dei due si ferma in pip_symbol, con la riga da aggiungere.
    """
    from engine.simboli import in_tabella
    return symbol if in_tabella(symbol) else _riga(profilo, symbol)["corto"]


def specifiche(symbol: str, profilo: dict) -> dict:
    """Pip (engine/simboli.pip_symbol, unica fonte, con nome_tabella), contratto, cifre, passo, lotti, leva, categoria,
    valuta di profitto e simbolo del cambio in dollari (None: il conto è in USDT)."""
    from engine.simboli import pip_symbol
    r = _riga(profilo, symbol)
    return {"pip": float(pip_symbol(nome_tabella(symbol, profilo))), "contratto": float(r["contratto"]["valore"]),
            "cifre": int(r["cifre"]["valore"]), "passo": float(r["passo"]["valore"]),
            "lotti": dict(r["lotti"]["valore"]), "leva": r["leva"]["valore"], "categoria": r["categoria"]["valore"],
            "valuta": r["valuta"]["valore"], "simbolo_cambio": None}


def solo_long(profilo: dict) -> bool:
    return bool(profilo["mercato"]["solo_long"]["valore"])


def ha_tenuta(profilo: dict) -> bool:
    """True se il profilo paga una tenuta (funding sui perpetual)."""
    return profilo["mercato"]["tenuta"]["valore"] != "nessuna"


# (14/12, docs/95 §3 e §14 voce 5, K3) Sui CFD da M1 a H1: le barre H4 e D1 di MT5 partono alle 17:00 di New York e in
# UTC cambiano ora due volte l'anno, la fabbrica conta le barre in UTC a passo fisso.
TIMEFRAME_MT5 = ("M1", "M5", "M15", "M30", "H1")
MOTIVO_TIMEFRAME_MT5 = ("sui CFD la fabbrica lavora da M1 a H1: le barre H4 e D1 del broker partono alle 17:00 di New "
                        "York, e in ora UTC cambiano ora due volte l'anno (l'ora legale)")


def da_mt5(profilo: dict) -> bool:
    """True se i dati del profilo vengono da MetaTrader 5 (il campo mercato.dati: «MT5, server …»)."""
    return str(profilo["mercato"]["dati"]["valore"]).upper().startswith("MT5")


def simbolo_mt5(profilo: dict, symbol: str) -> str:
    """Il nome del simbolo nel terminale MT5: il nome corto del profilo (PEPPERSTONE_RAZOR_EURUSD → «EURUSD»)."""
    return _riga(profilo, symbol)["corto"]


def simboli_cambio(profilo: dict, simboli) -> list[str]:
    """
    (docs/95 §2 e §4) I simboli che servono per il cambio in dollari dei simboli della lista e non sono già nella lista
    (GER40 → EURUSD), con il nome intero: la cella 1 li scarica, non entrano nella ricerca. Vuoto sul crypto.
    """
    out = []
    for s in simboli:
        cambio = (_riga(profilo, s).get("cambio_dollari") or {}).get("valore")
        if cambio:
            intero = simbolo_intero(profilo, cambio["simbolo"])
            if intero not in simboli and intero not in out:
                out.append(intero)
    return out


def motivo_senza_flusso(profilo: dict) -> str | None:
    """
    (docs/95 §5, K3) Perché i 10 filtri di flusso escono: None se il profilo ha il volume comprato a mercato (Binance);
    se no «Bybit non dà il volume comprato a mercato» (il testo di prima, blocchi.MOTIVO_SENZA_FLUSSO) o «il broker MT5
    non dà il volume comprato a mercato».
    """
    if profilo["mercato"]["volume_comprato"]["valore"]:
        return None
    chi = "il broker MT5" if da_mt5(profilo) else str(profilo["profilo"]).split("_")[0].capitalize()
    return f"{chi} non dà il volume comprato a mercato"


def imposta_mercato(profilo: dict) -> None:
    """Rollover e giornata del profilo: impostazioni globali del motore, che ogni processo rifà da sé."""
    from engine.livelli import imposta_giornata
    from engine.quarantena import imposta_rollover
    imposta_rollover(profilo["mercato"]["rollover"]["valore"])
    imposta_giornata(profilo["mercato"]["giornata"]["valore"])


# ------------------------------------------------------------------ i costi (docs/95 §4: crypto K1, CFD K4)
# (15/12, K4) Le quattro voci di ogni trade, per ogni profilo, con le stesse colonne: commissione in % per lato
# (commission), commissione per lotto per lato (commissione_lotto_pips: 0 sul crypto) e spread di ogni barra
# (spread_barre) in CostoExtraPips, tenuta per lato in FundingPips (il funding dei perpetual, lo swap dei CFD). Sul
# crypto si somma 0,0 e lo spread è un passo a ogni barra: i numeri restano quelli di prima, al bit.
# Un valore che manca nel profilo non diventa 0: si ferma con il motivo (_manca).
GIORNI_SETTIMANA = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
ORA_NOTTE = 17                       # la notte dei CFD: le 17:00 di New York, dal lunedì al venerdì (docs/95 §4)
FUSO_NOTTE = "America/New_York"
MODI_SWAP = ("punti", "interesse")   # gli altri modi si fermano (docs/95 §4)


def _manca(profilo: dict, dove: str, perche: str = "") -> ValueError:
    return ValueError(f"profilo {profilo['profilo']}: manca il valore di «{dove}»{perche}: un costo mancante non vale "
                      "0. Rilancia lo script dei costi (python compila_profilo.py " + str(profilo["profilo"]) + ").")


def _numero(valore) -> bool:
    return isinstance(valore, (int, float)) and not isinstance(valore, bool) and np.isfinite(valore)


def commissione_lotto_lato(profilo: dict, symbol: str) -> float:
    """La commissione per lotto per lato del simbolo, in dollari (valuta del conto): il campo mercato.
    commissione_lotto_lato del profilo, un numero (0 sul crypto) o un valore per categoria (i CFD)."""
    v = profilo["mercato"]["commissione_lotto_lato"]["valore"]
    dove = "mercato.commissione_lotto_lato"
    if isinstance(v, dict):
        categoria = _riga(profilo, symbol)["categoria"]["valore"]
        if categoria not in v:
            raise _manca(profilo, f"{dove}.{categoria}", f" (categoria di {_riga(profilo, symbol)['corto']})")
        v, dove = v[categoria], f"{dove}.{categoria}"
    if not _numero(v):
        raise _manca(profilo, dove)
    return float(v)


def in_dollari(valuta: str, profilo: dict, cartella, timeframe: str) -> pd.Series | None:
    """
    (docs/95 §4) I dollari per 1 unità della `valuta`, barra per barra: il Close del simbolo del cambio scritto nel
    profilo (campo cambio_dollari di un simbolo con quella valuta: EURUSD per l'euro, USDJPY al contrario per lo yen),
    dal CSV che la cella 1 scrive (dati/<PROFILO>_<SIMBOLO>_<TF>.csv, ora UTC). Indice = l'inizio della barra, come i
    dati: il valore di una barra è la sua chiusura. None per USD e USDT (il conto è in dollari). Si ferma se il profilo
    non dice il cambio della valuta o se il CSV manca.
    """
    from engine.exchange import leggi_csv
    from engine.simboli import VALUTE_IN_DOLLARI
    if valuta in VALUTE_IN_DOLLARI:
        return None
    cambio = next((r["cambio_dollari"]["valore"] for r in profilo["simboli"].values()
                   if r["valuta"]["valore"] == valuta and (r.get("cambio_dollari") or {}).get("valore")), None)
    if cambio is None:
        raise _manca(profilo, f"cambio_dollari per {valuta}", " (il simbolo del cambio in dollari)")
    intero = simbolo_intero(profilo, cambio["simbolo"])
    percorso = os.path.join(str(cartella), f"{intero}_{timeframe}.csv")
    if not os.path.exists(percorso):
        raise ValueError(f"Non trovo {percorso}: serve per il cambio di {valuta} in dollari (la cella 1 lo scarica "
                         "con i simboli della lista).")
    close = leggi_csv(percorso)["Close"]
    return (1.0 / close if cambio["inverso"] else close).rename(f"dollari per 1 {valuta}")


def _al_bar(serie: pd.Series, indice) -> np.ndarray:
    """I valori di `serie` (indice = inizio della barra) all'ultima barra che inizia entro ogni istante di `indice`."""
    pos = pd.DatetimeIndex(serie.index).searchsorted(pd.DatetimeIndex(indice), side="right") - 1
    v = np.where(pos >= 0, serie.to_numpy(dtype=float)[np.maximum(pos, 0)], np.nan)
    return v


def costi_profilo(profilo: dict, symbol: str, df: pd.DataFrame, funding: pd.DataFrame | None = None,
                  cartella=None, timeframe: str | None = None) -> dict:
    """
    Il dizionario dei costi per i motori: prima le voci di vetrina.costi_storico (al bit, sul crypto): spread 0 (fuori
    dal prezzo di fill), spread_passo_pips (il pavimento dello spread del profilo, spread_passi × passo, in pips),
    commission (in % per lato), pip_size, cash, spread_rollover_pips None e, se il profilo ha il funding e `funding`
    c'è, funding. Poi (15/12, K4, docs/95 §4), solo dove il profilo li prevede (come il funding: sul crypto il
    dizionario resta quello di prima, che i motori del Lab ricevono con **costi): commissione_lotto_pips, la commissione
    per lotto per lato in pips, un numero o, con la valuta di profitto non in dollari, una serie barra per barra
    (commissione ÷ contratto ÷ dollari per 1 unità, profili.in_dollari); senza la voce vale 0 (il profilo dice 0). Sui dati MT5 (cartella e timeframe servono): spread_serie, lo spread di
    ogni barra in pips (il più alto fra la colonna spread del CSV e il pavimento), e swap (i campi swap del simbolo).
    Le serie vanno dall'inizio del CSV all'ultima barra di `df`: niente barre dopo il pezzo (la cassaforte resta
    sigillata). Si ferma se CASH è meno di 10 volte il prezzo massimo, o se un valore manca nel profilo.
    """
    from engine.vetrina import CASH
    s = specifiche(symbol, profilo)
    r = _riga(profilo, symbol)
    prezzo_max = float(df["High"].max())
    if CASH < 10 * prezzo_max:
        raise ValueError(f"CASH = {CASH:,} e' meno di 10 volte il prezzo massimo di {symbol} "
                         f"({prezzo_max:,.2f}): alza CASH in engine/vetrina.py.")
    if not _numero(r["spread_passi"]["valore"]):
        raise _manca(profilo, f"simboli.{symbol}.spread_passi")
    spread_prezzo = r["spread_passi"]["valore"] * s["passo"]
    costi = {"spread": 0.0, "spread_passo_pips": spread_prezzo / s["pip"],
             "commission": float(r["commissione_pct_lato"]["valore"]), "pip_size": s["pip"], "cash": CASH,
             "spread_rollover_pips": None}
    if funding is not None and ha_tenuta(profilo):
        costi["funding"] = funding
    lotto = commissione_lotto_lato(profilo, symbol)
    mt5 = da_mt5(profilo)
    if mt5 and (cartella is None or timeframe is None):
        raise ValueError(f"{symbol}: i costi dei CFD leggono spread e cambio dai CSV: servono cartella e timeframe.")
    fine = pd.DatetimeIndex(df.index)[-1]
    dollari = in_dollari(s["valuta"], profilo, cartella, timeframe) if lotto else None
    if not lotto:
        pass                                 # come il funding: la voce c'è solo se il profilo la prevede (0 sul crypto)
    elif dollari is None:
        costi["commissione_lotto_pips"] = lotto / s["contratto"] / s["pip"]
    else:
        dollari = dollari.loc[:fine]
        costi["commissione_lotto_pips"] = (lotto / s["contratto"] / dollari / s["pip"]).rename("commissione_lotto_pips")
    if mt5:
        from engine.dati_mt5 import leggi_spread
        colonna = leggi_spread(os.path.join(str(cartella), f"{symbol}_{timeframe}.csv")).loc[:fine]
        if colonna.isna().any():
            raise ValueError(f"{symbol}: la colonna spread del CSV è vuota in {int(colonna.isna().sum())} barre.")
        costi["spread_serie"] = (np.maximum(colonna, float(r["spread_passi"]["valore"])) * s["passo"]
                                 / s["pip"]).rename("spread_pips")
    if profilo["mercato"]["tenuta"]["valore"] == "swap":
        sw = (r.get("swap") or {}).get("valore")
        if not isinstance(sw, dict):
            raise _manca(profilo, f"simboli.{symbol}.swap")
        controlla_swap(profilo, symbol, sw)
        costi["swap"] = sw
    return costi


def _per_barra(df: pd.DataFrame, valore, nome: str) -> np.ndarray:
    """Un costo su ogni barra di `df`: un numero vale per tutte; una serie (indice = inizio della barra) si legge
    barra per barra e una barra che non c'è si ferma (mai 0 da solo)."""
    if not isinstance(valore, pd.Series):
        return np.full(len(df), float(valore))
    v = valore.reindex(pd.DatetimeIndex(df.index))
    if v.isna().any():
        prima = v.index[np.flatnonzero(v.isna().to_numpy())[0]]
        raise ValueError(f"{nome}: manca il valore di {int(v.isna().sum())} barre (la prima {prima:%d/%m/%Y %H:%M} "
                         "UTC): i CSV del simbolo e del cambio non coprono le stesse barre. Rilancia la cella 1.")
    return v.to_numpy(dtype=float)


def spread_barre(df: pd.DataFrame, costi: dict) -> np.ndarray:
    """Lo spread di ogni barra di `df`, in pips: sul crypto un passo a ogni barra (costi["spread_passo_pips"]); sui
    CFD il più alto fra la colonna spread dei dati e il pavimento del profilo (costi["spread_serie"])."""
    serie = costi.get("spread_serie")
    return _per_barra(df, serie if serie is not None else costi["spread_passo_pips"], "lo spread")


def commissione_barre(df: pd.DataFrame, costi: dict) -> np.ndarray:
    """La commissione per lotto per lato di ogni barra di `df`, in pips (0 sul crypto): un trade paga quella della
    barra d'ingresso più quella della barra d'uscita (il cambio al momento di ogni lato)."""
    v = costi.get("commissione_lotto_pips", 0.0)
    if isinstance(v, pd.Series):
        v = pd.Series(_al_bar(v, df.index), index=pd.DatetimeIndex(df.index))
    return _per_barra(df, v, "la commissione per lotto (il cambio in dollari)")


def controlla_swap(profilo: dict, symbol: str, sw: dict) -> None:
    """I campi swap di un simbolo: modo «punti» o «interesse», long e short numeri, triplo un giorno della settimana.
    Un modo diverso si ferma («modo dello swap non previsto»)."""
    if sw.get("modo") not in MODI_SWAP:
        raise ValueError(f"profilo {profilo['profilo']}, {symbol}: modo dello swap non previsto ({sw.get('modo')!r}; "
                         f"la fabbrica conta {', '.join(MODI_SWAP)}).")
    for k in ("long", "short"):
        if not _numero(sw.get(k)):
            raise _manca(profilo, f"simboli.{symbol}.swap.{k}")
    if sw.get("triplo") not in GIORNI_SETTIMANA[:5]:
        raise _manca(profilo, f"simboli.{symbol}.swap.triplo", " (il giorno che vale tre notti)")
    if sw["modo"] == "punti":                 # (16/12/2026, incarico 100) lo swap in punti scala con il prezzo
        rif = sw.get("prezzo_riferimento")
        if not (_numero(rif) and float(rif) > 0):
            raise ValueError(f"profilo {profilo['profilo']}, {symbol}: manca il prezzo di riferimento dello swap "
                             f"(simboli.{symbol}.swap.prezzo_riferimento, un numero sopra zero): rilancia lo script "
                             f"dei costi, python compila_profilo.py {profilo['profilo']} (una classifica o una ricerca fatta "
                             f"prima del 16/12/2026 ha la copia del profilo senza: rifai la cella 1).")


def notti(df: pd.DataFrame) -> pd.DatetimeIndex:
    """(docs/95 §4) Le notti dei CFD che toccano le barre di `df`: ogni 17:00 di New York dal lunedì al venerdì, in ora
    UTC (nello stesso fuso dell'indice di `df`), dalla prima barra all'ultima."""
    from engine.exchange import _istanti
    from engine.quarantena import passo_barre
    idx = pd.DatetimeIndex(df.index)
    utc = _istanti(idx, pd.DatetimeIndex([], tz="UTC"))
    da = (utc[0].tz_convert(FUSO_NOTTE) - pd.Timedelta(days=1)).normalize().tz_localize(None)
    a = (utc[-1].tz_convert(FUSO_NOTTE) + pd.Timedelta(days=1)).normalize().tz_localize(None)
    giorni = pd.date_range(da, a, freq="D")
    giorni = giorni[giorni.dayofweek < 5]
    S = (giorni + pd.Timedelta(hours=ORA_NOTTE)).tz_localize(FUSO_NOTTE).tz_convert("UTC")
    fine = utc[-1] + (passo_barre(utc) if len(utc) > 1 else pd.Timedelta(0))
    S = S[(S > utc[0]) & (S <= fine)]
    return _istanti(S, idx)


def tabella_swap(df: pd.DataFrame, swap: dict) -> pd.DataFrame:
    """
    (docs/95 §4) La tabella dello swap sulle barre di `df`, come la tabella del funding (exchange.tenuta_funding):
    indice = le notti (notti(df)), colonne «long» e «short» in prezzo per una unità di contratto, + = pagato. Il prezzo
    della notte è l'apertura della prima barra che inizia nella notte o dopo (come il funding). Modo «punti» (16/12/2026,
    incarico 100): lo swap di oggi come frazione del prezzo del giorno in cui lo script l'ha letto, cioè prezzo della
    notte × (valore ÷ prezzo_riferimento); modo «interesse»: prezzo della notte × valore ÷ 360. La notte del giorno
    `triplo` vale 3. Un trade paga le notti con ingresso < notte ≤ uscita (la regola del funding).
    """
    if swap.get("modo") not in MODI_SWAP:
        raise ValueError(f"modo dello swap non previsto ({swap.get('modo')!r}; la fabbrica conta "
                         f"{', '.join(MODI_SWAP)}).")
    idx = pd.DatetimeIndex(df.index)
    S = notti(df)
    volte = np.where(S.tz_convert(FUSO_NOTTE).dayofweek == GIORNI_SETTIMANA.index(swap["triplo"]), 3.0, 1.0) \
        if len(S) else np.zeros(0)
    pos = idx.searchsorted(S, side="left")
    dentro = pos < len(idx)
    prezzo = np.zeros(len(S))
    prezzo[dentro] = df["Open"].to_numpy(dtype=float)[pos[dentro]]
    if swap["modo"] == "punti":
        rif = float(swap["prezzo_riferimento"])
        long_ = prezzo * (float(swap["long"]) / rif) * volte
        short_ = prezzo * (float(swap["short"]) / rif) * volte
    else:
        long_ = prezzo * float(swap["long"]) / 360.0 * volte
        short_ = prezzo * float(swap["short"]) / 360.0 * volte
    return pd.DataFrame({"long": long_, "short": short_}, index=S)


def tenuta(df: pd.DataFrame, costi: dict) -> pd.DataFrame | None:
    """La tabella della tenuta sulle barre di `df`, una colonna per lato: il funding (exchange.tenuta_funding) o lo
    swap dei CFD (tabella_swap); None senza (lo spot)."""
    from engine.exchange import tenuta_funding
    f = costi.get("funding")
    if f is not None:
        return tenuta_funding(df, f)
    sw = costi.get("swap")
    return None if sw is None else tabella_swap(df, sw)


def costo_tipico_pct(profilo: dict, symbol: str, prezzo: float, dollari: float | None = None) -> float:
    """Il costo tipico di andata e ritorno in % al prezzo dato: commissione in % sui due lati, il pavimento dello spread
    (spread_passi × passo: sul crypto un passo) e (15/12, K4) la commissione per lotto sui due lati, con `dollari` =
    i dollari per 1 unità della valuta di profitto (None = in dollari)."""
    s = specifiche(symbol, profilo)
    r = _riga(profilo, symbol)
    lotto = commissione_lotto_lato(profilo, symbol) / s["contratto"] / (1.0 if dollari is None else float(dollari))
    return (2.0 * float(r["commissione_pct_lato"]["valore"])
            + r["spread_passi"]["valore"] * s["passo"] / float(prezzo) + 2.0 * lotto / float(prezzo)) * 100.0


def leva_scelta(profilo: dict, simboli, leva: float | None = None) -> dict:
    """
    (docs/95 §7) La leva di ogni simbolo per il money management, {symbol: leva}: None (o 0) = la massima retail della
    sua categoria, dal profilo; un numero = quel numero per tutti, fra 1 e la massima di ogni simbolo (oltre si ferma,
    come engine/simboli.leva_scelta).
    """
    out = {}
    for m in simboli:
        massima = specifiche(m, profilo)["leva"]
        if not _numero(massima):
            raise _manca(profilo, f"simboli.{m}.leva")
        if leva is None or float(leva) == 0:
            out[m] = massima
            continue
        if not (1.0 <= float(leva) <= massima):
            raise ValueError(f"Leva {float(leva):g} non ammessa su {_riga(profilo, m)['corto']}: deve stare fra 1 e "
                             f"{massima}, la massima concessa in Italia a un cliente al dettaglio (profilo "
                             f"{profilo['profilo']}).")
        out[m] = float(leva)
    return out


# ------------------------------------------------------------------ la copia nella ricerca
def copia_profilo(cartella, profilo: dict) -> dict:
    """
    La copia del profilo nella cartella di una ricerca (o della classifica): se manca si scrive con `profilo`, se c'è
    si usa (anche per le ricerche fatte prima di K1, docs/95 §14). Ritorna il profilo da usare.
    """
    nome = profilo["profilo"]
    percorso = percorso_profilo(nome, cartella)
    if os.path.exists(percorso):
        return leggi_profilo(nome, cartella)
    scrivi_profilo(profilo, percorso)
    return leggi_profilo(nome, cartella)


def profilo_ricerca(cartella, monete) -> dict:
    """La copia del profilo della ricerca in `cartella` (copia_profilo con il profilo di oggi se manca)."""
    nome = nome_profilo(monete)
    return copia_profilo(cartella, leggi_profilo(nome))


if __name__ == "__main__":
    for p in scrivi_profili_crypto():
        print("PROFILO SCRITTO:", os.path.relpath(p, PROGETTO))
