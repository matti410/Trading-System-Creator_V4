# 95 · Proposta: il profilo di mercato (CFD su MetaTrader 5), lavoro K

**Data:** 13/12/2026 · **Incarico:** `95_INCARICO_PROFILO_MERCATO.md` (fuori dal repo) · **Stato:** proposta in revisione,
solo testo. Il codice si scrive dopo il via di Mattia, un lavoro alla volta (§12).

**In una frase:** nella cella 1 si sceglie un **profilo di mercato** (oggi `BINANCE_PERP`, domani `ICMARKETS_RAW`);
il profilo è un file che dice da dove vengono i dati, quanto costa un trade, a che ora finisce la giornata e quanto si
può tenere di leva. Il resto della fabbrica non cambia. Con un profilo crypto i numeri restano identici al bit.

## Indice

- §0 · Le parole nuove
- §1 · Il profilo nella cella 1
- §2 · I dati
- §3 · I pezzi e l'ATR giornaliero
- §4 · I costi nei trade
- §5 · Il volume
- §6 · La lista di simboli
- §7 · Celle 7–9: money management e buy & hold
- §8 · Lo script dei costi
- §9 · Velocità e memoria
- §10 · Cosa non cambia
- §11 · Domande aperte per Mattia
- §12 · Lavori
- §13 · Da sistemare nel primo lavoro di codice
- §14 · Decisioni di Mattia del 13/12

---

## §0 · Le parole nuove

- **CFD:** un contratto con il broker che segue il prezzo di uno strumento (EURUSD, oro, S&P 500) senza comprarlo
  davvero; long o short.
- **MetaTrader 5 (MT5):** il programma del broker. Python lo legge con il pacchetto `MetaTrader5`, solo sul PC Windows.
- **Lotto:** l'unità dei CFD. Su EURUSD 1 lotto = 100.000 euro; su US500 1 lotto = 1 volta l'indice.
- **Punto (MT5):** il passo più piccolo del prezzo (EURUSD 0,00001). Il **pip** resta quello di `engine/simboli.py`
  (EURUSD 0,0001 = 10 punti) e serve solo nel codice.
