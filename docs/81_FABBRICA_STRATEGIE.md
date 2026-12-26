# 81 · Fabbrica di strategie (ricerca automatica)

**Incarico del 04/11/2026, aggiornato l'08/11/2026** (Mattia e il revisore), per Claude Code. Lavoro grande: prima la
proposta in testo.

**Flusso:**
1. proposta in `docs/82_PROPOSTA_FABBRICA_STRATEGIE.md`, solo testo, nessun codice;
2. revisione;
3. via di Mattia, lavoro per lavoro (§7);
4. codice su un ramo per lavoro, collaudo, PR;
5. merge fatto da Mattia.

**Da leggere, e solo questo:** `CLAUDE.md`, `docs/00`, questo file. Per i riusi, solo firme e docstring di:
`engine/motore_veloce.py`, `exchange.py`, `costi.py`, `famiglie.py`, `giudizio.py`, `money_management.py`,
`montecarlo.py`, `registry.py`, `registro_dataset.py`, e in `vetrina.py` solo le funzioni chiamate dal Lab Crypto alle
schermate 6–9. `docs/02` (unità e giudizio), `docs/74` (registro ipotesi). Il libro (§8) non serve.

**Indice:** §1 Perché · §2 Parole · §3 Pipeline · §4 Regole · §5 Notebook · §6 La proposta · §7 Lavori · §8 Il libro

## §1 · Perché

Il Lab Crypto guida una casistica alla volta: Mattia sceglie trigger, uscite e filtri. La fabbrica fa il contrario:
Mattia fissa **prima** lo spazio di ricerca e le regole; lo strumento genera, prova e scarta da solo migliaia di
combinazioni; alla fine restano poche **schede**.

Idea presa dal libro di V. Dolzhenko (2024): molte strategie modeste e diverse fra loro invece di poche eccezionali;
teorie generate combinando blocchi, parametri cercati con l'algoritmo genetico (nella fabbrica tolto l'08/12: oggi si provano le combinazioni di trigger e filtri sulla griglia completa, §2), scrematura veloce, poi zoom sui
parametri, poi prova su dati mai usati per scegliere. Quello che il libro non ha e V4 sì: conto delle prove, famiglie,
costi reali.

La fabbrica è un **progetto separato dal Lab**: usa gli stessi file dei dati e le stesse funzioni del motore, in sola
lettura, ma ha regole, registro e conto delle prove suoi.

Dal 20/11 (`docs/82` §14) si lavora **su una lista di simboli** dello stesso profilo di mercato (di base Binance perp
BTC, ETH, XRP, SOL, ADA; un simbolo solo è una lista di uno) e su un timeframe da M1 a D1: nulla nel codice è legato a
M15. Una strategia è una regola applicata a tutte le monete della lista, e nella fabbrica decide l'ATR. Prima del 20/11
si lavorava su un asset alla volta.

