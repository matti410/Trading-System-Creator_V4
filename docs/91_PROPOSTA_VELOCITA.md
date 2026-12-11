# 91 · Proposta: quattro lavori di velocità (F1–F4)

**Proposta del 10/12/2026; decisioni di Mattia l'11/12 (§6: tutte come i consigli); PR 1 (F1 + F2 + D5) scritta
l'11/12, nella PR #138 (in main); PR 2 (F3 + F4) scritta l'11/12, nella PR #139 (in bozza).** Mattia ha deciso di fare quattro lavori di velocità. Le tre regole valgono
per tutti e quattro:

1. **risultati identici al bit**: stessi trade, tabelle, prove nel conto, schede;
2. **nessun pezzo che scarti strategie**: si cambia solo il modo di fare i conti, mai cosa si conta;
3. **una strada sola**: niente interruttori, niente «versione veloce» accanto a quella vecchia.

## Indice
- §1 · Il «prima»: tempi misurati oggi sul PC, con i dati veri
- §2 · F1 · Indicatori salvati su disco
- §3 · F2 · Cella 8: il Monte Carlo del MM con numba, e la memoria
- §4 · F3 · Cella 1: i cinque percentili in un passaggio, `in_comune` più leggero
- §5 · F4 · Ricerca: un solo gruppo di processi
- §6 · Le domande per Mattia
- §7 · Le due PR e i tempi di lavoro

## §1 · Il «prima»: tempi misurati oggi sul PC, con i dati veri

Misure del 10/12/2026 sul PC di Mattia (6 processori), **senza cambiare il codice** (cronometri messi da fuori, in una
cartella di prova). Dati: Binance perpetual BTC, ETH, XRP, SOL, ADA, M15, i CSV di Google Drive di oggi; ricerca
`20261210_f3a4234a9903` di Mattia (copiata, così né il suo conto delle prove né il suo registro sono stati toccati).

**Indicatori (`dati.indicatori_fabbrica`), un pezzo per moneta** (79 colonne, tutte numeri decimali):

| moneta | ricerca | ricerca + selezione | tutto (con la cassaforte) |
|---|---|---|---|
| BTC | 7,9 s | 12,3 s | 15,5 s |
| ETH | 7,8 s | 12,2 s | 15,2 s |
| XRP | 7,9 s | 12,4 s | 15,7 s |
| SOL | 6,3 s | 10,7 s | 13,8 s |
| ADA | 7,7 s | 14,6 s | 15,7 s |
| **5 monete** | **37,6 s** | **62,2 s** | **75,9 s** |