- **Swap:** il costo (o l'incasso) per tenere aperto un CFD alla chiusura della giornata del broker, le 17:00 di New
  York; un giorno a settimana vale tre notti. È il «funding» dei CFD.
- **Ora del server:** l'ora in cui MT5 scrive le barre (IC Markets: New York + 7 ore, `docs/10`).
- **Rollover:** il passaggio di giornata del broker, alle 17:00 di New York; lì lo spread si allarga (`docs/11`).

## §1 · Il profilo nella cella 1

**Come si fa.** Nella cella 1 i due campi `exchange` e `mercato` diventano uno solo, `profilo`, un menu:

```
profilo = "BINANCE_PERP"   # BINANCE_PERP, BINANCE_SPOT, BYBIT_PERP, BYBIT_SPOT, ICMARKETS_RAW
simboli = "BTC, ETH, XRP, SOL, ADA"   # vuoto = la lista di base del profilo
inizio = "2020-01-02"      # da quando prendere la storia (decisione 2 del 12/12)
timeframe, orizzonte, processi   # come oggi
```

Il campo `monete` si chiama `simboli` (vale per monete e CFD). Il nome intero di un simbolo è `PROFILO_NOME`: oggi
`BINANCE_PERP_BTCUSDT` (non cambia), domani `ICMARKETS_RAW_EURUSD`. Dal nome si sa il profilo, come oggi dal nome si
sanno exchange e mercato.

**Il file del profilo.** Uno per broker (o exchange) e tipo di conto, in `profili/<PROFILO>.json` nella radice del
repo: così Colab lo trova dopo il clone. Non contiene login né password. Dentro, per ogni voce, il valore, la fonte e
la data:

| voce | crypto (es. `BINANCE_PERP`) | MT5 (es. `ICMARKETS_RAW`) |
|---|---|---|
| da dove vengono i dati | ccxt, exchange `binanceusdm` | MT5, il server del conto |
| ora delle barre | UTC | regola del server, es. `A_US_DST (NY+7h)` |
| fine della giornata | 00:00 UTC | 17:00 New York |
| rollover (quarantena) | nessuno | 16:45–18:00 New York |
| volume comprato a mercato | sì su Binance, no su Bybit | no |
| costo di tenuta | funding (perpetual), nessuno (spot) | swap |
| solo long | no (perp), sì (spot) | no |
| lista di base | BTC, ETH, XRP, SOL, ADA | vedi §11, domanda 2 |
| per categoria | — | commissione per lotto per lato, leva massima retail |
| per simbolo | pip, passo, lotti, leva, commissione % per lato, spread = un passo | pip, contratto, cifre, passo e valore del passo, lotti (minimo, passo, massimo), valute (base, profitto, margine), swap long e short con modo e giorno triplo, tipo di calcolo, margine, spread = colonna dei dati, simbolo per il cambio in dollari |

Ogni campo ha un valore con fonte; quello che un mercato non prevede vale 0 con la nota «non previsto» (es. la
commissione per lotto sulle crypto, la commissione % sui CFD). Il notebook legge solo il file finito: non lo scrive e
non lo corregge (§8).

**Il crypto diventa un profilo come gli altri.** Anche `BINANCE_PERP`, `BINANCE_SPOT`, `BYBIT_PERP` e `BYBIT_SPOT`
hanno il loro file, scritto dallo stesso script (§8) con i valori che oggi stanno nelle tabelle (`COMMISSIONI` in
`engine/exchange.py`; `SIMBOLI_EXCHANGE`, `LOTTI_EXCHANGE`, `LEVA_EXCHANGE` in `engine/simboli.py`). La fabbrica legge
costi e specifiche solo dal file, per tutti i profili. Le tabelle restano dove sono: le usa il Lab, e sono la fonte del
file crypto.

**Il pip** resta fisso in `engine/simboli.py`, unica fonte (regola del progetto): per `ICMARKETS_RAW_EURUSD` si legge
la riga `EURUSD` di `SIMBOLI`. Un simbolo senza riga ferma lo script, con la riga pronta da aggiungere.

**La ricerca si porta dietro il suo profilo.** Quando la cella 1 crea una ricerca, copia il file del profilo nella
cartella della ricerca; le celle 2–9 leggono quella copia. Così una ricerca ripresa usa sempre gli stessi costi, anche
se il file del profilo è stato aggiornato nel frattempo. La config non cambia (nessun campo nuovo): con il crypto
stessa config, stessa impronta, stessa cartella.

**Cosa si riusa.** `vetrina_fabbrica.monete_da_testo` (diventa `simboli_da_testo`), `config.controlla_monete`,
`config.nome_lista`, `fabbrica/dati.imposta_mercato_crypto` (diventa `imposta_mercato(profilo)`, che chiama gli stessi
`imposta_rollover` e `imposta_giornata`).

**Cosa è nuovo.** `engine/profili.py`:

- `profili_disponibili() -> list[str]`: i nomi dei file in `profili/`.
- `leggi_profilo(nome: str, cartella=None) -> dict`: il file finito, controllato (campi tutti presenti); si ferma se
  manca qualcosa, con il campo e il comando dello script.
- `simbolo_intero(profilo: dict, corto: str) -> str`: «EURUSD» → `ICMARKETS_RAW_EURUSD`, «BTC» → `BINANCE_PERP_BTCUSDT`.
- `specifiche(symbol: str, profilo: dict) -> dict`: pip (da `simboli.pip_symbol`), contratto, cifre, passo, lotti,
  leva, categoria, valuta di profitto, simbolo del cambio.
- `imposta_mercato(profilo: dict) -> None`: rollover e giornata del profilo, in ogni processo.

**Come si collauda.** I file crypto hanno gli stessi valori delle tabelle (un test per campo); la cella 1 con
`profilo="BINANCE_PERP"` dà la stessa config, la stessa impronta e la stessa cartella di oggi; la foto
`foto_test/celle_5_8_9.pkl` è identica al bit.

**Cosa vede Mattia.** Nella cella 1 il menu `profilo` al posto di exchange e mercato, il campo `inizio`; in una sezione
chiusa «Profilo ICMARKETS_RAW, valori del 14/12/2026»: per simbolo il costo tipico di andata e ritorno in %, lo swap per
notte long e short in %, la leva massima.

## §2 · I dati

**Come si fa.** Sul profilo MT5 la cella 1, per ogni simbolo della lista (più i simboli che servono per il cambio in
dollari, §4):

1. si collega al terminale MT5 già aperto (come `scarica_dati.connetti`, senza credenziali stampate);
2. scarica le barre dal giorno scritto in `inizio` a oggi (`retrieve_candlestick_data_range`);
3. converte l'ora del server in UTC con la regola del profilo (`to_utc_index(df, regola, on_dst_gap="drop")`): nei
   cambi d'ora le barre che non esistono o sono doppie si tolgono (solo sui simboli aperti nel weekend, `docs/10`);
4. **sovrascrive** `dati/ICMARKETS_RAW_EURUSD_M15.csv` (decisione 1), con l'ora già in UTC e le colonne
   `Date,Open,High,Low,Close,Volume,spread`. Il file è diverso da `dati/EURUSD_M15.csv` del Lab (in ora del server), che
   non si tocca;
5. confronta con il file di prima e conta le barre del passato che il broker ha cambiato: una riga solo da leggere
   (come oggi «barre con prezzi diversi sull'exchange» sul crypto);
6. controlli di `docs/10` e `docs/11` (`scarica_dati.pause` e `controlla`): prima e ultima barra, pause regolari (la
   chiusura quotidiana di oro e indici), buchi oltre un'ora, quota di barre in quarantena. In una sezione chiusa
   «Controlli dei dati», una riga per simbolo; nessun controllo ferma la cella.

**Data d'inizio** (decisione 2). Se il broker ha meno storia, la cella lo dice: «USDCAD: il broker ha le barre M15 dal
02/01/2025». Se la prima barra è molto dopo `inizio` c'è anche il suggerimento di `scarica_dati.py`: in MT5 alzare
Strumenti → Opzioni → Grafici → «Barre max nel grafico». Con più simboli vale la regola di oggi: la ricerca parte dal
simbolo più vecchio, uno più giovane ha solo meno barre.

**Rollover e quarantena.** Il profilo MT5 accende la quarantena del rollover (16:45–18:00 New York,
`quarantena.ROLLOVER_DEFAULT`) e quella dopo un'interruzione (weekend, chiusure quotidiane, buchi): nessun segnale
nasce lì (`maschera_segnali_puliti`, come oggi). È la regola di `docs/11` e `docs/93`, già nel motore.

**Colab, o MT5 chiuso.** Il pacchetto `MetaTrader5` esiste solo su Windows. Su Colab, o sul PC con MT5 chiuso, la cella
usa l'ultimo CSV su Drive e lo dice: «MT5 non raggiungibile: uso i dati fino al 13/12/2026 21:45 UTC» (la stessa riga
di oggi quando l'exchange non risponde). Si ferma solo se il CSV non c'è.

**Nomi dei simboli** (decisione 3). Nell'Avvio, sul PC con MT5 aperto, una sezione chiusa «Simboli del broker (server
ICMarketsEU-Live, 1.840)» con nome, descrizione e gruppo (`symbols_get`). Se nella cella 1 si scrive un nome che il
broker non ha, la cella si ferma con i nomi vicini: «EURUSDX non c'è: forse EURUSD, EURUSD.a». Se il nome c'è nel
broker ma non nel file del profilo: «EURGBP non è nel profilo ICMARKETS_RAW: va aggiunto con lo script dei costi (§8)».

**Cosa si riusa.** Da `scarica_dati.py`: `connetti`, `scarica`, `pause`, `controlla` (passano in `engine/dati_mt5.py`
con timeframe e data come parametri; `scarica_dati.py` li importa da lì e stampa la stessa tabella di prima: modifica
non additiva, dichiarata). `engine/mt5_interaction.py` (`initialize_symbols`, `retrieve_candlestick_data_range`),
`engine/broker_tz_diagnostic.to_utc_index`, `engine/quarantena.quarantena`, `vetrina_fabbrica.aggiorna_dati` (la riga
che cambia, gli avvisi).

**Cosa è nuovo.** `engine/dati_mt5.py` (il pacchetto `MetaTrader5` si importa dentro le funzioni, così il modulo si
carica anche su Colab):

- `simboli_broker() -> pd.DataFrame | None`: nome, descrizione, gruppo; None se MT5 non risponde.
- `nomi_vicini(nome: str, nomi: list[str], quanti: int = 3) -> list[str]`: i nomi più simili (`difflib`).
- `scarica_mt5(nome_mt5: str, timeframe: str, da: str, regola_fuso: str) -> pd.DataFrame`: barre con indice UTC,
  colonne Open, High, Low, Close, Volume, spread.
- `aggiorna_mt5(symbol: str, timeframe: str, cartella, da: str, profilo: dict) -> dict`: come
  `vetrina_fabbrica.aggiorna_dati` (aggiornati, prima e ultima barra, fine, esito) più `barre_cambiate` e i controlli.
- `leggi_spread(percorso) -> pd.Series`: la colonna `spread` del CSV, in punti (`exchange.leggi_csv` resta com'è e
  legge le cinque colonne di sempre).

Funzioni MT5 ammesse, tutte di sola lettura: `initialize`, `account_info`, `symbols_get`, `symbol_info`,
`symbol_select` (mette il simbolo nella finestra «Market Watch»), `copy_rates_range`, `copy_ticks_range`,
`history_deals_get`, `shutdown`. Mai funzioni di ordine.

**Come si collauda.** Con un MT5 finto (un modulo con le stesse funzioni e barre scritte a mano), come oggi l'exchange
finto: la suite non va in rete e non chiede MT5. Test: ora del server → UTC nelle due settimane dei cambi d'ora;
sovrascrittura e conteggio delle barre cambiate; storia più corta di `inizio`; nomi vicini; senza `MetaTrader5` si
legge il CSV con l'avviso. Poi una prova vera di Mattia sul PC (§12, K3).

**Cosa vede Mattia.** La riga che cambia «Scarico EURUSD M15 da MT5…»; alla fine «Dati aggiornati al 13/12/2026 21:45
UTC, 5 simboli»; le sezioni chiuse «Controlli dei dati» e, nell'Avvio, «Simboli del broker».

**Fatto in K3 (14/12/2026).** Come scritto sopra, con `PEPPERSTONE_RAZOR` al posto di `ICMARKETS_RAW`.

- **Il nome dei file:** `dati/PEPPERSTONE_RAZOR_<SIMBOLO>_<TF>.csv` (es. `PEPPERSTONE_RAZOR_EURUSD_M15.csv`), ora in
  UTC, colonne `Date,Open,High,Low,Close,Volume,spread`. Ogni lancio della cella 1 lo riscrive tutto dal 2020 a oggi.
- **La storia vera del broker** (demo `PepperstoneUK-Demo`, prova del 14/12/2026, `inizio = "2020-01-02"`): la prima
  barra M15 è il 01/01/2020 alle 22:00 UTC per EURUSD, GBPUSD, USDJPY, NZDUSD e US500, alle 23:00 UTC per XAUUSD, NAS100
  e GER40. Il broker ha quindi tutta la storia chiesta; la ricerca parte dal 02/01/2020 22:00 UTC.
- **Quattro scelte del codice**, nessuna scarta strategie:
  1. i prezzi si arrotondano alle cifre del simbolo scritte nel profilo (MT5 dà `1.1221700000000001` per `1.12217`):
     senza, al rilancio tutte le barre risultavano «cambiate dal broker»;
  2. la cella usa MT5 solo se il terminale è sul server del profilo; su un altro server vale come «MT5 non
     raggiungibile» e si leggono i CSV di prima;
  3. se la prima barra arriva più di 7 giorni dopo `inizio`, la cella richiede le barre fino a 5 volte (MT5 scarica la
     storia dal server a pezzi); se la storia resta corta, l'avviso dice da quando ci sono le barre;
  4. MT5 si controlla prima di collegarsi (il processo `terminal64.exe`), così la cella non apre il terminale da sola.

## §3 · I pezzi e l'ATR giornaliero

**Oggi.** I tre pezzi (ricerca, selezione, cassaforte) finiscono all'ultima mezzanotte UTC chiusa; l'ATR è la media
delle ultime 5 giornate chiuse, con giornate da 00:00 a 00:00 UTC.

**La regola sola per tutti i profili:** *i pezzi finiscono alla fine dell'ultima giornata chiusa del profilo; l'ATR è
la media delle ultime 5 giornate chiuse del profilo.* Sul crypto la giornata finisce a mezzanotte UTC (come oggi); sul
broker alle 17:00 di New York, il rollover. La giornata è un dato del profilo, non un caso a parte.

- **Weekend.** Le giornate senza barre non esistono: `livelli.giorno_fx` conta solo le giornate con dati. Sul forex 5
  giornate chiuse = una settimana di mercato. La riapertura della domenica alle 17:00 di New York è l'inizio della
  giornata del lunedì, quindi non c'è una «domenica» corta (già così in `livelli._aperture_giorno_fx`).
- **Inizio.** È `inizio` della cella 1, o il primo inizio di giornata con i dati se viene dopo (oggi: la prima
  mezzanotte UTC con i dati). Esempio: con `inizio = "2020-01-02"` su IC Markets la ricerca parte giovedì 02/01/2020
  alle 17:00 di New York, cioè le 22:00 UTC.
- **Un trade che passa il weekend.** L'uscita a H barre conta le barre di mercato aperto: un trade entrato venerdì alle
  15:00 di New York con H = 21 barre M15 esce lunedì. Paga lo swap e subisce il salto del lunedì: è la regola.

**Cosa si riusa.** `livelli.imposta_giornata(GIORNATA_FX)`, `indicatori.atr_giornaliero_chiuso` (non cambia),
`config.inizio_dati` e `config.confini_standard` (invece di «mezzanotte UTC» chiedono a `livelli` l'inizio di giornata
attivo: sul crypto stesso calcolo, stesso risultato).

**Cosa non si può fare come è scritto: H4 e D1 sul broker.** Le barre H4 e D1 di MT5 partono dalle 17:00 di New York:
in UTC cambiano ora due volte l'anno (D1 alle 22:00 UTC d'inverno, alle 21:00 d'estate). La fabbrica conta le barre in
UTC a passo fisso (l'orologio comune della lista, il controllo dei confini in `confini_standard`): con quelle barre il
conto non torna e la cella si fermerebbe. Da M1 a H1 invece le barre partono a ore intere, uguali in UTC: nessun
problema. Quindi, così com'è, sul broker la fabbrica regge da M1 a H1 (domanda 5, §11).

**Come si collauda.** Test: su un forex finto la fine dei pezzi cade all'ultima 17:00 di New York chiusa, anche nella
settimana del cambio d'ora; l'ATR del lunedì usa le 5 giornate da lunedì a venerdì prima; sul crypto confini e ATR
identici a oggi.

**Cosa vede Mattia.** La tabella dei tre pezzi di oggi, con le date nell'ora UTC: «ricerca dal 02/01/2020 22:00».

**Fatto in K3 (14/12/2026).** `livelli.prima_giornata` e `livelli.ultima_giornata` danno il primo e l'ultimo inizio di
giornata (mezzanotte UTC o 17:00 di New York); `config.inizio_dati` e `config.confini_standard` le usano con la giornata
del profilo, che la cella 1 prende da `livelli.giornata_attiva()` dopo `imposta_mercato`. Senza giornata (le chiamate di
oggi e i collaudi I1–I4) vale la mezzanotte UTC: sul crypto confini e ATR restano identici. Sul profilo MT5 H4 e D1 si
fermano con il motivo (§14, decisione 5). Prova vera del 14/12/2026 su M15: ricerca dal 02/01/2020 22:00 al 29/07/2023
21:45, selezione fino al 30/07/2025 08:15, cassaforte fino al 13/12/2026 22:00 (UTC).

## §4 · I costi nei trade

**Un modello solo, quattro voci, per ogni profilo.** Ogni trade paga:

| voce | crypto | MT5 |
|---|---|---|
| 1 commissione in % del controvalore, per lato | taker, es. 0,05% | non prevista (0) |
| 2 commissione per lotto, per lato | non prevista (0) | dal file, per categoria |
| 3 spread, una volta per trade | un passo di prezzo, sempre | la colonna `spread` della barra |
| 4 tenuta | funding (perpetual) | swap |

Le voci 2 e 3 finiscono nella colonna dei costi per trade (`CostoExtraPips`, come oggi il passo); la 4 in
`FundingPips`. Sul crypto la voce 2 vale 0 e la 3 un passo a ogni barra: le operazioni restano le stesse, i numeri
identici al bit (sottrarre 0,0 lascia il numero com'è).

**La commissione per lotto in prezzo.** MT5 la dà in dollari (valuta del conto) per lotto per lato; il prezzo di un
simbolo è nella sua valuta di profitto. Per unità di contratto: commissione ÷ contratto ÷ (dollari per 1 unità della
valuta di profitto, al momento del lato).

- EURUSD, 3,50 $ per lotto per lato (esempio; il valore vero lo scrive lo script): 3,50 ÷ 100.000 = 0,000035 per lato,
  andata e ritorno 0,00007 = **0,7 pips**, cioè lo 0,0064% su 1,10.
- USDJPY (prezzo in yen) a 150: 3,50 $ = 525 yen; 525 ÷ 100.000 = 0,00525 per lato, andata e ritorno 0,0105 = **1,05
  pips**, lo 0,007% su 150.
- DE40 (prezzo in euro): con EURUSD a 1,08, 1 € = 1,08 $; i dollari si dividono per 1,08.

**Il cambio in dollari.** Per ogni valuta diversa dal dollaro lo script scrive nel file quale simbolo usare: `EURUSD`
per l'euro; `USDJPY` al contrario per lo yen (1 ÷ prezzo; per USDJPY stesso è il suo prezzo); per una valuta senza
`XXXUSD` il `USDXXX` al contrario. La cella 1 scarica anche questi simboli (non entrano nella ricerca). È il calcolo che
già fa `mm_adattatore._conversione`, che oggi legge `{valuta}USD_M15.csv`: legge il file del profilo, del timeframe
della lista.

**Lo spread dalla colonna dei dati.** Cosa contiene: le barre MT5 sono fatte sul prezzo **bid** (quello a cui si
vende) e il campo `spread` è lo spread in punti; la misura di `docs/11` dice che è lo **spread minimo della barra** (su
EURUSD Raw vale 0 nel 95,7% delle barre, 11–14 punti nelle barre del rollover). Quindi **sottostima** lo spread pagato:
poco nelle ore normali di un conto Raw (lo spread medio di EURUSD Raw è sotto il pip), di più su indici e oro e nelle
ore sottili. Come si usa, con le barre bid:

- il **long** compra all'ask = bid + spread: paga lo spread della **barra d'ingresso**;
- lo **short** ricompra all'ask: paga lo spread della **barra d'uscita** (con lo stop, la barra in cui esce).

Così ogni trade paga lo spread una volta, quando compra, e nel rollover paga quello largo da solo: il costo extra del
rollover di `docs/93` (`spread_rollover_pips`) non serve. Resta il limite noto di `docs/93`: lo stop dello short si
controlla sul bid, non sull'ask. Lo spread di ogni barra è il più alto fra la colonna e la mediana dello spread dei tick degli ultimi 20 giorni di
mercato, scritta nel file con la data (decisione di Mattia, domanda 4, §14): un pavimento che non scende sotto lo spread
tipico, mentre nel rollover vale la colonna.

**Lo swap.** MT5 dà, per simbolo: swap long, swap short, il modo e il giorno triplo. Regola: ogni 17:00 di New York
dal lunedì al venerdì è una «notte»; un trade la paga se è aperto in quell'istante (ingresso prima, uscita dopo o
nello stesso istante: la regola del funding). La notte del giorno triplo vale 3. Lo script traduce il modo in prezzo
per unità di contratto:

| modo MT5 | in prezzo per unità |
|---|---|
| in punti | swap × punto, con il prezzo di riferimento (vedi sotto) |
| in valuta (base, margine o del conto), per lotto | swap ÷ contratto, cambiato nella valuta di profitto |
| in interesse annuo | prezzo × tasso ÷ 360 |
| altri modi | lo script si ferma: «modo dello swap non previsto» |

Segno: in MT5 uno swap negativo si paga; in `FundingPips` + = pagato. Esempio (valori finti): EURUSD swap long −9,5
punti = 0,95 pips pagati a notte (0,0086% su 1,10); il mercoledì 2,85 pips. MT5 dà solo lo swap di oggi (decisione 5),
e si usa su tutta la storia.

**Lo swap in punti scala con il prezzo** (decisione di Mattia del 16/12/2026, incarico 100). Lo swap in punti (forex e
oro) è un importo fisso per unità, ma il prezzo cambia: sull'oro lo swap long di oggi a 4.411 $ è il 6,3% l'anno, ai
prezzi del 2020–2022 (circa 1.800 $) sarebbe il 15,6%. La regola, una per tutti i simboli in punti: lo swap di oggi
vale come frazione del **prezzo del giorno in cui lo script l'ha letto** (`prezzo_riferimento`, la media di bid e ask
di `symbol_info_tick`, scritta nel campo `swap` con la data), e si applica al prezzo di ogni notte:

    swap della notte = prezzo della notte × (swap del profilo ÷ prezzo di riferimento) × (3 il giorno triplo)

Il prezzo della notte è quello del modo «interesse»: l'apertura della prima barra che inizia nella notte o dopo. Al
prezzo di riferimento il numero è quello di oggi. Esempio: oro, swap long 0,7581, riferimento 4.411, notte a 1.800 →
0,3094 $ per oncia. Il modo «interesse» (indici) scalava già con il prezzo e non cambia; le crypto (funding) neanche.
Senza `prezzo_riferimento` (o con un valore che non è un numero sopra zero) la cella si ferma: «rilancia lo script dei
costi». Resta un'approssimazione: i tassi del passato erano diversi da quelli di oggi.

Il giorno esatto del triplo e la notte del venerdì si ricontrollano nello script su un deal con
swap, se c'è.

**Il consiglio del revisore: lo swap in `FundingPips`.** Lo valuto **sì**: costo pagato, costo massimo (`docs/94`),
curva «senza costi», verifica dei trade e money management leggono già quella colonna, e il money management la
tiene fuori dal rischio (si conosce solo a trade chiuso). Una strada sola, nessun pezzo nuovo a valle. Cambia solo il
modo di riempirla: oggi il funding è un tasso uguale e opposto per long e short (chi è long paga, chi è short incassa);
lo swap ha due valori diversi (spesso pagano tutti e due). La tabella della tenuta avrà quindi una colonna per lato:
per il funding long = + importo, short = − importo (lo stesso numero di oggi: cambiare segno a una somma è esatto); per
lo swap i due valori del file. Nel notebook la colonna si chiama «funding / swap».

**Cosa si riusa.** `exchange._importi_funding`, `funding_per_trade`, `aggiungi_funding`, `funding_avanti` (per lato);
`exchange.aggiungi_spread_passo` (un valore per trade invece di uno fisso); `valutatore.Costi`, `netti_pips`,
`trade_completi`; `classifica._a_orizzonte` e `base_moneta` (costo accanto nella cella 1 e nella curva della 2);
`quarantena_trade.costo_extra_pips` (rollover spento, come oggi nella fabbrica); `metriche.pips_per_trade` e
`bp_per_trade` (non cambiano).

**Cosa è nuovo,** in `engine/profili.py`:

- `costi_profilo(profilo: dict, symbol: str, df: pd.DataFrame, cartella) -> dict`: il dizionario dei costi di oggi
  (commission, pip_size, cash) più `spread_barre` (lo spread di ogni barra in pips), `commissione_lotto_pips` (andata e
  ritorno, trade per trade dal cambio) e `tenuta` (la tabella delle notti o del funding, con una colonna per lato).
- `tabella_swap(df: pd.DataFrame, specifiche: dict, cambi: pd.Series | None) -> pd.DataFrame`: le notti dentro le
  barre, con l'importo long e short in prezzo (+ = pagato).
- `in_dollari(valuta: str, profilo: dict, cartella, timeframe: str) -> pd.Series | None`: i dollari per 1 unità della
  valuta, barra per barra (None per USD e USDT).

**Come si collauda.** Trade scritti a mano: un long EURUSD aperto alle 16:00 di New York di mercoledì e chiuso giovedì
alle 10:00 paga tre notti; uno short paga lo spread della barra d'uscita; USDJPY e DE40 con il cambio fatto a mano;
uno swap positivo riduce il costo pagato; costo massimo = EV netto + costo pagato anche con lo swap. Sul crypto:
funding per lato = `funding_per_trade` di oggi e netti identici al bit (foto).

**Cosa vede Mattia.** Le stesse colonne e righe di oggi; nei testi «funding / swap» al posto di «funding» e «spread» al
posto di «passo»; nel glossario le voci CFD, lotto, swap.

**Fatto in K4 (15/12/2026).** Come scritto sopra, con queste differenze:

- **Le chiavi nuove solo se servono.** Il dizionario dei costi (`profili.costi_profilo`, che ora riceve anche
  `cartella` e `timeframe`) ha `commissione_lotto_pips` solo se la commissione per lotto non è 0, `spread_serie` solo
  con i dati da MT5, `swap` solo con la tenuta «swap»: lo stesso schema del funding. Sul crypto il dizionario resta
  quello di prima, che va anche ai motori del Lab.
- **La commissione per lotto** sta in `CostoExtraPips` (`exchange.aggiungi_commissione_lotto`): quella della barra
  d'ingresso più quella della barra d'uscita, ognuna con il cambio di quella barra. Il cambio è il Close dell'ultima
  barra del simbolo del cambio (`profili.in_dollari`; USDJPY al contrario per lo yen, EURUSD per GER40).
- **Lo spread:** il più alto fra la colonna e il pavimento `spread_passi` del file, per il passo. Nella classifica
  (cella 1) e nella curva (cella 2) il costo accanto è per lato: il long paga lo spread della barra dell'evento, lo
  short quello della barra all'H. Sul crypto i due numeri sono gli stessi di prima.
- **`tabella_swap(df, swap)`, senza `cambi`:** lo script dei costi (K2) scrive solo i modi «punti» e «interesse», già
  in prezzo; il modo «interesse» usa l'Open della prima barra dalla notte in poi (dal 16/12, incarico 100, anche il
  modo «punti», con il prezzo di riferimento: vedi sopra). Un altro modo ferma la cella («modo
  dello swap non previsto»).
