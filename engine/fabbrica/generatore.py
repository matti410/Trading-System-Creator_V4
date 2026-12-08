"""
Il generatore della fabbrica (docs/82 P3, lavoro L3a; C2, docs/82 §11.3–§11.4): dai blocchi alle teorie dei due turni.

    blocchi = blocchi_da_config(config)
    controllo = ControlloLista({m: ControlloDegenerazione(caches[m]) for m in monete})   # le cache del pezzo di ricerca
    rimaste, tolte = togli_degeneri(blocchi, caches, lati, controllo)
    segnali[m] = segnali_trigger(blocchi, caches[m], lati)     # una moneta alla volta (docs/82 §14.7)
    tabella = classifica_dei_trigger(blocchi, lati, rimaste, basi, segnali, config["classifica"])   # docs/89, cella 1
    portafoglio = scegli_portafoglio(tabella, {1: 10, -1: 10})   # i primi per lato: i nomi vanno in config["portafoglio"]
    filtri = filtri_rimasti(blocchi, lati, rimaste)
    tenuti = {lato: portafoglio[lato] + filtri[lato] for lato in lati}   # i blocchi della ricerca
    teorie = teorie_turno_1(config, blocchi, tenuti)             # T+U e T+F+U
    resoconto = resoconto_teorie(config, blocchi, tenuti, rimaste, teorie)   # quante teorie e perché
    teorie_2 = teorie_turno_2(scelte, config, blocchi, tenuti)   # alle T+F scelte si aggiunge un secondo filtro
    orizzonti = orizzonti_portafoglio(config)                    # {(trigger, lato): (H del lato,)}
    st = spazio_teoria(teorie[0], blocchi, rimaste, orizzonti)   # lo spazio del passo 1: un punto (docs/89 §3 passo 6)

- Una teoria è un lato, un trigger, da 0 a 2 filtri e un'uscita, senza numeri; il suo id è stabile e leggibile, per
  esempio «L|E47|ADX+F3_VOLUME_ABOVE_AVG|X3». I filtri stanno nell'ordine della config.
- Valori degeneri (07/11): per ogni trigger e filtro con parametri e per ogni combinazione della griglia del passo 1 si
  misura collaudo_catalogo.verifica_degenerazione sul pezzo di ricerca, per lato. Le degeneri escono dalla griglia; un
  blocco senza valori su un lato esce da quel lato. C2 (12/11, scelta A): anche i blocchi del catalogo passano dal
  controllo; uno degenere su un lato esce da quel lato, e uno «STATO» (vero su due barre di fila: non è un evento su
  questi dati) esce da quel lato e la ricerca prosegue. Per i blocchi con parametri della fabbrica ERRORE, STATO e NON_BOOLEANA restano
  errori del blocco: si ferma. Le uscite non passano dal controllo. Più monete (20/11, docs/82 §14.7): il controllo si
  fa su ogni moneta (ControlloLista); una combinazione degenere su una moneta esce per tutte.
- La classifica dei trigger (docs/89 §3 passi 3 e 4, 08/12; prima la rosa, tolta): dopo i valori degeneri, tutti i
  trigger, del catalogo e generati, si misurano sul pezzo di ricerca di tutte le monete (classifica.py): eventi e
  guadagno medio lordo a H barre, in ATR, long e short a parte; si misura chi ha almeno `min_eventi` eventi. Per lato,
  dal più alto; Mattia sceglie quanti prenderne (scegli_portafoglio): sono il portafoglio, l'unico ingresso della
  ricerca. I filtri entrano tutti (quelli rimasti dopo i valori degeneri). La famiglia dichiarata (ADX e ATR relativo;
  ogni colonna di flusso) vale solo nel generatore: mai nella stessa teoria.
- Le misure registrano condizioni temporanee in un registro isolato e poi lo rimettono com'era, identico.
- Sullo spot solo long, anche se la config dicesse altro. Un blocco senza lato short (E19) sta solo sul long.
- Dal 08/12 (docs/89 §3 passo 6): la durata dell'uscita di una teoria è l'H del suo lato (orizzonti_portafoglio,
  SpazioTeoria): una teoria = un punto solo.
"""
from __future__ import annotations

import contextlib
import io
import itertools
import math
from dataclasses import dataclass

import pandas as pd