**Crypto e CFD** (dal 13/12, `docs/95`): la stessa pipeline lavora sulle crypto degli exchange e sui CFD del broker MT5
(`PEPPERSTONE_RAZOR`); cambia solo quello che dice il profilo. Sui CFD: dati da MetaTrader 5 aperto sul PC (sola
lettura); costi = commissione per lotto, spread di ogni barra (mai sotto quello tipico del profilo) e swap; la giornata
finisce alle 17:00 di New York; solo da M1 a H1 (le barre H4 e D1 del broker in UTC cambiano ora due volte l'anno); niente
filtri di flusso (il broker non dà il volume comprato a mercato). BINANCE_PERP_BTCUSDT M15 serve a costruire e collaudare la pipeline: i suoi
risultati sono collaudo, non verdetto.

Uscita dell'incarico: per ogni strategia sopravvissuta, la scheda con regole esatte e valori dei parametri. Articoli
e indicatore TradingView sono fuori da questo incarico.

## §2 · Parole (le stesse in codice, notebook e docs)

- **Blocco:** un mattoncino (trigger, filtro, uscita) con i suoi parametri e i loro intervalli. Le condizioni del
  catalogo attuale entrano come blocchi a parametri fissi. Dal 25/12 (`docs/108`) la config standard ha 48 trigger (oltre
  ai 1.492 generati) e 31 filtri, più i 10 di flusso dove ci sono: su M15 tutti, sugli altri timeframe quelli che scattano.
- **Modello:** lo schema di una teoria, es. «1 trigger + fino a 2 filtri + 1 uscita», per lato.
- **Teoria:** un modello riempito con blocchi, senza valori.
- **Strategia:** una teoria con tutti i valori.
- **H teorico (08/12, `docs/89`):** il numero di barre a cui la cella 1 misura ogni trigger nella classifica (di base 21).
- **Classifica (08/12):** per ogni trigger (del catalogo e generato) e lato, sul solo pezzo di ricerca di tutte le monete
  insieme: gli eventi e il guadagno medio prima dei costi a H teorico barre, in ATR con la % accanto (i bp nei file); il costo medio
  (commissione e spread) accanto, solo da leggere. Per lato, dal più alto. Ogni trigger e lato misurato è una
  prova nel conto. Accanto a ogni riga, da leggere: quante barre ha in comune con il trigger più simile fra quelli sopra.
- **Livelli dei trigger generati (24/12, incarico 106):** percentili e media dell'indicatore si calcolano sui valori che ci
  sono, se sono almeno la metà della finestra (250 barre su 500, 10 su 20); una barra senza valore non dà un evento.
- **Portafoglio (08/12):** i primi trigger sopra zero della classifica, per lato; Mattia scrive quanti (0 = il lato non
  si usa). Sono i soli trigger della ricerca; i loro nomi stanno nella config.
- **Curva dell'orizzonte (08/12):** per lato, il guadagno medio prima dei costi di tutti gli eventi del portafoglio,
  per ogni durata da 1 a 2 × H teorico barre, con il costo (commissione, spread e funding o swap medio) accanto. Serve a scegliere
  la durata del long e dello short; non è una prova.
- **Valore standard:** il valore d'uso comune, in barre, dei parametri di RSI, Donchian, ADX e ATR relativo (RSI 14 e 30,
  Donchian 20, ADX 14 e 25, ATR relativo 14, 100 e 1,0), e i numeri dell'uscita: durata = l'H del lato scritto alla cella
  3, stop al 90° percentile delle escursioni delle ultime 500 barre, target spento. Non si ottimizza: si sposta del 15%
  solo nell'altopiano, lo stop da 90 a 80 e 95 (`docs/82` §12 e §16).
- **Filtri di flusso (08/12, `docs/89` §3 passo 8):** 10 filtri sì/no sul volume comprato a mercato di Binance, uguali
  per long e short: sbilancio fra compratori e venditori delle ultime 14 barre (basso, medio, alto), suo percentile
  (basso, medio, alto), accordo con il prezzo (sì, no), assorbimento (alto, basso). I confini (terzili e mediana) si
  calcolano una volta sul pezzo di ricerca di tutte le monete e restano fermi nella config. Su Bybit e sui CFD non ci
  sono.
- **Modello ML (09/12, `docs/89` §3 passi 12–16):** un LightGBM per lato, addestrato una volta sul solo pezzo di
  ricerca e salvato in `<ricerca>/ml.json`. Un caso = un evento di un trigger del portafoglio; le feature sono i filtri
  della config (sì/no), il trigger, le 16 colonne di flusso e, dal 25/12 (`docs/107`), 27 colonne con valori continui
  (mosse del prezzo, posizione, volatilità, volume, indicatori, ora e giorno), alla barra del segnale; l'etichetta è il
  netto vero del trade con l'uscita X0 a H barre del lato. Sui CFD e su Bybit le 16 di flusso sono vuote, le 27 ci sono
  sempre.
- **Percentile (09/12):** dove cade la probabilità del modello per un caso fra gli ultimi 500 casi dello stesso lato,
  tutte le monete insieme, solo barre precedenti. La finestra parte dall'inizio della selezione: nei primi 500 casi non
  si entra.