- **Un costo che manca ferma la cella con il motivo:** commissione per lotto della categoria, pavimento dello spread,
  swap, il CSV del cambio.
- **Il costo tipico** nella sezione chiusa del profilo (cella 1) comprende la commissione per lotto (con il cambio
  mediano) e il pavimento dello spread, in %.
- Via la guardia di K3 (`FERMO_K4`): sul profilo MT5 la cella 1 va fino alla classifica, come sul crypto.
- Collaudi: `test_costi_cfd.py` (trade scritti a mano: commissione con il cambio, spread per lato, notti e giorno
  triplo, valutatore uguale al motore, costo massimo con lo swap, valori mancanti, money management).

## §5 · Il volume

MT5 dà il **volume dei tick** (quante volte il prezzo è cambiato nella barra), non il volume scambiato né il volume
comprato a mercato. Come oggi su Bybit:

- **Escono**, con il motivo «il broker MT5 non dà il volume comprato a mercato», i 10 filtri di flusso:
  `FLUSSO_SBIL_BASSO`, `_MEDIO`, `_ALTO`, `FLUSSO_PCT_BASSO`, `_MEDIO`, `_ALTO`, `FLUSSO_ACCORDO_SI`, `_NO`,
  `FLUSSO_ASSORB_ALTO`, `_BASSO`. Nella cella 1 stanno nella sezione chiusa dei blocchi tolti.