from engine import registry as reg
from engine.collaudo_catalogo import verifica_degenerazione

from .ottimizzatore import Categoria, Intero, Spazio

LATI = {"long": 1, "short": -1}
NOME_LATO = {1: "long", -1: "short"}
ESITI_ERRORE = ("ERRORE", "STATO", "NON_BOOLEANA")       # non sono valori degeneri: è codice sbagliato
_REGISTRI = ("_ENTRY_REGISTRY", "_EXIT_REGISTRY", "_FILTER_REGISTRY", "_BIDIR_ENTRY_REGISTRY", "_ENTRY_DIRECTION",
             "_FILTER_DIRECTION", "_FILTER_PAIR", "_EXIT_DIRECTION", "_EXIT_PAIR")


@contextlib.contextmanager
def _registro_isolato():
    """Dentro il blocco il registro delle condizioni è vuoto; all'uscita torna identico a prima."""
    copie = {nome: dict(getattr(reg, nome)) for nome in _REGISTRI}
    for nome in _REGISTRI:
        getattr(reg, nome).clear()
    try:
        yield
    finally:
        for nome, copia in copie.items():
            d = getattr(reg, nome)
            d.clear()
            d.update(copia)


def stato_registro() -> dict:
    """Una fotografia del registro delle condizioni: per i collaudi «identico prima e dopo»."""
    return {nome: dict(getattr(reg, nome)) for nome in _REGISTRI}


def _serie(maschera, indice) -> pd.Series:
    return pd.Series(maschera, index=indice)


def _chiave_valori(valori: dict) -> tuple:
    return tuple(sorted(valori.items()))


# ------------------------------------------------------------------ la teoria
@dataclass(frozen=True)
class Teoria:
    lato: int
    trigger: str
    filtri: tuple
    uscita: str

    @property
    def id(self) -> str:
        return f"{'L' if self.lato == 1 else 'S'}|{self.trigger}|{'+'.join(self.filtri) or '-'}|{self.uscita}"

    @property
    def blocchi(self) -> tuple:
        return (self.trigger, *self.filtri, self.uscita)


def lati_config(config: dict) -> list[int]:
    """I lati della config, come 1 e -1; sullo spot solo il long."""
    from .config import solo_long_lista
    lati = [LATI[x] for x in config["lati"]]
    return [1] if solo_long_lista(config["monete"]) else lati


# ------------------------------------------------------------------ la degenerazione
class ControlloDegenerazione:
    """
    collaudo_catalogo.verifica_degenerazione su combinazioni di blocchi, sul df della cache (il pezzo di ricerca).
    Ricorda gli esiti: una combinazione già vista non si rimisura. Solo segnali: non è una prova.
    """

    def __init__(self, cache):
        self.cache = cache
        self._esiti: dict = {}

    def _chiave(self, blocco, lato: int, valori: dict) -> tuple:
        return (blocco.nome, 0 if blocco.neutro else lato, _chiave_valori(valori))

    def esiti(self, richieste) -> list[tuple]:
        """Per ogni (blocco, lato, valori): (esito, quota di barre vere). Misura insieme quelle nuove."""
        nuove = {}
        for b, lato, valori in richieste:
            if b.tipo not in ("trigger", "filtro"):
                raise ValueError(f"{b.nome}: il controllo di degenerazione vale per trigger e filtri, non per le uscite")
            k = self._chiave(b, lato, valori)
            if k not in self._esiti and k not in nuove:
                nuove[k] = (b, lato, dict(valori))
        if nuove:
            df, nomi = self.cache.df, {}
            with _registro_isolato():
                for i, (k, (b, lato, valori)) in enumerate(nuove.items()):
                    nome = f"FAB_DEG_{i}"
                    funzione = (lambda d, _b=b, _l=lato, _v=valori: _serie(_b.maschera(self.cache, _l, _v), d.index))
                    if b.tipo == "trigger":
                        reg.register_entry(nome, direction=lato)(funzione)
                    else:
                        reg.register_filter(nome)(funzione)
                    nomi[nome] = k
                with contextlib.redirect_stdout(io.StringIO()):
                    report = verifica_degenerazione(df, verbose=False)
            for r in report.itertuples():
                k = nomi[r.nome]
                b, lato, valori = nuove[k]
                if r.esito in ESITI_ERRORE and not (r.esito == "STATO" and _del_catalogo(b)):
                    raise ValueError(f"{b.nome} {NOME_LATO[lato]} {valori}: verifica_degenerazione dà {r.esito} "
                                     f"{r.errore}: è un errore del blocco, non un valore da togliere.")
                self._esiti[k] = (str(r.esito), float(r.copertura))
        return [self._esiti[self._chiave(b, lato, valori)] for b, lato, valori in richieste]

    def degenere(self, blocco, lato: int, valori: dict) -> bool:
        return self.esiti([(blocco, lato, valori)])[0][0] != "OK"