- **Turno:** una delle due ricerche del passo 1 (C2, 14/11). Il turno 1 prova le teorie con al massimo un filtro; il
  turno 2 aggiunge un secondo filtro alle 150 migliori teorie con un filtro: 75 long e 75 short; se un lato ne ha meno,
  i posti liberi vanno all'altro (24/12, `docs/105`). All'altopiano i 150 posti si dividono allo stesso modo.
- **Condizione di qualità:** regole sì/no che una strategia deve passare (trade minimi, drawdown, peso massimo di un
  singolo trade, costi inclusi). I trade minimi sono 50 in ricerca e 30 in selezione (24/12).
- **Budget:** il numero massimo di strategie provate. Ogni strategia provata è una **prova**.
- **Cassaforte:** l'ultimo pezzo di dati dell'asset, mai usato per costruire le strategie. Ogni strategia ci entra
  quante volte si vuole (10/11); ogni ingresso è registrato, solo come annotazione da leggere.
- **Chi passa (10/12, decisione B di Mattia):** in selezione chi passa la condizione di qualità 2 e ha l'EV netto in
  ATR sopra zero; in cassaforte chi ha l'EV netto in ATR sopra zero (anche le strategie ML). Il **t** netto (con i
  trade sovrapposti) resta calcolato e mostrato accanto, solo da leggere; serve ancora a ordinare (le migliori del
  turno 1 per il turno 2, la scelta di ogni famiglia). Prima decideva il test individuale, t >= 1,96: non c'è più, e
  la config (versione 10) non ha più il campo `test_individuale`.
- **Lista di monete (20/11, `docs/82` §14):** le monete su cui si prova ogni strategia, insieme, con le stesse date; i
  trade di tutte vanno in un solo elenco. Una moneta più giovane ha solo meno barre.
- **ATR (20/11):** quanto si muove di solito la moneta in un giorno (l'ATR giornaliero a 5 giornate chiuse noto al
  segnale): nella fabbrica ogni trade e ogni evento della classifica si contano in ATR; la % accanto, da leggere
  (dal 12/12, `docs/93` D1: nel notebook e nelle schede `.md` la % = i bp ÷ 100; nei `.json` restano i bp).
- **Trade sovrapposti (20/11):** due trade di qualunque moneta a meno di H barre sull'orologio comune contano per intero
  nell'incertezza del t.
- **Trigger di ritracciamento (25/12, `docs/108`):** E53, E54 ed E55 entrano quando il prezzo è andato troppo lontano dalla
  media o dalla retta di regressione. Finestre in barre, uguali da M1 a D1; passano dalla classifica come gli altri.
- **F41_ADX_BELOW (25/12):** ADX sotto 20, il contrario di F1_ADX_ABOVE; stessa famiglia, mai insieme in una teoria.

Non ci sono più (08/12, `docs/88` §2): la rosa dei trigger (al suo posto classifica e portafoglio), il gemello a
ingresso casuale, l'algoritmo genetico e il giro dell'ottimizzatore (il passo 1 fa sempre la griglia completa: una
teoria è un punto solo).

## §3 · La pipeline

Dall'08/12 (`docs/88`, `docs/89`). Ogni passo in una frase; i dettagli in `docs/89` §3.