- **Il ML** resta: le sue 16 colonne di flusso sono vuote (come su Bybit) e il modello impara dai 40 filtri sì/no e dal
  trigger.
- **Trigger sul volume comprato:** nessuno nel catalogo né fra i generati, quindi nessun trigger esce.
- **Restano**, sul volume dei tick, i blocchi che leggono la colonna `Volume`. Elenco esatto del lavoro K3 (config
  M15 sul profilo `PEPPERSTONE_RAZOR`; trovato cambiando solo il volume di EURUSD e guardando quali segnali cambiano):
  - 8 trigger del catalogo: E25 (canale adattivo con PVO), E26 (Supertrend con Intraday Intensity), E27 (figure VSA),
    E28 (VFI che passa lo zero), E31 (Triple Screen di Elder), E32 (AlgoXplorer careful), E34 (VSA trend following),
    E51 (esaurimento su volume);
  - 6 filtri: F3_VOLUME_ABOVE_AVG, VFI_SIGN, F29_RVOL_LOW, ALGOX_STATE, VWAP_GAP_WIDENING, VWAP_SESSION_CLOSE;
  - i 1.492 trigger generati (le 112 ricette di `generati_v1.json` usano tutte `v` o `sv`).

  E35 (VSA stop and reverse) ed E52 (area di rumore) non leggono il volume. Sugli altri timeframe l'elenco è lo stesso,
  meno i blocchi che lì non esistono. Sul forex il volume dei tick è la misura d'attività che usano tutti.

