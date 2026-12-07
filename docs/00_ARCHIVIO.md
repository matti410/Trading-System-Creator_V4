# 00 · Archivio: riferimenti e storia

**Cos'è:** il testo di `00_SCOPO_E_STATO.md` com'era il 21/10/2026, prima della
divisione decisa da Mattia lo stesso giorno. Lo **stato attuale** sta in
`00_SCOPO_E_STATO.md` (1–2 pagine); qui restano, invariati, i riferimenti e la
storia: le regole del metodo passo per passo, i moduli e le firme, il catalogo,
il collaudo, «Cosa manca AL TOOL» (i punti numerati che altri documenti citano
come «`00` punto 3», «`00` punto 4»…), le scoperte, il resoconto «Dove siamo»
fino al 21/10, le convenzioni.

**Quando si legge:** solo se il lavoro lo richiede, e solo la sezione utile
(`CLAUDE.md`, «Cosa leggere»). Le date e i numeri sono quelli del 21/10: dove
lo stato attuale dice altro, vale lo stato attuale.

**Sezioni:** Cos'è questo progetto · La regola che viene prima di tutte · Il
metodo: i sette passi (con le regole passo per passo) · Dove sta cosa (elenco
dei documenti) · Cosa c'è nel tool (dati e tempo, motore di ricerca, firme
utili, catalogo, collaudo) · Cosa manca AL TOOL (punti 1–8) · Problemi aperti
nel codice esistente · Scoperte da non perdere · Dove siamo (19–21/10) ·
Convenzioni di lavoro.

**Repo (pubblico):** `github.com/matti410/Trading-System-Creator_V4`
**Notebook:**
- `Trading_System_Lab_Crypto.ipynb` — il laboratorio guidato in nove passi sui
  dati da exchange, senza codice nelle celle (chiama `engine/vetrina.py`);
- `Trading_Grid_Search_v4_backtesting.ipynb` — la ricerca completa, usata sui
  symbol da exchange;
- `Collaudo_Catalogo.ipynb` — il collaudo del catalogo delle condizioni;
- `archivio/Trading_System_Lab.ipynb` — il laboratorio sul broker CFD: **sospeso dal
  20/10/2026, non mantenuto** (resta nel repo, non si aggiorna e non si collauda).

Girano in locale (dati da `dati/`) e su Colab (dati da Google Drive,
`Il mio Drive/Trading-System-Creator_V4/dati/`). I CSV non sono su GitHub.

---

## Cos'è questo progetto

**Uno strumento per scovare strategie di trading.** Una base, che cresce
aggiungendo condizioni di ingresso, filtri, uscite, diagnostiche.

**Perimetro (decisione di Mattia del 20/10/2026, `63` §10.0): solo crypto da
exchange** — Binance e Bybit, spot e perpetual, BTC, ETH, SOL, XRP. Il lato
broker (MT5, CFD, EURUSD e gli altri 8 symbol) è **sospeso**: codice, test,
notebook e dati restano nel repo e si possono riaprire, ma non si sviluppano e
non si usano per misurare. `scarica_dati.py` (MT5) non si usa.

Non è la ricerca di un edge su un symbol. Il **dataset di sviluppo** e della
prova di identità è **BINANCE_PERP_BTCUSDT** M15 (dal 2/1/2020, long e short):
fa girare il codice e fa emergere i difetti degli strumenti. Il giro completo
«su un symbol diverso» si fa su **BYBIT_SPOT_ETHUSDT** (altro exchange, spot,
solo long, altra moneta). Fino al 19/10 il dataset di sviluppo era EURUSD M15:
le misure citate più sotto su EURUSD sono di quel periodo.

---

## LA REGOLA CHE VIENE PRIMA DI TUTTE

> **I risultati sui dati non sono il metro di giudizio del progetto.**

Quando una condizione non produce nulla su EURUSD, **la risposta corretta è
«bene, il tool funziona e me lo dice»**, non «questa strada è morta».

Concretamente, quando si lavora qui:

- **Non si commenta se un sistema "tiene" o no**, a meno che non venga chiesto
  esplicitamente.
- **Non si propone di cambiare asset, famiglia di segnali o approccio** perché
  i `t` sono bassi. Quella è una decisione di ricerca, e la prende Mattia.
- **Non si scrivono conclusioni tipo «capitolo chiuso», «non è un edge da
  inseguire», «la pipeline gira a vuoto».** Sono fuori scopo.
- I numeri che escono dai run servono a **collaudare il tool**: dicono che il
  codice gira, che le occorrenze sono plausibili, che i segni sono coerenti.
  Si riportano come collaudo, non come verdetto.

È stato ripetuto molte volte. Se una risposta scivola nel giudizio sui
risultati, è un errore da correggere, non una sfumatura.

---

## Il metodo: i sette passi

L'ordine conta: ogni passo riceve **congelato** quello che hanno scelto i
passi prima, e non lo ritocca. Ogni scelta «il migliore fra tanti» è una
prova in più nel conteggio dei test multipli (soglia di rumore, `02`).

| passo | cosa si decide | dove (ricerca · Lab) |
|---|---|---|
| 1 | **Orizzonte**: a quante barre si guarda l'effetto di un trigger (H) | event study · Lab 1–2 |
| 2 | **Ingressi**: quali trigger, long e short come candidati separati; la rosa li suggerisce | event study, `rosa_entry` · Lab 3a–3b |
| 3 | **Uscite**: a tempo (sempre attiva, il paracadute), a regola, stop e target adattivi; la rosa dei sistemi | `exit_search_bt`, `rosa_sistemi` · Lab 4–4b |
| 4 | **Giudizio del sistema base** | `giudizio.py` |
| 5 | **Filtri**, uno alla volta, sopra il sistema base | `filter_search_bt`, `due_meta`, `confidenza` · Lab 5 |
| 6 | **Out-of-sample**: la prova sui dati mai visti | Sessione 4 · Lab 6 |
| 7 | **Monte Carlo, money management e sizing** | `montecarlo`, `money_management` · Lab 7 e 9 |

Le regole che valgono passo per passo:

- **Passi 2 e 3, la rosa (dal 18/10).** Dopo l'event study e dopo la ricerca
  delle uscite il tool **suggerisce** un gruppo di candidati (`engine/rosa.py`):
  t netto con la quota di falsi positivi al 20% (Benjamini–Hochberg), positivo
  sulle due metà dell'in-sample, una famiglia ciascuno e |ρ| ≤ 0,3 sui profitti
  giornalieri. Stesso H, solo in-sample. È un cancello per proporre, non per
  validare: la scelta resta di Mattia e i cancelli dei passi 4–6 non cambiano
  (`02`, «La rosa dei candidati»).
- **Passo 3.** Stop e target **non si ottimizzano**: sono un metodo adattivo
  (percentile delle escursioni recenti, `soglie_adattive`), acceso o spento.
  Spenti di default dal 17/9.
- **Passo 4.** **Nessuna soglia automatica decide se un setup ha un edge
  sfruttabile.** Il tool automatizza solo la bocciatura, che è verificabile
  (EV negativo, `t` sotto il rumore, pochi trade): gli esiti sono SCARTATA,
  CAMPIONE CORTO, DA VALUTARE, e da lì decide chi conduce la ricerca.
- **Passo 5.** Entry e uscita restano congelate; si prova **un'idea alla
  volta** (un filtro, o una coppia long/short con lo stesso `pair`). Decide il
  confronto *tenuti vs scartati* dentro il sistema base, oltre la soglia di
  rumore; chi passa deve reggere su **entrambe le metà** dello storico
  (`due_meta`). Sotto il centinaio di trade filtrati ci si ferma (CAMPIONE
  CORTO). La confidenza dei segnali si costruisce e si prova **sopra il filtro
  scelto** (`congela_filtro`), non sul setup nudo. Le quattro regole dei filtri:
  1. `direction=0` solo se usa davvero la sola magnitudo, mai il segno di una
     grandezza con segno;
  2. la finestra del percentile rolling dev'essere molto più larga della
     finestra del valore che classifica;
  3. mai un filtro in OR su due rami opposti: si tengono separati, uno per
     direzione;
  4. nessun filtro sempre vero o sempre falso.
  La pipeline Trend Following applica il filtro nella stessa direzione
  dell'entry (conferma); una Mean Reverting, se ripartirà, lo userà rovesciato.
- **Passo 6.** L'out-of-sample **si apre una volta sola**, a ricerca
  in-sample conclusa. Se lo guardi, cambi qualcosa e lo riguardi, è diventato
  parte della ricerca: quell'out-of-sample è **speso** per quel setup.
- **Passo 7.** Il money management si calibra sull'**in-sample** e si applica
  all'out-of-sample senza ritocchi (`61`).

---

## Dove sta cosa

**Il codice sta sul repo**, i documenti in `docs/`. Nei documenti ci stanno le
**decisioni**, il perché di una scelta, le trappole trovate, le convenzioni.
Le istruzioni per Claude Code sono in `CLAUDE.md`.