1. **Dati in tre pezzi** (cella 1): si sceglie il **profilo di mercato** (`docs/95`, dal 13/12: `BINANCE_PERP`,
   `BINANCE_SPOT`, `BYBIT_PERP`, `BYBIT_SPOT`, `PEPPERSTONE_RAZOR`), il file `profili/<PROFILO>.json` che dice da dove vengono i dati, quanto
   costa un trade (commissione, spread, funding o swap), a che ora finisce la giornata e la leva massima; la fabbrica legge
   costi e specifiche solo da lì. La cella 1 copia il profilo nella cartella della classifica, la 3 in quella della
   ricerca, e le celle dopo leggono la copia (se manca, anche in una ricerca fatta prima, si scrive dal profilo di
   oggi; se c'è si usa). A ogni avvio i dati di ogni simbolo si aggiornano dall'exchange (prezzi, volume,
   volume comprato a mercato su Binance, funding sui perpetual; sui CFD si scaricano da MT5); i pezzi ricerca, selezione e cassaforte hanno le stesse
   date per tutte le monete e vanno dall'inizio (il campo `inizio`, di base il 02/01/2020, o la prima mezzanotte UTC con
   i dati se il symbol parte dopo) all'ultima mezzanotte UTC chiusa (sui CFD le 17:00 di New York al posto della
   mezzanotte UTC), circa 51% / 29% / 20%. Gli indicatori di ricerca, selezione, cassaforte e
   in-sample vengono da una sola funzione, `dati.indicatori_fabbrica`: quelli di sempre più le colonne di flusso,
   agganciate per data e ora. Dall'11/12 (`docs/91` §2) si calcolano una volta e si salvano in `dati_indicatori/` del
   progetto, un file per moneta, timeframe e pezzo (ricerca; ricerca + selezione; tutto, solo dopo il permesso della
   cassaforte), e si rileggono finché barre e codice sono gli stessi: stesso risultato, al bit.
2. **Classifica** (cella 1): sul solo pezzo di ricerca escono i valori degeneri, poi ogni trigger e lato si misura a H
   teorico barre (guadagno medio prima dei costi, almeno 200 eventi sommando le monete); classifica e valori degeneri si
   salvano in `dati/fabbrica/<LISTA>_<TF>/studio_<impronta>/` con le loro prove, e la cella rieseguita li rilegge. I
   confini dei filtri di flusso si calcolano qui e si scrivono nella config.
3. **Portafoglio e curva** (cella 2): i primi trigger sopra zero per lato, poi la curva dell'orizzonte; nessuna prova.
4. **Config** (cella 3): quella della cella 1 più i nomi del portafoglio e la durata dei due lati, salvata prima del
   lancio con la sua impronta. Scelte diverse nelle celle 1–3 = ricerca nuova: le prove si sommano nel conto.
5. **Passo 1, scrematura in due turni:** sui soli dati di ricerca, ogni trigger del portafoglio da solo e con un filtro
   (turno 1), poi un secondo filtro alle 150 migliori (turno 2); una teoria = un punto solo, al netto di commissione,
   spread e funding o swap, con l'uscita X0 alla durata del suo lato. Condizione di qualità 1 → tenuta o scartata. ADX e ATR
   relativo, e due stati della stessa colonna di flusso, non stanno mai nella stessa teoria. Al turno 2 e all'altopiano
   vanno 150 teorie: prima le 75 migliori di ogni lato, poi i posti liberi alle migliori rimaste, di qualunque lato.
6. **Uscita:** a H barre del suo lato, con lo stop di emergenza al 90° percentile delle escursioni delle ultime 500
   barre; target spento. Nella config standard c'è solo X0; X1 e X3 scritte a mano funzionano ancora.
7. **Passo 2, altopiano:** la strategia deve reggere anche con i valori vicini, mossi uno alla volta (±15% dei quattro
   blocchi con parametri e della durata, stop 80 e 95).
8. **Selezione:** sui dati di selezione, parametri congelati, passa chi supera la condizione di qualità 2 e ha l'EV
   netto in ATR sopra zero (il t è solo da leggere); famiglie fra le sopravvissute.
9. **Conto delle prove, da leggere:** ogni strategia valutata e ogni trigger misurato nella classifica è contato; la
   scheda mostra il totale e la soglia del t che corrisponderebbe a quel totale (alfa 5% fisso). Il conto **non
   decide**.