**Cosa si riusa.** `config.blocchi_esclusi` (il motivo viene dal profilo: «Bybit non dà…», «il broker MT5 non dà…»),
`config.soglie_flusso` (non si chiama senza volume comprato, come su Bybit).
**Come si collauda.** Sul profilo MT5 i 10 filtri escono con il motivo; il ML gira con le colonne vuote.
**Cosa vede Mattia.** Nella sezione chiusa «Blocchi tolti» i 10 filtri con il motivo, come su Bybit.

## §6 · La lista di simboli

Come la lista di monete di oggi: la stessa regola su tutti i simboli, le stesse date, i trade di tutti in un elenco
solo, l'orologio comune che allinea per ora; un simbolo con meno storia ha solo meno barre. Un profilo per cella 1:
non si mescolano crypto da exchange e CFD.

**Mercati con orari diversi** (es. EURUSD aperto 24 ore su 5 giorni, DE40 con la notte chiusa). La regola più semplice:
**nessuna regola in più.** Un simbolo, quando il suo mercato è chiuso, non ha barre, come una moneta più giovane non ha
le barre di prima: l'orologio comune lo regge già. Giornata, rollover e ATR sono quelli del profilo, uguali per tutti.
Una lista mista mescola però costi diversi (lo spread e lo swap degli indici sono diversi da quelli del forex) e
comportamenti diversi; se la ricerca su una lista mista sia utile lo decide Mattia (domanda 3, §11).

**Cosa vede Mattia.** La tabella dei pezzi con le barre di ogni simbolo: su EURUSD M15 circa 175.000 barre fra
2020 e 2026, su DE40 meno.

