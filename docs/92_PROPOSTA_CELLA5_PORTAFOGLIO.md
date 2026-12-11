# 92 · Proposta: la cella 5 più corta e il portafoglio nella cella 8

**Proposta dell'11/12/2026; Mattia ha risposto alle domande l'11/12 (§8: tutte come i consigli); codice nella stessa
PR #140.** Le decisioni sono già di Mattia (11/12): questo documento dice come farle e
chiede solo i dettagli (§8). Le tre regole valgono per tutto:

1. **una strada sola**: un portafoglio di una strategia è la cella 8 di oggi, non un caso a parte;
2. **nessun pezzo che scarti strategie**: niente controlli, soglie o filtri nuovi;
3. **i risultati delle singole strategie non cambiano**: con un numero solo, `mm/<strategia>.json` e le tabelle sono
   identici al bit a oggi (§6).

## Indice
- §1 · In breve
- §2 · Cella 5: solo le scelte, con la colonna «simili»
- §3 · Cella 8: il portafoglio
- §4 · Un esempio numerico
- §5 · File e funzioni toccati
- §6 · La prova al bit e i test nuovi
- §7 · Tempi e memoria
- §8 · Le domande per Mattia
- §9 · Il lavoro

## §1 · In breve

- **Cella 5**: nella tabella principale solo le strategie «scelta», con la colonna «simili». Le «stessa famiglia»
  vanno in una sezione chiusa, come le scartate. I numeri non cambiano.
- **Cella 8**: il campo `numero` diventa `numeri`. «153» = la cella 8 di oggi. «1, 3, 5, 153» = i trade delle quattro
  strategie in un conto solo, con una percentuale di rischio sola, e una tabella che dice quanto ha portato ognuna.

## §2 · Cella 5: solo le scelte, con la colonna «simili»

- **La tabella principale** ha solo le righe con esito «scelta» (anche le ML della cella 6, che sono «scelta»). Le
  colonne restano quelle di oggi, più **«simili»**: quante *altre* strategie della sua famiglia passano la selezione.
  Esempio: «simili 3» = altre 3 strategie entrano quasi negli stessi momenti; questa le rappresenta. «0» = nessuna
  parente. Le ML non hanno famiglia: «0».
- **Due sezioni chiuse**: «Stessa famiglia (n)», con la colonna «di quale» (il numero della scelta che le
  rappresenta), e «Le scartate (n)», come oggi.
- **I numeri non cambiano**: `numerate` mette già prima le scelte, poi le «stessa famiglia», poi le scartate, e le ML
  dopo tutte. Nella tabella principale ci sono quindi 1, 2, 3 … di fila, più le ML (per esempio 153), e i numeri della
  7 e della 8 sono gli stessi di oggi.
- In cassaforte entrano solo le scelte: lo controlla già `selezione.controlla_ammessa`. Non cambia.
- **Come si conta «simili»**: nella tabella della selezione la colonna `famiglia` dice l'id della scelta della
  famiglia. «Simili» = le righe con la stessa `famiglia`, meno la scelta stessa. Nessun calcolo nuovo.

## §3 · Cella 8: il portafoglio

### 3.1 · Il campo `numeri` e i membri

- Uno o più numeri della tabella della 5, separati da virgola: «153» oppure «1, 3, 5, 153». L'ordine non conta e un
  numero ripetuto vale una volta: «3, 1» = «1, 3».
- Ogni numero deve essere entrato in cassaforte, come oggi. Se uno non c'è, la cella si ferma: «la strategia 5 non è
  entrata in cassaforte: falla entrare alla 7».
- Le strategie di una ricerca hanno la stessa lista di monete e le stesse date. Il portafoglio vale quindi solo dentro
  una ricerca, come la cella 8 di oggi.

### 3.2 · Un solo elenco di trade

I trade di tutte le strategie, su tutte le monete, vanno in un solo elenco. La regola è quella che la cella 8 usa già
con più monete (`money_management.py`, «più monete insieme»):