10. **Cassaforte:** le strategie scelte si congelano e si scrivono nel registro **prima** di leggere una barra; poi si
    valutano sulla cassaforte: passa chi ha l'EV netto in ATR sopra zero, il t accanto è solo da leggere. Il registro
    è un file di annotazioni, solo in aggiunta, che non ferma niente; una strategia può rientrare quante volte si vuole; un parametro cambiato è una strategia nuova.
    Dal 13/12 (`docs/94`) accanto, solo da leggere, il **costo pagato** (il costo medio per trade: commissione, passo,
    funding, quello incassato in meno) e il **costo massimo** (il guadagno medio prima dei costi = EV netto + costo
    pagato: il costo a cui la strategia va in pareggio), sui trade della cassaforte, anche delle strategie ML.
11. **MM, stress test, verifica dei trade:** come il Lab alle schermate 7, 9 e 8, su tutte le monete insieme. Nel MM
    (D17 e D18, `docs/88` §4) la percentuale si sceglie con il Monte Carlo sui soli trade della selezione e si applica
    alla curva fuori campione, dall'inizio della selezione alla fine della cassaforte; «senza MM» = la stessa cifra in
    dollari a ogni trade, su tutte le monete. Sul grafico del conto, solo da leggere, la linea «buy & hold, parti
    uguali» (10/12): il capitale diviso a parti uguali fra le monete, comprate alla chiusura della barra del primo
    trade fuori campione e tenute, letto alla data di uscita di ogni trade (senza costi né funding). Dal 12/12
    (`docs/93` §9) si mostra meno, con gli stessi numeri: nel MM il rischio dei trade, la tabella di controllo e la
    formula dei lotti in sezioni chiuse, senza «rischio contro stessa esposizione»; lo stress test in una riga, in
    dollari (bp × la cifra a trade della linea «senza MM» ÷ 10.000), con sintesi, tabella di controllo e figure in
    sezioni chiuse, senza esposizione, lotti consigliati e figura «Yardstick» (restano nel riassunto); la verifica in
    una riga se ogni regola è OK, il dettaglio della moneta solo se una regola non lo è. Dal 13/12 (`docs/94`), solo da
    leggere: sotto la tabella della percentuale la riga del costo massimo sui trade fuori campione («Costo massimo
    0,30% a trade, oggi paghi 0,13%: margine 0,17%»; con un portafoglio, tutti i suoi trade); nel grafico del conto la
    linea «senza MM e senza costi», punteggiata, con la stessa cifra a ogni trade e il guadagno prima dei costi (la
    distanza dalla linea senza MM è quanto sono costati i trade, in dollari); il rischio dei trade e il trade da vedere
    in % (i pips restano solo nella formula dei lotti).
12. **Scheda:** un `.md` e un `.json` per strategia: blocchi, regole in parole, valori, dati usati, prove contate, esito
    di ogni passo, la classifica e il portafoglio da cui viene. Dalla sola scheda si rifanno gli stessi trade. Dal 13/12
    (`docs/94`) nel `.md`, sotto il cammino, la riga del costo massimo di selezione e di cassaforte; il `.json` non
    cambia.

13. **Il ML** (cella 6, dal 09/12, `docs/89` §3 passi 12–16): un modello per lato impara sul pezzo di ricerca e dà una
    probabilità a ogni evento del portafoglio in selezione; la tabella per percentile («0–10» … «90–100», con «da qui
    in su» = il netto medio con quella soglia, `docs/93` D5) è solo da leggere.
    Mattia scrive la soglia di percentile per lato: la strategia ML (trigger «ML», nessun filtro, uscita X0 a H del
    lato) entra quando il percentile è alla soglia o sopra, con i trade veri del motore e i costi veri, e prende il
    numero dopo quelli della 5; nessuna condizione di qualità, nessun altopiano. È una prova in selezione e una a ogni
    ingresso in cassaforte; in cassaforte, MM e scheda come le altre, con il buy & hold per moneta e la media accanto.
    La soglia è scelta guardando la selezione: il giudizio è la cassaforte.
    Dal 25/12 (`docs/107`) il modello vede anche i valori continui, e `ml.json` è alla versione 2: su una ricerca con il
    ML di prima le celle 5, 7, 8, 9 e 10 vanno avanti per le altre strategie, con una riga di avviso, e la cella 6 lo
    rifà.