## §7 · Celle 7–9: money management e buy & hold

**Money management** (cella 8, `mm_adattatore.tabella_trade` e `money_management`). Il calcolo dei lotti resta quello
di oggi; cambia solo da dove arrivano i numeri, tutti dal profilo:

- **valore del pip per lotto** = contratto × pip × dollari per unità della valuta di profitto (EURUSD 100.000 × 0,0001
  = 10 $; USDJPY a 150: 100.000 × 0,01 ÷ 150 = 6,67 $; DE40: 1 × 1 × 1,08 = 1,08 $). È `montecarlo.valore_pip_lotto` e
  `mm_adattatore._conversione`, già fatti;
- **lotti**: minimo, passo e massimo letti da MT5;
- **leva massima retail della categoria**, dal file, con la fonte (Consob, delibera 20976 del 2019, che riprende i
  limiti ESMA): 30 coppie principali (fra USD, EUR, JPY, GBP, CAD, CHF), 20 altre coppie, oro e indici principali, 10
  altre materie prime e altri indici, 2 crypto. Il campo `leva` della cella 8 resta: 0 = la massima di ogni simbolo.
- Il testo del campo `leva` diventa: «0 = la massima concessa in Italia per lo strumento (perpetual 2, spot 1; CFD:
  30 coppie principali, 20 altre coppie, oro e indici principali, 10 altre materie prime e indici)».

**Limite da sapere: leve diverse nello stesso conto.** Oggi il tetto è «nozionale del trade ≤ capitale × leva del trade
− nozionale già aperto». Con una leva sola (le crypto) è esatto. Con categorie diverse (EURUSD a 30 e oro a 20 aperti
insieme) il margine vero è «somma di nozionale ÷ leva ≤ capitale»: il tetto di oggi sbaglia di poco, in un verso o
nell'altro, solo quando le posizioni si sovrappongono e il tetto interviene (la cella 8 dice già quanti trade «toccati
dalla leva»). Domanda 6, §11.

**Buy & hold nella cella 8.** Oggi: il capitale diviso fra i simboli, comprati al primo trade fuori campione e tenuti,
solo prezzi, senza costi né funding. Sui CFD:

- sugli **indici** ha senso: è quanto avrebbe reso tenere l'indice (senza lo swap, che su un CFD tenuto per anni
  costerebbe parecchio);
- sul **forex** dice poco: «comprare EURUSD» è una scommessa sull'euro, non un investimento di riferimento.

Opzioni e consiglio nella domanda 7 (§11).

**Tutto in %:** rendimenti, drawdown, rischio dei trade, costo pagato e costo massimo come oggi; i dollari solo per il
capitale e lo stress test, come oggi; i pips restano nel codice (lotti per il live, script dei costi).

**Cosa è nuovo.** Le funzioni del money management ricevono le specifiche del profilo (`profili.specifiche`) con un
parametro facoltativo; il Lab le chiama senza, e resta com'è.
**Come si collauda.** Valore del pip e lotti di EURUSD, USDJPY e DE40 fatti a mano; leva per categoria; sul crypto la
cella 8 identica al bit (foto).

**Fatto in K4 (15/12/2026).** Come scritto sopra:

- `mm_adattatore.limiti_symbol` e `tabella_trade` hanno il parametro facoltativo `specifiche` (`profili.specifiche`
  più la serie dei dollari del profilo): contratto, lotti, leva della categoria e cambio vengono dal profilo; il Lab le
  chiama senza e resta com'è.
- **La leva:** `leva = 0` vuol dire la massima di ogni simbolo; un numero vale per tutti e deve stare fra 1 e la
  massima di ogni simbolo della lista (se no la cella si ferma dicendo quale). Ogni trade porta la leva del suo
  simbolo (colonna `lotto_leva` della tabella del MM, solo quando le leve della lista sono diverse: sul crypto la
  tabella resta identica). Il tetto è quello di oggi (decisione 6).
