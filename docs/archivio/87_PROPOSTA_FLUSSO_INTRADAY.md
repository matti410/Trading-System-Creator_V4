# 87 · Proposta: flusso degli scambi e intraday senza limite di durata

**Stato: decisa e unita (PR #128, 05/12); aggiornata il 05/12 dopo la Fase A (`86` decisioni 11 e 12).** **Data:** 5 dicembre 2026.
**Risponde a:** `docs/86_INCARICO_FLUSSO_INTRADAY.md` (lavoro grande). Solo testo, nessun codice. Le decisioni di `86` §2
sono prese e qui non si riaprono. La prima revisione non ha rilievi bloccanti; Mattia ha deciso il 05/12 (§8). La
Fase A è fatta (§6.1); dopo la Fase A Mattia ha cambiato la regola del funding nella rosa (§4, regola 4).

**Indice:** §0 In breve · §1 Cosa ho verificato nel codice e sull'exchange · §2 Lavoro 1, il volume comprato a mercato ·
§3 Lavoro 2, le colonne di flusso · §4 Lavoro 3, funding e 8 orizzonti nella rosa · §5 Lavoro 4, il flusso nella
fabbrica e nel ML · §6 Il metodo delle misure, Fase A e Fase B · §7 Ordine e tempi di lavoro · §8 Le decisioni di
Mattia · §9 Cosa ho letto

I numeri sui dati veri qui sono solo dimensioni del lavoro e collaudi, non un verdetto (`docs/00`).

---

## §0 · In breve

Ogni passo in una frase.

| passo | in una frase | quando |
|---|---|---|
| **Fase A** | uno script fuori dal repo misura la rosa netta, funding compreso, su M15, M30, H1 e H2 a 8 orizzonti, sul solo pezzo di ricerca | subito, dopo il via |
| **Lavoro 1** | la stessa chiamata di oggi all'exchange scarica anche il volume comprato a mercato e lo scrive come colonna in più nel CSV delle candele | dopo il via |
| **Lavoro 2** | una funzione calcola, dal volume comprato, le colonne di flusso di ogni barra guardando solo indietro | dopo il lavoro 1 |
| **Fase B** | uno script fuori dal repo misura le 36 configurazioni del flusso, lordo poi netto, a 8 orizzonti, contro il gemello a ingresso casuale | dopo i lavori 1–2 |
| **Lavoro 3** | la rosa della fabbrica conta il funding reale di ogni evento, con la funzione del valutatore, e misura 8 orizzonti invece di 3 | dopo la Fase A |
| **Lavoro 4** | il flusso entra nella fabbrica come 36 trigger a terzili (e, dopo la Fase B, 10 filtri) e nel ML come colonne continue | dopo la Fase B e il via di Mattia |

Il Lab e la Grid Search non cambiano in nessun numero: l'unica cosa che vedono è il primo scaricamento, più lungo, nel
lavoro 1.

---

## §1 · Cosa ho verificato nel codice e sull'exchange

In sola lettura, il 05/12. Sull'exchange solo `fetch_ohlcv` (funzione ammessa da `CLAUDE.md`), poche richieste,
nessuna chiave, nessun file scritto.

**(a) Dove e come si scaricano le candele.**
- `engine/aggiorna_dati.aggiorna_storico(symbol, timeframe, cartella)`: se il CSV c'è, riparte dall'ultima barra;
  se no, scarica tutto dal 02/01/2020. Chiama `engine/exchange.scarica_storico`, che chiede blocchi da 1.000 barre con
  `ex.fetch_ohlcv` e scarta la barra in corso; il CSV si salva ogni 100 blocchi (un download interrotto riparte).
- `aggiorna_per_lab` è quello che fanno la cella 1 della fabbrica e la schermata 1 dei due Lab: candele e, sui
  perpetual, funding (`aggiorna_funding`, con `fetch_funding_rate_history`).
- **Colonne del CSV:** `Date,Open,High,Low,Close,Volume`, con Date in UTC senza fuso scritto (per esempio
  `2020-01-02 00:00:00,7197.57,7197.83,7182.19,7192.76,566.244`).
- **`exchange.leggi_csv` restituisce sempre e solo quelle cinque colonne** (`df[["Open", …, "Volume"]]`), e
  `fabbrica/dati.impronta_pezzo` lavora sulle stesse cinque. Una colonna in più nel CSV oggi viene ignorata da tutto il
  codice: è quello che rende il lavoro 1 identico al bit per costruzione.
- **H2 non è un timeframe del repo:** `exchange.TIMEFRAME_CCXT` e `blocchi.MINUTI_TIMEFRAME` hanno M1, M5, M15, M30, H1,
  H4, D1. La Fase A chiede H2: lo scarica lo script, fuori dal repo (§6; §8, decisione 2).

**(b) Il volume comprato a mercato su Binance.**
- La risposta grezza di Binance per una candela ha **12 campi**; il decimo è *taker buy base asset volume*, il volume
  comprato a mercato nella barra, nella moneta base. Vale per i perpetual (`/fapi/v1/klines`) e per lo spot
  (`/api/v3/klines`).
- **ccxt lo scarta:** `binance.parse_ohlcv` (ccxt 4.5.78, quello del PC) tiene 6 campi: ora, Open, High, Low, Close,
  Volume. Quindi «via ccxt» in `77` era sbagliato (corretto in `77`, vedi sotto).
- **Si legge dal client di oggi senza funzioni nuove:** ccxt conserva la risposta grezza dell'ultima chiamata in
  `ex.last_json_response`, se si accende `ex.enableLastJsonResponse = True`. La stessa `fetch_ohlcv` di oggi dà quindi
  le candele e, accanto, le righe grezze con il campo. È la strada scelta (§8, decisione 1): l'elenco delle funzioni
  ammesse di `CLAUDE.md` non cambia.
- **Verifica sui dati veri** (`fetch_ohlcv` + risposta grezza, 05/12):

  | Binance perp BTCUSDT, dal 02/01/2020 00:00 | 1m | 5m | 15m | 30m | 1h | 2h | 4h | 1d |
  |---|---|---|---|---|---|---|---|---|
  | campi della risposta grezza | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 |
  | volume comprato ≤ volume, su 1.000 barre | sì | sì | sì | sì | sì | sì | sì | sì |
  | stessa barra della candela di ccxt | sì | sì | sì | sì | sì | sì | sì | sì |

  Prima barra M15 di BTC: volume 566,244 (lo stesso del nostro CSV), comprato 221,468. ETH, XRP, SOL e ADA perp su M15
  danno gli stessi 12 campi, con comprato ≤ volume; le prime barre: ETH 02/01/2020 00:00 UTC, XRP 06/01/2020 08:15, ADA
  31/01/2020 08:00, SOL 14/09/2020 07:00. Anche
  Binance spot dà 12 campi. Una richiesta da 1.000 barre ha preso 0,27–0,48 s (la prima 1,2 s, con il caricamento dei
  mercati).
- **Bybit no:** la candela grezza di Bybit (v5) ha 7 campi (ora, Open, High, Low, Close, volume, controvalore), nessun
  volume comprato. Ricostruirlo vorrebbe gli scambi uno per uno, cioè il livello 2, rimandato (`86` decisione 3).

**(c) Dove nascono indicatori e blocchi con soglie.**
- **Indicatori del catalogo:** `engine/indicatori.py` (`aggiungi_indicatori` aggiunge le colonne che le condizioni di
  `entry_long.py`, `entry_short.py`, `filter_conditions.py` leggono dal registro). Lo usano Lab, Grid Search e fabbrica.
- **Blocchi della fabbrica con soglie:** `engine/fabbrica/blocchi.py`, `CALCOLI_NUOVI` (RSI_RIENTRO, DONCHIAN, ADX,
  ATR_RELATIVO) con i numeri fissi in `VALORI_STANDARD`; gli indicatori che usano stanno in `engine/fabbrica/cache.py`
  (`INDICATORI`: rsi, adx, atr, atr_relativo, donchian), calcolati una volta e tenuti in memoria. L'elenco dei blocchi
  della config standard è `config.BLOCCHI_STANDARD`; le esclusioni per timeframe sono `blocchi.MOTIVI_ESCLUSIONE`.
- **Trigger generati:** `engine/generatore/` e `dati_catalogo/generati_v<n>.json` (percentili sulle ultime 500 barre,
  barra esclusa).
- **Il df della fabbrica** nasce in `fabbrica/dati.carica_pezzi` (con `leggi_csv`, cinque colonne) e passa da
  `aggiungi_indicatori` in `ricerca.prepara`, `selezione.py`, `cassaforte.py`, `sessione.py`.
- **Dove entrano le colonne di flusso:** la funzione in `engine/indicatori.py` (la regola di `CLAUDE.md`, «nuovi
  indicatori solo in engine/indicatori.py»; `86` dà `engine/flusso.py` come nome indicativo), **non** dentro
  `aggiungi_indicatori` (così Lab e Grid Search non cambiano); la colonna del volume comprato attaccata al df della
  fabbrica in `dati.carica_pezzi`; i blocchi in `blocchi.py` come i quattro con parametri, con le soglie fisse in un
  dizionario come `VALORI_STANDARD`; nel ML le feature lette dalla cache (lavoro 4).

**(d) Il costo per evento nella rosa e dove si innesta il funding.**
- `fabbrica/rosa_lista.base_moneta`: per ogni barra e orizzonte, costo dell'evento = commissione × (Open di *i*+1 +
  Close di *i*+H) / pip + un passo di prezzo, in pips, poi in ATR con lo stesso ATR dello scarto (`in_unita`). Il
  funding non c'è (`docs/82` §15.1 punto 2). `_misura` toglie il costo dallo scarto, dal contributo di ogni evento al
  t e dalle due metà.