## §4 · Regole

- **REGOLA DI MATTIA (20/11/2026), PRIMA DI TUTTE: tutto DEVE essere super semplice e intuitivo, anche per un non esperto: la pipeline, il notebook, la documentazione e la logica con cui si costruisce il codice. Una strada sola, uguale per tutti i casi; niente interruttori, gate interni, eccezioni o trattamenti diversi per cose che fanno lo stesso lavoro. Ogni passo si deve poter dire in una frase. Una complicazione si propone solo con il vantaggio concreto, e decide Mattia prima che venga scritta. Nel dubbio, la versione più semplice.**
- **REGOLA DI MATTIA (06/12/2026): non aggiungere pezzi che possono compromettere inutilmente la pipeline. Ogni controllo, filtro, soglia o confronto in più scarta strategie; messi in fila rendono la ricerca tarata per non far passare niente (un "overfitting al contrario"). Un pezzo nuovo si propone con cosa può scartare e il vantaggio concreto; decide Mattia; nel dubbio non si aggiunge.**
- Vale la regola di `docs/00`: i risultati servono a collaudare lo strumento, non sono un verdetto.
- Riuso prima di tutto. Codice nuovo in `engine/fabbrica/`. Altri file solo con modifiche additive, dichiarate. Dal
  07/12 Lab Crypto e Grid Search sono sospesi: niente prove di identità su di loro.
- La fabbrica non legge e non scrive nulla del Lab: né il suo conto delle prove, né il diario dello studio.
- Nessun lookahead: ogni blocco nuovo passa `verifica_lookahead` e `verifica_degenerazione`. Nessuna statistica
  calcolata su tutto il periodo: i confini dei filtri di flusso vengono dal solo pezzo di ricerca e restano fermi.
- Nessun valore legato a un timeframe: i numeri sono in barre, gli stessi da M1 a D1 (valori standard, H teorico,
  durata, finestra dello stop di 500 barre); i blocchi del catalogo che su un timeframe non hanno senso escono con il
  loro motivo.
- Ogni strategia valutata è una prova, anche se scartata subito; ogni trigger e lato misurato nella classifica anche.
- La cassaforte non si legge prima del passo 10: un test lo garantisce.
- Stessi dati e stessa config → stessi risultati, con 1 o 3 processi. Una ricerca interrotta riprende da dove era.
- Velocità: nessun calcolo che chieda ore a ogni ricerca. Eccezione (Mattia, 20/11, `docs/82` §14.8, S1 = A): su M5 con
  più monete la ricerca dura più di 2 ore e si accetta (riprende se interrotta).
- Dati: OHLCV, funding e, su Binance, il volume comprato a mercato, dallo stesso download (`docs/87`). La cella 1 li
  aggiorna a ogni avvio, dall'exchange o da MT5.

## §5 · Il notebook `Fabbrica_Strategie_Crypto.ipynb`

- Come il Lab: nelle celle solo i campi e la chiamata a una funzione di `engine/vetrina_fabbrica.py`.
- Celle: Avvio · 1 Dati e classifica (profilo, simboli, inizio, timeframe, H teorico) · 2 Portafoglio e curva (quanti long, quanti short)
  · 3 La ricerca (H long, H short) · 4 L'imbuto · 5 Le strategie rimaste · 6 Il ML (soglia long, soglia short) ·
  7 La cassaforte · 8 MM, stress test e verifica dei trade · 9 Le schede · 10 Esporta per il bot.
