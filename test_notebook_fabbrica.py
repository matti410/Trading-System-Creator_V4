"""
Suite di collaudo del notebook della fabbrica, Fabbrica_Strategie_Crypto.ipynb (docs/82 §7, lavoro L5b; C2, §11.8).

Si lancia da terminale, dalla cartella del progetto:

    python test_notebook_fabbrica.py

Prima controlla il file (celle, testi, chiamate); poi esegue il notebook intero con nbclient, due volte di fila, su
una cartella di dati SINTETICI e una config ridotta. Le impostano i collaudi su una copia del notebook, cambiando i
valori dei campi e la cartella dei dati, e riducendo la config della cella 1 con poche righe nell'Avvio della copia:
il notebook vero non ha campi in più e non viene modificato. Servono
nbclient e un kernel di Jupyter (ipykernel). Stampa una riga per collaudo e alla fine «RISULTATO: n/n test superati».

    python test_notebook_fabbrica.py --copia [cartella]

non fa collaudi: prepara in `cartella` (predefinita: collaudo_fabbrica nella cartella temporanea) i dati sintetici e
la copia di collaudo del notebook, da aprire in VS Code e lanciare cella per cella.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
import tempfile
import time
import warnings

import pandas as pd

from engine.fabbrica import registro, sintetici
from engine.fabbrica.cassaforte import ESITO, INGRESSO
from engine.fabbrica.config import cartella_asset
from engine.fabbrica.schede import FRASE_FINALE
from engine.profili import leggi_profilo, profili_disponibili

warnings.simplefilter("ignore")

QUI = os.path.dirname(os.path.abspath(__file__))
NOTEBOOK = os.path.join(QUI, "Fabbrica_Strategie_Crypto.ipynb")
SPOT = "BYBIT_SPOT_ETHUSDT"
CONFINI = {"inizio": "2024-01-01 00:00", "ricerca_ore": 3000, "selezione_ore": 2000, "cassaforte_ore": 500}
# docs/82 §12: con i valori standard ADX 14 sopra 25 è vero quasi sempre sul mercato sintetico ed esce come degenere;
# TREND_CONTEXT dà il secondo filtro al turno 2; X3 scritta a mano (come test_vetrina_fabbrica.py)
BLOCCHI = ("DONCHIAN", "RSI_RIENTRO", "E5", "F3_VOLUME_ABOVE_AVG", "ADX", "TREND_CONTEXT", "X0", "X3")
FUNZIONI = {"classifica", "curva", "ricerca", "imbuto", "strategie_rimaste", "ml", "cassaforte", "mm_e_stress",
            "schede", "esporta_per_bot"}
TITOLI = ["Avvio", "1 · Dati e classifica", "2 · Portafoglio e curva", "3 · La ricerca", "4 · L'imbuto",
          "5 · Le strategie rimaste", "6 · Il ML", "7 · La cassaforte", "8 · MM, stress test e verifica dei trade", "9 · Le schede",
          "10 · Esporta per il bot"]
ESITI: list[bool] = []
# (09/11) La cella 1 aggiorna i dati a ogni avvio: nella copia di collaudo l'exchange non risponde (nessuna rete) e la
# cella usa il CSV sintetico, con l'avviso. Stesso aggiorna_per_lab, con un exchange finto.
SENZA_RETE = (
    "import engine.vetrina_fabbrica as _vf, engine.aggiorna_dati as _ad, engine.exchange as _ex   # collaudo: senza rete\n"
    "class _Giu:\n"
    "    def __getattr__(self, nome):\n"
    "        raise ConnectionError('NetworkError: exchange irraggiungibile (collaudo)')\n"
    "_vf._scarica = lambda s, t, c: _ad.aggiorna_per_lab(s, t, c, aperti={k: _Giu() for k in set(_ex.CCXT_ID.values())},\n"
    "                                                    verbose=False, attesa=0.0)\n"
    "import engine.dati_mt5 as _dm; _dm.mt5_aperto = lambda: False   # collaudo: la suite non chiede MetaTrader 5\n")
# (08/12, docs/89) La cella 1 non ha una config da scrivere: nella copia di collaudo l'Avvio riduce la config che la
# cella 1 prepara (confini scritti, solo i blocchi di BLOCCHI, 30 trade, budget piccoli), come test_vetrina_fabbrica.py.
RIDOTTA = (
    f"_BLOCCHI, _CONFINI = {BLOCCHI!r}, {CONFINI!r}                # collaudo: config ridotta\n"
    "import engine.fabbrica.config as _cfg_mod\n"
    "_vero_studio = _vf._studio\n"
    "def _studio_ridotto(*a, **k):\n"
    "    c, p, d = _vero_studio(*a, **k)\n"
    "    c = dict(c, blocchi={**{n: v for n, v in c['blocchi'].items() if n in _BLOCCHI},\n"
    "                         **{n: {} for n in _BLOCCHI if n not in c['blocchi']}})\n"
    "    c['qualita_1'] = dict(c['qualita_1'], trade_min=30)\n"
    "    c['budget'] = dict(c['budget'], teorie_turno_2=4, teorie_passo_2=4)\n"
    "    return _cfg_mod.controlla_config(c), p, d\n"
    "_vf._studio = _studio_ridotto\n"
    "_cfg_mod.confini_standard = lambda *a, **k: dict(_CONFINI)\n")


def check(nome: str, ok: bool, dettaglio: str = "") -> None:
    ESITI.append(bool(ok))
    print(f"[{'OK ' if ok else 'KO '}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""))


def _leggi():
    import nbformat
    return nbformat.read(NOTEBOOK, as_version=4)


def _titolo(cella) -> str | None:
    m = re.match(r"#@title (.+?) \{", cella.source)
    return m.group(1) if m else None


def esegui() -> int:
    t0 = time.perf_counter()
    nb = _leggi()
    _file(nb)
    _esecuzione(nb)
    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


# ------------------------------------------------------------------ il file
def _file(nb):
    print("Il file del notebook (docs/82 §7, docs/81 §5)")
    codice = [c for c in nb.cells if c.cell_type == "code"]
    check("1. formato valido, nessun output salvato, link di Colab a questo notebook",
          not errore_validazione(nb) and all(not c.outputs and c.execution_count is None for c in codice)
          and "blob/main/Fabbrica_Strategie_Crypto.ipynb" in nb.cells[0].source)
    check("2. le celle di codice sono Avvio e le celle da 1 a 10, in ordine", [_titolo(c) for c in codice] == TITOLI,
          f"{[_titolo(c) for c in codice]}")
    corti, lunghi = [], []
    for i, c in enumerate(nb.cells):
        if c.cell_type != "code" or _titolo(c) == "Avvio":
            continue
        sopra = nb.cells[i - 1]
        righe = [x for x in sopra.source.splitlines() if x.strip()]
        ok = (sopra.cell_type == "markdown" and righe[0].startswith("## ") and len(righe) <= 6
              and all(k in sopra.source for k in ("**Cosa fa:**", "**Come leggere:**", "**Poi:**")))
        (corti if ok else lunghi).append(_titolo(c))
        if not re.search(r"\d", sopra.source.split("**Come leggere:**")[1].split("**Poi:**")[0]):
            lunghi.append(f"{_titolo(c)}: nessun esempio numerico")
    avvio = [x for x in nb.cells[[i for i, c in enumerate(nb.cells) if c.cell_type == "code"][0] - 1].source.splitlines()
             if x.strip()]
    check("3. sopra ogni cella da 1 a 10 una cella di testo di al massimo 6 righe: Cosa fa, Come leggere con un esempio "
          "numerico, Poi; sopra l'Avvio il titolo e una riga (docs/93 voce 7)",
          not lunghi and avvio[0] == "## Avvio" and len(avvio) == 2 and "▶" in avvio[1] and "`pc`" in avvio[1],
          f"da rivedere: {lunghi}, Avvio {avvio}")
    glossario = next(c.source for c in nb.cells if c.cell_type == "markdown" and c.source.startswith("## Glossario"))
    sigle = ("**EV:**", "**MM", "**t:**", "**Drawdown:**", "**Funding:**", "**In-sample",
             "**Asset:**", "**Cassaforte:**", "**Famiglia:**", "**Altopiano:**", "**Imbuto:**", "**Turno:**",
             "**Valore standard:**", "**ATR:**", "**H teorico:**",
             "**Classifica:**", "**Portafoglio:**", "**Curva dell'orizzonte:**", "**Flusso:**", "**Modello ML:**",
             "**Percentile:**", "**Buy & hold:**")
    via = ("**bp", "**Trade sovrapposti:**", "**Modello:**", "**Teoria:**", "**Budget:**", "**Lista di monete:**", " bp")
    check("4. il glossario in testa spiega le sigle e le parole usate nelle celle; lo zoom non c'è più (docs/82 §16); "
          "via bp, trade sovrapposti, modello, teoria, budget, lista di monete a parte (docs/93 voci 4–5)",
          all(s in glossario for s in sigle) and "**Zoom:**" not in glossario and "zoom" not in glossario.lower()
          and not any(x in glossario for x in via) and "almeno 100 trade" in glossario
          and "Sotto 1 il risultato non si distingue dal caso" in glossario,
          f"mancano: {[s for s in sigle if s not in glossario]}")
    chiamate = []
    for c in codice[1:]:
        corpo = "\n".join(x for x in c.source.splitlines() if x.strip() and not x.lstrip().startswith("#")
                          and "#@param" not in x)
        albero = ast.parse(corpo)
        ok = (len(albero.body) == 1 and isinstance(albero.body[0], (ast.Assign, ast.Expr))
              and isinstance(albero.body[0].value, ast.Call) and albero.body[0].value.func.id in FUNZIONI)
        chiamate.append(ok)
    check("5. nelle celle da 1 a 10 solo i campi e una chiamata a una funzione di engine/vetrina_fabbrica.py",
          all(chiamate) and len(chiamate) == 10)
    testi = "\n".join(c.source for c in nb.cells)
    cella5 = next(nb.cells[i - 1].source + nb.cells[i].source for i, c in enumerate(nb.cells)
                  if c.cell_type == "code" and _titolo(c) == "7 · La cassaforte")
    ml = next((c.source for c in nb.cells if c.cell_type == "markdown" and c.source.startswith("## 6 · Il ML")), "")
    check("6b. (docs/89 §4) la 6 · Il ML dice i primi 500 casi e che il giudizio è la cassaforte; la 7 le strategie ML "
          "e il buy & hold; da nessuna parte la rosa o il gemello", "500" in ml and "il giudizio è la cassaforte" in ml
          and "buy & hold" in cella5 and "rosa" not in testi_tutti(nb) and "gemello" not in testi_tutti(nb))
    check("6. (10/11) la 7 non ha frase di conferma né avviso «una volta sola»; nessun rimando alle schermate del Lab; "
          "timeframe da M1 a D1 nella 1", "UNA VOLTA SOLA" not in cella5 and "frase" not in cella5.lower()
          and "schermata" not in testi.lower()
          and '["M1", "M5", "M15", "M30", "H1", "H4", "D1"]' in testi)
    c8 = next(c.source for c in codice if _titolo(c) == "8 · MM, stress test e verifica dei trade")
    t8 = next(c.source for c in nb.cells if c.cell_type == "markdown" and c.source.startswith("## 8 · "))
    t5 = next(c.source for c in nb.cells if c.cell_type == "markdown" and c.source.startswith("## 5 · "))
    check("6c. (docs/92) la 8 ha il campo «numeri» come testo («1») e chiama mm_e_stress(r, numeri, …); il suo testo "
          "dice di scegliere i membri senza guardare la cassaforte; la 5 spiega «simili», senza le «stessa famiglia» (docs/93 "
          "voce 36)",
          'numeri = "1"  #@param {type:"string"}' in c8 and "mm_e_stress(r, numeri," in c8
          and "\nnumero = " not in c8 and "senza guardare la cassaforte" in t8
          and "«tutte»" in t8 and "«simili»" in t5 and "stessa famiglia" not in t5)
    c1 = next(c.source for c in codice if _titolo(c) == "1 · Dati e classifica")
    t1 = next(c.source for c in nb.cells if c.cell_type == "markdown" and c.source.startswith("## 1 · "))
    check("6d. (docs/95, K1 e K3) la 1 ha il menu «profilo» con i quattro profili crypto e PEPPERSTONE_RAZOR, il campo "
          "«simboli» e il campo «inizio» (di base 2020-01-02), al posto di exchange, mercato e monete; il testo sopra "
          "parla di simboli e profilo; il glossario spiega il profilo di mercato",
          'profilo = "BINANCE_PERP"  #@param ["BINANCE_PERP", "BINANCE_SPOT", "BYBIT_PERP", "BYBIT_SPOT", '
          '"PEPPERSTONE_RAZOR"]' in c1 and "simboli" in t1 and "profilo" in t1 and "PEPPERSTONE_RAZOR" in t1 and 'simboli = "BTC, ETH, XRP, SOL, ADA"  #@param {type:"string"}' in c1
          and 'inizio = "2020-01-02"  #@param {type:"string"}' in c1
          and not any(f"\n{x} = " in c1 for x in ("exchange", "mercato", "monete"))
          and "**Profilo di mercato:**" in glossario)
    elenchi = {}
    for riga in c1.splitlines():
        if riga.startswith("#@markdown - "):
            chi, cosa = riga.removeprefix("#@markdown - ").split(": ", 1)
            for nome in chi.split(", "):
                elenchi[nome] = cosa.split(" (")[0].split(", ")
    veri = {p: [r["corto"] for r in leggi_profilo(p)["simboli"].values()] for p in profili_disponibili()}
    base = leggi_profilo("PEPPERSTONE_RAZOR")["mercato"]["lista_base"]["valore"]
    check("6e. (K5) sotto «simboli» l'elenco dei simboli di ogni profilo, uguale ai file in profili/ (sui CFD la lista di "
          "base sono i primi cinque)", {p: sorted(v) for p, v in elenchi.items()} == {p: sorted(v) for p, v in veri.items()}
          and elenchi["PEPPERSTONE_RAZOR"][:5] == base and "lista di base sono i primi cinque" in c1,
          f"{elenchi}")


def testi_tutti(nb) -> str:
    """Il testo di tutte le celle, in minuscolo."""
    return "\n".join(c.source for c in nb.cells).lower()


def errore_validazione(nb) -> str:
    import nbformat
    try:
        nbformat.validate(nb)
        return ""
    except Exception as e:  # noqa: BLE001
        return repr(e)


# ------------------------------------------------------------------ l'esecuzione
def _cambia(sorgente: str, vecchio: str, nuovo: str) -> str:
    if sorgente.count(vecchio) != 1:
        raise AssertionError(f"nel notebook non trovo una volta sola: {vecchio!r}")
    return sorgente.replace(vecchio, nuovo)


def _copia_di_collaudo(nb, dati: str):
    """La copia che gira: campi di collaudo, cartella sintetica, config ridotta e meno simulazioni."""
    import copy
    nb = copy.deepcopy(nb)
    per = {_titolo(c): c for c in nb.cells if c.cell_type == "code"}
    a = per["Avvio"]
    a.source = _cambia(a.source, 'nome_macchina = "pc"', 'nome_macchina = "collaudo"')
    a.source = _cambia(a.source, 'warnings.simplefilter("ignore")',
                       'warnings.simplefilter("ignore")' + "\n" + f"os.chdir({QUI!r})      # copia di collaudo: il progetto")
    a.source = _cambia(a.source, "DATI_DIR = cartella_dati_pc(os.getcwd())",
                       f"DATI_DIR = {dati!r}")
    a.source = _cambia(a.source, "pronto = avvio(", SENZA_RETE + RIDOTTA + "pronto = avvio(")
    c1 = per["1 · Dati e classifica"]
    for v, n in (('profilo = "BINANCE_PERP"', 'profilo = "BYBIT_SPOT"'),
                 ('simboli = "BTC, ETH, XRP, SOL, ADA"', 'simboli = "ETH"'), ("orizzonte = 21", "orizzonte = 16"),
                 ("processi = 3", "processi = 2")):
        c1.source = _cambia(c1.source, v, n)
    c2 = per["2 · Portafoglio e curva"]
    c2.source = _cambia(c2.source, "quanti_long = 10", "quanti_long = 2")
    c3 = per["3 · La ricerca"]
    for v, n in (("orizzonte_long = 21", "orizzonte_long = 16"), ("orizzonte_short = 21", "orizzonte_short = 8"),
                 ("orizzonte_short=orizzonte_short)", "orizzonte_short=orizzonte_short, data='20260101')")):
        c3.source = _cambia(c3.source, v, n)
    c5 = per["7 · La cassaforte"]
    c5.source = _cambia(c5.source, 'strategie = ""', 'strategie = "tutte le scelte"')
    c6 = per["8 · MM, stress test e verifica dei trade"]
    c6.source = _cambia(c6.source, 'trade_da_vedere = ""', 'trade_da_vedere = "1"')
    c6.source = _cambia(c6.source, "trade_da_vedere=trade_da_vedere)",
                        "trade_da_vedere=trade_da_vedere, simulazioni=300, simulazioni_stress=500)")
    c10 = per["10 · Esporta per il bot"]
    c10.source = _cambia(c10.source, 'rischio_pct = ""', 'rischio_pct = "0,5"')
    return nb


def _testo_uscite(cella) -> str:
    parti = []
    for o in cella.get("outputs", []):
        if o.get("output_type") == "stream":
            parti.append(o.get("text", ""))
        elif o.get("output_type") in ("display_data", "execute_result"):
            d = o.get("data", {})
            parti.append(d.get("text/html", "") if "text/html" in d else d.get("text/plain", ""))
            if "text/markdown" in d:
                parti.append(d["text/markdown"])
        elif o.get("output_type") == "error":
            parti.append("ERRORE " + o.get("ename", "") + ": " + o.get("evalue", ""))
    return "\n".join(x if isinstance(x, str) else "".join(x) for x in parti)


def _gira(nb):
    from nbclient import NotebookClient
    client = NotebookClient(nb, timeout=900, kernel_name="python3", resources={"metadata": {"path": QUI}})
    client.execute()
    return {_titolo(c): c for c in nb.cells if c.cell_type == "code"}


def _esecuzione(nb):
    print("\nIl notebook intero con nbclient, su dati sintetici")
    try:
        from jupyter_client.kernelspec import KernelSpecManager
        kernel = "python3" in KernelSpecManager().find_kernel_specs() or _ha_ipykernel()
    except Exception:  # noqa: BLE001
        kernel = _ha_ipykernel()
    if not kernel:
        check("7. c'è un kernel di Jupyter per eseguire il notebook (ipykernel)", False,
              "manca ipykernel: pip install ipykernel")
        return
    with tempfile.TemporaryDirectory() as dati:
        _dati_sintetici(dati)
        copia = _copia_di_collaudo(nb, dati)
        try:
            uscite = _gira(copia)
        except Exception as e:  # noqa: BLE001
            check("7. il notebook gira dall'inizio alla fine senza errori", False, f"{type(e).__name__}: {e}"[:400])
            return
        t = {k: _testo_uscite(c) for k, c in uscite.items()}
        check("7. il notebook gira dall'inizio alla fine senza errori",
              not any("ERRORE" in x for x in t.values()))
        check("8. Avvio: i file trovati in una sezione chiusa, con il file sintetico; niente «Fabbrica pronta» né cartella "
              "dei dati (docs/93 voci 8–9)", "Dati trovati: 1 file" in t["Avvio"] and SPOT in t["Avvio"]
              and "Fabbrica pronta" not in t["Avvio"] and "Dati dalla cartella" not in t["Avvio"])
        uno, due, tre = t["1 · Dati e classifica"], t["2 · Portafoglio e curva"], t["3 · La ricerca"]
        check("9. 1 · Dati e classifica: classifica nuova, i tre pezzi, la cassaforte chiusa, i blocchi tolti, la "
              "classifica a 16 barre; il profilo in una sezione chiusa (docs/95, K1)", "(nuova)" in uno and "chiusa" in uno
              and "Blocchi tolti" in uno and "Classifica a 16 barre, pezzo di ricerca, prima dei costi:" in uno
              and "Profilo BYBIT_SPOT, valori del " in uno and "profilo è cambiato" not in uno)
        figura_2 = any("image/png" in o.get("data", {}) for o in uscite["2 · Portafoglio e curva"].get("outputs", []))
        check("9b. 2 · Portafoglio e curva: il portafoglio e la figura della curva", figura_2
              and "Il portafoglio long" in due and "La curva in numeri" in due)
        check("10. 3 · La ricerca: una riga con le durate e la stima, finita, con le prove (docs/93 voci 28–31)",
              "Durata 16 barre long, 8 short · " in tre and "Turno 1:" not in tre and "Ricerca finita: " in tre
              and "prove in questa ricerca" in tre and "degeneri" not in tre)
        immagine = any("image/png" in o.get("data", {}) for o in uscite["4 · L'imbuto"].get("outputs", []))
        check("11. 4 · L'imbuto: la figura a trapezi, senza la tabella dei passi; la frase sull'imbuto vuoto e i motivi "
              "chiusi (docs/93 voci 32–35)", immagine and "cassaforte: entrate" not in t["4 · L'imbuto"]
              and "Un imbuto che resta vuoto non è un errore" in t["4 · L'imbuto"]
              and "I motivi di scarto" in t["4 · L'imbuto"] and "zoom" not in t["4 · L'imbuto"])
        check("12. 5 · Le strategie rimaste: la tabella con le regole in parole",
              "Le strategie rimaste" in t["5 · Le strategie rimaste"] and "Entra long" in t["5 · Le strategie rimaste"])
        check("12b. 6 · Il ML senza soglie: quanto ha imparato, la tabella in percentili, nessuna strategia, l'avvertenza",
              "Ha imparato su " in t["6 · Il ML"] and "I percentili sulla selezione" in t["6 · Il ML"]
              and "da qui in su" in t["6 · Il ML"] and "Modelli addestrati" not in t["6 · Il ML"]
              and "Nessuna soglia scritta" in t["6 · Il ML"] and "Il giudizio è la cassaforte" in t["6 · Il ML"])
        check("13. 7 · La cassaforte: le scelte entrano e si vede l'esito", "La cassaforte · dal " in t["7 · La cassaforte"]
              and ("passa" in t["7 · La cassaforte"]))
        sei = t["8 · MM, stress test e verifica dei trade"]
        check("14. 8: money management, stress test, verifica e lente; nessun rimando alle schermate del Lab, nessun "
              "FAB_SES", "money management" in sei and "tress test" in sei and "Verifica: tutte le regole OK" in sei
              and "Trigger scattato" in sei and "schermat" not in sei.lower() and "FAB_SES" not in sei)
        check("15. 9 · Le schede: la prima scheda è mostrata e finisce con la frase", FRASE_FINALE in t["9 · Le schede"]
              and "## Regole" in t["9 · Le schede"])
        dieci = t["10 · Esporta per il bot"]
        check("15b. (docs/103) 10 · Esporta per il bot: la tabella con magic e uscita, il rischio scritto, la finestra e "
              "la cartella scritta", "Esporta per il bot · bot_" in dieci and "tempo_e_stop" in dieci
              and "Rischio 0,5000% del conto a trade" in dieci and "Finestra: " in dieci and "Cartella scritta: " in dieci)
        base = cartella_asset(dati, [SPOT], "M15")
        prima = {k: _eventi(base, k) for k in (INGRESSO, ESITO)}
        id_r = next(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)) and not d.startswith("studio_"))
        id_s = next(d for d in os.listdir(base) if d.startswith("studio_"))
        prove_prima = _righe(os.path.join(base, id_r, "prove_collaudo.csv"))
        prove_studio = _righe(os.path.join(base, id_s, "prove_collaudo.csv"))
        try:
            di_nuovo = {k: _testo_uscite(c) for k, c in _gira(_copia_di_collaudo(nb, dati)).items()}
        except Exception as e:  # noqa: BLE001
            check("16. il notebook rilanciato da capo gira", False, f"{type(e).__name__}: {e}"[:400])
            return
        check("16. rilanciato da capo: la classifica riletta, stessa ricerca (riprende), nessuna prova in più né nella "
              "ricerca né nella classifica; la 7 con gli stessi numeri fa un ingresso nuovo in cassaforte (10/11), con "
              "il suo esito", "(riletta)" in di_nuovo["1 · Dati e classifica"]
              and "Ricerca finita: " in di_nuovo["3 · La ricerca"]
              and "La cassaforte · dal " in di_nuovo["7 · La cassaforte"]
              and {k: _eventi(base, k) for k in (INGRESSO, ESITO)} == {k: v + 1 for k, v in prima.items()}
              and _righe(os.path.join(base, id_r, "prove_collaudo.csv")) == prove_prima
              and _righe(os.path.join(base, id_s, "prove_collaudo.csv")) == prove_studio,
              f"{prima[INGRESSO]} ingressi, {prove_prima} righe di prove, {prove_studio} della classifica")
        check("16b. (docs/95, K1) la copia del profilo nella cartella della classifica e in quella della ricerca",
              os.path.exists(os.path.join(base, id_s, "BYBIT_SPOT.json"))
              and os.path.exists(os.path.join(base, id_r, "BYBIT_SPOT.json")))
        schede = os.listdir(os.path.join(base, id_r, "schede"))
        bot = [d for d in os.listdir(os.path.join(base, id_r)) if d.startswith("bot_")]
        check("17b. (docs/103) la cartella per il bot è nella cartella della ricerca, con bot.json e la copia del profilo",
              bool(bot) and all(os.path.exists(os.path.join(base, id_r, d, x)) for d in bot
                                for x in ("bot.json", "BYBIT_SPOT.json")), f"{bot}")
        check("17. le schede .md e .json sono nella cartella della ricerca, il notebook vero è rimasto senza output",
              any(x.endswith(".md") for x in schede) and any(x.endswith(".json") for x in schede)
              and all(not c.outputs for c in _leggi().cells if c.cell_type == "code"))


def _dati_sintetici(dati: str) -> None:
    n = int(sum(CONFINI[k] for k in ("ricerca_ore", "selezione_ore", "cassaforte_ore")) * 4) + 100
    sintetici.scrivi_storico(dati, SPOT, "M15",
                             sintetici.mercato_piantato(n, seme=5, minuti=15, inizio="2024-01-01", prezzo=2000.0))


def prepara_copia(cartella: str) -> str:
    """
    --copia: una cartella con dati sintetici e la copia di collaudo del notebook, da aprire in VS Code e lanciare
    cella per cella (stessi valori del collaudo). Il notebook vero non cambia.
    """
    import nbformat
    cartella = os.path.abspath(cartella)
    if os.path.exists(cartella) and os.listdir(cartella):
        raise SystemExit(f"{cartella} esiste e non è vuota: scegli un'altra cartella (non cancello niente).")
    dati = os.path.join(cartella, "dati_sintetici")
    os.makedirs(dati)
    _dati_sintetici(dati)
    percorso = os.path.join(cartella, "Fabbrica_collaudo_sintetico.ipynb")
    nbformat.write(_copia_di_collaudo(_leggi(), dati), percorso)
    print(f"Pronto. Apri in VS Code: {percorso}")
    print(f"Dati sintetici in: {dati}")
    return percorso


def _ha_ipykernel() -> bool:
    import importlib.util
    return importlib.util.find_spec("ipykernel") is not None


def _eventi(base: str, tipo: str) -> int:
    return sum(1 for e in registro.leggi_registro(base) if e.get("tipo") == tipo)


def _righe(percorso: str) -> int:
    with open(percorso, encoding="utf-8") as f:
        return sum(1 for _ in f)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--copia":
        prepara_copia(sys.argv[2] if len(sys.argv) > 2 else os.path.join(tempfile.gettempdir(), "collaudo_fabbrica"))
        sys.exit(0)
    sys.exit(esegui())