- l'elenco è **in ordine d'ingresso**, perché i lotti si decidono all'ingresso;
- ogni trade prende i lotti dal capitale dei trade **già usciti** in quel momento: il conto si aggiorna **in ordine di
  uscita**;
- a parità d'ingresso conta l'ordine dei numeri (dal più piccolo), poi quello delle monete.

Con un numero solo l'elenco è quello di oggi, riga per riga.

### 3.3 · P1 = A: due strategie sulla stessa moneta nello stesso momento

Aprono tutte e due, come due bot indipendenti. **Il tetto della leva** (perpetual 2, spot 1) somma tutte le posizioni
aperte, di tutte le strategie su tutte le monete. Se il trade nuovo lo supera, i suoi lotti scendono. Se così scende
sotto il lotto minimo, il trade si salta. È la regola di oggi, senza un controllo nuovo. La tabella dei contributi
(3.5) mostra, per strategia, quanti trade la leva ha toccato.

### 3.4 · P2 = A: la stessa percentuale di rischio a ogni trade

- **La scelta della percentuale**: il Monte Carlo a giorni sui trade di **selezione** di tutte le strategie insieme
  (D17). Un giorno pescato porta con sé i trade di quel giorno di *tutte* le strategie, così un giorno brutto per tre
  strategie resta un giorno brutto per tutte e tre.
- **La curva fuori campione**: selezione + cassaforte, con quella percentuale, una curva sola.
- **Senza MM** (D18): la stessa cifra in dollari a ogni trade. È quella del primo trade fatto con il MM, come oggi,
  ma sul portafoglio.

### 3.5 · Cosa si vede

1. Il money management di oggi, sull'elenco unico: confronto dei due modelli, percentuale, tabella di calibrazione e
   grafico del conto. Sul grafico ci sono la curva con MM, la curva senza MM e la linea verde «buy & hold, parti
   uguali» sulle monete della lista, come oggi.
2. **Lo stress test del portafoglio**: i bp di tutti i trade di tutte le strategie, giorni interi. La tabella «lotti
   consigliati» ha una riga per moneta, non una per strategia.
3. **La tabella dei contributi**, solo da leggere. Una riga per strategia più la riga «portafoglio»:

   | colonna | cosa dice |
   |---|---|
   | numero, lato | quale strategia |
   | trade | i suoi trade nella curva fuori campione |
   | EV selezione (ATR), EV cassaforte (ATR) | i numeri delle celle 5 e 7, ripresi tali e quali |
   | dollari con MM | la somma dei suoi guadagni nella curva con MM |
   | dollari senza MM | la stessa somma nella curva senza MM |
   | drawdown da sola (%) | il calo massimo della curva senza MM fatta con i soli suoi trade, dal picco e in % del picco, come il «Drawdown massimo» del conto (11/12; prima era sul capitale iniziale) |
   | toccati dalla leva | i suoi trade ridotti o saltati per il tetto della leva |

   Le colonne in dollari sommano al risultato del portafoglio, al centesimo.
4. **La verifica dei trade resta strategia per strategia**, moneta per moneta, come oggi, con un titolo per
   strategia («Strategia 3 · verifica dei trade»).
5. **«Trade da vedere»**: con più strategie si scrive anche il numero della strategia: «3 ETH 2» = il secondo trade
   di ETH della strategia 3 in cassaforte. Con una strategia sola resta «ETH 2», come oggi. È la stessa regola che
   vale già per le monete: con una moneta sola basta il numero.

### 3.6 · I testi della cella 8 (punto 4 delle decisioni)

Nel testo sopra la cella e nella nota dopo il grafico del conto:

> I membri del portafoglio si scelgono **senza guardare la cassaforte**, per esempio tutte le strategie entrate.
> Togliere quelle che in cassaforte «non passano» migliora la curva per costruzione: è come guardare il risultato e
> poi scegliere. Così la curva non è più una prova.

### 3.7 · Il riassunto per la scheda