class ControlloLista:
    """
    (20/11, docs/82 §14.7) Il controllo dei valori degeneri sulla lista di monete: un ControlloDegenerazione per moneta,
    nell'ordine della lista. Una combinazione è degenere se lo è su almeno una moneta: esce per tutte.
    """

    def __init__(self, controlli: dict):
        self.controlli = dict(controlli)

    def esiti(self, richieste) -> list[tuple]:
        """Per ogni (blocco, lato, valori): (esito, quota di barre vere, moneta). «OK» solo se è OK su tutte le monete;
        altrimenti l'esito della prima moneta su cui non lo è, con la sua quota e il suo nome."""
        richieste = list(richieste)
        per = {m: c.esiti(richieste) for m, c in self.controlli.items()}
        prima = next(iter(per.values()))
        out = []
        for i in range(len(richieste)):
            brutta = next(((per[m][i][0], per[m][i][1], m) for m in per if per[m][i][0] != "OK"), None)
            out.append(brutta or ("OK", prima[i][1], ""))
        return out

    def degenere(self, blocco, lato: int, valori: dict) -> bool:
        return self.esiti([(blocco, lato, valori)])[0][0] != "OK"

    def stato(self) -> dict:
        """Gli esiti già misurati, per moneta: si passano ai processi della ricerca."""
        return {m: dict(c._esiti) for m, c in self.controlli.items()}

    def aggiorna(self, stato: dict) -> None:
        for m, esiti in (stato or {}).items():
            self.controlli[m]._esiti.update(esiti)


def richieste_degeneri(blocchi, lati) -> list[tuple]:
    """Tutte le combinazioni da controllare all'avvio: (blocco, lato, valori) per ogni trigger e filtro."""
    return [(b, lato, c) for b in blocchi if b.tipo != "uscita" for lato in _lati_blocco(b, lati)
            for c in (_combinazioni(b) if b.parametri else [{}])]


def _del_catalogo(b) -> bool:
    """Un trigger o un filtro del catalogo: senza parametri, la maschera viene dal registro."""
    return b.tipo in ("trigger", "filtro") and not b.parametri and b._calcola is None


def _lati_blocco(b, lati) -> list[int]:
    """I lati della ricerca su cui il blocco esiste (E19 solo long, C1)."""
    return [lato for lato in lati if lato in b.lati]


def _combinazioni(blocco) -> list[dict]:
    """Tutte le combinazioni della griglia del passo 1, nell'ordine della griglia."""
    nomi = list(blocco.griglia)
    return [dict(zip(nomi, c)) for c in itertools.product(*(blocco.griglia[n] for n in nomi))]


def togli_degeneri(blocchi, caches: dict, lati, controllo: ControlloLista | None = None) -> tuple[dict, list]:
    """
    (rimaste, tolte) sulla lista di monete (`caches` = {symbol: Cache del pezzo di ricerca}). rimaste[(nome, lato)] =
    le combinazioni non degeneri su tutte le monete, nell'ordine della griglia, per ogni trigger e filtro con
    parametri; tolte = una riga per combinazione tolta (blocco, lato, valori, esito, quota di barre vere, moneta: la
    prima su cui è degenere). Un filtro neutro si misura una volta e vale per i due lati: nell'elenco il lato è
    «entrambi». C2: un blocco del catalogo degenere (o «STATO») su un lato ha rimaste[(nome, lato)] = () ed è una riga di
    tolte con valori {}; un blocco del catalogo buono non ha la chiave. Tutte le combinazioni si misurano insieme (20/11).
    """
    controllo = controllo or ControlloLista({m: ControlloDegenerazione(c) for m, c in caches.items()})
    da_fare = [b for b in blocchi if b.tipo != "uscita"]
    controllo.esiti(richieste_degeneri(blocchi, lati))
    rimaste, tolte = {}, []
    for b in da_fare:
        combinazioni = _combinazioni(b) if b.parametri else [{}]
        suoi = _lati_blocco(b, lati)
        for lato in suoi:
            esiti = controllo.esiti([(b, lato, c) for c in combinazioni])
            if b.parametri:
                rimaste[(b.nome, lato)] = tuple(c for c, (e, _, _) in zip(combinazioni, esiti) if e == "OK")
            elif esiti[0][0] != "OK":
                rimaste[(b.nome, lato)] = ()
            if b.neutro and lato != suoi[0]:
                continue
            for c, (e, quota, moneta) in zip(combinazioni, esiti):
                if e != "OK":
                    tolte.append({"blocco": b.nome, "lato": "entrambi" if b.neutro and len(suoi) > 1 else NOME_LATO[lato],
                                  "valori": dict(c), "esito": e, "quota_vere": quota, "moneta": moneta})
    return rimaste, tolte