| | documento | cosa contiene |
|---|---|---|
| 00 | questo | scopo, metodo, stato, cosa manca |
| 02 | `02_KPI_E_GIUDIZIO.md` | i criteri di lettura di un risultato, le soglie di rumore |
| 10 | `10_DATI_FUSO_BROKER.md` | la regola del fuso del broker, verificata |
| 11 | `11_DATI_QUARANTENA.md` | quarantena, sessioni, entry-metro |
| 20 | `20_CONDIZIONI_TEMPO.md` | E22, E23, F20–F22 e le trappole trovate |
| 21 | `21_COLLAUDO_CATALOGO.md` | test di lookahead e degenerazione su tutto il catalogo, comportamenti di `backtesting.py` |
| 50 | `50_IDEE_DA_ARTICOLI.md` | come trascrivere le idee delle fonti in condizioni: flusso, scheda, convenzioni, trappole, collaudo, consegna, registro delle idee, filtri di regime, sentiment, multi timeframe, lavoro in locale (dati, fuso, pip e costi per symbol) |
| 51 | `51_INDICATORI_TRADINGVIEW.md` | specifica dei 7 indicatori TradingView tradotti in condizioni (13–15/10) |
| 60 | `60_MONEY_MANAGEMENT.md` | incarico di studio sul money management (libro di Unger) |
| 61 | `61_PROPOSTA_MONEY_MANAGEMENT.md` | proposta, decisioni e cosa è stato fatto nelle fasi 0–3 del money management |
| 62 | `62_ATLANTE_E_FLUSSO.md` | incarico di studio: unità di rischio, funding dei perpetual, atlante del trigger, mercato nullo (20/10) |
| 63 | `63_PROPOSTA_ATLANTE_E_FLUSSO.md` | la proposta, il controllo con i documenti di progetto e le decisioni di Mattia (perimetro solo crypto in §10.0, piano rivisto il 21/10 in §10.3) |
| 64 | `64_MOTORE_VELOCE.md` | incarico di studio: un motore di backtest proprio, stessi trade di `backtesting.py`, almeno 50 volte più veloce (21/10); proposta attesa in `65` |
| 66 | `66_PROPOSTA_ATLANTE_TRIGGER.md` | la proposta dell'atlante del trigger (lavoro C): celle senza lookahead, dove entra nel Lab e nel notebook, soglia cumulata, tempi, test, decisioni di Mattia (§13) e realizzazione (§14) (22–23/10) |
| 65 | `65_PROPOSTA_MOTORE_VELOCE.md` | la proposta del motore veloce: inventario dei comportamenti di `backtesting.py`, prototipo confrontato con l'oracolo, tempi, il capitale simulato che si esaurisce, domande (21/10) |
| 93 | `93_QUARANTENA_TRADE_E_COSTI.md` | quarantena applicata ai trade e costi del conto Standard (5/10) |
| — | `GUIDA_ANALISI_FONTI.md` | guida per Mattia: come portare una fonte (articolo, video, libro) fino al codice |

Le vecchie note tenute su claude.ai (roadmap, ramo ML, audit, celle da
incollare) non servono più: quello che contenevano di ancora valido è qui
sopra (il metodo) o nel codice e nei test. Il ramo ML è un altro repo
(`Trading-System-Pipeline-ML`).

---

## Cosa c'è nel tool

### Dati e tempo — la base

| modulo | cosa fa |
|---|---|
| `scarica_dati_crypto.py` | scarica dagli exchange (ccxt, sola lettura, senza chiavi) i CSV in `dati/` — l'unico scaricatore in uso dal 20/10 |
| `scarica_dati.py` | scarica da MT5 (sola lettura) i CSV M15 in `dati/` — **sospeso dal 20/10/2026** |
| `engine/mt5_interaction.py` | le funzioni di lettura da MT5 usate da `scarica_dati.py` |
| `engine/simboli.py` | **unica fonte** di pip, classe, contratto, valuta, lotti e leva per symbol (`pip_symbol`, `info_symbol`, `lotti_symbol`, `leva_symbol`) |
| `engine/broker_tz_diagnostic.py` | diagnosi del fuso, `to_utc_index()` |
| `engine/quarantena.py` | `verifica_indice_utc()`, `quarantena()` |
| `engine/quarantena_trade.py` | segnali in quarantena scartati nei motori, spread del rollover sui trade |
| `engine/sessioni.py` | catalogo sessioni in ora locale, `in_sessione()`, `barre_da_apertura()` |
| `engine/livelli.py` | `range_finestra()`, `giorno_fx()`, `al_ultima_apertura()`, `primo_del_giorno()` — vedi `20` trappole 4–5 |
| `engine/indicatori.py` | `aggiungi_indicatori(df)` e tutti gli indicatori nuovi (regola: solo qui) |

**Symbol in uso (dal 20/10/2026):** i 16 da exchange di `SIMBOLI_EXCHANGE`
(Binance e Bybit × spot e perpetual × BTC, ETH, SOL, XRP; M15 dal 2/1/2020 o
dalla prima barra disponibile), scaricati con `scarica_dati_crypto.py`.
**Sospesi** (dati ancora in `dati/`, non si usano per misurare): EURUSD,
GBPUSD, USDJPY, NZDUSD, BTCUSD, US500, USTEC, XAUUSD, DE40 del broker. USDCAD
escluso (in M15 solo da gennaio 2025).

### Motore di ricerca

| modulo | passo |
|---|---|
| `engine/event_study.py` | 1–2, orizzonti e ingressi |
| `engine/exit_search_bt.py` | 3, uscite; `_StrategiaGenerica` è la strategia di tutti i backtest (dal 17/10 legge le colonne per indice: più veloce, stessi trade); dal 23/10 `perc_sl` / `perc_tp` anche per lato (`per_lato`) |
| `engine/motore_veloce.py` | il motore di backtest veloce (dal 21/10, `65`): stessi trade di `_StrategiaGenerica` su `backtesting.py` al bit, circa 100 volte più veloce; dal 21/10 (E3) è il predefinito; `motore="bt"` = la libreria, che resta l'oracolo dei test |
| `engine/giudizio.py` | 4, t, P(EV<0), soglia rumore, scheda, verdetto |
| `engine/filter_search_bt.py` | 5, filtri; dal 17/10 i backtest girano su più processi (`processi=None` automatico, `1` in sequenza: stessi risultati, `test_velocita.py`) |
| `engine/due_meta.py` | 5, stabilità sulle due metà |
| `engine/famiglie.py` | collaudo e scelta delle condizioni: sovrapposizioni, somiglianze, famiglie (dal 17/10) |
| `engine/rosa.py` | 2–3, la rosa dei candidati: entry dopo l'event study, sistemi dopo le uscite (dal 18/10) |
| `engine/atlante.py` | 2–3 e 5, l'atlante del trigger: entry × cella (volatilità × trend, sessione, basis), scarto dal mercato della cella e netto; le celle scelte come filtri del passo 5 (dal 22/10, `66`); dal 23/10 `qualunque_ora` per i trigger a orario (`66` §15) |
| `engine/stagionalita.py` | 1–3, profilo orario e baseline oraria della rosa; fasce larghe una barra, per ogni timeframe (dal 18/10); `profilo_orario(unita=)` in bp sulle crypto (23/10) |
| `condizioni_orarie.py` | 2–3, entry e uscite a orario: `ORA_LONG_@HH:MM`, `ORA_SHORT_@HH:MM`, `X_ORA_@HH:MM`, `X_INVERSIONE_TREND` (dal 19/10) |
| `engine/confidenza.py` | 5, confidenza dei segnali: griglia volatilità × trend, soglia come filtro |
| `engine/volatility_features_engineering.py` | file di Mattia, invariato: `confidenza.py` usa `feat_historical_volatility` e `build_labels` |
| `engine/montecarlo.py` | 7, yardstick 10/20/40/100 trade, Monte Carlo, sizing, grafici; `bp_per_dataset`, lo stress test delle crypto in bp (23/10, `61` §15) |
| `engine/money_management.py` | 7, modulo puro (solo numpy e pandas): rischio fisso, secure f, Kelly e optimal f come riferimento, Monte Carlo moltiplicativo, tabella di controllo, z-score; dal 23/10 `controlla_storia` (P1, storia vera a tratti) e `confronto_esposizione_fissa` (P3) (`61` §15) |
| `engine/mm_adattatore.py` | 7, dai trade del V4 alla tabella del money management: rischio a stop o a volatilità, valore del pip trade per trade |
| `engine/costi.py` | costi per strumento; lo spread usato dai notebook è il listino del conto Standard (`SPREAD_LISTINO_PIPS` in `vetrina.py`) |
| `engine/exchange.py` | dati e costi da exchange crypto (dal 19/10): commissioni di listino, lettura dei CSV, scaricamento con ccxt in sola lettura, controlli dei dati (`50` §12) |
| `engine/metriche.py` | `avg_trade` / `avg_trade_netto` / `costo_pips` |
| `engine/controlli.py` | `avviso_capitale`: avvisa quando il prezzo supera il capitale |
| `engine/vetrina.py`, `vetrina_verifica.py`, `vetrina_trigger.py` | le nove schermate dei due Lab; `carica_storico` e `costi_storico` leggono dati e costi per tutti e tre i notebook (dal 19/10) |
| `engine/splitting.py`, `equity_plot.py`, `alpha_ops.py`, `vwap_ops.py`, `registry.py`, `collaudo_catalogo.py` | supporto |

Firme utili:

```python
# engine/costi.py
parametri_backtest(symbol, bars=None, valuta_conto="USD", percentile=75.0,
                   spread_pips=None, usa_mt5=True) -> {"spread":…, "commission":…}
deriva_costo_nel_tempo(...)     il costo anno per anno — obbligatorio su BTCUSD

# engine/giudizio.py
t_stat(pips) · t_welch(a, b) · p_ev_negativo(pips) · ic_ev(pips)
soglia_rumore(k, alpha=0.05)    Šidák; k=17 → 2,97 · k=42 → 3,23
tenuti_scartati(...) · drawdown_montecarlo(pips) · scheda_strategia(...) · verdetto(...)

# engine/confidenza.py
congela_filtro(fs, filtro_scelto)                              -> (entry_long, entry_short) con il filtro dentro
congela_confidenza_nota(entry_l, entry_s, conf_l, conf_s)       -> entry ristrette ai segnali a confidenza nota
cella_contesto(df, direzione, finestra=500, finestra_vol=20)   -> 0..3
esiti_trade(trades, df, pip_size, commission, unita="pips")    -> una riga per trade (bp: anche bp_netti)
confidenza_rolling(df, esiti, direzione, finestra_trade=500, min_obs=30, unita="pips")
registra_filtro_confidenza(soglie, conf_long=, conf_short=, metrica="pips_medi", costo_bp=None)
        # metrica="bp_medi": soglie = multipli di costo_bp, nomi CONF_BP_MEDI_0.5C (22/10/2026)
costo_andata_ritorno_bp(costi)                                 -> (2 x commission + spread) x 10.000
soglie_confidenza(nomi)                                        -> il valore vero di ogni soglia
report_calibrazione(esiti, df, split, conf_long=, conf_short=, mostra_oos=False, unita="pips")
plot_oos_confidenza(trades_senza, trades_con, pip_size, commission, unita="pips")

# engine/atlante.py (22/10/2026, docs/66)
atlante(df_is, H, pip, costi=None, funding=None, nomi=None, assi=None, unita="bp",
        min_eventi=200, q=0.20, fuso=..., mostra=None) -> una riga per entry x cella;
        attrs["k_misurate"] = le celle misurate (il k del passo 5 nella strada B)
celle_atlante(df, direzione) · celle_che_passano(tab, trigger)
registra_filtri_cella(df_storico, cella_long, cella_short) -> i filtri CELLA_… su richiesta
nome_filtro_cella(cella_long, cella_short)                  -> il nome della riga del passo 5
# engine/indicatori.py: volatilita_durata, trend_durata, cella_vol_trend,
#     sessione_ingresso, basis_alta, barre_per_durata (durate in ore, almeno 20 rendimenti)
# engine/filter_search_bt.py: run_filter_search_bt(..., k_prove=None) -> .rimisura

# engine/collaudo_catalogo.py
verifica_lookahead(df_grezzo, prepara=aggiungi_indicatori, tagli_per_condizione=5)
verifica_degenerazione(df, min_occorrenze=30, copertura_max=0.95, distanza_grappolo=8)
condizioni_registrate() · tagli_standard(indice) · mercato_sintetico()
```