Oggi la cella 8 scrive `mm/<id_strategia>.json` e la cella 9 lo legge per la scheda di quella strategia
(`leggi_mm(r, id_s)`).

- **Una strategia**: lo stesso file, con lo stesso nome e lo stesso contenuto, al bit.
- **Più strategie**: `mm/portafoglio_1-3-5-153.json`, con i numeri dal più piccolo. Ha le stesse voci di oggi
  (parametri, mm, stress, verifica) e in più:
  - «membri», con numero e id di ogni strategia, al posto di «id_strategia»;
  - «contributi», la tabella del 3.5;
  - nelle tabelle della verifica, la colonna «numero».
- **La cella 9 non cambia**: cerca solo `mm/<id_strategia>.json` delle strategie entrate. Un file `portafoglio_…` non
  ha il nome di una strategia, quindi la 9 non lo legge e le schede restano le stesse al bit. Rilanciare il
  portafoglio non tocca il file di nessuna strategia.

## §4 · Un esempio numerico

Capitale 10.000 $, drawdown accettato 20 %, `numeri` = «1, 3». Nella selezione la strategia 1 (long) ha 500 trade e la
3 (short) ne ha 300: il Monte Carlo sceglie sugli 800 trade insieme, per esempio **0,4 % a trade**. Nella curva fuori
campione ci sono 1.000 trade, 600 della 1 e 400 della 3.

Il 5 marzo la 1 e la 3 aprono su BTC nella stessa barra, con il conto a 10.000 $ e la leva massima 2: il tetto è
20.000 $ di posizioni aperte. La 1 chiede 12.000 $ e apre; la 3 ne chiede altri 12.000, ma ne restano 8.000, quindi
apre con 8.000 $. È un trade «toccato dalla leva».

| numero | trade | EV selezione | EV cassaforte | $ con MM | $ senza MM | drawdown da sola | toccati dalla leva |
|---|---|---|---|---|---|---|---|
| 1 | 600 | 0,05 ATR | 0,02 ATR | +1.900 | +1.400 | 6,1 % | 3 |
| 3 | 400 | 0,04 ATR | −0,01 ATR | −300 | −250 | 9,8 % | 3 |
| portafoglio | 1.000 | | | +1.600 | +1.150 | 7,2 % | 6 |

Come si legge: la 3 da sola ha perso 250 $ senza MM. Toglierla adesso darebbe una curva migliore, ma solo perché
abbiamo già visto la cassaforte (3.6).

## §5 · File e funzioni toccati

**Come è stato scritto (11/12).** Le modifiche all'engine sono additive: `sessioni(esito, id)` resta com'era
(`{symbol: Sessione}`) e diventa il portafoglio di una strategia; il portafoglio ha una funzione sua,
`sessioni_portafoglio`. Le differenze dal piano qui sotto sono segnate «scritto:».

**`engine/vetrina_fabbrica.py`**
- `strategie_rimaste(r) -> pd.DataFrame` (cella 5): la stessa firma. Cambiano la tabella principale, la colonna
  «simili» e la sezione chiusa «Stessa famiglia». La tabella che ritorna ha tutte le righe, come oggi, più «simili».
- nuova `numeri_portafoglio(r, testo: str) -> list[tuple[int, str]]`: da «1, 3» a [(1, id), (3, id)]. Ordina, toglie i
  doppi e si ferma su un numero fuori tabella o non entrato in cassaforte.
- `mm_e_stress(r, numeri: str, capitale=…, drawdown_max_pct=…, anni=…, modello=…, leva=…, trade_da_vedere="",
  simulazioni=None, simulazioni_stress=None) -> dict`: `numero` diventa `numeri`. Un intero vale come il testo
  dello stesso numero, così i test di oggi restano validi. Ritorna in più `"contributi"`.
- `trade_da_vedere_in(testo, monete, numeri: list[int]) -> tuple | None`: ritorna (numero, moneta, periodo, n).
- nuova `_contributi(mm: dict, ss: dict, membri) -> pd.DataFrame`: la tabella del 3.5. Scritto:
  `contributi(mm, membri, r, c) -> pd.DataFrame`.
