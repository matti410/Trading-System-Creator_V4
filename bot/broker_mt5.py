"""
Il broker MetaTrader 5 del bot (docs/103 §2 e §4): l'unico file del bot che parla con MT5.

- All'avvio apre MT5 se è chiuso (mt5.initialize con percorso, login, password e server, come il vecchio template, D4)
  e controlla di essere sul server del profilo (PepperstoneUK-Demo). Le credenziali vengono da un file fuori dal repo
  (D6), con le righe login=, password=, server=, path= (il formato di engine/dati_mt5.connetti). Login e password non
  si scrivono mai nel log.
- Le barre: engine/dati_mt5.ultime_barre_mt5 (ora del server convertita in UTC con la regola del profilo, come la
  cella 1, fino a 5 tentativi), prezzi arrotondati alle cifre del profilo (come dati_mt5.aggiorna_mt5).
- Gli ordini: a mercato (TRADE_ACTION_DEAL), con lo stop di emergenza nell'ordine stesso (calcolato dal prezzo di
  adesso), poi spostato alla stessa distanza in % del motore dal prezzo eseguito (decisione 4), arrotondato alle cifre
  del simbolo (symbol_info.digits), mai a 2 decimali fissi. Riempimento IOC, FOK o RETURN, quello che il simbolo
  ammette.
"""
from __future__ import annotations

import os

import pandas as pd

from .broker import Broker, Chiusura, Esito, Posizione

DEVIAZIONE = 20                          # punti di scarto ammessi sul prezzo (come il vecchio template)


def leggi_credenziali(percorso: str) -> dict:
    """{login, password, server, path} dal file (fuori dal repo). Si ferma se manca una voce; non stampa i valori."""
    if not os.path.exists(percorso):
        raise FileNotFoundError(f"Non trovo il file delle credenziali {percorso} (scrivilo nel CONFIG del .bat).")
    voci = {}
    with open(percorso, encoding="utf-8") as f:
        for riga in f:
            if "=" in riga:
                chiave, valore = riga.split("=", 1)
                voci[chiave.strip().lower()] = valore.strip()
    mancano = [k for k in ("login", "password", "server", "path") if not voci.get(k)]
    if mancano:
        raise ValueError(f"nel file delle credenziali mancano le voci {mancano}.")
    return voci