Sul lato broker (sospeso dal 20/10) il conto di riferimento è il **Standard**:
costo tutto nello spread, commissione zero. Uno spread che manca nel listino non si inventa: il notebook
si ferma e indica la riga da aggiungere (`50` §12). Sui symbol da exchange
(dal 19/10) il costo è la commissione taker per lato del listino dell'exchange,
livello base, più uno spread di un passo; dal 21/10 sui perpetual anche il
funding, trade per trade (`63` §5, `50` §12, «Dati da exchange crypto»).

### Catalogo delle condizioni

| file | contenuto |
|---|---|
| `entry_long.py` / `entry_short.py` | 36 entry long e 35 short accese (fino a E41); 21 spente nello sfoltimento del 17/10 |
| `entry_composita.py` | entry composte: più trigger in OR sullo stesso lato |
| `entry_metro.py` | 5 entry-metro temporali per lato (righello, non candidate) |
| `filter_conditions.py` | 35 filtri accesi (fino a F40); 12 spenti nello sfoltimento del 17/10 |
| `vwap_regime_filter_conditions.py` | 5 filtri di regime VWAP |
| `exit_long.py` / `exit_short.py` | 5 uscite a regola per lato |

Con tutto registrato (metro short comprese) il registry contiene **129
condizioni**: 81 entry (71 vere e 10 metro), 38 filtri, 10 uscite (conteggio del
19/10: 117 dopo lo sfoltimento del 17/10, un rappresentante per famiglia, `50`
§10 septies, più le quattro entry del momentum intraday del 18/10 e le quattro
delle coppie di ore UTC e le due del momentum dopo un salto e le due dei quintili giornalieri del 19/10; prima dello
sfoltimento erano 152). Le entry e le uscite a orario (`condizioni_orarie.py`)
e le composite non sono nel conto: si registrano su richiesta. Le condizioni spente hanno la riga del dizionario tra
commenti con il motivo: la funzione resta e si riattiva togliendo il `#`.

I filtri di confidenza (`CONF_…`) non sono nel catalogo: nascono nel notebook,
da `registra_filtro_confidenza`, dopo il sistema base. Non passano dal collaudo
del catalogo (non sono funzioni del solo prezzo); il loro lookahead lo verifica
`test_confidenza.py` troncando l'intera catena backtest → esiti → confidenza.

Non c'è caricamento automatico per scansione di cartella: la registrazione è
esplicita, con funzioni tipo `registra_trigger_long()` che scorrono un
dizionario. **Per aggiungere una condizione servono due cose: la funzione, e la
riga nel dizionario del suo file.** Un *file* di condizioni nuovo va aggiunto
anche alla lista `REGISTRAZIONI` di `Collaudo_Catalogo.ipynb`.

### Collaudo

**Suite da terminale (19/10, dati da exchange crypto): 32 file `test_*.py`, 1227 test, tutti superati**
(pandas 3.0.6, in locale). Si lanciano dalla cartella del progetto, su Windows
con `PYTHONIOENCODING=utf-8`; l'ultima riga di ognuno dev'essere
`RISULTATO: n/n test superati`. Alcune parti leggono i CSV di `dati/` e, se
mancano, si saltano da sole (`test_money_management.py` invece si ferma e lo
dice).

**Notebook `Collaudo_Catalogo.ipynb`** (*Esegui tutto*, 2–3 minuti):
A1 trappole di lookahead · A2 casi di degenerazione · B lookahead sul catalogo
intero (atteso: 0 LOOKAHEAD) · C degenerazione su EURUSD vero · D e E
comportamenti di `backtesting.py`. Dettagli in `21_COLLAUDO_CATALOGO.md`.

**Versioni bloccate:** `TA-Lib==0.8.1`, `backtesting==0.6.6`, `numba==0.68.0`
(dal 21/10, per il motore veloce) nella cella di avvio dei notebook. Si cambiano
solo insieme, poi si rilancia il collaudo: la sezione D e `test_motore_veloce.py`
dicono se il tool regge.

**Suite rapida (dal 21/10, `65` §13):** `python suite_rapida.py` sceglie le
suite legate al codice cambiato rispetto a main e le fa girare tre alla volta in
2–3 minuti; serve durante il lavoro. **Prima di ogni Pull request la suite
completa:** `python suite_rapida.py --tutte` (una suite dopo l'altra, circa 32
minuti; non serve `PYTHONIOENCODING`). `--motore veloce` le fa girare con il
motore veloce.

**Da rilanciare ogni volta che si aggiunge una condizione.**

---

## Cosa manca AL TOOL

In ordine di importanza per uno strumento che deve scovare strategie.

### ~~1. Nessun test di lookahead sull'intero catalogo~~ — FATTO il 24/9

`verifica_lookahead` in `engine/collaudo_catalogo.py`, per troncamento, su ogni
condizione registrata e su ogni indicatore. Al primo giro ha trovato un
lookahead vero in `range_finestra` (E22, F21), corretto. Vedi `21`.

### ~~2. Nessun controllo di degenerazione automatico~~ — FATTO il 24/9

`verifica_degenerazione`, stesso modulo. Si legge sui dati veri, senza
promosso/bocciato. Vedi `21`.

### ~~3. Il conteggio dei test multipli~~ — fatto per chiamata il 24/9, il cumulato il 22/10 (soglia cumulata, `63` §10.3)

Ogni passo che sceglie «il migliore fra tanti» calcola da sé la soglia di
rumore sulle prove di **quella chiamata** e mette la colonna `oltre_rumore`:

- **event study** (passi 1–2): k = entry misurate, più la scelta del picco
  sull'orizzonte (`soglia_rumore_orizzonte`);
- **uscite** (passo 3): `t_stat` sui pips netti e soglia di Šidák sulle righe;
- **filtri** (passo 5): le soglie di confidenza sono righe di una loro
  chiamata: contano solo fra loro.

Tarate su entry casuali: sezione E del notebook di collaudo, vedi `21`.

**Resta aperto:** le prove dei passi precedenti non si sommano (entry → uscite →
filtri → confidenza). Ogni soglia è un pavimento. Per le idee che arrivano da
fonti testuali il conto cumulato lo tiene a mano il registro di `50` (§10).