- nuova `_nome_riassunto(membri) -> str`: «<id>» con un membro, «portafoglio_1-3» con più membri. Scritto:
  `nome_riassunto(membri)`.
- Scritto: la frase unica sul rischio (D5) è una riga in più di `RIMANDI`, quindi cambia solo il testo mostrato.
- `leggi_mm`, `schede`: non cambiano.

**`engine/fabbrica/sessione.py`**
- `sessioni(esito, ids: list[str])` → `{(id_strategia, moneta): Sessione}`, una sessione per strategia e moneta, con
  una `MemoriaComune` sola per tutte (D5). Scritto: `sessioni_portafoglio(esito, ids)` →
  `{id_strategia: {symbol: Sessione}}`; `sessioni(esito, id)` la chiama con un id solo. La cella 8 passa al MM e allo
  stress test il dizionario piatto `{(id, symbol): Sessione}`.
- Gli indicatori dell'in-sample si leggono **una volta per moneta** e le sessioni di tutte le strategie usano lo
  stesso DataFrame, perché sono le stesse barre. Per questo `in_sample(…, df_is=None)` e `apri_sessione(…,
  df_is=None)` hanno un argomento in più: None = come oggi. Nel codice si controlla che nessuno scriva nel DataFrame
  condiviso; se qualcuno lo fa, si copia come oggi.
- `tabella_lista(ss, misura, periodo)`, `_tabelle_lista(ss)`, `money_management(ss, …)`, `bp_lista(ss)`,
  `stress_test(ss, …)`: la moneta si prende da `s.symbol`, non dalla chiave. Le monete per il buy & hold e per i lotti
  consigliati sono quelle della lista, una volta sola. Per ogni riga la fabbrica tiene accanto a quale strategia
  appartiene il trade, **fuori** dalla tabella del MM: le tabelle del MM restano identiche a oggi. Scritto: il risultato
  del MM ha la voce in più `strategia_oos`.
- `verifica_trade(ss)`: non cambia; la cella 8 la chiama una volta per strategia, con le sole sessioni di quella
  strategia.

**`engine/vetrina.py`** (additiva): `money_management_trade` mette in `out["senza_mm"]` la curva senza MM che oggi
disegna e basta. Così la formula resta in un posto solo. Il Lab non cambia.

**`Fabbrica_Strategie_Crypto.ipynb`**: cella 5 (testo); cella 8: campo `numeri = "1"` (testo), chiamata
`mm_e_stress(r, numeri, …)` e testi del 3.6. Il notebook si modifica con uno script sul JSON, non con NotebookEdit.

**`docs/81_FABBRICA_STRATEGIE.md`** §5 (celle 5 e 8), **`docs/00`**.

Nessuna versione cambia: config 10 e scheda 4 restano, le ricerche su disco valgono.

## §6 · La prova al bit e i test nuovi

**La prova che con un numero solo il risultato è quello di oggi.**

1. **Prima di toccare il codice**, sul flusso sintetico della suite (`test_vetrina_fabbrica.py`, con l'ora fissata
   dal test), si salva una **foto** della cella 8 di oggi: i byte di `mm/<strategia>.json` e le tabelle (`mm` e
   `stress`, con `_dati_confrontabili`), più la tabella che `strategie_rimaste` ritorna. La foto va in un file del
   test, in un commit a parte.
2. Dopo il cambio, il test V4 rilancia la cella 8 con `numeri="1"` e confronta con la foto: **stessi byte e stesse
   tabelle, al bit**. Il test V5 rilancia la cella 9: stesse schede al bit, anche con un file `portafoglio_…` in `mm/`.
   Scritto: foto in `foto_test/celle_5_8_9.pkl` (commit 1, `python test_vetrina_fabbrica.py --scrivi-foto`, una volta
   sola). Nel risultato del MM ci sono due voci nuove (`senza_mm`, `strategia_oos`): V4 controlla che ogni voce della
   foto ci sia, identica al bit, e che le nuove siano solo quelle due. V5 confronta le schede senza la riga del commit
   del software, che cambia a ogni commit. La cella 9 con un file `portafoglio_…` è V5b.