def disponibile(nome: str, lato: int, rimaste: dict) -> bool:
    """Un blocco è usabile su un lato se non è stato svuotato dai valori degeneri (o tolto come «STATO»)."""
    return bool(rimaste.get((nome, lato), (None,)))


# ------------------------------------------------------------------ la classifica dei trigger (docs/89, 08/12)
def _gruppo_segnale(b, lato: int) -> str:
    """Il gruppo del segnale di un trigger: un generato ha la stessa maschera sui due lati (il nome del blocco); gli
    altri uno per lato («E36_short»)."""
    from .blocchi import trigger_generati
    return b.nome if b.nome in trigger_generati() else f"{b.nome}_{NOME_LATO[lato]}"


def segnali_trigger(blocchi, cache, lati) -> dict:
    """
    (docs/82 §14.7) I segnali di tutti i trigger su una moneta, compressi a un bit per barra: {gruppo: maschera}. La
    maschera è quella della fabbrica (ai valori centrali per i blocchi con parametri), già nella cache dopo il controllo
    dei valori degeneri.
    """
    import numpy as np
    out = {}
    for lato in lati:
        for b in blocchi:
            if b.tipo == "trigger" and lato in b.lati:
                g = _gruppo_segnale(b, lato)
                if g not in out:
                    out[g] = np.packbits(b.maschera(cache, lato, b.centrali() if b.parametri else None))
    return out


COLONNE_CLASSIFICA = ["lato", "posto", "blocco", "eventi", "lordo_atr", "lordo_bp", "costo_atr", "costo_bp",
                      "in_comune", "simile"]


def classifica_dei_trigger(blocchi, lati, rimaste: dict, basi: dict, segnali: dict, regole: dict) -> pd.DataFrame:
    """
    La classifica (docs/89 §3 passi 3 e 4): ogni trigger rimasto dopo i valori degeneri, lato per lato, misurato con
    classifica.misura all'orizzonte `regole["orizzonte"]` sulle monete di `basi` (classifica.base_moneta) e `segnali`
    (segnali_trigger, un dizionario per moneta). Si misura chi ha almeno `regole["min_eventi"]` eventi, sommando le
    monete: ogni trigger misurato, per lato, è una prova. Per lato dal guadagno lordo più alto (a pari merito per nome);
    `posto` = 1, 2, … per quelli sopra zero (0 per gli altri). Accanto, solo da leggere, per quelli sopra zero:
    `in_comune` = la quota più alta delle sue barre che sono anche barre di un trigger più in alto dello stesso lato,
    `simile` = quel trigger. Un trigger generato scatta sulle stesse barre long e short: sopra zero al più su un lato.
    """
    import numpy as np
    from .classifica import in_comune, in_fila, misura
    H, minimo = int(regole["orizzonte"]), int(regole["min_eventi"])
    monete = list(basi)
    gia: dict = {}
    righe = []
    for lato in lati:
        for b in blocchi:
            if b.tipo != "trigger" or lato not in b.lati or not disponibile(b.nome, lato, rimaste):
                continue
            g = _gruppo_segnale(b, lato)
            if g not in gia:
                maschere = {m: np.unpackbits(segnali[m][g], count=basi[m]["n"]).astype(bool) for m in monete}
                gia[g] = misura(basi, maschere, H)
            x = gia[g][lato]
            if x["eventi"] < minimo:
                continue
            righe.append({"lato": NOME_LATO[lato], "blocco": b.nome, "gruppo": g, **x})
    tab = pd.DataFrame(righe, columns=["lato", "blocco", "gruppo", "eventi", "lordo_atr", "lordo_bp", "costo_atr",
                                       "costo_bp"])
    pezzi = []
    for lato in lati:
        t = tab[tab["lato"] == NOME_LATO[lato]].sort_values(["lordo_atr", "blocco"], ascending=[False, True],
                                                            kind="mergesort").reset_index(drop=True)
        sopra = (t["lordo_atr"] > 0).to_numpy()
        t["posto"] = np.where(sopra, np.cumsum(sopra), 0)
        t["in_comune"], t["simile"] = np.nan, None
        su = t.index[sopra]
        if len(su):
            barre = []
            for g in t.loc[su, "gruppo"]:
                fila = in_fila([np.unpackbits(segnali[m][g], count=basi[m]["n"]).astype(bool)
                                & basi[m]["H"][H]["ok"] for m in monete])
                barre.append(np.flatnonzero(fila))
            for i, (quota, j) in zip(su, in_comune(barre)):
                t.loc[i, "in_comune"] = quota
                t.loc[i, "simile"] = None if j is None else t.loc[su[j], "blocco"]
        pezzi.append(t)
    out = pd.concat(pezzi, ignore_index=True) if pezzi else tab.assign(posto=0, in_comune=np.nan, simile=None)
    return out[COLONNE_CLASSIFICA].reset_index(drop=True)


