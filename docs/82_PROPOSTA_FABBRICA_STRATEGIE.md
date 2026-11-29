# 82 · Proposta: la fabbrica di strategie

**Data:** 5 novembre 2026, aggiornata l'8 novembre. **Risponde a:** `81_FABBRICA_STRATEGIE.md`, versione del 06/11 (qui «l'incarico»).
**Stato:** L1–L5b scritti (L5b, il notebook, il 09/11); collaudati solo su dati sintetici. Revisione chiusa con Mattia il 05/11, il 06/11, il 07/11 e l'08/11 (§8). Il codice parte con il via di Mattia, lavoro per lavoro. **11/11:** proposta nuova in §11 (catalogo intero e ricerca in due turni), solo testo, rivista la sera dell'11/11, in attesa del via. **14/11 sera:** proposta nuova in §12 (i quattro blocchi con parametri sul valore standard). **15/11:** §12 decisa da Mattia e scritta (PR #115), con le due ricerche vere della D6 (§12, «Stato»). **18/11:** proposta nuova in §13 (i trigger generati nella fabbrica), solo testo. **20/11:** §13 riscritta, più semplice (regola di Mattia del 20/11): tutti i trigger dalla rosa del Lab. **20/11:** §13 fatta (ramo `fabbrica-rosa`), filtri: scelta A. **20/11 sera:** proposta nuova in §14 (la fabbrica su più monete), solo testo; corretta la sera stessa con le decisioni di Mattia (orologio comune, misura rifatta, S1 = A, S2 = B). **20/11 notte:** §14 fatta (ramo `fabbrica-piu-monete`, §14.9). **22/11:** proposta nuova in §15 (la rosa al netto del costo di andata e ritorno), solo testo, con la misura. **28/11:** proposta nuova in §16 (uscite sui valori standard; gemello a ingresso casuale, solo da leggere), solo testo, con la misura del gemello sulla strategia 1 della prima ricerca H4. **29/11:** §16 decisa da Mattia (i consigli di §16.8) e scritta in un ramo solo (`uscite-standard-gemello`, PR #126), due commit: A le uscite sul valore standard senza zoom (config versione 7), B il gemello a ingresso casuale (§16.10).

**Indice:** §0 In breve · §1 Le regole del progetto toccate · §2 I file nuovi · §3 La pipeline, punto per punto ·
§4 L'ottimizzatore · §5 La velocità · §6 Config e scheda · §7 Il notebook · §8 Decisioni di Mattia (05/11) · §9 I lavori e i tempi ·
§10 Cosa ho letto · §11 Catalogo intero e ricerca in due turni (proposta dell'11/11) · §12 I quattro blocchi con parametri sul valore standard (proposta del 14/11 sera) ·
§13 I trigger generati nella fabbrica (proposta del 18/11, riscritta il 20/11) · §14 La fabbrica su più monete (proposta del 20/11, fatta il 20/11) · §15 La rosa al netto del costo di andata e ritorno (proposta del 22/11) ·
§16 Uscite sui valori standard e gemello a ingresso casuale (proposta del 28/11, fatta il 29/11)

---

## §0 · In breve

La fabbrica prende uno spazio di ricerca deciso prima di guardare i dati, prova circa **100.000 strategie** su **un asset alla volta**, scarta da sola e consegna poche schede. Una ricerca dovrebbe durare **circa 15 minuti** sul PC di Mattia (stima in §5).

- **Che cosa decide:** il **test individuale**, cioè il t netto della strategia contro la soglia per una prova sola (1,96), in selezione e in cassaforte.
- **Il conto delle prove** della fabbrica e la soglia che gli corrisponde stanno sulla scheda, solo da leggere.
- **La fabbrica è separata dal Lab:** non legge e non scrive il conto del Lab né il diario dello studio. Ha solo il suo registro.
- **La cassaforte:** le strategie si congelano e si scrivono nel registro prima di leggere una barra. Ogni strategia entra quante volte si vuole, senza frase di conferma (10/11); il registro degli ingressi resta, solo come annotazione da leggere.

BINANCE_PERP_BTCUSDT M15 serve a costruire e collaudare la pipeline: i suoi risultati sono collaudo, non verdetto.

---

## §1 · Le regole del progetto toccate

| regola di oggi | cosa chiede l'incarico | come si fa |
|---|---|---|
| «Parametri fissati a priori, mai ottimizzati sui dati» (`CLAUDE.md`); stop e target «mai ottimizzati» (`docs/00`) | ottimizzare i parametri | eccezione **solo** dentro `engine/fabbrica/`, stop e target compresi, con ogni valutazione contata. Catalogo e Lab restano come sono |
| «Condizioni nei dizionari di `entry_long.py`…» | blocchi in `engine/fabbrica/` | i blocchi parametrici non entrano nei dizionari: cambierebbero la rosa del Lab, `versione_catalogo` e il conteggio delle 143 condizioni |
| «Nuovi indicatori solo in `engine/indicatori.py`» | codice nuovo in `engine/fabbrica/` | gli indicatori nuovi (Donchian, ATR relativo) vanno in `indicatori.py`, solo aggiunte; in `fabbrica/` solo le regole che li usano |

---

## §2 · I file nuovi

Tutti additivi. **Il motore non si modifica**, quindi niente prove d'identità: bastano le suite (`CLAUDE.md`). Lab Crypto e Grid Search restano identici; le uniche righe che toccano file esistenti sono elencate sotto.

| file | contenuto | lavoro |
|---|---|---|
| `engine/fabbrica/ottimizzatore.py` | griglia a passo largo, algoritmo genetico; non sa nulla di trading | L1 |
| `engine/fabbrica/funzioni_prova.py` | Rastrigin, Sphere, Rosenbrock, Ackley | L1 |
| `engine/fabbrica/blocchi.py` | i blocchi con parametri e intervalli | L2 |
| `engine/fabbrica/cache.py` | indicatori e maschere già calcolati | L2 |
| `engine/fabbrica/dati.py` | i tre pezzi di dati e il sigillo sulla cassaforte | L3a |
| `engine/fabbrica/config.py` | lettura, controllo e impronta della config | L3a |
| `engine/fabbrica/generatore.py` | teorie da modelli × blocchi, famiglie, valori degeneri | L3a |
| `engine/fabbrica/valutatore.py` | da una strategia ai bp netti e alle misure | L3a |
| `engine/fabbrica/sintetici.py` | barre e funding inventati per i collaudi, come `funzioni_prova.py` (aggiunto in L3a); in L3b il mercato con il vantaggio piantato | L3a, L3b |
| `engine/fabbrica/ricerca.py` | passi 1 e 2, altopiano, ripresa | L3b |
| `engine/fabbrica/registro.py` | registro delle ricerche (annotazioni solo in aggiunta, senza catena dal 10/11) e conto delle prove: una prova = (ricerca, pezzo, strategia), contata una volta | L3b |
| `engine/fabbrica/selezione.py` | condizione 2, test individuale, famiglie | L4a |
| `engine/fabbrica/cassaforte.py` | strategie congelate, ingresso, registro della cassaforte | L4b |
| `engine/fabbrica/sessione.py` | l'adattatore della Sessione: nomi temporanei nel catalogo, chiusura, schermate 7 e 8 con la finestra in ore | L4b |
| `engine/fabbrica/schede.py` | scheda `.md` e `.json`, regole in parole, trade rifatti dalla sola scheda | L5a |
| `engine/vetrina_fabbrica.py` | le funzioni chiamate dalle celle | L4b (`sessione_da_strategia`), L5a (le altre) |
| `Fabbrica_Strategie_Crypto.ipynb` | il notebook | L5b |
| `test_fabbrica_*.py` | una suite per lavoro, ultima riga «RISULTATO: n/n» | L1–L5 |

**Modifiche additive a file esistenti, dichiarate:** `engine/indicatori.py` (L2, indicatori nuovi); `suite_rapida.py` (L1, solo se serve per legare le suite nuove al codice; in L2 e L3a le durate delle suite nuove); `CLAUDE.md` e `docs/00` (L5, terzo notebook); `engine/vetrina_verifica.py` (L4b, 08/11: parametro facoltativo `finestra` di `verifica_trade`, `controlla_periodo`, `registro_trade`, `_ricalcola`, predefinito la `FINESTRA` del Lab, 500: il Lab non cambia); `engine/fabbrica/registro.py` (L4b: l'ora degli eventi da `adesso()`, che i collaudi fissano; L5a: `imposta_macchina`, il nome della macchina scritto nell'Avvio). L5a, 08/11, tutte additive: `engine/fabbrica/ricerca.py` (parametro facoltativo `avanzamento` di `lancia`, che non cambia la ricerca); `engine/fabbrica/blocchi.py` (`MOTIVI_ESCLUSIONE`); `engine/fabbrica/config.py` (`blocchi_esclusi`, `controlla_tipi_rimasti`); `engine/fabbrica/cassaforte.py` (`trade_entrata`); `engine/fabbrica/sessione.py` (`in_sample`, il calcolo dell'in-sample tolto da `apri_sessione` senza cambiarlo, usato anche dalla scheda); `suite_rapida.py` (le durate delle due suite nuove). L5b, 09/11: `engine/fabbrica/blocchi.py` (`_non_scatta`, l'errore di una config scritta a mano dice quale blocco e perché); `engine/fabbrica/schede.py` (`nome_breve`); `engine/fabbrica/sessione.py` (`s.fabbrica["nomi"]`); `engine/vetrina_fabbrica.py` (i testi della cella 6); `CLAUDE.md` e `docs/00` (il terzo notebook); `suite_rapida.py` (la durata di `test_notebook_fabbrica`).
Nessun pacchetto nuovo per il codice: numpy, pandas, numba e TA-Lib ci sono già. Per eseguire il notebook sul PC e per il suo collaudo con nbclient serve `ipykernel`, installato nella `.venv` del progetto il 09/11 con il via di Mattia (7.4.0); nbclient e nbformat c'erano già.

---

## §3 · La pipeline, punto per punto

### P1 · I dati in tre pezzi

**Come si fa.** Una ricerca lavora su un solo asset, symbol e timeframe scelti nella config. I confini stanno nella config come una data di inizio e tre durate (§6), le stesse su ogni asset. La prima finestra è:

| pezzo | da | a | barre BTC perp M15 (circa) | quota |
|---|---|---|---|---|
| ricerca | 02/01/2020 | 30/06/2023 | 122.500 | 51% |
| selezione | 01/07/2023 | 15/06/2025 17:30 | 68.700 | 29% |
| cassaforte | dopo il 15/06/2025 17:30 | 19/10/2026 13:00 (ultima barra comune a tutti i symbol) | 47.200 | 20% |

- Il 15/06/2025 17:30 coincide con il confine dello studio, ma nasce dalla config: la fabbrica non legge i file dello studio.
- La scelta del 30/06/2023 è solo una proporzione circa 64/36 fra ricerca e selezione, decisa senza guardare i risultati.
- Le barre dopo la data finale restano fuori dalla ricerca.
- **Confini standard sui dati di oggi** (decisione di Mattia, 09/11; al posto della finestra scorrevole del 06/11): a ogni avvio la cella 1 aggiorna i CSV dall'exchange; l'inizio resta fisso (02/01/2020 00:00 UTC), la fine è l'ultima mezzanotte UTC chiusa del CSV (su D1 coincide con la chiusura dell'ultima barra). Così nella stessa giornata UTC la cella 1 rilanciata dà la stessa ricerca, anche con barre nuove, e la cella 2 la riprende; dal giorno dopo è una ricerca nuova. I tre pezzi stanno nelle proporzioni della tabella qui sopra (30624 : 17177,75 : 11779,5 ore, circa 51% / 29% / 20%), con i confini all'inizio di una barra del timeframe; le ore risultanti vanno nella config (`config.confini_standard`). Una config scritta a mano resta com'è. Ogni tratto di cassaforte ha il suo conto delle strategie entrate.

**Si riusa.** `exchange.leggi_csv` con gli stessi controlli di `vetrina.carica_storico` (che accetta solo da M5 a H4: la fabbrica va da M1 a D1; 07/11, §8), `vetrina.costi_storico`, `vetrina.carica_funding`, `exchange.leggi_funding`, `exchange.controlla_storico`, `exchange.copertura_funding`,
`exchange.solo_long`, `vetrina.cartella_dati_avvio`. I costi si calcolano sul pezzo tagliato, non sul file intero
(`costi_exchange` usa il prezzo mediano del `df` che riceve).

**Nuovo** (`dati.py`).
- `carica_pezzi(symbol, timeframe, confini, cartella) -> Pezzi`: legge, taglia subito e restituisce ricerca e selezione; la cassaforte resta sigillata.
- `Pezzi.apri_cassaforte(permesso) -> DataFrame`: senza il permesso creato da `cassaforte.py` si ferma con un errore.
- `impronta_pezzo(df) -> str`: impronta (hash) dei prezzi; se cambia fra ricerca e selezione, tutto si ferma.

**Collaudo.** Il test del veleno, sotto il passo P8. Inoltre: pezzi che non si sovrappongono e non lasciano barre fuori; symbol fuori tabella fermo con errore;
impronta che cambia se cambia una barra.

### P2 · La config

**Come si fa.** Un file JSON (§6) scritto dal notebook prima del lancio. L'impronta si calcola sul contenuto in forma ordinata, seme compreso.
Stessa impronta = stessa ricerca, che si può riprendere. Impronta diversa = ricerca nuova, con le prove che si sommano.

**Si riusa.** `exchange.simboli_exchange` per controllare il symbol; `registro_dataset.chiave_dataset` (solo la funzione che compone la chiave).

**Nuovo** (`config.py`).
- `leggi_config(percorso) -> dict`: controlla campi e intervalli e si ferma se manca qualcosa.
- `impronta_config(config) -> str`.
- `salva_config(config, cartella) -> str`: scrive solo in una cartella nuova; ritorna l'id della ricerca.

**Collaudo.** Stesso contenuto con le chiavi in altro ordine = stessa impronta; un valore cambiato = impronta diversa; salvataggio che non sovrascrive; campi mancanti che fermano tutto.

### P3 · Il generatore

**Come si fa.** Per ogni lato e per ogni modello, tutte le combinazioni di blocchi. Si scarta una teoria con due blocchi della stessa famiglia.
La famiglia dei blocchi del catalogo si misura con `famiglie.py` sul solo pezzo di ricerca (usa i segnali e non i risultati, quindi non è una prova);
per i blocchi parametrici è dichiarata nel blocco e controllata sui valori centrali. Sullo spot, solo long.

**La misura decide (06/11).** Il controllo di L2 mette **ADX e ATR relativo nella stessa famiglia** (ATR relativo sta per il 62,5% dentro ADX, oltre il 60%): non stanno mai nella stessa teoria.

**Quante teorie**, con la lista di P-L2 qui sotto e i modelli T+U, T+F+U, T+F+F+U: 7 trigger × (1 + 7 + 20 coppie di filtri ammesse) × 3 uscite = **588 per lato, 1.176 sui perpetual**.

**I valori degeneri (07/11).** All'avvio di ogni ricerca, per ogni blocco con parametri e per ogni combinazione della griglia del passo 1, si misura `verifica_degenerazione` sul solo pezzo di ricerca (solo segnali, non è una prova e non entra nel conto). Le combinazioni degeneri escono dalla griglia, e i minimi e massimi dello spazio dello zoom seguono la griglia rimasta. Se un blocco resta senza valori, esce dalla config. L'elenco dei valori tolti, con la quota di barre vere, va nel registro della ricerca e su ogni scheda.

**Scelte del 07/11 (§8).**
- **Le uscite non passano dal controllo di degenerazione:** durata, stop e target non cambiano la loro maschera (X0 è mai vera per costruzione), quindi il controllo darebbe lo stesso esito per tutte le combinazioni.
- **I valori degeneri si tolgono per lato:** una combinazione degenere sul long e non sullo short esce solo dal long. Un filtro neutro ha la stessa maschera sui due lati ed esce da tutti e due.
- **Famiglie, misura o dichiarazione:** due blocchi stanno nella stessa famiglia se li unisce `famiglie.py` sul pezzo di ricerca, ai valori centrali, oppure se sono dichiarati insieme (ADX e ATR relativo). Le teorie della lista di P-L2 sono quindi al massimo 1.176; il registro dice quante sono e perché.

**Si riusa.** `famiglie.famiglie` e, per registrare i blocchi per il tempo della misura, `registry.register_entry`, `remove_entries`, `remove_filters`.

**Nuovo** (`generatore.py`).
- `genera_teorie(config, famiglie_blocchi) -> list[Teoria]`, ognuna con un id stabile.
- `spazio_teoria(teoria) -> Spazio`: i parametri e i loro valori per l'ottimizzatore.

**Collaudo.** Conteggio esatto su una lista piccola fatta a mano; nessuna teoria con due blocchi della stessa famiglia; nessuna teoria short sullo spot; stesso ordine a ogni giro; registro delle condizioni identico prima e dopo la misura.

### P-L2 · I blocchi (lista approvata, §8)

Scelti **per meccanismo diverso, senza guardare i risultati**. Tenuti fuori di proposito i trigger che `74` §2 segna come già visti in cima alla rosa (E21, E39) e quello nato da una scheda della mappa (E45). Dal C2 (14/11, §11) la config standard ha tutto il catalogo: E21, E39 ed E45 non sono più tenuti fuori.
Il meccanismo qui sotto è stato **confermato in L2 leggendo le condizioni**: E5 e X3 erano diversi da come li avevo dedotti dai nomi e sono stati rietichettati (§8), le liste non cambiano. Il controllo con `famiglie.py`, che guarda solo i segnali e non conta prove, non ha trovato doppioni.

**Dal 15/11 (§12, voce «Valori standard» di §8): i quattro blocchi con parametri sul valore standard.** Nella config standard
RSI_RIENTRO, DONCHIAN, ADX e ATR_RELATIVO non hanno più le griglie in ore di questo paragrafo: un valore solo per parametro,
in **barre**, lo stesso su ogni timeframe (`blocchi.VALORI_STANDARD`): RSI 14 barre e soglia 30, Donchian 20 barre, ADX 14
barre e soglia 25, ATR relativo 14 / 100 barre e soglia 1,0. Restano fermi al passo 1 e nello zoom e si muovono solo
nell'altopiano (P5). Le griglie in ore qui sotto valgono ancora per le config scritte a mano (periodi in ore o in barre);
le uscite e la finestra delle soglie restano in ore.

**Timeframe da M1 a D1.** Intervalli in **ore**, convertiti in barre secondo il timeframe: niente costanti da M15.
- Un valore diventa la **barra più vicina**, a metà strada verso l'alto, **minimo 1 barra**. Ore zero o negative si fermano con un errore.
- **Minimo di 5 barre (07/11)** per periodo di RSI, periodo di ADX e ATR lungo: i valori sotto salgono a 5. L'ATR breve resta con minimo 1 barra, come durate e canale di Donchian.
- Nella griglia i **valori doppi dopo l'arrotondamento si tolgono**: su D1 le uscite a 1, 2, 4 e 8 ore diventano una sola, 1 barra.
- Le **ore effettive** (barre × durata della barra) si leggono dal blocco, per la scheda: `ore_effettive`, `griglia_ore`, `finestre_ore`.
- I blocchi del catalogo restano come sono e scattano solo su alcuni timeframe: E5 da M1 a D1; E36 da M1 a M30; E47 M5 e M15; E49 ed E51 da M5 a H1; F20 fino a H4 (su D1 la barra è sempre quella delle 00:00). Su un timeframe dove un blocco non scatterebbe mai, due casi (08/11):
  - **config standard:** il blocco esce dalla config con il suo motivo (limite logico, approssimazione esclusa, escluso solo dall'elenco) e la ricerca prosegue;
  - **config scritta a mano:** un blocco scelto esplicitamente che non scatta ferma la config con un errore che dice quale blocco e perché. I filtri con finestre in barre (F2, F3, trend, F25) restano così, e il blocco espone le loro finestre in ore.

**Griglia e spazio.** La **griglia** contiene i valori larghi del passo 1. Lo **spazio** di ogni parametro ha lo stesso minimo e massimo della griglia e il **passo più fine**: 1 barra per i parametri in ore, 1 per le soglie intere (RSI, ADX, percentile dello stop), 0,1 per la soglia di ATR relativo. Lo zoom (P5) si muove nello spazio.

**Le griglie in barre su H1, H4 e D1.** Su M1, M5 e M15 il minimo di 5 barre non cambia nulla; su M30 solo le 2 ore di RSI, da 4 barre a 5.

| parametro | valori in ore | H1 | H4 | D1 |
|---|---|---|---|---|
| durata dell'uscita | 1, 2, 4, 8 | 1, 2, 4, 8 | 1, 2 | 1 |
| periodo RSI | 2, 4, 6, 9, 12 | 5, 6, 9, 12 | 5 | 5 |
| periodo ADX | 4, 6, 9 | 5, 6, 9 | 5 | 5 |
| canale di Donchian | 4, 8, 12, 24, 48, 96 | 4, 8, 12, 24, 48, 96 | 1, 2, 3, 6, 12, 24 | 1, 2, 4 |
| ATR breve | 2, 4 | 2, 4 | 1 | 1 |
| ATR lungo | 24, 48, 96 | 24, 48, 96 | 6, 12, 24 | 5 |

Dove il minimo solleva il valore, le ore effettive escono dall'intervallo in ore: 5 barre di RSI o ADX sono 20 ore su H4 e 120 su D1; 5 barre di ATR lungo su D1 sono 120 ore. La scheda riporta le ore effettive.

**I valori degeneri (07/11).** All'avvio di ogni ricerca, per ogni blocco con parametri e per ogni combinazione della griglia del passo 1, si misura `verifica_degenerazione` sul solo pezzo di ricerca (solo segnali, non è una prova e non entra nel conto). Le combinazioni degeneri escono dalla griglia, e i minimi e massimi dello spazio dello zoom seguono la griglia rimasta. Se un blocco resta senza valori, esce dalla config. L'elenco dei valori tolti, con la quota di barre vere, va nel registro della ricerca e su ogni scheda. Il codice è di L3; in L2 il collaudo dichiara le combinazioni degeneri sulla griglia di D1 con barre sintetiche, e ogni altro esito deve essere OK.

Solo prezzo e volume, niente funding né basis come segnale (`77`).

| tipo | blocco | meccanismo | parametri (valori del passo 1) |
|---|---|---|---|
| trigger, catalogo | E5 (short: E5_SHORT) | rottura dopo inside bar | — |
| trigger, catalogo | E36 (short: E36_SHORT) | momentum di sessione | — |
| trigger, catalogo | E47 (short: E47_SHORT) | rottura dopo compressione | — |
| trigger, catalogo | E49 (short: E49_SHORT) | spazzata e rientro | — |
| trigger, catalogo | E51 (short: E51_SHORT) | esaurimento su volume | — |
| trigger, nuovo | RSI che rientra dalla zona estrema | inversione | periodo 2, 4, 6, 9, 12 ore; soglia 15, 20, 25, 30, 35 (lo short usa 100 − soglia) |
| trigger, nuovo | rottura del canale di Donchian: chiusura sopra il massimo delle N ore precedenti, barra corrente esclusa (short: chiusura sotto il minimo delle N ore precedenti, barra corrente esclusa) | rottura | N = 4, 8, 12, 24, 48, 96 ore |
| filtro, catalogo | F2_MID_VOLATILITY | volatilità | — |
| filtro, catalogo | F3_VOLUME_ABOVE_AVG | volume | — |
| filtro, catalogo | coppia TREND_CONTEXT (F8, F9) | trend | — |
| filtro, catalogo | F25_CHOP_TREND | regime | — |
| filtro, catalogo | F20_SESSION_OVERLAP | orario | — |
| filtro, nuovo | ADX sopra soglia | forza del trend | periodo 4, 6, 9 ore; soglia 15, 20, 25, 30 |
| filtro, nuovo | ATR breve / ATR lungo sopra soglia | volatilità relativa | breve 2, 4 ore; lungo 24, 48, 96 ore; soglia 0,8, 1, 1,2, 1,5 |
| uscita, catalogo | X0 (nessuna regola), X3 (MACD sotto la signal, stato), X1 (svolta del ciclo) | — | i tre parametri qui sotto |

ADX e ATR relativo hanno meccanismi diversi ma stanno nella stessa famiglia, decisa dalla misura (P3).

**Parametri di ogni uscita:** dopo quante ore si esce (1, 2, 4, 8, come `77`); percentile dello stop adattivo (70, 80, 90, 95); target spento o al 90. La finestra delle soglie adattive è di **125 ore**, arrotondata alla barra: 500 barre su M15, 31 su H4 (124 ore), 5 su D1 (120 ore).

**Si riusa.** I dizionari del catalogo tramite `registry`; `aggiungi_indicatori`; `exit_search_bt.soglie_adattive` con `lag` ≥ 1 (`motore_veloce.controlla_lag`); `collaudo_catalogo.verifica_lookahead` e `verifica_degenerazione`.

**Nuovo** (`blocchi.py`, `cache.py`, e in `indicatori.py` solo gli indicatori che mancano).
- `Blocco`: nome, tipo, famiglia, parametri, e `maschera(cache, lato, valori) -> array booleano`.
- `blocchi_da_config(config) -> list[Blocco]`.
- `Cache(df, limite_mb)`: `indicatore(nome, **valori)`, `soglie_uscita(ore, perc_sl, perc_tp)`, con memoria limitata (i meno usati si buttano).

**Collaudo.** Ogni blocco nuovo passa `verifica_lookahead` e `verifica_degenerazione` ai valori estremi e centrali di ogni parametro. Blocco del catalogo = stessa maschera della condizione. Lo short specchio del long su una serie specchiata. Con la cache o senza, stesso risultato. Valori noti calcolati a mano per RSI, ADX, Donchian su una serie corta; per Donchian, una barra che chiude sopra il massimo delle N ore precedenti deve dare segnale anche quando il massimo più alto è il suo: se la barra corrente entrasse nel canale, il segnale non ci sarebbe. Su M1, H4 e D1: conversione, arrotondamento, doppi tolti. Minimo di 5 barre: su M15 le griglie non cambiano; su H1, H4 e D1 i valori sotto salgono a 5 e i doppi si tolgono; `verifica_lookahead` e `verifica_degenerazione` anche su tutta la griglia di D1, perché su M15 il periodo 5 non c'è: lookahead OK su tutto, degenerazione OK tranne le combinazioni dichiarate nel collaudo. Su ogni timeframe, un blocco del catalogo è ammesso solo dove scatta davvero. Per ogni parametro il passo dello spazio è quello fine, e i valori della griglia stanno tutti nello spazio.

### P4 · Passo 1, la scrematura

**Come si fa.** Sul solo pezzo di ricerca, una teoria alla volta.
- Numero da massimizzare: il **t netto in bp** (`giudizio.t_stat`), l'unità che decide sulle crypto (`02`).
- Tetto di **40 prove per teoria**, sui valori larghi della griglia (P-L2). Se fanno fino a 40 punti, griglia completa; se no, algoritmo genetico tarato in ampiezza (molta mutazione, poca eredità).
- **Condizione di qualità 1:** almeno 100 trade; EV netto > 0; il trade migliore pesa al massimo il 10% del totale dei guadagni; totale / drawdown ≥ 1.
- Teoria tenuta se almeno una sua strategia passa. Passano al passo 2 le 150 teorie con il t più alto.
- **L'obiettivo dell'algoritmo (07/11, come nel libro, cap. 3):** il genetico massimizza il t di ogni strategia calcolabile; la condizione di qualità non entra nell'obiettivo e decide solo alla fine (la teoria è tenuta se almeno una strategia passa; si sceglie la migliore fra quelle che passano). NaN solo quando il t non si può calcolare. La riga nel conto resta per tutte. Un punto degenere (P3) o già visto non consuma una delle 40 prove.

Costi come nel Lab: commissione taker, spread di un passo per trade, funding sui perpetual. Leva dentro il tetto solo nel money management: qui si lavora in bp per trade.

**Si riusa.** `motore_veloce._ciclo`, la parte del motore veloce che decide i trade; `montecarlo.drawdown_da_zero`; `exchange.spread_bp`, `exchange.funding_per_trade`; `giudizio.t_stat`; `mercato_nullo.barre_utili` per la quarantena.

**Nuovo.**
- `valutatore.valuta(strategia, cache, costi) -> Misure`: bp netti, trade, t, EV, drawdown, peso massimo. Non costruisce le tabelle del motore completo: è 6-7 volte più veloce (§5).
- `valutatore.trade_completi(strategia, df, costi) -> DataFrame`: gli stessi trade con `MotoreVeloce.run`, per il passo 9.
- `ricerca.passo_1(config, teorie, pezzi, registro) -> DataFrame`: una riga per teoria.

**Collaudo.**
- **Il più importante:** su 200 strategie casuali, `valuta` deve dare gli stessi bp di `MotoreVeloce.run` più `metriche.bp_per_trade` (tolleranza 1e-9), funding e spread compresi, su perpetual e spot.
- Una strategia su dati fatti a mano con trade e bp noti.
- Ogni valutazione è una riga nel registro, anche se scartata subito: conteggio esatto.

### P5 · Passo 2, lo zoom e l'altopiano

**Dal 15/11 (§12):** con la config standard i quattro blocchi con parametri hanno un valore solo e nello zoom restano fermi
(un asse di un punto): lo zoom cerca solo durata, stop e target delle uscite; i blocchi si muovono solo nell'altopiano.

**Come si fa.** Per ogni teoria tenuta, **3 giri da 90 prove**: ogni giro riparte attorno alle 5 strategie migliori del giro prima, con intervalli più stretti e passo più piccolo, fino al passo più fine dello spazio (P-L2): 1 barra, 1 per le soglie intere, 0,1 per la soglia di ATR relativo. Per esempio il periodo da 8-16-24 barre a 12-14-16 barre, poi a 13-14-15. Se lo spazio ristretto ha meno punti del budget del giro: forza bruta.

**Le 5 da cui riparte un giro (07/11, risposta di Mattia).** Si scelgono per t fra tutte le strategie calcolabili della teoria provate fino a quel giro, passo 1 compreso, che passino o no la condizione di qualità. La condizione di qualità decide solo alla fine: si tiene la migliore fra quelle che passano; se nessuna passa, la teoria esce.

**L'intervallo di un giro (07/11).** Per ogni parametro, l'intervallo va dal minimo al massimo delle 5 migliori, allargato del passo del giro prima da ogni lato (al primo giro: il buco più largo della griglia), dentro i confini dello spazio. Quell'intervallo si prova con il passo nuovo: al primo giro metà del buco più largo della griglia, al secondo un intermedio (la media geometrica fra quella metà e il passo fine, arrotondata al passo fine), al terzo il passo fine (1 barra, 1, 0,1). Per esempio un buco di 8 barre dà i passi 4, 2, 1; uno di 96 barre 48, 7, 1. **Collaudo:** ogni intero fra due punti della griglia larga è raggiungibile in 3 giri.
*Come è scritto in L3b (dettagli che la regola non fissava):*
- passi arrotondati a metà strada verso l'alto, mai sotto il passo fine; con un numero di giri diverso da 3, una scala geometrica dalla metà del buco al passo fine;
- il reticolo del giro parte dal minimo delle 5, così le 5 ci stanno;
- il buco più largo e i confini sono quelli della griglia rimasta dopo i valori degeneri;
- il target è un interruttore: nel giro restano i valori che hanno le 5;
- spazio del giro con al massimo `prove_per_giro` punti: si prova tutto; se no, il genetico di L1 con le opzioni predefinite, con un seme che nasce da seme della ricerca + id della teoria + giro.

**Altopiano, dettagli di L3b.** Un vicino degenere si scarta e si annota, come nello zoom: non è un vicino e non conta. Un vicino già visto non si rivaluta. Se le prove dell'altopiano finiscono (`prove_max`) prima del giudizio, la teoria esce con quel motivo.

**La stessa strategia in due giri.** Si riconosce dall'impronta (id_strategia, P8): non si rivaluta e si conta una volta sola nel conto delle prove (P7).

**Le combinazioni nuove (07/11).** Ogni combinazione nuova proposta dallo zoom o dall'altopiano passa da `verifica_degenerazione` (solo segnali, sul pezzo di ricerca) prima di essere valutata: se è degenere si scarta, si annota e non conta come prova.

**Altopiano, la misura.** Per la strategia scelta si prova ogni parametro numerico, uno alla volta, con i suoi vicini.

*I vicini:*
- **Parametri in ore:** valore ±15%, arrotondato alla barra più vicina, con spostamento minimo di 1 barra. Sotto il minimo del parametro (1 barra; 5 per il periodo di RSI e ADX e per l'ATR lungo) il vicino non esiste e resta l'altro. Esempi:

| valore | M15, in barre | vicini in barre | H1, in barre | vicini in barre |
|---|---|---|---|---|
| 1 ora | 4 | 3 e 5 | 1 | 2 |
| 2 ore | 8 | 7 e 9 | 2 | 1 e 3 |
| 4 ore | 16 | 14 e 18 | 4 | 3 e 5 |
| 8 ore | 32 | 27 e 37 | 8 | 7 e 9 |

- **Soglie di RSI, ADX e rapporto ATR (dal 15/11, §12, D2 = B):** valore ±15%, arrotondato al passo della soglia (1, o 0,1 per il rapporto ATR); a metà strada, lontano dal valore; spostamento di almeno un passo. Sul valore standard: RSI 30 → 25 e 35, ADX 25 → 21 e 29, ATR 1,0 → 0,8 e 1,2 (`ricerca.soglia_vicina`). Vale anche per le config scritte a mano. *Prima del 15/11:* il valore adiacente nella griglia di P-L2, come il percentile dello stop qui sotto.
- **Percentile dello stop:** il valore adiacente nella griglia di P-L2, sopra e sotto. Se lo zoom ha scelto un valore fra due della griglia, i vicini sono quei due. Al bordo della griglia resta un vicino solo. La griglia non cambia con il timeframe.
- **Periodi dei quattro blocchi con parametri, in barre (dal 15/11):** la regola dei parametri in ore qui sopra, ±15% alla barra più vicina: 14 → 12 e 16, 20 → 17 e 23, 100 → 85 e 115.
- **Target spento o al 90** è un interruttore, non un numero: non ha vicini.

*La strategia regge se:*
- la mediana del t dei vicini è almeno 0,7 volte il suo t;
- il vicino peggiore ha t almeno 0,4 volte il suo t;
- tutti i vicini hanno EV netto > 0.

Le soglie stanno nella config; anche i vicini sono prove, al massimo 60 per teoria (nel caso più largo 9 parametri numerici × 2 vicini × 3 candidate = 54). Se la migliore non regge, si passa alla seconda, fino a 3, poi la teoria esce.

**Si riusa.** L'ottimizzatore di L1 e il valutatore di P4.

**Nuovo** (`ricerca.py`).
- `zoom(teoria, partenza, config, ...) -> Giro`.
- `vicini(strategia, griglia, timeframe) -> list[Strategia]`: la regola qui sopra.
- `altopiano(strategia, spazio, soglie, ...) -> dict`: t del centro, mediana, peggiore, esito.

**Ripresa.** Il seme di ogni teoria nasce da seme della ricerca + id della teoria: il risultato non dipende dall'ordine né dal numero di processi. A ogni teoria finita si scrive su disco; alla ripresa si saltano le teorie già scritte.

**Collaudo.**
- **Picco stretto:** una funzione il cui t crolla già a ±15% sulle ore, o al valore adiacente sulle soglie, non passa l'altopiano.
- **Picco largo:** una funzione il cui t a ±15% e al valore adiacente resta sopra le soglie, passa.
- **I vicini:** la tabella qui sopra rifatta a mano su M15 e H1, più H4 e D1, spostamento minimo compreso; bordo della griglia; valore fra due punti della griglia; nessun vicino per il target.
- **Stessa strategia in due giri dello zoom:** una sola valutazione, una sola riga nel conto.
- Fermata a metà e ripresa = stesso risultato, bit per bit, stesso conto delle prove. 1 processo o 3 = stesso risultato. Seme fisso = stesso risultato. Budget mai superato.

### P6 · La selezione

**Come si fa.** Le sopravvissute si valutano, parametri congelati, sul pezzo di selezione. Gli indicatori si calcolano su ricerca + selezione e poi si taglia, così non partono da zero.
- **Condizione di qualità 2:** almeno 50 trade; `giudizio.verdetto` senza SCARTATA, con EV in bp e P(EV<0) sotto il 5%; il trade migliore pesa al massimo il 15%; totale / drawdown ≥ 0,5.
- **Test individuale, che decide:** t netto sul pezzo di selezione ≥ `giudizio.soglia_rumore(1)` = **1,96**.
- **Famiglie fra le sopravvissute:** dalla stessa famiglia si tiene una sola strategia, quella con il t di selezione più alto. Anche questa è una scelta fra tante, già compresa nel conto del passo 7.

**Si riusa.** `giudizio.scheda_strategia` con `unita="bp"`, `giudizio.verdetto`, `giudizio.soglia_rumore`, `famiglie.famiglie` e `famiglie.sovrapposizioni` con regole già decise (quota 70%, lift 1,3, famiglia 60%).

**Nuovo** (`selezione.py`). `seleziona(sopravvissute, pezzi, config) -> DataFrame`: una riga per strategia, con esito e motivo. `famiglie_strategie(strategie, df) -> DataFrame`: registra le strategie come entry temporanee con un prefisso e poi le toglie.

**Collaudo.** Una strategia con il segnale noto su dati fatti a mano passa o non passa secondo la regola; un t appena sotto e uno appena sopra 1,96; due strategie identiche finiscono nella stessa famiglia e ne resta una; una strategia scartata qui non può più comparire ai passi dopo; registro delle condizioni pulito alla fine.

**Vantaggio piantato, il collaudo di tutta la pipeline:** su un mercato finto con un vantaggio inserito a parametri noti, una ricerca piccola trova quel blocco con valori vicini a quelli giusti e lo porta oltre la selezione. Sta nella suite.

*Come è scritto in L4a (08/11, scelte di Mattia in §8 e dettagli che la regola non fissava):*
- **Il pezzo:** ricerca e selezione attaccate, con gli indicatori; finisce all'ultima barra della selezione, nessuna barra della cassaforte. `aggiungi_indicatori` toglie le barre di riscaldamento in testa, quindi la prima barra della selezione si trova per data, e se una barra della selezione manca tutto si ferma. I segnali prima di quella barra si spengono: ogni trade nasce nella selezione.
- **Il trade ancora aperto all'ultima barra resta fuori**, come in tutto il motore (`motore_veloce`, U7) e come al passo 1 sul pezzo di ricerca: non si chiude con un prezzo inventato e non legge barre della cassaforte.
- **I costi** sono quelli del pezzo di selezione (`Pezzi.costi("selezione")`), con il funding dei due pezzi attaccato.
- **P(EV<0):** `giudizio.p_ev_negativo` (10.000 ricampionamenti, seme 0) sui bp di selezione; il verdetto è `giudizio.verdetto` con EV e P(EV<0) in bp. La scheda completa (`scheda_strategia`) resta per L5.
- **Ordine dei giudizi:** prima la condizione 2, poi il test individuale; il motivo dice la prima regola che non passa.
- **Famiglie:** sui segnali finali (trigger, filtri, quarantena) di ricerca + selezione, lato per lato. Due strategie stanno insieme se `famiglie.famiglie` le unisce (famiglia 60%, lift 1,3) **o** se `famiglie.sovrapposizioni` le dà doppioni (quota 70%, lift 1,3): le regole sono passate per esteso, anche dove sono già quelle predefinite. Resta la strategia con il t di selezione più alto, a parità l'id più piccolo. Esiti: «scelta», «stessa famiglia», «scartata». Solo le «scelte» possono andare oltre (`controlla_ammessa` si ferma con le altre).
- **Su disco:** `selezione.json` nella cartella della ricerca, scritto una volta e riletto alla ripresa; la fine della ricerca nel registro porta l'esito di ogni strategia. Accanto al test individuale, `prove_asset` e `soglia_da_leggere` (P7).

### P7 · Il conto delle prove, da leggere

**Come si fa.** Ogni strategia valutata è una riga nel file delle prove, anche se scartata subito: passo 1, zoom, vicini dell'altopiano, selezione, cassaforte. La stessa strategia uscita in due giri dello zoom si riconosce dall'impronta, non si rivaluta e si conta una volta sola; lo stesso per una strategia che rientra in cassaforte (10/11). Il conto **k** è il totale di quelle righe per l'asset (symbol + timeframe), sommando tutte le ricerche della fabbrica e tutte le macchine. La scheda mostra k e la soglia corrispondente, `giudizio.soglia_rumore(k)`, accanto al test individuale. Con 100.000 prove la soglia è **5,02** (10.000: 4,56; 1.000.000: 5,45).

Il conto **non decide**: nessun esito dipende da k.

**Si riusa.** `giudizio.soglia_rumore`.

**Nuovo** (`registro.py`).
- `aggiungi_prove(cartella, righe) -> None`.
- `conto_prove(cartella, symbol, timeframe) -> int`.

**Collaudo.**
- Conteggio esatto su una ricerca piccola; due ricerche si sommano; una ripresa non conta due volte; la stessa strategia in due giri dello zoom conta una volta.
- Stessa ricerca con il conto alterato: stessi esiti, cambia solo il numero sulla scheda.
- **Separazione dal Lab:** una ricerca completa, cassaforte compresa, lascia identica al bit una cartella dello studio di prova.

### P8 · La cassaforte

**Come si fa.**
- Si scelgono le strategie che entrano, fra quelle rimaste dopo la selezione. L'elenco si congela e si scrive nel registro **prima** di leggere una sola barra.
- Si valutano sulla cassaforte con il motore completo. **Decide il test individuale:** t netto sulla cassaforte ≥ **1,96**. L'esito si aggiunge al registro; si tiene la scheda di tutte.
- **Ingressi senza limiti** (10/11): ogni strategia può entrare quante volte si vuole, nello stesso tratto o in altri; ogni ingresso è un evento nel registro, con il suo esito. La stessa strategia sulla stessa cassaforte è la stessa prova: il conto non cresce. Il tratto è identificato da symbol, timeframe, inizio e fine della cassaforte. L'identità di una strategia è un'impronta di symbol, timeframe, lato, blocchi e valori in barre, quindi **un parametro cambiato è una strategia nuova**.
- **Strategie nuove possono entrare**, anche da ricerche successive. Il registro tiene quante strategie sono entrate in ogni tratto: è un numero da leggere, sulla schermata 5 e sulla scheda, e non decide.
- Il registro dice data, id della ricerca, impronta della config, tratto, strategie, esito, strategie entrate in quel tratto fino a quel momento. Dal 10/11 (scelta B) è un file di annotazioni, solo in aggiunta: niente impronta della riga prima, niente controllo; una riga cambiata o tolta si legge com'è e non ferma niente. I registri scritti prima, con l'impronta, si leggono come gli altri.
- I controlli leggono i registri di tutte le macchine.

**Limiti dichiarati.** Il file sta sul disco di Mattia e si può cambiare a mano: il registro annota, non protegge. Se PC e Colab fanno entrare la stessa strategia nello stesso momento, prima che Drive sincronizzi, i due non si vedono.

**Si riusa.** `motore_veloce.MotoreVeloce`, `exchange.aggiungi_funding`, `aggiungi_spread_passo`, `metriche.bp_per_trade`, `giudizio.scheda_strategia`, `giudizio.soglia_rumore`.

**Nuovo** (`cassaforte.py`).
- `id_strategia(strategia, symbol, timeframe) -> str`.
- `tratto(symbol, timeframe, confini) -> str`: l'identità del tratto di cassaforte.
- `gia_entrata(cartella, tratto, id_strategia) -> bool`: guarda solo quel tratto.
- `entra(id_ricerca, strategie) -> dict` (dal 10/11 senza la frase di conferma).
- `strategie_entrate(cartella, tratto) -> int`: il conto di quel tratto.

**Collaudo: «la cassaforte non si legge prima del passo 8».**
- **Il test del veleno:** stessa ricerca due volte, passi 1–7, la seconda con le barre della cassaforte alterate o riempite di valori assurdi: **risultati e registro identici, bit per bit**. Se un solo calcolo legge la cassaforte, il test fallisce.
- **(10/11) Stessa strategia di nuovo nello stesso tratto:** entra, un ingresso e un esito in più, nessuna prova nuova.
- **Stessa strategia in un tratto che non si sovrappone:** entra; il conto del tratto nuovo parte da 1 e quello del tratto vecchio non cambia.
- **(10/11) In una cassaforte sovrapposta** entrano sia una strategia nuova sia una già entrata.
- **Registro modificato a mano** (10/11): si legge com'è, non ferma niente.
- Stessa strategia con un parametro cambiato, stesso tratto: entra, e il numero delle strategie entrate sale di uno.
- `Pezzi` senza permesso: errore.
- Elenco delle strategie scritto prima della lettura: controllato con un dataset che si rompe alla prima lettura.

*Come è scritto in L4b (08/11):*
- **L'ordine di `entra(cartella_dati, id_ricerca, strategie)`.** Prima, senza leggere nessun file di barre, nemmeno ricerca e selezione: config e `selezione.json` della ricerca, ogni strategia «scelta» in selezione (dal 10/11 niente catena dei registri, niente frase di conferma né controlli sugli ingressi già fatti). Poi l'elenco nel registro (evento `ingresso_cassaforte`, con le strategie entrate nel tratto fino a quel momento). Solo dopo il permesso e la lettura dei dati; le impronte di ricerca e selezione devono essere quelle dell'avvio. L'esito va nel registro come `esito_cassaforte`.
- **Il tratto** è `<SYMBOL>_<TIMEFRAME>_<inizio>_<fine>` della cassaforte. `congela` fa la parte del registro da sola (la usano i collaudi delle regole).
- **Il pezzo di cassaforte:** ricerca, selezione e cassaforte attaccate per gli indicatori; i segnali prima della prima barra della cassaforte sono spenti; il trade ancora aperto all'ultima barra resta fuori, come nel motore. Motore completo (`trade_completi`). Costi del pezzo di cassaforte, con il prezzo mediano della cassaforte (P1: «i costi si calcolano sul pezzo tagliato»; il Lab usa invece l'in-sample per l'out-of-sample).
- **Decide il test individuale:** t netto in cassaforte ≥ 1,96. Ogni strategia entrata è una prova (pezzo «cassaforte»); accanto, il conto dell'asset, la soglia da leggere e le strategie entrate nel tratto.
- **Un'interruzione fra l'ingresso e la lettura:** le strategie restano entrate; `esito_cassaforte(cartella_dati, id_ricerca)` rifà la valutazione delle strategie già entrate, senza un ingresso nuovo, e scrive l'esito una volta sola.

### P9 · Money management, stress test, verifica dei trade

**Come si fa.** Si riusano le schermate 7, 9 e 8 del Lab. La percentuale si calibra su ricerca + selezione (l'«in-sample») e la cassaforte fa da «out-of-sample», come nel Lab; leva mai oltre il tetto (perpetual 2, spot 1).

**Si riusa.** `vetrina.money_management`, `vetrina.stress_test`, `vetrina_verifica.verifica_trade`, `vetrina_verifica.lente`. Queste funzioni leggono una `Sessione` (campi usati: `trades_is`, `trades_oos`, `df`, `df_is`, `df_oos`, `symbol`, `pip`, `spread_pips`, `uscite`, `da_exchange`, `filtro`, `fs`, `tabelle`, `mm`, `controlli`, `cartella`).

**Nuovo** (`vetrina_fabbrica.py`). `sessione_da_strategia(strategia, pezzi) -> Sessione`. Riempie quei campi con i trade del motore completo, senza cambiare una riga delle funzioni del Lab.

**Rischio da verificare in L4:** ho visto i nomi dei campi, non come vengono usati. Se `fs` è troppo legato al Lab, il ripiego è chiamare le funzioni sotto (`money_management_trade`, `montecarlo.*`).

**Collaudo.** Su un sistema costruito nel Lab e rifatto a mano nella fabbrica, stessi trade e stessi numeri delle schermate 7, 9 e 8.

*Come è scritto in L4b (08/11, scelta di Mattia in §8):*
- **Dove:** `engine/fabbrica/sessione.py` (`apri_sessione`, `sessione` per il blocco `with`, `chiudi`, `money_management`, `verifica_trade`); `engine/vetrina_fabbrica.py` nasce con la sola `sessione_da_strategia`.
- **In-sample** = ricerca + selezione, con i loro indicatori e i loro costi; i trade finiscono all'ultima barra della selezione. **Out-of-sample** = la cassaforte, con i trade di `entra` riportati alle barre del suo pezzo. Una Sessione si apre solo per una strategia entrata in cassaforte.
- **I nomi temporanei:** trigger e filtri della strategia si registrano nel catalogo come `FAB_SES_<n>_<blocco>`; ogni nome restituisce la maschera già calcolata dalla fabbrica, letta per data, così non riparte da zero all'inizio della cassaforte. `chiudi(s)` li toglie, anche dopo un errore a metà dell'apertura o dentro il blocco `with`.
- **Schermata 7:** `money_management_trade` (la funzione sotto la schermata del Lab) con la finestra delle soglie di 125 ore in barre e il lag della fabbrica; `simulazioni` facoltativo (predefinito quello del Lab, 10.000).
- **Schermata 8:** `vetrina_verifica.verifica_trade(s, finestra)` con la stessa finestra; `lente(s, mostra_trigger=False)`, perché i disegni delle figure del Lab non conoscono i nomi temporanei. **Schermata 9:** `vetrina.stress_test(s)` così com'è.
- **Il collaudo fatto al posto del «sistema rifatto a mano».** Il Lab calcola in-sample e out-of-sample ognuno da sé, con gli indicatori che ripartono da zero, la fabbrica no: i trade vicini all'inizio dell'out-of-sample non sarebbero gli stessi. Si controlla quindi l'adattatore: su M15 la schermata 7 del Lab e l'adattatore passano a `money_management_trade` gli stessi argomenti; la verifica dell'adattatore è uguale a quella del Lab con le sue 500 barre; su H1 la finestra è di 125 barre e ogni regola resta OK.

### P10 · La scheda

**Come si fa.** Un `.md` e un `.json` per strategia (§6): blocchi, regole in parole, valori, dati usati, prove contate, esito di ogni passo. La regola in parole è costruita dal testo di ogni blocco con i valori inseriti.

**Si riusa.** I numeri di `giudizio.scheda_strategia`; le uscite di P9.

**Nuovo** (`schede.py`). `scrivi_scheda(strategia, esiti, cartella) -> tuple[str, str]`; `leggi_scheda(percorso) -> dict`.

**Collaudo.** Dalla sola scheda `.json` si ricostruisce la strategia e si riottengono gli stessi trade, bit per bit. Questa è la prova che la scheda basta da sola.

*Come è scritto in L5a (08/11, versione approvata da Mattia):*
- **Per quali strategie:** una scheda per ogni strategia entrata in cassaforte (`schede(r)`, cella 7), in `<ricerca>/schede/<id_strategia>.md` e `.json`. Rieseguita, la cella le riscrive: vengono dai calcoli, il registro non cambia.
- **Le regole in parole** (`regole_in_parole`): ogni blocco ha un testo per il long e uno per lo short (`TESTI_TRIGGER`, `TESTI_FILTRI`, `TESTI_USCITE`), scritto leggendo il codice del blocco; i valori entrano in ore e in barre del timeframe, per esempio «il Close supera il massimo degli High delle 12 ore (48 barre) precedenti». L'uscita dice durata, regola, stop e target («la distanza che contiene il 90% delle escursioni contrarie dei trade di 4 ore delle ultime 125 ore»).
- **La verifica dei trade** (schermata 8 del Lab) gira sempre nella cella 6; l'esito delle sue regole (le sei sui trade e quella sui segnali non tradati) va nella scheda, `.md` e `.json`, con money management e stress test. Il riassunto della 6 sta in `<ricerca>/mm/<id_strategia>.json`; senza la 6 la scheda dice «non calcolati: esegui la 6».
- **I blocchi tolti** su quel timeframe, con il motivo, sono nella scheda e in `riepilogo.json` della ricerca (§8, 08/11).
- **In fondo al `.md`** la frase «La scheda descrive cosa è successo sui dati; la decisione è tua.» (Mattia, 08/11).
- **Il collaudo P10** (`test_fabbrica_schede.py`): dalla sola scheda `.json` (`trade_da_scheda`) gli stessi trade al bit, in-sample (quelli della Sessione) e in cassaforte (quelli di `entra`), su BYBIT_SPOT_ETHUSDT M15 e su BINANCE_PERP_BTCUSDT H1 con il funding. Un valore cambiato nella scheda non torna con l'id; impronte dei dati diverse fermano; una strategia mai entrata non riapre la cassaforte (`cassaforte.trade_entrata`).

---

## §4 · L'ottimizzatore (L1)

Separato: riceve una funzione e uno spazio, restituisce valori. Non importa niente del trading; un test lo controlla.

- `griglia_larga(spazio, punti_max, seme) -> list[punto]`: griglia completa se ci sta, altrimenti punti sparsi in modo uniforme.
- `genetico(funzione, spazio, budget, seme, opzioni, stato=None) -> Esito`: elitismo, torneo, incrocio uniforme, mutazione; `stato` serve a riprendere.
- `Esito`: punti provati, valori, migliore, valutazioni fatte, stato. Massimizza; NaN = «scartata». Un punto già valutato non si rivaluta e non si conta due volte.

**Collaudo (funzioni di prova con minimo noto).**

| prova | richiesta |
|---|---|
| Rastrigin 2 e 5 dimensioni, Sphere, Rosenbrock, Ackley | vicino al minimo noto in almeno 45 semi su 50 |
| confronto con la ricerca a caso, stesso budget | meglio in media, su ognuna |
| budget | mai superato |
| seme | stesso seme, stessi punti, bit per bit |
| ripresa | a metà e poi avanti = tutto in una volta |
| spazi con interi, categorie e NaN | nessun errore, nessun valore fuori intervallo |

I parametri predefiniti dell'algoritmo si tarano **qui**, sulle funzioni di prova, mai sul mercato.

---

## §5 · La velocità

**Come ho misurato.** Sul PC di Mattia (i5-9400F, 6 core, 16 GB), con **barre sintetiche**: stesso numero di barre del file, nessun dato vero, nessuna prova. Trigger su circa l'1% delle barre. Script nella cartella temporanea, non nel repo.

| misura | 238.933 barre (tutto BTC perp M15) | 122.500 barre (pezzo di ricerca) |
|---|---|---|
| `MotoreVeloce.run` completo | 51,2 ms (2.050 trade) | 24,6 ms (1.023 trade) |
| percorso corto: ciclo + bp + t | 8,2 ms | 3,7 ms |
| RSI / ATR / ADX | 1,4 / 4,2 / 3,7 ms | 0,7 / 0,4 / 1,7 ms |
| Donchian | 11,6 ms | 5,3 ms |
| `soglie_adattive` | 313 ms | 161 ms |

**A regime, con il percorso corto più maschere e drawdown, sul pezzo di ricerca:**

| processi | valutazioni al secondo |
|---|---|
| 1 | 380 |
| 3 | 543 |
| 5 | 532 |
| 6 | 540 |

**Oltre 3 processi non si guadagna**, probabilmente per il limite della memoria. Bastano 3, e il PC resta usabile.

**Stima per una ricerca standard (100.000 prove).** Il funding, le scritture su disco e le maschere dei filtri non sono nella misura: per prudenza calcolo con **250 valutazioni al secondo**.

| voce | tempo |
|---|---|
| 100.000 prove a 250 al secondo | circa 7 minuti |
| con `MotoreVeloce.run` completo a 1 processo, per confronto | circa 40 minuti |
| preparazione (indicatori del catalogo, stop adattivi) | **non misurata**, stima pochi minuti; si misura in L2 |
| **tempo obiettivo, passi 1–6** | **15 minuti** |

Dentro la preparazione, ogni combinazione nuova di ore, stop e target chiede una chiamata a `soglie_adattive`, poi resta in cache: 32 combinazioni al passo 1, di più con lo zoom e con i vicini in barre dell'altopiano.

Il budget si divide così (massimi, fissati per teoria, così il risultato non dipende dall'ordine):

| voce | conto | prove |
|---|---|---|
| passo 1 | 1.176 teorie × 40 | 47.040 |
| passo 2 | 150 teorie × 270 | 40.500 |
| altopiano | 150 teorie × 60 | 9.000 |
| selezione | al massimo | 150 |
| cassaforte | al massimo | 150 |
| **totale** | sotto il tetto di 100.000 | **96.840** |

Il primo giro di L3 misura il tempo vero; se manca l'obiettivo di oltre il doppio, si torna da Mattia prima di andare avanti.
**Misurato in L3b (07/11),** su barre sintetiche lunghe come lo storico di BTC perp M15 (122.496 barre nel pezzo di ricerca), config standard, 3 processi: passi 1–2 con l'altopiano in **222 secondi (3,7 minuti)**, con 82.343 prove (passo 1 43.200, zoom 38.179, altopiano 964). Preparazione 8 s, passo 1 61 s, passo 2 e altopiano 151 s. M5 costa circa 3 volte M15, a parità di prove.

---

## §6 · Config e scheda

**Dove stanno.** Nella cartella dei dati, che non va su GitHub, in `fabbrica/<SYMBOL>_<TIMEFRAME>/`, fuori da `studio/`:
- `registro_<macchina>.jsonl`: il registro dell'asset, annotazioni solo in aggiunta (dal 10/11 senza catena di impronte);
- `<id>/`: una cartella per ricerca (id = data + inizio dell'impronta), con `config.json`, `prove_<macchina>.csv` (una riga per prova), `stato.json` (a che punto è), `schede/`.

**Config.**

```json
{
  "versione": 1,
  "symbol": "BINANCE_PERP_BTCUSDT",
  "timeframe": "M15",
  "confini": {"inizio": "2020-01-02 00:00", "ricerca_ore": 30624, "selezione_ore": 17177.75, "cassaforte_ore": 11779.5},
  "lati": ["long", "short"],
  "blocchi": {"E47": {}, "RSI_RIENTRO": {"periodo_ore": [2, 4, 6, 9, 12], "soglia": [15, 20, 25, 30, 35]}},
  "modelli": [{"trigger": 1, "filtri": [0, 2], "uscite": 1}],
  "qualita_1": {"trade_min": 100, "ev_min_bp": 0, "peso_max": 0.10, "totale_su_dd_min": 1.0},
  "qualita_2": {"trade_min": 50, "p_ev_neg_max": 5.0, "peso_max": 0.15, "totale_su_dd_min": 0.5},
  "altopiano": {"variazione_ore": 0.15, "spostamento_min_barre": 1, "mediana_min": 0.7, "peggiore_min": 0.4,
                "candidati_max": 3, "prove_max": 60},
  "test_individuale": {"alfa": 0.05},
  "budget": {"totale": 100000, "per_teoria_passo_1": 40, "teorie_passo_2": 150, "giri_zoom": 3, "prove_per_giro": 90},
  "seme": 0,
  "processi": 3
}
```

**`processi` non entra nell'impronta (08/11):** non cambia i risultati (collaudato: 1 processo = 3 processi), quindi la stessa ricerca si riprende anche con un numero di processi diverso; il `config.json` resta quello del primo salvataggio.

I confini sono **durate**, in ore, così non dipendono dal timeframe. Sopra c'è la prima finestra (P1). Dal 09/11 la config standard non ha più queste ore fisse: la cella 1 le calcola con `confini_standard`, dall'inizio fisso all'ultima mezzanotte UTC chiusa, nelle proporzioni della prima finestra (P1).

**Scheda `.json`**: `id_strategia`, `id_ricerca`, `impronta_config`, `impronte_dati`, `symbol`, `timeframe`, `lato`, `blocchi` (nome e valori), `uscita`, `regole` (testo), `esiti` (per ogni passo: pezzo, trade, EV in bp, t, drawdown, condizione, esito, motivo), `altopiano`, `test_individuale` (t e soglia in selezione e in cassaforte), `prove` (di questa ricerca, totale della fabbrica sull'asset, soglia corrispondente), `cassaforte` (data, tratto, esito, strategie entrate in quel tratto), `mm`, `stress`, `software` (commit del repo). In L5a (08/11) anche: `verifica` (le regole della verifica dei trade), `parametri_mm`, `blocchi_esclusi` (con il motivo), `strategia` e `config_strategia` (quello che serve a rifare i trade dalla sola scheda), `versione_scheda`.

**Scheda `.md`**, la stessa cosa in parole: **Regole** (per esempio «long quando…, solo se…, stop…, esce dopo…») · **Da dove viene** (ricerca, dati) · **Il cammino** (una riga per passo, con il test individuale) · **Da leggere** (prove contate e soglia corrispondente, strategie entrate in cassaforte) · **Money management e stress test**. In fondo sempre la frase: «La scheda descrive cosa è successo sui dati; la decisione è tua.» (Mattia, 08/11).

---

## §7 · Il notebook `Fabbrica_Strategie_Crypto.ipynb`

Come il Lab: nelle celle solo la chiamata a una funzione di `engine/vetrina_fabbrica.py` (scritte in L5a; il notebook è L5b). Ogni cella di codice ha sopra una cella di testo di al massimo 6 righe, nel formato di `docs/81` §5: **Cosa fa** · **Come leggere**, con un esempio numerico · **Poi**; nessuna sigla senza spiegarla. Numeri qui sotto: **esempi inventati**, solo per il testo. Versione approvata da Mattia l'08/11; i testi li rivede in L5b.

**Glossario in testa.**

- **Long / short:** guadagni se il prezzo sale / se scende.
- **Perpetual:** un contratto sulla moneta senza scadenza; si può andare long o short. **Spot:** compri la moneta vera, solo long.
- **Spread:** la differenza fra il prezzo a cui compri e quello a cui vendi nello stesso momento.
- **bp (punto base):** un centesimo dell'1%. Un trade che guadagna l'1% fa 100 bp.
- **Costo:** quello che paghi all'exchange per ogni trade (commissione, spread, funding). Tutti i numeri sono già al netto.
- **Funding:** il pagamento periodico fra chi è long e chi è short sui perpetual. Può essere un costo o un incasso.
- **EV:** il guadagno medio per trade, al netto dei costi.
- **Drawdown:** il calo massimo dal punto più alto del conto.
- **t:** quanto il guadagno medio per trade si distingue dal caso. Più è alto, meno è probabile che sia fortuna.
- **Test individuale:** il t della strategia contro la soglia per una prova sola (1,96). È il test che decide.
- **MM (money management):** quanto rischiare a ogni trade.
- **Blocco:** un mattoncino: un trigger (quando entrare), un filtro (quando è permesso entrare), un'uscita.
- **Modello:** lo schema, per esempio «1 trigger + 1 filtro + 1 uscita». **Teoria:** un modello con i blocchi scelti, senza numeri. **Strategia:** una teoria con tutti i numeri.
- **Giro:** una passata di ricerca su una teoria. **Prova:** ogni strategia provata, anche se scartata subito. **Budget:** quante prove al massimo.
- **Condizione di qualità:** regole sì/no che una strategia deve passare.
- **Altopiano:** la strategia regge anche con i parametri un po' spostati.
- **Selezione:** il secondo pezzo di dati, dove decide il test individuale.
- **Famiglia:** strategie che entrano quasi negli stessi momenti; se ne tiene una sola.
- **Imbuto:** quante strategie restano a ogni passo.
- **Cassaforte:** l'ultimo pezzo di dati, mai usato per costruire le strategie.

**Avvio** (`avvio(cartella_dati, macchina)`). Campo: il nome di questa macchina (`pc`, un secondo PC `pc2`; su Colab è sempre `colab`), così due PC con Drive non scrivono lo stesso file. Non scarica dati: dal 09/11 si aggiornano alla cella 1. Se la cartella dei dati non c'è, la crea.
*Cosa fa:* prepara il notebook e trova i dati. *Come leggere:* la cartella, i symbol con l'ultima barra (per esempio «16 file, ultima barra 19/10/2026»); per ogni ricerca già fatta, a che punto è, le strategie entrate e la fine dell'ultima cassaforte usata (09/11: le «barre dopo» non ci sono più, la finestra scorrevole è superata). *Poi:* vai alla 1.

**1 · Configura** (`configura(cartella_dati, exchange, mercato, moneta, timeframe, processi)`). Campi: exchange, mercato, moneta, timeframe da M1 a D1, processi (3 sul PC, 2 su Colab). Il resto è la config standard di §6; il seme non è un campo.
*Cosa fa:* aggiorna i dati dall'exchange (09/11: `engine/aggiorna_dati.aggiorna_per_lab`, candele e, sui perpetual, funding; nessun interruttore; senza rete o senza ccxt un avviso e i CSV fino all'ultimo salvataggio), poi scrive le regole della ricerca e le salva: per questa ricerca non si possono più cambiare. *Come leggere:* «dati aggiornati fino a <data>» oppure «exchange non raggiungibile: uso i dati fino a <data>»; le date dei tre pezzi, dall'inizio fisso all'ultima mezzanotte UTC chiusa (P1; la cassaforte «chiusa»), teorie e prove previste, una stima grezza del tempo (per esempio «1.176 teorie, 96.840 prove, circa 15 minuti»); i blocchi tolti su quel timeframe, ognuno con il motivo (limite logico, approssimazione esclusa per scelta, escluso solo dall'elenco). *Poi:* passa alla 2. **Cambiare le regole dopo vuol dire una ricerca nuova, e le prove si sommano.**
Si ferma solo se mancano i dati (il CSV non c'è e il download non riesce, o i dati non coprono i tre pezzi) o se non resta un trigger o un'uscita. Rieseguita nello stesso giorno UTC dà la stessa ricerca, anche con barre nuove; dal giorno dopo i confini cambiano, quindi è una ricerca nuova (09/11).

**2 · La ricerca** (`ricerca(conf)`).
*Cosa fa:* prova le strategie; se si interrompe, riparte da dove era. *Come leggere:* la riga dice a che punto è, per esempio «passo 1: teoria 590 di 1.176 · 47.000 prove · mancano al massimo circa 8 minuti». Alla fine prove, durata, valori degeneri tolti e gli stessi blocchi tolti della 1 (anche in `riepilogo.json`). *Poi:* se si interrompe, rilancia la stessa cella. Quando finisce, alla 3.

**3 · L'imbuto** (`imbuto(r)`).
*Cosa fa:* mostra quante strategie restano a ogni passo, la figura principale. *Come leggere:* per esempio «teorie 1.176 → passo 1: 900 → zoom: 150 → altopiano: 40 → selezione: 6 → scelte: 4 → cassaforte: da aprire». Un imbuto che resta vuoto non è un errore: è una risposta. I motivi di scarto in una sezione chiusa. *Poi:* guarda le strategie alla 4.

**4 · Le strategie rimaste** (`strategie_rimaste(r)`).
*Cosa fa:* una riga per strategia, numerata, prima le «scelte», con le regole in parole e i numeri di ricerca e selezione. *Come leggere:* EV 8 bp vuol dire 0,08% a trade, già al netto dei costi. Decide il t di selezione contro 1,96: t 2,4 passa. Accanto, da leggere, le prove sull'asset e la soglia corrispondente (per esempio 97.000 e 5,02): è il t che servirebbe se ogni prova fatta contasse come un tentativo; è solo da leggere, non decide. *Poi:* decidi quali far entrare in cassaforte; anche nessuna.

**5 · La cassaforte** (`cassaforte(r, strategie)`). Campo: i numeri della 4 («1, 3») oppure «tutte le scelte» (dal 10/11 niente frase di conferma).
*Cosa fa:* scrive nel registro le strategie scelte, poi le prova sull'ultimo pezzo di dati. *Come leggere:* selezione e cassaforte affiancate; per esempio EV 8 bp in selezione e 2 bp in cassaforte vuol dire un quarto del guadagno medio. Decide il t contro 1,96. Da leggere: quante strategie sono entrate in questo tratto (per esempio 6). *Poi:* passa alla 6. Puoi rilanciare la cella quante volte vuoi: ogni lancio con dei numeri è un ingresso nuovo, annotato nel registro.
Vuoto = nessun ingresso: la cella mostra l'esito delle strategie già entrate, se ce ne sono. Rieseguita con dei numeri: quelle strategie entrano di nuovo, anche se erano già entrate (10/11).

**6 · MM, stress test e verifica dei trade** (`mm_e_stress(r, numero, capitale, drawdown_max_pct, anni, modello, leva, trade_da_vedere)`). Campi: il numero della 4 (solo fra le entrate) e quelli delle schermate 7 e 9 del Lab; «trade da vedere», vuoto per default.
*Nota per L5b (Mattia, 08/11):* i riquadri del Lab non devono rimandare a schermate che nella fabbrica non esistono (per esempio «poi vai alla schermata 9»), e la lente mostra il nome del blocco (per esempio «Donchian 12 ore»), non `FAB_SES_…`; senza cambiare il Lab.
*Come è scritto in L5b (09/11):* durante la cella 6 gli aiutanti di presentazione del Lab (`vetrina._riquadro`, `_nota`, `_avviso`, `_spiegazione`, `_titolo`, `_mostra`, `_dettaglio`) sono sostituiti per il tempo della cella da versioni che riscrivono il testo prima di passarlo all'originale (`vetrina_fabbrica._testi_fabbrica`, regole in `RIMANDI`); all'uscita, anche dopo un errore, tornano gli stessi oggetti di prima (collaudo n. 22 di `test_vetrina_fabbrica.py`). La lente e le tabelle mostrano il nome breve del blocco (`schede.nome_breve`, per esempio «Donchian 12 ore»).
*Cosa fa:* dice quanto rischiare a ogni trade e quanto può andare male, e controlla ogni trade contro le regole. *Come leggere:* per esempio «rischio 0,5% a trade: nel 95% delle storie simulate il calo resta sotto il 20%»; ogni regola della verifica deve dire OK. Con un numero in «trade da vedere» quel trade sul grafico. *Poi:* vai alla 7.

**7 · Le schede** (`schede(r)`).
*Cosa fa:* scrive un file `.md` e uno `.json` per ogni strategia entrata in cassaforte. *Come leggere:* il `.md` si legge (regole, cammino, prove, verifica, MM, blocchi tolti), il `.json` serve a rifare la strategia. *Poi:* la scheda descrive cosa è successo sui dati; la decisione è tua.

*Il notebook in L5b (09/11):* `Fabbrica_Strategie_Crypto.ipynb`, costruito da queste celle; nel glossario in più asset, zoom, in-sample / out-of-sample. L'Avvio è quello del Lab (Colab con Drive, oppure il PC con `cartella_dati_avvio`); installa TA-Lib, backtesting e numba solo se mancano o hanno un'altra versione. Collaudo: `test_notebook_fabbrica.py` controlla il file (testi di al massimo 6 righe con un esempio numerico, una chiamata per cella, glossario, avviso della 5) ed esegue il notebook intero con nbclient, due volte, su dati sintetici con una config ridotta, impostate su una copia; la seconda volta non aggiunge prove né ingressi. `python test_notebook_fabbrica.py --copia [cartella]` prepara i dati sintetici e la copia di collaudo da aprire in VS Code.

---

## §8 · Decisioni di Mattia (05/11)

**Regola di progetto (Mattia, 10/11): la pipeline deve essere IL PIÙ SEMPLICE POSSIBILE, mantenendo il livello di qualità dei risultati più alto possibile. Niente blocchi, conferme o meccanismi non richiesti: si propongono a Mattia e si decidono insieme.**

- Parametri ottimizzati solo in `engine/fabbrica/`, stop e target compresi.
- Condizioni di qualità e soglie dell'altopiano come scritti, fissati prima del primo lancio.
- Lista dei blocchi di P-L2 approvata. Superata con C2 (14/11): vedi Catalogo intero e due turni; i 14 trigger e filtri di P-L2 restano quelli che in una famiglia misurata hanno la precedenza.
- Budget: 100.000 prove. Superato con C2 (14/11): il tetto è il massimo arrotondato in su ai 10.000 (D6).
- Lati separati.
- Nomi dei file invariati; si cita sempre `81_FABBRICA`.
- Confini (06/11): finestra scorrevole di durata fissa, spostamento ≥ durata della cassaforte, un conto delle strategie entrate per ogni tratto (P1). Superata il 09/11: vedi Dati e confini a ogni avvio.
- Cassaforte (06/11): una strategia entra una volta per tratto di cassaforte; nello stesso tratto non rientra mai; in un tratto nuovo (finestra scorsa) può entrare (P8). Superata il 09/11: vedi Cassaforte sovrapposta.
- Zoom (06/11): al passo di 1 barra, 1 per le soglie intere, 0,1 per la soglia di ATR relativo; minimo e massimo sono quelli della griglia (P-L2, P5).
- Timeframe (06/11): da M1 a D1, parametri arrotondati alla barra più vicina, minimo 1 barra, valori doppi tolti; vale anche per la finestra delle soglie (P-L2).
- Etichette (06/11): E5 è «rottura dopo inside bar», X3 è «MACD sotto la signal (stato)»; le liste non cambiano (P-L2).
- Famiglie (06/11): ADX e ATR relativo nella stessa famiglia, decisa dalla misura; le teorie sono 1.176 (P3). Il numero di teorie è superato con C2 (14/11): dipende dai blocchi tenuti sul pezzo di ricerca (§11.4).
- Minimo di barre (07/11): almeno 5 barre per periodo di RSI, periodo di ADX e ATR lungo; ATR breve con minimo 1. Su M15 le griglie non cambiano; dove un valore sale a 5, i doppi si tolgono (P-L2, P5).
- F20 su D1 (07/11): ferma la config, come i trigger (P-L2). Superata l'08/11: vedi Timeframe nella cella 1.
- Valori degeneri (07/11): all'avvio di ogni ricerca le combinazioni della griglia di ogni blocco con parametri passano da `verifica_degenerazione` sul solo pezzo di ricerca (solo segnali, non è una prova); le degeneri escono dalla griglia, lo spazio dello zoom segue la griglia rimasta, un blocco senza valori esce dalla config; l'elenco va nel registro e su ogni scheda (P3, P-L2).
- Combinazioni nuove (07/11): ogni combinazione nuova proposta dallo zoom o dall'altopiano passa da `verifica_degenerazione` (solo segnali, sul pezzo di ricerca) prima di essere valutata: se è degenere si scarta, si annota e non conta come prova (P5).
- Divisione di L3 (07/11): L3a dati, config, generatore con le combinazioni degeneri, valutatore; poi L3b passi 1–2, altopiano, registro, tempo vero (§9).
- Scelte di L3 (07/11): le uscite non passano dal controllo di degenerazione; i valori degeneri si tolgono per lato; famiglie per misura o per dichiarazione, il registro dice quante teorie e perché (P3); il genetico massimizza il t di ogni strategia calcolabile e la condizione di qualità decide solo alla fine; un punto degenere o già visto non consuma una prova (P4); intervallo e passo di ogni giro dello zoom come in P5.
- Zoom (07/11, via a L3b): le 5 da cui riparte un giro si scelgono per t fra tutte le strategie calcolabili; la condizione di qualità decide solo alla fine, si tiene la migliore fra quelle che passano e, se nessuna passa, la teoria esce (P5).
- Dati (07/11): letti con `exchange.leggi_csv` e gli stessi controlli di `vetrina.carica_storico`, che accetta solo da M5 a H4; la cassaforte si rilegge dal disco solo con il permesso (P1).
- Impronta della config (08/11): `processi` esce dall'impronta, perché non cambia i risultati; stessa ricerca con 1 o 3 processi (§6).
- Divisione di L4 (08/11): L4a selezione e conto delle prove (P6, P7); L4b cassaforte e Sessione (P8, P9) (§9).
- Verifica dei trade nella fabbrica (08/11, P9): strada 1, le funzioni del Lab con trigger e filtri della strategia registrati con nomi temporanei; la finestra di 500 barre della voce «stop non ancora calcolabile» diventa un parametro della funzione del Lab, con 500 come predefinito; la fabbrica passa le sue 125 ore in barre.
- L5 (08/11): diviso in L5a (schede, funzioni delle celle, collaudi) e L5b (il notebook, il collaudo del notebook intero, `CLAUDE.md` e `docs/00`). Schede solo per le strategie entrate in cassaforte; la 5 rieseguita mostra l'esito, i numeri nuovi entrano come ingresso nuovo (dal 10/11 entrano anche quelli già entrati); il nome della macchina nell'Avvio, come nel Lab; l'Avvio non scarica dati e mostra le barre dopo l'ultima cassaforte usata (superato il 09/11: i dati si aggiornano alla cella 1, le «barre dopo» non ci sono più); la verifica dei trade gira sempre nella 6 (`docs/81` §3 passo 9), la lente è facoltativa; frase finale della scheda «La scheda descrive cosa è successo sui dati; la decisione è tua.»; testi delle celle nel formato di `docs/81` §5, rivisti in L5b (§7).
- Timeframe nella cella 1 (08/11, dopo la diagnosi di E36, E47, E49, E51): da M1 a D1. La cella mostra i blocchi tolti con il motivo e prosegue; si ferma solo se mancano i dati o se non resta un trigger o un'uscita. Gli elenchi del catalogo non cambiano: i limiti logici restano (E36 da H1 in su, E47 da H1 in su, E49 su H4 e D1, E51 su D1, F20 su D1); E47 su M30 ed E51 su H4 restano esclusi, perché sarebbero approssimazioni, cioè varianti della regola; E47, E49 ed E51 su M1 sono esclusi solo dall'elenco (lavoro futuro, §9). L'elenco va anche nel riepilogo della ricerca e nelle schede (`blocchi.MOTIVI_ESCLUSIONE`).
- Dati e confini a ogni avvio (09/11): la cella 1, dopo symbol, timeframe e mercato, aggiorna i CSV con `aggiorna_dati.aggiorna_per_lab` (candele e, sui perpetual, funding), senza interruttore; se l'exchange non risponde o ccxt manca, un avviso e i CSV fino all'ultimo salvataggio; si ferma solo se il CSV non c'è e il download non riesce; se la cartella dei dati non c'è, la crea. Il Lab non cambia. Confini standard: inizio fisso 02/01/2020 00:00 UTC, fine = l'ultima mezzanotte UTC chiusa del CSV (correzione del 09/11 sulla PR #109, prima era la chiusura dell'ultima barra: nella stessa giornata la cella 1 dà la stessa ricerca e la 2 la riprende; su D1 non cambia nulla), tre pezzi nelle proporzioni 30624 : 17177,75 : 11779,5 ore, confini all'inizio di una barra; le ore risultanti nella config; una config scritta a mano resta com'è. La cella mostra «dati aggiornati fino a <data>» oppure «exchange non raggiungibile: uso i dati fino a <data>» e le date dei tre pezzi (P1, §7).
- Cassaforte sovrapposta (09/11): tolta la regola «cassaforte nuova solo su barre mai usate». Una strategia nuova entra sempre; una strategia già entrata (stesso `id_strategia`) non entra in una cassaforte che si sovrappone a una in cui è già entrata, stesso symbol e timeframe: si ferma con il motivo. Il conto delle prove non cambia (P8). Superata il 10/11: vedi Cassaforte senza limiti di ingresso.
- Cassaforte senza limiti di ingresso (10/11): tolto il blocco «una strategia già entrata non rientra» (stesso tratto e tratti sovrapposti): ogni strategia della 4 può entrare in cassaforte quante volte si vuole. Tolti dalla cella 5 la frase di conferma e l'avviso «una volta sola»: il campo resta solo per i numeri. Resta tutto il sigillo (la cassaforte non si legge prima della cella 5, test del veleno invariato) e il registro degli ingressi, solo come annotazione da leggere. Il conto delle prove non cambia (P8, §7).
- Registro senza catena di impronte (10/11, scelta B): `registro_<macchina>.jsonl` resta un file di annotazioni, solo in aggiunta, che non ferma più nulla se una riga è cambiata o tolta; i registri già scritti con l'impronta si leggono come gli altri. Non cambiano il file e il conto delle prove, il sigillo della cassaforte e il test del veleno (P7, P8, §6).
- Selezione (08/11, scelte di L4a): famiglie misurate sui segnali finali di ricerca + selezione, lato per lato; P(EV<0) con il bootstrap di `p_ev_negativo` (10.000 ricampionamenti, seme 0) sui bp di selezione; il pezzo passato alla selezione finisce all'ultima barra della selezione, senza barre della cassaforte (P6).
- Catalogo intero e due turni (11/11, dopo la diagnosi delle famiglie; rivista la sera dell'11/11 sulla PR #112): blocchi = tutto il catalogo dei trigger, i filtri di `filter_conditions.py` e di `vwap_regime_filter_conditions.py` (VWAP_GAP_WIDENING neutro e la coppia VWAP_SESSION_CLOSE in un blocco solo, come TREND_CONTEXT), più RSI, Donchian, ADX e ATR relativo; E21, E39 ed E45 inclusi; F36 (Fear & Greed) escluso per ora; uscite le 3 di oggi (X0, X3, X1). I trigger del catalogo sono 43 long e 42 short (E19 solo long). Un blocco per famiglia, in automatico all'avvio di ogni ricerca sul pezzo di ricerca, solo sui segnali (`famiglie.py`, stessa soglia, trigger e filtri lato per lato): si tiene il blocco fra i 14 di oggi se c'è, altrimenti quello che scatta più spesso (D2: per i filtri, vero sul maggior numero di barre); l'elenco dei tenuti e dei tolti, con il motivo, va nel riepilogo della cella 1 e sulla scheda. D1 = B: per scegliere i tenuti contano solo le famiglie misurate; ADX e ATR relativo restano tutti e due, e la loro famiglia dichiarata vale solo nel generatore (mai nella stessa teoria, anche al turno 2). Se due dei 14 finiscono nella stessa famiglia misurata, resta quello che scatta più spesso; a parità, il nome più piccolo (Mattia, 12/11, scelta A). Ricerca in due turni (la parola «giro» resta solo dell'ottimizzatore e dello zoom), tutta sul pezzo di ricerca: turno 1 tutte le teorie T+U e T+F+U; turno 2 alle 150 teorie T+F con il t più alto (D3: come la scelta del passo 2) si aggiunge un secondo filtro, tutti quelli compatibili; poi le teorie dei due turni insieme e le 150 migliori allo zoom come oggi; ogni prova dei due turni entra nel conto (fase `passo_1_turno_2`, file `turno_2.jsonl`, chiave `teorie_turno_2`). D4: la tabella da approvare elenca solo i blocchi che restano fuori su qualche timeframe da M1 a D1, con il motivo. D5 = B: solo la config versione 2, una strada sola; le ricerche vecchie restano su disco e nel conto, e le celle 4–7 su una di esse si fermano come «ricerca non trovata» con la riga che dice di rilanciare la cella 2. D6: il tetto del budget è il massimo nuovo arrotondato in su ai 10.000. La stima del tempo della cella 1 usa la velocità vera delle ricerche del 9 e del 10/11 (146–167 prove al secondo con 3 processi), in C2. D4 (12/11 sera, §11.12): le coppie (blocco, timeframe) escluse sono nella tabella di §11.12, con il motivo; in più E41 su D1 (limite logico), E31 su H1, E22 e OVERNIGHT_RETURN su H4 (approssimazioni escluse per scelta); F20_SESSION_ASIA, F20_SESSION_EUROPE, F20_SESSION_US e F22 restano su H4 (scelta B); nessuna esclusione per le finestre in barre lunghe (ci pensa il controllo dei degeneri), VWAP tenuti su H4, E40 ed E41 tenuti su M1. Un blocco del catalogo che sul pezzo di ricerca risulta «STATO» esce da quel lato con il motivo «vero su due barre di fila: non è un evento su questi dati» e la ricerca prosegue, come un degenere (scelta A); il catalogo non cambia; per i blocchi con parametri della fabbrica «STATO» resta un errore che ferma la ricerca. Il ricontrollo degli eventi su H4 e D1 non aggiunge righe. Proposta in §11. Codice: C1 (PR #113) e C2 (ramo `fabbrica-C2-turni`, §11.9); con C2 questa voce prende il posto di «Lista dei blocchi di P-L2 approvata», di «Budget: 100.000 prove» e del numero di teorie (1.176) di «Famiglie (06/11)».
- Valori standard (15/11, proposta in §12, D1–D6 come i consigli di §12.9): RSI_RIENTRO, DONCHIAN, ADX e ATR_RELATIVO non si ottimizzano più. Un valore solo per parametro, in **barre**, lo stesso su ogni timeframe da M1 a D1 (D5 = A): RSI 14 barre e soglia 30 (lo short 70), Donchian 20 barre, ADX 14 barre e soglia 25, ATR relativo breve 14, lungo 100, soglia 1,0 (D1). Nel passo 1 (tutti e due i turni) e nello zoom restano fermi: ogni teoria prova solo le uscite (32 punti da M1 a H1, 16 su H4, 8 su D1, sempre griglia completa); lo zoom muove solo durata, stop e target. Nell'altopiano si muovono di ±15%, uno alla volta: i periodi con la regola di oggi (alla barra più vicina, spostamento minimo 1 barra: 14 → 12 e 16, 20 → 17 e 23, 100 → 85 e 115); le soglie al passo della soglia (1, o 0,1 per ATR relativo), a metà lontano dal valore (D2 = B: RSI 30 → 25 e 35, ADX 25 → 21 e 29, ATR 1,0 → 0,8 e 1,2); le uscite come oggi. Tetto di 40 prove per teoria e formula di `budget_massimo` invariati (D3 = A). Config `VERSIONE = 3`, una strada sola (D4 = A): le ricerche della versione 2 restano su disco e nel conto, e le celle 4–7 su una di esse si fermano con «rilancia la cella 2». Una config scritta a mano può ancora dare i periodi dei quattro blocchi in ore (convertiti come P-L2) o in barre. La stima della cella 1 dalle due ricerche vere fatte dopo il cambio (D6). La lentezza dello zoom delle uscite su M5 e M1 (§12.10) è un lavoro a parte, dopo. Con questa voce, per i quattro blocchi, le griglie in ore di P-L2 e «Zoom (06/11)» sui loro parametri valgono solo per le config scritte a mano; i vicini delle loro soglie sono a ±15% anche lì (P5).

---

## §9 · I lavori e i tempi

Un ramo e una PR per ciascuno, in quest'ordine. Il via è di Mattia, lavoro per lavoro. Sessioni di lavoro stimate, non misurate; la suite completa gira in ognuna.

| lavoro | contenuto | dipende da | sessioni | cosa vedrà Mattia |
|---|---|---|---|---|
| **L1** | ottimizzatore, funzioni di prova, suite | — | 1 | l'ultima riga della suite |
| **L2** | blocchi, cache, indicatori nuovi; controllo dei doppioni | — | 1–2 | tabella dei doppioni (solo segnali) |
| **L3** | dati, config, generatore, valutatore, passi 1–2 con l'altopiano, registro; **primo tempo vero** | L1, L2 | 2–3 | tempo misurato su dati sintetici |
| **L4a** | selezione, famiglie, conto delle prove, vantaggio piantato fino alla selezione | L3 | 1 | il vantaggio piantato oltre la selezione |
| **L4b** | cassaforte, registro (a catena fino al 10/11), test del veleno, adattatore della Sessione | L4a | 1–2 | il collaudo del veleno |
| **L5a** | schede, funzioni delle celle (`vetrina_fabbrica.py`), blocchi tolti per timeframe, collaudi | L4 | 1 | le due suite e una scheda su dati sintetici |
| **L5b** | il notebook, il suo collaudo intero, allineamento di `docs/00` e `CLAUDE.md` (fatto il 09/11, solo dati sintetici) | L5a | 1 | il notebook su dati veri, se e quando dici tu |

**Fino a L5 tutti i collaudi girano su dati sintetici.** Nessun lancio sui dati veri senza il tuo via: il primo lancio vero conta le prove della fabbrica e non si torna indietro.

**Dopo, incarico a parte:** price action come blocchi (BOS, CHoCH, FVG, massimo e minimo del giorno prima, order block).
**Possibile lavoro futuro, separato (08/11):** aprire M1 per E47, E49 ed E51 (oggi esclusi solo dall'elenco dei timeframe del catalogo: la regola in minuti sarebbe la stessa).

---

## §10 · Cosa ho letto

**Dall'elenco dell'incarico:** `CLAUDE.md`, `docs/00`, l'incarico nella versione del 05/11, firme e docstring dei moduli elencati, le funzioni delle schermate 6–9 (firma e docstring; per `verifica_trade` e `lente` solo i campi della Sessione), `docs/02` (giudizio e unità), `docs/74`.

**Fuori elenco, perché servivano e solo per questo:**
- corpo di `MotoreVeloce.run` e docstring di `soglie_adattive`, per misurare la velocità;
- corpo di `giudizio.soglia_rumore`, per i valori della soglia (k = 1: 1,96);
- `mercato_nullo.barre_utili`, per la quarantena;
- nomi nei dizionari del catalogo, per la lista di P-L2 (solo i nomi);
- `studio/confine.json` e, dei giornali, **solo** tipo di voce e date;
- primo e ultimo rigo e numero di righe dei CSV M15;
- in `engine/vetrina.py` una ricerca per nome delle scritture nel diario e nel conto, per controllare che le funzioni riusate non le facciano; la conferma vera è il collaudo di separazione in P7.

**Non letti:** `engine/studio.py` salvo il nome della cartella, il libro, `GUIDA_AVVIO_FABBRICA.md` e `REVISORE_FABBRICA.md`. I risultati nei giornali non sono stati letti.
- Inizio dei dati e velocità della stima (14/11, revisione della PR #114). Inizio, scelta B: ogni symbol parte dalla prima mezzanotte UTC che ha già i dati, se viene dopo il 02/01/2020; altrimenti resta il 02/01/2020 (BTC ed ETH non cambiano: stessi pezzi, stessa config, stessa impronta). Le proporzioni dei tre pezzi (circa 51% / 29% / 20%) si calcolano dal nuovo inizio (`config.inizio_dati`, `confini_standard(timeframe, ultima_barra, prima_barra)`). La cella 1 scrive l'inizio usato e, se non è il 02/01/2020, il perché in una riga (per esempio «BINANCE_PERP_XRPUSDT: dati dal 06/01/2020 08:15 UTC, la ricerca parte dal 07/01/2020»). Nessuna fermata nuova: resta solo quella se mancano i dati. Stima del tempo della cella 1: la velocità di riferimento è quella delle due ricerche vere del 14/11 con 3 processi, BTC perp M15 (405 prove al secondo) ed ETH perp H1 (1.339), in proporzione alle barre (`vetrina_fabbrica.RICERCHE_VERE`); cambia solo il numero, nessun meccanismo nuovo. Su BTC perp M15, 370.200 prove fanno circa 15–18 minuti.

---

## §11 · Catalogo intero e ricerca in due turni (proposta dell'11/11)

**Stato:** proposta approvata; C1 unito (PR #113), C2 scritto (§11.9). Rivista con Mattia la sera dell'11/11 (PR #112); decisioni in §8
(«Catalogo intero e due turni»). Il codice parte con il via, lavoro per lavoro (§11.9).

**Parole.** Le due ricerche del passo 1 si chiamano **turno 1** e **turno 2**, ovunque: testo, celle, config, file, scheda.
«Giro» resta solo dell'ottimizzatore e dello zoom (§2).

**Indice:** §11.1 In breve · §11.2 I blocchi · §11.3 Un blocco per famiglia · §11.4 I due turni · §11.5 Budget e tempo ·
§11.6 Cosa cambia, file per file · §11.7 I collaudi · §11.8 Come si vede nel notebook · §11.9 I lavori · §11.10 Le
decisioni sulle domande · §11.11 Visto a parte · §11.12 D4: i blocchi esclusi per timeframe

I numeri su BINANCE_PERP_BTCUSDT M15 vengono dalla misura dell'11/11 sera: pezzo di ricerca della config standard (dal
02/01/2020 al 12/07/2023, 123.254 barre), **solo segnali**, nessuna prova, nessun conto. Sono un esempio di cosa fa la
regola, non un esito: all'avvio di ogni ricerca la misura si rifà sul suo pezzo di ricerca.

### §11.1 · In breve

- **Blocchi:** tutto il catalogo dei trigger; i filtri dei due file del catalogo, `filter_conditions.py` e
  `vwap_regime_filter_conditions.py`, come li carica il Lab; più RSI, Donchian, ADX e ATR relativo. E21, E39 ed E45 inclusi;
  F36 escluso. Uscite: X0, X3, X1, come oggi.
- **Un blocco per famiglia,** all'avvio di ogni ricerca, sul pezzo di ricerca: prima i valori degeneri (come oggi), poi le
  famiglie **misurate** con `famiglie.py` (soglia 60%), trigger e filtri lato per lato. In ogni famiglia resta un blocco:
  quello fra i 14 di oggi se c'è, altrimenti quello che scatta più spesso. ADX e ATR relativo restano tutti e due: la loro
  famiglia dichiarata vale solo nel generatore, mai nella stessa teoria.
- **Due turni al passo 1:** turno 1 tutte le teorie T+U e T+F+U; turno 2 le 150 teorie T+F con il t più alto, ognuna con un
  secondo filtro (tutti quelli compatibili). Poi le teorie dei due turni insieme: le 150 migliori vanno allo zoom, come oggi.
  Ogni prova dei due turni entra nel conto.
- **Su BTC perp M15:** 36 trigger e 21 filtri tenuti sul long, 36 e 22 sullo short → **4.860 teorie al turno 1**, al
  massimo **3.150 al turno 2**; budget massimo **370.200 prove**, tetto **380.000**; tempo stimato **33–41 minuti**, fino a
  circa **61** nel caso pesante (§11.5).

### §11.2 · I blocchi

| tipo | oggi | con la proposta |
|---|---|---|
| trigger | 7: E5, E36, E47, E49, E51, RSI, Donchian | **45**: i 43 del catalogo più RSI e Donchian. Sono 45 blocchi sul long e 44 sullo short, perché E19 c'è solo long |
| filtri | 7: F2_MID, F3, TREND_CONTEXT, F25_CHOP_TREND, F20_OVERLAP, ADX, ATR relativo | **30**: 20 neutri, 8 coppie long/short, ADX e ATR relativo |
| uscite | X0, X3, X1 | le stesse |

**I trigger del catalogo** (registro di main; nella fabbrica il blocco ha il nome corto, per esempio «E12»). Sono **43
long e 42 short**, cioè le 85 entry del catalogo di `docs/00`; lo short ha gli stessi numeri tranne E19.
- E1 RSI_CROSS_OVERSOLD (short: RSI_CROSS_OVERBOUGHT) · E2 ZLEMA_CROSS · E3 INTRABAR_WEAKNESS_FADE (short: STRENGTH_FADE) ·
  E4 EMA_CROSS · E5 QUICK_PULLBACK · E6 BACK_IN_STYLE · E7 BIG_TAIL_BARS · E8 CLOSING_PATTERN_ONLY · E9
  CLOSING_PATTERN_ONLY_II
- E10 HAMMER (short: HANGING_MAN) · E11 INVERTED_HAMMER (short: SHOOTING_STAR) · E12 ENGULFING · E13 HARAMI · E16
  MORNING_STAR (short: EVENING_STAR) · E19 THREE_WHITE_SOLDIERS (solo long) · E21 BELT_HOLD
- E22 ASIAN_RANGE_BREAKOUT · E23 PREV_DAY_HIGH_BREAKOUT (short: LOW_BREAKDOWN) · E24 CYCLE_TURN · E25 ATC_PVO_SETUP · E26
  SUPERTREND_IIX_SETUP · E27 VSA_BULLISH (short: BEARISH) · E28 VFI_CROSS · E29 SQUEEZE_RELEASE · E30 WAVETREND_CROSS
- E31 TRIPLE_SCREEN · E32 ALGOX_CAREFUL · E33 ALGOX_NOVOL_CAREFUL · E34 VSA_TREND_GO · E35 VSA_STOP_REVERSE · E36
  INTRADAY_MOMENTUM · E37 INTRADAY_MOMENTUM_COMBO · E38 HOUR_MOMENTUM · E39 HOUR_REVERSAL · E40 JUMP_MOMENTUM · E41
  DAILY_QUINTILE
- E45 RENDIMENTO_4H_ENTRA_Q1 (short: Q5) · E46 CANALE_24H_IMPULSO · E47 COMPRESSIONE_ROTTURA · E48 MASSIMI_UGUALI_ROTTURA
  (short: MINIMI_UGUALI) · E49 SWEEP_RECLAIM_MINIMO (short: MASSIMO) · E51 MOVIMENTO_VOLUME_CALO · E52 AREA_RUMORE

**I filtri.**
- **20 neutri:** F1_ADX_ABOVE, F2_MID_VOLATILITY, F2_HIGH_VOLATILITY, F3_VOLUME_ABOVE_AVG, F14_LOW_DRIFT_REGIME,
  F15_SHORT_TERM_CONSISTENCY, F20_SESSION_ASIA, F20_SESSION_EUROPE, F20_SESSION_US, F20_SESSION_OVERLAP, F22_FAR_FROM_ROLLOVER,
  F23_CYCLE_STRENGTH, F25_CHOP_TREND, F25_CHOP_RANGE, F26_VARIANCE_RATIO_TREND, F29_RVOL_LOW, F32_KER_RANGE,
  F35_JDH_REGIME_TREND, F39_INSIDE_DAY, VWAP_GAP_WIDENING.
- **8 coppie con un verso, un blocco ciascuna** come TREND_CONTEXT oggi: il membro long sul lato long, quello short sullo
  short. Il nome del blocco è l'etichetta della coppia nel registro: MACD_SIGNAL (F4), TREND_CONTEXT (F8/F9),
  TREND_CONVICTION (F10/F11), OVERNIGHT_RETURN (F21), TWO_BARS (F24), VFI_SIGN (F28), ALGOX_STATE (F40), VWAP_SESSION_CLOSE
  (VWAP_PREVIOUS_SESSION_CLOSED_ABOVE / BELOW). SENTIMENT (F36) resta fuori.
- **Il caricamento:** la fabbrica registra anche `vwap_regime_filter_conditions.py` (`registra_filtri_vwap`), come
  `vetrina._registra_condizioni` del Lab; oggi registra solo `filter_conditions.py`.

**Regole comuni.**
- **I blocchi del catalogo restano senza parametri**, come oggi: la maschera è la condizione del catalogo, letta dal
  registro. I file del catalogo non cambiano, quindi Lab e Grid Search restano identici.
- **Un trigger con un lato solo** (E19, solo long) sta solo sul lato long.
- **Famiglia dichiarata:** solo ADX e ATR relativo ne condividono una, e vale solo nel generatore (§11.3). Ogni altro
  blocco ha un'etichetta sua; altrimenti due filtri con la stessa parola (per esempio «volatilità» per F2_MID e F2_HIGH)
  non potrebbero mai stare nella stessa teoria.
- **Timeframe:** la fabbrica va da M1 a D1, e ogni blocco del catalogo è ammesso solo dove scatta davvero, con il motivo
  quando resta fuori (`MOTIVI_ESCLUSIONE`, decisione dell'08/11). La diagnosi è il primo passo di C1 (§11.10, D4). Su M15
  scattano tutti: nessun degenere nella misura dell'11/11.
- **Regole in parole:** ogni blocco nuovo ha il suo testo, long e short (`TESTI_TRIGGER`, `TESTI_FILTRI` in `schede.py`),
  scritto leggendo il codice: 38 trigger e 23 filtri. Senza testo la scheda non si scrive (il collaudo
  `blocchi_senza_testo` lo controlla già).

### §11.3 · Un blocco per famiglia

**Quando:** all'avvio di ogni ricerca (`prepara`), sul solo pezzo di ricerca, prima di generare le teorie. Usa solo i
segnali: non è una prova e non entra nel conto.

**In che ordine:**
1. **Valori degeneri e STATO:**
   - i valori degeneri come oggi (P3): per lato, per ogni combinazione della griglia dei blocchi con parametri; un blocco del
     catalogo degenere su un lato esce da quel lato;
   - un blocco del catalogo che sul pezzo di ricerca risulta «STATO» (vero su due barre di fila) esce da quel lato con il
     motivo «vero su due barre di fila: non è un evento su questi dati», come un degenere, e la ricerca prosegue; il catalogo
     non cambia (Mattia, 12/11, scelta A). Per i blocchi con parametri della fabbrica resta com'è oggi: «STATO» è un errore
     del blocco e la ricerca si ferma.
2. **Famiglie misurate:** per lato, i trigger fra loro e i filtri fra loro, ai valori centrali, `famiglie.py` con soglia 60%
   e lift 1,3. **La dichiarazione non unisce le famiglie** (D1 = B): ADX sta con F1, ATR relativo con F2_HIGH, ognuna con il
   suo tenuto.
3. **In ogni famiglia di ogni lato resta un blocco:**
   - se la famiglia contiene uno dei 14 blocchi di oggi, resta quello;
   - se ne contiene due o più, resta quello che scatta più spesso, a parità il nome più piccolo (decisione del 12/11,
     scelta A);
   - altrimenti resta quello che scatta più spesso: per i trigger il numero di segnali, per i filtri le barre in cui sono veri
     (D2);
   - a parità, il nome più piccolo, così l'esito non cambia da un lancio all'altro.

«Scatta più spesso» si legge dal controllo dei degeneri, che conta già le barre vere di ogni blocco: non serve un calcolo
nuovo. Un blocco con parametri conta ai valori centrali, come nella misura delle famiglie.

**Lato per lato:** lo stesso blocco può restare su un lato e uscire sull'altro. Per esempio TWO_BARS esce sul long (sta con
VWAP_GAP_WIDENING) e resta sullo short (è solo); E3 sul long sta con E1, sullo short con E27.

**Il generatore** usa solo i blocchi tenuti. La famiglia dichiarata vale lì, come oggi: ADX e ATR relativo **mai nella stessa
teoria**, nemmeno al turno 2.

**Cosa resta scritto:** una tabella dei tenuti e dei tolti, una riga per blocco e lato: famiglia, blocco, tenuto o tolto,
motivo, quanto scatta (segnali o quota di barre), blocco più simile e quanto gli somiglia. Va nell'evento di avvio del
registro, in `riepilogo.json`, nella cella 1 e sulla scheda.

**Su BTC perp M15, lato long** (misura dell'11/11 sera, solo segnali): le famiglie con più di un blocco.

| famiglia | tenuto | tolti | motivo |
|---|---|---|---|
| Donchian (1.347 segnali), E21 (9.621), E46 (1.338), E23 (553) | Donchian | E21, E46, E23 | Donchian è uno dei 14 di oggi |
| E12 (11.241), E8 (5.305) | E12 | E8 | scatta più spesso |
| E3 (5.798), E1 (1.498) | E3 | E1 | scatta più spesso |
| E2 (3.748), E25 (778) | E2 | E25 | scatta più spesso |
| RSI (174), E30 (1.520) | RSI | E30 | uno dei 14 |
| E33 (1.047), E32 (727) | E33 | E32 | scatta più spesso |
| E36 (665), E37 (336) | E36 | E37 | uno dei 14 |
| TREND_CONTEXT (52% delle barre), ALGOX_STATE (54%), VFI_SIGN (50%), TREND_CONVICTION (36%) | TREND_CONTEXT | gli altri 3 | uno dei 14 |
| F20_OVERLAP (12%), F20 Europa (27%), F20 USA (27%) | F20_OVERLAP | gli altri 2 | uno dei 14 |
| ADX (32%), F1 (66%) | ADX | F1 | uno dei 14 |
| VWAP_GAP_WIDENING (51%), TWO_BARS (24%) | VWAP_GAP_WIDENING | TWO_BARS | scatta più spesso |
| ATR relativo (19%), F2_HIGH (25%) | ATR relativo | F2_HIGH | uno dei 14 |
| F3 (35%), F35 (32%) | F3 | F35 | uno dei 14 |

Gli altri 29 trigger e 15 filtri del lato long sono soli nella loro famiglia e restano tutti: **36 trigger e 21 filtri**.
Sullo short le famiglie sono le stesse, con tre differenze: E3 sta con E27, E1 ed E25 sono soli, TWO_BARS è solo:
**36 trigger e 22 filtri**. La tabella completa, con i due lati, è in `dati/prove/famiglie_catalogo_20261111_v2/`.

### §11.4 · I due turni

**Turno 1.** Per ogni lato, tutte le teorie T+U e T+F+U con i blocchi tenuti: trigger × (1 + filtri) × 3 uscite. Su BTC perp
M15: long 36 × 22 × 3 = 2.376, short 36 × 23 × 3 = 2.484, **4.860** in tutto (216 T+U e 4.644 T+F+U). Il passo 1 è quello di
oggi (P4): al massimo 40 prove per teoria, griglia completa o genetico; la condizione di qualità 1 decide solo alla fine; il
t della teoria è quello della sua migliore strategia che passa.

**Turno 2.**
- Fra le teorie T+F del turno 1 tenute (almeno una strategia passa la condizione 1), le **150 con il t più alto**: il t
  della migliore strategia che passa, i due lati insieme, a parità l'id più piccolo. È la stessa regola con cui oggi si
  scelgono le 150 del passo 2 (D3). Se le T+F tenute sono meno di 150, vanno tutte.
- A ognuna si aggiunge **un secondo filtro, tutti quelli compatibili:** i filtri tenuti dello stesso lato, tranne il suo; con
  ADX mai ATR relativo, e viceversa. Stesso trigger, stessa uscita. Su BTC perp M15 fanno da 19 a 21 filtri per teoria,
  quindi al massimo 150 × 21 = **3.150** teorie.
- Una teoria che nasce da due teorie del turno 1 (T+F1 e T+F2 entrambe fra le 150 danno T+F1+F2) si prova una volta sola. I
  filtri stanno nell'ordine della config, così l'id della teoria è uno.
- Il passo 1 del turno 2 è identico a quello del turno 1.

**Dopo i due turni.** Tutte le teorie tenute dei due turni insieme: le 150 con il t più alto vanno allo zoom e all'altopiano,
come oggi (P5). Selezione, cassaforte, MM e schede non cambiano.

**Il conto.** Ogni prova dei due turni è una riga nel file delle prove: fase `passo_1` per il turno 1, `passo_1_turno_2` per
il turno 2. La scelta delle 150 del turno 2 guarda i t del pezzo di ricerca: fa parte della ricerca, e ogni teoria del turno
1 è già nel conto.

**Ripresa.** Le teorie del turno 2 nascono solo dai risultati del turno 1, che sono su disco: alla ripresa si ricalcolano
uguali. Il turno 2 si scrive in un file suo (`turno_2.jsonl`), una teoria alla volta come il turno 1. Fermata a metà e
ripresa danno lo stesso risultato, bit per bit, e 1 processo dà lo stesso risultato di 3.

### §11.5 · Budget e tempo

**Budget massimo** (i massimi per teoria, come in §5, così il risultato non dipende dall'ordine):

| voce | conto | prove al massimo |
|---|---|---|
| turno 1 | 4.860 teorie × 40 | 194.400 |
| turno 2 | 150 × 21 filtri × 40 | 126.000 |
| zoom | 150 × 270 | 40.500 |
| altopiano | 150 × 60 | 9.000 |
| selezione e cassaforte | 150 + 150 | 300 |
| **totale** | | **370.200** |

**Tetto (D6):** il massimo arrotondato in su ai 10.000, quindi **380.000**. Il massimo si calcola prima di partire: turno 1
× 40, più `teorie_turno_2` × (filtri tenuti del lato più largo − 1) × 40, più zoom, altopiano, selezione e cassaforte come
oggi. Se supera il tetto, la cella 1 si ferma, come oggi.

**Prove attese**, sotto il massimo:
- **Turno 1:** circa **161.000**, in media 33,1 per teoria. Una teoria con soli blocchi del catalogo ha 32 punti (4 durate
  × 4 stop × 2 target) e li prova tutti; con RSI, Donchian, ADX o ATR relativo ne prova 40.
- **Turno 2:** da circa **101.000 a 126.000**, secondo quante delle 150 hanno blocchi con parametri (3.150 teorie da 32 a 40
  prove).
- **Zoom, altopiano e selezione:** circa **39.000** (oggi circa 260 per teoria).
- **Totale:** da circa **301.000 a 326.000**.

**Velocità.**
- **Quella vera** delle due ricerche del 9 e del 10/11 sul PC (3 processi): **146–167 prove al secondo** (circa 78.000 prove
  in 8–9 minuti, preparazione compresa).
- **Trigger che scattano più spesso,** misurati su barre sintetiche (123.254 barre M15, nessun dato vero, nessuna prova; solo
  tempi, 1 processo). I 7 trigger di oggi costano 1,1–1,5 ms per strategia (circa 1,3 in media). I più frequenti del catalogo
  (E12, E24, E3, E13, E8, E21, da 4.000 a 8.000 segnali) costano 1,4–2,0 ms (circa 1,7). Il costo cresce poco con i segnali:
  il grosso è il passaggio sulle barre.
- **Il mix su BTC perp M15:** dei 36 trigger tenuti per lato, 6 hanno più di 4.000 segnali, gli altri sono come quelli di
  oggi. In media circa 1,1 volte il costo di oggi.

| caso | prove al secondo | prove | tempo |
|---|---|---|---|
| tipico (1,1 volte oggi) | 133–152 | 301.000–326.000 | **33–41 minuti** |
| budget pieno | 133 | 370.200 | circa **46 minuti** |
| pesante (tutti i trigger come E12, 1,45 volte oggi) | 101–115 | 301.000–370.200 | **44–61 minuti** |

Più la preparazione (degeneri e famiglie su 75 blocchi sul long e 74 sullo short), stimata in 1–2 minuti.

**Il conto da leggere** cresce con la ricerca: circa 315.000 prove danno una soglia da leggere di 5,24 (oggi 5,02 con
97.000); con le 155.661 prove già fatte su BTC perp M15 l'asset arriverebbe a circa 470.000, soglia 5,31. Il conto non decide
(P7).

### §11.6 · Cosa cambia, file per file

**Non si toccano:** il motore, i file del catalogo (`entry_long.py`, `entry_short.py`, `filter_conditions.py`,
`vwap_regime_filter_conditions.py`, uscite), `famiglie.py`, `collaudo_catalogo.py`, il Lab e la Grid Search. Quindi niente
prove d'identità: bastano le suite (`CLAUDE.md`).

| file | cosa cambia | additivo? |
|---|---|---|
| `engine/fabbrica/blocchi.py` | `TRIGGER_CATALOGO` e `FILTRI_CATALOGO` con tutto il catalogo (F36 escluso, i due VWAP dentro), con i timeframe di D4 e i loro motivi in `MOTIVI_ESCLUSIONE`; un trigger può avere un lato solo (E19); un'etichetta di famiglia diversa per ogni blocco nuovo; `_registra_catalogo` registra anche `registra_filtri_vwap` | sì, righe nuove; i 10 blocchi del catalogo di oggi restano come sono |
| `engine/fabbrica/generatore.py` | nuove: `un_blocco_per_famiglia(blocchi, misura, controllo, lati) -> (tenuti, tabella)`, `teorie_turno_1(...)`, `teorie_turno_2(scelte, ...)`; `misura_famiglie` dà le famiglie misurate per scegliere i tenuti e, a parte, la dichiarata per il generatore; `genera_teorie` lascia il posto ai due turni | no: il generatore cambia |
| `engine/fabbrica/config.py` | solo la versione 2 (D5): in `budget` la chiave nuova `teorie_turno_2` (150) e il tetto calcolato (D6); `BLOCCHI_STANDARD` con tutto il catalogo; `budget_massimo` con il turno 2 | no: le ricerche nuove hanno un'impronta nuova |
| `engine/fabbrica/ricerca.py` | una strada sola: `prepara` con un blocco per famiglia; `lancia` con il turno 2 dopo il turno 1, il file `turno_2.jsonl`, la fase `passo_1_turno_2`, le 150 dello zoom scelte dai due turni; tenuti e tolti nell'evento di avvio e nel riepilogo | no, `lancia` cambia |
| `engine/fabbrica/schede.py` | i testi dei blocchi nuovi; sulla scheda il turno da cui viene la teoria e la tabella dei tenuti e dei tolti | sì |
| `engine/vetrina_fabbrica.py` | cella 1: tenuti e tolti, teorie dei due turni, prove massime; la stima del tempo con la velocità vera delle ricerche del 9 e del 10/11 (146–167 prove al secondo con 3 processi) al posto di quella di L3b; cella 2: avanzamento per turno; cella 3: imbuto con i due turni; celle 4–7: una ricerca della versione 1 si ferma come «ricerca non trovata» (D5) | modifica delle celle 1–7 |
| `Fabbrica_Strategie_Crypto.ipynb` | glossario con «Turno»; i testi sopra le celle 1, 2 e 3, con gli esempi nuovi | testi |
| `docs/81_FABBRICA_STRATEGIE.md` | §2 glossario con «Turno»; §3 punto 4 (la scrematura in due turni); §7 L2 senza «lista corta» | testo |
| `test_fabbrica_blocchi.py`, `test_fabbrica_generatore.py`, `test_fabbrica_ricerca.py`, `test_fabbrica_schede.py`, `test_vetrina_fabbrica.py`, `test_notebook_fabbrica.py` | i collaudi di §11.7 | sì |
| `docs/00`, `docs/82` | a lavoro finito: lo stato, il «come è scritto», e in P-L2 E21, E39 ed E45 non più tenuti fuori | testo |

**Si riusa:** `misura_famiglie` e quindi `famiglie.famiglie`; `ControlloDegenerazione.esiti` per sapere quanto scatta ogni
blocco; il registro delle condizioni per le maschere del catalogo; il passo 1 di oggi (`_Lavoro.passo_1`) per i due turni,
senza cambiarlo; `_in_ordine_di_t` per scegliere le 150; zoom, altopiano, selezione, cassaforte, sessione e MM così come sono.

**Le ricerche vecchie (D5 = B).** Le ricerche della versione 1 (quelle del 9 e del 10/11) restano su disco e nel conto delle
prove. Se le celle 4–7 ne aprono una, si fermano con «ricerca non trovata» e una riga: «è una ricerca della versione 1:
rilancia la cella 2 per una ricerca nuova».

### §11.7 · I collaudi

- **Blocchi** (`test_fabbrica_blocchi.py`):
  - ogni trigger e filtro del catalogo, tranne F36, è un blocco, VWAP compresi;
  - la maschera di un blocco del catalogo è quella della condizione, sui due lati;
  - E19 non ha teorie short;
  - su ogni timeframe un blocco è ammesso solo dove scatta, e ogni blocco tolto ha il suo motivo;
  - solo ADX e ATR relativo hanno la stessa famiglia dichiarata;
  - `blocchi_senza_testo()` è vuoto.
- **Un blocco per famiglia** (`test_fabbrica_generatore.py`), con maschere fatte a mano dall'esito noto:
  - una famiglia con uno dei 14 tiene quello;
  - una famiglia senza i 14 tiene quello che scatta più spesso;
  - due dei 14 nella stessa famiglia misurata tengono quello che scatta più spesso;
  - ADX e ATR relativo molto simili ma in famiglie misurate diverse: restano tutti e due;
  - a parità di frequenza, il nome più piccolo;
  - lo stesso blocco tenuto su un lato e tolto sull'altro;
  - la tabella dei tenuti e dei tolti con il motivo giusto;
  - il registro delle condizioni identico prima e dopo.
- **STATO** (`test_fabbrica_generatore.py`): un trigger del catalogo vero su due barre di fila esce da quel lato con il
  motivo «vero su due barre di fila: non è un evento su questi dati» e la ricerca prosegue; un blocco con parametri della
  fabbrica in «STATO» ferma ancora la ricerca.
- **I due turni** (`test_fabbrica_generatore.py`):
  - turno 1 con il conto esatto, trigger × (1 + filtri) × uscite;
  - turno 2 da un elenco dato di teorie T+F: il conto esatto, mai ADX con ATR relativo, stesso lato, trigger e uscita, i
    doppi tolti, lo stesso ordine a ogni lancio;
  - sullo spot solo long.
- **La ricerca** (`test_fabbrica_ricerca.py`, dati sintetici):
  - una ricerca piccola in due turni: le prove del turno 2 nel conto con la fase `passo_1_turno_2`, le 150 dello zoom scelte
    dai due turni;
  - fermata a metà del turno 2 e ripresa = stesso risultato, bit per bit;
  - 1 processo = 3 processi; budget mai superato; il budget massimo con la formula nuova e il tetto arrotondato;
  - il vantaggio piantato e il test del veleno restano verdi.
- **Schede e celle** (`test_fabbrica_schede.py`, `test_vetrina_fabbrica.py`, `test_notebook_fabbrica.py`):
  - tenuti e tolti e il turno sulla scheda `.md` e `.json`, e in `riepilogo.json`;
  - la cella 1 li mostra, con la stima del tempo dalla velocità vera;
  - una ricerca della versione 1 aperta dalle celle 4–7 si ferma con «ricerca non trovata»;
  - il notebook intero gira due volte su dati sintetici.
- **Prima della PR:** la suite completa, `python suite_rapida.py --tutte`.

### §11.8 · Come si vede nel notebook

Numeri qui sotto: per le celle 1 e 2 gli esempi di BTC perp M15 di §11.3 e §11.5; quelli dell'imbuto sono inventati, solo
per il testo.

- **Glossario:** una riga nuova, «**Turno:** una delle due ricerche del passo 1. Il turno 1 prova le teorie con al massimo un
  filtro; il turno 2 aggiunge un secondo filtro alle 150 migliori».
- **1 · Configura:** dopo le date dei tre pezzi, una riga per lato, per esempio «long: 45 trigger → 36 tenuti, 30 filtri → 21
  tenuti (un blocco per famiglia)». Poi la tabella dei tolti, una riga per blocco: «E23 · tolto · stessa famiglia di Donchian
  (simile all'85%), che è uno dei 14 di oggi» oppure «E8 · tolto · stessa famiglia di E12, che scatta più spesso (11.241
  segnali contro 5.305)». La tabella completa, con i tenuti, in una sezione chiusa. Poi: «turno 1: 4.860 teorie; turno 2: al
  massimo 3.150; al massimo 370.200 prove, circa 33–41 minuti».
- **2 · La ricerca:** la riga di avanzamento dice il turno, per esempio «turno 1: teoria 2.000 di 4.860 · 66.000 prove»,
  poi «turno 2: teoria 300 di 3.150», poi «zoom: teoria 50 di 150».
- **3 · L'imbuto:** per esempio «turno 1: 4.860 teorie → 600 tenute · turno 2: 3.150 → 400 tenute · zoom: 150 → altopiano:
  90 → selezione → scelte».
- **4–7:** come oggi. Su una ricerca della versione 1: «ricerca non trovata: è una ricerca della versione 1, rilancia la cella
  2 per una ricerca nuova».
- **Scheda:** «Da dove viene» dice il turno (1 o 2); una sezione «Blocchi tenuti e tolti» con la stessa tabella della cella 1.

Il testo sopra le celle 1, 2 e 3 cambia solo negli esempi; formato e lunghezza restano quelli di `docs/81` §5.

### §11.9 · I lavori

Un ramo e una PR ciascuno, in quest'ordine; il via è di Mattia, lavoro per lavoro.

| lavoro | contenuto | sessioni | cosa vedrà Mattia |
|---|---|---|---|
| **C1** | prima la diagnosi dei timeframe (D4), una tabella da approvare; poi i blocchi del catalogo (VWAP compresi), i timeframe con i motivi, i testi delle regole, i collaudi | 1–2 | la tabella dei blocchi esclusi, poi l'ultima riga delle suite |
| **C2** | un blocco per famiglia, i due turni, config versione 2, budget e tetto, stima del tempo dalla velocità vera, celle 1–7, scheda, notebook e glossario, `docs/81`, collaudi; tempo misurato solo su dati sintetici | 1–2 | il notebook su dati sintetici; su dati veri solo con il tuo via |

**Stato (12/11): C1 scritto** (ramo `fabbrica-C1-catalogo`, PR #113), con il via di Mattia sulla tabella D4.
- `engine/fabbrica/blocchi.py`, righe aggiunte: `TRIGGER_CATALOGO` con i 43 trigger del catalogo (E19 solo long: la
  condizione short è `None`, `Blocco.lati` è `(1,)` e la maschera short si ferma con un errore), `FILTRI_CATALOGO` con 28
  filtri (20 neutri, 8 coppie; F36 escluso; i due VWAP dentro), i timeframe e i motivi della tabella di §11.12 in
  `MOTIVI_ESCLUSIONE` e `FILTRI_MAI_VERI`, un'etichetta di famiglia per ogni blocco nuovo; `_registra_catalogo` registra
  anche `registra_filtri_vwap`. I 10 blocchi del catalogo di prima non cambiano.
- `engine/fabbrica/schede.py`: i testi long e short dei 38 trigger e dei 23 filtri nuovi; `blocchi_senza_testo` controlla
  tutto il catalogo.
- `engine/fabbrica/config.py`, **non additivo, dichiarato:** `BLOCCHI_STANDARD` è scritto per intero, con gli stessi 17
  blocchi nello stesso ordine; prima si costruiva dai dizionari del catalogo e sarebbe cresciuto con loro. La config
  standard resta quella di main finché C2 non la cambia.
- Collaudi: `test_fabbrica_blocchi.py` n. 115–123 (§11.7 «Blocchi»; i collaudi di L2 restano sui 10 blocchi di P-L2);
  `test_fabbrica_schede.py` n. 1b; `test_fabbrica_ricerca.py` n. 41, una ricerca piccola con la config standard su dati
  sintetici identica a main, bit per bit (impronta, teorie, prove).
- Per C2: il generatore deve saltare il lato short di un blocco che non lo ha (`Blocco.lati`, oggi solo E19); con il
  generatore di oggi una config scritta a mano con E19 e lo short si ferma all'avvio con l'errore del blocco.

**Stato (14/11): C2 scritto** (ramo `fabbrica-C2-turni`), come in §11.3–§11.8 e §11.10–§11.12.
- `engine/fabbrica/generatore.py`, **non additivo, dichiarato:** `togli_degeneri` controlla anche i blocchi del catalogo
  (degenere su un lato: esce da quel lato; «STATO»: esce con il motivo `STATO_CATALOGO`, la ricerca prosegue; per i blocchi
  con parametri «STATO» resta un errore); `misura_famiglie(blocchi, cache, lati, rimaste)` dà solo le famiglie misurate,
  fra i blocchi rimasti dopo i degeneri (prima univa anche quella dichiarata); nuove `un_blocco_per_famiglia`,
  `teorie_turno_1`, `teorie_turno_2`, `filtri_compatibili`; `genera_teorie` è tolta; `resoconto_teorie` riceve i tenuti e
  dice, per lato, quanti trigger e filtri c'erano e quanti sono tenuti. La famiglia dichiarata (ADX e ATR relativo) vale
  solo in `filtri_compatibili`. E19 sta solo sul long (`Blocco.lati`).
- `engine/fabbrica/config.py`, **non additivo, dichiarato:** `VERSIONE = 2` (una config della versione 1 si ferma con un
  messaggio che dice di rilanciare la cella 2); `budget.teorie_turno_2` (150); `BLOCCHI_STANDARD` con tutto il catalogo,
  scritto per intero (45 trigger, 30 filtri, 3 uscite; la lista di prima resta come `BLOCCHI_P_L2`);
  `budget_massimo(n_teorie, config, teorie_tf, filtri_lato_max)` con il turno 2; nuove `tetto_budget` (D6) e
  `massimo_senza_dati` (il totale di `config_standard` quando non ha i dati: il massimo con tutti i blocchi, mai più piccolo
  di quello vero); `config_standard(..., totale=None)`.
- `engine/fabbrica/ricerca.py`, **non additivo, dichiarato:** `prepara` fa un blocco per famiglia e le teorie del turno 1
  (`controlla=False` per la cella 1, che calcola il tetto dal massimo); `lancia` fa turno 1 (`passo_1.jsonl`, fase
  `passo_1`), turno 2 (`turno_2.jsonl`, fase `passo_1_turno_2`), poi lo zoom sulle `teorie_passo_2` migliori dei due turni;
  l'imbuto ha le chiavi `turno_1`, `turno_1_tenute`, `turno_2`, `turno_2_tenute`, `passo_2`, `altopiano` (prima `teorie` e
  `passo_1_tenute`); la tabella `passo_1` ha la colonna `turno`; l'avanzamento dice «turno 1», «turno 2», «zoom»; tenuti e
  tolti nell'evento di avvio (controllati alla ripresa), in `EsitoRicerca.tenuti_tolti` e nel riepilogo. `_Lavoro.passo_1`
  ha in più solo il parametro della fase.
- `engine/vetrina_fabbrica.py`: cella 1 con una riga per lato («long: 45 trigger → 36 tenuti, …»), la tabella dei tolti e
  quella completa in una sezione chiusa, le teorie dei due turni, le prove massime, il tetto e la stima in minuti «da–a»
  dalla velocità vera delle ricerche del 9 e del 10/11 (`RICERCHE_VERE`: 167 e 146 prove al secondo con 3 processi, in
  proporzione alle barre del pezzo di ricerca; su BTC perp M15, 370.200 prove fanno circa 37–42 minuti; dal 14/11 la velocità è quella delle ricerche vere del 14/11, circa 15–18 minuti, vedi §8); cella 2 per turno;
  cella 3 con i due turni; celle 4–7 su una ricerca della versione 1: «ricerca non trovata: è una ricerca della versione 1,
  rilancia la cella 2 per una ricerca nuova». **Non additivo:** `Configurazione.stima_minuti` è una coppia (da, a).
- `engine/fabbrica/schede.py`: sulla scheda il turno («Da dove viene» e il cammino) e la sezione «Blocchi tenuti e tolti»;
  nel .json `turno` e `blocchi_tenuti_tolti`.
- Notebook: la riga «Turno» nel glossario, gli esempi sopra le celle 1, 2 e 3.
- Collaudi: `test_fabbrica_generatore.py` riscritto (turno 1 e turno 2 a mano, un blocco per famiglia con maschere fatte a
  mano dall'esito noto, STATO, E19, spot); `test_fabbrica_ricerca.py` n. 14–42 sulla ricerca in due turni (ripresa a metà
  del turno 1, del turno 2 e dello zoom) e n. 43–66 su barre sintetiche M15, M5, H1 e uno spot con la config standard
  intera: esclusioni per timeframe, famiglie e tenuti, turni, conto, ripresa, 1 processo = 3, test del veleno;
  `test_vetrina_fabbrica.py` n. 32–35; le altre suite della fabbrica adattate (budget e imbuto nuovi).

### §11.10 · Le decisioni sulle domande (Mattia, 11/11 sera)

- **D1 = B.** ADX e ATR relativo restano tutti e due. Per scegliere i tenuti contano solo le famiglie misurate; la
  dichiarazione vale solo nel generatore: mai nella stessa teoria, anche al turno 2.
- **D2:** per i filtri, «scatta più spesso» vuol dire vero sul maggior numero di barre del pezzo di ricerca; a parità il nome
  più piccolo.
- **D3:** le 150 del turno 2 si scelgono come quelle del passo 2: fra le T+F tenute, il t della migliore strategia che passa
  la condizione 1, i due lati insieme. Se sono meno di 150, vanno tutte.
- **D4:** per ogni blocco nuovo e ogni timeframe da M1 a D1, si legge il codice (finestre in minuti o in ore, orari fissi) e
  si controlla che scatti su barre sintetiche del timeframe. La tabella da approvare elenca **solo i blocchi che restano fuori
  su qualche timeframe**, con il motivo (`MOTIVI_ESCLUSIONE`: limite logico, approssimazione esclusa, escluso solo
  dall'elenco). Arriva a Mattia prima del codice di C1.
- **D5 = B.** Solo la config versione 2: nella ricerca una strada sola. Le ricerche vecchie restano su disco e nel conto;
  le celle 4–7 su una di esse si fermano come «ricerca non trovata», con la riga che dice di rilanciare la cella 2.
- **D6:** il tetto del budget è il massimo nuovo arrotondato in su ai 10.000: 380.000 su BTC perp M15 (§11.5).
- **Due dei 14 nella stessa famiglia misurata (Mattia, 12/11, scelta A):** resta quello che scatta più spesso; a parità,
  il nome più piccolo. Vale per ogni asset e timeframe; ADX e ATR relativo oggi stanno in famiglie misurate diverse (D1 = B).

### §11.11 · Visto a parte (non entra nel lavoro, si decide insieme)

- F22_FAR_FROM_ROLLOVER conta le ore al rollover delle 17:00 di New York del broker: sulle crypto è solo un filtro d'orario.
- La famiglia di un blocco con parametri si misura ai valori centrali anche quando proprio quella combinazione è degenere.

### §11.12 · D4: i blocchi del catalogo esclusi per timeframe (diagnosi del 12/11)

**Come.** Per ogni blocco del catalogo che oggi non è nella fabbrica (38 trigger, 23 filtri compresi i due VWAP) e per ogni
timeframe da M1 a D1:
- ho letto il codice: finestre in barre, minuti od ore, orari fissi, colonne di `aggiungi_indicatori`, e le liste dei
  timeframe ammessi che E46, E48 ed E52 hanno già in `engine/indicatori.py`;
- ho controllato che il blocco scatti su barre sintetiche di quel timeframe (`sintetici.mercato`, lunghe come il pezzo di
  ricerca; M1 tagliato a circa 417 giorni), con `verifica_degenerazione`. Nessun dato vero, nessuna prova.

Script ed esiti in `dati/prove/d4_timeframe_20261112/`, fuori dal repo.

**Da approvare: le coppie (blocco, timeframe) che restano fuori**, con il motivo nello stile di `MOTIVI_ESCLUSIONE`.

| blocco | timeframe | tipo di motivo | motivo |
|---|---|---|---|
| E22 | H4 | approssimazione esclusa per scelta | in estate l'apertura di Londra cade dentro una barra e il range asiatico si allunga di un'ora: una variante della regola |
| E22 | D1 | limite logico | la barra giornaliera è sempre quella delle 00:00: le aperture di Tokyo e di Londra non sono l'inizio di una barra |
| E23 | D1 | limite logico | la giornata è una barra sola: «la prima rottura del giorno» è ogni barra che chiude sopra il massimo di ieri, e due giorni di fila fanno uno stato, non un evento |
| E31 | H1 | approssimazione esclusa per scelta | l'ingresso su H1 coincide con lo schermo H1: i tre schermi diventano due |
| E31 | H4, D1 | limite logico | le candele H4 e H1 dei tre schermi non sono più larghe della barra |
| E37 | H1, H4, D1 | limite logico | le 09:30, le 16:00 e le 16:30 di New York non sono la fine di una candela di questo timeframe |
| E38 | H4, D1 | limite logico | l'ora dalle 07:00 alle 08:00 UTC e la candela che finisce alle 21:00 sono più corte di una barra |
| E39 | H4, D1 | limite logico | l'ora dalle 11:00 alle 12:00 UTC è più corta di una barra |
| E40 | H1, H4, D1 | limite logico | i controlli di mezz'ora sono più corti di una barra |
| E41 | D1 | limite logico | su D1 due giornate di fila nel quintile sono due barre vicine, e `_evento` ne tiene una sola; su M15 sono due segnali |
| E45 | D1 | limite logico | le 4 ore del rendimento sono più corte di una barra |
| E46 | M1 | escluso solo dall'elenco | la regola in minuti sarebbe la stessa; l'elenco dei timeframe del catalogo parte da M5 (aprire M1 è un lavoro futuro, separato) |
| E46 | M30 | approssimazione esclusa per scelta | l'impulso di 45 minuti diventerebbe di 60 (2 barre): una variante della regola |
| E46 | H1, H4, D1 | limite logico | i 45 minuti dell'impulso sono più corti di una barra |
| E48 | M1 | escluso solo dall'elenco | la regola in minuti sarebbe la stessa; l'elenco dei timeframe del catalogo parte da M5 (aprire M1 è un lavoro futuro, separato) |
| E48 | M30, H1, H4, D1 | limite logico | i 15 minuti per lato del massimo locale sono più corti di una barra |
| E52 | M1 | escluso solo dall'elenco | la regola in minuti sarebbe la stessa; l'elenco dei timeframe del catalogo parte da M5 (aprire M1 è un lavoro futuro, separato) |
| E52 | H1, H4 | approssimazione esclusa per scelta | i controlli di mezz'ora diventerebbero ogni ora (ogni 4 ore su H4): una variante della regola |
| E52 | D1 | limite logico | la giornata è una barra sola: nessun controllo dentro la giornata |
| F20_SESSION_ASIA | D1 | limite logico | la barra giornaliera è sempre quella delle 00:00, sempre dentro la sessione di Tokyo nei giorni feriali: il filtro direbbe solo «giorno feriale» |
| F20_SESSION_EUROPE | D1 | limite logico | la barra giornaliera è sempre quella delle 00:00: Londra non è mai aperta |
| F20_SESSION_US | D1 | limite logico | la barra giornaliera è sempre quella delle 00:00: New York non è mai aperta |
| OVERNIGHT_RETURN (F21) | H4 | approssimazione esclusa per scelta | in inverno l'apertura di New York cade dentro la barra delle 12:00 UTC e la fotografia passa alla barra delle 16:00, 3 ore dopo: una variante della regola |
| OVERNIGHT_RETURN (F21) | D1 | limite logico | le aperture di New York non sono l'inizio di una barra giornaliera |
| F22_FAR_FROM_ROLLOVER | D1 | limite logico | la barra giornaliera è sempre quella delle 00:00 UTC, sempre a più di 4 ore dal rollover: il filtro è sempre vero |
| VWAP_GAP_WIDENING | D1 | limite logico | la sessione è una barra sola: la regressione intraday della sessione non esiste |
| VWAP_SESSION_CLOSE | D1 | limite logico | la sessione è una barra sola: la regressione intraday della sessione non esiste |

**Scattano su tutti i timeframe, da M1 a D1:**
- **trigger:** E1, E2, E3, E4, E6, E7, E8, E9, E10, E11, E12, E13, E16, E19, E21, E24, E25, E26, E27, E28, E29, E30, E32,
  E33, E34, E35;
- **filtri:** F1, F2_HIGH, F14, F15, F23, F25_CHOP_RANGE, F26, F29, F32, F35, F39, e le coppie MACD_SIGNAL,
  TREND_CONVICTION, TWO_BARS, VFI_SIGN, ALGOX_STATE.

Gli altri (E22, E23, E31, E37–E41, E45, E46, E48, E52, F20, OVERNIGHT_RETURN, F22, i due VWAP) scattano su tutti i
timeframe che non sono in tabella.

**Il ricontrollo su H4 e D1 (12/11 sera).** Per ogni trigger nuovo tenuto su H4 (29: E1, E2, E3, E4, E6–E13, E16, E19,
E21, E23–E30, E32–E35, E41, E45) e su D1 (26: gli stessi senza E23, E41 ed E45), lato long e short, sulle stesse barre
sintetiche e con M15 come riferimento:
- gli eventi del trigger contro i segnali della regola prima di `_evento`: su barre sintetiche la dinamica per barra non
  dipende dal timeframe, quindi una regola scritta in barre perde la stessa quota su M15, H4 e D1, e una quota che cresce su
  H4 o D1 segnala una regola scritta in tempo;
- per le regole scritte in giornate, gli eventi attesi contati dalla regola: E41 (le giornate nel quintile), E23 (le giornate
  con una rottura), E45 (le barre in cui il rendimento a 4 ore entra nel quintile).

Esito: su H4 e D1 nessun trigger perde eventi più che su M15. E41 ed E45 su H4 hanno tutti gli eventi della regola (E41
253 e 157, E45 637 e 809); le quote perse di E3, E7, E21 ed E34 sono vicine a quelle di M15 (regole scritte in barre: per esempio
E7 74% su M15 e su H4, E3 long 9,4% su M15 e 8,3% su D1). Nessuna riga nuova in tabella dal ricontrollo. Da sapere: E23 su H4 ha tutte le
giornate della regola (434 su 434), ma nel 2,8% delle giornate la rottura cade sull'ultima barra e quella del giorno dopo
sulla prima, cioè su due barre di fila (su M15 lo 0,2%): con la decisione A (§11.3) E23 esce da quel lato, con il motivo,
sui dati dove succede.

Script ed esiti in `dati/prove/d4_timeframe_20261112/` (`d4_sintetici.py`, `d4_ricontrollo_eventi.py`).

**Deciso il 12/11 sera (Mattia):**
- **Finestre in barre lunghe su H4 e D1** (F10, F14, F23, F26, E7, E30 short mai veri sui sintetici di D1; molti blocchi
  «RARA» su H4 e D1): nessuna esclusione. Il controllo dei degeneri a ogni avvio li toglie dove non scattano abbastanza, con
  il motivo nella tabella dei tenuti e dei tolti (§11.3).
- **STATO:** scelta A, in §11.3 e §11.7.
- **E31 su H1:** esce, in tabella.
- **Orari di sessione su H4:** scelta B. F20_SESSION_ASIA, F20_SESSION_EUROPE, F20_SESSION_US e F22 restano su H4, come
  F20_SESSION_OVERLAP; OVERNIGHT_RETURN ed E22 escono su H4, in tabella.
- **VWAP su H4:** restano.
- **E40 ed E41 su M1:** restano (sui sintetici di M1, tagliati a circa 417 giorni, mancava la storia di 250 e 300
  giornate).
- **E41 su D1:** esce, in tabella.

---

## §12 · I quattro blocchi con parametri sul valore standard (proposta del 14/11 sera)

**Stato (15/11):** decisa da Mattia il 15/11 (D1–D6 come i consigli, §12.9; voce «Valori standard» di §8) e scritta sul
ramo `fabbrica-valori-standard-proposta` (PR #115): il codice di §12.7 e i collaudi di §12.8, suite completa 62/62. D6: due
ricerche vere con la config standard versione 3, celle 1–4, 3 processi, la cassaforte non aperta. Numeri di tempo e di
conteggio, non un giudizio sulle strategie:

| | BTC perp M15 (`20261115_3b11a4f4c9ac`) | ETH perp H1 (`20261115_c293a834a50b`) |
|---|---|---|
| tenuti (long trigger / filtri; short trigger / filtri) | 36 / 21; 36 / 22 | 28 / 20; 31 / 21 |
| degeneri tolti all'avvio | nessuno | 3, del catalogo (E19 long, raro; E23 sui due lati, «STATO») |
| turno 1: teorie → tenute | 4.860 → 172 | 3.810 → 547 |
| turno 2: teorie → tenute | 2.692 → 787 | 2.627 → 1.043 |
| zoom → reggono l'altopiano | 150 → 143 | 150 → 142 |
| selezione → scelte | 0 → 0 | 0 → 0 |
| prove contate (massimo; tetto) | 268.322 (370.200; 380.000) | 221.703 (322.200; 330.000) |
| tempo stimato dalla cella 1 (velocità del 14/11) | 15–18 minuti | 3–4 minuti |
| tempo vero della cella 2 | 551,5 s (9,2 minuti; 14/11: 11,9) | 208,3 s (3,5 minuti; 14/11: 3,1) |

La velocità di queste due ricerche è in `RICERCHE_VERE` (487 e 1.064 prove al secondo): con lei la cella 1 stima 13–23
minuti per 370.200 prove su BTC perp M15. Le teorie dei turni e i tenuti sono quelli misurati in §12.1 per BTC (identici)
e per ETH (tenuti uguali; turno 1 3.810 come previsto).

**L'idea (Mattia, 14/11 sera).** RSI_RIENTRO, DONCHIAN, ADX e ATR_RELATIVO non si ottimizzano più.
- Nel passo 1 (tutti e due i turni) e nello zoom restano fermi sul loro **valore standard**, come i blocchi del catalogo. Lo
  zoom cerca solo i valori delle uscite.
- Nell'altopiano si muovono di **±15%** intorno al valore standard: la strategia deve reggere anche con i valori vicini.

Scopo: meno adattamento ai dati, tutti i trigger trattati allo stesso modo, zoom veloce anche su M5 e M1, meno prove.

**Indice:** §12.1 I valori standard · §12.2 Barre al posto delle ore · §12.3 Cosa cambia e cosa resta · §12.4 Passo 1:
griglia e genetico · §12.5 Prove e tetto · §12.6 Il tempo su M5 e M1 · §12.7 File e funzioni · §12.8 I collaudi · §12.9 Le
domande per Mattia · §12.10 Visto a parte

**Da dove vengono i numeri.** Le tre ricerche vere del 14/11 (BINANCE_PERP_BTCUSDT M15, BINANCE_PERP_ETHUSDT H1,
BINANCE_PERP_XRPUSDT M5, config standard, 3 processi) e una misura sugli stessi pezzi di ricerca con i quattro blocchi fermi
sui valori di §12.1: la preparazione (solo segnali, nessuna prova) sui tre symbol, e una ricerca intera su XRP perp M5 fatta
su una **copia** dei dati in `dati/prove/valori_standard_20261114/`, con il suo registro e il suo conto: il conto vero in
`dati/fabbrica/` non è toccato. Per la misura ho scritto i valori come griglie di un valore solo nella config, senza
cambiare il codice: è quello che farà la config standard (§12.7), salvo le soglie nell'altopiano (vedi sotto). Sono numeri di
tempo e di conteggio, non un giudizio sulle strategie.

### §12.1 · I valori standard

In **barre**, gli stessi su ogni timeframe.

| blocco | parametro | valore standard | perché |
|---|---|---|---|
| RSI_RIENTRO | periodo | **14 barre** | il valore d'uso comune (Wilder); è anche l'RSI del catalogo (`df["rsi"]` di `aggiungi_indicatori`) |
| RSI_RIENTRO | soglia | **30** (long); lo short usa 100 − 30 = **70** | la zona estrema d'uso comune |
| DONCHIAN | canale | **20 barre** | il valore d'uso comune |
| ADX | periodo | **14 barre** | il valore d'uso comune (Wilder); è anche l'ADX del catalogo (`df["adx"]`) |
| ADX | soglia | **25** | la soglia d'uso comune per «c'è un trend» |
| ATR_RELATIVO | breve | **14 barre** | proposta mia: l'ATR d'uso comune, lo stesso del catalogo (`df["atr"]`) e dello stesso periodo di RSI e ADX |
| ATR_RELATIVO | lungo | **100 barre** | proposta mia: un livello «normale» circa 7 volte più lungo del breve; su M15 sono 25 ore, il valore più basso della griglia di oggi (24 ore), su H1 100 ore, vicino al più alto (96) |
| ATR_RELATIVO | soglia | **1,0** | proposta mia: l'unico valore che ha un senso senza guardare i dati, «la volatilità recente è sopra quella solita» (è la frase della docstring di `indicatori.atr_relativo`) |

Per ATR relativo non c'è un valore d'uso comune come per RSI, Donchian e ADX: 14 / 100 / 1,0 è una scelta a priori, da
decidere (D1, §12.9).

**Cosa si vede già dalla misura (solo segnali, sul pezzo di ricerca).** RSI 14 e ADX 14 sono gli stessi periodi del catalogo,
quindi i quattro blocchi si avvicinano a blocchi del catalogo:
- ADX 14 sopra 25 è sempre contenuto in F1_ADX_ABOVE (ADX 14 sopra 20): stessa famiglia misurata, somiglianza 100%; resta
  ADX (uno dei 14) e F1_ADX_ABOVE esce, su tutti e tre i symbol.
- RSI_RIENTRO 14 / 30 è l'evento speculare di E1 (l'RSI 14 che scende sotto 30): su BTC perp M15 finiscono nella stessa
  famiglia (somiglianza 71–74%) ed E1 esce, sui due lati.
- I blocchi scattano più spesso dei valori centrali di oggi: su XRP perp M5 RSI_RIENTRO da 12 a 4.214 segnali sul long,
  DONCHIAN da 2.050 a 12.371, ADX vero su 157.118 barre invece di 24.478. Su XRP M5 ATR relativo finisce nella famiglia di ADX
  e, fra i due dei 14, resta ADX che scatta più spesso (scelta A del 12/11).

| | BTC perp M15 | ETH perp H1 | XRP perp M5 |
|---|---|---|---|
| tenuti oggi (long trigger / filtri; short trigger / filtri) | 36 / 21; 36 / 22 | 28 / 21; 30 / 22 | 36 / 24; 36 / 25 |
| tenuti con i valori standard | 36 / 21; 36 / 22 | 28 / 20; 31 / 21 | 36 / 22; 36 / 23 |
| blocchi che cambiano esito | 6 (E3 ed E30 sul long; E1, E21, E22 ed E30 sullo short) | 9 | 12 |
| teorie del turno 1 | 4.860 → **4.860** | 3.918 → **3.810** | 5.508 → **5.076** |
| teorie del turno 2, al massimo | 3.150 → **3.150** | 3.150 → **3.000** | 3.600 → **3.300** |

L'elenco completo dei cambi di esito è nel resoconto della PR; sono la regola «un blocco per famiglia» che lavora sui
segnali nuovi, non una regola nuova.

### §12.2 · Barre al posto delle ore

**La regola di oggi** (P-L2, 06/11 e 07/11): i parametri dei quattro blocchi si scrivono in **ore** nella config e diventano
barre secondo il timeframe (la barra più vicina, minimo 1 barra, 5 per periodo di RSI e ADX e ATR lungo; i doppi si tolgono).
Così una finestra dura lo stesso tempo su ogni timeframe.

**Con i valori standard:** i quattro blocchi si scrivono in **barre**, senza conversione: 14 barre sono 14 barre su ogni
timeframe, e il tempo cambia con il timeframe. È come fanno già i blocchi del catalogo (RSI, ADX e ATR a 14 barre, F2 e F3 con
finestre di 500 barre, i trend in barre). Restano in ore le **uscite** (1, 2, 4, 8 ore) e la finestra delle soglie adattive
(125 ore): le ore valgono solo dove si parla di quanto dura il trade. Il minimo di 5 barre resta nel codice ma non tocca più
nulla (14 e 100 sono sopra, e anche i vicini dell'altopiano, 12 e 85).

| | M1 | M5 | M15 | M30 | H1 | H4 | D1 | oggi (ore) |
|---|---|---|---|---|---|---|---|---|
| RSI, ADX, ATR breve: 14 barre | 14 min | 1 h 10 | 3 h 30 | 7 h | 14 h | 2,3 giorni | 14 giorni | RSI 2–12, ADX 4–9, ATR breve 2–4 |
| Donchian: 20 barre | 20 min | 1 h 40 | 5 h | 10 h | 20 h | 3,3 giorni | 20 giorni | 4–96 |
| ATR lungo: 100 barre | 1 h 40 | 8 h 20 | 25 h | 50 h | 4,2 giorni | 16,7 giorni | 100 giorni | 24–96 |
| uscita (resta in ore): 1–8 ore | 60–480 barre | 12–96 | 4–32 | 2–16 | 1–8 | 1–2 | 1 | |

**Dove un valore in barre crea problemi.**
- **M1:** il segnale guarda 14–20 minuti, il trade dura da 1 a 8 ore (da 60 a 480 barre): la finestra del blocco è da 3 a 34
  volte più corta del trade. ATR relativo confronta gli ultimi 14 minuti con l'ultima ora e 40. È il caso più lontano dalla
  regola di oggi (in ore, RSI su M1 andrebbe da 120 a 720 barre).
- **M5:** in parte lo stesso: finestre da 1 a 2 ore, trade da 1 a 8 ore; l'ATR lungo dura 8 ore, meno di una giornata.
- **H4 e D1:** il contrario: finestre di giorni o settimane, trade di 1 o 2 barre. Oggi su H4 e D1 i periodi salivano già al
  minimo di 5 barre (20 e 120 ore), quindi erano già lunghi; con 14 e 20 barre lo diventano di più. Su D1 l'ATR lungo chiede
  100 giornate prima di dare un valore: circa l'8% del pezzo di ricerca di D1 resta senza filtro (falso), come il resto del
  riscaldamento.
- **M15, M30, H1:** i valori in barre cadono dentro o vicino agli intervalli in ore di oggi.

Non è un errore di calcolo su nessun timeframe: tutti i valori sono calcolabili e passano gli stessi controlli. È una
questione di significato, da decidere (D5, §12.9).

### §12.3 · Cosa cambia e cosa resta

**Cambia.**
- **Passo 1, turni 1 e 2:** i quattro blocchi hanno un valore solo per parametro; si provano solo le uscite (§12.4).
- **Zoom:** si muovono solo durata, stop e target delle uscite. Uno zoom sui soli numeri delle uscite c'è già oggi: è quello
  delle teorie con soli blocchi del catalogo. Non serve codice: un parametro con un valore solo dà un asse di un punto (buco
  0, `passi_zoom` dà 1, lo spazio del giro ha un punto), quindi resta fermo da solo. La misura su XRP M5 lo ha confermato.
- **Altopiano:** i parametri dei quattro blocchi si muovono di ±15% intorno al valore standard, uno alla volta, come oggi.
  - Periodi, in barre: la regola di oggi, invariata (±15% alla barra più vicina, spostamento minimo 1 barra): RSI, ADX e ATR
    breve 14 → 12 e 16; Donchian 20 → 17 e 23; ATR lungo 100 → 85 e 115.
  - Soglie: **qui la regola cambia.** Oggi una soglia ha per vicini i valori adiacenti della griglia di P-L2; con un valore
    solo non avrebbe vicini. Con l'idea: ±15% arrotondato al passo della soglia (1, o 0,1 per ATR relativo). RSI 30 → 25,5 e
    34,5; ADX 25 → 21,25 e 28,75; ATR 1,0 → 0,85 e 1,15. Come arrotondare le metà è la domanda D2.
  - Le uscite restano come oggi: durata ±15% in barre, percentile dello stop al valore adiacente della griglia (70, 80, 90,
    95), target senza vicini. Nell'idea c'è «come oggi per gli altri parametri»: oggi il ±15% vale solo per le durate; per lo
    stop vale il valore adiacente, e resta così.
  - Vicini al massimo per candidata: trigger RSI (4) + filtro ATR relativo (6) + un filtro del catalogo (0) + uscita (4) =
    14, per 3 candidate 42: sotto il tetto di 60, che non cambia.
- **Valori degeneri all'avvio:** la misura riguarda una combinazione sola per blocco, quella standard. Se è degenere su un
  lato, il blocco esce da quel lato con il motivo, come oggi esce un blocco che resta senza valori. Nelle tre misure non è
  successo.
- **Famiglie:** si misurano come oggi ai valori «centrali» della griglia, che ora sono il valore standard (§12.1).
- **Scheda:** i quattro blocchi si scrivono in barre, con le ore del timeframe fra parentesi, per esempio «Donchian 20 barre
  (5 ore)».

**Resta uguale.** Uscite (griglia, spazio dello zoom, finestra delle soglie); il controllo dei degeneri nello zoom e
nell'altopiano; le famiglie misurate e la regola dei tenuti, con la precedenza dei 14; i due turni e la scelta delle 150;
le 150 dello zoom, i 3 giri da 90; le soglie dell'altopiano (0,7, 0,4, EV > 0, 3 candidate, 60 prove); selezione,
cassaforte, money management e stress; il conto delle prove (ogni strategia valutata è una riga, una volta sola).

### §12.4 · Passo 1: griglia e genetico

Oggi una teoria con soli blocchi del catalogo ha i 32 punti delle uscite (4 durate × 4 stop × 2 target), sotto il tetto di
40: **griglia completa**. Una teoria con RSI, Donchian, ADX o ATR relativo ne ha di più: **genetico** con 40 prove.

Con i valori standard **tutte** le teorie sono come quelle del catalogo:

| timeframe | durate distinte | punti per teoria | modo |
|---|---|---|---|
| M1, M5, M15, M30, H1 | 4 | 32 | griglia completa |
| H4 | 2 (1 e 2 barre) | 16 | griglia completa |
| D1 | 1 (1 barra) | 8 | griglia completa |

- Ogni teoria prova tutti i suoi punti; nessun punto è degenere (le uscite non passano dal controllo, e il valore standard
  dei blocchi o è buono o il blocco è uscito all'avvio).
- Con la config standard il **genetico non si usa più al passo 1**, e il seme non cambia il passo 1. Il genetico resta nel
  codice: lo usano lo zoom (quando il giro ha più di 90 punti) e le config scritte a mano.
- `per_teoria_passo_1` (40) resta il tetto per teoria; con la config standard non si raggiunge mai (D3).

### §12.5 · Prove e tetto

**Il massimo** con la formula di oggi (`budget_massimo`, 40 prove per teoria al passo 1) e, fra parentesi, contando i 32
punti veri delle uscite:

| | BTC perp M15 | ETH perp H1 | XRP perp M5 |
|---|---|---|---|
| massimo oggi (14/11) | 370.200 | 332.520 | 414.120 |
| massimo con i valori standard | 370.200 (306.120) | 322.200 (267.720) | 384.840 (317.832) |
| tetto oggi → con i valori standard | 380.000 → 380.000 (310.000) | 340.000 → 330.000 (270.000) | 420.000 → 390.000 (320.000) |

**Le prove attese.** Turno 1 esatto: teorie × 32. Turno 2: teorie × 32, con le teorie nella stessa quota del massimo delle
ricerche del 14/11 (86%, 88%, 82%). Zoom: le prove medie per teoria delle teorie con soli blocchi del catalogo il 14/11 (175,
100, 192). XRP M5: misurate.

| | BTC perp M15 | ETH perp H1 | XRP perp M5 |
|---|---|---|---|
| turno 1 | 155.520 (oggi 160.944) | 121.920 (oggi 128.832) | 162.432 (oggi 181.968) |
| turno 2 | circa 87.000 (oggi 95.376) | circa 84.000 (oggi 93.224) | 84.640 (oggi 109.184) |
| zoom e altopiano | circa 27.000 (oggi 32.455) | circa 15.500 (oggi 23.769) | 29.492 (oggi 38.363) |
| selezione | al massimo 150 | al massimo 150 | 140 |
| **totale** | **circa 270.000** (oggi 288.920, −7%) | **circa 222.000** (oggi 245.970, −10%) | **276.704** (oggi 329.653, −16%) |

Il calo è piccolo al passo 1, perché già il 14/11 l'83–86% delle teorie del turno 1 aveva soli blocchi del catalogo; è
grande nello zoom, dove il 14/11 le teorie con i quattro blocchi erano 58 su 150 (BTC), 60 (ETH), 117 (XRP).

### §12.6 · Il tempo su M5 e M1

**XRP perp M5, misurato** (copia dei dati, 3 processi, stessi pezzi del 14/11):

| fase | 14/11, parametri ottimizzati | valori standard |
|---|---|---|
| preparazione | 41 s | 38 s |
| turno 1 | 1.061 s (17,7 min) | 862 s (14,4 min) |
| turno 2 | 640 s (10,7 min) | 435 s (7,3 min) |
| zoom e altopiano | 4.464 s (74,4 min) | 4.185 s (69,8 min) |
| selezione | 174 s | 171 s |
| **cella 2 intera** | **106,4 min** | **94,9 min** |

**Lo zoom resta lento: −6% invece di molto più veloce.** Il passo 1 guadagna il 19–32% (meno prove, nessuna maschera nuova dei quattro blocchi); lo zoom quasi niente, anche se le sue prove scendono da 38.363 a 29.492 (−23%). Nello zoom i quattro blocchi sono rimasti fermi in ogni prova (controllato su `passo_2.jsonl`): il tempo non viene da loro. Viene dalle **uscite**:
- ogni coppia nuova di durata e percentile dello stop chiede una chiamata a `soglie_adattive`: misurata, **0,5 secondi** sul pezzo di ricerca di XRP M5 (370.515 barre, finestra di 1.500), 0,15 su quello di BTC M15;
- su M5 lo spazio delle uscite è largo (durata da 12 a 96 barre, stop da 70 a 95: 2.210 coppie), e zoom e altopiano ne hanno usate **2.221** diverse (l'altopiano esce un po' dal bordo): se ogni processo le incontra tutte, sono fino a circa 1.100 secondi per processo, già circa un quarto del tempo dello zoom;
- ogni soglia occupa circa 6 MB per processo (3 MB per lato): 2.221 coppie sono circa 13 GB, molto oltre il tetto della cache (1.500 MB per processo). Le soglie buttate si ricalcolano quando servono di nuovo: è la causa probabile del resto (non l'ho misurata a parte).

Quindi l'idea toglie l'adattamento sui quattro blocchi e circa il 16% delle prove, ma **da sola non rende veloce lo zoom su M5**: lo zoom delle uscite costa come prima. Lo scrivo perché era uno degli scopi; non propongo rimedi qui (§12.10).

**BTC perp M15 ed ETH perp H1, stimati** dalla velocità di ogni fase il 14/11 (prove al secondo del turno 1 e del turno 2;
nello zoom la quota delle teorie con i quattro blocchi): BTC perp M15 circa 11 minuti (14/11: 11,9); ETH perp H1 circa 3 minuti (14/11: 3,1). Sui due il guadagno è piccolo: il passo 1 era già fatto per l'86% di teorie del catalogo, e lo zoom di M15 e H1 costa poco.

**M1, stimato** (non ci sono dati M1 in `dati/`, e scaricarli non era nell'incarico). Un pezzo di ricerca M1 ha circa 5 volte
le barre di M5 (circa 1,85 milioni). Al passo 1 la velocità va con le barre: circa 5 volte più lenta di M5. Ordine di grandezza, non una misura: i due turni circa 1,5–2 ore (5 volte i 21,6 minuti di XRP M5). Lo zoom è il problema: su M1 la durata va da 60 a 480 barre (circa 11.000 coppie con lo stop, 5 volte M5), una soglia costa almeno 5 volte quella di M5 (circa 2,5 secondi) e pesa 15 MB per lato; i 70 minuti di zoom di XRP M5 diventano almeno circa 6 ore con 3 processi. In tutto **circa 8 ore o più**, quasi tutte di zoom delle uscite: con o senza i valori standard.
Su M1 c'è anche la memoria: il 14/11 su XRP M5 ogni processo arrivava a circa 2 GB; su M1 una maschera o una soglia è 5 volte
più grande, e il tetto della cache per processo (1.500 MB) si riempirebbe prima. Va misurato prima di lanciare una ricerca
M1.

### §12.7 · File e funzioni

Il motore, il catalogo, `famiglie.py`, il Lab e la Grid Search non si toccano: niente prove d'identità, bastano le suite.

| file | cosa cambia | additivo? |
|---|---|---|
| `engine/fabbrica/blocchi.py` | `GRIGLIE_NUOVI` diventa `VALORI_STANDARD`, un valore per parametro, periodi in barre (`periodo_barre`, `canale_barre`, `breve_barre`, `lungo_barre`); `_parametro` accetta anche le chiavi in barre, senza conversione; le chiavi in ore restano per le config scritte a mano | **no:** cambiano i valori predefiniti dei quattro blocchi |
| `engine/fabbrica/config.py` | `config_standard` scrive i valori standard; `VERSIONE = 3` se Mattia lo decide (D4); `budget_massimo` uguale (D3) | **no:** cambia l'impronta della config standard |
| `engine/fabbrica/ricerca.py` | `vicini`: le soglie dei quattro blocchi a ±15% (D2) al posto del valore adiacente della griglia; periodi e uscite come oggi. Passo 1 e zoom: nessuna riga (un valore solo resta fermo da sé) | **no:** cambiano i vicini delle soglie |
| `engine/fabbrica/schede.py` | `nome_breve` e il testo dei quattro blocchi: barre, con le ore fra parentesi; al posto della griglia del passo 1, «valore standard» | testo |
| `engine/vetrina_fabbrica.py` | `RICERCHE_VERE` con le ricerche vere dopo il cambio, solo il numero (D6); su una ricerca della versione 2 le celle 4–7 si fermano come oggi per la versione 1 (D4) | numero, e una riga se D4 |
| `Fabbrica_Strategie_Crypto.ipynb` | glossario: «Zoom: il passo 2, che cerca i valori migliori delle uscite attorno a quelli del passo 1»; una riga «Valore standard» | testo |
| `test_fabbrica_*.py`, `test_vetrina_fabbrica.py`, `test_notebook_fabbrica.py` | §12.8; il vantaggio piantato si pianta a 20 barre (`sintetici.mercato_piantato(canale_barre=20)`, il parametro c'è già) | collaudi |
| `docs/82` (P-L2, P5, §8), `docs/81`, `docs/00` | a lavoro finito: le righe superate e lo stato | testo |

### §12.8 · I collaudi

- **Blocchi:** con la config standard, su ogni timeframe da M1 a D1, i quattro blocchi hanno un valore per parametro e sono
  gli stessi in barre (14 e 30; 20; 14 e 25; 14, 100 e 1,0); `verifica_lookahead` e `verifica_degenerazione` al valore
  standard su barre sintetiche di ogni timeframe; una config scritta a mano con le ore converte ancora come oggi.
- **Passo 1:** ogni teoria della config standard è a griglia completa, con 32 punti da M1 a H1, 16 su H4, 8 su D1; prove per
  teoria = punti; mai il genetico.
- **Zoom:** in ogni prova dello zoom i quattro blocchi hanno il valore standard; si muovono solo durata, stop e target.
- **Altopiano:** i vicini fatti a mano (RSI 14 → 12 e 16, soglia 30 → i due vicini di D2; Donchian 20 → 17 e 23; ADX; ATR
  breve, lungo e soglia; le uscite come oggi); al massimo 60 prove; un vicino degenere si scarta e non conta, come oggi.
- **Degeneri:** un valore standard degenere su un lato fa uscire il blocco da quel lato, con il motivo.
- **Vantaggio piantato:** piantato a 20 barre, DONCHIAN long arriva oltre la selezione con la durata vicina a quella giusta;
  piantato a 40 barre, nessuna strategia ha un canale diverso da 20.
- **Come oggi:** fermata e ripresa = corsa unica, bit per bit; 1 processo = 3; budget mai superato; conto delle prove;
  test del veleno sulla cassaforte; se D4, una config della versione 2 si ferma con il messaggio.
- **Prima della PR:** la suite completa.

### §12.9 · Le domande per Mattia (decise il 15/11)

**Decisioni di Mattia del 15/11/2026: D1–D6 come i consigli.** D1: ATR relativo 14 / 100 / 1,0. D2 = B: vicini simmetrici,
a metà lontano dal valore standard (RSI 25 e 35, ADX 21 e 29, ATR 0,8 e 1,2). D3 = A: tetto di 40 per teoria, formula di
`budget_massimo` invariata. D4 = A: `VERSIONE = 3`, una strada sola; le ricerche della versione 2 restano su disco e nel
conto, le celle 4–7 su una di esse si fermano con «rilancia la cella 2». D5 = A: valori in barre su ogni timeframe da M1 a
D1. D6: due ricerche vere dopo il cambio (BTC perp M15 ed ETH perp H1) e il loro numero in `RICERCHE_VERE`. La lentezza
dello zoom delle uscite (§12.10) è un lavoro separato, dopo. Voce in §8: «Valori standard (15/11)».

- **D1 · I valori di ATR relativo.** Proposta: breve 14, lungo 100, soglia 1,0 (§12.1). *Consiglio:* questi. Alternativa:
  lungo 50, più vicino al breve; la soglia 1,0 la terrei comunque, perché è l'unica che si spiega senza i dati.
- **D2 · Le soglie nell'altopiano: come arrotondare.** ±15% dà metà esatte: RSI 25,5 e 34,5; ADX 21,25 e 28,75; ATR 0,85 e
  1,15.
  - A: alla più vicina, a metà verso l'alto, come le barre oggi: RSI 26 e 35, ADX 21 e 29, ATR 0,9 e 1,2 (vicini storti:
    −4 e +5, −0,1 e +0,2);
  - B: alla più vicina, a metà lontano dal valore standard: RSI 25 e 35, ADX 21 e 29, ATR 0,8 e 1,2 (vicini simmetrici, mai
    più vicini del 15%).
  *Consiglio:* B. I vicini sono simmetrici, e per RSI e ATR coincidono con i vicini di oggi.
- **D3 · Il tetto per teoria del passo 1.** Con i valori standard ogni teoria prova 32 punti (meno su H4 e D1), sotto i 40 di
  oggi. A: lasciare 40 e la formula di oggi (il massimo resta più alto del vero di circa il 20%, e così la stima della cella
  1); B: contare nel massimo i punti veri di ogni teoria (tetto 310.000 su BTC M15 invece di 380.000). *Consiglio:* A,
  nessuna riga di codice; il tempo vero si vede alla cella 2 e il numero di `RICERCHE_VERE` (D6) corregge la stima.
- **D4 · La versione della config.** Le ricerche del 14/11 (versione 2) hanno i parametri ottimizzati. A: `VERSIONE = 3`,
  una strada sola come D5 = B del 12/11: le ricerche della versione 2 restano su disco e nel conto, le celle 4–7 su una di esse
  si fermano con «rilancia la cella 2»; B: restano tutte e due le strade. *Consiglio:* A.
- **D5 · I timeframe lontani da M15.** Su M1 (e in parte M5) le finestre dei blocchi sono molto più corte del trade; su H4 e
  D1 molto più lunghe (§12.2). A: valori in barre su ogni timeframe, come il catalogo; B: valori in barre, ma i quattro
  blocchi fuori su M1 con il motivo, come i blocchi del catalogo esclusi per timeframe. *Consiglio:* A. È l'idea («tutti i
  trigger trattati allo stesso modo»), e il catalogo su M1 ha già finestre di poche barre.
- **D6 · La stima della cella 1.** La velocità di riferimento (`RICERCHE_VERE`) viene dalle ricerche del 14/11, con i
  parametri ottimizzati. *Consiglio:* dopo il cambio, rifare due ricerche vere (BTC perp M15 ed ETH perp H1) e mettere il loro
  numero, come il 14/11.

### §12.10 · Visto a parte (non entra nella proposta, si decide insieme)

- La lentezza dello zoom su M5 (e, stimata, su M1) viene dalle soglie adattive delle uscite al passo fine, non dai quattro blocchi (§12.6): se Mattia vuole, se ne parla a parte, con una misura dedicata.

## §13 · I trigger generati nella fabbrica (proposta del 18/11, riscritta il 20/11)

**Stato:** fatta il 20/11 (ramo `fabbrica-rosa`), con la scelta A sui filtri (§13.7): entrano tutti i filtri non
degeneri; «un blocco per famiglia» (`misura_famiglie`, `un_blocco_per_famiglia`) è tolto con i suoi collaudi. Proposta
riscritta il 20/11 (PR #121) con lo schema di Mattia e la sua regola del 20/11 (una strada sola, la più semplice).
Nel codice: `generatore.rosa_dei_trigger`, `blocchi.trigger_generati`, `config.ROSA_STANDARD`; con il codice i numeri di
§13.3 e §13.4 su BTC perp M15 tornano uguali (13 long e 10 short, 2.139 teorie, tetto 310.000, 9.024 prove della rosa);
la cella 1 su BTC perp M15 dura circa 2,3 minuti (136 s, di cui 128 di preparazione; prima 15–20 s). Se nessun trigger è nella rosa su nessun lato, la cella 1 si
ferma («non resta un trigger»); se succede su un lato solo, quel lato esce e la ricerca prosegue con l'altro.

### §13.1 · Lo schema

1. All'avvio, sul solo pezzo di ricerca, **tutti** i trigger (catalogo ufficiale e generati) passano dalla rosa del Lab.
2. Entra nella ricerca chi è nella rosa ad almeno uno dei tre orizzonti: 4, 16 e 32 barre.
3. Ogni trigger misurato, per ogni orizzonte, è una prova nel conto della fabbrica, da leggere sulla scheda.
4. Poi tutto come oggi: ricerca genetica, costi, regole, selezione, cassaforte, money management e stress.
5. Decide il test individuale, come oggi.

**La rosa** è quella del Lab (`rosa.rosa_orizzonti_entry`, colonna `nella_rosa`): t netto sopra il mercato della stessa
ora; Benjamini-Hochberg al 20% su tutti i misurati, long e short insieme; scarto positivo nelle due metà; poi uno per
famiglia fra le candidate e |rho| al massimo 0,3 con quelli già presi dello stesso lato. Si misura chi ha almeno 200
eventi. Prima resta il controllo dei valori degeneri di oggi, uguale per tutti. **Si toglie:** l'interruttore, la
scrematura a parte, ogni differenza fra ufficiali e generati, «un blocco per famiglia» all'avvio (lo fa la rosa).

### §13.2 · Cosa si vede nel notebook (numeri di BTC)

- **Cella 1:** «Rosa dei trigger (4, 16, 32 barre): 3.008 misurati → nella ricerca 13 long e 10 short (2 ufficiali, 21
  generati); 9.024 prove nel conto.» Sotto, chiusa, la tabella di chi entra (nome, regola in parole, lato, eventi, t ai
  tre orizzonti); poi la riga di oggi con teorie, tetto e minuti.
- **Cella 2:** una riga in più all'inizio, «preparazione: rosa dei trigger, circa 2 minuti».
- **Cella 3:** in testa all'imbuto, «trigger: 3.008 misurati → 23 nella rosa».
- **Celle 4–7** su una ricerca della versione 3: si fermano con il messaggio di oggi, «ricerca di una versione
  precedente: resta su disco e nel conto, rilancia la cella 2».
- **Scheda:** per un trigger generato la regola in parole; il conto comprende le prove della rosa.

### §13.3 · Quanti trigger entrano (misura del 20/11)

BTC ed ETH perp M15, pezzo di ricerca della config standard (122.169 barre), catalogo `generati_v1.json`. Solo segnali e
rosa: nessuna ricerca, conto e studio non toccati.

| | BTC long | BTC short | ETH long | ETH short |
|---|---|---|---|---|
| misurati: ufficiali + generati | 41 + 1.463 | 41 + 1.463 | 41 + 1.465 | 40 + 1.465 |
| nella rosa a 4 / 16 / 32 barre | 10 / 3 / 1 | 8 / 2 / 0 | 11 / 1 / 1 | 2 / 0 / 0 |
| **entrano**: ufficiali + generati | **0 + 13** | **2 + 8** | **2 + 10** | **0 + 2** |
| oggi nella ricerca | 36 | 36 | 36 | 36 |

La ricerca si restringe: da 72 trigger a 23 (BTC) e 14 (ETH). Gli ufficiali che entrano: E36 ed E51 short (BTC), E21 ed
E25 long (ETH).

### §13.4 · Teorie, tetto e tempi

| M15, filtri tutti (§13.7) | oggi | BTC | ETH |
|---|---|---|---|
| teorie turno 1 / turno 2 al massimo | 4.860 / 3.150 | 2.139 / 4.350 | 1.302 / 4.350 |
| prove al massimo / tetto | 370.200 / 380.000 | 309.360 / 310.000 | 275.880 / 280.000 |
| ricerca, stima della cella 1 | 12,5–22,9 min | 10,5–19,2 min | 9,3–17,1 min |

Il tetto si calcola con la regola di oggi sui trigger che entrano: segue la rosa, non la limita. Il turno 2 sale perché i
filtri passano da 21–22 a 30. **Preparazione:** + 1,7 minuti ogni volta (degeneri dei generati 46 s, rosa 54–57 s,
memoria 1,15 GB), pagati nelle celle 1 e 2. **M5, stima** (3 volte le barre): circa 5 minuti ogni volta, memoria circa
3 GB; trigger, teorie e tetto su M5 si vedono alla cella 1.

### §13.5 · Config, conto, file

- **Config versione 4**, campo scritto per intero (se cambia una regola cambia l'impronta): `"rosa": {"orizzonti_barre":
  [4, 16, 32], "q": 0.2, "soglia_famiglia": 0.6, "rho_max": 0.3, "min_eventi": 200, "catalogo_generato": 1}`.
  Selezione e cassaforte rifanno un generato dal nome, senza rifare la rosa.
- **Conto:** una riga per trigger misurato e orizzonte nel file delle prove (fase `rosa`, `id_strategia`
  «ROSA_H16_<nome>», trade = eventi, `t` = t netto), scritte nella cella 2; una ripresa non le conta due volte.
- Il calcolo si rifà nelle celle 1 e 2: nessun file nuovo.
- **File:** `engine/fabbrica/config.py` (versione 4, campo `rosa`); `blocchi.py` (un blocco per ogni generato);
  `generatore.py` (`rosa_trigger`; `misura_famiglie` e `un_blocco_per_famiglia` si tolgono con i loro collaudi, **non
  additivo**); `ricerca.py` (`prepara`: degeneri → rosa → teorie; `lancia`: le righe della rosa); `schede.py` (regola
  in parole); `engine/vetrina_fabbrica.py` (le righe di §13.2); il notebook (testo sopra la cella 1, glossario);
  `docs/00`, `81`, `82`. Non cambiano: motore, `rosa.py`, `famiglie.py`, i due cataloghi, Lab e Grid Search.

### §13.6 · I collaudi

- Rosa: entrano esattamente i trigger con `nella_rosa` ad almeno un orizzonte, stessi numeri della rosa del Lab;
  ufficiali e generati nello stesso BH; sotto i 200 eventi né misurato né contato; sullo spot solo long.
- Conto: una riga per misurato e orizzonte, mai due volte. Config: versione 3 fermata con il messaggio.
- Dati sintetici: un vantaggio piantato in un generato arriva in rosa e in teorie; budget mai superato; 1 processo = 3;
  fermata e ripresa = corsa unica; selezione e cassaforte senza chiamare la rosa; il notebook intero due volte.
- Prima della PR la suite completa; niente prove d'identità (Lab e Grid Search non cambiano).

### §13.7 · L'unica scelta aperta: i filtri

Oggi «un blocco per famiglia» sceglie anche fra i filtri (21 long e 22 short su 30); la rosa misura solo i trigger.
- **A:** il passo si toglie del tutto, entrano tutti i filtri non degeneri (i numeri di §13.4).
- **B:** il passo resta solo per i filtri. BTC 1.548 teorie, tetto 240.000, 8,1–14,7 min; ETH 930, 220.000, 7,2–13,2.

*Consiglio:* **A**: un passo in meno e nessuna regola a parte, per circa 2–4 minuti di ricerca in più su M15.

## §14 · La fabbrica su più monete (proposta del 20/11)

**Stato:** fatta il 20/11 (ramo `fabbrica-piu-monete`), alla lettera di §14.1–§14.8: cosa c'è nel codice, i collaudi e
la misura in §14.9. Proposta sulle decisioni di Mattia del 20/11, corretta la sera del 20/11: un orologio comune in
barre al posto del giorno (§14.2), la misura rifatta (§14.6), il money management in ordine d'ingresso (§14.4), nella
fabbrica decide l'ATR (§14.1); §14.3 accettata; S1 = A e S2 = B (§14.8). Per la fabbrica cade la regola del 18/10
«niente pooling fra symbol»; nel Lab resta.

### §14.1 · Lo schema

1. Una strategia è **una regola applicata a una lista di monete**, di base Binance perp BTC, ETH, XRP, SOL, ADA. I trade
   di tutte vanno in **un solo elenco**: EV, t e condizioni di qualità si calcolano lì. Una moneta sola è una lista di una.
2. **Stesse date di calendario** per ricerca, selezione e cassaforte; una moneta più giovane ha solo meno barre. La
   cassaforte resta chiusa per tutte fino alla cella 5.
3. **Nella fabbrica decide l'ATR:** ogni trade (e ogni evento della rosa) è il netto diviso l'ATR giornaliero a 5
   giornate chiuse noto al segnale (`indicatori.atr_giornaliero_chiuso`: l'unità «atr» che V4 ha già,
   `stagionalita.in_unita` per la rosa, `metriche.atr_per_trade` per i trade). Per la fabbrica cade la U2 del 20/10
   (`docs/63` §4.2, decide il bp); nel Lab resta. Un trade da 1 ATR pesa uguale su BTC e su SOL; i bp accanto, da
   leggere. I trade e gli eventi delle prime giornate di ogni moneta, quando l'ATR non c'è ancora, non entrano.
4. **Costi e funding** di ogni trade dalla sua moneta. Una strategia è **una prova** nel conto e un trigger è **un test**
   nel BH, con 1 o con 5 monete.
5. **Nessuna scelta di monete:** la strategia vale per tutte quelle della config; la scheda mostra il totale e una
   tabella per moneta, solo da leggere.

### §14.2 · L'incertezza: un orologio comune

**Una regola per ogni t, quella che V4 ha già:** `stagionalita.errore_sovrapposti` con `pos`, e `correzione_n` come
oggi. Tutte le monete stanno su un **orologio comune in barre**, contato dalla prima barra della lista: due eventi o due
trade di qualunque moneta a meno di H barre l'uno dall'altro contano per intero, anche sulla stessa barra di monete
diverse. Se la varianza esce zero o negativa, i blocchi di una settimana, come oggi.
- **Rosa:** H = l'orizzonte. Il contributo di ogni barra è quello di oggi (`scarto_orario`: l'evento contro il mercato
  della stessa ora della sua moneta), messo sull'orologio comune, senza `correzione_n` come oggi. Le due metà sono le due
  metà dell'orologio. Con una moneta la rosa è quella del Lab, al bit (§14.6).
- **Valutatore** (passo 1, zoom, altopiano), **selezione** e **cassaforte:** H = le barre massime dell'uscita; `pos` = la
  barra d'ingresso di ogni trade sull'orologio, con `correzione_n` (come `event_study._errore_standard_sovrapposti`). Con
  una moneta e nessun trade a meno di H barre da un altro, il t è `giudizio.t_stat`.
- **Famiglie** (rosa e selezione): la somiglianza sulle barre di tutte le monete messe in fila; due trigger sono parenti
  se scattano sulle stesse barre della stessa moneta. **rho** (rosa): sulla serie giornaliera, somma delle monete.

Così due monete che si muovono identiche non raddoppiano il t (collaudo, §14.7).

### §14.3 · Un controllo solo in selezione (accettata da Mattia il 20/11)

Oggi la selezione chiede P(EV<0) < 5% (condizione 2) **e** t ≥ 1,96 (test individuale). Con t = 1,96 la P(EV<0) è circa
2,5%: chi passa il t passa anche l'altra. Nelle 10 selezioni su disco (1.339 strategie) nessuna ha passato il t e
fallito P(EV<0); 16 il contrario. **Si tiene il t e si toglie P(EV<0)**: il t decide già, e il bootstrap pesca un trade
alla volta, quindi non vede i trade sovrapposti su più monete. La condizione 2 resta con trade minimi, peso del trade
migliore e totale / drawdown.

### §14.4 · Money management e stress test

**Sulla storia vera, i trade in ordine d'ingresso, su tutte le monete.** Ogni trade prende i lotti dal capitale dei trade
già chiusi in quel momento: un trade ancora aperto non conta finché non chiude. La leva somma le posizioni aperte in quel
momento su tutte le monete (tetto 2 sui perpetual): se il trade nuovo lo supera, i suoi lotti scendono, come oggi quando
interviene la leva. Lotto minimo e passo dalla moneta di ogni trade. Una moneta senza trade sovrapposti = oggi, al bit.
**Monte Carlo e stress test** pescano giorni interi (tutti i trade che si aprono quel giorno, su qualunque moneta), con la
stessa regola dentro il giorno: un giorno brutto su cinque monete resta un giorno brutto.

### §14.5 · Cosa vede Mattia nel notebook

- **Titolo e glossario:** «su un asset» → «su una o più monete insieme». Voci nuove: *Lista di monete*; *ATR* («quanto si
  muove di solito la moneta in un giorno: nella fabbrica i risultati si contano così»); *Trade sovrapposti* («due trade
  vicini nel tempo, anche su monete diverse, contano come uno solo nel t»). Riscritte: Asset, EV (in ATR), t, Rosa dei
  trigger, Cassaforte.
- **Avvio:** le ricerche per lista, es. «BINANCE PERP · BTC, ETH, XRP, SOL, ADA · M15».
- **1 Configura:** il campo `moneta` diventa `monete`, di base «BTC, ETH, XRP, SOL, ADA» («BTC» = una sola). Le date dei
  tre pezzi, uguali per tutte, con le barre per moneta; la riga della rosa (§14.6); teorie, prove e minuti (§14.7).
- **2 e 3:** nessun cambio, salvo i minuti negli esempi; la 2 legge la rosa salvata dalla 1 (S2).
- **4 e 5:** EV in ATR («0,05 ATR = un ventesimo di un giorno tipico, al netto»); via la colonna P(EV<0); sotto, chiusa,
  la tabella per moneta (trade, EV, t), solo da leggere.
- **6:** MM e stress su tutte le monete insieme («rischio 0,5% a trade: tre trade aperti insieme su tre monete = 1,5% in
  quel momento»); `trade_da_vedere` = «ETH 3». **7:** la scheda con la tabella per moneta.

### §14.6 · La misura: segnali e rosa sulle 5 monete (20/11, rifatta con l'orologio comune)

Pezzo di ricerca della config standard sui dati del Drive del 20/11, dal 02/01/2020 al 14/07/2023 14:15 UTC: BTC ed ETH
123.801 barre, XRP 123.384, ADA 120.985, SOL 99.197. La regola di §14.1–§14.2 in uno script fuori dal repo (ADA
scaricata a parte, solo candele): nessuna ricerca, conto e studio non toccati. Riferimento: la rosa della fabbrica di
oggi (`generatore.rosa_dei_trigger`) su BTC, sullo stesso pezzo.

| | 5 monete, ATR | solo BTC, regola nuova, ATR | solo BTC, regola nuova, bp | solo BTC, oggi (bp) |
|---|---|---|---|---|
| misurati (trigger × lato) | 3.034 | 3.010 | 3.010 | 3.010 |
| candidate a 4 / 16 / 32 barre | 282 / 96 / 16 | 115 / 29 / 11 | 112 / 35 / 0 | 112 / 35 / 0 |
| nella rosa a 4 / 16 / 32 barre | 14 / 5 / 2 | 13 / 4 / 2 | 18 / 4 / 0 | 18 / 4 / 0 |
| **entrano** long + short | **11 + 5** | **8 + 10** | **11 + 10** | **11 + 10** |
| di cui del catalogo | 4: E21, E36, E39 long; E36 short | 2: E21 long, E36 short | 2: E36, E51 short | 2: E36, E51 short |
| prove della rosa nel conto | 9.102 | 9.030 | 9.030 | 9.030 |

**La regola nuova coincide con oggi:** nella stessa unità (bp) i 9.030 t sono uguali al bit e la rosa è la stessa ai tre
orizzonti. La colonna in ATR cambia per l'unità (§14.1 punto 3), non per la regola: ogni evento pesa secondo la
volatilità del suo giorno, e le prime giornate senza ATR escono. Il 13 + 10 di §13.3 era su un pezzo più corto (122.169
barre, i dati di quel giorno); sullo stesso pezzo di qui il codice di oggi dà 11 + 10. Con 5 monete le candidate
crescono, ma famiglie e rho ne fanno entrare 16. Filtri non degeneri su tutte: 29 per lato. Durata della misura in un
processo: 12 minuti la rosa delle 5 monete, 14 i segnali; picco di memoria 4,0 GB.

### §14.7 · Tempi, memoria, file, collaudi

| M15, pezzo di §14.6 | solo BTC oggi | 5 monete |
|---|---|---|
| teorie turno 1 / turno 2 al massimo | 1.953 / 4.350 | 1.440 / 4.200 |
| prove al massimo / tetto | 301.920 / 310.000 | 275.400 / 280.000 |
| ricerca (stima della cella 1) | 10,3–18,9 min | **45–82 min** |
| preparazione (degeneri e rosa) | circa 2 min, in cella 1 e in cella 2 | circa 10 min, solo in cella 1 (S2) |

**M5** (3 volte le barre): ricerca **2,3–4,1 ore**, preparazione circa 30 minuti. **Memoria:** le 5 monete insieme in un
processo arrivano a 4,3 GB su M15 (misurato), circa 13 GB su M5: per questo la preparazione va **una moneta alla volta**
e tiene solo gli eventi e i contributi di ogni barra (la memoria di una moneta). In ricerca ogni processo tiene le 5
monete e una cache sola per la lista, col tetto di oggi: circa 6–8 GB con 3 processi.

**File.** Non additivi, dichiarati: `engine/fabbrica/config.py` (versione 5: `monete` al posto di `symbol`, `ev_min` in
ATR, `qualita_2` senza `p_ev_neg_max`), `dati.py`, `cache.py`, `generatore.py` (un blocco degenere su una moneta esce
per tutte), `valutatore.py` (trade in ATR, t con `errore_sovrapposti`), `ricerca.py` (la rosa salvata nella cartella
della ricerca, S2), `selezione.py`, `cassaforte.py`, `sessione.py`, `schede.py`, `engine/vetrina_fabbrica.py`, il
notebook, `docs/00`, `81`, `82`, `CLAUDE.md` (ADA nel perimetro della fabbrica). Nuovo: `engine/fabbrica/rosa_lista.py`
(riusa i pezzi di `rosa.py` e `famiglie.famiglie`). Solo aggiunte: `engine/simboli.py` (la riga BINANCE_PERP_ADAUSDT,
da `load_markets`), `money_management.py` e `montecarlo.py` (colonne facoltative con ingresso, uscita e giorno: senza,
tutto come prima). Non cambiano: motore, `rosa.py`, `famiglie.py`, cataloghi, Lab, Grid Search. Le ricerche della
versione 4 restano su disco e nel conto.

**Collaudi.** Con una moneta: la rosa = la rosa del Lab al bit; il t del valutatore = `giudizio.t_stat` quando nessun
trade è a meno di H barre da un altro; il MM senza trade sovrapposti = oggi al bit. Due copie della stessa moneta =
stesso scarto e stesso t di una sola (rosa e valutatore); due monete indipendenti con lo stesso vantaggio piantato = t
circa 1,4 volte; prezzi × 10 = stessi numeri in ATR. MM: due trade aperti insieme su due monete, il secondo prende i
lotti dal capitale senza il primo e la leva somma le due posizioni; il Monte Carlo tiene insieme i trade dello stesso
giorno. Per ogni moneta i trade del valutatore = `MotoreVeloce.run` con i suoi costi e funding; una strategia = una riga
nel conto; nessuna barra di cassaforte letta prima della cella 5; la cella 2 con la rosa salvata = la rosa rifatta;
fermata e ripresa = corsa unica; il notebook intero due volte; suite completa prima della PR. Niente prove d'identità:
Lab e Grid Search non cambiano.

### §14.8 · Le scelte (decise da Mattia il 20/11)

- **S1 · I tempi: A.** Su M5 la ricerca dura più di 2 ore e si accetta, oltre la regola «nessun calcolo che chieda ore»
  (`docs/81` §4): la ricerca riprende se interrotta. Le prove per teoria restano 40.
- **S2 · La preparazione una volta: B.** La cella 1 salva la rosa nella cartella della ricerca, con l'impronta della
  config; la cella 2 la rilegge invece di rifarla (cambia §13.5, «nessun file nuovo»).

### §14.9 · Fatta (20/11): cosa c'è nel codice, collaudi, misura

**Codice** (ramo `fabbrica-piu-monete`), come §14.7: config versione 5 (`monete`, `ev_min` in ATR, `qualita_2` senza
`p_ev_neg_max`); `dati.carica_pezzi` su una lista e `dati.orologio` (il numero della barra = (ora − prima ora della lista)
/ durata della barra); `cache.MemoriaComune` (una cache per la lista, col tetto di oggi); `generatore.ControlloLista` (un
blocco degenere su una moneta esce per tutte); `rosa_lista.py` (nuovo); `valutatore.ValutatoreLista` e
`valutatore.t_sovrapposti`; la rosa salvata in `rosa.json` nella cartella della ricerca (S2); selezione e cassaforte sulla
lista, con la tabella per moneta; `sessione.py` (MM del Lab sulla tabella di tutte le monete, stress test a giorni
interi, verifica moneta per moneta); schede versione 2; `money_management.py` e `montecarlo.py` con le colonne facoltative
`ingresso`, `uscita`, `giorno` e `lotto_*` (senza, tutto come prima); BINANCE_PERP_ADAUSDT in `simboli.py`; il notebook.
La cartella di una lista è `dati/fabbrica/BINANCE_PERP_BTCUSDT+ETHUSDT+…_M15`; con una moneta quella di prima.

**Collaudi** (`test_fabbrica_monete.py`, nuovo, più le suite della fabbrica aggiornate): l'orologio (SOL più giovane
allineata per ora a BTC; una copia di BTC con barre tolte ha lo stesso orologio); una moneta: la rosa = la rosa del Lab
in ATR al bit, il t = `giudizio.t_stat` senza trade a meno di H barre, il MM senza trade sovrapposti = oggi al bit; due
copie della stessa moneta = stesso scarto e stesso t; due monete indipendenti con lo stesso vantaggio = t circa 1,4
volte; prezzi × 10 = stessi numeri in ATR; due trade aperti insieme, leva sommata, Monte Carlo a giorni interi; trade del
valutatore = `MotoreVeloce.run` per ogni moneta; una strategia = una riga nel conto; cassaforte avvelenata; cella 2 con
la rosa salvata = rosa rifatta; fermata e ripresa; 3 processi = 1; la cella 6 su due monete; il notebook intero due volte.

**Sui dati veri** (copia dei CSV del 20/11; nessuna ricerca, conto e studio veri non toccati): SOL perp dal 14/09/2020
07:00 sta sul numero 24.604 dell'orologio di BTC, e ognuna delle sue 216.825 barre ha lo stesso numero della barra di
BTC della stessa ora. BTC non ha barre mancanti nel pezzo di ricerca (124.048 su 124.048): l'identità con il Lab non
cambia per questo, e la rosa di BTC da sola è quella del Lab in ATR, al bit (9.030 righe, 3.010 trigger misurati, 7 long
e 10 short nella rosa).

**Tempi e memoria, M15, 5 monete** (BTC, ETH, XRP, SOL, ADA; pezzo di ricerca dal 02/01/2020 al 17/07/2023 04:00: BTC ed
ETH 124.048 barre, XRP 123.631, ADA 121.232, SOL 99.444): cella 1 9 minuti, di cui 7,2 di preparazione (valori degeneri
e rosa, una moneta alla volta, 3 processi per la rosa) e il resto lo scaricamento di ADA da zero; picco di memoria 3,8 GB
(processo principale e processi della rosa). Rosa: 3.035 trigger misurati, 9 long e 7 short nella ricerca (6 del
catalogo, 10 generati), 9.105 prove. Turno 1 1.488 teorie, turno 2 al massimo 4.350, al massimo 283.320 prove (tetto
290.000); la stima della cella 1 dice 46–85 minuti con 3 processi. Cella 2: la rosa si rilegge in 36 secondi (picco
0,9 GB). Il valutatore sulle 5 monete, in un processo, a cache fredda: 16,6 prove al secondo (12 teorie, 384 prove), un
processo arriva a 1,0 GB con 0,2 GB di cache; col tetto della cache (1,5 GB) un processo della ricerca sta sotto 2,5 GB,
circa 7 GB con 3 processi. A quella velocità fredda le 283.320 prove al massimo sarebbero circa 95 minuti con 3 processi:
il tempo vero si vede alla prima ricerca.

## §15 · La rosa al netto del costo di andata e ritorno (proposta del 22/11)

**Stato:** decisa da Mattia il 22/11 (§15.6: S1 = A, S2 = A, S3 = B, S4 = B; al posto del BH decide il test
individuale, §15.1 punto 5); codice sul ramo `rosa-netta-costi` (PR #125), con la misura rifatta col codice vero e i
tempi in §15.8. Regola nuova di Mattia del 22/11. §15.2–§15.4 sono la misura della proposta (con il BH): restano
com'erano, da leggere.

**Indice:** §15.1 La regola · §15.2 La misura · §15.3 Quanti trigger entrano · §15.4 Tempi della cella 1 · §15.5 Cosa
cambia nel notebook e nei file · §15.6 Le scelte (decise il 22/11) · §15.7 Dopo · §15.8 Fatta: codice, collaudi, misura

### §15.1 · La regola

**Nella rosa della fabbrica lo scarto di ogni evento è al netto del costo di andata e ritorno della sua moneta.**

1. L'evento resta quello di oggi: segnale alla barra i, ingresso all'Open di i+1, uscita al Close di i+H.
2. **Il costo dell'evento** = commissione taker × (prezzo d'ingresso + prezzo d'uscita) + un passo di prezzo (lo
   spread). È la formula del valutatore (`valutatore.netti`, le operazioni di `metriche.bp_per_trade`), con i costi della
   moneta dell'evento (`exchange.COMMISSIONI`, `passo_prezzo`). Il funding no: resta solo nel valutatore.
3. **In ATR:** il costo si divide per l'ATR al segnale, lo stesso dello scarto (giornaliero, 5 giornate chiuse).
4. **Scarto netto dell'evento** = verso × (rendimento − mercato della stessa ora della sua moneta) − costo. Il mercato
   della stessa ora resta lordo: è il riferimento, non un trade.
5. **Chi entra (Mattia, 22/11): decide il test individuale, come per le strategie.** Entra un trigger con **t netto ≥
   1,96** (la soglia del test individuale della config, `selezione.soglia_test(alfa)`, alfa 5%), scarto netto positivo
   in tutte e due le metà (S1), poi uno per famiglia e |rho| al massimo 0,3 con quelli già presi dello stesso lato,
   sulla serie lorda (S2), come oggi. **Il BH sparisce dalla rosa della fabbrica.** Ogni trigger misurato, per ogni
   orizzonte, resta nel conto, da leggere: la stessa filosofia delle strategie (decisione del 05/11, il conto non
   decide). Il t segue la regola di oggi (§14.2) sullo scarto netto: il costo entra nel contributo di ogni evento
   all'incertezza (`errore_sovrapposti` sull'orologio comune), come lo scarto.
6. **Long e short si misurano ognuno per sé:** al netto lo short non è più il long con il segno cambiato, perché paga
   anche lui il costo.
7. Una regola sola, da M1 a D1, su perpetual e spot (sullo spot la commissione è quella dello spot). **Nel Lab non
   cambia niente** (rosa e BH del Lab restano): con una moneta la rosa della fabbrica è quella del Lab al bit solo a
   costo zero e con il BH di prima (il collaudo di §15.8).

### §15.2 · La misura

Solo il pezzo di ricerca, in uno script fuori dal repo: le candele sono scaricate dall'exchange **fino alla fine del
pezzo di ricerca** (nessuna barra di selezione o cassaforte letta), con `exchange.scarica_storico` (solo `fetch_ohlcv`).
Nessuna ricerca, nessuna riga nel conto, studio non toccato. Config standard della cella 1 di oggi (ultima mezzanotte
chiusa 22/11/2026), 5 monete Binance perp, 3 processi per la rosa. Pezzo di ricerca dal 02/01/2020 al 18/07/2023:

| barre | BTC | ETH | XRP | SOL | ADA | totale |
|---|---|---|---|---|---|---|
| M15 | 124.146 | 124.146 | 123.729 | 99.542 | 121.330 | 592.893 |
| H1 | 31.037 | 31.037 | 30.933 | 24.886 | 30.333 | 148.226 |
| H4 | 7.759 | 7.759 | 7.733 | 6.222 | 7.583 | 37.056 |

**Collaudo della misura:** con costo zero la rosa nuova è la rosa di oggi al bit (H4, 7.965 righe: stessi scarti,
stessi t, stessa rosa). La colonna «oggi» qui sotto è il codice di oggi (`generatore.rosa_dei_trigger`) sullo stesso
pezzo.

**a) Il costo medio di andata e ritorno, per moneta** (media su tutte le barre usabili del pezzo; quasi uguale ai tre
orizzonti, qui a 16 barre):

| | BTC | ETH | XRP | SOL | ADA |
|---|---|---|---|---|---|
| M15, in ATR | 0,0232 | 0,0177 | 0,0204 | 0,0201 | 0,0216 |
| H1, in ATR | 0,0232 | 0,0177 | 0,0204 | 0,0200 | 0,0215 |
| H4, in ATR | 0,0232 | 0,0177 | 0,0205 | 0,0186 | 0,0213 |
| accanto, in bp (M15) | 10,1 | 10,2 | 12,6 | 19,1 | 15,0 |

Il costo è circa **0,02 ATR** su ogni moneta e ogni timeframe: l'ATR è giornaliero e il costo è per trade, quindi non
dipende dalla barra. Di commissione sono 10 bp (2 × 0,05%); il resto è il passo di prezzo, che pesa di più dove il
prezzo è basso (SOL, ADA, XRP). Per confronto, lo scarto lordo tipico di un trigger misurato (mediana del valore
assoluto) è:

| orizzonte | 4 barre | 16 barre | 32 barre |
|---|---|---|---|
| M15 | 0,0009 ATR | 0,0017 | 0,0024 |
| H1 | 0,0028 | 0,0061 | 0,0088 |
| H4 | 0,0129 | 0,0223 | 0,0307 |

### §15.3 · Quanti trigger entrano

**b) Oggi e con la regola nuova**, long / short:

| | M15 oggi | M15 nuova | H1 oggi | H1 nuova | H4 oggi | H4 nuova |
|---|---|---|---|---|---|---|
| misurati (trigger × lato) | 3.035 | 3.035 | 2.852 | 2.852 | 2.655 | 2.655 |
| candidate a 4 barre | 217 / 64 | 0 / 0 | 3 / 0 | 0 / 0 | 20 / 26 | 0 / 0 |
| candidate a 16 barre | 84 / 13 | 0 / 0 | 18 / 33 | 0 / 0 | 1 / 0 | 0 / 0 |
| candidate a 32 barre | 15 / 2 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| nella rosa a 4 / 16 / 32, long | 7 / 3 / 1 | 0 | 1 / 2 / 0 | 0 | 2 / 1 / 0 | 0 |
| nella rosa a 4 / 16 / 32, short | 6 / 2 / 1 | 0 | 0 / 2 / 0 | 0 | 1 / 0 / 0 | 0 |
| **entrano** long + short | **9 + 6** | **0 + 0** | **3 + 2** | **0 + 0** | **3 + 1** | **0 + 0** |
| teorie turno 1 / prove al massimo | 1.395 / 279.600 | — | 465 / 242.400 | — | 360 / 232.200 | — |

Con la regola nuova **nessun trigger entra**, su nessun timeframe: oggi la cella 1 si fermerebbe con «non resta un
trigger» (§15.6, S3). Il 9 + 7 di §14.9 su M15 era su un pezzo più corto di un giorno (124.048 barre di BTC); sullo
stesso pezzo di qui il codice di oggi dà 9 + 6. Al netto, per orizzonte (4 / 16 / 32 barre):

| | M15 | H1 | H4 |
|---|---|---|---|
| righe con scarto netto > 0 | 4 / 20 / 27 su 3.035 | 84 / 241 / 305 su 2.852 | 500 / 699 / 842 su 2.655 |
| righe con t netto > 1,96 | 0 / 0 / 0 | 0 / 12 / 1 | 24 / 30 / 36 |
| il t netto più alto | 1,57 (G0008_P75_SU long, 16 barre, 839 eventi) | 2,36 (E22 long, 16 barre, 2.083 eventi) | 3,62 (G0072_ZERO_SU long, 16 barre, 207 eventi) |

Il BH al 20% su circa 2.700–3.000 misurati per orizzonte chiede al primo trigger un t di circa 3,8: oggi lo passano i
trigger con t lordo alto, che trascinano anche gli altri nella lista; al netto i t scendono tutti e nessuno arriva
alla soglia del primo.

**c) I trigger che entrano con la regola nuova:** nessuno. Per vedere come cambia la misura, ecco quelli che entrano
oggi, con scarto lordo e netto (ATR), t lordo e netto ed eventi; nessuno è nella rosa nuova.

| tf | trigger | lato | orizzonte | eventi | scarto lordo | scarto netto | t lordo | t netto |
|---|---|---|---|---|---|---|---|---|
| H4 | G0004_P75_SU | long | 4 | 391 | 0,1426 | 0,1198 | 3,37 | 2,84 |
| H4 | G0017_P90_GIU | long | 4 | 3.058 | 0,0389 | 0,0188 | 3,07 | 1,48 |
| H4 | G0072_ZERO_SU | long | 16 | 207 | 0,4234 | 0,3998 | 3,83 | 3,62 |
| H4 | G0069_P25_GIU | short | 4 | 2.679 | 0,0567 | 0,0374 | 4,02 | 2,65 |
| H1 | G0062_P90_SU | long | 4 | 4.300 | 0,0317 | 0,0108 | 3,99 | 1,36 |
| H1 | G0009_ZERO_GIU | long | 16 | 1.825 | 0,0620 | 0,0403 | 3,16 | 2,06 |
| H1 | G0062_P75_SU | long | 16 | 7.176 | 0,0391 | 0,0186 | 4,31 | 2,06 |
| H1 | G0016_P75_GIU | short | 16 | 748 | 0,0601 | 0,0402 | 2,74 | 1,83 |
| H1 | G0030_P50_GIU | short | 16 | 7.092 | 0,0348 | 0,0149 | 4,11 | 1,76 |
| M15 | G0058_ZERO_GIU | long | 4 | 960 | 0,0184 | −0,0057 | 3,09 | −0,97 |
| M15 | E39 | long | 4 | 3.078 | 0,0066 | −0,0140 | 2,10 | −4,47 |
| M15 | G0044_P25_SU | long | 4 | 4.637 | 0,0068 | −0,0128 | 2,55 | −4,84 |
| M15 | G0048_P25_GIU | long | 4 | 3.952 | 0,0064 | −0,0143 | 2,21 | −4,94 |
| M15 | G0072_P10_SU | long | 4 | 4.055 | 0,0057 | −0,0137 | 2,12 | −5,05 |
| M15 | G0048_P75_GIU | long | 4 | 4.049 | 0,0069 | −0,0145 | 2,49 | −5,18 |
| M15 | G0080_P90_SU | long | 4 | 40.420 | 0,0062 | −0,0150 | 5,18 | −12,55 |
| M15 | G0058_ZERO_GIU | long | 16 | 960 | 0,0349 | 0,0108 | 2,81 | 0,87 |
| M15 | E36 | long | 16 | 3.120 | 0,0201 | −0,0006 | 3,17 | −0,10 |
| M15 | E21 | long | 16 | 45.752 | 0,0096 | −0,0113 | 5,14 | −6,04 |
| M15 | E21 | long | 32 | 45.747 | 0,0145 | −0,0064 | 4,63 | −2,06 |
| M15 | E36 | short | 4 | 3.016 | 0,0094 | −0,0110 | 2,46 | −2,87 |
| M15 | E39 | short | 4 | 3.036 | 0,0066 | −0,0138 | 2,08 | −4,35 |
| M15 | G0016_P90_GIU | short | 4 | 2.847 | 0,0073 | −0,0145 | 2,45 | −4,85 |
| M15 | G0005_ZERO_SU | short | 4 | 7.229 | 0,0055 | −0,0150 | 2,50 | −6,73 |
| M15 | G0056_P90_GIU | short | 4 | 7.499 | 0,0050 | −0,0153 | 2,69 | −8,28 |
| M15 | G0088_P75_SU | short | 4 | 94.045 | 0,0024 | −0,0182 | 4,49 | −34,06 |
| M15 | E36 | short | 16 | 3.016 | 0,0262 | 0,0057 | 4,04 | 0,88 |
| M15 | G0005_ZERO_SU | short | 16 | 7.229 | 0,0153 | −0,0052 | 3,51 | −1,19 |
| M15 | G0005_ZERO_SU | short | 32 | 7.229 | 0,0227 | 0,0021 | 3,51 | 0,33 |

I numeri sono collaudo della regola, non un verdetto (`docs/00`).

### §15.4 · Tempi della cella 1

Misurati nello script, con gli stessi passi della cella 1 (3 processi per la rosa):

| | H4 | H1 | M15 (riferimento) |
|---|---|---|---|
| lettura e indicatori | 2,5 s | 8,6 s | 34 s |
| valori degeneri e segnali, una moneta alla volta | 34 s | 90 s | 314 s |
| rosa oggi | 13 s | 21 s | 76 s |
| rosa nuova | 15 s | 32 s | 128 s |
| **preparazione, oggi → nuova** | **49 → 51 s** | **2,0 → 2,2 min** | **7,0 → 7,9 min** |

La rosa nuova costa da 1,1 a 1,7 volte quella di oggi perché long e short si misurano ognuno per sé (§15.1 punto 6).
In più, la prima volta, lo scaricamento dei dati che mancano: sul Drive non ci sono ancora H1 di SOL e ADA né H4 di
ETH, XRP, SOL e ADA; fino al 2023 una moneta ha preso 8–12 s su H1 e 3–4 s su H4, fino a oggi circa il doppio. Dalla
seconda volta pochi secondi. La cella 2 rilegge la rosa salvata (S2 di §14.8): nessun cambio.

### §15.5 · Cosa cambia nel notebook e nei file

**Notebook** (solo markdown, le celle restano una chiamata):
- **Glossario, Rosa dei trigger:** «…entra nella ricerca solo se guadagna più del mercato alla stessa ora della sua
  moneta **al netto del costo di andata e ritorno (commissione e spread; il funding no)**, in tutte e due le metà dei
  dati, con un t netto di almeno 1,96 (la soglia del test individuale)…». **Costo:** «…Tutti i numeri sono già al
  netto, anche nella rosa.»
- **1 Configura, «Come leggere»:** una riga in più, il costo di andata e ritorno di ogni moneta (per esempio «BTC 0,023
  ATR, 10 bp»); l'esempio della rosa con la misura di §15.8; se nessun trigger entra, la riga di S3 e lo stop.
- **2–7:** nessun cambio.

**File.** Non additivi, dichiarati:
- `engine/fabbrica/rosa_lista.py`: `base_moneta` riceve i costi della moneta (commissione e passo) e tiene il costo di
  ogni barra in ATR; `_misura` toglie il costo da ogni evento (scarto, contributo al t, due metà); long e short misurati
  ognuno per sé, con i pezzi comuni ai due versi calcolati una volta (`_opposto` non serve più); `misura_rosa` sceglie le
  candidate con t netto ≥ 1,96 e due metà (niente BH; le colonne `p` e `bh` escono, entra `costo_atr`).
- `engine/fabbrica/generatore.py`: `rosa_dei_trigger` passa la soglia del test individuale; la tabella ha la colonna
  `costo_atr` (il costo medio dei suoi eventi: lordo = netto + costo).
- `engine/fabbrica/ricerca.py`: `prepara` prende i costi di ogni moneta (`pezzi[m].costi("ricerca")`, già usati dal
  valutatore) prima della rosa; se nessun trigger entra si ferma con la rosa misurata in mano (S3, S4);
  `scrivi_rosa` scrive anche le prove della rosa nel conto, una volta (S4): la chiamano la cella 1 e `lancia`.
- `engine/fabbrica/config.py`: **versione 6**; il campo `rosa` perde `q` (il BH non c'è più; la soglia è quella del
  test individuale, `test_individuale.alfa`, già nella config). Le ricerche della 5 restano su disco e nel conto, le
  celle 4–7 su una di esse dicono di rilanciare la 2, come oggi.
- `engine/vetrina_fabbrica.py`: la riga dei costi alla cella 1 e il caso di S3. `schede.py`: «La rosa dei trigger»
  dice «al netto del costo di andata e ritorno, t netto ≥ 1,96».
- Il notebook (markdown), `docs/00`, `docs/81_FABBRICA_STRATEGIE.md` (§2 e §3 punto 3), `docs/82`.

Non cambiano: `engine/rosa.py`, il motore, il valutatore, selezione, cassaforte, MM, i cataloghi, Lab e Grid Search.

**Collaudi:** con costo zero e il BH di prima la rosa nuova = la rosa di oggi (del Lab) al bit; la soglia 1,96 al posto
del BH su un caso costruito; long e short pagano entrambi il costo (un costo costante noto c → scarto netto = lordo − c,
long e short); S3 (la riga e lo stop) e S4 (prove nel conto già alla cella 1, una volta sola, anche quando si ferma);
nessuna barra di cassaforte letta; due copie della stessa moneta = stesso scarto netto e stesso t; prezzi × 10 = stessi
numeri in ATR. `test_fabbrica_generatore.py` e le altre suite della fabbrica aggiornate (versione 6). Prima della PR
la suite completa; niente prove d'identità (Lab e Grid Search non cambiano).

### §15.6 · Le scelte (decise da Mattia il 22/11)

**S1 = A, S2 = A, S3 = B, S4 = B**, i consigli qui sotto. In più, al posto del BH decide il test individuale (§15.1
punto 5). Il testo delle scelte resta com'era.

- **S1 · Le due metà al netto.** A: sì, ogni metà deve avere lo scarto netto positivo (come misurato qui). B: le metà
  restano lorde. *Consiglio:* **A**: la regola dice «ogni evento al netto», una strada sola.
- **S2 · rho sulla serie lorda.** A: rho fra due trigger dello stesso lato resta sulla serie giornaliera lorda (come
  misurato qui). B: sulla netta. *Consiglio:* **A**: rho misura se due trigger si somigliano, non quanto guadagnano;
  sulla netta il costo, uguale per tutti, farebbe sembrare simili due trigger che scattano negli stessi giorni.
- **S3 · Cosa vede Mattia quando nessun trigger entra** (il caso misurato su M15, H1 e H4). A: il messaggio di oggi,
  «nessun trigger è nella rosa… (non resta un trigger)». B: prima del messaggio la riga della rosa e i costi, per
  esempio «Rosa dei trigger: 3.035 misurati → nella ricerca 0. Costo di andata e ritorno: BTC 0,023 ATR (10 bp), ETH
  0,018 (10 bp)…; il t netto più alto è 1,57». *Consiglio:* **B**: una riga sola che dice perché la cella si ferma.
- **S4 · Le prove della rosa quando la cella 1 si ferma.** Oggi le righe della rosa si scrivono nel conto alla cella 2:
  se la cella 1 si ferma, i trigger misurati non entrano nel conto. A: come oggi. B: le righe della rosa si scrivono
  alla cella 1, sempre, una volta per config (mai due, come oggi). *Consiglio:* **B**: «ogni trigger misurato è una
  prova» senza eccezioni, e una prova conta da quando se ne vede il risultato (`docs/00`); con S3 = B il risultato si
  vede alla cella 1. Cambia anche `ricerca.lancia` (non scrive più le righe della rosa).

### §15.7 · Dopo (Mattia, 22/11): la rosa nelle 8 situazioni dell'atlante

Ultimo passo in scaletta, **nessun codice ora**. La rosa si misura anche dentro le 8 situazioni dell'atlante (4 di
volatilità × tendenza, 4 sessioni), al netto dei costi; un trigger entra insieme al filtro della sua situazione. Prima
una misura in sola lettura, poi decide Mattia.

### §15.8 · Fatta (22/11): codice, collaudi, misura

**Codice** (ramo `rosa-netta-costi`, PR #125), alla lettera di §15.1 e §15.5: `rosa_lista.base_moneta` riceve
commissione e passo e tiene il costo di ogni barra in ATR (e il costo medio, in ATR e in bp); `rosa_lista.misura_trigger`
misura ogni trigger al netto, long e short ognuno per sé (eventi, pesi delle fasce, contributi delle barre e serie
lorda di rho calcolati una volta per maschera; la serie per giorno con la stessa somma di pandas, in numba, al bit);
`rosa_lista.scegli_rosa` (famiglie e rho, con il test che le si passa) e `misura_rosa` (test = t netto ≥ 1,96, la soglia
di `test_individuale.alfa`); `generatore.rosa_dei_trigger` (colonna `costo_atr`); `ricerca.prepara` (costi prima della
rosa, `NessunTrigger` con la rosa in mano), `ricerca.scrivi_prove_rosa` e `scrivi_rosa` (S4), `lancia`; config versione 6
(`rosa` senza `q`); `vetrina_fabbrica.configura` (riga dei costi, S3, S4); `schede.py`; il notebook (markdown). Lab,
Grid Search, `engine/rosa.py` e il motore non cambiano.

**Collaudi** (`test_fabbrica_monete.py`, `test_fabbrica_generatore.py`, `test_vetrina_fabbrica.py`, `test_fabbrica_dati.py`,
`test_fabbrica_blocchi.py`): con costo zero e il BH di prima la rosa nuova = la rosa del Lab (quella di prima) al bit,
colonna per colonna, anche chi entra; la soglia 1,96 al posto del BH su un caso costruito (300 trigger: entra chi ha
t ≥ 1,96 e le due metà; T0 con t 2,10 e T4 con 1,96 entrano, col BH sarebbero rimasti fuori); un costo costante c →
scarto netto = lordo − c sul long e sullo short, il t netto scende su tutti e due; a costo zero lo short di un generato
è il long col segno cambiato, al bit; la serie per giorno = quella di pandas al bit; due copie della stessa moneta =
stesso scarto netto e stesso t; prezzi × 10 = stessi numeri in ATR (con la commissione; il passo no, non è in
proporzione al prezzo); S3 (la riga e lo stop) e S4 (prove della rosa nel conto alla cella 1, anche quando si ferma, una
volta sola; la cella 2 e `lancia` non le riscrivono); cassaforte avvelenata = ricerca identica (nessuna barra letta).
**Sui dati veri** (M15, 5 monete, pezzo di ricerca): a costo zero e con il BH la rosa nuova è quella del codice di
prima al bit (9.105 righe, rho compreso).

**La misura col codice vero** (22/11 sera). `ricerca.prepara`, la stessa strada della cella 1, sui soli pezzi di ricerca
di §15.2 (le stesse candele, fino al 18/07/2023: nessuna barra di selezione o cassaforte letta), config standard, 5
monete Binance perp, 3 processi. Nessuna ricerca, nessuna riga nel conto, studio non toccato.

| | M15 | H1 | H4 |
|---|---|---|---|
| trigger misurati (trigger × lato) / prove della rosa | 3.035 / 9.105 | 2.852 / 8.556 | 2.655 / 7.965 |
| t netto ≥ 1,96 a 4 / 16 / 32 barre, long | 0 / 0 / 0 | 0 / 10 / 0 | 18 / 19 / 13 |
| t netto ≥ 1,96 a 4 / 16 / 32 barre, short | 0 / 0 / 0 | 0 / 2 / 1 | 6 / 11 / 23 |
| candidate (anche le due metà), long / short | 0 / 0 | 10 / 3 | 50 / 37 |
| nella rosa a 4 / 16 / 32 barre, long | 0 / 0 / 0 | 0 / 2 / 0 | 1 / 4 / 4 |
| nella rosa a 4 / 16 / 32 barre, short | 0 / 0 / 0 | 0 / 1 / 1 | 1 / 4 / 5 |
| **entrano** long + short (del catalogo) | **0 + 0**: la cella 1 si ferma | **2 + 2** (1: E22) | **8 + 8** (1: E29) |
| filtri per lato | — | 30 | 29 |
| teorie turno 1 / turno 2 al massimo | — | 372 / 4.350 | 1.440 / 4.200 |
| prove al massimo / tetto | — | 238.680 / 240.000 | 275.400 / 280.000 |
| ricerca, stima della cella 1 (3 processi) | — | 10–18 minuti | 3–5 minuti |
| oggi (§15.3, con il BH): entrano / teorie turno 1 | 9 + 6 / 1.395 | 3 + 2 / 465 | 3 + 1 / 360 |

**Chi entra** (t netto all'orizzonte in cui è nella rosa; scarto e costo in ATR):

| tf | trigger | lato | nella rosa a | eventi | scarto netto | costo | t netto | regola |
|---|---|---|---|---|---|---|---|---|
| H1 | E22 | long | 16 | 2.083 | 0,0556 | 0,0208 | 2,36 | rottura del range asiatico |
| H1 | G0009_ZERO_GIU | long | 16 | 1.825 | 0,0403 | 0,0217 | 2,06 | min(sv, 5) attraversa lo zero verso il basso |
| H1 | G0071_P10_GIU | short | 16 | 1.547 | 0,0431 | 0,0202 | 1,99 | corr(v, sv, 50) attraversa il suo 10° percentile verso il basso |
| H1 | G0044_P10_SU | short | 32 | 1.092 | 0,0951 | 0,0187 | 2,20 | corr(ar, sv, 200) attraversa il suo 10° percentile verso l'alto |
| H4 | G0004_P75_SU | long | 4 | 391 | 0,1198 | 0,0228 | 2,84 | media(sv, 200) attraversa il suo 75° percentile verso l'alto |
| H4 | E29 | long | 16 | 604 | 0,2099 | 0,0220 | 2,00 | rilascio dello squeeze |
| H4 | G0009_ZERO_GIU | long | 16 | 428 | 0,1497 | 0,0215 | 2,21 | min(sv, 5) attraversa lo zero verso il basso |
| H4 | G0051_P90_SU | long | 16 | 365 | 0,3055 | 0,0220 | 2,60 | corr(rng, sv, 50) attraversa il suo 90° percentile verso l'alto |
| H4 | G0072_ZERO_SU | long | 16, 32 | 207 | 0,3998 | 0,0236 | 3,62 | corr(v, sv, 200) attraversa lo zero verso l'alto |
| H4 | G0003_P90_SU | long | 32 | 466 | 0,4580 | 0,0201 | 2,51 | media(sv, 50) attraversa il suo 90° percentile verso l'alto |
| H4 | G0044_P50_SU | long | 32 | 274 | 0,4382 | 0,0204 | 2,28 | corr(ar, sv, 200) attraversa il suo 50° percentile verso l'alto |
| H4 | G0068_P75_SU | long | 32 | 321 | 0,3503 | 0,0221 | 2,56 | corr(corpo, sv, 200) attraversa il suo 75° percentile verso l'alto |
| H4 | G0072_P25_GIU | short | 4, 16, 32 | 332 | 0,0965 | 0,0201 | 2,82 | corr(v, sv, 200) attraversa il suo 25° percentile verso il basso |
| H4 | G0002_P10_SU | short | 16 | 852 | 0,1315 | 0,0179 | 2,01 | media(sv, 14) attraversa il suo 10° percentile verso l'alto |
| H4 | G0004_P25_SU | short | 16 | 486 | 0,1473 | 0,0211 | 2,07 | media(sv, 200) attraversa il suo 25° percentile verso l'alto |
| H4 | G0060_P10_SU | short | 16 | 307 | 0,2066 | 0,0196 | 2,02 | corr(pos, sv, 200) attraversa il suo 10° percentile verso l'alto |
| H4 | G0002_P10_GIU | short | 32 | 852 | 0,2735 | 0,0188 | 2,55 | media(sv, 14) attraversa il suo 10° percentile verso il basso |
| H4 | G0060_P10_GIU | short | 32 | 308 | 0,3817 | 0,0196 | 2,51 | corr(pos, sv, 200) attraversa il suo 10° percentile verso il basso |
| H4 | G0064_P50_GIU | short | 32 | 397 | 0,3527 | 0,0217 | 2,32 | corr(corpo, v, 200) attraversa il suo 50° percentile verso il basso |
| H4 | G0110_ZERO_SU | short | 32 | 1.248 | 0,1265 | 0,0186 | 2,05 | corpo − v attraversa lo zero verso l'alto |

(Con più orizzonti, i numeri sono quelli del primo; i percentili sono sulle ultime 500 barre, barra esclusa.) Su M15 il t netto più alto è 1,57 (G0008_P75_SU long, 16 barre, 839 eventi):
la cella 1 lo dice e si ferma; le 9.105 prove della rosa sono nel conto. Costo medio di andata e ritorno per moneta
(tutti gli eventi possibili, i tre orizzonti): BTC 0,023 ATR (10 bp), ETH 0,018 (10 bp), XRP 0,020 (13 bp), SOL 0,020
(19 bp), ADA 0,022 (15 bp), quasi uguale sui tre timeframe. I numeri sono collaudo della regola, non un verdetto
(`docs/00`).

**Tempi della cella 1** (la preparazione: indicatori, valori degeneri, segnali e rosa; dati già sul disco; un processo
più 3 per la rosa), codice di oggi → codice nuovo, sugli stessi pezzi:

| | M15 | H1 | H4 |
|---|---|---|---|
| preparazione, oggi → nuova | 431 → 416 s (7,2 → 6,9 min) | 110 → 113 s | 51 → 56 s |
| di cui la rosa (5 monete, 3 processi), oggi → nuova | 75 → 71 s | — | — |

Su M15 la cella 1 è più veloce di oggi, anche se long e short si misurano ognuno per sé: i pezzi comuni ai due versi si
calcolano una volta, i pesi delle fasce si leggono con indici più piccoli e la serie per giorno di rho si somma in numba
(prima un `groupby` di pandas per ogni trigger). Su H1 è uguale. Su H4 costa circa 5 secondi in più: il tempo sta in
`rosa._gruppo` (il codice del Lab, non toccato), che calcola rho fra ogni trigger misurato e i membri della rosa dello
stesso lato; con la regola nuova su H4 i membri sono 16 invece di 4, e i confronti crescono. Si può accorciare (una rho
più veloce in `_gruppo`, stessi numeri): è un lavoro a parte, da decidere.

## §16 · Uscite sui valori standard e gemello a ingresso casuale (proposta del 28/11)

**Stato:** decisa da Mattia il 29/11 (§16.8: D1 = A, D2 = A, D3 = A, D4 = A, G1 = B, G2 = 50, G3 = A, i consigli).
Un ramo solo per A e B (`uscite-standard-gemello`, PR #126), con due commit separati: prima A, poi B. Cosa c'è nel
codice, i collaudi e i tempi misurati sui collaudi sono in §16.10. Due parti: **A** (le uscite sul valore standard)
cambia la ricerca; **B** (il gemello a ingresso casuale) si legge soltanto, non decide niente e non entra nel conto
delle prove. Il testo della proposta (§16.1–§16.7) resta com'era.

**Indice:** §16.1 Da dove si parte · §16.2 A · La regola · §16.3 A · Teorie, prove e tempi su H4 · §16.4 A · Notebook,
file, collaudi · §16.5 B · La regola · §16.6 B · La misura sulla strategia 1 · §16.7 B · Notebook, file, tempo, collaudi
· §16.8 Le scelte (decise il 29/11) · §16.9 Visto a parte · §16.10 Fatta

**In due frasi.**
- **A:** ogni uscita sta sul valore standard delle uscite consigliate del Lab: dura quanto l'orizzonte a cui il suo
  trigger è entrato nella rosa, stop al 90° percentile, niente target; si muove del 15% solo nell'altopiano.
- **B:** accanto a ogni strategia, le stesse uscite con il trigger sostituito da ingressi a caso, 50 volte: si legge
  quante volte il caso fa meglio.

### §16.1 · Da dove si parte

Primo giro su H4, 5 monete Binance perp (BTC, ETH, XRP, SOL, ADA), ricerca `20261128_914eddf916b9`, config versione 6.
L'imbuto: 14 trigger nella rosa → 150 teorie allo zoom → 108 reggono l'altopiano → 3 passano la selezione → 1 scelta →
in cassaforte t 1,67 (non passa). Fra le 105 scartate la correlazione fra il t di ricerca e quello di selezione è
−0,38, e 100 scartate su 105 sono long. Sono numeri di collaudo, non un verdetto (`docs/00`).

Dai file della ricerca (letti in sola lettura, senza la cassaforte):

| fase | prove | quanto dura (dall'ora dei file) |
|---|---|---|
| rosa (cella 1) | 7.965 | — |
| preparazione della cella 2 (rosa riletta) | — | circa 3 s |
| turno 1: 1.260 teorie × 16 punti | 20.160 | circa 39 s |
| turno 2: 3.682 teorie × 16 punti | 58.912 | circa 83 s |
| zoom (3 giri) e altopiano | 7.500 + 312 | circa 18 s |
| selezione | 108 | circa 7 s |
| **cella 2 intera** (3 processi) | **94.957** con la rosa | **150 s (2,5 minuti)** |

Due fatti che contano per A:
- **Le uscite sono molto più corte dell'orizzonte della rosa.** I trigger sono entrati nella rosa a 4, 16 o 32 barre
  (su H4 da 16 ore a 5,3 giorni); le 108 strategie dell'altopiano tengono il trade **1 o 2 barre** (4 o 8 ore: 98 a 2
  barre, 10 a 1). La strategia 1 (G0072_ZERO_SU, nella rosa a 16 e 32 barre) esce dopo 2 barre. Oggi su H4 le durate
  della griglia sono solo 1 e 2 barre (1, 2, 4, 8 ore arrotondate alla barra).
- **Lo stop è tarato fine dallo zoom:** fra le 108 ci sono 16 percentili diversi, da 77 a 95; il target è acceso in 71.

### §16.2 · A · La regola

**Le uscite non si ottimizzano più.** Ogni uscita ha i suoi numeri fermi sul valore standard, come i quattro blocchi di
§12; la ricerca prova tutte le teorie (trigger e filtri) come oggi, e per ogni teoria solo i valori standard. Una
precisazione: già oggi trigger e filtri non li sceglie il genetico, ma il passo 1 che prova **tutte** le teorie nei due
turni; il genetico (o la griglia) serviva solo a cercare i numeri delle uscite, e con A non c'è più niente da cercare.

**I valori standard, in barre, gli stessi su ogni timeframe** (sono le uscite consigliate del Lab, schermata 4, `docs/00`
«barre = H, stop 90, target spento»):

| parametro | valore standard | perché |
|---|---|---|
| durata | **l'orizzonte della rosa** a cui il trigger è entrato: 4, 16 o 32 barre; se è entrato a più orizzonti, si provano tutti (da 1 a 3 punti per teoria) | la rosa ha fatto entrare il trigger perché guadagna, al netto dei costi, in H barre: il trade dura le stesse H barre. È la regola del Lab, «barre = H». Nessun numero scelto a parte (D1) |
| stop | **90° percentile** delle escursioni sfavorevoli di H barre | lo stop del Lab: uno stop di emergenza, toccato solo dai trade che vanno peggio del 90% dei trade recenti della stessa durata; il trade esce quasi sempre a tempo |
| target | **spento** | il target del Lab: un target taglia la coda buona, e la rosa ha misurato l'intero orizzonte |
| finestra dello stop | **500 barre** (le escursioni recenti da cui si prende il percentile) | la finestra del Lab (`soglie_adattive`, `finestra=500`); su M15 sono le 125 ore di oggi, uguali; su H4 oggi sono 31 barre, poche per stimare un 90° percentile (D4) |
| regola d'uscita | X0 (nessuna), X3 (MACD sotto la signal), X1 (svolta del ciclo), come oggi | non ha numeri |

In tempo, secondo il timeframe (la rosa usa già queste barre dal 20/11, §13: l'uscita la segue):

| durata | M5 | M15 | H1 | H4 |
|---|---|---|---|---|
| 4 barre | 20 min | 1 ora | 4 ore | 16 ore |
| 16 barre | 1 h 20 | 4 ore | 16 ore | 2,7 giorni |
| 32 barre | 2 h 40 | 8 ore | 32 ore | 5,3 giorni |

Su M15 sono esattamente le 1, 4 e 8 ore di `docs/77`. È un cambio di regola dichiarato: in `docs/81` §4 «le uscite
restano in ore» diventa «anche le uscite in barre», come §12 (D5 = A) per i quattro blocchi.

**Cosa cambia, passo per passo.**
- **Passo 1, turno 1 e turno 2:** ogni teoria ha da 1 a 3 punti (uno per orizzonte della rosa del suo trigger): griglia
  completa, mai il genetico. Le teorie sono le stesse di oggi; scelta e conto dei due turni come oggi.
- **Zoom:** non c'è più niente da cercare (tutti i numeri sono fermi). Lo propongo **tolto** dalla pipeline e dalla
  config (D3): dopo i due turni le 150 teorie migliori vanno direttamente all'altopiano.
- **Altopiano:** per ogni candidata (fino a 3, come oggi) si muove un numero alla volta. Durata **±15%** alla barra più
  vicina, almeno una barra (4 → 3 e 5; 16 → 14 e 18; 32 → 27 e 37); stop **90 → 80 e 95**, i valori vicini della
  griglia di oggi, come in §12.3 (D2); il target non ha vicini; RSI, Donchian, ADX e ATR relativo come in §12. Per le
  uscite sono al massimo 4 vicini per candidata; soglie dell'altopiano (0,7, 0,4, EV > 0) e tetto di 60 prove come
  oggi.
- **Selezione, cassaforte, money management, stress test, schede:** come oggi, con i numeri standard.

Con A **si toglie l'adattamento delle uscite** (i 16 punti per teoria e lo zoom: circa il 91% delle prove sulle
strategie di questa ricerca, §16.3); **non si tocca la scelta dei filtri**: il turno 2 sceglie ancora fra circa 3.700 teorie per il t
(§16.9).

### §16.3 · A · Teorie, prove e tempi su H4

Calcolati sulla ricerca di §16.1 (stessa rosa, stessi filtri: 29 per lato, 3 uscite), **non lanciati**. Nella rosa: 14
trigger × lato, 18 coppie trigger × orizzonte (long: G0072_ZERO_SU a 16 e 32 barre, gli altri 7 a un orizzonte; short:
G0072_P25_GIU a 4, 16 e 32, G0060_P10_SU a 16 e 32, gli altri 4 a uno).

| | oggi (misurato) | con A (calcolato) |
|---|---|---|
| teorie del turno 1 | 1.260 | 1.260 |
| punti per teoria | 16 (2 durate × 4 stop × 2 target) | da 1 a 3 (in media 18 / 14 = 1,29) |
| prove del turno 1 | 20.160 | **1.620** (18 coppie × 30 filtri o nessuno × 3 uscite) |
| teorie del turno 2 (al massimo) | 3.682 (4.200) | circa 3.700 (4.200) |
| prove del turno 2 | 58.912 | **circa 4.700** (al massimo 12.600) |
| zoom | 7.500 | **0** (tolto) |
| altopiano | 312 | da circa 600 a circa 1.500 |
| selezione | 108 | al massimo 150 |
| **prove alla fine della cella 2** (rosa compresa) | **94.957** | **circa 15.000** (da 14.900 a 16.000) |
| di cui sulle strategie (senza la rosa) | 86.992 | circa 7.000–8.000 |
| **prove al massimo** (`budget_massimo`) / tetto | **268.200 / 270.000** | **25.680 / 30.000** |

Il massimo con A: (teorie del turno 1 + teorie del turno 2 al massimo) × 3 punti + 150 teorie × 60 prove
dell'altopiano + 2 × 150 (selezione e cassaforte) = (1.260 + 4.200) × 3 + 9.000 + 300. Oggi c'era in più lo zoom (150 ×
3 giri × 90 = 40.500) e 40 prove per teoria al posto di 3.

**Il tempo della cella 2**, oggi e con A (3 processi):

| fase | oggi | con A (stima) |
|---|---|---|
| preparazione (rosa riletta) | circa 3 s | circa 3 s |
| turno 1 | circa 39 s | da 6 a 23 s |
| turno 2 | circa 83 s | da 10 a 60 s |
| zoom e altopiano → solo altopiano | circa 18 s | circa 5 s |
| selezione | circa 7 s | circa 7 s |
| **cella 2 intera** | **2,5 minuti** | **da 0,5 a 1,6 minuti** |

Da dove viene la forchetta. Il calcolo di una teoria, misurato su 300 teorie del turno 1 di questa ricerca (strategie
già provate e già nel conto, un processo, si sono guardati solo i tempi): **25 ms con 16 punti, 3,6 ms con un punto**,
7 volte meno. Ma nella ricerca vera il turno 2 ha preso 22,5 ms per teoria con 3 processi, cioè circa 14 ms per teoria
in più del calcolo: è il lavoro del processo principale per ogni teoria finita (scrivere i due file sul Drive,
l'avanzamento); non l'ho misurato a parte sul Drive (sul disco del PC la scrittura costa 1 ms). Se quella parte va con
le prove, la cella 2 scende a circa mezzo minuto; se va con le teorie, che restano le stesse, a circa 1,6 minuti. Il
tempo vero si vede alla prima ricerca, e il suo numero va in `RICERCHE_VERE` (come D6 di §12).

Su M15 e M5 il guadagno è più grande: lo zoom delle uscite era la parte lenta (§12.6: 70 dei 95 minuti su XRP M5, per
le soglie adattive al passo fine) e con A sparisce; con A le soglie da calcolare sono poche (3 durate × 3 percentili,
più i vicini).

### §16.4 · A · Notebook, file, collaudi

**Notebook** (solo markdown; le celle restano una chiamata):
- **Glossario:** *Valore standard* si allarga alle uscite («…e i numeri delle uscite: durata = l'orizzonte della rosa del
  trigger, stop al 90° percentile, niente target; si spostano del 15% solo nell'altopiano»); la voce *Zoom* esce.
- **1 Configura:** «Come leggere» con le prove nuove (per esempio «teorie del turno 1: 1.260, prove al massimo 25.680»).
- **2 La ricerca:** le fasi diventano turno 1, turno 2, altopiano. **3 L'imbuto:** la riga «zoom: teorie» diventa
  «altopiano: teorie».
- **4–7:** la regola in parole con i numeri standard, per esempio «esce dopo 16 barre (2,7 giorni) o allo stop del 90°
  percentile».

**File.** Non additivi, dichiarati:
- `engine/fabbrica/blocchi.py`: le uscite hanno il valore standard (stop 90, target spento, finestra dello stop 500
  barre) al posto di `GRIGLIE_USCITA`; la durata in barre.
- `engine/fabbrica/generatore.py`: `SpazioTeoria` dà alla durata dell'uscita gli orizzonti della rosa a cui il trigger
  della teoria è entrato (la rosa li ha già, `prep.rosa`).
- `engine/fabbrica/ricerca.py`: `passo_2` senza lo zoom (solo l'altopiano); `vicini` con lo stop a 80 e 95; la rosa
  passa gli orizzonti di ogni trigger a `SpazioTeoria`.
- `engine/fabbrica/cache.py`: la finestra dello stop in barre (500), non più in ore (D4).
- `engine/fabbrica/config.py`: **versione 7**; nel `budget` escono `giri_zoom` e `prove_per_giro`,
  `per_teoria_passo_1` vale 3 (gli orizzonti della rosa); `budget_massimo` senza lo zoom. Le ricerche della 6 restano
  su disco e nel conto; le celle 4–7 su una di esse dicono di rilanciare la 2, come sempre.
- `engine/fabbrica/schede.py`: le uscite «valore standard», in barre con il tempo fra parentesi.
- `engine/vetrina_fabbrica.py`: l'imbuto senza lo zoom; `RICERCHE_VERE` dalla prima ricerca vera con A.
- Il notebook (markdown), `docs/00`, `docs/81_FABBRICA_STRATEGIE.md` (§2, §3 punti 4–5, §4), `docs/82`.

Non cambiano: il motore, `exit_search_bt.soglie_adattive`, la rosa, selezione, cassaforte, MM, i cataloghi, Lab e Grid
Search. Niente prove d'identità: Lab e Grid Search non cambiano.

**Collaudi:**
- con la config standard, su ogni timeframe da M1 a D1, ogni uscita ha stop 90, target spento, finestra 500 barre, e
  la durata = gli orizzonti della rosa del trigger; ogni teoria è a griglia completa con 1–3 punti, mai il genetico;
- nessuna prova con fase «zoom»; l'imbuto senza la riga dello zoom;
- l'altopiano: vicini fatti a mano (16 → 14 e 18, 4 → 3 e 5, 32 → 27 e 37; stop 90 → 80 e 95; nessun vicino del
  target); un vicino degenere si scarta e non conta, come oggi;
- `budget_massimo` = (turno 1 + turno 2 al massimo) × 3 + teorie × 60 + 2 × teorie; il budget non si supera mai;
- vantaggio piantato a 16 barre: la strategia del trigger piantato arriva oltre la selezione con la durata 16;
- come sempre: fermata e ripresa = corsa unica; 1 processo = 3; cassaforte avvelenata = ricerca identica; una config
  della versione 6 si ferma con il messaggio; il notebook intero due volte; prima della PR la suite completa.

### §16.5 · B · La regola

**Il gemello a ingresso casuale** di una strategia è la stessa strategia con il trigger sostituito da ingressi a caso:
stesse uscite (regola, durata, stop, target), stesso lato, stessi costi e funding, stesse monete, stesso pezzo di dati.
Serve a leggere se la strategia entra meglio del caso. **Non decide niente e non entra nel conto delle prove**: non è
una strategia che si possa scegliere, è un metro accanto alla strategia.

**Come si estraggono gli ingressi**, per ogni moneta e per ogni pezzo (ricerca, selezione; in cassaforte solo per le
strategie entrate):
1. si contano i segnali della strategia su quella moneta in quel pezzo (dopo trigger, filtri, quarantena e stop noto
   alla barra d'ingresso): per esempio 27 su BTC nel pezzo di ricerca;
2. le **barre candidate** sono quelle dove la strategia potrebbe entrare: fuori dalla quarantena, con lo stop (e il
   target, se acceso) noto alla barra d'ingresso, con l'ATR giornaliero noto al segnale, e con i filtri della strategia
   veri (G1, §16.8);
3. si pescano a caso tanti segnali quanti quelli della strategia, fra le candidate, senza ripetere una barra;
4. il motore fa i trade come per la strategia (un trade alla volta per moneta: un segnale che cade dentro un trade
   aperto si salta); EV in ATR su tutte le monete insieme, come per la strategia.

**Quante estrazioni:** 50 (G2). **Seme fisso:** dall'id della strategia e dal seme della ricerca; la stessa strategia
ha sempre gli stessi gemelli, con 1 o 3 processi.

**Cosa si vede:** dove cade la strategia nella distribuzione dei suoi 50 gemelli: l'EV mediano dei gemelli e **quanti
gemelli fanno meglio** (EV ≥ quello della strategia).
- **Cella 4**, una riga per strategia (anche fra le scartate, nella sezione chiusa), quattro colonne in più: «EV
  gemello ricerca (mediana)», «gemelli meglio ricerca (su 50)», le stesse per la selezione. Con la strategia 1 di
  §16.6: «EV ricerca 0,078 · gemello −0,007 · 0 su 50 | EV selezione 0,097 · gemello −0,019 · 0 su 50».
- **Scheda:** una riga per pezzo, per esempio «Gemello a ingresso casuale (50 estrazioni; i filtri restano, il
  trigger a caso): EV 0,097 ATR contro una mediana di −0,019; 0 gemelli su 50 fanno meglio (meno del 2%)».
- **Cella 5:** per le strategie entrate in cassaforte, le stesse due colonne sul pezzo della cassaforte, calcolate dopo
  il sigillo, solo da leggere.

**Come leggerlo, onestamente.** Sul pezzo di ricerca il gemello dice poco: la strategia è stata scelta lì fra migliaia
di teorie, e batte quasi sempre il suo gemello per costruzione. Sulla selezione dice di più (lì si è scelto fra 108);
in cassaforte è pulito. Nella misura di §16.6 l'EV mediano dei gemelli è circa −0,02 ATR, cioè il costo di andata e
ritorno (§15.2): con queste uscite entrare a caso vale circa zero prima dei costi, e il gemello dice quello che dice già
il t. Dice qualcosa in più quando entrare a caso, con le stesse uscite e lo stesso lato, non vale circa zero: un long
tenuto giorni in un mercato che sale (con A su H4 le uscite durano da 16 ore a 5,3 giorni), o uscite asimmetriche (la
strategia 1 ha stop al 95° e target al 90°). È il vantaggio concreto di B.

### §16.6 · B · La misura sulla strategia 1

Sola lettura, script e risultati fuori dal repo
(`Analisi_fabbrica_fuori_repo/20261128_gemello/`: `gemello.py`, `risultati.json`, `log.txt`). Pezzi letti con
`dati.carica_pezzi`, la strada della cella 2: le barre della cassaforte si buttano alla lettura, nessun numero calcolato
su di esse. Nessuna ricerca, nessuna riga nel conto, nessun file scritto nella cartella della ricerca.

**La strategia 1** (la scelta della cella 4): L | G0072_ZERO_SU | VWAP_GAP_WIDENING | X3, durata 2 barre, stop al 95°
percentile, target al 90°. **Collaudo:** con i segnali della strategia stessa il «gemello» dà i numeri della strategia
al bit, su ricerca e su selezione, e sono quelli di `selezione.json` (91 trade, EV 0,0974 ATR, t 2,19).

| | ricerca | selezione |
|---|---|---|
| trade della strategia / EV (ATR) | 143 / **0,078** | 91 / **0,097** |
| segnali per moneta (BTC, ETH, XRP, SOL, ADA) | 27, 32, 28, 32, 26 | 11, 15, 8, 30, 27 |
| barre candidate con i filtri veri (G1 = B) | 3.880, 3.886, 3.781, 2.953, 3.667 | 2.230, 2.204, 2.199, 2.206, 2.174 |
| **gemello, filtri veri, 50 estrazioni: EV mediano** (10°–90° percentile) | **−0,007** (−0,041 … 0,019) | **−0,019** (−0,058 … 0,021) |
| **gemelli che fanno meglio** | **0 su 50** | **0 su 50** |
| riferimento, 1.000 estrazioni | mediana −0,013; 0 su 1.000 | mediana −0,020; 0 su 1.000 |
| gemello, tutte le barre (G1 = A), 50 estrazioni | mediana −0,024; 0 su 50 | mediana −0,011; 0 su 50 |
| riferimento, 1.000 estrazioni | mediana −0,019; 0 su 1.000 | mediana −0,016; 0 su 1.000 |
| trade mediani di un gemello | 144 | 91 |

Il gemello fa quasi lo stesso numero di trade della strategia (144 contro 143, 91 contro 91). Con 50 estrazioni la
mediana si sposta di qualche millesimo rispetto alle 1.000 (−0,007 contro −0,013), e «0 su 50» vuol dire «meno di 1 su
50». Tempo: circa 1 ms per estrazione (0,9–1,0 s per 1.000, un processo). I numeri sono collaudo della regola, non un
verdetto (`docs/00`).

### §16.7 · B · Notebook, file, tempo, collaudi

**Tempo in più**, nella cella 2 (dopo la selezione): 108 strategie × 2 pezzi × 50 estrazioni = 10.800 estrazioni, circa
**10–11 secondi su H4** (misurato: 1 ms ciascuna). Su M15 la stima è circa 3 minuti (16 volte le barre), su M5 circa
9: non misurati. In cassaforte, 50 estrazioni per strategia entrata: meno di un secondo su H4.

**Notebook** (solo markdown): glossario, voce nuova *Gemello a ingresso casuale* («la stessa strategia con ingressi a
caso al posto del trigger, 50 volte: se molti gemelli fanno meglio, la strategia non entra meglio del caso; si legge
soltanto»); celle 4 e 5, «Come leggere» con l'esempio di §16.5.

**File** (additivi):
- `engine/fabbrica/gemello.py`, nuovo: `gemello(valutatore_lista, strategia, estrazioni, seme) -> dict` con EV
  mediano, 10° e 90° percentile, gemelli che fanno meglio, trade mediani; stessa strada di `Valutatore.trade` e
  `netti`, con il segnale dato.
- `engine/fabbrica/ricerca.py`: dopo la selezione, il gemello di ogni strategia su ricerca e selezione, scritto in
  `gemello.json` nella cartella della ricerca (alla ripresa si rilegge); nessuna riga nel file delle prove.
- `engine/fabbrica/cassaforte.py`: il gemello delle strategie entrate, dopo il sigillo, scritto con l'esito.
- `engine/vetrina_fabbrica.py` (celle 4 e 5), `engine/fabbrica/schede.py` (la riga), il notebook (markdown), `docs/00`,
  `docs/81_FABBRICA_STRATEGIE.md` (§2, §3), `docs/82`.

**Collaudi:** con i segnali della strategia il gemello = la strategia, al bit; stesso seme = stessi numeri, 1 processo
= 3; per ogni moneta i segnali pescati sono quanti quelli della strategia e cadono solo su barre candidate (con i
filtri veri); su un trigger casuale costruito, i gemelli che fanno meglio sono circa la metà; su un vantaggio piantato,
quasi nessuno; il file delle prove e il conto sono identici con e senza gemello; il gemello della cassaforte solo dopo
il sigillo (test del veleno); fermata e ripresa; il notebook intero; la suite completa prima della PR.

### §16.8 · Le scelte (decise da Mattia il 29/11)

**D1 = A, D2 = A, D3 = A, D4 = A; G1 = B, G2 = 50, G3 = A**, i consigli qui sotto. Il testo delle opzioni resta com'era.

**Per A.**
- **D1 · La durata dell'uscita.**
  - A: l'orizzonte della rosa a cui il trigger è entrato; se più d'uno, tutti (1–3 punti per teoria). *Pro:* il trade
    dura quanto la finestra in cui il trigger è stato misurato e ha passato il costo; è la regola del Lab («barre =
    H»); nessun numero in più. *Contro:* un trigger nella rosa a più orizzonti dà fino a 3 strategie per teoria (una
    piccola scelta, contata); su H4 16 e 32 barre sono 2,7 e 5,3 giorni, fuori dalle 1–8 ore di `docs/77` (ma la rosa
    su H4 misura già quegli orizzonti dal 20/11).
  - B: una durata fissa, 16 barre su ogni timeframe. *Pro:* un punto per teoria, un numero solo (prove al massimo
    14.760, tetto 20.000). *Contro:* un trigger entrato solo a 4 o solo a 32 barre si tiene per un tempo in cui non è
    stato misurato: la stessa distanza fra rosa e uscita di oggi, più piccola.
  - C: le tre durate della rosa per ogni trigger (sempre 3 punti). *Pro:* non dipende da chi è entrato dove. *Contro:*
    prova un trigger anche dove la rosa lo ha lasciato fuori, con il triplo delle prove.
  - *Consiglio:* **A**. Si dice in una frase («l'uscita dura quanto l'orizzonte a cui il trigger è nella rosa») e
    chiude la distanza fra rosa e uscite di §16.1.
- **D2 · I vicini dello stop nell'altopiano.**
  - A: 90 → 80 e 95, i valori vicini della griglia di oggi, come §12.3. *Pro:* nessun parametro nuovo, lo stop resta un
    percentile. *Contro:* non è proprio ±15% (fra il 90° e l'80° percentile lo stop può accorciarsi più del 15%; non
    l'ho misurato).
  - B: lo stop × 0,85 e × 1,15 (la distanza dello stop). *Pro:* ±15% come tutto il resto. *Contro:* un numero nuovo
    nell'uscita (un moltiplicatore), e lo stop dei vicini non è più un percentile.
  - *Consiglio:* **A**, la versione più semplice: è la regola di §12 per lo stop, già scritta.
- **D3 · Lo zoom.**
  - A: tolto dalla pipeline e dalla config (versione 7): dopo i due turni, l'altopiano. *Pro:* un passo che non fa
    niente non resta nell'imbuto e nel notebook. *Contro:* modifica non additiva di `ricerca.py`; una config scritta a
    mano con le griglie delle uscite non ha più lo zoom (il passo 1 con griglia o genetico resta).
  - B: resta nel codice e, con un punto solo, non fa niente da sé (0 prove). *Pro:* nessuna riga di codice. *Contro:*
    l'imbuto mostra una riga «zoom» vuota e la config tiene campi che non servono.
  - *Consiglio:* **A**: ogni passo si deve poter dire in una frase.
- **D4 · La finestra dello stop.**
  - A: 500 barre su ogni timeframe, come il Lab. *Pro:* un percentile stabile anche su H4 (oggi 31 barre); su M15
    identica a oggi. *Contro:* su H4 le prime 500 barre (circa 83 giorni) di ogni moneta restano senza stop e senza
    trade: circa il 6% del pezzo di ricerca; selezione e cassaforte no (si attaccano al pezzo prima).
  - B: 125 ore come oggi. *Pro:* nessun cambio. *Contro:* l'unico numero dell'uscita ancora in ore; su H4 il 90°
    percentile di 31 escursioni è il terzo valore più alto.
  - *Consiglio:* **A**.

**Per B.**
- **G1 · Dove si pescano gli ingressi.**
  - A: fra tutte le barre usabili (il caso al posto di trigger **e** filtri). *Pro:* chiede se l'ingresso intero batte
    il caso. *Contro:* mescola l'effetto dei filtri (per esempio un filtro di tendenza su un periodo che sale) con
    quello del trigger.
  - B: fra le barre usabili dove i filtri sono veri (il caso al posto del solo trigger). *Pro:* è l'incarico alla
    lettera, e chiede una cosa precisa: dati i filtri, il trigger sceglie momenti migliori del caso? Senza filtri è
    uguale ad A. *Contro:* se un filtro scelto dalla ricerca prende da solo un periodo fortunato, il gemello lo eredita
    e la strategia non spicca: è un'informazione, non un errore.
  - *Consiglio:* **B**. Su questa strategia le due danno lo stesso quadro (§16.6).
- **G2 · Quante estrazioni.** 50, 100 o 1.000. *Pro di 50:* «qualche decina», 10 secondi su H4; *contro:* si legge al
  2% («0 su 50» = meno del 2%), la mediana si muove di qualche millesimo. 1.000 costa 20 volte tanto. *Consiglio:*
  **50**.
- **G3 · Per quali strategie.** A: tutte quelle della cella 4 (le sopravvissute dell'altopiano, al massimo 150). B:
  solo quelle che passano la selezione. *Pro di A:* si vede anche fra le scartate (dove sta la correlazione −0,38);
  *contro:* su M5 circa 9 minuti in più. *Consiglio:* **A**.

**L'ordine (Mattia, 29/11).** Un ramo solo per A e B, due commit separati: prima A, poi B (con le uscite lunghe di A il
gemello conta di più, §16.5).

### §16.9 · Visto a parte (non entra nella proposta, si decide insieme)

- A toglie l'adattamento delle uscite, non quello dei filtri: il turno 2 sceglie ancora un secondo filtro fra circa
  3.700 teorie per il t del pezzo di ricerca. Se Mattia vuole, se ne parla a parte, dopo aver visto il gemello sulle
  scartate.

### §16.10 · Fatta (29/11): codice, collaudi, tempi

Un ramo solo (`uscite-standard-gemello`, PR #126), due commit: A, poi B. Lab, Grid Search, il motore, `rosa.py`,
`exit_search_bt.soglie_adattive` e i cataloghi non cambiano: niente prove d'identità, bastano le suite. Nessuna ricerca
vera lanciata: `RICERCHE_VERE` resta quella del 15/11 e si aggiorna dopo la prima ricerca vera con A, che lancia Mattia
dal notebook (la stima della cella 1 resta quella del codice di oggi, vedi sotto).

**Codice, parte A** (alla lettera di §16.2–§16.4; modifiche non additive, dichiarate):
- `engine/fabbrica/blocchi.py`: `GRIGLIE_USCITA` esce; le uscite hanno il valore standard (`VALORI_STANDARD_USCITA`: stop
  90, target spento) e la durata in barre dagli orizzonti della rosa della config (`rosa.orizzonti_barre`, 4, 16, 32;
  `ORIZZONTI_STANDARD` se la config non ha la rosa). La durata non si scrive nell'uscita: `durata_ore` o `durata_barre`
  nella config dell'uscita fermano la config. Una config scritta a mano può dare altri percentili dello stop e il
  target. `PERCENTILI_STOP` (70, 80, 90, 95): la scala da cui l'altopiano prende i vicini dello stop.
- `engine/fabbrica/cache.py`: `BARRE_FINESTRA_SOGLIE = 500` al posto di `ORE_FINESTRA_SOGLIE` (D4 = A);
  `soglie_uscita(barre, …)` prende la durata in barre.
- `engine/fabbrica/generatore.py`: `orizzonti_rosa(rosa)` = {(trigger, lato): orizzonti a cui è nella rosa};
  `SpazioTeoria(…, orizzonti)` tiene per la durata solo quelli del trigger della teoria (1–3 punti; un trigger senza
  orizzonte si ferma). Senza `orizzonti` (solo nei collaudi) tutte e tre le durate.
- `engine/fabbrica/ricerca.py`: lo zoom esce (D3 = A: `Asse`, `assi_teoria`, `passi_zoom`, `spazio_giro`, `zoom` tolti;
  `cerca`, il genetico con le prove contate, resta per il passo 1 di una config scritta a mano); `passo_2` è solo
  l'altopiano, con le candidate prese dal passo 1; `vicini` muove lo stop sulla scala 70, 80, 90, 95 (90 → 80 e 95,
  D2 = A); `prepara` calcola gli orizzonti dalla rosa e li passa ai processi; `degeneri_zoom` diventa
  `degeneri_altopiano` (anche nel registro e in `riepilogo.json`); l'avanzamento dice «altopiano».
- `engine/fabbrica/config.py`: `VERSIONE = 7`; nel `budget` escono `giri_zoom` e `prove_per_giro`,
  `per_teoria_passo_1` = 3; `budget_massimo` = (turno 1 + turno 2 al massimo) × 3 + teorie × 60 + 2 × teorie.
- `engine/fabbrica/schede.py`: l'uscita in barre con il tempo fra parentesi («esce dopo 16 barre (2,7 giorni), … oppure
  allo stop del 90° percentile …; target spento (valori standard dell'uscita)»), da 48 ore in su in giorni (anche i
  quattro blocchi); il passo «zoom e altopiano» del cammino diventa «altopiano». `engine/fabbrica/sessione.py`: la
  finestra della verifica e del money management 500 barre su ogni timeframe.
- `engine/vetrina_fabbrica.py`: l'imbuto con «altopiano: teorie» al posto di «zoom: teorie»; `RICERCHE_VERE` invariata.
- Il notebook (solo markdown), `docs/00`, `docs/81_FABBRICA_STRATEGIE.md` (§2, §3 punti 4–6 e 8, §4, §5), questo §16.

**Codice, parte B** (alla lettera di §16.5–§16.7; additivo):
- `engine/fabbrica/gemello.py`, nuovo: `basi` (per moneta i segnali della strategia e le barre candidate: filtri veri,
  fuori dalla quarantena, stop e target noti alla barra d'ingresso, ATR noto al segnale), `pesca` (un'estrazione),
  `gemello(valutatore_lista, strategia, estrazioni, seme)` (EV della strategia, EV mediano con 10° e 90° percentile,
  gemelli che fanno meglio, trade mediani), `seme_gemello` (seme della ricerca + id della strategia + pezzo),
  `in_parole` (la riga della scheda).
- `engine/fabbrica/valutatore.py`, solo aggiunte: `Valutatore.segnali` dà anche «candidate» (il segnale è lo stesso, al
  bit); `trade`, `netti`, `ValutatoreLista.per_trade` e `valuta` accettano i segnali dati (facoltativi).
- `engine/fabbrica/ricerca.py`: dopo la selezione il gemello di ogni strategia della tabella della selezione (G3 = A) su
  ricerca e selezione, nel processo principale, in `gemello.json` (`FILE_GEMELLO`), riletto alla ripresa;
  `EsitoRicerca.gemello`. Nessuna riga nel file delle prove.
- `engine/fabbrica/cassaforte.py`: per le strategie entrate, dopo il sigillo, il gemello sul pezzo di cassaforte:
  colonne `ev_gemello` e `gemelli_meglio` nella tabella e nell'esito del registro, `EsitoCassaforte.gemello`.
- `engine/vetrina_fabbrica.py`: la 4 con le quattro colonne del gemello e una nota; la 5 con le due della cassaforte.
  `engine/fabbrica/schede.py`: la sezione «Il gemello a ingresso casuale» (una riga per pezzo) e il campo `gemello`.
- Il notebook (markdown: glossario e «Come leggere» delle celle 4 e 5), `docs/00`, `docs/81_FABBRICA_STRATEGIE.md` (§2,
  §3 punti 6 e 8), `suite_rapida.py` (la suite nuova).

**Collaudi.** Dati sintetici, nessun dato vero. Parte A (suite aggiornate): con la config standard, da M1 a D1, ogni
uscita ha stop 90, target spento, finestra di 500 barre e per durata gli orizzonti della rosa (`test_fabbrica_blocchi`
125b); ogni teoria ha da 1 a 3 punti, uno per orizzonte a cui il suo trigger è nella rosa, griglia completa, mai il
genetico, anche nella ricerca (`test_fabbrica_ricerca`, sezione «§12 e §16»); nessuna prova con fase «zoom» e l'imbuto
senza la riga dello zoom (ricerca 19 e «§16», notebook 11); i vicini dell'altopiano fatti a mano (4 → 3 e 5, 16 → 14 e
18, 32 → 27 e 37, stop 90 → 80 e 95, il target senza vicini; un vicino degenere si scarta e non conta, ricerca 38);
`budget_massimo` con la formula nuova (25.680 su H4 con 1.260 teorie e 29 filtri, `test_fabbrica_dati` 34; ricerca 18)
e il budget mai superato; un vantaggio piantato a 16 barre: Donchian long entra nella rosa e arriva oltre la selezione
con la durata 16 (ricerca, «§16»); un vantaggio di 12 barre sceglie la durata 16, l'orizzonte più vicino
(`test_fabbrica_selezione` 25); fermata e ripresa = corsa unica, 1 processo = 3, cassaforte avvelenata = ricerca
identica, su M15, M5, H1 e spot (ricerca); una config della versione 6 si ferma con il messaggio (ricerca, `test_vetrina_fabbrica`
34–35, `test_fabbrica_dati` 32); il notebook intero due volte (`test_notebook_fabbrica`). Parte B
(`test_fabbrica_gemello.py`, nuova, 11 collaudi): con i segnali della strategia il gemello ridà i numeri della
strategia al bit, su ricerca e selezione, con due monete; i segnali pescati sono quanti quelli della strategia, senza
ripetere, solo su barre candidate con i filtri veri; stesso seme = stessi numeri, 1 processo = 3; 16 trigger a caso
costruiti: in media 26,8 gemelli su 50 fanno meglio; un vantaggio piantato: 0 su 50; nessuna prova dal gemello (rifatto
da capo, `gemello.json` e file delle prove identici al bit); fermata e ripresa; cassaforte avvelenata = ricerca
identica, gemello compreso; in cassaforte il gemello solo dopo il sigillo, con l'EV del motore completo, scritto con
l'esito, nessuna prova in più. Le celle 4 e 5 (`test_vetrina_fabbrica` 12b e 16) e la scheda (`test_fabbrica_schede`:
il campo `gemello` e la sezione con le tre righe). Suite completa prima della PR: vedi la descrizione della PR.

**Tempi misurati sui collaudi** (PC di Mattia, dati sintetici; nessuna ricerca vera).
- **Una ricerca piccola, config standard intera** (tutto il catalogo e i 1.492 generati), una moneta sintetica M15,
  16.000 barre di ricerca: stessa rosa (2.394 trigger misurati, 4 nella ricerca), 372 teorie al turno 1, circa 2.950 al
  turno 2, 150 all'altopiano.

  | | codice di prima (zoom) | codice nuovo |
  |---|---|---|
  | prove (rosa compresa: 7.174) / massimo | 142.491 / 238.680 | 14.091 / 23.466 |
  | preparazione (rosa) | 20 s | 20 s |
  | turno 1 / turno 2, 1 processo | 10,2 / 53,1 s | 0,8 / 5,6 s |
  | zoom e altopiano → altopiano, 1 processo | 28,0 s | 0,9 s |
  | selezione | 2,9 s | 1,7 s |
  | gemello (150 strategie × 2 pezzi × 50) | — | 8,6 s |
  | **cella 2 intera, 1 processo** | **116 s** | **38 s** |
  | **cella 2 intera, 3 processi** | **89 s** | **59 s** |

  Con 3 processi il codice nuovo è più lento che con 1 (turno 1 6,7 s contro 0,8): ogni processo prepara da sé
  monete, indicatori e soglie, e con 1–3 prove per teoria questo lavoro di avvio pesa più delle prove. È la parte «che va
  con le teorie» della forchetta di §16.3: il tempo vero su H4 lo dice la prima ricerca vera. Visto a parte, da decidere
  insieme: se lo conferma, su H4 basta 1 processo (oggi `processi` è un campo della cella 1, di base 3).
- **Il gemello:** 0,6–0,9 ms per estrazione su 16.000 barre di una moneta (§16.6 misurava 1 ms su H4 con 5 monete); nella
  ricerca piccola 15.000 estrazioni in 8,6 s, nel processo principale.
- **Le suite:** `test_fabbrica_ricerca` 267 s, `test_fabbrica_gemello` 45 s, `test_fabbrica_monete` 330 s (3 alla volta).

**Cosa vedrà Mattia al primo giro su H4** (5 monete, config standard, stima dai numeri di §16.1 e §16.3; il tempo vero lo
dice la cella 2):
- **Cella 1:** la rosa come oggi; «Turno 1: 1.260 teorie; turno 2: al massimo 4.200; al massimo 25.680 prove (tetto
  30.000)», con i numeri della rosa del giorno. La stima del tempo viene ancora da `RICERCHE_VERE` (15/11, con lo zoom):
  per 25.680 prove su circa 37.000 barre dà «meno di un minuto» (circa 0,3–0,5 minuti), più corta del vero (§16.3:
  da 0,5 a 1,6 minuti, più circa 10 secondi di gemello). Impronta nuova: è una ricerca nuova (versione 7).
- **Cella 2:** «turno 1: teoria … di 1.260», «turno 2: … di circa 3.700», «altopiano: … di 150»; alla fine circa 15.000
  prove (rosa compresa) e le combinazioni degeneri «scartate dall'altopiano».
- **Cella 3:** l'imbuto con «altopiano: teorie» (al massimo 150) → «altopiano: reggono», nessuna riga dello zoom.
- **Cella 4:** le regole con l'uscita standard (per esempio «esce dopo 16 barre (2,7 giorni), … oppure allo stop del 90°
  percentile …; target spento (valori standard dell'uscita)»); quattro colonne del gemello (EV mediano e gemelli che
  fanno meglio, su ricerca e selezione) per ogni strategia, anche fra le scartate.