3. Cella 5, test V6: stessi numeri di `numerate`. La tabella principale ha le righe «scelta» di oggi, con gli stessi
   valori; «simili» torna con le famiglie della selezione.

**Test nuovi** (in `test_vetrina_fabbrica.py`, sul flusso sintetico):
- P1: portafoglio di due strategie. L'elenco unico ha tutte le righe delle due, in ordine d'ingresso; i trade sono la
  somma dei trade.
- P2: «3, 1» = «1, 3» = «1, 3, 3»: stesso file, stessi numeri al bit.
- P3: le colonne in dollari dei contributi sommano al risultato del portafoglio, con MM e senza.
- P4: due strategie sulla stessa moneta nella stessa barra aprono tutte e due. Con la leva che taglia, il trade compare
  in «toccati dalla leva».
- P5: si ferma su un numero non entrato in cassaforte e su un numero «stessa famiglia».
- P6: «3 ETH 2» apre il trade giusto; «ETH 2» con più strategie si ferma con il messaggio.
- P7: le sessioni di più strategie usano un solo DataFrame dell'in-sample per moneta.
- In `test_notebook_fabbrica.py`: il campo `numeri` e la chiamata nuova.
- Scritti in più: V6b (quello che la cella 5 mostra), P0 («tutte» = le entrate, ordinate per numero; «3, 1» = «1, 3»),
  P7 esteso (la cella 8 intera non modifica il DataFrame condiviso dell'in-sample), P7b, V5b, 6c nel test del
  notebook. Per P1–P7 il flusso sintetico gira con le soglie delle famiglie oltre 1, così ogni strategia è una famiglia
  a sé: quattro «scelta» long sulla stessa moneta, tre in cassaforte.

Prima della PR: la suite completa (`python suite_rapida.py --tutte`).

## §7 · Tempi e memoria

**Tempi** (stime da misurare nella PR, sul PC, 5 monete M15). Dopo la PR 1 della velocità una strategia costa circa
20 s (in-sample e sessioni) più il Monte Carlo, circa 12–15 s per circa 860 trade di selezione.

| | 1 strategia | 10 strategie |
|---|---|---|
| sessioni e trade dell'in-sample | circa 20 s | circa 3 min 20 s (20 s × 10) |
| Monte Carlo del MM (cresce con i trade) | circa 15 s | circa 2–2,5 min |
| stress test | circa 7 s | circa 1 min |
| verifica dei trade | circa 3 s | circa 30–60 s |
| **in tutto**, cassaforte già aperta | **circa 45 s** | **circa 7–8 min** |

Con un numero solo il tempo è quello di oggi.

**Memoria con 10 strategie.** Oggi il picco è di circa 2,75 GB con una strategia. Con 10:
- gli indicatori dell'in-sample, condivisi: **+0** rispetto a oggi. Senza condivisione sarebbero +5 GB (9 copie da
  circa 580 MB): per questo si condividono (§5);
- le cache: un tetto solo di 800 MB per tutte le 50 sessioni, come oggi (D5). Una cache piena ricalcola, quindi i
  risultati non cambiano e la verifica costa qualche secondo in più;
- la banda prevista del grafico: 10.000 storie × circa 14.500 trade = **circa 1,2 GB**, più una copia per i
  percentili. È il pezzo che pesa di più.

**Picco stimato: circa 5 GB** (sta su Colab, 12 GB). Cresce con il numero di trade del portafoglio, non con il numero
di strategie in sé.