- Lo stress test dà i lotti anche per i simboli non in dollari (con il cambio dell'ultima barra).
- Buy & hold: la stessa linea, con la scritta «solo prezzi (senza funding né swap)» (decisione 7).

## §8 · Lo script dei costi

**Dove sta e cosa fa.** `compila_profilo.py` nella radice del repo, accanto a `scarica_dati.py`. Legge due cose e
scrive il file finito:

1. **i valori a mano**, in `profili/<PROFILO>_a_mano.json`, scritti da revisore e Claude Code, ognuno con fonte e data:
   broker, server, tipo di conto, valuta del conto, la lista di base, per categoria la commissione per lotto per lato e
   la leva massima retail, l'elenco degli indici principali ESMA, i simboli da compilare con la loro categoria;
2. **i valori di MT5** (`symbol_info`, sola lettura), per simbolo: contratto, cifre, passo e valore del passo, lotti,
   valute, swap long e short, modo, giorno triplo, tipo di calcolo, margine; il simbolo del cambio in dollari;
3. **i valori dai dati**: un anno di barre M15 dei simboli forex per la diagnosi del fuso
   (`broker_tz_diagnostic.diagnose_broker_offset`) e le pause tipiche di ogni simbolo (gli orari);
4. **il controllo della commissione** su un deal vero dello storico del conto (`history_deals_get`): commissione del
   deal ÷ volume = commissione per lotto per lato; se c'è e non torna con quella a mano, si ferma; se non c'è un deal,
   lo scrive («nessun deal da controllare») e va avanti.

Sui profili crypto lo stesso script legge le tabelle di `engine/exchange.py` e `engine/simboli.py` invece di MT5: stesso
file, stessi controlli.

**Quando si ferma.** Se un campo manca o vale «non so», se un modo dello swap non è previsto, se un simbolo non ha la
riga del pip in `engine/simboli.py` (stampa la riga pronta), se la categoria di un simbolo non si capisce, se la
commissione del deal non torna. Si ferma **lo script**, non il notebook: stampa il campo e cosa scrivere, e non tocca
il file finito di prima. I campi che un mercato non prevede (la commissione % sui CFD, lo swap sullo spot) li mette lo
script a 0 con la nota «non previsto».

**Come si lancia** (sul PC, Windows; lavoro K2, 14/12/2026):

1. Apri MetaTrader 5 di Pepperstone e accedi al conto Razor del file a mano (`profili/PEPPERSTONE_RAZOR_a_mano.json`:
   server `PepperstoneUK-Demo`, conto in USD). Per il controllo della commissione serve almeno un trade chiuso (anche
   demo).
2. In VS Code: menu Terminale → Nuovo terminale. Scrivi e premi Invio:
   `python compila_profilo.py PEPPERSTONE_RAZOR`
3. Cosa vedi: una riga per simbolo («EURUSD: letto da MT5, contratto 100.000, 5 cifre, lotti 0,01–100, swap -7,61 /
   1,99 punti, triplo mercoledì, spread mediano 0,0 punti, leva 30, pausa tipica nessuna»), il fuso («Fuso del server:
   A_US_DST (NY+7h), match EURUSD 96,2%, …»), il controllo («Commissione forex: deal EURUSD del 14/12/2026, 1,00 lotti,
   3,50 $ per lotto per lato: torna»), la tabella dei costi tipici in % e alla fine **«PROFILO SCRITTO:
   profili/PEPPERSTONE_RAZOR.json, 8 simboli, valori del 14/12/2026»**. Se vedi **«FERMO:»** con l'elenco dei campi,
   copialo a Claude Code. Al primo giro MT5 scarica tick e barre (circa un minuto); dopo bastano una decina di secondi.
4. Il file finito va su GitHub con una PR (così Colab lo vede); in «Files changed» si vede ogni valore cambiato.

Lo stesso comando con un profilo crypto (`python compila_profilo.py BINANCE_PERP`) riscrive il file dalle tabelle di
oggi, identico a quello di `python -m engine.profili`.

Claude Code può lanciarlo lui, con MT5 aperto sul PC.

**Come si ricontrolla.** Il file ha la data di ogni valore; la cella 1 la mostra nella sezione chiusa del profilo.
Rilanciare lo script aggiorna swap e specifiche (lo swap cambia spesso: si rilancia quando Mattia vuole); le ricerche
già fatte tengono la loro copia (§1).

**Cosa è nuovo.** `compila_profilo.py` con `main()`, `leggi_a_mano(percorso) -> dict`, `da_mt5(nomi) -> dict`,
`controlla_commissione(simboli, a_mano) -> dict`, `diagnosi_fuso(nomi_forex) -> dict`, `campi_mancanti(profilo) ->
list[str]`, `scrivi_profilo(profilo, percorso) -> None`.
**Come si collauda.** Con l'MT5 finto: un campo «non so» ferma lo script e lascia intatto il file di prima; i quattro
modi dello swap tradotti a mano; il controllo del deal che torna e che non torna; i file crypto uguali alle tabelle.

## §9 · Velocità e memoria

Stime da misurare nel lavoro K3 (oggi MT5 non è stato lanciato).

- **Cella 1, download MT5** di 5 simboli M15 dal 2020 (circa 175.000 barre l'uno) più 1–2 simboli per il cambio: se il
  terminale ha già la storia in casa, pochi secondi a simbolo, **circa mezzo minuto in tutto**, compresi conversione in
  UTC, scrittura dei CSV e controlli. La prima volta il terminale scarica la storia dal server: qualche minuto a
  simbolo.
- **Ricerca:** il tempo va con le barre (`stima_minuti`). Il forex M15 ha circa 175.000 barre dal 2020 contro le circa
  245.000 di una moneta 24 ore su 7: **circa il 30% in meno** della stessa ricerca sulle 5 monete; con gli indici
  ancora meno. Lo swap costa meno del funding (una notte al giorno contro tre liquidazioni).
- **Memoria:** anch'essa con le barre, circa il 70% di oggi a parità di simboli; la colonna dello spread aggiunge un
  numero per barra (1,4 MB a simbolo).

## §10 · Cosa non cambia

- **Con un profilo crypto i numeri restano identici al bit:** la foto `foto_test/celle_5_8_9.pkl` identica a ogni
  lavoro; la scheda `.json` cambia solo in «software»; config, impronte e cartelle delle ricerche uguali.
- **Il Lab resta com'è** (in `archivio/`, sospeso): `vetrina.carica_storico`, `vetrina.costi_storico`,
  `SPREAD_LISTINO_PIPS`, le tabelle di `engine/simboli.py`, i CSV `dati/EURUSD_M15.csv` in ora del server.
  `scarica_dati.py` fa lo stesso lavoro di prima.
- Le regole della fabbrica (blocchi, selezione, cassaforte, ML, schede) non cambiano: non si aggiunge nessun controllo
  che scarta strategie.

## §11 · Domande aperte per Mattia

1. **Il tipo di conto IC Markets.** A) **Raw Spread** (consiglio): commissione fissa per lotto (verificabile su un
   deal), spread vicino a quello del mercato; la colonna dei dati sottostima poco, perché la gran parte del costo è la
   commissione, nota al centesimo. B) Standard: nessuna commissione, spread più largo (circa +0,7–1 pip su EURUSD); il
   costo sta tutto nello spread, cioè proprio nella parte che la colonna sottostima. In tutti e due i casi i dati vanno
   scaricati da un conto dello stesso tipo e della stessa società (per l'Italia IC Markets (EU), server
   `ICMarketsEU`).
2. **I primi simboli da provare.** Consiglio: **EURUSD, GBPUSD, USDJPY, NZDUSD, XAUUSD** come prima lista (5 come le
   monete; stessi orari, quasi 24 ore su 5 giorni; hanno già il pip in `engine/simboli.py` e la storia M15 dal 2020
   verificata in `docs/10`; USDJPY collauda il cambio dello yen). Poi una seconda lista di indici: US500, USTEC, DE40
   (DE40 collauda il cambio dell'euro).
3. **Mercati con orari diversi in una lista.** A) **nessuna regola in più** (consiglio): un simbolo chiuso non ha barre,
   come oggi una moneta più giovane. B) Liste solo della stessa categoria (forex con forex, indici con indici): un
   controllo in più che ferma la cella.
4. **Lo spread.** A) La colonna dei dati com'è: è il minimo della barra, quindi un limite inferiore (dichiarato). B)
   **Il più alto fra la colonna e la mediana dello spread di oggi**, misurata dallo script sui tick degli ultimi 20 giorni
   di mercato (`copy_ticks_range`; la mediana e non la media, perché la media conta due volte il rollover, che la colonna
   vede già), scritto nel file con la data (consiglio): un costo che non scende mai sotto quello
   tipico, e che sale da solo quando la colonna vede un allargamento (rollover, marzo 2020). Cosa può scartare: le
   strategie che vivono solo grazie allo spread minimo.
5. **H4 e D1 sul broker** (§3). Così com'è, sul broker la fabbrica regge da M1 a H1. A) **Va bene così** (consiglio: il
   lavoro è intraday, 1–8 ore); il menu del timeframe resta quello di oggi e, con un profilo MT5, H4 e D1 si fermano
   con il motivo. B) Servono anche H4 e D1: un lavoro a parte, da studiare.
6. **La leva con categorie diverse nello stesso conto** (§7). A) **Il tetto di oggi** (consiglio: nessun cambio, esatto
   con una categoria sola, e la cella 8 dice quanti trade tocca). B) Il margine esatto (somma di nozionale ÷ leva ≤
   capitale): un cambio nel motore del money management, da collaudare contro la foto.
7. **Il buy & hold della cella 8 sui CFD.** A) **La stessa linea per tutti**, solo prezzi, con la legenda «buy & hold,
   solo prezzi (senza funding né swap)» (consiglio: una strada sola; sugli indici è il riferimento giusto, sul forex si
   legge come il movimento della coppia). B) Niente linea sui profili MT5. C) La linea con lo swap pagato (il costo
   vero di tenere un CFD): un calcolo in più.
8. **Il nome del notebook.** A) **Resta `Fabbrica_Strategie_Crypto.ipynb`** (consiglio: il link di Colab e le note non
   cambiano); cambia solo il titolo in testa, «Fabbrica di strategie». B) Rinominarlo `Fabbrica_Strategie.ipynb`.