Chi li ricalcola oggi, a ogni lancio di cella: cella 1 (ricerca), cella 3 (ricerca all'inizio, ricerca + selezione
alla selezione), cella 6 (ricerca, poi ricerca + selezione), cella 7 (tutto), cella 8 (tutto, se la cassaforte non è
già in memoria, e ricerca + selezione per l'in-sample: a **ogni** strategia).

**Cella 1 la prima volta** (classifica e valori degeneri rifatti da zero): **7 min 0 s** = 37 s di indicatori + 6 min
13 s di studio. Dentro lo studio:

| pezzo | tempo |
|---|---|
| i 5 percentili mobili e la media a 20 barre dei trigger generati (`trigger.livello`, 3.945 chiamate) | **3 min 8 s** |
| l'indicatore di ogni ricetta (`ricette.calcola`, 840 chiamate) | 58 s |
| `classifica.in_comune` (2 chiamate, una per lato) | **54 s** |
| gli attraversamenti (`trigger.attraversa`) | 22 s |
| il resto (maschere, classifica) | ~51 s |

Memoria della cella 1: **picco 6,4 GB**. La classifica rifatta ha la stessa impronta di quella di Mattia
(`studio_b482e8c4af9c`).

**Cella 3 rilanciata** (ricerca già finita, si rilegge): 38 s, quasi tutti di indicatori. **La ricerca di oggi**: 5 min
17 s (316,5 s nel riepilogo). **Avvio di un gruppo di 3 processi**: 7–8 s, più 3 s per le prime teorie (i processi
partono con la memoria vuota); a ogni processo arrivano **364 MB** di dati.

**Cella 8** sulla strategia `5dc4154215419be3f262` (entrata in cassaforte; 10.000 $, drawdown 20 %, 1 anno, rischio
fisso, leva 0, come l'ha lanciata Mattia; 863 trade nella selezione, 1.447 fuori campione). Il riassunto
`mm/<strategia>.json` rifatto è uguale a quello di Mattia. In una sessione nuova (cassaforte non ancora in memoria):

| pezzo della cella 8 | tempo |
|---|---|
| riaprire la cassaforte (`esito_cassaforte`), di cui indicatori «tutto» 76 s | 2 min 4 s |
| aprire le 5 sessioni, cioè gli indicatori ricerca + selezione dell'in-sample | 1 min 2 s |
| money management, di cui **Monte Carlo a giorni 2 min 26 s** (10 chiamate; la calibrazione da sola 2 min) | 2 min 33 s |
| stress test | 7 s |
| verifica dei trade | 3 s |
| **in tutto** | **5 min 49 s** |

Memoria della cella 8 (tutto il processo, comprese le celle prima): 2,3 GB all'apertura, **picco 2,75 GB** nello stress
test. Il revisore, sui dati sintetici, ha visto finire 7 GB nella verifica dei trade (vedi §3, memoria).

## §2 · F1 · Indicatori salvati su disco

**In una frase:** gli indicatori di un pezzo si calcolano una volta, si salvano in un file, e le volte dopo si rileggono
se i dati e il codice sono gli stessi.

**Le decisioni di Mattia (già prese).** Un file per moneta, timeframe e tipo di pezzo, sovrascritto quando cambia;
niente file vecchi. Dentro il file l'impronta: le barre del pezzo (date, OHLCV, volume comprato) + il codice che calcola
gli indicatori. Impronta uguale = si rilegge; diversa, o file rotto = si ricalcola e si sovrascrive. Tutti i punti
passano da una funzione sola. Niente «indicatori sul tutto e poi taglio» (EMA e simili dipendono da dove si parte).

**La funzione sola** (in `engine/fabbrica/dati.py`):

    indicatori_pezzo(pezzi, tipo, cassaforte=None) -> pd.DataFrame

- `pezzi` = i `Pezzi` di una moneta (sanno symbol, timeframe, ricerca, selezione); `tipo` = `"ricerca"`,
  `"ricerca+selezione"` o `"tutto"`; `cassaforte` = le barre della cassaforte, solo per `"tutto"` (le dà
  `apri_cassaforte`, cioè solo dopo il permesso: senza, la funzione si ferma).
- Fa: attacca le barre del tipo, calcola l'impronta, apre il file; se l'impronta è quella rende il DataFrame letto,
  altrimenti chiama `indicatori_fabbrica` (che resta com'è: è il calcolo), scrive il file e rende il DataFrame.
- Scrittura sicura: prima `nome.tmp`, poi si rinomina (come gli altri file della fabbrica): un'interruzione a metà non
  lascia un file mezzo scritto con il nome buono.

I sei punti che oggi chiamano `indicatori_fabbrica` passano da qui: `vetrina_fabbrica._studio` (ricerca),
`ricerca.studia` e `ricerca.prepara` (ricerca), `ml._valutatore_ricerca` (ricerca), `selezione.pezzo_selezione`
(ricerca + selezione), `sessione.in_sample` (ricerca + selezione), `cassaforte.pezzo_cassaforte` (tutto). Il resto del
loro codice non cambia.

**Tre file per moneta, non quattro.** L'in-sample della sessione (cella 8) e il pezzo della selezione (celle 3 e 6)
sono **le stesse barre** (ricerca + selezione attaccate, nello stesso modo): stessa impronta, stesso file. Se un giorno
non lo fossero più, l'impronta lo vedrebbe e il file si rifarebbe (domanda D3).

**L'impronta.** Due parti, scritte nel file accanto agli indicatori:
- *dati*: `impronta_pezzo` di oggi (sha256 di date, OHLCV e volume comprato), sulle barre attaccate; costa 0,02–0,03 s;
- *codice*: sha256 dei file `.py` di `engine/` più le versioni di numpy, pandas, TA-Lib e numba. Qualunque cambio del
  motore rifà i file una volta (circa 3 minuti); un file di indicatori non resta mai «vecchio» per sbaglio (domanda D2).
  **Aggiunta del revisore (11/12, decisa da Mattia):** nell'impronta del codice entrano anche le impostazioni globali
  del motore che cambiano gli indicatori, cioè la giornata attiva (`livelli.giornata_attiva`) e il rollover attivo
  (`quarantena.rollover_attivo`). Oggi nella fabbrica sono sempre quelle crypto (`imposta_mercato_crypto`), ma un file
  calcolato con impostazioni diverse non deve mai essere riletto.

**Formato: pickle** (il formato di Python per salvare un oggetto così com'è), un dizionario `{impronta_dati,
impronta_codice, df}`. Perché: le 79 colonne e l'indice in UTC tornano **identici al bit** (provato su tutti i 15 file:
15 su 15 uguali, colonna per colonna, compresi tipi e ordine); si rilegge in 0,03–0,09 s per file; non serve installare
niente (parquet vorrebbe `pyarrow`, che sul PC non c'è). Un file che non si legge (pandas cambiato, file troncato) è un
«file rotto»: si ricalcola. Il pickle si legge solo dalla cartella della fabbrica e solo se l'ha scritto la fabbrica.

**Dimensione su disco** (5 monete, M15, dati di oggi): ricerca 363 MB, ricerca + selezione 578 MB, tutto 724 MB:
**1,6 GB** in tutto. Con le date nuove (ogni giorno la cella 1 sposta i confini) i tre file di ogni moneta si
sovrascrivono: lo spazio resta quello.

**La cartella** (domanda D1, decisa A). `dati_indicatori/` dentro la cartella del progetto, sulla macchina dove gira il
notebook (sul PC `…\Trading-System-Creator_V4\dati_indicatori\`; su Colab `/content/Trading-System-Creator_V4/
dati_indicatori/`), fuori da Google Drive e fuori da GitHub (si aggiunge al `.gitignore`). Una regola sola per tutte e
due le macchine. I collaudi non la toccano: `suite_rapida.py` dà a ogni suite una sua cartella temporanea (variabile
d'ambiente `TSC_INDICATORI`), cancellata alla fine, così le suite che girano insieme non condividono file. Su Drive, invece, ogni giorno si caricherebbero 1,6 GB di file nuovi. Su Colab i file si perdono a fine
sessione: la prima cella che li usa li rifà (circa 3 minuti), le celle dopo li rileggono.

**Come arrivano ai processi della ricerca.** Oggi il processo principale impacchetta i DataFrame e li manda a ogni
processo: 364 MB a testa. Con F1 manda solo **il percorso del file e l'impronta**; ogni processo legge il file da sé
(meno di mezzo secondo) e controlla l'impronta. Stesso DataFrame al bit, meno memoria in transito.

**Esempio numerico.** Oggi una giornata tipo (cella 1, cella 3, cella 6, cella 7 e la cella 8 su tre strategie) rifà
gli indicatori così: 37,6 (cella 1) + 37,6 + 62,2 (cella 3) + 37,6 + 62,2 (cella 6) + 75,9 (cella 7) + 3 × 62,2 (cella
8) ≈ **500 s, oltre 8 minuti**, e ogni rilancio di una cella li ripaga. Con F1: 37,6 + 62,2 + 75,9 ≈ **3 minuti** la
prima volta, poi meno di un secondo a cella. Rilanciare la cella 1 passa da circa 45 s a pochi secondi; la cella 3
rilanciata da 38 s a 1–2 s.

**Memoria.** In memoria nulla cambia (lo stesso DataFrame); su disco 1,6 GB.

**Come si prova l'identità** (test nuovi in `test_fabbrica_dati.py`, dati sintetici della suite):
1. il DataFrame riletto dal file è uguale al bit a `indicatori_fabbrica` (ogni colonna, tipo, ordine, indice);
2. una barra cambiata (un prezzo, un volume comprato, una data) → si ricalcola e il file si sovrascrive;
3. il codice cambiato (impronta del codice diversa) → si ricalcola;
4. file troncato o illeggibile → si ricalcola, senza errore;
5. `"tutto"` senza le barre della cassaforte → si ferma;
6. dopo due giri con dati diversi resta un file solo per moneta, timeframe e tipo;
7. il flusso intero sui dati sintetici (celle 1→8, già nei test della vetrina) dà le stesse tabelle, gli stessi trade,
   le stesse prove nel conto e la stessa scheda la prima volta (file calcolati) e la seconda (file riletti), con 1 e 3
   processi;
8. (aggiunta del revisore) impostazioni globali diverse (giornata FX, rollover attivo) → l'impronta cambia e si
   ricalcola; tornate quelle crypto si ricalcola di nuovo;
9. il test del veleno della cassaforte passa anche con i file salvati: la ricerca avvelenata trova sul disco i file
   della ricerca pulita, compreso «tutto», e nessun file «tutto» è letto o scritto prima del permesso; dopo il permesso
   il «tutto» della cassaforte pulita non vale (impronta diversa) e si ricalcola.

**Fatto nella PR 1 (11/12).** Test 1–6 e 8: `test_fabbrica_dati.py` 54–61; test 7: `test_vetrina_fabbrica.py` V1 e V2
(nel confronto dei file resta fuori solo la durata in secondi di `riepilogo.json`, e con 3 processi `config.json`, che
scrive il numero dei processi); test 9: `test_fabbrica_cassaforte.py` 21b e 22b.

**Rischi.** (a) Un file letto «sbagliato» senza accorgersene: lo esclude l'impronta, che si controlla sempre prima di
usare il DataFrame. (b) Spazio: 1,6 GB per lista di 5 monete M15; con altri timeframe o altre liste i file si sommano
(un M1 sarebbe circa 15 volte tanto). (c) La cassaforte su disco: il file «tutto» contiene indicatori calcolati anche
sulle barre della cassaforte. Si scrive e si legge solo con il permesso (servono le barre della cassaforte per
l'impronta), come oggi; il CSV con quelle barre sta comunque già sul disco.

## §3 · F2 · Cella 8: il Monte Carlo del MM con numba, e la memoria

**In una frase:** lo stesso Monte Carlo a giorni interi, con gli stessi numeri casuali, ma i conti fatti da codice
compilato (numba) invece che da cicli Python.

**Cosa cambia** (in `engine/money_management.py`):
- `_montecarlo_giorni(tabella, capitale, frazioni, n_trade, n_sim, limiti, seed, percorsi, indici) -> dict`: stessa
  firma, stesso risultato (`{f: {finale, drawdown_pct, saltati, leva, bloccato[, percorsi]}}`). Dentro: i numeri
  casuali si estraggono come oggi (`np.random.default_rng(seed).integers(...)`, in Python: **stesse estrazioni**), poi
  un nucleo compilato `_mc_giorni_nb(...)` fa il giro su simulazioni, giorni ed eventi.
- Il nucleo rifà, per ogni trade, il conto di `_lotti` (rischio, lotti arrotondati al passo, minimo, massimo, tetto
  della leva sul nozionale aperto, codici dei trade saltati) con le stesse operazioni nello stesso ordine.
- `_Giorni` (gli eventi di ogni giorno) resta com'è: si prepara una volta in Python e si passa al nucleo.
- Chi lo usa non cambia: `calibra`, `controlla_storia`, `tabella_controllo`, `banda`, `percentile_drawdown` passano già
  da `montecarlo_mm`, che con la colonna `giorno` (sempre, nella fabbrica) chiama `_montecarlo_giorni`.

**Perché i numeri restano identici al bit.** Ogni simulazione oggi è già indipendente dalle altre: numpy fa le stesse
operazioni su 10.000 simulazioni insieme. Il nucleo fa le stesse operazioni una simulazione alla volta, con gli stessi
numeri in virgola mobile: nessuna somma riordinata, niente `fastmath`, l'arrotondamento `np.round(x, 10)` scritto come
lo fa numpy (moltiplica per 10¹⁰, arrotonda all'intero pari, divide), e `np.maximum` che tiene i NaN come numpy.

**Numba senza riserva.** numba 0.68.0 è già fra le versioni bloccate e la cella Avvio lo installa. Il nucleo non ha una
seconda versione «senza numba»: una strada sola (domanda D4).

**Tempo (provato).** Ho scritto il nucleo in una cartella di prova, fuori dal repo, e l'ho confrontato con
`_montecarlo_giorni` di oggi su una tabella grande come quella della strategia misurata (863 trade, 1–5 trade al giorno,
limiti per trade, leva 2):

| chiamata | oggi | con numba | risultati |
|---|---|---|---|
| calibrazione: 30 percentuali × 10.000 storie × 431 trade | 63,0 s | **5,2 s** | identici al bit |
| banda: 10.000 storie × 1.447 trade, con i percorsi | 6,8 s | **0,7 s** | identici al bit |
| caso duro: perdite forti, capitale che si brucia, leva che taglia | — | — | identici al bit |

**Esempio numerico.** Il Monte Carlo della cella 8 misurata passa da 2 min 26 s a circa 12–15 s. Con F1 (indicatori
riletti) la cella 8 intera passa da **5 min 49 s a circa 1 min 20 s** in una sessione nuova (il resto è il motore che
rifà i trade della cassaforte, 48 s) e a circa 30 s se la cella 7 è appena stata lanciata (la cassaforte è già in
memoria).

**Memoria: cosa ho misurato.** Sulla strategia misurata il picco è 2,75 GB: non è il Monte Carlo a pesare (+0,4 GB), ma
quello che si apre prima: i DataFrame di 5 monete (tutto + ricerca + selezione, circa 270 MB per moneta) e le memorie
dei calcoli (le «cache»). Il punto debole è proprio qui: **ognuna delle 10 cache della cella 8** (in-sample e tutto, per
5 monete) ha un tetto suo di 800 MB, quindi in tutto possono arrivare a **8 GB**, più i 1,5 GB della cassaforte. La
verifica dei trade ricalcola trigger e filtri barra per barra e riempie quelle cache: è lì che il revisore ha finito i
7 GB.

**Come ridurla senza cambiare i risultati** (domanda D5): le 10 cache della cella 8 usano **un tetto solo**, 800 MB in
tutto (la `MemoriaComune` che la ricerca usa già, `cache.py`), invece di 800 MB ciascuna. Una cache piena butta i valori
usati meno di recente e, se servono di nuovo, li ricalcola: stesso numero, un po' di tempo in più. Tetto teorico della
cella 8: da 8 GB a 0,8 GB (più la cassaforte). In più il nucleo numba scrive i percorsi della banda già completi, senza
le due copie che fa oggi (10.000 × 1.448 numeri = 116 MB a copia).

**Come si prova l'identità** (test nuovi in `test_money_management.py`):
1. nel test resta una copia del `_montecarlo_giorni` di oggi (il «riferimento»); si confrontano tutti i risultati,
   array per array, al bit, su tabelle sintetiche con 1, 2 e 5 trade nello stesso giorno, trade che si accavallano fra
   giorni diversi, limiti per trade (minimo, passo, massimo, leva) e senza limiti, leva che taglia, trade saltati, capitale
   che va a zero, `percorsi=True`, indici scritti a mano con il −1 (i tratti di storia vera di `controlla_storia`);
2. la cella 8 sul flusso sintetico della suite: il file `mm/<strategia>.json` e le tabelle (percentuale scelta, tabella
   di calibrazione, storia vera, banda, tabella di controllo) uguali prima e dopo;
3. stesso seme → stesse estrazioni (si confronta la matrice degli indici).

**Fatto nella PR 1 (11/12).** Test 1 e 3: `test_money_management.py` J1–J3 (148 confronti, con storie a zero, leva che
taglia e trade saltati), più J4 (calibra, controlla_storia, banda, tabella_controllo, percentile_drawdown al bit); la
copia di prima è `montecarlo_giorni_di_prima`. Test 2: `test_vetrina_fabbrica.py` V3. D5: `sessione.sessioni` apre una
`MemoriaComune` sola per le cache di tutte le monete; `apri_sessione` da sola ne ha una per le sue due cache.

**Rischi.** (a) Un dettaglio dei conti scritto diverso da numpy (un arrotondamento, un NaN): lo prende il test 1, che
confronta al bit. (b) La prima chiamata compila il nucleo (qualche secondo; con la cache di numba solo la prima volta
sulla macchina).

## §4 · F3 · Cella 1: i cinque percentili in un passaggio, `in_comune` più leggero

### I percentili

**In una frase:** i livelli P10, P25, P50, P75, P90 di una ricetta (sulle ultime 500 barre, barra esclusa) si calcolano
tutti insieme, in un passaggio solo sulla serie, invece che con cinque passaggi di pandas.

**Cosa cambia** (in `engine/generatore/trigger.py`):
- nuova `percentili_mobili(x: pd.Series) -> dict` = `{"P10": serie, …, "P90": serie}`: un nucleo numba scorre la
  serie tenendo in ordine i valori della finestra di 500 barre (entra la barra nuova, esce la più vecchia) e legge i
  cinque percentili con la stessa formula di pandas (`rolling(500, min_periods=500).quantile(q)`, interpolazione
  lineare: posizione q × (n − 1) fra i due valori vicini), poi `.shift(1)` come oggi;
- `evento(...)`: alla prima richiesta di un livello P di una ricetta mette in cache tutti e cinque; `livello(x, "P25")`
  passa dalla stessa funzione (una strada sola). ZERO e MEDIA20 restano come sono.

**Tempo (provato).** Nucleo scritto in una cartella di prova e confrontato con pandas su **tutte le 112 ricette del
catalogo × 5 monete** (pezzo di ricerca, dati veri): 2.800 serie, **2.800 identiche al bit** (compreso il segno dello
zero); pandas 172 s, un passaggio numba 36 s.

**Esempio numerico.** Nella cella 1 i percentili e la media a 20 barre costano oggi 3 min 8 s; con F3 circa 40 s.

### `in_comune`

**In una frase:** stesse quote e stessi posti, ma per ogni trigger si contano le barre in comune solo con i trigger più
in alto, passando barra per barra, invece di costruire in memoria la tabella intera «ogni trigger con ogni trigger».

**Cosa cambia** (in `engine/fabbrica/classifica.py`, `in_comune(eventi) -> list[tuple]`, stessa firma): si prepara una
volta, per ogni barra, l'elenco dei trigger che ci scattano (in ordine di classifica); poi un nucleo numba, per ogni
trigger, scorre le sue barre e conta quante volte ritrova ciascun trigger più in alto. La quota più alta e il posto si
scelgono come oggi (a parità, il primo). Sono conti fra numeri interi: il risultato è lo stesso per costruzione.

**Tempo e memoria (provati sui dati veri**, la lista long della cella 1: 1.491 trigger, 76 milioni di barre-evento):
oggi 47,5 s e +3,1 GB di memoria; con numba **29,8 s e +1,4 GB**, quote e posti identici. Ho provato anche due
varianti: a blocchi con scipy (40 s, +2,6 GB) e numba su più processori (23 s, ma con i thread: una complicazione in
più per 7 s); propongo la prima, la più semplice.

**Esempio numerico.** Cella 1 la prima volta: oggi 7 min 0 s; con F3 circa **4 min 15 s** (percentili −2 min 28 s,
`in_comune` −20 s circa); la memoria che `in_comune` aggiunge scende da 3,1 a 1,4 GB.

**Come si prova l'identità** (test nuovi in `test_generatore.py` e `test_fabbrica_generatore.py`):
1. `percentili_mobili` contro `rolling(500).quantile(q).shift(1)` di pandas, al bit (compreso il segno dello zero), su:
   serie casuali, serie con tanti valori uguali, con NaN sparsi e a blocchi, con ±infinito, più corte di 500 barre, e
   su ogni ricetta del catalogo sul dataset sintetico;
2. le maschere di tutti i trigger generati, prima e dopo, uguali;
3. `in_comune` nuovo contro quello di oggi (copia nel test) su liste casuali con parità, trigger vuoti, barre ripetute;
4. lo studio della cella 1 sul flusso sintetico: `studio.json` uguale byte per byte.

**Rischi.** Un caso limite dove pandas fa qualcosa di particolare (finestra con NaN, valori uguali): lo coprono i test
1 e 2. Lo zero con segno (−0 e +0) non cambia nessun attraversamento, ma il test lo controlla comunque.

**Fatto nella PR 2 (11/12).** `trigger.percentili_mobili` (nucleo `_percentili_nb`) tiene la finestra in ordine come la
skiplist di pandas: la barra nuova entra dopo i valori uguali, esce il primo valore uguale a quello vecchio, così anche
lo 0 con segno sta nello stesso posto; ±infinito contano come NaN, come fa pandas. `livello(x, "P25")` ed `evento`
passano da lì (alla prima richiesta di un P di una ricetta entrano in cache tutti e cinque); ZERO e MEDIA20 come prima.
`classifica.in_comune` (nucleo `_in_comune_nb`): per ogni barra i trigger che ci scattano, in ordine di classifica; per
ogni trigger le sue barre, contate con i trigger più in alto; a parità il primo. Test 1: `test_generatore.py` G1–G6
(G2 prova il −0 anche con una finestra di 5 barre, dove la formula cade su un valore solo: con 500 barre cade sempre
fra due valori e il −0 non può uscire); test 2: G7 (2.984 trigger); test 3: `test_fabbrica_generatore.py` F3a–F3b,
contro la copia `in_comune_di_prima`; test 4: F3c (studio.json di 12 ricette generate e 8 blocchi, byte per byte,
contro i percentili di pandas e la copia di prima). Sui dati veri (5 monete, config della ricerca
`20261210_f3a4234a9903`) lo studio.json «prima» e «dopo» è identico byte per byte.

| cella 1 la prima volta (dati veri, 5 monete M15) | prima | dopo |
|---|---|---|
| indicatori (calcolati e salvati) | 38 s | 39 s |
| studio (valori degeneri e classifica) | 6 min 0 s | **3 min 19 s** |
| in tutto (con la lettura dei dati) | 6 min 43 s | **4 min 6 s** |
| picco di memoria del processo | 6,45 GB | **4,07 GB** |

Il «prima» è il codice di main con la PR 1 (6b589bf). Un primo tentativo del «prima» si è fermato per memoria finita
dentro il vecchio `in_comune` (non trovava 581 MB per la tabella «ogni trigger con ogni trigger»); il secondo, con il
PC più libero, è quello della tabella.

## §5 · F4 · Ricerca: un solo gruppo di processi

**In una frase:** i processi della ricerca partono una volta sola e lavorano su turno 1, turno 2 e altopiano, invece di
ripartire tre volte (e di ricevere tre volte i dati).

**Cosa cambia** (in `engine/fabbrica/ricerca.py`):
- `lancia(...)`: apre il gruppo di processi una volta, prima del turno 1, dentro un blocco `with` che lo chiude alla fine
  (anche dopo un errore o un'interruzione ■); lo passa ai tre turni;
- `_in_ordine(funzione, compiti, gruppo)`: usa il gruppo ricevuto (`gruppo.imap`, un compito alla volta, nell'ordine
  dei compiti) invece di crearne uno; con 1 processo lavora qui, come oggi;
- `_inizia` (cosa fa ogni processo quando parte) resta com'è; con F1 riceve i percorsi dei file al posto dei DataFrame.

**Perché i risultati non cambiano.** Quello che un processo si porta da un turno all'altro è solo memoria di calcoli
già fatti (maschere, soglie, esiti dei valori degeneri): ricalcolarli o rileggerli dà lo stesso numero. I risultati si
scrivono nell'ordine delle teorie, come oggi. Con 1 processo il codice è quello di oggi.

**Tempo e memoria (misurati).** Ogni gruppo costa 7–8 s per partire e circa 3 s per scaldare la memoria: due gruppi in
meno = **circa 20 s in meno per ricerca** (sulla ricerca di oggi, 5 min 17 s, il 6 %). I dati mandati ai processi: oggi
364 MB × 3 processi × 3 gruppi ≈ 3,3 GB di passaggi; con un gruppo solo 1,1 GB (con F1, pochi byte: i percorsi).

**Esempio numerico.** Ricerca di oggi: 5 min 17 s → circa 4 min 57 s. Una ricerca che si ferma dopo il turno 1 (budget
o interruzione) non guadagna niente.

**Come si prova l'identità** (test in `test_fabbrica_ricerca.py`): la stessa ricerca sintetica con 1 e con 3 processi
dà gli stessi file (`passo_1.jsonl`, `turno_2.jsonl`, `passo_2.jsonl`, `selezione.json`, le prove) byte per byte; la
ripresa dopo un'interruzione a metà di ogni turno (`ferma_dopo`) dà lo stesso risultato della ricerca senza
interruzioni; dopo `lancia` non restano processi aperti.

**Rischi.** Se il ciclo di un turno si ferma a metà (interruzione o `ferma_dopo`), i compiti già mandati ai processi
vanno chiusi prima di uscire: lo fa il blocco `with` (oggi lo fa ogni gruppo per conto suo). Il guadagno è piccolo
rispetto agli altri tre lavori: lo dico per onestà, la decisione è già presa.

**Fatto nella PR 2 (11/12).** `ricerca._Gruppo`: `lancia` lo apre con un blocco `with` attorno a turno 1, turno 2 e
altopiano, e `_in_ordine(funzione, compiti, gruppo)` lo riceve. Un dettaglio: i processi partono alla **prima teoria da
fare**, non prima del turno 1, così una ricerca già finita (la cella 3 rilanciata) non avvia processi, come prima.
All'uscita dal blocco (fine dell'altopiano, fermata, errore o ■) il gruppo si chiude (`terminate` e `join`); la
selezione gira dopo, senza processi aperti. Con 1 processo (o un turno di una teoria sola) il codice di prima. Test:
`test_fabbrica_ricerca.py` 30b (con 3 processi un gruppo solo per i tre turni, nessun processo aperto dopo `lancia`,
rilanciare una ricerca finita non avvia processi), 30c (3 processi fermati a metà del turno 1, del turno 2 e
dell'altopiano, poi fino in fondo = 1 processo in una corsa sola: turno 1, turno 2, passo 2, selezione e prove
identici), 30d (un ■ a metà del turno 1 chiude tutti i processi; la ripresa finisce uguale).

| ricerca completa (dati veri, config di `20261210_f3a4234a9903`, 3 processi) | prima | dopo |
|---|---|---|
| preparazione (indicatori e studio riletti) | 0,8 s | 1,6 s |
| turno 1 (820 teorie) | 34,9 s | 32,6 s |
| turno 2 (3.530 teorie) | 44,6 s | **20,1 s** |
| altopiano (150 teorie) | 25,5 s | **10,0 s** |
| selezione | 92,1 s | 92,4 s |
| **in tutto** | **3 min 23 s** | **2 min 42 s** |

Il guadagno (41 s, più dei 20 s stimati) sono i due gruppi di processi in meno; la ricerca intera è già più corta dei
5 min 17 s della §1 perché con F1 gli indicatori si rileggono. Stessa ricerca, stessi file: `passo_1.jsonl`,
`turno_2.jsonl`, `passo_2.jsonl`, `selezione.json`, `prove_pc.csv`, `config.json` e `stato.json` identici byte per
byte fra «prima» e «dopo» (5.258 prove, 62 in selezione, 6 scelte). Misure su copie dei dati di Drive, in una cartella
di prova: né il conto delle prove né il registro di Mattia sono stati toccati.

## §6 · Le domande per Mattia

**Risposte di Mattia (11/12/2026): tutte come i consigli.** D1 = A (`dati_indicatori/` nel progetto), D2 = A (tutto
`engine/` più le versioni, con l'aggiunta del revisore: giornata e rollover attivi), D3 = tre file per moneta, D4 = sì
(numba obbligatorio), D5 = sì (un tetto solo per le cache della cella 8, nella PR 1).

| | domanda | consiglio |
|---|---|---|
| D1 | Dove stanno i file degli indicatori (1,6 GB per 5 monete M15)? A: `dati_indicatori/` nel progetto, sulla macchina dove gira il notebook (fuori da Drive). B: su Drive, accanto ai dati. | **A**: niente caricamenti da 1,6 GB al giorno su Drive; su Colab la prima cella della sessione li rifà (circa 3 min). |
| D2 | Cosa entra nell'impronta del codice? A: tutti i file `.py` di `engine/` più le versioni di numpy, pandas, TA-Lib, numba. B: solo i file che calcolano gli indicatori. | **A**: più semplice e senza rischio di dimenticare un file; costa un ricalcolo di 3 minuti dopo ogni modifica del motore. |
| D3 | Tre file per moneta (ricerca; ricerca + selezione, che serve anche all'in-sample della cella 8; tutto) invece di quattro? | **Sì, tre**: in-sample e selezione hanno le stesse barre, quindi lo stesso file. |
| D4 | Numba obbligatorio, senza una versione di riserva per quando manca? | **Sì**: una strada sola; numba è già fra le versioni bloccate e la cella Avvio lo installa. |
| D5 | Memoria della cella 8: le 10 cache delle sessioni con **un tetto solo di 800 MB** invece di 800 MB ciascuna (§3)? Non scarta niente: una cache piena ricalcola. | **Sì**: il tetto teorico scende da 8 a 0,8 GB; costa qualche secondo di ricalcolo nella verifica dei trade. Entra nella PR 1. |

## §7 · Le due PR e i tempi di lavoro

| PR | dentro | lavoro stimato | guadagno atteso |
|---|---|---|---|
| 1 | F1 + F2 (+ D5) | circa 6–8 ore: codice 3 h, test 2–3 h, suite completa e misure «dopo» 1 h | cella 8 da 5 min 49 s a circa 1 min 20 s; rilanci delle celle 1, 3, 6 da 40–100 s a pochi secondi; una giornata tipo risparmia oltre 5 minuti di indicatori |
| 2 | F3 + F4 | circa 4–5 ore: codice 2 h, test 1,5 h, suite e misure 1 h | cella 1 la prima volta da 7 min a circa 4 min 15 s; ricerca circa 20 s in meno |

Ogni PR: il codice, i test nuovi della §2–§5, la suite completa (`python suite_rapida.py --tutte`), e le stesse misure
della §1 rifatte sul PC con i dati veri, «prima» e «dopo» in una tabella nella descrizione della PR. Il merge lo fa
Mattia.