**Misure (11/12, sul PC, codice di questa PR).** Dati veri: la ricerca `20261211_afc072988289` di Mattia (Binance
perpetual BTC, ETH, XRP, SOL, ADA, M30), su una copia, senza toccare il suo conto e il suo registro. Parametri della
cella: 10.000 $, drawdown 20 %, 1 anno, rischio fisso, leva 0, simulazioni piene. Ogni misura gira in un processo nuovo,
con la cassaforte già aperta; il picco è la memoria del processo durante la sola cella 8.

| cella 8 | strategie | trade in selezione | trade fuori campione | tempo | picco di memoria |
|---|---|---|---|---|---|
| main di oggi, «1» | 1 | 274 | 464 | 48 s | 1,41 GB |
| questa PR, «1» | 1 | 274 | 464 | 46 s | 1,42 GB |
| questa PR, «tutte» | 10 | 2.908 | 4.990 | 2 min 13 s | 4,26 GB |

- Con «1» il riassunto `mm/<strategia>.json` è **identico byte per byte** a quello del codice di main, a parte la riga
  `quando`, l'ora del lancio.
- Con 10 strategie il tempo è 2 min 13 s, meno della stima (7–8 min): la parte che costa di più non cresce di 10
  volte. Il picco, 4,26 GB, è sotto la stima (circa 5 GB).
- Riaprire la cassaforte, prima della cella 8, costa 24–62 s: è il tempo della cella 7, che non cambia.

## §8 · Le domande per Mattia e le decisioni (11/12)

| # | Domanda | Consiglio | Decisione di Mattia |
|---|---|---|---|
| D1 | «Simili» conta le *altre* strategie della famiglia («0» = nessuna parente), oppure anche lei stessa («1» = sola)? | **Le altre**: «simili 0» si legge da solo. | **Le altre.** |
| D2 | Il file di un portafoglio ha «membri», «contributi» e la colonna «numero» nella verifica, che il file di una strategia sola non ha. Va bene? L'alternativa è aggiungerli anche al file di una strategia (scheda versione 5): una forma sola, ma `mm/<strategia>.json` non sarebbe più identico al bit a oggi. | **Va bene così**: tiene la prova al bit che hai chiesto. La differenza è solo nel file, non nei conti. | **Va bene così.** |
| D3 | Nome del file di un portafoglio: con i numeri della 5 (`portafoglio_1-3-5-153.json`) o con un'impronta degli id (`portafoglio_9f2c….json`)? | **Con i numeri**: si legge. Gli id stanno comunque dentro il file. | **I numeri.** |
| D4 | Nel campo `numeri`, anche la parola «tutte» = tutte le strategie entrate in cassaforte in questo tratto? Non scarta niente ed è la scelta che il 3.6 consiglia. | **Sì**: è il modo più semplice di scegliere senza guardare la cassaforte. | **Sì, «tutte»**: le strategie entrate in cassaforte, ordinate per numero. |
| D5 | La riga del MM sul rischio («rischio = distanza dallo stop + costi», o la frase per lo stop spento) oggi parla della strategia. Con più strategie, una frase sola che valga per tutte: «lo stop di ogni strategia (con lo stop spento, la soglia al 90° percentile) + costi»? | **Sì**, sempre, anche con una strategia: è solo testo, i conti non cambiano. | **Sì.** Aggiunta del revisore: la frase unica sta solo nel testo mostrato, non dentro `mm/<strategia>.json` né nelle tabelle della foto; se ci finisse, con una strategia sola resterebbe quella di oggi. |

## §9 · Il lavoro

Una PR sola, ramo `portafoglio-cella8`, dopo il via di Mattia su questo documento.

1. Commit 1: la foto della cella 8 e della cella 5 di oggi, con il codice di oggi.
2. Commit 2: cella 5.
3. Commit 3: sessioni per strategia e moneta, indicatori condivisi, elenco unico, contributi, riassunto, notebook.
4. Test P1–P7 e V4–V6, suite completa, misure di tempo e memoria su 1 e su 10 strategie (in questo documento),
   `docs/81` e `docs/00`.

Stima: circa 6–8 ore (codice 3 h, test 2–3 h, suite completa e misure 1–2 h).