def scegli_portafoglio(tabella: pd.DataFrame, quanti: dict) -> dict:
    """
    (docs/89 §3 passo 4) {lato: [trigger]}: per lato i primi `quanti[lato]` della classifica sopra zero, in ordine. 0 =
    quel lato non si usa; un numero più grande di quelli sopra zero = tutti quelli sopra zero.
    """
    out = {}
    for lato, n in quanti.items():
        n = int(n)
        if n < 0:
            raise ValueError(f"quanti trigger {NOME_LATO[lato]}: un numero da 0 in su, non {n}")
        t = tabella[(tabella["lato"] == NOME_LATO[lato]) & (tabella["posto"] > 0)].sort_values("posto")
        out[lato] = list(t["blocco"])[:n]
    return out


def orizzonti_portafoglio(config: dict) -> dict:
    """(docs/89 §3 passo 6) {(trigger, lato): (H del lato,)}: la durata delle uscite delle teorie di ogni trigger del
    portafoglio è l'H del suo lato (config «durata»)."""
    return {(n, LATI[lato]): (int(config["durata"][lato]),) for lato, nomi in config["portafoglio"].items()
            for n in nomi}


def filtri_rimasti(blocchi, lati, rimaste: dict) -> dict:
    """{lato: [filtri]}: tutti i filtri rimasti dopo i valori degeneri (docs/82 §13, scelta A di Mattia del 20/11)."""
    return {lato: [b.nome for b in blocchi if b.tipo == "filtro" and lato in b.lati and disponibile(b.nome, lato, rimaste)]
            for lato in lati}


# ------------------------------------------------------------------ le teorie dei due turni
def _per_tipo(blocchi, tipo):
    return [b.nome for b in blocchi if b.tipo == tipo]


def _filtri_modelli(config: dict) -> set:
    """Quanti filtri ammettono i modelli della config (0, 1, 2)."""
    return {k for m in config["modelli"] for k in range(m["filtri"][0], m["filtri"][1] + 1)}


def teorie_turno_1(config: dict, blocchi, tenuti: dict) -> list[Teoria]:
    """
    Turno 1 (docs/82 §11.4): per ogni lato, con i blocchi tenuti, tutte le teorie T+U e T+F+U che i modelli ammettono,
    sempre nello stesso ordine: lato, trigger, filtro, uscita, nell'ordine della config.
    """
    teorie, ammessi = {}, _filtri_modelli(config) & {0, 1}
    uscite = _per_tipo(blocchi, "uscita")
    for lato in lati_config(config):
        suoi = set(tenuti.get(lato, ()))
        trigger = [n for n in _per_tipo(blocchi, "trigger") if n in suoi]
        filtri = [n for n in _per_tipo(blocchi, "filtro") if n in suoi]
        scelte = ([()] if 0 in ammessi else []) + ([(f,) for f in filtri] if 1 in ammessi else [])
        for t in trigger:
            for scelta in scelte:
                for u in uscite:
                    teoria = Teoria(lato, t, scelta, u)
                    teorie.setdefault(teoria.id, teoria)
    return list(teorie.values())


