# 89 · Proposta: il flusso nuovo (fabbrica e ML)

**Proposta del 08/12/2026, risposta all'incarico `88`. Solo testo: nel repo non c'è codice nuovo.** Dentro ci sono le
decisioni di Mattia dell'08/12 (`88` §4; una per una in §10). Restano aperti due punti sul MM (§10, D17 e D18). Dopo il
via si scrive il codice.

## Indice
- §1 · Il flusso in breve e il notebook
- §2 · Quattro idee che reggono tutto
- §3 · I passi 1–16: come si fa, cosa si riusa, cosa è nuovo, come si collauda
- §4 · I numeri di Mattia, la config, i testi delle celle
- §5 · Confini senza fughe
- §6 · Il conto delle prove
- §7 · Tempi e memoria misurati
- §8 · Prove di identità
- §9 · File toccati e installazione
- §10 · Le decisioni e i due punti aperti
- §11 · I lavori

## §1 · Il flusso in breve e il notebook

| cella | cosa fa, in una frase | Mattia scrive |
|---|---|---|
| Avvio | prepara il notebook e trova i dati | il nome del PC (come oggi) |
| 1 · Dati e classifica | aggiorna i dati e ordina i trigger per guadagno medio lordo a H barre, per lato | monete, timeframe, **H teorico** |
| 2 · Portafoglio e curva | prende i primi N trigger per lato e mostra il guadagno medio per ogni durata | **quanti long, quanti short** |
| 3 · La ricerca | prova i filtri a rotazione sul portafoglio, con i costi veri | **H long, H short** |
| 4 · L'imbuto | quante strategie restano a ogni passo | — |
| 5 · Le strategie rimaste | la tabella numerata | — |
| 6 · Il ML | due modelli (long e short) danno una probabilità a ogni trade; tabella per decili, da leggere | **la soglia di percentile, per lato** |
| 7 · La cassaforte | le strategie scelte, ML compreso, sull'ultimo pezzo | i numeri (come oggi) |
| 8 · MM, stress test, verifica | MM su selezione + cassaforte, con e senza; stress e verifica come oggi | come oggi |
| 9 · Le schede | come oggi | — |

Le celle di oggi 5, 6 e 7 (cassaforte, MM, schede) diventano 7, 8 e 9. Il gemello sparisce dalle celle e dalle schede.

## §2 · Quattro idee che reggono tutto

1. **Una sola preparazione dei dati.** `dati.indicatori_fabbrica(grezzo)` = gli indicatori di oggi più le colonne di
   flusso, agganciate **per data e ora**. La usano ricerca, selezione, cassaforte e in-sample: gli stessi quattro posti
   che oggi chiamano `aggiungi_indicatori`.
2. **Le scelte di Mattia stanno nella config.** La config si salva quando ha finito di scegliere (cella 3), con la sua
   impronta: scelte diverse = ricerca nuova.
3. **Il modello ML è un trigger in più.** Un blocco `ML` che dice «sì» sulle barre dove un trigger del portafoglio scatta
   e il percentile arriva alla soglia. I suoi sì/no si calcolano per tutte le monete insieme (la finestra è del lato, non
   della moneta); poi valutatore, cassaforte, MM e schede lo trattano come ogni altra strategia.
4. **Il trade di un evento è il trade del motore.** Per il ML serve il risultato di ogni evento, anche quando i trade si
   sovrappongono: si fa girare lo stesso ciclo del motore (`motore_veloce._ciclo`) su una finestra con quel solo
   segnale. Provato nelle misure: **12.866 trade del motore rifatti così, 0 diversi.**

## §3 · I passi

### Passo 1 · Dati
- **Come:** le 5 monete, il timeframe scelto, i tre pezzi di oggi. Il volume comprato a mercato entra nei pezzi accanto a
  OHLCV (oggi `leggi_csv` non lo legge) ed entra nell'impronta dei dati (`dati.impronta_pezzo`).
- **Si riusa:** `dati.carica_pezzi`, `Confini`, `PermessoCassaforte`, `vetrina_fabbrica.aggiorna_dati`,
  `exchange.leggi_volume_comprato`, `indicatori.colonne_flusso`, `indicatori.aggiungi_indicatori`.
- **Nuovo (`engine/fabbrica/dati.py`):** `_leggi` aggiunge la colonna `TakerBuyVolume`;
  `indicatori_fabbrica(grezzo: DataFrame) -> DataFrame`: le colonne di oggi più `sbil_W`, `accordo_W`, `assorb_W`,
  `pct_W` con W = 5, 14, 50, 200 (`delta` no: è in monete, non confrontabile).