## §12 · Lavori

In ordine, un ramo e una PR ciascuno, con la suite completa (`PYTHONIOENCODING=utf-8 python suite_rapida.py --tutte`,
circa 28 minuti) e la foto identica al bit. Tempi stimati di lavoro di Claude Code, suite esclusa.

| lavoro | cosa | file toccati | tempo |
|---|---|---|---|
| **K1** profilo per il crypto | i 4 file crypto e `engine/profili.py`; la fabbrica legge costi e specifiche dal profilo; la copia del profilo nella ricerca; cella 1 con `profilo`, `simboli`, `inizio`; spread per barra e tenuta per lato (sul crypto: un passo e il funding di oggi); le correzioni di §13 | `profili/BINANCE_*.json`, `profili/BYBIT_*.json`, `engine/profili.py`, `engine/fabbrica/dati.py`, `valutatore.py`, `classifica.py`, `ricerca.py`, `config.py`, `sessione.py`, `engine/exchange.py` (per lato, additivo), `engine/vetrina_fabbrica.py`, notebook (Avvio e cella 1), test | 5–6 ore |
| **K2** lo script dei costi | `compila_profilo.py`, MT5 finto per i test, `profili/ICMARKETS_RAW_a_mano.json` con le fonti; poi Mattia (o Claude Code) lo lancia sul PC e il file finito entra nella PR | `compila_profilo.py`, `profili/ICMARKETS_*`, `engine/simboli.py` (solo righe nuove, se servono), test | 3–4 ore |
| **K3** i dati MT5, la giornata, il volume | `engine/dati_mt5.py`; download e sovrascrittura nella cella 1; UTC, quarantena, controlli; giornata delle 17:00 di New York per pezzi e ATR; H4 e D1 come deciso (domanda 5); filtri di flusso fuori con il motivo; elenco dei simboli nell'Avvio e nomi vicini; `MetaTrader5` nelle versioni dell'Avvio (solo sul PC); prova vera di Mattia sulla cella 1 | `engine/dati_mt5.py`, `scarica_dati.py` (importa le funzioni spostate), `engine/fabbrica/config.py`, `blocchi.py`, `dati.py`, `engine/vetrina_fabbrica.py`, notebook, test | 4–5 ore |
| **K4** i costi CFD nei trade e il money management | commissione per lotto con il cambio, spread dalla colonna (domanda 4), swap in `FundingPips`; costo accanto in cella 1 e 2; MM con lotti, valore del pip e leva della categoria; buy & hold (domanda 7) | `engine/profili.py`, `engine/exchange.py`, `engine/mm_adattatore.py` (parametro facoltativo), `engine/fabbrica/valutatore.py`, `classifica.py`, `sessione.py`, `ml.py`, `engine/vetrina_fabbrica.py`, test | 5–7 ore |
| **K5** testi e documenti | glossario (CFD, lotto, swap, ora del server), markdown delle celle 1, 2 e 8, titolo del notebook; `docs/81_FABBRICA_STRATEGIE.md`; `docs/00`, e le righe di `CLAUDE.md` sul perimetro (solo crypto → crypto e CFD MT5) e sui dati (oggi «solo con
scarica_dati_crypto.py») con il via di Mattia; poi la prima ricerca vera di Mattia sulla lista della domanda 2 | notebook, `docs/81_FABBRICA_STRATEGIE.md`, `docs/00_SCOPO_E_STATO.md`, `CLAUDE.md` | 2 ore |

## §13 · Da sistemare nel primo lavoro di codice

Decisione di Mattia del 13/12; vanno in K1.

- **L'avviso dell'Avvio.** `vetrina_fabbrica.cartella_dati_pc` mostra la riga di `vetrina.cartella_dati_avvio` «In
  dati/ ci sono N file più recenti di quelli su Drive (…). Per copiarli accendi copia_su_drive e riesegui l'Avvio», ma
  la fabbrica non ha `copia_su_drive`. Nella fabbrica la seconda frase diventa: «La fabbrica legge quelli su Drive: se
  ti servono i più recenti, copiali a mano da dati/ nella cartella di Drive.» Il Lab resta com'è (la riga si riscrive
  in `cartella_dati_pc`, non in `cartella_dati_avvio`).
- **`docs/00`** dice ancora «PR in bozza» per il lavoro J (costo massimo, in main con la PR #143). Lo stesso vale per
  il portafoglio nella cella 8 (PR #140) e per la pulizia del notebook, lavoro I (PR #142), già in main; e il
  «Prossimo passo» parla ancora del merge della PR #140.

## §14 · Decisioni di Mattia del 13/12

Le otto domande di §11 sono decise come il consiglio, tranne la 4, con una correzione. Il prossimo lavoro è K1.

1. **Tipo di conto:** **Pepperstone Razor, conto in USD**, profilo `PEPPERSTONE_RAZOR` (decisione del 14/12, al posto
   di IC Markets Raw Spread). Collaudo sul demo, server `PepperstoneUK-Demo` (società inglese). Commissione su forex e
   oro (XAUUSD): 3,50 $ per lotto per lato (sito Pepperstone, 14/12/2026); confermata da un trade demo da 1 lotto su
   EURUSD del 14/12: −7,00 $ andata e ritorno. Nessuna commissione su indici. Nomi del broker per la seconda lista:
   US500, **NAS100** (= USTEC), **GER40** (= DE40). Un conto vero dall'Italia sarà di solito Pepperstone EU (altro
   server): si rilancia lo script. Dove `docs/95` dice `ICMARKETS_RAW` vale `PEPPERSTONE_RAZOR`.
2. **Primi simboli:** EURUSD, GBPUSD, USDJPY, NZDUSD, XAUUSD; poi US500, USTEC, DE40.
3. **Orari diversi in una lista:** nessuna regola in più.
4. **Spread:** il più alto fra la colonna dei dati e la **mediana** (non la media) dello spread dei tick degli ultimi 20
   giorni di mercato, scritta nel file con la data. La media conterebbe due volte il rollover, che la colonna vede già.
5. **H4 e D1:** sui CFD solo da M1 a H1; H4 e D1 si fermano con il motivo.
6. **Leva con categorie diverse:** il tetto di oggi.
7. **Buy & hold:** la stessa linea per tutti, con la scritta «solo prezzi (senza funding né swap)».
8. **Notebook:** resta `Fabbrica_Strategie_Crypto.ipynb`; cambia il titolo in testa.

Due aggiunte:

- **K4, un conteggio nel collaudo.** Si conta una volta quanti stop degli short sarebbero scattati controllando l'ask
  (High + spread) invece del bid. Solo nel resoconto del lavoro; niente nel notebook, niente nel motore.
- **Cella 1, il profilo cambiato.** Se il file del profilo è cambiato dopo la copia salvata nella ricerca, una riga di
  avviso («il profilo è cambiato dal 14/12/2026: questa ricerca usa la copia salvata»). Non ferma niente.
- **Ricerche fatte prima di K1** (senza copia del profilo): alla prima apertura la copia si scrive dal profilo attuale;
  poi vale la copia. Una regola sola: «se la copia manca si scrive, se c'è si usa».