def filtri_compatibili(filtro: str, lato: int, blocchi, tenuti: dict) -> list[str]:
    """I filtri tenuti dello stesso lato che possono stare con `filtro`: non lui, e mai la stessa famiglia dichiarata
    (ADX con ATR relativo, D1 = B). Nell'ordine della config."""
    per_nome = {b.nome: b for b in blocchi}
    suoi = set(tenuti.get(lato, ()))
    return [n for n in _per_tipo(blocchi, "filtro")
            if n in suoi and n != filtro and per_nome[n].famiglia != per_nome[filtro].famiglia]


def teorie_turno_2(scelte, config: dict, blocchi, tenuti: dict) -> list[Teoria]:
    """
    Turno 2 (docs/82 §11.4): a ogni teoria T+F di `scelte` (in quell'ordine) si aggiunge un secondo filtro, tutti quelli
    compatibili (filtri_compatibili); stesso lato, trigger e uscita. I due filtri stanno nell'ordine della config, così
    T+F1 e T+F2 danno la stessa T+F1+F2, che si prova una volta sola. Nessuna teoria se i modelli non ammettono due
    filtri.
    """
    if 2 not in _filtri_modelli(config):
        return []
    posto = {n: i for i, n in enumerate(_per_tipo(blocchi, "filtro"))}
    teorie = {}
    for s in scelte:
        if len(s.filtri) != 1:
            raise ValueError(f"turno 2: {s.id} non è una teoria T+F")
        for f2 in filtri_compatibili(s.filtri[0], s.lato, blocchi, tenuti):
            filtri = tuple(sorted((s.filtri[0], f2), key=posto.get))
            teoria = Teoria(s.lato, s.trigger, filtri, s.uscita)
            teorie.setdefault(teoria.id, teoria)
    return list(teorie.values())


def resoconto_teorie(config: dict, blocchi, tenuti: dict, rimaste: dict, teorie) -> dict:
    """
    Per il registro: le teorie del turno 1 per lato; per lato quanti trigger e filtri c'erano e quanti sono tenuti; i
    blocchi usciti con i valori degeneri; le coppie di filtri tenuti con la stessa famiglia dichiarata (mai insieme).
    """
    out = {"teorie": len(teorie), "per_lato": {}, "blocchi": {}, "blocchi_usciti": [], "coppie_stessa_famiglia": []}
    per_nome = {b.nome: b for b in blocchi}
    for lato in lati_config(config):
        nl = NOME_LATO[lato]
        out["per_lato"][nl] = sum(t.lato == lato for t in teorie)
        suoi = set(tenuti.get(lato, ()))
        out["blocchi"][nl] = {tipo: {"blocchi": sum(1 for b in blocchi if b.tipo == tipo and lato in b.lati),
                                     "tenuti": sum(1 for b in blocchi if b.tipo == tipo and b.nome in suoi)}
                              for tipo in ("trigger", "filtro")}
        for b in blocchi:
            if b.tipo != "uscita" and lato in b.lati and not disponibile(b.nome, lato, rimaste):
                out["blocchi_usciti"].append({"blocco": b.nome, "lato": nl,
                                              "perche": "tutte le combinazioni della griglia sono degeneri"
                                              if b.parametri else "degenere o «STATO» sul pezzo di ricerca"})
        filtri = [n for n in _per_tipo(blocchi, "filtro") if n in suoi]
        for a, c in itertools.combinations(filtri, 2):
            if per_nome[a].famiglia == per_nome[c].famiglia:
                out["coppie_stessa_famiglia"].append({"lato": nl, "filtri": [a, c], "famiglia": per_nome[a].famiglia})
    from .config import solo_long_lista
    if solo_long_lista(config["monete"]):
        out["solo_long"] = "spot: lo short non esiste"
    return out