**Come si chiude (decisione di Mattia del 21/10, `63` §10.3): la soglia
cumulata.** Il Lab conterà le prove di tutta la catena (trigger misurati nella
rosa, uscite provate, filtri provati; con l'atlante, le celle) e mostrerà sotto
la scheda la soglia di Šidák su quel totale («con tutte le scelte fatte, il
caso arriva fino a t = X»). È istantanea, vale per ogni symbol, timeframe e H,
ed è prudente: tratta le prove come indipendenti, quindi è un po' più severa
del vero. Solo informativa: i cancelli di `02` non cambiano. È il lavoro 3 del
nuovo ordine, dopo il motore veloce. Prende il posto del **mercato nullo**
(`63` §7), che serviva a rendere più precisa la stessa soglia ma richiede ore di
calcolo per ogni symbol × timeframe × H: il suo codice (PR #42) resta nel repo,
fermo, per una verifica una tantum se un giorno servirà. La difesa indipendente
resta l'out-of-sample aperto una volta sola.

**Fatto il 22/10/2026 (ramo `soglia-cumulata`).** Il Lab conta, nella
sessione, i trigger misurati (schermata 2), i sistemi provati per ogni
impostazione diversa delle uscite (schermata 4), i filtri provati per ogni
ricerca (schermata 5) e le combinazioni C(n, m) quando si scelgono a mano
m > 1 filtri (schermata 6). Rifare una schermata con le stesse impostazioni
non conta due volte; con impostazioni diverse le prove si sommano; un
`prepara` nuovo (symbol, timeframe o H) riparte da zero. Sotto la scheda,
al posto della riga del mercato nullo: «con k prove il caso arriva fino a una
solidità di X» (`soglia_rumore(k)`), accanto alla solidità in-sample. Il
notebook di ricerca usa `vetrina.soglia_cumulata(ev, es, fs)`. Non boccia e
non blocca niente. Dal 22/10 (atlante, `66` §6) contano anche le celle
dell'atlante (`soglia_cumulata(..., atlante=...)`); la ricerca dei filtri
della strada B (`k_prove`, `.rimisura`) non si conta; nel notebook anche le
soglie della confidenza (`fs = [fs, fs_conf]`).

### ~~4. Le sovrapposizioni fra condizioni~~ — FATTO il 17/10

`verifica_degenerazione` non dice se **due condizioni scattano quasi sulle
stesse barre**: in quel caso sono una prova sola travestita da due. Dal 17/10
lo misura `engine/famiglie.py`: `sovrapposizioni` (una riga per coppia, quota
e quante volte il caso, regola dei doppioni di `50` §7.5), `somiglianze` e
`famiglie` (condizioni raggruppate a somiglianza media ≥ 60%). Usa solo i
segnali, mai i risultati dei trade. Collaudo: `test_famiglie.py`.

### 5. Portabilità multi-asset — fatta su 9 symbol del broker e 16 da exchange (lato broker sospeso dal 20/10)

Il primo run su BTCUSD (25/9) ha trovato due difetti, corretti e coperti da
`test_portabilita.py`: **prezzo > capitale** (`backtesting.py` non compra
frazioni e scartava gli ordini in silenzio; ora `avviso_capitale` lo dice e il
capitale sta in `costi["cash"]`) e **BTCUSD classificato forex senza MT5**.

Dal 10/10 il tool gira su 9 symbol veri, con lookahead e degenerazione puliti.
Altri difetti trovati e corretti: pip dedotto dal prezzo (su US500 cambiava fra
IS e OOS), contratto dell'oro, indici classificati "altro", valore del pip per
lotto su oro e indici. Ora il pip è **fisso per symbol** (`engine/simboli.py`).
Dettagli in `50` §12.

Resta: strumenti senza weekend e orari diversi provati solo sui dati veri,
mai su asset sintetici costruiti apposta (`mercato_sintetico()` genera solo
forex con weekend, prezzo 1,10).

### ~~6. Un runner unico dei test~~ — FATTO il 21/10

`suite_rapida.py`: la rapida (le suite legate al codice cambiato, 2–3 minuti)
e, con `--tutte`, la completa. Il notebook di collaudo resta da lanciare a mano.

### 7. Etichetta UTC fantasma — origine non confermata

Da qualche parte un `tz_localize('UTC')` veniva applicato a ore server.
`verifica_indice_utc()` lo intercetta, ma è una difesa, non una cura. La
probabile origine (una riga commentata `pd.to_datetime(df.index, utc=True)` nel
notebook principale) non c'è più.

### 8. Metodologia non ancora costruita

- **Diagnostica delle pause sistematiche** per simbolo
- **Festivi di borsa**: decisione rimandata, serve al filtro NYSE
- **Interruttore sulla curva dei profitti**: rimandato per scelta di Mattia
  (`61` §14.6). Il money management sulle crypto non chiede più un repo
  gemello: dal 19/10 la versione crypto sta in questo repo e usa lo stesso
  modulo (1 lotto = 1 moneta, conto in USDT, leva scelta entro il tetto
  italiano)

Fatti: incertezza dell'event study corretta per i grappoli (24/9), confidenza
dei segnali (25/9), yardstick e sizing (26/9), money management fasi 0–3
(16/10, `61`), profilo orario e baseline oraria (18/10, `02`; il giorno della
settimana lasciato fuori per scelta di Mattia).

---

## Problemi aperti nel codice esistente

| cosa | stato |
|---|---|
| `engine/vwap_ops.py` taglia la giornata a `df.index.date`, cioè a mezzanotte UTC, non al rollover delle 17:00 NY. La colonna `vwap` e i 5 filtri VWAP usano quindi una giornata diversa da `confidenza.py`, che usa `giorno_fx()`. Trovato il 25/9, non toccato | da decidere |
| `ExitSearchBT.top()` ordina per `sharpe`, mentre la regola dice che decide `avg_trade_netto` | da decidere |
| stop non attivo sulla barra d'ingresso (~0,2% dei trade, bias a favore del backtest) | rimandato per scelta |
| il notebook di ricerca clona il repo con il token: senza il secret `GITHUB_TOKEN` si ferma, mentre il Lab prova il repo pubblico | non bloccante |

---

## Scoperte da non perdere

**I trade filtrati non sono un sottoinsieme del sistema base.** Scartando un
trade il filtro libera il posto e rende tradabili segnali prima bloccati da una
posizione aperta (`exclusive_orders=True`). Misurato: dal 3% al 12% di trade
nuovi per filtro. Rende illecito qualunque test appaiato. Da qui `tenuti vs
scartati`.

**Lo stop non è attivo sulla barra d'ingresso.** `trade.sl` viene assegnato a
trade già aperto, quindi diventa operativo dalla barra dopo. Impatto misurato
con `perc_sl=90`: ~0,2% dei trade. Il bias è sempre a favore del backtest.

**`avg_trade` è LORDO di commissioni.** `backtesting.py` addebita la
commissione alla cassa, non al prezzo di fill. Lo spread invece **è** dentro i
prezzi. Il numero da confrontare con zero è `avg_trade_netto`.

Attenzione alla conversione, è l'errore che raddoppia tutto: `backtesting.py`
addebita `commission` **su entrambi i lati**, quindi
`commission = costo_round_turn / 2`. Lo `spread` si applica una volta sola e ci
va intero.

**Il capitale deve superare il prezzo (25/9).** Sotto quella soglia `backtesting.py`
scarta gli ordini senza errore. Su BTCUSD con `cash=10.000` sparivano l'85% dei
trade. I pips per trade non dipendono dal capitale: si alza `cash` e basta.

**Un test di lookahead che tiene l'indice intatto** non vede i difetti legati
alla *fine* dello storico — che nel live è sempre la barra corrente. Per questo
il collaudo del catalogo tronca invece di sporcare (24/9).

---

## Dove siamo (19/10/2026; perimetro aggiornato il 20/10, piano il 21/10)

- **Perimetro (20/10):** solo crypto da exchange; lato broker sospeso; dataset
  di sviluppo BINANCE_PERP_BTCUSDT, giro di controllo su BYBIT_SPOT_ETHUSDT
  (`63` §10.0). Notebook vivi e allineati: Lab crypto e ricerca. Le suite
  `test_*.py` si lanciano tutte, comprese quelle sui symbol del broker (non
  chiedono MT5): se una si rompe, si è toccato codice condiviso.
- **Giornata delle crypto (20/10, `63` §10.1 punto 3):** sui symbol da
  exchange la giornata va da 00:00 a 00:00 UTC (sul broker resta quella FX,
  dalle 17:00 di New York). Vale per «un trigger al giorno», il massimo e il
  minimo di ieri (E23), l'ATR del money management, `gap_trend`, F36, F38,
  F39 e le candele H4, D, W, M (E31, F37). La imposta `carica_storico`
  (`engine/livelli.imposta_giornata`), come il rollover spento. Restano
  invece alle 17:00 di New York gli orari presi dalle fonti (momentum
  intraday E36/E37, salto E40, sessioni come F21 e F22).
- **Unità di rischio (20/10, `63` §4):** sui symbol da exchange decide il bp
  (punti base del prezzo d'ingresso) in ogni passo del Lab crypto e della
  ricerca; pips e ATR restano accanto; totale, drawdown, money management e
  stress test restano in pips (`02`, «Unità»).
- **Funding dei perpetual (21/10, `63` §5):** `scarica_dati_crypto.py` scarica
  anche il funding (`dati/<SYMBOL>_FUNDING.csv`, solo `fetch_funding_rate_history`);
  ogni trade paga, o incassa, le liquidazioni con ingresso < S ≤ uscita, al
  prezzo Open della barra (colonna `FundingPips`, + = pagato), e il funding
  entra da solo in bp, rose, uscite, filtri, due metà, scheda, money
  management e stress test; non entra nel rischio del money management (si
  conosce solo a trade chiuso). Acceso di default nei due notebook vivi; il
  notebook si ferma se il file manca o non copre le barre. Stati per l'atlante
  (`funding_liquidato`, `basis_bp`) pronti, fuori dal catalogo.
- **Mercato nullo D1 (21/10, `63` §7): SOSPESO il 21/10 (`63` §10.3).** Il
  codice (PR #42) resta nel repo, **fermo**: nessun lancio, nessuno sviluppo
  ulteriore; resta disponibile per una verifica una tantum. Cosa c'è:
  `engine/mercato_nullo.py` e `python mercato_nullo.py <SYMBOL>`, la pipeline
  del Lab ripetuta su trigger casuali (N1) con la regola automatica del §7.3 e
  il «migliore dei primi 3» accanto, una riga per giro in
  `dati/nullo/<SYMBOL>_<TF>_H<H>_A.csv`. La prova di 10 giri per symbol (circa
  137 s a giro, 500 giri × 2 symbol ≈ 37 ore) ha mostrato il costo: per questo
  il suo posto lo prende la **soglia cumulata** («Cosa manca», punto 3). La
  riga sotto la scheda, nei due notebook, resta com'è: senza un file di giri
  dice «mercato nullo non ancora calcolato»; con i 10 giri di prova (BTC ed
  ETH, M15, H 25, in `dati/nullo/` sul PC) li riporta, con il numero dei giri
  scritto: 10 giri non bastano a leggerli.
- **Prossimi lavori, nell'ordine deciso da Mattia il 21/10 (`63` §10.3),**
  un ramo ciascuno:
  1. **E · motore veloce** — un motore di backtest proprio, stessi trade di
     `backtesting.py` al centesimo, almeno 50 volte più veloce; `backtesting.py`
     resta come oracolo nei test. Incarico in `64`, proposta e decisioni in
     `65` (§13). **E1 + E2 fatti il 21/10** (ramo `motore-veloce-e1-e2`):
     `engine/motore_veloce.py`, parametro `motore=` nei motori, nel Lab
     (`prepara`) e nel notebook di ricerca (`MOTORE`). **E3 fatto il 21/10**
     (ramo `motore-veloce-e3`, `65` §15): «veloce» è il predefinito, «bt»
     resta e fa da oracolo. **E4 fatto il 21/10** (ramo `motore-veloce-e4`,
     `65` §16): maschere dei filtri in cache nella sessione del Lab, filtri
     VWAP e bootstrap di P(EV<0) più veloci, identici al bit; studio della
     suite completa e di una cache su disco in `65` §17, da decidere. Poi la correzione dei
     comportamenti della libreria (prima lo stop sulla barra d'ingresso) e la
     proposta sull'ordinamento di `top()` (il t nell'unità che decide).
  2. **Confidenza in bp** — allineare `engine/confidenza.py` all'unità che
     decide (bp sulle crypto); oggi le sue soglie («pips netti medi») sono
     ancora in pips. Piccolo, subito dopo E, su un ramo a parte (`65` §13).
  3. **Soglia cumulata nel Lab** — piccolo («Cosa manca», punto 3).
  4. **C · atlante del trigger** (`63` §6), con la soglia del passo 5 a k =
     celle dell'atlante (`63` §10.1 punto 1). Grande.
  5. **Money management P1–P4** (secure f sulla storia vera, avviso oltre
     Kelly, confronto a parità di drawdown, decimali dei lotti) e **stress test
     in bp**. Piccoli, da decidere.

  D1 e D2 (mercato nullo con l'atlante) escono dal piano.
- **Catalogo:** 129 condizioni (71 entry, 38 filtri, 10 uscite, 10
  entry-metro), collaudate (lookahead e degenerazione) su 9 symbol. Dalle fonti
  testuali: 53 prove al 19/10, registro in `50` §10.
- **I notebook** (ricerca, Lab crypto; il Lab broker è sospeso dal 20/10)
  leggono da `dati/` (o da Drive), con pip fisso per symbol, costi di listino,
  fuso controllato. I due vivi si aggiornano sempre insieme (`CLAUDE.md`).
- **Dati da exchange crypto (19/10):** 16 symbol (Binance e Bybit, spot e
  perpetual, BTC ETH SOL XRP), M15 dal 2/1/2020, scaricati con
  `scarica_dati_crypto.py` (ccxt, sola lettura, senza chiavi). Ora UTC, nessun
  rollover, commissione taker di listino, leva al massimo quella italiana
  (perpetual 2, spot 1), spot solo long. Lab dedicato:
  `Trading_System_Lab_Crypto.ipynb`. Timeframe M5–H4 nei Lab e nella ricerca.
- **La rosa dei candidati (18/10):** il tool suggerisce un gruppo di entry
  (dopo l'event study) e di sistemi (dopo le uscite), positivi e diversi fra
  loro; sceglie Mattia (`02`, «La rosa dei candidati»). Dal 18/10 ogni
  candidato si confronta con il mercato **della stessa ora** (baseline oraria),
  e il profilo orario è nel passo 2 del Lab e in 1.2 bis della ricerca.
- **Condizioni orarie (19/10):** le ore del profilo diventano entry
  (`ORA_LONG_@HH:MM`, `ORA_SHORT_@HH:MM`) e uscite (`X_ORA_@HH:MM`,
  `X_INVERSIONE_TREND`); l'ora scritta è sempre quella in cui il trade si apre
  o si chiude (`02`, «La baseline oraria»).
- **Momentum intraday (18/10, primo paper):** E36 ed E37 da Shen, Urquhart,
  Wang (Bitcoin, 2022) e Gao e altri (S&P 500, 2018): alle 16:30 di New York si
  entra nella direzione della mattina e si esce alle 17:00 (`X_ORA_@17:00`);
  registro di `50`, riga 15.
- **Coppie di ore UTC (19/10, secondo paper):** E38 ed E39 da Wen, Bouri, Xu,
  Zhao (crypto, 2022): E38 entra alle 21:00 UTC nel verso dell'ora 07:00→08:00
  UTC ed esce alle 22:00 (`X_ORA_@22:00_UTC`); E39 entra alle 12:00 UTC contro
  il verso dell'ora 11:00→12:00 ed esce alle 13:00 (`X_ORA_@13:00_UTC`). Il
  suffisso `_UTC` tiene l'ora UTC qualunque sia la piazza. Sul broker d'estate
  E38 cade nella quarantena del rollover (orari non adattati). Il primo paper
  della coda (quarti d'ora, Kim e Hansen) è scartato: serve il lato
  dell'aggressore nei primi 10 secondi, riapribile coi dati da exchange.
  Registro di `50`, righe 16 e 17.
- **Momentum dopo un salto (19/10, terzo paper):** E40 da Baltussen, Da,
  Lammers, Martens (JFE 2021): al primo controllo di mezz'ora in cui il
  rendimento dalla chiusura delle 17:00 NY di ieri esce dal 10°–90° percentile
  dei rendimenti giornalieri (ultime 250 giornate) si entra nel verso del salto
  e si esce alle 17:00 (`X_ORA_@17:00`). Registro di `50`, riga 18.
- **Quintili del rendimento giornaliero (19/10, quarto paper, variante di
  Mattia):** E41 da Liu e Tsyvinski (RFS 2021): se la giornata appena chiusa
  (mezzanotte UTC) è nel 5° quintile delle 300 giornate precedenti si va long,
  nel 1° short; l'uscita è quella del sistema. Registro di `50`, riga 19.
- **Lab in nove passi:** configura, esplora, trigger, uscite, trova la
  strategia, scheda (out-of-sample), money management, verifica dei trade,
  stress test.
- **Money management (fasi 0–3, `61`):** limiti dei lotti e leva da MT5,
  rischio fisso in percentuale con secure f, tabella di controllo, z-score,
  modello a volatilità (predefinito) confrontato con il rischio fisso; lo stress
  test prende il drawdown dalla sezione 7.
- **Velocità (17/10):** `trova_strategia` da circa 62 a 26 secondi su Colab,
  risultati identici. Dal 21/10 un motore più veloce (simulatore proprio) è il
  prossimo lavoro (`64`).

**Aperti, per scelta di Mattia:** interruttore sulla curva dei profitti.
**Aperti nel tool:** runner unico (punto 6); lo stress test somma ancora pips
anche sulle crypto, quindi su BTC pesano di più gli anni a prezzo alto
(annotato il 21/10; nel piano come lavoro 5, «stress test in bp»); Kraken (via API solo le ultime 720
barre spot: servono i suoi CSV trimestrali). **Prossimo, approvato da Mattia il 18/10:** fonti con un
motivo economico, una alla volta con il processo di `50`. Dal 18/10 (Mattia):
si passerà alle crypto, con dati da exchange e non dal broker CFD; quindi
approcci generalisti, niente idee specifiche del forex (i fixing restano fuori).
Fatti il momentum intraday (riga 15 del registro) e i primi quattro paper della
coda (righe 16–19). La coda dei prossimi paper
e degli ebook è in `GUIDA_ANALISI_FONTI.md` §11.6.

---

## Convenzioni di lavoro

- **Metodologia prima, codice dopo.** Le decisioni si risolvono a parole; poi si
  propone il progetto (funzioni, firme, cosa restituisce) e si aspetta il via
  libera.
- **Niente aggiunte non richieste.** Ciò che va oltre la richiesta si propone.
- **Ogni pezzo di codice passa un collaudo prima della consegna**, con casi a
  risultato noto — non «sembra ragionevole».
- **Verifica empirica prima della lettura del codice**: i comportamenti di
  `backtesting.py` si confermano con test discriminanti, non si deducono.
- **Consegna:** in locale Claude Code modifica i file su un ramo, lancia tutti i
  test e apre la Pull request; il merge lo fa sempre Mattia (`CLAUDE.md`,
  `50` §9.1). La consegna "a parti" vale solo per le chat (`50` §9.2).
- **Modifiche all'engine il più possibile additive**; quando non è possibile, la
  modifica va dichiarata.
- **Sempre spiegare come si esegue il codice.** Mattia non è un informatico.

---

## docs/00 com'era il 07/12/2026 (la storia dal 04/11 al 05/12)

**Da leggere per primo, insieme a `CLAUDE.md`.** Stato al 4 novembre 2026 (dopo il catalogo
dei trigger intraday, `79`, PR #97, e con la confidenza in ore e la 5b del Lab, `81`).
Questo file è solo lo **stato attuale**, in 1–2 pagine. Riferimenti completi e
storia (regole del metodo passo per passo, moduli e firme, catalogo, «Cosa
manca AL TOOL» punti 1–8, scoperte, il resoconto «Dove siamo» fino al 21/10)
stanno in `00_ARCHIVIO.md`: si apre solo se il lavoro lo richiede. Le proposte delle fasi chiuse `71`, `73`, `79`,
`81` stanno in `docs/archivio/`; ogni rimando a quei numeri vale per quella cartella.

**Incarico in corso (05/11/2026): `81_FABBRICA`** (`81_FABBRICA_STRATEGIE.md`), la fabbrica di strategie. Proposta in
`82_PROPOSTA_FABBRICA_STRATEGIE.md`, un ramo per lavoro (L1–L5b, `82` §9). Il suo notebook,
`Fabbrica_Strategie_Crypto.ipynb` (L5b), è lanciato sui dati veri dal 09/11. Stato al 10/11 (PR #109, #110 e
registro senza catena): la cella 1 aggiorna i dati dall'exchange a ogni avvio, pezzi fino all'ultima mezzanotte UTC
chiusa; la cassaforte non ha limiti di ingresso e la cella 5 non chiede frasi; il registro è un file di annotazioni,
senza catena di impronte. Dal 14/11 (C1, PR #113; C2, `82` §11): la config standard ha tutto il catalogo (45 trigger,
30 filtri, 3 uscite; versione 2, le ricerche della versione 1 restano su disco e nel conto); all'avvio un blocco per
famiglia misurata; il passo 1 in due turni (turno 1: al massimo un filtro; turno 2: un secondo filtro alle 150 migliori);
tetto del budget = il massimo arrotondato in su ai 10.000; la cella 1 stima il tempo dalla velocità delle ricerche vere.
Dal 15/11 (`82` §12, PR #115): RSI, Donchian, ADX e ATR relativo non si ottimizzano più, stanno sul **valore standard** in
barre (RSI 14 e 30, Donchian 20, ADX 14 e 25, ATR relativo 14, 100 e 1,0), gli stessi su ogni timeframe; il passo 1 e lo
zoom cercano solo le uscite, l'altopiano li sposta di ±15%; config versione 3 (le ricerche della 2 restano su disco e
nel conto, le celle 4–7 su una di esse dicono di rilanciare la 2). La stima della cella 1 viene dalle due ricerche vere
della versione 3 del 15/11 (BTC perp M15 9,2 minuti, ETH perp H1 3,5, con 3 processi).
Dal 20/11 (`82` §13, ramo `fabbrica-rosa`): **la rosa dei trigger** al posto di «un blocco per famiglia». All'avvio, sul
pezzo di ricerca, tutti i trigger (45 del catalogo e i 1.492 generati, una coppia long/short ciascuno) passano dalla rosa
del Lab a 4, 16 e 32 barre; entra chi è nella rosa ad almeno un orizzonte; i filtri entrano tutti; ogni trigger misurato,
per orizzonte, è una prova nel conto (fase «rosa»). Config versione 4 (campo `rosa`); le ricerche della 3 restano su
disco e nel conto, le celle 4–7 su una di esse dicono di rilanciare la 2. Su BTC perp M15: 3.008 trigger misurati, nella
ricerca 13 long e 10 short, 2.139 teorie, tetto 310.000; la cella 1 impiega circa 2 minuti in più.
Dal 20/11 (`82` §14, ramo `fabbrica-piu-monete`): **la fabbrica su più monete**. Una strategia è una regola applicata a una
lista di monete dello stesso exchange e mercato (di base Binance perp BTC, ETH, XRP, SOL, ADA; «BTC» = una sola): i trade di
tutte in un solo elenco, stesse date per tutte (una moneta più giovane ha solo meno barre). Nella fabbrica decide l'ATR
(ogni trade e ogni evento della rosa diviso l'ATR giornaliero a 5 giornate chiuse noto al segnale; i bp accanto); il t
conta i trade sovrapposti su un orologio comune in barre (`stagionalita.errore_sovrapposti`); con una moneta la rosa è
quella del Lab in ATR, al bit. La condizione 2 non ha più P(EV<0). Money management e stress test su tutte le monete
insieme (trade in ordine d'ingresso, leva sulle posizioni aperte, Monte Carlo a giorni interi; colonne facoltative in
`money_management.py` e `montecarlo.py`, senza le quali tutto come prima). La cella 1 salva la rosa nella cartella della
ricerca e la 2 la rilegge. Config versione 5 (`monete`, `ev_min` in ATR); le ricerche della 4 restano su disco e nel conto.
Nel Lab restano una moneta e il bp. ADA perp di Binance in `simboli.py` (per la fabbrica).
Dal 22/11 (`82` §15, ramo `rosa-netta-costi`): **la rosa della fabbrica al netto del costo di andata e ritorno**. Ogni
evento paga commissione taker su ingresso e uscita più un passo di prezzo della sua moneta (il funding no), in ATR; long
e short si misurano ognuno per sé. Decide il test individuale: entra un trigger con t netto ≥ 1,96 e scarto netto
positivo nelle due metà, poi famiglie e rho (sulla serie lorda) come prima; **il BH sparisce dalla rosa della
fabbrica** (nel Lab resta tutto com'è). Le prove della rosa vanno nel conto già alla cella 1; se nessun trigger entra la
cella dice perché in una riga (misurati, costi, il t netto più alto) e si ferma. Config versione 6 (il campo `rosa`
senza `q`); le ricerche della 5 restano su disco e nel conto. Dopo, ultimo in scaletta: la rosa nelle 8 situazioni
dell'atlante (`82` §15.7), prima una misura in sola lettura.
Dal 29/11 (`82` §16, decisa da Mattia il 29/11, ramo `uscite-standard-gemello`, PR #126), parte A: **le uscite sul valore
standard**. Ogni uscita dura quanto l'orizzonte della rosa a cui il trigger è entrato (4, 16 o 32 barre; se più d'uno,
tutti: da 1 a 3 punti per teoria, sempre griglia completa), stop al 90° percentile delle escursioni delle ultime 500
barre (su ogni timeframe, come il Lab), target spento; l'altopiano muove la durata di ±15% e lo stop da 90 a 80 e 95.
Lo zoom non c'è più: dopo i due turni le 150 teorie migliori vanno all'altopiano. Config versione 7 (budget senza
`giri_zoom` e `prove_per_giro`, 3 prove per teoria); le ricerche della 6 restano su disco e nel conto, le celle 4–7 su
una di esse dicono di rilanciare la 2. Su H4 con 5 monete il massimo scende da 268.200 a 25.680 prove (`82` §16.3).
Parte B, stesso ramo: **il gemello a ingresso casuale**, solo da leggere. Ogni strategia della cella 4 (scartate
comprese) ha accanto la stessa strategia con il trigger sostituito da ingressi a caso, 50 volte (i filtri, le uscite e i
costi restano; `engine/fabbrica/gemello.py`): la 4 mostra l'EV mediano dei gemelli e quanti fanno meglio, su ricerca e
su selezione (`gemello.json` nella cartella della ricerca), la 5 lo stesso sulla cassaforte per le strategie entrate,
dopo il sigillo; la scheda una riga per pezzo. Non decide niente e non scrive niente nel conto delle prove (`82` §16.10).
**Incarico 83 (15/11/2026): il generatore di indicatori e trigger prezzo + volume** (`83_PROPOSTA_GENERATORE_INDICATORI.md`,
PR #117): `engine/generatore/`, si lancia con `python -m engine.generatore --n N`; tetto N = 112 scelto da Mattia il 16/11
(`dati_catalogo/generati_v1.json`, 2.984 trigger). Il collegamento al ML e alla fabbrica sono lavori a parte.
Dal 17/11 nel Lab: campo `trigger_generati` della schermata 1, di base `tutti` (tutto il catalogo generato, sullo spot i long;
nomi = solo quelli; vuoto = Lab di prima), contati tutti nelle prove; la 2c mostra i primi `quanti_migliori` (15) per lato più
il riepilogo dei misurati (PR #118 e successiva). Nomi con `python -m engine.generatore --elenco`.
**Incarico 86 (05/12/2026): flusso degli scambi e intraday senza limite di durata** (`86_INCARICO_FLUSSO_INTRADAY.md`;
proposta `87_PROPOSTA_FLUSSO_INTRADAY.md`, decisa il 05/12, PR #128). Fase A fatta il 05/12, fuori dal repo (`87` §6.1);
dopo, Mattia ha deciso il funding nella rosa meno quello della stessa ora e la Fase B su M30, H1, H2 (`86` decisioni 11 e
12). Lavoro 1 (05/12, ramo `volume-comprato`): i CSV delle candele di Binance hanno una colonna in più, `TakerBuyVolume`, il
volume comprato a mercato di ogni barra, letto dalla risposta grezza della stessa `fetch_ohlcv` (`enableLastJsonResponse`);
su Bybit la colonna resta vuota. `leggi_csv` non la legge: Lab, Grid Search e fabbrica non cambiano in nessun numero. Sui
CSV di prima il primo aggiornamento riscarica la storia e ne prende solo la colonna (prezzi e volume del file restano al
bit; BTC M15 circa 2 minuti, una volta sola); la cella 1 della fabbrica lo dice e poi mostra «Volume comprato a mercato:
… completo». Lavoro 2 (05/12, ramo `colonne-flusso`): `indicatori.colonne_flusso` calcola dal volume comprato le colonne
di flusso di ogni barra (delta, sbil, accordo, assorb, pct; `87` §3), fuori da `aggiungi_indicatori`, non usata ancora da
niente. Dopo: Fase B, lavoro 3 (`87` §7).
Regola di progetto: la pipeline il più semplice possibile (`CLAUDE.md`). **Eccezione: in
`engine/fabbrica/` i parametri si ottimizzano (`docs/81_FABBRICA`).** Il catalogo dei trigger intraday (`78`, `79`) è unito (PR #97): 12 trigger nuovi
E46–E52, E50 spento come doppione di E3.

### Il progetto

- **Uno strumento per scovare strategie di trading**: una base che cresce con
  condizioni di ingresso, filtri, uscite, diagnostiche. Non è la ricerca di un
  edge su un symbol.
- **Perimetro, dal 20/10 (`63` §10.0): solo crypto da exchange** — Binance e
  Bybit, spot e perpetual, BTC, ETH, SOL, XRP, M15 dal 2/1/2020 (anche M5–H4); per la
  fabbrica anche ADA perp di Binance (20/11, `82` §14).
  Il lato broker (MT5, CFD, i 9 symbol del broker) è **sospeso**: resta nel
  repo, non si sviluppa e non si usa per misurare.
- **Dataset di sviluppo e di identità:** BINANCE_PERP_BTCUSDT. **Giro di
  controllo:** BYBIT_SPOT_ETHUSDT (altro exchange, spot, solo long).
- **Notebook vivi, sempre allineati:** `Trading_System_Lab_Crypto.ipynb` (Lab
  guidato, nove schermate, chiama `engine/vetrina.py`) e
  `Trading_Grid_Search_v4_backtesting.ipynb` (ricerca). Il collaudo del
  catalogo è in `Collaudo_Catalogo.ipynb`. La fabbrica ha il suo notebook, separato e non allineato agli altri,
  `Fabbrica_Strategie_Crypto.ipynb` (chiama `engine/vetrina_fabbrica.py`). La mappa delle anomalie ha il suo notebook,
  `Mappa_Anomalie_Crypto.ipynb` (chiama `engine/vetrina_mappa.py`; il Lab ne mostra gli
  esiti alla 2b). `archivio/Trading_System_Lab.ipynb` (broker) è sospeso. Girano in locale e su Colab (Drive); in locale i dati stanno nella cartella
  di Google Drive per desktop se c'è (streaming, offline solo la cartella del progetto),
  altrimenti in `dati/`.
- **Repo (pubblico):** `github.com/matti410/Trading-System-Creator_V4`.

### LA REGOLA CHE VIENE PRIMA DI TUTTE

> **I risultati sui dati non sono il metro di giudizio del progetto.**

Servono a collaudare il tool (il codice gira, le occorrenze sono plausibili, i
segni coerenti) e si riportano come collaudo, non come verdetto. Non si
commenta se un sistema «tiene», non si propone di cambiare asset, famiglia di
segnali o approccio, non si scrivono conclusioni tipo «capitolo chiuso». La
decisione di ricerca è di Mattia.

### Il metodo in sette passi

Ogni passo riceve **congelato** quello che hanno scelto i passi prima; ogni
scelta «il migliore fra tanti» è una prova in più (soglia di rumore, `02`).
Regole complete di ogni passo: `00_ARCHIVIO.md`, «Il metodo».

| passo | cosa si decide | dove (ricerca · Lab) |
|---|---|---|
| 1 | orizzonte H | event study · Lab 1–2 |
| 2 | ingressi (la rosa li suggerisce) | event study, `rosa_entry` · Lab 3a–3b |
| 3 | uscite; stop e target adattivi, mai ottimizzati | `exit_search_bt`, `rosa_sistemi` · Lab 4–4b |
| 4 | giudizio: il tool automatizza solo la bocciatura | `giudizio.py` |
| 5 | filtri, un'idea alla volta, tenuti contro scartati, due metà | `filter_search_bt`, `due_meta`, `confidenza` · Lab 5 e 5b |
| 6 | out-of-sample, aperto una volta sola | Sessione 4 · Lab 6 |
| 7 | Monte Carlo, money management (calibrato sull'in-sample) | `montecarlo`, `money_management` · Lab 7 e 9 |

### Cosa vale oggi

- **Giornata delle crypto da 00:00 a 00:00 UTC** (`63` §10.1); gli orari presi
  dalle fonti restano alle 17:00 di New York.
- **Unità che decide: il bp** sui symbol da exchange (parametro `unita`); pips e
  ATR accanto; totale, drawdown e money management in pips, stress test in bp
  sulle crypto, in pips sul broker (PR #55) (`02`, «Unità»; `63` §4).
- **Costi:** commissione taker di listino, livello base, più uno spread di un
  passo **per trade** (`71`, 25/10): fuori dal prezzo di fill, un passo in
  `CostoExtraPips` nei due motori, fisso in pips, passo / prezzo d'ingresso in bp; la
  confidenza usa il costo della barra del segnale (Close); sui perpetual il **funding** trade per trade, acceso di default (`63`
  §5). Leva mai oltre il tetto italiano (perpetual 2, spot 1).
- **Motore di backtest:** «veloce» (`engine/motore_veloce.py`, numba) è il
  predefinito; «bt» (`backtesting.py`) resta e fa da oracolo dei test. Due
  differenze dichiarate: con «veloce» stop e target sono attivi già sulla
  barra d'ingresso (serve `lag` ≥ 1), e quando il capitale simulato si
  esaurisce «veloce» tiene i trade e avvisa con la data (`65`). Nei test,
  `comportamento_vecchio()` riporta «veloce» identico al bit a «bt».
- **Mercato nullo sospeso** (`63` §10.3): il codice resta, fermo.
- **Lab, schermate 2→4 riordinate** (`67`, `68`, 25/10): un metro solo dalla 2 alla 4
  (scarto dal mercato della stessa ora, in bp); 2a profilo orario, 2c curve dello
  scarto, 3a rosa con la classifica a scomparsa, 3b casistiche dalla rosa («togli» /
  «aggiungi»), la cella dentro la casistica, 4 uscite consigliate (barre = H, stop 90,
  target spento, picco solo da leggere), 4b il sistema che va al passo 5. Riga delle
  prove su ogni schermata; dopo la scheda le scelte rifatte si segnalano.
- **L'orizzonte H lo dichiara l'utente prima di guardare i dati.** Il 41 che il Lab
  propone (e il 25 del notebook di ricerca) è un valore di collaudo messo da Mattia
  senza motivazione: serve solo alle prove d'identità, non è una scelta di ricerca.
- **Rosa dei trigger** (25/10): la correlazione (|rho| ≤ 0,3) si controlla solo fra
  trigger dello stesso lato; un long e uno short legati in negativo non sono doppioni
  e la loro convivenza si misura alla 4b, sui trade veri. Notebook di ricerca:
  `X_INVERSIONE_TREND` con il profilo nell'unità che decide (bp sulle crypto), come il Lab.
- **Dati in locale** (`70`, 25/10): l'interruttore «aggiorna i dati» dell'Avvio
  scarica, solo sul PC, le barre nuove del symbol e del timeframe scelti alla
  schermata 1 (con il funding del perpetual; lo spot della stessa coppia non più dal 29/10, `77`); su Colab si leggono i file di Drive.
  Stesso codice di `scarica_dati_crypto.py` (`engine/aggiorna_dati.py`).
- **Il confine dell'in-sample è dello studio** (`70` §2): una data sola per tutti gli
  exchange, le monete e i timeframe, fissata dal primo dataset aperto all'80% delle sue
  barre e salvata in `studio/confine.json` accanto ai dati. Non si muove più: le barre
  nuove vanno tutte nell'out-of-sample. Si ricalcola solo scrivendo la data di oggi in
  `ricalcola_confine` (solo sul PC; lo studio va in archivio; indietro solo su uno
  studio dove non si è ancora misurato né guardato niente). Un'impronta controlla che
  le barre dell'in-sample non cambino. Il notebook di ricerca usa lo stesso studio sui
  symbol da exchange; `confine="80%"` è la regola di prima, solo per le prove d'identità.
- **Registro per dataset** (`68` §9.1): symbol, timeframe e confine dell'in-sample.
  Cambiare H sullo stesso dataset non azzera conto e diario dell'out-of-sample, si
  segnala e si conta (`soglia_rumore_orizzonte` sugli H provati). Dal 25/10 (`70` §3-§4)
  si salva nei giornali dello studio, uno per macchina e solo in aggiunta (PC e Colab
  non scrivono mai lo stesso file): resta anche dopo il riavvio.
- **Mappa delle anomalie** (`73` parte B, schede in `74`; PR #82 engine, PR successiva
  notebook): una scheda dice prima di guardare i dati in quale fascia di una variabile il
  prezzo dovrebbe fare meglio o peggio del mercato della stessa ora, e in che verso. Si
  misura sull'in-sample dello studio nel notebook della mappa, con lo stesso cancello
  della rosa (falsi positivi q = 20%, due metà, 200 barre in 100 giornate). Prima della
  misura il controllo delle fasce (quintili fra il 10% e il 30%); M04, fermata da quel
  controllo, è stata riscritta a categorie del funding il 28/10 prima di misurarla. Dal 29/10 (`77`, lavoro 1) le schede del
  funding e della basis (M01, M04, M05) sono tolte: restano M06 e M07; gli esiti già misurati restano visibili con la
  nota e le loro fasce nel conto. Ogni fascia misurata è una prova nel conto del dataset (voce «prova» con
  dove = "mappa" nel giornale): il Lab la conta nella soglia cumulata e nella riga delle
  prove, e la mostra alla 2b in sola lettura. Il notebook della mappa non scrive H e non
  apre lo studio. Dal 28/10 la mappa ha la sua incertezza (`mappa.errore_sovrapposti`): le coppie di
  barre più vicine dell'orizzonte pesano per intero, senza lo sconto di `scarto_orario`, che il Lab
  continua a usare (sezione G di `test_mappa.py`). Dal 30/10 il notebook della mappa è semplice (solo
  presentazione, i calcoli sono gli stessi): 1 · Il dataset (tre righe), 2 · Misura (per ogni scheda nome in
  chiaro, semaforo, una frase con i numeri per fascia attesa, grafico; poi «Cosa ti porti a casa» con il trigger
  da usare nel Lab), Dettagli facoltativa con tutto quello di prima. La 2 misura una scheda solo la prima volta,
  poi mostra l'ultimo esito: premere ▶ due volte non aggiunge prove (sezione H di `test_mappa.py`).
- **Il conto delle prove** (`76`, 28/10): per ogni chiave vale il numero più alto mai scritto, nel Lab e
  nella ricerca. Il notebook di ricerca scrive nello studio le stesse voci del Lab (trigger, fasce,
  situazioni, uscite, filtri; la 2.3 e la 3.3 con una chiave loro), con le stesse chiavi, e la sua soglia
  cumulata legge il conto dallo studio. Sullo spot misura solo i long, come il Lab.
- **Le prove d'identità** (Mattia, 29/10/2026, `77` §P8): una prova conta da quando se ne vede il risultato.
  Le prove d'identità che mostrano risultati con chiavi nuove (un trigger nuovo, un H mai provato sul dataset,
  un atlante con trigger in più) si fanno sullo **studio vero**, mai su una copia. Su una copia solo i giri che
  mostrano chiavi già contate.
- **La griglia volatilità × trend** (`81`, 04/11/2026), una sola per la confidenza e per l'atlante
  (`indicatori.cella_vol_trend`). Finestre in ore: 5 ore la deviazione, almeno 20 barre; la mediana dei due assi copre il
  maggiore fra 125 ore e 5 periodi di ancora. VWAP e regressione di `gap_trend` ripartono dal periodo più corto con almeno
  20 barre: fino a H1 la giornata, su H4 la settimana (lunedì 00:00 UTC), su D1 il mese. Su M15 tutto come prima, al bit;
  su M5, M30 e H1 cambia la confidenza; su H4 la confidenza e l'atlante. D1 non si apre nel Lab.
- **La confidenza nel Lab, schermata 5b** (`81`): facoltativa, spenta di default (nessun calcolo, nessuna prova), saltata
  nella strada B. Soglie fisse `SOGLIE_CONFIDENZA` (0, 0,5 e 0,8 volte il costo), le stesse della 3.3 con la stessa chiave
  del conto. Solo in-sample; alla 6 si scrive una soglia che supera le due prove, con lo stesso filtro della 5b, e la scheda
  mostra anche la curva out-of-sample con e senza confidenza. Le schermate 7, 8 e 9 ricevono i trade con la confidenza.
- **Versioni bloccate:** `TA-Lib==0.8.1`, `backtesting==0.6.6`, `numba==0.68.0`.
- **Test:** `python suite_rapida.py` durante il lavoro (le suite del codice
  cambiato, 2–3 minuti); **prima di ogni Pull request** `python suite_rapida.py
  --tutte`, 67 suite (dal 17/11 anche `test_lab_trigger_generati`, dal 20/11 `test_fabbrica_monete`, dal 29/11 `test_fabbrica_gemello`, dal 05/12 `test_flusso`), 3 alla volta, circa 28 minuti; alla fine deve stampare
  «SUITE COMPLETA: n/n» con n = totale.
- **Catalogo:** 143 condizioni (85 entry, 38 filtri, 10 uscite, 10
  entry-metro); dalle fonti testuali 65 prove (+12 dei trigger intraday E46–E52, 02/11, `79`), dalla mappa 2 (E45,
  scheda M07, 29/10), registro in `50` §10. Doppioni con `famiglie.py` sull'in-sample dello studio dei dataset crypto
  (`50` §7 punto 5).

### Prossimi lavori, in ordine (Mattia, 21/10), un ramo ciascuno

1. **Stop e target sulla barra d'ingresso** — fatto (PR #49): con il motore
   veloce stop e target sono attivi dall'Open della barra d'ingresso; «bt»
   resta l'oracolo del comportamento vecchio.
2. **`confidenza.py` in bp** — fatto (PR #50): parametro
   `unita`; in bp le soglie sono multipli del costo andata e ritorno
   (`CONF_BP_MEDI_0.5C`), in pips tutto come prima (`02`, «Unità»).
3. **`top()` ordinato per il t nell'unità che decide** — fatto (PR #51): la tabella delle uscite e `top()` ordinate per `t_stat`
   (bp sulle crypto, pips sul broker), `sharpe` solo informativo.
4. **Soglia cumulata nel Lab** — fatto (PR #52): Šidák
   sul totale delle prove della catena (trigger, uscite, filtri,
   combinazioni di filtri), sotto la scheda al posto della riga del mercato
   nullo; solo informativa. Anche nel notebook di ricerca
   (`vetrina.soglia_cumulata`).
5. **C · atlante del trigger** — fatto (PR #53; lo stato aggiornato in
   questo file con la PR #54, solo testo; proposta e decisioni in `66`).
   Per ogni entry vera, 8 celle per lato (10 sui perpetual con lo spot fino al 29/10, poi la basis è tolta, `77`): scarto lordo dal mercato della cella e netto dei costi (`02`,
   «L'atlante del trigger»). Lab 3c–3d, ricerca 1.5. Con una cella scelta
   (strada B) il passo 5 prova solo la cella, con la soglia a k = celle
   dell'atlante; senza cella tutto come prima.
6. **Money management P1–P4 e stress test in bp** — fatto (PR #55;
   resoconto in `61` §15). P1: la percentuale rispetta
   il limite di drawdown anche sui tratti di storia vera in-sample lunghi
   quanto l'orizzonte; P2: avviso oltre Kelly; P3: confronto con la stessa
   esposizione a ogni trade a parità di drawdown sfortunato; P4: decimali
   dei lotti dal passo dell'exchange. Stress test delle crypto in bp per
   trade, lotti dal prezzo dell'ultima barra; broker in pips come prima.

7. **Orari e uscite per lato** — fatto (PR #57; resoconto in `66` §15). L'atlante misura anche i trigger scelti fuori
   catalogo (quelli a orario contro il mercato della cella a qualunque ora);
   stop, target e regola d'uscita per lato nella schermata 4 e nel notebook
   di ricerca; profilo orario 2b in bp sulle crypto; nella soglia cumulata le
   fasce del profilo con un trigger a orario; avviso sulla durata con trigger
   a orario sui due lati.

8. **Riordino della pipeline del Lab, schermate 2→4** — fatto (PR #63, motore e
   test; PR successiva, Lab e notebook di ricerca). Incarico `67`, proposta e
   resoconto in `68`.

9. **Dati in locale e confine dello studio** — fatto (PR #69, engine e test; PR
   successiva, `prepara`, Lab e notebook di ricerca). Incarico `69`, proposta,
   decisioni e resoconto in `70`.

L'out-of-sample «fresco» (`70` §13) è fatto (25/10): la scheda e la Sessione 4 della ricerca
mostrano anche i numeri del solo tratto mai guardato (dopo l'ultima apertura del diario, su
qualunque dataset dello studio; i trade a cavallo della data restano fuori).

Prossimi lavori, in ordine (Mattia, 26/10, `72` §B.2): il Lab più chiaro (parte A di `73`) — fatto
(PR #77, #78); poi la mappa delle anomalie (parte B di `73`: un notebook a parte, il posto 2b del Lab in
sola lettura) — fatta (PR #82 e la successiva, primo giro sullo studio il 28/10); il volume aggressivo
dopo la mappa, come variabile in più. Orizzonti multipli in un lavoro a parte (`68` §13). Il conto
delle prove fra dataset si decide nel lavoro dei testimoni.

**Direzione dal 29/10/2026 (`77`):** edge direzionali intraday sul prezzo (e sul volume), trade da 1 a
8 ore; niente edge da meccanica dello strumento (funding, basis). Lavori in ordine: 1) togliere funding e basis
come variabili; 2) orizzonti 1, 4 e 8 ore; 3) trigger M07; 4) volume aggressivo. Proposta in `77` §P1–§P3,
decisioni di Mattia in `77` §P4. Lavoro 1 fatto (29/10, `77` §P5): il funding resta solo come costo dei trade sui
perpetual; via il funding come variabile, l'asse basis dell'atlante e le schede M01, M04, M05. Le situazioni già
misurate con la basis non si contano di nuovo. Lavoro 2 fatto (29/10, `77` §P6): l'orizzonte predefinito è la
griglia di 1, 4 e 8 ore (in barre secondo il timeframe); la 2c del Lab (la 1.3 della ricerca) mostra i trigger ai tre
orizzonti e l'H si sceglie dopo averli visti. I tre H entrano subito fra gli H provati del dataset: la voce dei
trigger vale la scelta fra loro (circa tre volte il numero dei trigger). Un orizzonte solo, in barre, resta
possibile (prove d'identità: 41 nel Lab, 25 nella ricerca). Lavoro 3 fatto (29/10, `77` §P7): il trigger M07,
E45 long (il rendimento a 4 ore entra nel quintile più basso) e short (nel più alto), con le soglie della scheda;
le situazioni dell'atlante con la regola (b) (si contano solo quelle dei trigger nuovi). Con la griglia la 2a mostra
il profilo una volta sola, dopo la scelta dell'orizzonte.

Fonti: una alla volta con il processo di `50`; la coda dei paper è in
`GUIDA_ANALISI_FONTI.md` §11.6.

### Problemi aperti

| cosa | stato |
|---|---|
| rosa, atlante e 2c usano l'incertezza di `scarto_orario` con lo sconto (pesi decrescenti) sui rendimenti sovrapposti: può sottostimarla per i trigger con ingressi vicini e orizzonti lunghi (vedi collaudo della mappa del 28/10) | risolto (docs/75, PR della correzione, 28/10): un calcolo solo, quello della mappa |
| il notebook di ricerca non scrive le sue prove nel giornale dello studio (solo l'ingresso del dataset, l'orizzonte e le aperture dell'out-of-sample): quello che misura non entra nel conto. Esempio: la prova su BYBIT_SPOT_ETHUSDT del 25/10 (66 trigger) non è nel conto | risolto per le prove nuove (docs/76, PR 1, 28/10): la ricerca scrive le stesse voci del Lab, con le stesse chiavi; per ogni chiave vale il numero più alto. Le prove passate (A3) scritte nello studio il 28/10, approvate da Mattia (docs/76 §3) |
| sullo spot il notebook di ricerca misura anche i trigger short e il Lab no: le chiavi dei due notebook (trigger e celle) non combaciano | risolto (docs/76, PR 1, 28/10): sullo spot la ricerca misura solo i long, gli stessi trigger del Lab |
| strada B: con il filtro vuoto la schermata 6 prova il segnale da solo con le uscite costruite sul segnale dentro la situazione; proposta da decidere: con una situazione scelta il predefinito della 6 diventa il segnale dentro la situazione | risolto (docs/76, PR 2, 28/10): con una situazione il filtro vuoto alla 6 è il segnale dentro la situazione |
| stop e target non attivi sulla barra d'ingresso | risolto (PR #49) |
| `ExitSearchBT.top()` ordina per `sharpe`: va ordinato per il t nell'unità che decide | risolto (PR #51) |
| `vwap_ops.py` taglia la giornata a mezzanotte UTC: sulle crypto coincide con la giornata, sul broker (sospeso) no | da decidere se si riapre il broker |
| il notebook di ricerca su Colab chiede il secret `GITHUB_TOKEN` | risolto (docs/76, PR 2, 28/10): i quattro notebook clonano il repo pubblico, il token solo se serve |
| interruttore sulla curva dei profitti | rimandato da Mattia |
| schermata 4: la tabella dice «short dopo 41 barre» anche con lo short spento | risolto (docs/76, PR 2, 28/10) |
| schermata 4: «confronta le tre righe» anche quando la tabella ne ha una sola | risolto (docs/76, PR 2, 28/10) |

### Convenzioni di lavoro

- **Metodologia prima, codice dopo.** I lavori grandi: proposta in `docs/`,
  via libero di Mattia, poi codice. **I lavori piccoli: niente proposta in
  `docs/`**, una descrizione breve in chat, il via, poi il codice.
- **Niente aggiunte non richieste**: ciò che va oltre si propone.
- **Ogni pezzo di codice passa un collaudo** con casi a risultato noto.
- **Modifiche all'engine il più possibile additive**; se non lo sono, si dice.
- **Consegna:** ramo, test, Pull request; il merge lo fa sempre Mattia.
- **Sempre spiegare come si esegue.** Mattia non è un informatico.

---

## Lato broker: le regole tolte da CLAUDE.md il 07/12/2026

Sospeso dal 20/10/2026; valgono se un giorno si riapre.

- SOSPESO DAL 20/10/2026: MT5 e scarica_dati.py non si usano. I dati si scaricano solo con
  scarica_dati_crypto.py (sotto). Le regole su MT5 qui sotto restano valide se un giorno
  si riapre il lato broker.
- Symbol disponibili in dati/ (M15 dal 2/1/2020, scaricati con scarica_dati.py):
  EURUSD, GBPUSD, USDJPY, NZDUSD, BTCUSD, US500, USTEC, XAUUSD, DE40.
  USDCAD è ESCLUSO: il broker lo fornisce in M15 solo da gennaio 2025.
- Spread: solo dal listino del conto Standard, SPREAD_LISTINO_PIPS in engine/vetrina.py,
  commissione zero. Se un symbol non ha la riga NON inventare lo spread: il notebook si
  ferma con la riga esatta da aggiungere (rollover proposto dai dati); lo spread normale
  lo fornisce Mattia.
- Usa SOLO le funzioni di LETTURA di engine/mt5_interaction.py (start_mt5,
  initialize_symbols, retrieve_candlestick_data_range). MAI inviare, modificare
  o chiudere ordini, MAI cancellare ordini. Altre chiamate a MetaTrader5 (es.
  symbol_info) solo in sola lettura e con permesso esplicito di Mattia.
- Le credenziali MT5 non vanno mai scritte in file del repo né stampate a schermo:
  si leggono da credenziali_mt5.txt (nel .gitignore) o da MT5 già aperto.
- Dopo ogni download: controlla fuso orario del broker, buchi e barre in quarantena
  (docs/10, docs/11) e riporta il risultato. Pip e costi per symbol: docs/50 §12.

La regola del pip, com'era (la parte crypto resta in `CLAUDE.md`):

- Il pip è FISSO per symbol: l'unica fonte è engine/simboli.py (pip_symbol, info_symbol).
  Mai dedurlo dal prezzo. Un symbol nuovo = una riga in SIMBOLI (classe, pip, contratto,
  valuta di quotazione, cifre, letti da MT5); un symbol fuori tabella deve fermarsi con errore.
  I symbol da exchange crypto stanno in SIMBOLI_EXCHANGE, LOTTI_EXCHANGE, LEVA_EXCHANGE
  (valori letti dall'exchange con ccxt, nome EXCHANGE_MERCATO_COPPIA, es. BINANCE_PERP_BTCUSDT).