- Il valutatore conta il funding con `fabbrica/valutatore.Costi.funding_pips(lato, eb, xb)`: le liquidazioni S con
  inizio della barra d'ingresso < S ≤ inizio della barra d'uscita, all'Open della barra che inizia in S, + = pagato
  (la regola di `exchange.funding_per_trade`, sugli stessi importi cumulati `_importi_funding`).
- Nel motore un'uscita a tempo di H barre chiude **all'Open della barra *i*+H+1** (`motore_veloce._ciclo`: l'ordine di
  chiusura si riempie all'Open dopo). Quindi il funding di un evento della rosa, «come nel valutatore», è
  `funding_pips` con barra d'ingresso *i*+1 e barra d'uscita *i*+H+1.
- **Innesto:** `ricerca.prepara` ha già il funding di ogni moneta (`pezzi[m].costi("ricerca")["funding"]`, None sullo
  spot); basta passarlo a `base_moneta`, che tiene per ogni orizzonte il funding di un evento long in ATR; `_misura` lo
  toglie con il segno del lato (§4).

**(e) Il tempo della cella 1 con 8 orizzonti invece di 3.**
- In `rosa_lista._compito` la maschera di ogni trigger si apre una volta e `_misura` gira **una volta per orizzonte**;
  anche `base_moneta` lavora orizzonte per orizzonte. Il tempo della rosa cresce quindi circa come 8/3. Indicatori,
  valori degeneri e segnali non dipendono dagli orizzonti.
- Stima dalle misure di `docs/82` §15.8 (5 monete, 3 processi, pezzo di ricerca):

  | cella 1, preparazione | oggi (3 orizzonti, misurato) | con 8 orizzonti (stima) |
  |---|---|---|
  | M15: di cui la rosa | 71 s | circa 190 s |
  | M15: preparazione intera | 416 s (6,9 min) | **circa 535 s (9 min)** |
  | H1: preparazione intera | 113 s | circa 140–160 s |
  | H4: preparazione intera | 56 s | circa 70–90 s (su H4 pesa `rosa._gruppo`, che cresce con i membri della rosa) |
  | M30 e H2 | non misurati | tra M15 e H1, e tra H1 e H4 |
  | funding dell'evento (lavoro 3) | — | meno di 1 s (una ricerca ordinata per orizzonte) |

- **Memoria:** le basi per orizzonte (copiate nei 3 processi) e le serie giornaliere di rho crescono di 8/3: su M15 il
  picco passa da circa 3,8 GB a circa 5 GB (stima, da misurare nel lavoro 3).

**Le tre modifiche a `77`** sono fatte in questa PR (§«Cosa cerchiamo», prima decisione, «Lavoro 4»), con il testo
dell'incarico.

---

## §2 · Lavoro 1 · Il volume comprato a mercato

**In una frase:** la stessa `fetch_ohlcv` di oggi scarica anche il volume comprato a mercato e lo scrive come colonna in
più, `TakerBuyVolume`, nel CSV delle candele.

**Come si legge** (§8, decisione 1): in `apri_exchange` si accende `enableLastJsonResponse`; dopo ogni
`fetch_ohlcv`, `scarica_storico` legge le righe grezze di `ex.last_json_response` e prende il decimo campo, **allineato
per ora di apertura** (non per posizione: ccxt può togliere righe). Sui perpetual e sullo spot di Binance, per ogni
timeframe; su Bybit la risposta grezza non ha il campo e la colonna resta vuota (NaN).

**I CSV già salvati senza la colonna.** Una strada sola: se il symbol è di Binance e il CSV non ha la colonna (o ha barre
senza valore), `aggiorna_storico` riscarica **tutta la storia** dal 02/01/2020 e ne prende **solo la colonna nuova**; i
prezzi e il volume del file restano quelli che c'erano, al bit. Se l'exchange oggi dà prezzi diversi su qualche barra,
si contano e si mostrano (`ohlcv_diversi`), ma non si toccano. Poi si prosegue come oggi, dall'ultima barra.

**Controlli di copertura** (`controlla_volume_comprato`, accanto a `controlla_storico`): barre senza valore, barre con
comprato > volume o < 0, prima e ultima barra con il valore. I buchi sono quelli delle candele (stesse righe): niente
controllo a parte.

**File e funzioni** (nomi indicativi):
- `engine/exchange.py`:
  - `apri_exchange(symbol)`: accende `enableLastJsonResponse`;
  - `scarica_storico(...) -> DataFrame`: Open, High, Low, Close, Volume **e** `TakerBuyVolume` (NaN dove l'exchange
    non lo dà);
  - `ha_volume_comprato(symbol) -> bool`: Binance sì, Bybit no (come `ha_funding`);
  - `leggi_volume_comprato(percorso) -> pd.Series`: la colonna, NaN se nel CSV non c'è;
  - `controlla_volume_comprato(df) -> dict`: barre, senza_valore, sopra_volume, negativi, prima, ultima;
  - `leggi_csv` **non cambia**: sempre cinque colonne.
- `engine/aggiorna_dati.py`: `aggiorna_storico` con il riscaricamento della sola colonna e `volume_comprato` nei
  controlli; `aggiorna_per_lab` li passa.
- `engine/vetrina_fabbrica.py`: la riga della cella 1.
- `scarica_dati_crypto.py` usa le stesse funzioni: nessun cambio.
- `CLAUDE.md` e `docs/00`: la colonna nuova dei CSV.

**Collaudi** (`test_exchange.py`, `test_dati_confine.py`, suite rapida; prima della PR la completa):
- un exchange finto con righe grezze a 12 campi e valori noti: colonna giusta, allineata per ora, barra in corso
  scartata come le candele;
- un exchange finto «Bybit» (7 campi): colonna vuota, candele identiche a oggi;
- un CSV di oggi senza colonna: `leggi_csv` e `impronta_pezzo` identici al bit prima e dopo l'aggiornamento; il
  riscaricamento lascia prezzi e volume del file al bit e conta le differenze di un file alterato a mano;
- un riscaricamento interrotto a metà riparte e dà lo stesso file;
- comprato > volume, negativo, mancante: contati su dati inventati;
- **identità** (il lavoro tocca i dati condivisi con i notebook): i due notebook vivi su BINANCE_PERP_BTCUSDT a parità
  di barre, CSV con e senza la colonna, stessi numeri; un giro completo su BYBIT_SPOT_ETHUSDT.

**Cosa vede Mattia.**
- **Fabbrica, cella 1:** una riga in più, per esempio «Volume comprato a mercato: BTC, ETH, XRP, SOL, ADA completo
  (0 barre senza valore)». La prima volta, prima della riga, «riscarico la storia per il volume comprato: circa N
  minuti».
- **Lab Crypto e Grid Search:** nessuna riga nuova e nessun numero diverso; su Binance il primo scaricamento di ogni
  timeframe è più lungo, una volta sola.

**Tempo in più** (richieste misurate a 0,27–0,48 s; il riscaricamento si fa una volta per moneta e timeframe):

| timeframe | richieste da 1.000 barre (2020 → oggi) | una moneta | 5 monete |
|---|---|---|---|
| M15 | circa 243 | 1,2–2 min | 6–10 min |
| M30 / H1 / H2 / H4 | 122 / 61 / 31 / 16 | 40–60 s / 20–30 s / 10–15 s / 5–8 s | circa 6 min in tutto |
| M5 / M1 | 730 / 3.650 | 4–6 min / 18–30 min | 20–30 min / 1,5–2,5 ore |

Dopo la prima volta, i secondi di oggi: è la stessa chiamata. I CSV crescono di circa il 15%.

**Prove:** nessuna (sono dati).

**Rischi.** `last_json_response` è un attributo di ccxt che il manuale chiama «non unificato»: una versione futura
potrebbe cambiarlo (il collaudo con l'exchange finto e la versione del PC lo tengono fermo: se cambia, il collaudo
fallisce e si vede subito). Il volume comprato è dell'exchange: su Bybit non c'è, quindi il flusso vale solo per le liste Binance (lavoro 4).

---

## §3 · Lavoro 2 · Le colonne di flusso

**In una frase:** una funzione calcola, dal volume comprato, le colonne di flusso di ogni barra guardando solo indietro.

**Stato: fatto (05/12, ramo `colonne-flusso`).** `indicatori.colonne_flusso` come sotto, collaudi in `test_flusso.py`
(21/21). Una regola sola per i NaN dopo un buco e a inizio serie: le prime W barre di ogni tratto senza buchi (L + W per
`assorb` e `pct`); per `sbil` è una barra in più dello stretto necessario. Il passo è la distanza più frequente fra due
barre (`quarantena.passo_barre`). Una finestra della mediana o del percentile con un NaN dentro dà NaN: un solo `assorb`
mancante (prezzi fermi) toglie anche le L barre dopo.

**Le formule**, in barre, su ogni timeframe. Per la barra *i*, con W la finestra e L = 200 la finestra lunga:

| colonna | formula | da −1 a +1? |
|---|---|---|
| `delta` | 2 × comprato − volume | no (nella moneta base) |
| `sbil_W` | Σ delta / Σ volume sulle W barre fino a *i* | sì |
| `accordo_W` | segno(`sbil_W`) × segno(ln(Close *i* / Close *i*−W)): +1, 0, −1 | sì |
| `assorb_W` | \|Σ delta\| / Σ \|ln(Close *j* / Close *j*−1)\| sulle W barre, diviso la sua mediana sulle L barre prima di *i* | no, attorno a 1 |
| `pct_W` | la quota delle L barre prima di *i* con `sbil_W` ≤ quello di *i* | da 0 a 1 |

- Rendimento in logaritmo e «barra esclusa» per percentile e mediana (come i trigger generati, `docs/83`): sono
  traduzioni nostre della tabella di `86` §3, dichiarate.
- Vista fabbrica: W = 14, L = 200 (`86` decisione 9). Vista ML: W = 5, 14, 50, 200, L = 200 per tutte (`86` decisione 10).
- **Niente valori dopo un buco:** una finestra che attraversa un buco nei dati dà NaN, per W barre (L + W per `pct` e
  `assorb`); NaN anche dove manca il volume comprato o dove Σ volume o Σ |r| è zero.

**File e funzioni:** `engine/indicatori.py`: `colonne_flusso(df, finestre=(14,), lunga=200) -> pd.DataFrame` (le
colonne qui sopra per ogni W), `FINESTRE_FABBRICA = (14,)`, `FINESTRE_ML = (5, 14, 50, 200)`, `FINESTRA_LUNGA = 200`.
Non entra in `aggiungi_indicatori`. Nuovo: `test_flusso.py` e la sua riga in `suite_rapida.py`.

**Collaudi:**
- **lookahead (troncamento):** tagliare le barre dopo *i* non cambia nessuna colonna fino a *i*, per ogni W;
- **degenerazione:** `verifica_degenerazione` sulle maschere degli stati (3 di `sbil`, 3 di `pct`, `accordo`,
  `assorb`) con soglie di prova su dati inventati realistici: nessuno stato sempre vero o mai vero;
- **valori noti:** comprato = venduto → `delta` = 0, `sbil` = 0, `accordo` = 0; tutto comprato → `sbil` = 1; un esempio
  di 5 barre con W = 3 fatto a mano; prezzi fermi → `assorb` NaN;
- **buchi:** barre tolte → NaN per le W barre dopo (L + W per `pct` e `assorb`); comprato mancante → NaN;
- **senza unità:** prezzi × 10 e volumi × 10 → stesse `sbil`, `accordo`, `assorb`, `pct`;
- **identità di tutto il resto:** `aggiungi_indicatori`, Lab, Grid Search e fabbrica non cambiano (le suite).

**Cosa vede Mattia:** niente nei notebook.

**Tempo** (stima del 05/12 su una serie inventata di 243.000 barre: W = 14 0,42 s per moneta, le quattro finestre del ML
1,4 s). **Misura vera del 05/12** sulle candele M15 dei CSV di Binance perp (fino al 21/11/2026), con il volume comprato
riscaricato in memoria con `exchange.scarica_storico` (i CSV non hanno ancora la colonna: la aggiunge il primo
aggiornamento della cella 1; nessun file scritto), il più veloce di 3 giri:

| moneta | barre | W = 14 | W = 5, 14, 50, 200 | barre con NaN e perché |
|---|---|---|---|---|
| BTC | 241.469 | 0,32 s, 12 MB | 1,24 s, 35 MB | solo l'inizio della serie (W; L + W per `assorb` e `pct`) |
| ETH | 241.469 | 0,31 s, 12 MB | 1,18 s, 35 MB | solo l'inizio della serie |
| XRP | 241.052 | 0,31 s, 12 MB | 1,18 s, 35 MB | l'inizio, più 201 di `assorb_5`: Close fermo a 0,1761 per 5 barre il 05/07/2020 18:15 |
| SOL | 216.865 | 0,28 s, 10 MB | 1,07 s, 31 MB | solo l'inizio della serie |
| ADA | 238.653 | 0,31 s, 11 MB | 1,17 s, 34 MB | l'inizio, più 201 di `assorb_5`: Close fermo a 0,1729 per 5 barre il 18/08/2026 22:30 |
| **5 monete** | | **1,5 s** | **5,8 s** | |

Su tutte e cinque: nessun buco, volume comprato presente su ogni barra, candele riscaricate uguali al CSV al bit; 6–7
barre a volume zero per moneta, che non azzerano mai la somma di una finestra.

**Prove:** nessuna. **Rischi:** pochi; le due traduzioni dichiarate sopra (logaritmo, barra esclusa).

---

## §4 · Lavoro 3 · Funding e 8 orizzonti nella rosa

**In una frase:** la rosa della fabbrica conta il funding reale di ogni evento, con la funzione del valutatore, e misura
8 orizzonti invece di 3.

**La regola** (si aggiunge a `docs/82` §15.1):
1. L'evento resta quello di oggi: segnale alla barra *i*, ingresso all'Open di *i*+1, uscita al Close di *i*+H.
2. **Il funding dell'evento** = `valutatore.Costi.funding_pips` con barra d'ingresso *i*+1 e barra d'uscita *i*+H+1, la
   barra a cui il motore esce per un'uscita a tempo: le liquidazioni con inizio di *i*+1 < S ≤ fine di *i*+H. Long +1,
   short −1 (+ = pagato). Per l'ultimo evento del pezzo la barra *i*+H+1 non c'è: «fine di *i*+H» (una sola aggiunta a
   `Costi`).
3. In ATR, con lo stesso ATR dello scarto e del costo.
4. **Scarto netto** = verso × (rendimento − mercato della stessa ora) − costo − verso × (funding long − funding long
   della stessa ora). Il «funding long della stessa ora» è la media del funding long degli eventi possibili della stessa
   moneta, con la stessa ora UTC d'ingresso (barra *i*+1) e lo stesso orizzonte, sul pezzo di ricerca: lo stesso
   trattamento del mercato della stessa ora (`86` decisione 11, 05/12, dopo la Fase A). Così conta il funding che
   dipende dal trigger (per esempio un long che scatta quando il funding è alto), non il carry che incassa qualunque
   short. Il mercato della stessa ora resta lordo (`docs/82` §15.1 punto 4). In selezione e in cassaforte il funding
   resta intero (valutatore, come oggi).
5. Il funding entra dove entra il costo: scarto, contributo di ogni evento al t, due metà. rho resta sulla serie lorda.
   Long e short ognuno per sé, come oggi.
6. Sullo spot nessun funding: tutto come oggi.
7. **8 orizzonti:** `rosa.orizzonti_barre` = 4, 8, 12, 16, 24, 32, 64, 128 (`86` decisione 8). Per `docs/82` §16 (D1 = A)
   sono anche le durate delle uscite: una teoria ha da 1 a 8 punti, uno per orizzonte a cui il suo trigger è nella rosa.

In tempo, secondo il timeframe:

| orizzonte | M15 | M30 | H1 | H2 | H4 |
|---|---|---|---|---|---|
| 4 barre | 1 ora | 2 ore | 4 ore | 8 ore | 16 ore |
| 16 barre | 4 ore | 8 ore | 16 ore | 1,3 giorni | 2,7 giorni |
| 64 barre | 16 ore | 1,3 giorni | 2,7 giorni | 5,3 giorni | 10,7 giorni |
| 128 barre | 1,3 giorni | 2,7 giorni | 5,3 giorni | 10,7 giorni | 21,3 giorni |

**Le conseguenze già scritte nelle regole di oggi** (nessuna scelta nuova, le dichiaro):
- **budget:** `per_teoria_passo_1` da 3 a 8 e `budget_massimo` = (turno 1 + turno 2 al massimo) × 8 + teorie × 60 + 2 ×
  teorie. Sulla ricerca H4 del 29/11: al massimo **52.980** prove (oggi 25.680). Quante davvero dipende da a quanti
  orizzonti entrano i trigger;
- **vicini dell'altopiano** (±15% alla barra più vicina): 8 → 7 e 9; 12 → 10 e 14; 24 → 20 e 28; 64 → 54 e 74; 128 →
  109 e 147;
- **finestra dello stop** (500 barre): con uscite fino a 128 barre le prime barre di ogni moneta senza stop possono
  salire fino a circa 500 + 128 (su H4 circa 105 giorni, oggi 83; stima, si misura nel lavoro);
- **l'etichetta del ML** (`docs/85`, E-a, = lo scarto netto della rosa) comprende il funding: §5.

**File e funzioni** (modifiche non additive, dichiarate):
- `engine/fabbrica/rosa_lista.py`: `base_moneta(..., funding)` tiene per orizzonte il funding long in ATR (e il funding
  medio per moneta, accanto al costo medio); `_misura` lo toglie col segno; colonna nuova `funding_atr` (il funding medio
  dei suoi eventi, segno del lato).
- `engine/fabbrica/valutatore.py`: `Costi` accetta come uscita la fine del pezzo (solo aggiunta).
- `engine/fabbrica/ricerca.py`: `prepara` passa il funding di ogni moneta a `base_moneta`.
- `engine/fabbrica/generatore.py`: `rosa_dei_trigger` con la colonna `funding_atr`.
- `engine/fabbrica/blocchi.py`: `ORIZZONTI_STANDARD` = (4, 8, 12, 16, 24, 32, 64, 128).
- `engine/fabbrica/config.py`: **versione 8**, `per_teoria_passo_1` = 8, `budget_massimo`. Le ricerche della 7 restano su
  disco e nel conto; le celle 4–7 su una di esse dicono di rilanciare la 2, come sempre.
- `engine/vetrina_fabbrica.py` (riga dei costi), `engine/fabbrica/schede.py` («al netto di commissione, spread e
  funding»), il notebook della fabbrica (markdown), `docs/82` §15 (dove il funding era «solo nel valutatore»),
  `docs/81_FABBRICA_STRATEGIE.md`, `docs/00`.
- Non cambiano: motore, `engine/rosa.py` (la rosa del Lab), valutatore nei numeri, Lab, Grid Search.

**Collaudi:**
- **identità:** senza funding e con la griglia 4, 16, 32 la rosa è quella di oggi al bit (come §15.8), su perpetual e
  spot, colonna per colonna, anche chi entra;
- il funding di ogni evento = `Costi.funding_pips` con le stesse barre, al bit; e = il funding di un trade del
  valutatore con uscita a tempo H, nessuno stop, stesso segnale;
- un funding costante noto f a ogni liquidazione: un evento long paga (liquidazioni attraversate) × f × prezzo, lo short
  lo incassa; una liquidazione proprio all'ingresso non si paga, proprio all'uscita sì; l'ultimo evento del pezzo;
- spot: nessun funding; due copie della stessa moneta = stesso scarto e stesso t; prezzi × 10 = stesso funding in ATR;
- 8 orizzonti: la tabella della rosa ne ha 8; una teoria ha da 1 a 8 punti; `budget_massimo` con 8; vantaggio piantato a
  64 barre: il trigger entra a 64 e la strategia esce dopo 64; i vicini qui sopra fatti a mano;
- **i blocchi di una settimana** (`errore_sovrapposti`, usati se la varianza esce zero o negativa) sono più corti di 128
  barre su H2 e H4: un collaudo costruito dice se l'incertezza resta giusta; se no, si ferma e si porta a Mattia;
- come sempre: config della versione 7 ferma con il messaggio, cassaforte avvelenata, fermata e ripresa, 1 processo =
  3, il notebook intero due volte, la suite completa.

**Cosa vede Mattia** (solo markdown e righe delle celle):
- **Cella 1:** «Costo di andata e ritorno: BTC 0,023 ATR (10 bp) …; funding medio di un evento long a 16 barre: BTC …
  ATR» (i numeri veri dalla Fase A); la riga della rosa con 8 orizzonti; la stima dei tempi.
- **Celle 2–7:** uscite fino a 128 barre, per esempio «esce dopo 128 barre (5,3 giorni)».
- **Glossario:** *Rosa dei trigger* «… al netto del costo di andata e ritorno (commissione, spread e funding) …»;
  *Costo*: il funding come costo anche nella rosa.

**Tempo in più:** cella 1, §1 (e): su M15 circa 2 minuti (da 6,9 a circa 9), su H1 circa 30–50 s, su H4 circa 15–35 s;
memoria su M15 circa +1 GB. Cella 2: al massimo il doppio delle prove su H4 (da 0,5–1,6 a circa 1–4 minuti); il vero
dipende da quanti orizzonti per trigger.

**Prove:** una per trigger × lato × orizzonte, come oggi. Rosa di M15: 3.035 × 8 = **24.280** (oggi 9.105); H1 22.816
(8.556); H4 21.240 (7.965).

**Quanti trigger entrano per sola fortuna con 8 orizzonti.** Simulazione su rumore (fuori dal repo, seme 0, 400.000
trigger senza vantaggio, lo stesso principio di `giudizio.soglia_rumore_orizzonte`: gli orizzonti dello stesso evento
sono correlati, come una passeggiata casuale vista a più barre; due metà indipendenti). Caso peggiore: scarto netto
vero zero.

| | 3 orizzonti (4, 16, 32) | 8 orizzonti |
|---|---|---|
| un orizzonte da solo: t ≥ 1,96 e due metà positive | 2,4% | 2,4% |
| **almeno un orizzonte** | **5,9%** | **10,6%** |
| attese su 3.035 trigger × lato (prima di famiglie e rho) | circa 180 | circa 320 |

Gli orizzonti vicini sono molto correlati: 8 orizzonti costano circa 1,8 volte i 3 di oggi, non 2,7. Con il costo vero
(scarto netto sotto zero per la maggior parte) i numeri sono più bassi; i trigger vicini fra loro e gli eventi
sovrapposti non sono nella simulazione, che è quindi un ordine di grandezza.

**Rischi:** più candidate per fortuna (sopra); memoria su M15 e M5; uscite lunghe su H2 e H4 con pochi eventi
indipendenti (il t li conta già sull'orologio comune); i blocchi di una settimana (collaudo sopra).

---

## §5 · Lavoro 4 · Il flusso nella fabbrica e nel ML

**In una frase:** il flusso entra nella fabbrica come 36 trigger a terzili, più 10 filtri, che passano dalla stessa rosa
netta, e nel ML come colonne continue accanto ai filtri sì/no.

### §5.1 · Nella fabbrica

**Gli stati** (vista fabbrica, W = 14, L = 200), con le soglie fisse dai terzili del pezzo di ricerca, le stesse per
tutte le monete, calcolate una volta all'inizio della Fase B e scritte nel codice (§8, decisione 3):
- `sbil_14`: forte sell (≤ primo terzile), neutro, forte buy (≥ secondo terzile);
- `pct_14`: basso, medio, alto (terzili);
- `accordo_14`: sì (+1) / no;
- `assorb_14`: alto / basso (sopra o sotto la mediana).

**I trigger:** 3 × 2 × 2 × 3 = 36 configurazioni; ognuna è un blocco trigger, con il long e lo short sulle stesse barre
(come i generati), che scatta alla **prima barra in cui la configurazione diventa vera** (`_evento`): 72 trigger × lato.
Nome per esempio `FLUSSO_BUY_ACC_ALTO_P3` («flusso forte in acquisto, prezzo d'accordo, assorbimento alto, percentile
alto»). Passano dalla **rosa netta di oggi**, funding compreso: nessuna strada nuova.

**I filtri** (`86` decisione 6: dopo la Fase B, con il via di Mattia): i 10 stati da soli, neutri (stessa maschera sui
due lati, come VWAP_GAP_WIDENING).

**Dove stanno** (§8, decisione 4): solo nella fabbrica, in `blocchi.py` come i quattro blocchi con parametri; Lab e
Grid Search non li vedono.

**Una moneta senza volume comprato** (Bybit): con la config standard i blocchi di flusso escono con il motivo
«l'exchange non dà il volume comprato» (`MOTIVI_ESCLUSIONE`); in una config scritta a mano, un blocco di flusso su
Bybit ferma la config con quel motivo, come oggi per un blocco che non scatta.

**File e funzioni:**
- `engine/fabbrica/dati.py`: `carica_pezzi` attacca la colonna `TakerBuyVolume` (`exchange.leggi_volume_comprato`);
  `impronta_pezzo` la comprende.
- `engine/fabbrica/cache.py`: `INDICATORI["flusso"]` → `indicatori.colonne_flusso(df, (14,), 200)`.
- `engine/fabbrica/blocchi.py`: `SOGLIE_FLUSSO` (i numeri fissi, con data e fonte), `STATI_FLUSSO`, i 36 blocchi trigger e
  i 10 filtri, il motivo di esclusione.
- `engine/fabbrica/config.py`: **versione 9**, i blocchi di flusso in `BLOCCHI_STANDARD`.
- `engine/fabbrica/schede.py`: le regole in parole, per esempio «il flusso delle ultime 14 barre è forte in acquisto
  (sbil ≥ 0,xx) e il prezzo lo segue».
- Il notebook della fabbrica (markdown: glossario *Flusso degli scambi*, *Volume comprato a mercato*), `docs/81`,
  `docs/82`, `docs/00`.

**Collaudi:** ogni blocco di flusso passa `verifica_lookahead` e `verifica_degenerazione`; la maschera è la prima barra
della configurazione, long e short sulle stesse barre; le soglie sono quelle scritte, mai ricalcolate; Bybit fuori con il
motivo; `aggiungi_indicatori` lascia passare la colonna; un vantaggio piantato nel flusso (mercato sintetico con volume
comprato) entra nella rosa e arriva oltre la selezione; famiglie; con la config della versione 8 i numeri di prima; i
soliti (cassaforte avvelenata, ripresa, 1 processo = 3, notebook due volte, suite completa).

**Cosa vede Mattia:** cella 1, i blocchi di flusso fra i trigger e la riga della rosa; celle 4–7, le regole in parole.

**Tempo in più:** colonne circa 2 s; rosa circa +2–3% (72 trigger × lato su 3.035); con i filtri, teorie del turno 1 in
proporzione a (1 + filtri): da 29 a 39 per lato, circa +33% sulla cella 2.

**Prove:** 72 trigger × lato × 8 orizzonti = **576** in più nella rosa di ogni ricerca; le teorie con i filtri nuovi,
una prova per strategia come oggi.

### §5.2 · Nel ML: cosa cambia in `docs/85`

`docs/85` (PR #127) è deciso il 01/12 tranne Q9, che resta di Mattia. Il lavoro 4 cambia quattro cose, tutte da `86`:

| in `docs/85` | oggi | con il lavoro 4 |
|---|---|---|
| §4 etichetta (E-a) | scarto netto della rosa, «il funding no» | lo stesso scarto netto, **funding compreso** con la regola 4 di §4 (funding meno quello della stessa ora), perché dopo il lavoro 3 lo comprende la rosa (il collaudo «media = scarto della rosa al bit» resta) |
| §5 feature | 29 filtri × 2 lati + 18 tipi di caso = 76 (H4) | in più `sbil`, `accordo`, `assorb`, `pct` a W = 5, 14, 50, 200, continue, una colonna per lato (D-b): 16 × 2 = 32; **108** su H4. `delta` no: ha l'unità della moneta, non si confronta fra monete |
| §6 modello (`85` Q3 = M-a) | regressione logistica | **LightGBM, XGBoost e AdaBoost** (`86` decisione 7), con i numeri fissi qui sotto, uguali per i tre (§8, decisione 5), più la logistica come controllo; il peso del rendimento a tutti e quattro (`sample_weight`, a media 1) |
| §7–§8 strategie e conto | 6 gruppi × 3 quote = 18 strategie, 36 prove su H4 | il modello è una dimensione come la quota (§8, decisione 6): 6 × 3 × 4 = 72 strategie, **144 prove** su H4 (con 8 orizzonti i gruppi possono essere fino a 16: al massimo 384) |

**I numeri fissi dei modelli ad alberi** (§8, decisione 5), fissati prima, uguali per i tre: 200 alberi, passo 0,05,
profondità 3, circa 200 casi per foglia, seme 0, un thread; AdaBoost con 200 alberi di profondità 2 e passo 0,5.
**«200 casi per foglia» non si scrive uguale nelle tre librerie**, perché i casi hanno il peso del rendimento (|scarto
netto| riportato a media 1, `85` §6). Ecco come lo traduco:

| libreria | parametro | valore | cosa conta | quanti casi garantisce |
|---|---|---|---|---|
| LightGBM | `min_child_samples` (sinonimo `min_data_in_leaf`) | **200** | i casi (le righe), senza pesi | almeno 200 casi in ogni foglia, esatti |
| XGBoost | `min_child_weight` | **50** | la somma, sui casi della foglia, di peso × hessiano; con la logistica l'hessiano di un caso è p × (1 − p), al più 0,25 | almeno 200 di **peso** (50 / 0,25, con i pesi a media 1): circa 200 casi di peso medio; meno righe se nella foglia ci sono casi pesanti, di più se p si allontana da 0,5 |
| AdaBoost (scikit-learn) | `min_samples_leaf` dell'albero di base | **200** | i casi (le righe): i pesi, anche quelli che AdaBoost cambia a ogni giro, non contano | almeno 200 casi in ogni foglia, esatti |

Gli altri numeri, scritti per intero:
- **LightGBM:** `n_estimators` 200, `learning_rate` 0,05, `max_depth` 3, `num_leaves` 8 (il massimo con profondità 3),
  `min_child_samples` 200, niente campionamento (`subsample` e `colsample_bytree` 1), `deterministic` acceso,
  `num_threads` 1, `seed` 0.
- **XGBoost:** `n_estimators` 200, `learning_rate` 0,05, `max_depth` 3, `min_child_weight` 50, niente campionamento,
  `tree_method` «hist», `n_jobs` 1, `random_state` 0.
- **AdaBoost:** `n_estimators` 200, `learning_rate` 0,5, albero di base `DecisionTreeClassifier` con `max_depth` 2 e
  `min_samples_leaf` 200, `random_state` 0 (algoritmo SAMME, l'unico di scikit-learn 1.9).

Stanno in `ML_STANDARD` (`85` §6), versione 2: un numero cambiato è un ML nuovo.

**La scelta fra i modelli** (§8, decisione 6): in ogni gruppo (lato, H), fra le strategie che passano la selezione,
resta quella con il t di selezione più alto **fra tutti i modelli e tutte le quote**, logistica compresa (la regola delle
quote di `85` §7, allargata). La tabella della cella 4b mostra, per gruppo, il t migliore di ogni modello: se vince la
logistica, gli alberi non hanno aggiunto niente (`86` §6). Ogni modello provato conta, perché ogni sua strategia è una
prova.

**Il file del modello:** gli alberi in JSON (LightGBM `dump_model`, XGBoost il dump JSON, AdaBoost gli alberi di
scikit-learn) e una funzione numpy che li percorre: la probabilità si rifà dal JSON come per la logistica (`85` §6), su PC
e Colab. **Il contro, onesto:** un modello ad alberi non si scrive in parole; la scheda dà le 10 colonne più usate
(importanza per guadagno) e la riga «modello ad alberi: la regola non si scrive in parole».

**Dipendenze nuove:** `lightgbm` e `xgboost`, bloccate alla versione del PC al momento del lavoro, accanto a
`scikit-learn==1.9.1` (già sul PC), nella cella d'Avvio del notebook della fabbrica.

**I lavori ML1–ML3 di `85` §15:**
- **ML1** (`ml/casi.py`): le feature continue lette dalla cache, collaudo di troncamento: +1–2 ore.
- **ML2** (`ml/modello.py`, `ml/strategie.py`): i tre modelli ad alberi con i numeri fissi qui sopra in `ML_STANDARD`
  versione 2 (200 alberi, passo 0,05, profondità 3; LightGBM `min_child_samples` 200, XGBoost `min_child_weight` 50,
  AdaBoost 200 alberi di profondità 2, passo 0,5, `min_samples_leaf` 200; seme 0, un thread), il JSON degli alberi e la
  probabilità con numpy (collaudo contro la libreria, scarto sotto 1e-9), il collaudo dei casi per foglia, il modello
  come dimensione della selezione, le versioni bloccate: +5–7 ore.
- **ML3** (schede): la scheda degli alberi: +1–2 ore.

**Collaudi in più:** stessa probabilità da JSON e dalla libreria; stessi casi = stesso JSON, 1 processo = 3 (gli alberi
in un thread solo, così i numeri non cambiano da un giro all'altro); un vantaggio piantato in **due filtri insieme** («A
e B»): gli alberi lo trovano, la logistica no (è il motivo dei modelli ad alberi); etichette a caso: pesi e importanze
vicini a zero; il conto con 144 righe «ml».

**Collaudo dei casi per foglia**, sui casi veri della ricerca (il pezzo di ricerca della ricerca H4 del 29/11, in sola
lettura, come `85` §10): per ogni modello e ogni albero si contano i casi della ricerca che finiscono in ogni foglia
(LightGBM `pred_leaf`, XGBoost `pred_leaf`, scikit-learn `apply`). LightGBM e AdaBoost: nessuna foglia sotto 200 casi
(lo garantisce il parametro: il collaudo controlla che sia passato giusto). XGBoost: il parametro garantisce 200 di peso,
non di casi; il collaudo scrive la foglia più piccola e si ferma se una foglia scende sotto 150 casi (tre quarti di 200):
in quel caso si porta il numero a Mattia prima di andare avanti, senza cambiare niente da soli. Anche su dati
sintetici: un caso molto pesante non porta una foglia di LightGBM o di AdaBoost sotto 200 casi.

**Tempo in più:** con `85` Q9 = A (9.353 casi × 108 colonne) pochi secondi per modello (stima: la logistica oggi 0,1 s;
200 alberi poco profondi in un thread); con `85` Q9 = B da misurare in ML2.

**Rischi:** pochi casi per molte colonne (alberi poco profondi, e decide la selezione); modelli non leggibili; due
dipendenze nuove; le soglie della fabbrica fisse dal 2020–2023 anche quando il mercato cambia (è voluto: fissate prima).

---

## §6 · Il metodo delle misure, Fase A e Fase B

**Le regole comuni** (come `docs/82` §15.2 e `85` §13):
- **sola lettura, fuori dal repo:** script, log e risultati in `Analisi_fabbrica_fuori_repo/<data>_fase_A/` (e
  `_fase_B/`); niente nel repo, nello studio, nelle cartelle delle ricerche, nel file delle prove;
- **solo il pezzo di ricerca:** le candele e il funding si scaricano con le funzioni esistenti
  (`exchange.scarica_storico`, `scarica_funding`) **solo fino alla fine del pezzo di ricerca** della config standard del
  giorno, in una cartella fuori dal repo: nessuna barra di selezione o cassaforte letta;
- **monete:** le 5 Binance perp della config standard;
- **la rosa è quella della cella 1** (`ricerca.prepara`: blocchi, valori degeneri, segnali, `base_moneta`,
  `misura_trigger`), con nello script le due aggiunte del lavoro 3 (funding dell'evento con `Costi.funding_pips`, 8
  orizzonti). **Collaudo prima di guardare un numero:** senza funding e con 4, 16, 32 la rosa dello script è quella
  della cella 1 al bit;
- **numeri senza verdetto**, scritti in questo file come resoconto (*resoconto*); decide Mattia con il revisore.

**Edge minimo visibile.** Per ogni trigger: 2 × l'incertezza dello scarto, cioè 2 × scarto / t, con l'incertezza della
rosa che conta già gli eventi sovrapposti. Senza eventi sovrapposti è il «2 × dev. standard / √eventi» di `86`.

**Fase A**, per ogni timeframe (M15, M30, H1, H2) × orizzonte (4 … 128), long e short:

| colonna | come |
|---|---|
| eventi | somma sulle monete; mediana per trigger |
| scarto lordo | mediana del \|lordo\| dei trigger misurati (come §15.2) |
| scarto netto | media e mediana |
| costo (commissione e spread) | medio per evento, in ATR e in bp |
| funding medio | per evento, long e short, in ATR |
| t netto | il più alto; quanti ≥ 1,96 |
| edge minimo visibile | mediana sui trigger |
| t netto ≥ 1,96 e due metà positive | quanti, long / short; quanti entrerebbero nella rosa (famiglie e rho), da leggere |
| attesi per sola fortuna | quanti trigger × lato passerebbero «t netto ≥ 1,96 e due metà positive» senza nessun vantaggio, caso peggiore con scarto netto vero zero (§4): in ogni timeframe, una riga «almeno uno degli 8 orizzonti» con il **10,6%** dei trigger × lato misurati, accanto a quanti passano davvero ad almeno un orizzonte; nelle righe di ogni orizzonte il 2,4% dei misurati a quell'orizzonte (la stessa simulazione). Descrittiva, senza verdetto |
| tempo di calcolo | per timeframe |

Più una tabella **per fascia d'ingresso**: 6 fasce di 4 ore UTC dell'ora d'ingresso (00–04, 04–08, …, 20–24) e
**weekend contro giorni feriali** (weekend = sabato e domenica UTC dell'ora d'ingresso). Per ogni timeframe, orizzonte e
lato: scarto lordo, scarto netto e funding medio, in ATR. Per ogni trigger la media dei suoi eventi in quella fascia,
poi la **mediana su tutti i trigger** che vi hanno eventi; accanto, quanti trigger e quanti eventi. Su H4 una fascia è
una barra, su H2 due, su M15 sedici. **Solo descrittiva: non serve a scegliere niente.**
Da sapere prima di leggerla: lo scarto è già contro il mercato della stessa ora della sua moneta (la rosa lo toglie
così), quindi una fascia dice in quali ore i trigger fanno meglio o peggio del loro mercato, non in quali ore il mercato
sale; il weekend invece la rosa non lo separa, e qui si vede. Il funding cambia da fascia a fascia perché le liquidazioni
sono di solito alle 00, 08 e 16 UTC: un evento corto le attraversa o no secondo l'ora d'ingresso. Il costo di
commissione e spread non si mostra per fascia: l'ATR è giornaliero, quindi il costo in ATR non cambia con l'ora.

**H2** (§8, decisione 2): lo scarica lo script con `fetch_ohlcv` «2h» (verificato: 12 campi), fino alla fine del pezzo
di ricerca, in una cartella fuori dal repo; nel repo non cambia niente. Su H2 sono ammessi i blocchi del catalogo
ammessi **sia su H1 sia su H4** (`blocchi.MOTIVI_ESCLUSIONE`), regola scritta prima di guardare un numero; i trigger
generati e i blocchi con parametri come sugli altri timeframe. Il resoconto scrive l'elenco dei blocchi ammessi e di
quelli tolti su H2, con il motivo. Se un giorno H2 entra nella fabbrica, la sua tabella delle esclusioni la decide Mattia
(come `docs/82` §11.12).

**Fase B** (dopo i lavori 1–2), su **M30, H1 e H2** (§8, decisione 8; H2 solo nello script, come nella Fase A):
1. **Prima di ogni rendimento:** lo script calcola le colonne (`colonne_flusso`, W = 14, L = 200) sul pezzo di ricerca
   delle 5 monete e le soglie: terzili di `sbil_14` e di `pct_14` sulle barre di tutte le monete insieme, mediana di
   `assorb_14`. Le scrive nel log con la data. Solo dopo calcola i rendimenti.
2. Le 36 configurazioni come trigger (prima barra vera), long e short, agli 8 orizzonti, misurate dalla rosa.
3. **Prima il lordo** (c'è informazione?): tabella con scarto lordo, t lordo, eventi, edge minimo visibile.
4. **Poi il netto** con il funding della regola 4 di §4 (funding meno quello della stessa ora): le stesse colonne al
   netto.
5. **Curva per orizzonte:** per ogni configurazione × lato, una riga con gli 8 valori, lordo e netto: dove l'effetto
   compare e dove sparisce.
6. **Gemello a ingresso casuale:** per ogni configurazione × lato × orizzonte, 50 estrazioni con lo stesso numero di
   eventi per moneta, pescati fra le barre usabili della rosa della moneta, seme fisso, misurati come la
   configurazione: EV mediano e quanti dei 50 fanno meglio.
7. Le soglie trovate al punto 1 diventano `SOGLIE_FLUSSO` del lavoro 4 (§8, decisione 3).

**Tempo stimato:** Fase A, la preparazione della cella 1 con 8 orizzonti per timeframe (§1 e), circa 20–25 minuti per i
quattro timeframe, più lo scaricamento di M30 e H2 fino alla fine della ricerca (pochi minuti). Fase B: colonne 2 s,
rosa di 72 trigger × lato su M15 meno di un minuto, gemello 28.800 estrazioni in pochi secondi.

**Prove:** nessuna riga nel conto, né per la Fase A (`86` §4) né per la Fase B (§8, decisione 7). Il resoconto della
Fase B scrive quante prove ha visto: 36 configurazioni × 2 lati × 8 orizzonti = **576 per timeframe**. Le stesse
configurazioni entrano nel conto quando la rosa della fabbrica le misura, a ogni ricerca (lavoro 4).

### §6.1 · Resoconto della Fase A (05/12)

Resoconto completo fuori dal repo: `Analisi_fabbrica_fuori_repo/20261205_fase_A_intraday/resoconto_fase_A.md`, CSV in
`risultati/`. Pezzo di ricerca fino al 24/07/2023 21:00 UTC (20:00 su H2); collaudo al bit con la cella 1 passato su
M15, M30, H1, H2 (9.105, 9.084, 8.556, 8.730 righe, zero differenze); funding uguale a `funding_per_trade` in 160 casi
su 160; **94.600 prove viste**, nessuna riga nel conto. Su H2 tolti 14 blocchi (fuori su H1 o su H4), con il motivo nel
resoconto. Tempo della preparazione della cella 1 con 8 orizzonti: M15 568 s, M30 301, H1 164, H2 106.

Costo di andata e ritorno circa 0,020 ATR su ogni timeframe; scarto lordo, mediana del valore assoluto, a 128 barre:
M15 0,004, M30 0,009, H1 0,018, H2 0,056. Trigger × lato con t netto ≥ 1,96 ad almeno un orizzonte, con il funding
intero (regola 4 di prima) / con il funding meno quello medio (lettura del revisore dai CSV; prima delle due metà):

| | long | short | attesi per sola fortuna, per lato |
|---|---|---|---|
| M15 | 2 / 2 | 0 / 0 | circa 161 |
| M30 | 4 / 7 | 6 / 3 | circa 160 |
| H1 | 7 / 25 | 317 / 10 | circa 151 |
| H2 | 23 / 50 | 230 / 14 | circa 154 |

Con il funding intero gli short passavano per il funding incassato, non per il trigger (H2 a 128 barre: lordo −0,040,
costo 0,020, funding incassato 0,074, netto +0,014). Per questo Mattia ha scelto la regola 4 nuova (`86` decisione 11)
e la Fase B su M30, H1, H2 (`86` decisione 12). Numeri senza verdetto.

**Dopo la Fase A: i resoconti del 05 e 06/12** (fuori repo, in `Analisi_fabbrica_fuori_repo/`; solo pezzo di ricerca,
salvo il test della regola; nessuna riga nel conto; numeri senza verdetto).

- **Fase B** (`20261205_fase_B_flusso`): **la parte del flusso è sbagliata**. Le maschere delle 36 configurazioni erano
  allineate per posizione invece che per data e ora: ogni evento del flusso è misurato 300 barre dopo. Valgono le soglie
  e i trigger di prezzo.
- **Fase B corretta** (`20261206_misure_rapide/resoconto_fase_B_corretta.md`): flusso allineato per data e ora, costo
  taker, funding relativo. Trigger × lato che passano ad almeno uno degli 8 orizzonti (t netto ≥ 1,96 e due metà nette
  positive), long / short:

| | flusso | attesi per sola fortuna, per lato | trigger di prezzo | attesi per sola fortuna, per lato |
|---|---|---|---|---|
| M30 | 0 / 1 | 3,2 | 7 / 3 | 160,5 |
| H1 | 2 / 1 | 3,1 | 24 / 9 | 151,2 |
| H2 | 1 / 1 | 3,0 | 48 / 14 | 154,2 |

- **Misure rapide** (`20261206_misure_rapide/resoconto_misure_rapide.md`). Misura 1, il flusso per decili su tutte le
  barre: differenze alto − basso con |t| ≥ 1,96 in **112 su 384** (89 positive, 23 negative; attese per sola fortuna
  19,2). Misura 2, la rosa con tre costi (taker / maker / zero; il maker è un limite superiore: ogni ordine limite
  eseguito): trigger di prezzo che passano, long e short insieme, M30 10 / 61 / 586, H1 33 / 123 / 352, H2 62 / 164 / 450.
- **Test di una regola sola** (`20261206_test_regola_flusso/resoconto_test.md`): `sbil_14` in H1, long nel decile 10 e
  short nel decile 1, uscita dopo 8 barre, costo taker e funding veri; netto medio per trade (long e short insieme):

| pezzo | trade | netto ATR | netto bp | lordo bp |
|---|---|---|---|---|
| ricerca | 5.623 | +0,0044 | −1,73 | +12,11 |
| selezione | 2.019 | +0,0095 | +0,92 | +11,99 |

---

## §7 · Ordine e tempi di lavoro

Un ramo e una PR per lavoro; le fasi A e B non hanno PR di codice (il resoconto entra in questo file).

| passo | dopo | tempo di lavoro (stima) |
|---|---|---|
| Fase A | il via | 3–4 ore |
| Lavoro 1 | il via | 4–6 ore |
| Lavoro 2 | lavoro 1 | 3–4 ore |
| Lavoro 3 | Fase A | 5–7 ore |
| Fase B | lavori 1–2 | 3–4 ore |
| Lavoro 4, fabbrica | Fase B e il via | 5–7 ore |
| Lavoro 4, ML (in ML1–ML3) | lavoro 4 fabbrica, Q9 di `85` | +7–11 ore sui lavori di `85` |

I lavori 1–2 e la Fase A sono indipendenti: si possono fare in qualunque ordine.

---

## §8 · Le decisioni di Mattia (05/12)

Dopo la prima revisione (nessun rilievo bloccante). Nessuna riapre una decisione di `86` §2.

**1 · Come si legge il volume comprato: la `fetch_ohlcv` di oggi, più la sua risposta grezza**
(`enableLastJsonResponse`). Nessuna funzione nuova di ccxt, quindi l'elenco delle funzioni ammesse di `CLAUDE.md` non
cambia; candele e volume comprato vengono dalla stessa risposta e sono sempre la stessa barra (§2).

**2 · H2 nella Fase A: solo nello script, fuori dal repo.** H2 si scarica con `fetch_ohlcv` «2h»; sono ammessi i blocchi
ammessi sia su H1 sia su H4, e il resoconto li elenca (§6). Nel repo non si tocca niente prima di sapere se H2 serve.

**3 · Le soglie dei blocchi di flusso: calcolate una volta**, all'inizio della Fase B, sul suo pezzo di ricerca (5
monete insieme), e scritte nel codice come numeri fissi (`SOGLIE_FLUSSO`). Sono fissate prima di vedere un rendimento,
uguali in ricerca, selezione, cassaforte e live, e il pezzo di ricerca di ogni ricerca dopo contiene quello della Fase B.

**4 · I blocchi di flusso: solo nella fabbrica** (`blocchi.py`). Lab e Grid Search restano identici, e Bybit, che non ha
il dato, non si tocca (§5.1).

**5 · I numeri fissi dei modelli ad alberi: valori prudenti, uguali per i tre:** 200 alberi, passo 0,05, profondità 3,
circa 200 casi per foglia (AdaBoost: 200 alberi di profondità 2, passo 0,5), seme 0, un thread. Con un segnale debole
foglie grandi e passi piccoli imparano meno rumore; la traduzione di «200 casi per foglia» in ogni libreria e il suo
collaudo sono in §5.2.

**6 · La scelta fra i modelli: il modello come la quota.** In ogni gruppo resta la strategia con il t di selezione più
alto fra modelli e quote, logistica compresa: una regola sola, la stessa di `85` §7, e il controllo «gli alberi battono
la logistica?» si legge nella tabella (§5.2).

**7 · La Fase B nel conto: nessuna riga**, come la Fase A. Il resoconto scrive quante prove ha visto (576 per
timeframe); le stesse configurazioni entrano nel conto quando la rosa della fabbrica le misura (§6).

**8 · I timeframe della Fase B: M30, H1, H2**, scelti da Mattia dopo la Fase A (05/12, `86` decisione 12). H2 solo
nello script della Fase B, come nella Fase A (§6).

**9 · Il funding nella rosa: funding meno quello della stessa ora** (05/12, dopo la Fase A, `86` decisione 11): la
regola 4 di §4. Sostituisce il funding intero della prima versione.

---

## §9 · Cosa ho letto

- `CLAUDE.md`, `docs/86` (tutto), `docs/77` («Cosa cerchiamo», decisioni, lavori 1–4, regole), `docs/78` §3, `docs/62`
  §4, `docs/82` §3, §8, §14, §15, §16, `docs/85` dal ramo della PR #127 (tutto).
- Codice, in sola lettura: `engine/aggiorna_dati.py`; in `engine/exchange.py` `leggi_csv`, `controlla_storico`,
  `apri_exchange`, `scarica_storico`, `salva_csv`, `_importi_funding`, `funding_per_trade`, `funding_avanti`; in
  `engine/fabbrica/` `dati.py` (testa, `impronta_pezzo`), `cache.py` (testa, `INDICATORI`), `blocchi.py` (testa,
  `CALCOLI_NUOVI`, trigger generati), `rosa_lista.py` (`base_moneta`, `_misura`, `misura_trigger`, `misura_rosa`),
  `valutatore.py` (`Costi`, `netti`), `ricerca.prepara`, `config.py` (`config_standard`, `budget_massimo`);
  `motore_veloce._ciclo` (l'uscita a tempo); `giudizio.soglia_rumore_orizzonte`; `binance.parse_ohlcv`,
  `binance.fetch_ohlcv` e `bybit.parse_ohlcv` di ccxt 4.5.78.
- Sull'exchange (05/12): 15 richieste pubbliche `fetch_ohlcv` con la risposta grezza (Binance perp BTC su 8 timeframe
  e la barra più recente, ETH, XRP, SOL, ADA su M15, Binance spot BTC, Bybit perp BTC). Nessun file scritto.
- Due script fuori dal repo, su dati inventati: il tempo delle colonne di flusso (§3) e la simulazione della fortuna con
  3 e 8 orizzonti (§4).
- **Niente** della selezione, della cassaforte, dello studio o delle ricerche su disco.