# ------------------------------------------------------------------ lo spazio del passo 1
class SpazioTeoria:
    """
    Lo spazio del passo 1 di una teoria, sui valori della griglia (docs/82 P4): un parametro dell'ottimizzatore per ogni
    parametro di ogni blocco, chiamato «BLOCCO.parametro». I numeri sono indici sulla lista dei valori (in ordine), il
    target è una Categoria. Dopo i valori degeneri ogni parametro tiene solo i valori che compaiono in almeno una
    combinazione rimasta; una combinazione tolta resta nello spazio ma `ammesso` la rifiuta.
    `orizzonti` (docs/89) = orizzonti_portafoglio: la durata dell'uscita tiene solo l'H del lato del trigger della
    teoria. None (fuori dalla ricerca, per i collaudi) = tutti i valori della durata dell'uscita.
    """

    def __init__(self, teoria: Teoria, blocchi, rimaste: dict, orizzonti: dict | None = None):
        per_nome = {b.nome: b for b in blocchi}
        self.teoria = teoria
        self._valori, self._ammesse, self._categorie, parametri = {}, {}, set(), []
        for nome in teoria.blocchi:
            b = per_nome[nome]
            combinazioni = rimaste.get((nome, teoria.lato))
            if combinazioni is not None:
                self._ammesse[nome] = {_chiave_valori(c) for c in combinazioni}
            for p in b.parametri:
                valori = b.griglia[p.nome]
                if combinazioni is not None:
                    usati = {c[p.nome] for c in combinazioni}
                    valori = tuple(v for v in valori if v in usati)
                if b.tipo == "uscita" and p.nome == "durata_barre" and orizzonti is not None:
                    suoi = orizzonti.get((teoria.trigger, teoria.lato), ())
                    valori = tuple(v for v in valori if v in suoi)
                    if not valori:
                        raise ValueError(f"{teoria.id}: il trigger non è nel portafoglio o la sua durata non è fra "
                                         f"quelle dell'uscita ({b.griglia[p.nome]}): la teoria non ha una durata.")
                chiave = f"{nome}.{p.nome}"
                self._valori[chiave] = tuple(valori)
                if isinstance(p, Categoria):
                    self._categorie.add(chiave)
                    parametri.append(Categoria(chiave, tuple(valori)))
                else:
                    parametri.append(Intero(chiave, 0, len(valori) - 1, 1))
        self.spazio = Spazio(parametri)

    @property
    def griglie(self) -> dict:
        """«BLOCCO.parametro» -> i valori rimasti dopo i valori degeneri (e, per la durata, l'H del lato), in ordine."""
        return dict(self._valori)

    def quanti_ammessi(self) -> int:
        """I punti ammessi, senza elencarli: le combinazioni rimaste dei blocchi misurati per gli altri valori."""
        n = 1
        for nome in self.teoria.blocchi:
            if nome in self._ammesse:
                n *= len(self._ammesse[nome])
            else:
                n *= math.prod(len(v) for k, v in self._valori.items() if k.split(".", 1)[0] == nome)
        return n

    def valori(self, punto: dict) -> dict:
        """Da un punto dell'ottimizzatore a {blocco: {parametro: valore}}, per tutti i blocchi della teoria."""
        out = {nome: {} for nome in self.teoria.blocchi}
        for chiave, x in punto.items():
            nome, parametro = chiave.split(".", 1)
            # Spazio.punto dà l'indice per gli Intero e il valore per le Categoria
            out[nome][parametro] = x if chiave in self._categorie else self._valori[chiave][x]
        return out

    def ammesso(self, valori: dict) -> bool:
        """False se un blocco ha una combinazione tolta come degenere."""
        return all(_chiave_valori(valori[nome]) in ammesse for nome, ammesse in self._ammesse.items())

    def punti_ammessi(self) -> list[dict]:
        """Tutti i punti ammessi, nell'ordine della griglia: per la griglia completa quando ci sta."""
        nomi = [p.nome for p in self.spazio.parametri]
        punti = []
        for indici in itertools.product(*(range(p.n) for p in self.spazio.parametri)):
            punto = self.spazio.punto(indici)
            if self.ammesso(self.valori(punto)):
                punti.append(dict(zip(nomi, (punto[n] for n in nomi))))
        return punti


def spazio_teoria(teoria: Teoria, blocchi, rimaste: dict, orizzonti: dict | None = None) -> SpazioTeoria:
    return SpazioTeoria(teoria, blocchi, rimaste, orizzonti)