- **Attenzione:** ad `aggiungi_indicatori` si passano solo le 5 colonne OHLCV. Se vedesse il volume comprato, toglierebbe
  le barre dove manca.
- **Collaudo:** le colonne di oggi identiche al bit; ogni colonna di flusso, a una data scelta, uguale a quella calcolata
  sul file grezzo alla stessa data; `verifica_lookahead` con `prepara=indicatori_fabbrica`.

### Passo 2 · Config
- **Come:** Mattia scrive H teorico (in barre) nella cella 1. Serve solo alla classifica e alla lunghezza della curva.
- **Si riusa:** `config.py` (controlli, `impronta_config`, `salva_config`), il budget.
- **Nuovo:** versione 8. Il campo `rosa` diventa `classifica` = `{orizzonte, min_eventi: 200, catalogo_generato: 1}`; campi
  nuovi `portafoglio` e `durata` (§4). Escono `orizzonti_barre`, `soglia_famiglia`, `rho_max`, `per_teoria_passo_1`.
- **Collaudo:** una config senza un campo, o con H non intero, si ferma dicendo quale; scelte diverse, impronte diverse.

### Passo 3 · Event study (cella 1)
- **Come:** per ogni trigger e lato, sul solo pezzo di ricerca: eventi e guadagno medio lordo a H barre (ingresso
  all'apertura della barra dopo, uscita alla chiusura della H-esima), in ATR con i bp accanto; il costo medio
  (commissione e un passo di prezzo) accanto, da leggere. Restano la quarantena, `min_eventi` = 200 (somma delle monete)
  e l'uscita dei degeneri.
- **Nota:** il motore esce all'apertura della barra successiva, che su un mercato 24/7 è quasi lo stesso prezzo.
- **Si riusa:** `generatore.togli_degeneri`, `segnali_trigger`, `base_moneta` (ridotta), `ControlloLista`.
- **Si toglie:** anche i processi in parallelo della misura (dura 1,5 secondi con uno).
- **Nuovo (`engine/fabbrica/classifica.py`, cioè `rosa_lista.py` con il nome nuovo):**
  - `base_moneta(df, pip, orizzonti, commissione, passo_pips) -> {H: {f, k, f_bp, k_bp, ok}}` (rendimento e costo di ogni
    barra);
  - `misura(basi, maschere, orizzonte) -> {lato: {eventi, lordo_atr, lordo_bp, costo_atr, costo_bp}}`;
  - in `generatore.py`: `classifica_dei_trigger(blocchi, lati, rimaste, basi, segnali, regole) -> DataFrame`, al posto di
    `rosa_dei_trigger`.
- **Collaudo:** su dati inventati un trigger con guadagno noto; sui dati veri, per 3 trigger, la media rifatta a mano dal
  CSV per data è la stessa; con costi diversi il lordo non cambia.

### Passo 4 · Classifica e scelta
- **Come:** per lato, i trigger sopra zero dal più alto (a pari merito, per nome). Mattia scrive quanti prenderne: sono il
  portafoglio. 0 = quel lato non si usa; un numero più grande di quelli sopra zero = tutti quelli sopra zero. Accanto a
  ogni riga, solo da leggere: quante barre ha in comune con il trigger più simile fra quelli sopra.
- **Nota:** un trigger generato scatta sulle stesse barre long e short: sta al massimo in una delle due liste.
- **Si riusa:** il salvataggio di oggi (`ricerca.scrivi_rosa` / `leggi_rosa`), `registro.FileProve`.
- **Nuovo:** `ricerca.studia(studio, pezzi) -> Studio` (degeneri, segnali, classifica); `scrivi_classifica` /
  `leggi_classifica`; `generatore.scegli_portafoglio(tabella, quanti) -> {lato: [trigger]}`. Classifica e curva si
  salvano in `dati/fabbrica/<LISTA>_<TF>/studio_<impronta>/`: lì finiscono anche le prove della classifica, che il conto
  già legge.
- **Collaudo:** ordine e pari merito; 0 e numero troppo grande; riletta dal disco è identica.

### Passo 5 · Curva dell'orizzonte (cella 2)
- **Come:** per lato, il guadagno medio lordo di tutti gli eventi del portafoglio insieme, a ogni H da 1 a 2 × H teorico,
  con il costo medio accanto (commissione, passo e funding medio). Una barra su cui scattano due trigger conta due volte (come i casi del ML). I trigger non
  cambiano. Figura a due riquadri (long, short) e tabella.
- **Si riusa:** la misura del passo 3.
- **Nuovo:** `classifica.curva_orizzonte(basi, segnali, portafoglio, h_max, costi) -> DataFrame(lato, H, eventi,
  lordo_atr, lordo_bp, costo_atr, costo_bp, funding_atr, funding_bp)`, con il funding da `Costi.funding_pips`; `vetrina_fabbrica.curva(conf, quanti_long, quanti_short) -> Portafoglio`.
- **Collaudo:** il punto della curva a H teorico è la media, pesata sugli eventi, delle righe del portafoglio nella
  classifica (i due calcoli devono coincidere).

### Passo 6 · Fabbrica, filtri a rotazione (cella 3)
- **Come:** trigger da solo, +1 filtro, +2 filtri sulle 150 migliori; ogni teoria al netto vero (commissione, passo,
  funding intero). Una teoria = un punto solo. Con 10 trigger per lato e 40 filtri: turno 1 = 820 teorie, turno 2 circa
  4.500, altopiano circa 600 prove.
- **Si riusa:** `generatore.teorie_turno_1` / `teorie_turno_2`, `SpazioTeoria`, `valutatore.ValutatoreLista`, qualità 1,
  budget, ripresa.
- **Nuovo:** `generatore.orizzonti_portafoglio(config) -> {(trigger, lato): (H,)}` al posto di `orizzonti_rosa`: la
  durata di ogni teoria è l'H del suo lato. `ricerca.prepara` legge il portafoglio dalla config. Il passo 1 fa sempre la
  griglia completa (via `cerca` e il genetico). `vetrina_fabbrica.ricerca(portafoglio, orizzonte_long, orizzonte_short)`
  scrive la config e lancia.
- **Collaudo:** 1 processo = 3 processi; interrotta e ripresa = identica; ogni teoria ha la durata del suo lato.

### Passo 7 · Uscita
- **Come:** a H barre del suo lato, con lo stop di emergenza al 90° percentile delle escursioni delle ultime 500 barre;
  target spento.
- **Si riusa:** l'uscita X0, `cache.soglie_uscita`.
- **Nuovo:** niente. Nella config standard resta solo X0; X1 e X3 restano nel catalogo.
- **Collaudo:** la config standard ha una sola uscita; una config scritta a mano con X1 funziona ancora.

### Passo 8 · Filtri di flusso
- **Come:** 10 filtri sì/no, uguali per long e short:

| colonna | filtri | confine |
|---|---|---|
| `sbil_14` | basso, medio, alto | i due terzili |
| `pct_14` | basso, medio, alto | i due terzili |
| `accordo_14` | sì (+1), no (−1) | nessuno |
| `assorb_14` | alto, basso | la mediana |

  I confini si calcolano **una volta**, nella cella 1, sul pezzo di ricerca di tutte le monete insieme, e si scrivono
  nella config (come le date dei pezzi). Selezione e cassaforte li leggono: non li ricalcolano mai. Due stati della
  stessa colonna non stanno nella stessa teoria, per la regola che c'è già (stessa famiglia); colonne diverse sì.
- **Si riusa:** `indicatori.colonne_flusso`, `collaudo_catalogo.verifica_lookahead` e `verifica_degenerazione`.
- **Nuovo:** `config.soglie_flusso(dfs) -> {sbil: (t1, t2), pct: (t1, t2), assorb: mediana}`; in `blocchi.py` i 10 blocchi,
  con il confine come valore fisso (entra nell'impronta della strategia; l'altopiano non lo sposta); i loro testi in
  `schede.TESTI_FILTRI`. Senza volume comprato (Bybit) i 10 filtri escono, con il motivo, nell'elenco dei blocchi tolti.
- **Collaudo:** sui dati veri `verifica_lookahead` e `verifica_degenerazione` sui 10; cambiando le barre della selezione
  la config non cambia.

### Passi 9 e 10 · Altopiano e selezione
- **Come:** valori vicini (±15% dei quattro blocchi con parametri e della durata, stop 80 e 95), poi qualità 2, test
  individuale, famiglie.
- **Si riusa:** `ricerca.vicini`, `giudica_altopiano`, `selezione.seleziona`.
- **Si toglie:** il gemello a ingresso casuale, del tutto: `gemello.py`, `test_fabbrica_gemello.py`,
  `ricerca._gemelli` e `gemello.json`, le colonne in `cassaforte.py` e nelle celle di strategie e cassaforte, la sezione
  nelle schede. `ValutatoreLista.valuta` con i segnali dati resta: lo usa il ML.
- **Nuovo:** `selezione.pezzo_selezione` chiama `indicatori_fabbrica`. Nient'altro.
- **Collaudo:** §8.

### Passo 11 · Cassaforte, MM, stress, schede
- **Come:** cassaforte, stress test e verifica come oggi. **MM, per la fabbrica e per il ML:** la curva fuori campione è
  **selezione più cassaforte** (oggi la sola cassaforte), e si mostrano due curve: con MM e senza. Su quali trade si tara
  il rischio: D17. Cosa vuol dire «senza MM» con 5 monete: D18.
- **Si riusa:** `sessione.money_management`, `vetrina.money_management_trade` (la figura ha già le due linee).
- **Cambia:** `cassaforte.pezzo_cassaforte` e `sessione.in_sample` chiamano `indicatori_fabbrica`;
  `sessione.apri_sessione` divide i trade di ricerca + selezione (calcolati come oggi) alla data d'inizio della selezione:
  prima = in-sample, dopo = fuori campione insieme alla cassaforte. Lo stress test pesca dagli stessi trade di oggi. Nella
  scheda la sezione «La rosa dei trigger» diventa «La classifica e il portafoglio».
- **Collaudo:** §8; nessun trade della selezione nell'in-sample del MM; dalla sola scheda si rifanno gli stessi trade
  (`schede.trade_da_scheda`), anche con un filtro di flusso.

### Passo 12 · ML, i casi
- **Come:** un caso = un evento di un trigger del portafoglio, per lato e moneta. Etichetta = netto vero in ATR dello
  stesso trade della fabbrica (uscita a H del lato, stop di emergenza), meno commissione, passo e funding vero. Valgono
  le regole di sempre: quarantena, stop e ATR noti. Per addestrare e per la tabella servono i casi con il trade chiuso
  dentro il pezzo. Due trigger sulla stessa barra = due casi.
- **Si riusa:** il ciclo del motore, le operazioni di `Valutatore.netti`, `exchange.funding_per_trade` (via
  `Costi.funding_pips`), `dati.orologio`.
- **Nuovo:** `Valutatore.trade_per_evento(strategia, barre) -> (barra_segnale, ingresso, uscita, prezzo_in, prezzo_out)`;
  nuovo file `engine/fabbrica/ml.py` con `casi(valutatore_lista, portafoglio, lato, durata) -> DataFrame(moneta, data,
  barra, trigger, netto_atr, netto_bp, data_uscita)` (netto vuoto se il trade non si chiude nel pezzo).
- **Collaudo:** sui trade che il motore fa davvero, numeri identici al bit; nessuna uscita oltre l'ultima barra del pezzo.

### Passo 13 · ML, le feature
- **Come:** per ogni caso, alla barra del segnale: i filtri della fabbrica (sì/no, 40), quale trigger l'ha dato (1), le
  colonne di flusso continue a 5/14/50/200 barre (16). In tutto 57.
- **Si riusa:** le maschere dei filtri dalla cache, le colonne di `indicatori_fabbrica`.
- **Nuovo:** `ml.feature(valutatore_lista, casi, filtri) -> (matrice, nomi)`.
- **Collaudo:** per 100 casi presi a caso dai dati veri, ogni feature uguale a quella rifatta dal file grezzo **alla stessa
  data** (un errore di 300 barre fa fallire il test); cambiando il futuro le feature non cambiano.

### Passo 14 · ML, il modello
- **Come:** un LightGBM per il long e uno per lo short, parametri fissati prima (profondità 3, 8 foglie, 200 alberi,
  passo 0,05, almeno 200 casi per foglia), addestrato sul solo pezzo di ricerca. Impara se il netto è sopra zero; ogni caso pesa |netto|. Perciò «sopra 0,5» vuol dire: il modello si aspetta
  un netto medio positivo.
- **Nuovo:** `ml.addestra(X, netto_atr, seme) -> str` (il modello in testo), `ml.probabilita(modello, X) -> array`. Il
  modello si salva una volta in `<ricerca>/ml.json` e da lì si rilegge, come `selezione.json`.
- **Collaudo:** stessi dati e seme = stesso modello; riletto dà le stesse probabilità (provato: identiche); su dati
  inventati con una feature che decide il guadagno, il modello la trova.

### Passo 15 · ML, selezione (cella 6)
- **Come:** il modello dà una probabilità a ogni caso della selezione. Il **percentile** di un caso è la quota, fra le
  probabilità degli **ultimi 500 casi dello stesso lato** (le 5 monete insieme, solo barre precedenti), di quelle non più
  alte della sua. I primi 500 casi della selezione riempiono la finestra: lì non si entra. Le probabilità sulla ricerca non
  si usano. Nella finestra un caso entra appena ha la sua probabilità, anche se il trade non è ancora chiuso.
- **Tabella dei 10 decili** per lato (casi, netto medio), **solo da leggere**.
- **Soglia:** Mattia scrive per lato il percentile da cui si entra (per esempio 70; vuoto = nessuna strategia su quel
  lato). Si entra se almeno un caso della barra è a quel percentile o sopra. Poi i trade veri con il motore, uno alla volta
  per moneta, costi veri: trade, EV, t, drawdown, da leggere. Nessun controllo di qualità e nessun altopiano sul ML.
- **Avvertenza nel notebook:** la soglia l'hai scelta guardando la selezione, quindi quei numeri non sono più «mai visti».
  Il giudizio è la cassaforte.
- **Si riusa:** `selezione.pezzo_selezione`, `valutatore_lista`, `ValutatoreLista.valuta` con i segnali dati.
- **Nuovo (`ml.py`):** `percentile_rolling(probabilita, barre, finestra=500) -> array` (vuoto finché la finestra non è
  piena); `tabella_decili(percentile, netto_atr, netto_bp) -> DataFrame(decile, casi, netto_atr, netto_bp)`;
  `segnali_ml(valutatore_lista, modello, portafoglio, lato, soglia, inizio) -> {moneta: maschera}`. In `blocchi.py` il
  blocco `ML` con quelle maschere; `vetrina_fabbrica.ml(r, soglia_long=None, soglia_short=None)`.
- **Collaudo:** nessun ingresso nei primi 500 casi; con soglia 0 si entra su tutti i casi che hanno un percentile;
  togliendo il futuro i percentili passati non cambiano; le dieci righe sommano ai casi con un percentile e un netto.

### Passo 16 · ML, giudizio
- **Come:** le strategie ML (una long e una short) prendono i numeri dopo quelli della fabbrica: li dice la cella 6, e i
  numeri già dati non cambiano. Si scrivono nel campo della cassaforte come le altre: sigillo nel registro, netto con costi
  veri, test individuale (t ≥ 1,96), nessun blocco a un secondo ingresso. La finestra dei 500 continua da dove finisce la
  selezione. Poi MM e scheda come la fabbrica. Accanto solo il buy & hold, per moneta più la media a parti uguali.
- **Si riusa:** `cassaforte.entra`, il registro, `giudizio.t_stat`, la formula del buy & hold che `vetrina.py` disegna
  (`equity_plot._buy_hold_pieno`).
- **Come passano le celle 7–9:** `ml.json` contiene le righe delle strategie ML (stesso formato della selezione) e il
  blocco `ML` con il modello. `cassaforte._ricerca` le legge insieme a `selezione.json`. Prima di valutare, cassaforte,
  sessione e scheda chiamano `ml.segnali_ml` su tutte le monete insieme (è l'unica cosa in più); da lì in poi il codice
  non sa che sono ML. Soglia e impronta del modello sono valori della strategia: cambiarli = strategia nuova. La scheda
  `.json` porta il modello dentro (circa 200 KB), così gli stessi trade si rifanno.
- **Nuovo:** `ml.buy_and_hold(pezzi) -> DataFrame(moneta, rendimento_bp)`; il testo della regola ML nella scheda.
- **Collaudo:** su dati inventati, dalla scelta della soglia alla scheda; i percentili della selezione sono gli stessi
  calcolati sul pezzo di selezione e su quello di cassaforte; dalla sola scheda gli stessi trade al bit.

## §4 · I numeri di Mattia, la config, i testi delle celle

| cosa scrive | cella | dove finisce | entra nell'impronta |
|---|---|---|---|
| H teorico | 1 | `classifica.orizzonte` | sì (studio e ricerca) |
| quanti long, quanti short | 2 | `portafoglio.long` / `.short`: **i nomi** dei trigger presi | sì (ricerca) |
| H long, H short | 3 | `durata.long` / `.short` | sì (ricerca) |
| soglia di percentile long, short | 6 | non nella config: nei valori della strategia ML (`ml.json`) | sì (impronta della strategia) |

Cambiare un numero delle celle 1–3 = ricerca nuova, e le prove si sommano. Cambiare la soglia = strategia ML nuova,
stesso modello. La finestra di 500 casi è fissa: non si scrive.

**Bozze dei testi** (gli esempi numerici sono inventati, per spiegare come si legge):

> **1 · Dati e classifica**
> **Cosa fa:** aggiorna i dati e ordina i trigger per guadagno medio a H barre, prima dei costi, long e short a parte.
> **Come leggere:** «E47 · 1.200 eventi · 0,06 ATR (9 bp) · costo 0,02 ATR»: in media il prezzo si muove a favore di un
> sedicesimo di giornata tipica; il costo è solo da leggere. Pochi eventi = media meno stabile.
> **Poi:** scegli quanti trigger prendere per lato e vai alla 2.

> **2 · Portafoglio e curva**
> **Cosa fa:** prende i primi trigger di ogni lato e mostra il guadagno medio di tutti i loro eventi per ogni durata.
> **Come leggere:** la linea è il guadagno prima dei costi a 1, 2, 3 … barre; la linea tratteggiata è il costo. Per
> esempio «a 8 barre 0,05, costo 0,02». Di solito il guadagno cresce con le barre in posizione: guarda la forma.
> **Poi:** scegli una durata per il long e una per lo short e vai alla 3.

> **3 · La ricerca**
> **Cosa fa:** prova ogni trigger del portafoglio da solo, con un filtro e con due, al netto di tutti i costi.
> **Come leggere:** «turno 1: teoria 400 di 820», poi turno 2 e altopiano. Se si interrompe (tasto ■), rilancia.
> **Poi:** vai alla 4.

> **6 · Il ML**
> **Cosa fa:** un modello per lato impara sul primo pezzo e dà una probabilità agli eventi del secondo; il percentile
> dice dove cade fra le ultime 500 dello stesso lato.
> **Come leggere:** «decile 10 · 380 casi · netto 0,03 ATR», solo da leggere: se i decili alti non sono meglio dei bassi,
> il modello non distingue. Nei primi 500 casi non si entra.
> **Poi:** scrivi la soglia per lato (70 = circa il 30% più alto), rilancia e vai alla 7.

La cella 7 aggiunge una riga: «Le strategie ML hanno il numero scritto dalla cella 6; accanto trovi il buy & hold». La 8
dice: «la curva fuori campione va dall'inizio della selezione alla fine della cassaforte, con e senza MM». Escono le frasi
sul gemello. Nel glossario «Rosa dei trigger» e «Gemello» lasciano il posto a: classifica, portafoglio, curva, flusso,
modello ML, percentile.

## §5 · Confini senza fughe

| rischio | come si evita | collaudo |
|---|---|---|
| un caso della ricerca che esce nella selezione | casi costruiti sul solo pezzo di ricerca: un trade non chiuso alla sua ultima barra non è un caso (come fa il motore) | l'uscita più tarda ≤ ultima barra della ricerca |
| terzili e mediane che guardano avanti | calcolati una volta sulla ricerca, scritti nella config | cambiando la selezione non cambiano |
| il modello che vede la selezione | addestrato solo sui casi della ricerca | cambiando la selezione il modello è identico |
| percentile del ML che guarda avanti | la finestra ha solo barre precedenti; la soglia è scritta prima della cassaforte | togliendo il futuro i percentili passati non cambiano |
| **allineamento per posizione (errore delle 300 barre)** | `aggiungi_indicatori` toglie le prime 300 barre: tutto si aggancia per data e ora | test per data sui dati veri (passo 13) |
| indicatori o blocchi che guardano avanti | `verifica_lookahead` su `indicatori_fabbrica`, filtri di flusso e blocco ML | nella suite |

**Collaudi sui dati veri:** i test della suite restano su dati inventati (la suite non va in rete). Prima della PR faccio
un giro completo sui dati veri H1 delle 5 monete, **solo ricerca e selezione**, e ne riporto l'esito nella PR. La
cassaforte vera non si apre per collaudare.

## §6 · Il conto delle prove (solo da leggere, come oggi)

| cosa | quante prove |
|---|---|
| classifica | una per trigger e lato misurato (su H1, 5 monete: circa 2.850), come la rosa oggi |
| curva, tabella dei decili | **nessuna** |
| fabbrica | una per strategia valutata (turni, altopiano, selezione, cassaforte), come oggi |
| strategia ML con la sua soglia | come ogni strategia: una in selezione, una se entra in cassaforte |
| buy & hold | nessuna |

Il conto non decide niente.

## §7 · Tempi e memoria misurati

**Come:** script fuori dal repo (`Analisi_fabbrica_fuori_repo\20261208_flusso_nuovo\misura_tempi.py`), H1, 5 monete,
**solo il pezzo di ricerca** (file già tagliati al 24/07/2023: circa 148.000 barre in tutto), 1 processo, PC con 6 core e
16 GB. Nessuna riga nel conto delle prove; lo script non stampa rendimenti. Le parti che non esistono ancora sono scritte
in modo provvisorio nello script: i tempi sono indicativi. H = 21.

| passo | 10 trigger per lato | 20 per lato | tetto: i 20 più frequenti |
|---|---|---|---|
| cella 1: indicatori, flusso, degeneri, classifica | 1 min 45 s | 1 min 45 s | 1 min 45 s |
| cella 2: curva da 1 a 42 | 0,1 s | 0,2 s | 1 s |
| cella 3: turno 1 + turno 2 + altopiano | 20 s | 24 s | 22 s |
| teorie turno 1 / turno 2 / prove altopiano | 820 / 4.552 / 630 | 1.640 / 5.027 / 652 | 1.640 / 2.454 / 832 |
| casi del ML long / short | 6.630 / 7.684 | 26.896 / 19.472 | 764.595 / 764.462 |
| ML: casi, addestramento, previsioni (due lati) | 0,7 s | 1,6 s | 44 s |
| memoria massima | 0,96 GB | 0,98 GB | 1,35 GB |

- Dei tempi della cella 1, circa 1 min 30 s è il controllo dei valori degeneri sui 1.529 trigger (c'è già oggi).
- **Non misurati:** download, selezione, cassaforte e MM (codice di oggi, e servirebbero dati fuori dalla ricerca); il
  percentile sugli ultimi 500 casi (deciso dopo le misure); la cella 3 con 3 processi (stima: sotto i 4 GB in tutto); M15
  (circa 4 volte le barre).
- **Tempo in più rispetto a oggi:** quasi niente; il ML aggiunge da 1 a 45 secondi.
- **Due conteggi utili per scegliere N** (non sono risultati): i primi per guadagno medio tendono a essere trigger rari,
  e con 10 per lato i casi del ML sono circa 7.000 per lato. Fra i primi 10, le coppie di trigger con oltre il 70% di barre
  in comune sono 14 su 45 (long) e 11 su 45 (short): per questo c'è la colonna del passo 4.

## §8 · Prove di identità

| cosa | resta uguale al bit | su cosa si collauda |
|---|---|---|
| motore (`motore_veloce`) | non si tocca | le sue suite |
| indicatori | le colonne di oggi di `indicatori_fabbrica` = `aggiungi_indicatori` | dati inventati e BTC H1 vero |
| valutatore | trade, netti e misure di una strategia senza flusso né ML | riferimento salvato con il codice di `main` prima di toccare |
| selezione, cassaforte | stessa tabella per la stessa strategia, senza le colonne del gemello | riferimento su dati inventati (la cassaforte vera no) |
| stress | stessi numeri | riferimento su dati inventati |
| MM | stessi calcoli sugli stessi trade | riferimento su dati inventati, con la divisione di oggi |

**Cambia apposta:** nel MM quali trade sono fuori campione (selezione + cassaforte); il gemello non c'è più; config
versione 8. Le ricerche vecchie restano su disco; le celle dicono «ricerca non trovata», come a
ogni versione nuova.

## §9 · File toccati e installazione

Le modifiche **non** sono solo aggiunte (l'incarico toglie la rosa e il genetico):

| file | cosa |
|---|---|
| `rosa_lista.py` → `classifica.py` | via scelta, t, due metà, mercato della stessa ora, serie per rho, processi; resta `in_fila` (la usa la selezione) |
| `generatore.py`, `config.py`, `ricerca.py`, `blocchi.py` | come ai passi 2–8; in `ricerca.py` esce anche il gemello |
| `ottimizzatore.py` | via `genetico`; restano `Spazio`, `Intero`, `Categoria`, `Reale` |
| `funzioni_prova.py`, `test_fabbrica_ottimizzatore.py`, `gemello.py`, `test_fabbrica_gemello.py` | cancellati; le loro righe in `suite_rapida.py` |
| `dati.py`, `selezione.py` | volume comprato, impronta, `indicatori_fabbrica` |
| `cassaforte.py` | `indicatori_fabbrica`, righe e segnali ML; via le colonne del gemello |
| `sessione.py` | `indicatori_fabbrica`, segnali ML, fuori campione del MM = selezione + cassaforte |
| `valutatore.py` | `trade_per_evento`; via `candidate` (serviva al gemello) |
| `vetrina.py` | la linea «senza MM» (D18): è codice condiviso con il Lab, la modifica non è solo un'aggiunta |
| `schede.py` (non è nel §2 dell'incarico) | sezione della classifica, testi di flusso e ML; via il gemello |
| `sintetici.py` (non è nel §2 dell'incarico) | il volume comprato nei dati inventati |
| `ml.py` | nuovo |
| `vetrina_fabbrica.py`, notebook, suite `test_fabbrica_*` | celle e collaudi |
| `docs/81_FABBRICA_STRATEGIE.md` §2–§5, `docs/00` | testi e versioni bloccate |

**Installazione:** serve LightGBM, versione **4.7.0** da bloccare. Sul PC, dal terminale di VS Code nella cartella del
progetto:

```
.\.venv\Scripts\python.exe -m pip install lightgbm==4.7.0
```

Si vede «Successfully installed lightgbm-4.7.0». La cella Avvio la installa da sé se manca (anche su Colab), come fa oggi
con TA-Lib. Per le misure l'ho messa in una cartella temporanea: il Python del progetto non è cambiato.

## §10 · Le decisioni e i due punti aperti

### Decise da Mattia l'08/12 (`88` §4)

| # | domanda | decisione |
|---|---|---|
| D1 | Trigger quasi uguali nel portafoglio | si sceglie un numero per lato; accanto, da leggere, le barre in comune con uno sopra |
| D2 | Costo accanto alla curva | commissione, passo e funding medio |
| D3 | Due trigger sulla stessa barra nel ML | due casi; si entra se almeno uno supera la soglia |
| D4 | Parametri del modello | profondità 3, 8 foglie, 200 alberi, passo 0,05, almeno 200 casi per foglia |
| D5 | Soglia del ML | percentile «rolling» sugli ultimi 500 casi del lato, solo all'indietro, dalla selezione in poi; la soglia la scrive Mattia per lato; i decili si leggono soltanto |
| D6 | ML long e ML short | due strategie, giudicate ognuna per sé |
| D7 | MM | **sostituita:** fuori campione = selezione + cassaforte, per fabbrica e ML, con le curve con MM e senza |
| D8 | Prove di curva e decili | il conto resta com'è, nessuna prova in più |
| D9 | Gemello | **tolto del tutto**, anche dalla fabbrica |
| D10 | Buy & hold | per moneta, più la media |
| D11 | «Una volta in cassaforte» | nessun blocco: il registro annota |
| D12 | Volume comprato nell'impronta dei dati | sì |
| D13 | Processi in parallelo nella classifica | no |
| D14 | Pezzi di servizio (`indicatori_fabbrica`, cartella `studio_…`, `trade_per_evento`, blocco `ML`, confini del flusso nella config) | sì |
| D15 | Cancellare i file del genetico e rinominare `rosa_lista.py` | sì |
| D16 | Una PR o due | due: prima la fabbrica (A), poi il ML (B) |

### Aperti: il §4 dell'incarico non li dice

Nessuno dei due scarta strategie.

| # | domanda | opzioni | consiglio |
|---|---|---|---|
| D17 | **Su quali trade si tara il rischio del MM?** Oggi sull'in-sample, e ne servono almeno 5. Ora l'in-sample è la sola ricerca, e lì il ML non ha trade: il suo MM non partirebbe | **A** sugli stessi trade fuori campione, fabbrica e ML · **B** la percentuale la scrive Mattia, senza taratura · **C** fabbrica sulla ricerca, ML sulla selezione (due strade) | **A**: restano i campi di oggi (capitale, drawdown, anni). Da sapere: la percentuale è scelta sugli stessi trade della curva, quindi il drawdown «con MM» non è una previsione messa alla prova |
| D18 | **«Senza MM» con 5 monete.** La figura di oggi tiene lo stesso numero di lotti per tutti i trade: con più monete vuol dire la stessa quantità di BTC e di ADA | **A** lo stesso valore in dollari a ogni trade, come nello stress test · **B** lotti fissi moneta per moneta | **A** |

## §11 · I lavori

Tempi **stimati**, non misurati, di lavoro di Claude Code; la revisione è a parte.

| lavoro | contenuto | stima |
|---|---|---|
| A · La fabbrica nuova | passi 1–11, tutto il codice da togliere (rosa, genetico, gemello), MM nuovo, celle 1–5 e 7–9, `docs/81`, suite, giro sui dati veri | 6–8 ore |
| B · Il ML | passi 12–16, percentile rolling, cella 6, LightGBM, suite, giro sui dati veri | 4–6 ore |

Ognuno: un ramo, la suite completa (circa 28 minuti), una PR in bozza; il merge lo fa Mattia. D17 e D18 servono prima del
lavoro A.