- **1 Dati e classifica:** dal 13/12 (`docs/95`, lavoro K1) il menu `profilo` (BINANCE_PERP, BINANCE_SPOT,
  BYBIT_PERP, BYBIT_SPOT, PEPPERSTONE_RAZOR) al posto di exchange e mercato, il campo `simboli` (era `monete`; vuoto = la lista di base del
  profilo) e il campo `inizio` (di base 2020-01-02); in una sezione chiusa il profilo: per simbolo il costo tipico di
  andata e ritorno in %, la leva massima e la data dei valori; se il profilo è cambiato dopo la copia salvata, una riga
  di avviso (non ferma niente). Timeframe da M1 a D1 (sui CFD da M1 a H1); i blocchi tolti su quel timeframe (e su Bybit
  e sui CFD i filtri di flusso) si
  mostrano con il motivo, in una sezione chiusa, e la cella prosegue; si ferma solo se mancano i dati o se non resta un
  trigger o un'uscita. Dal 12/12 (`docs/93` §2, §10): una riga che cambia mentre lavora e alla fine «Dati aggiornati al
  … UTC, n simboli»; i primi 20 per lato senza la regola (le regole dei trigger in una sezione chiusa); due grafici, long
  e short, con il guadagno medio lordo dei primi 10 trigger a 1 … 2 × H barre e la tratteggiata del costo medio (non
  sono prove).