class BrokerMT5(Broker):

    def __init__(self, credenziali: dict, esp, log):
        import MetaTrader5 as mt5
        self.mt5, self.esp, self.log = mt5, esp, log
        self.regola = esp.profilo["mercato"]["ora_barre"]["valore"]
        self.server = (esp.profilo["mercato"].get("server") or {}).get("valore")
        self.tf = getattr(mt5, f"TIMEFRAME_{esp.timeframe}")
        self.cifre = {m: int(esp.profilo["simboli"][m]["cifre"]["valore"]) for m in esp.mt5}
        self.nomi = dict(esp.mt5)                       # nome intero -> nome MT5
        self.interi = {v: k for k, v in self.nomi.items()}
        ok = mt5.initialize(path=credenziali["path"], login=int(credenziali["login"]),
                            password=credenziali["password"], server=credenziali["server"])
        if not ok:
            raise RuntimeError(f"MetaTrader 5 non si apre o non accede al conto (errore MT5: {mt5.last_error()}).")
        conto = mt5.account_info()
        if conto is None:
            raise RuntimeError(f"MetaTrader 5 non è collegato a un conto (errore MT5: {mt5.last_error()}).")
        if self.server and conto.server != self.server:
            raise RuntimeError(f"MetaTrader 5 è collegato al server {conto.server}, il profilo vuole {self.server}.")
        log("STATO", f"MT5 collegato al server {conto.server}, conto in {conto.currency}, saldo {conto.balance:.2f}")
        for m, nome in self.nomi.items():
            info = mt5.symbol_info(nome)
            if info is None:
                raise RuntimeError(f"{nome} non c'è nel terminale MT5.")
            if not info.visible:
                mt5.symbol_select(nome, True)

    # ------------------------------------------------------------ le ore
    def _utc(self, secondi) -> pd.Timestamp | None:
        """L'ora del server (secondi, come MT5 la dà) in UTC con la regola del profilo."""
        from engine.broker_tz_diagnostic import to_utc_index
        df = pd.DataFrame({"x": [0]}, index=pd.DatetimeIndex([pd.to_datetime(int(secondi), unit="s")]))
        u = to_utc_index(df, self.regola, on_dst_gap="drop", verbose=False)
        return u.index[0] if len(u) else None

    # ------------------------------------------------------------ il contratto
    def ora_ultima_barra(self, simbolo: str) -> pd.Timestamp:
        r = self.mt5.copy_rates_from_pos(self.nomi[simbolo], self.tf, 0, 1)
        if r is None or not len(r):
            raise RuntimeError(f"nessuna barra (errore MT5: {self.mt5.last_error()})")
        return self._utc(r[0]["time"])

    def barre(self, simbolo: str, da) -> pd.DataFrame:
        from engine.dati_mt5 import ultime_barre_mt5
        # `da` in UTC letto come ora del server (2–3 ore avanti): qualche barra in più in testa, nessuna in meno
        df = ultime_barre_mt5(self.nomi[simbolo], self.esp.timeframe, pd.Timestamp(da), self.regola)
        df = df[df.index >= pd.Timestamp(da)]
        prezzi = ["Open", "High", "Low", "Close"]
        df[prezzi] = df[prezzi].astype(float).round(self.cifre[simbolo])
        return df

    def posizioni(self) -> list[Posizione]:
        out = []
        tutte = self.mt5.positions_get()
        if tutte is None:                               # MT5 non ha risposto: non vuol dire «nessuna posizione»
            raise RuntimeError(f"MT5 non ha risposto alla richiesta delle posizioni ({self.mt5.last_error()})")
        for p in tutte:
            if p.symbol not in self.interi:
                continue
            out.append(Posizione(int(p.ticket), self.interi[p.symbol], 1 if p.type == self.mt5.POSITION_TYPE_BUY else -1,
                                 float(p.volume), float(p.price_open), float(p.sl), int(p.magic), str(p.comment),
                                 self._utc(p.time)))
        return out

    def saldo(self) -> float:
        return float(self.mt5.account_info().balance)

    def margine_libero(self) -> float:
        return float(self.mt5.account_info().margin_free)

    def margine(self, simbolo: str, lato: int, lotti: float) -> float:
        bid, ask = self.prezzo(simbolo)
        tipo = self.mt5.ORDER_TYPE_BUY if lato == 1 else self.mt5.ORDER_TYPE_SELL
        m = self.mt5.order_calc_margin(tipo, self.nomi[simbolo], float(lotti), ask if lato == 1 else bid)
        return float("inf") if m is None else float(m)

    def prezzo(self, simbolo: str) -> tuple[float, float]:
        t = self.mt5.symbol_info_tick(self.nomi[simbolo])
        if t is None:
            raise RuntimeError(f"nessun prezzo per {self.nomi[simbolo]} (errore MT5: {self.mt5.last_error()})")
        return float(t.bid), float(t.ask)

    def _riempimento(self, nome: str) -> int:
        modi = int(self.mt5.symbol_info(nome).filling_mode)
        if modi & 2:
            return self.mt5.ORDER_FILLING_IOC
        if modi & 1:
            return self.mt5.ORDER_FILLING_FOK
        return self.mt5.ORDER_FILLING_RETURN

    def apri(self, simbolo: str, lato: int, lotti: float, frazione_stop: float, magic: int, commento: str) -> Esito:
        mt5, nome = self.mt5, self.nomi[simbolo]
        cifre = int(mt5.symbol_info(nome).digits)
        bid, ask = self.prezzo(simbolo)
        prezzo = ask if lato == 1 else bid
        sl = round(prezzo * (1 - frazione_stop) if lato == 1 else prezzo * (1 + frazione_stop), cifre)
        r = mt5.order_send({"action": mt5.TRADE_ACTION_DEAL, "symbol": nome, "volume": float(lotti),
                            "type": mt5.ORDER_TYPE_BUY if lato == 1 else mt5.ORDER_TYPE_SELL, "price": prezzo,
                            "sl": sl, "deviation": DEVIAZIONE, "magic": int(magic), "comment": commento,
                            "type_time": mt5.ORDER_TIME_GTC, "type_filling": self._riempimento(nome)})
        if r is None or r.retcode != mt5.TRADE_RETCODE_DONE:
            return Esito(False, messaggio=f"retcode {getattr(r, 'retcode', None)}: {getattr(r, 'comment', '')} "
                                          f"({mt5.last_error()})")
        eseguito = float(r.price) if r.price else prezzo
        ticket = int(r.order)
        pos = mt5.positions_get(ticket=ticket)
        if pos:
            eseguito, ora = float(pos[0].price_open), self._utc(pos[0].time)
        else:
            ora = pd.Timestamp.now(tz="UTC")
        giusto = round(eseguito * (1 - frazione_stop) if lato == 1 else eseguito * (1 + frazione_stop), cifre)
        if giusto != sl:                                   # decisione 4: la distanza del motore dal prezzo eseguito
            m = mt5.order_send({"action": mt5.TRADE_ACTION_SLTP, "symbol": nome, "position": ticket, "sl": giusto,
                                "tp": 0.0})
            if m is None or m.retcode != mt5.TRADE_RETCODE_DONE:
                self.log("ERRORE", f"{nome} ticket {ticket}: stop non spostato a {giusto} (resta {sl}; "
                                   f"retcode {getattr(m, 'retcode', None)})")
                giusto = sl
        return Esito(True, ticket, eseguito, ora, giusto)

    def chiudi(self, posizione: Posizione) -> Esito:
        mt5, nome = self.mt5, self.nomi[posizione.simbolo]
        bid, ask = self.prezzo(posizione.simbolo)
        r = mt5.order_send({"action": mt5.TRADE_ACTION_DEAL, "symbol": nome, "volume": float(posizione.lotti),
                            "type": mt5.ORDER_TYPE_SELL if posizione.lato == 1 else mt5.ORDER_TYPE_BUY,
                            "position": int(posizione.ticket), "price": bid if posizione.lato == 1 else ask,
                            "deviation": DEVIAZIONE, "magic": int(posizione.magic), "comment": posizione.commento,
                            "type_time": mt5.ORDER_TIME_GTC, "type_filling": self._riempimento(nome)})
        if r is None or r.retcode != mt5.TRADE_RETCODE_DONE:
            return Esito(False, messaggio=f"retcode {getattr(r, 'retcode', None)}: {getattr(r, 'comment', '')}")
        return Esito(True, int(posizione.ticket), float(r.price), pd.Timestamp.now(tz="UTC"))

    def chiusura(self, ticket: int) -> Chiusura | None:
        mt5 = self.mt5
        deals = mt5.history_deals_get(position=int(ticket))
        if not deals:
            return None
        entrate = [d for d in deals if d.entry == mt5.DEAL_ENTRY_IN]
        uscite = [d for d in deals if d.entry in (mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_OUT_BY)]
        if not entrate or not uscite:
            return None
        vol = sum(d.volume for d in uscite)
        px_out = sum(d.price * d.volume for d in uscite) / vol
        ultimo = max(uscite, key=lambda d: d.time_msc)
        motivo = "stop" if ultimo.reason == mt5.DEAL_REASON_SL else "tempo"
        return Chiusura(int(ticket), float(entrate[0].price), self._utc(entrate[0].time), float(px_out),
                        self._utc(ultimo.time), float(entrate[0].volume),
                        float(sum(d.commission for d in deals)), float(sum(d.swap for d in deals)),
                        float(sum(d.profit for d in deals)), motivo)

    def specifiche(self, simbolo: str) -> dict | None:
        info = self.mt5.symbol_info(self.nomi[simbolo])
        if info is None:
            return None
        return {"minimo": float(info.volume_min), "passo": float(info.volume_step), "massimo": float(info.volume_max),
                "cifre": int(info.digits)}