- **5 Le strategie rimaste** (docs/92 §2, 11/12; `docs/93` §6, 12/12): una tabella sola, con le «scelta», la regola
  intera, i numeri della selezione (EV in ATR e in %) e la colonna «simili» (quante altre strategie della sua famiglia
  passano la selezione; 0 = nessuna parente). Le «stessa famiglia» e le scartate non si mostrano più (i motivi di
  scarto sono nell'imbuto); la tabella ritornata dalla funzione ha ancora tutte le righe. I numeri sono quelli di sempre.
- **8 MM, stress test e verifica dei trade** (docs/92 §3, 11/12): il campo `numeri` («1», «1, 3, 5», «tutte» = le
  entrate in cassaforte). Un numero = una strategia, come prima, al bit. Più numeri = un portafoglio: i trade di tutte
  le strategie in un elenco solo, con la regola di più monete (due strategie sulla stessa moneta aprono tutte e due e il
  tetto della leva taglia l'eccesso; una percentuale sola, scelta sui trade di selezione di tutte). Si vedono: curva
  fuori campione con e senza MM, buy & hold, stress test, la tabella dei contributi (trade, EV, dollari con e senza MM,
  drawdown da sola, toccati dalla leva) e la verifica strategia per strategia. I membri si scelgono senza guardare la
  cassaforte. Il riassunto: `mm/<id_strategia>.json` per una strategia (la scheda lo legge),
  `mm/portafoglio_1-3-5.json` per un portafoglio (la cella 9 non lo legge). Dal 13/12 (`docs/94`) la riga del costo
  massimo sotto la tabella della percentuale e la linea «senza MM e senza costi» nel grafico del conto, solo da
  leggere; il rischio dei trade e il trade da vedere in %.
- **10 Esporta per il bot** (`docs/103`, 19/12): per le strategie entrate in cassaforte scelte con `numeri` (come la 8)
  scrive `<ricerca>/bot_<AAAAMMGG_HHMM>_<numeri>/` con `bot.json` e la copia del profilo: strategie con il magic
  number e il tipo dell'uscita, rischio a trade (`rischio_pct`, vuoto = quello del riassunto della 8), modello del MM
  e leva della 8, la finestra di barre misurata (la più corta fra 2.000, 4.000, … identica allo storico intero su
  selezione e cassaforte), il commit del codice e, per le strategie ML, il modello riaddestrato (tutti i casi tranne
  gli ultimi 500 del lato). Con `id_ricerca` lavora su una ricerca già fatta, senza rilanciare le celle 1–9. Il bot
  (`bot/`, `python -m bot`) e la guida per la VM: `docs/103_PROPOSTA_BOT.md`, `docs/103_GUIDA_VM_BOT.md`. Dal 23/12
  più bot sullo stesso conto, ognuno con capitale = saldo ÷ bot attivi: `docs/104_PROPOSTA_PIU_BOT.md`.
- **7 La cassaforte** (`docs/94`, 13/12): accanto all'EV, solo da leggere, «costo pagato (%)» e «costo massimo (%)».
- **Avvio** (`docs/94` voce 8): sul PC, l'avviso «In dati/ ci sono N file più recenti di quelli su Drive…» solo quando
  è vero; le altre righe sulla cartella dei dati restano nascoste.
- **L'imbuto è la figura principale:** trigger misurati → portafoglio → teorie del turno 1 → tenute → teorie del turno 2
  → tenute → altopiano (teorie → reggono) → selezione → scelte → cassaforte, con il numero a ogni passo. Dal 12/12
  (`docs/93` §5) è un imbuto a trapezi a gradini uguali, con a ogni livello il numero grande e una frase semplice, il
  colore del pezzo di dati (ricerca, selezione, cassaforte); la tabella dei passi non si mostra (la funzione la ritorna).
- **Testi per un novizio del trading:**
  - in testa un glossario (§2, più long/short, costo, funding, drawdown, t, MM; dal 12/12 senza bp, trade
    sovrapposti, modello, teoria e budget, `docs/93` §1; dal 13/12 il costo massimo, `docs/94`);
  - ogni cella da 1 a 10 è preceduta da una cella di massimo 6 righe: **Cosa fa** (una frase), **Come leggere**
    (cosa guardare, con un esempio numerico), **Poi** (cosa fare); sopra l'Avvio una riga sola;
  - % al posto dei bp (`docs/93` D1);
  - dal 18/12 (incarico 102) i numeri in ATR e in % del prezzo si leggono a 4 decimali, per tutti i profili (sul forex le differenze stanno alla quarta cifra: 1 pip di EURUSD ≈ 0,0093%); restano a 2 decimali dollari, conteggi, t e le % del conto; i calcoli non cambiano, cambia solo la vista. Nei testi «simbolo/simboli» al posto di «moneta/monete», e la tabella per simbolo della cella 5 ha solo le strategie scelte;
  - nessuna sigla senza spiegarla la prima volta;
  - avvisi evidenti solo per ciò che non si può annullare.

## §6 · Cosa contiene la proposta (`docs/82`)

Per ogni punto di §3: come si fa, cosa si riusa (file e funzione), cosa è nuovo (file, funzioni con firma e cosa
restituiscono), come si collauda. Inoltre: la stima di velocità; il formato di config e scheda; le schermate del
notebook con la bozza delle celle markdown; le domande aperte per Mattia, ognuna con un consiglio; i lavori di §7
con i tempi stimati.

## §7 · Lavori (un ramo e una PR ciascuno, in quest'ordine)

- **L1** ottimizzatore (griglia a passo largo e algoritmo genetico), collaudo sulle funzioni di prova. Il genetico è tolto dall'08/12 (PR #133).
- **L2** blocchi parametrici e cache degli indicatori: RSI, ATR, ADX, Donchian, più i blocchi del catalogo (dal C1 e C2,
  `docs/82` §11, tutto il catalogo dei trigger e dei filtri, e le 3 uscite).
- **L3** generatore, passi 1–2, config e registro delle ricerche.
- **L4a** selezione, famiglie, conto delle prove.
- **L4b** cassaforte e adattatore della Sessione.
- **L5a** schede e funzioni delle celle; **L5b** il notebook.
- **Dopo, incarico a parte:** price action come blocchi (BOS e CHoCH autonomi, FVG, massimo/minimo del giorno
  prima, order block).

## §8 · Il libro

V. Dolzhenko, *Algorithmic Trading Systems and Strategies: A New Approach*, Apress 2024. Non serve leggerlo: la
struttura utile è in questo file. È protetto da copyright e **non va nel repo**. Se è in `fonti/` (nel
`.gitignore`), consultare solo se serve: cap. 3 (pp. 69–116: teoria, strategia, SubTheory, i tre passi) e cap. 6–7
(pp. 215–325: operatori dell'algoritmo genetico, funzioni di prova). Il codice del libro è C#: non va tradotto.
