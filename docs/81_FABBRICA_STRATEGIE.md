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
teorie generate combinando blocchi, parametri cercati con l'algoritmo genetico, scrematura veloce, poi zoom sui
parametri, poi prova su dati mai usati per scegliere. Quello che il libro non ha e V4 sì: conto delle prove, famiglie,
costi reali.

La fabbrica è un **progetto separato dal Lab**: usa gli stessi file dei dati e le stesse funzioni del motore, in sola
lettura, ma ha regole, registro e conto delle prove suoi.

Dal 20/11 (`docs/82` §14) si lavora **su una lista di monete** dello stesso exchange e mercato (di base Binance perp
BTC, ETH, XRP, SOL, ADA; una moneta sola è una lista di una) e su un timeframe da M1 a D1: nulla nel codice è legato a
M15. Una strategia è una regola applicata a tutte le monete della lista, e nella fabbrica decide l'ATR. Prima del 20/11
si lavorava su un asset alla volta. BINANCE_PERP_BTCUSDT M15 serve a costruire e collaudare la pipeline: i suoi
risultati sono collaudo, non verdetto.

Uscita dell'incarico: per ogni strategia sopravvissuta, la scheda con regole esatte e valori dei parametri. Articoli
e indicatore TradingView sono fuori da questo incarico.

## §2 · Parole (le stesse in codice, notebook e docs)

- **Blocco:** un mattoncino (trigger, filtro, uscita) con i suoi parametri e i loro intervalli. Le condizioni del
  catalogo attuale entrano come blocchi a parametri fissi.
- **Modello:** lo schema di una teoria, es. «1 trigger + fino a 2 filtri + 1 uscita», per lato.
- **Teoria:** un modello riempito con blocchi, senza valori.
- **Strategia:** una teoria con tutti i valori.
- **Valore standard (15/11, allargato alle uscite il 29/11):** il valore d'uso comune, in barre, dei parametri di RSI,
  Donchian, ADX e ATR relativo (RSI 14 e 30, Donchian 20, ADX 14 e 25, ATR relativo 14, 100 e 1,0), e i numeri delle
  uscite: durata = l'orizzonte della rosa a cui il trigger è entrato (4, 16 o 32 barre; se più d'uno, tutti), stop al 90°
  percentile delle escursioni delle ultime 500 barre, target spento. Non si ottimizza: si sposta del 15% solo
  nell'altopiano, lo stop da 90 a 80 e 95 (`docs/82` §12 e §16).
- **Giro:** una passata dell'ottimizzatore su una teoria, con intervalli e passo dati (la *SubTheory* del libro). Con la
  config standard non serve più (tutti i numeri sono fermi); resta per una config scritta a mano.
- **Turno:** una delle due ricerche del passo 1 (C2, 14/11). Il turno 1 prova le teorie con al massimo un filtro; il turno 2
  aggiunge un secondo filtro alle 150 migliori teorie con un filtro. «Giro» resta solo dell'ottimizzatore.
- **Condizione di qualità:** regole sì/no che una strategia deve passare (trade minimi, drawdown, peso massimo di un
  singolo trade, costi inclusi).
- **Budget:** il numero massimo di strategie provate. Ogni strategia provata è una **prova**.
- **Cassaforte:** l'ultimo pezzo di dati dell'asset, mai usato per costruire le strategie. Ogni strategia ci entra
  quante volte si vuole (10/11); ogni ingresso è registrato, solo come annotazione da leggere.
- **Test individuale:** il t netto della strategia contro la soglia per una prova sola. È il test che decide. Dal 22/11
  (`docs/82` §15) decide anche chi entra nella rosa dei trigger: t netto di almeno 1,96, al posto del BH.
- **Lista di monete (20/11, `docs/82` §14):** le monete su cui si prova ogni strategia, insieme, con le stesse date; i
  trade di tutte vanno in un solo elenco. Una moneta più giovane ha solo meno barre.
- **ATR (20/11):** quanto si muove di solito la moneta in un giorno (l'ATR giornaliero a 5 giornate chiuse noto al
  segnale): nella fabbrica ogni trade e ogni evento della rosa si contano in ATR; i bp accanto, da leggere.
- **Trade sovrapposti (20/11):** due trade, o due eventi della rosa, di qualunque moneta a meno di H barre sull'orologio
  comune contano per intero nell'incertezza del t.
- **Gemello a ingresso casuale (29/11, `docs/82` §16):** la stessa strategia con il trigger sostituito da ingressi a caso,
  50 volte: stesse uscite, lato, costi, funding, monete e pezzo; i filtri restano (gli ingressi si pescano dove i filtri
  sono veri), tanti segnali quanti quelli della strategia. Si legge quanti gemelli fanno meglio (EV almeno quello della
  strategia). Non decide niente e non è una prova: niente nel conto.

## §3 · La pipeline

**Dal 07/12 il flusso cambia (docs/86 §7, docs/88): questa sezione si riscrive con la PR del flusso nuovo.**

1. **Dati in tre pezzi** di ogni moneta della lista, con le stesse date per tutte (20/11): ricerca, selezione, cassaforte. A ogni avvio i dati si aggiornano
   dall'exchange; i pezzi vanno dall'inizio (il 02/01/2020, o la prima mezzanotte UTC con i dati se il symbol parte dopo, 14/11) all'ultima mezzanotte UTC chiusa, nelle proporzioni della config
   standard (circa 51% / 29% / 20%).
2. **Config scritta e salvata prima del lancio**, con impronta (hash): blocchi ammessi, intervalli, modelli,
   condizioni di qualità, budget, seed. Un rilancio con config diversa è una ricerca nuova: le prove si sommano nel
   conto.
3. **La rosa dei trigger** (dal 20/11, `docs/82` §13): all'avvio, sul solo pezzo di ricerca, tutti i trigger (del
   catalogo e generati) passano dalla rosa del Lab, a 4, 16 e 32 barre; entra nella ricerca chi è nella rosa ad almeno
   un orizzonte. Ogni trigger misurato, per ogni orizzonte, è una prova nel conto. I filtri entrano tutti. Poi le teorie.
   Dal 20/11 (`docs/82` §14.2) la rosa si misura sulla lista, in ATR, con le monete su un orologio comune in barre; la
   cella 1 la salva nella cartella della ricerca e la cella 2 la rilegge. Dal 22/11 (`docs/82` §15) ogni evento della
   rosa è al netto del costo di andata e ritorno della sua moneta (commissione e spread; il funding no), long e short
   ognuno per sé, e decide il test individuale: entra un trigger con t netto di almeno 1,96 e scarto netto positivo
   nelle due metà, poi famiglie e rho come prima (il BH non c'è più). Le prove della rosa vanno nel conto già alla
   cella 1, anche quando nessun trigger entra e la cella si ferma.
   ADX e ATR relativo, che hanno la stessa famiglia dichiarata, non stanno mai nella stessa teoria.
4. **Passo 1, scrematura in due turni:** sui soli dati di ricerca, ogni teoria con i suoi valori standard; condizione
   di qualità 1 → teoria tenuta o scartata. Turno 1: le teorie con al massimo un filtro; turno 2: alle 150 teorie con un
   filtro dal t più alto si aggiunge un secondo filtro. Ogni prova dei due turni entra nel conto; all'altopiano vanno le
   migliori dei due turni insieme (`docs/82` §11.4). Dal 29/11 (`docs/82` §16) anche le uscite stanno sul valore
   standard: ogni teoria prova da 1 a 3 punti, uno per orizzonte a cui il suo trigger è nella rosa (la durata), con stop
   al 90° percentile e target spento; griglia completa, mai l'ottimizzatore (che resta per una config scritta a mano).
5. **Passo 2, altopiano:** la strategia scelta deve reggere anche con i valori vicini, mossi uno alla volta: i quattro
   blocchi con parametri di ±15% (`docs/82` §12), la durata dell'uscita di ±15% alla barra più vicina, lo stop da 90 a
   80 e 95, il target senza vicini. Lo zoom (giri successivi attorno alle migliori) non c'è più dal 29/11
   (`docs/82` §16, D3 = A): con tutti i numeri fermi non aveva niente da cercare.
6. **Selezione:** sui dati di selezione, parametri congelati, condizione di qualità 2 e test individuale; famiglie fra
   le sopravvissute. Dal 20/11 (`docs/82` §14.3) la condizione 2 non ha più P(EV<0): decide già il t. Dal 29/11
   (`docs/82` §16, parte B) dopo la selezione ogni strategia della tabella (scartate comprese) ha il suo gemello a
   ingresso casuale su ricerca e su selezione, solo da leggere, salvato nella cartella della ricerca.
7. **Conto delle prove, da leggere:** ogni strategia valutata è contata; la scheda mostra il totale e la soglia che
   corrisponderebbe a quel totale, accanto al test individuale. Il conto **non decide**.
8. **Cassaforte:** le strategie scelte si congelano e si scrivono nel registro **prima** di leggere una barra; poi si
   valutano sulla cassaforte con il test individuale. Il registro (data, strategie, esito) è un file di annotazioni,
   solo in aggiunta, che non ferma niente (10/11), e tiene il numero di strategie entrate in quella cassaforte (da
   leggere). Una strategia può rientrare quante volte si
   vuole (10/11); un parametro cambiato è una strategia nuova. Dal 29/11 le strategie entrate hanno anche il gemello sul
   pezzo di cassaforte, calcolato dopo il sigillo, solo da leggere.
9. **MM, stress test, verifica dei trade:** riuso di quanto fa il Lab alle schermate 7, 9 e 8. Dal 20/11 (`docs/82`
   §14.4) MM e stress test su tutte le monete insieme (trade in ordine d'ingresso, leva sulle posizioni aperte, Monte
   Carlo a giorni interi); la verifica moneta per moneta.
10. **Scheda:** un `.md` e un `.json` per strategia: blocchi, regole in parole, valori, dati usati, prove contate,
    esito di ogni passo.

## §4 · Regole

- **REGOLA DI MATTIA (20/11/2026), PRIMA DI TUTTE: tutto DEVE essere super semplice e intuitivo, anche per un non esperto: la pipeline, il notebook, la documentazione e la logica con cui si costruisce il codice. Una strada sola, uguale per tutti i casi; niente interruttori, gate interni, eccezioni o trattamenti diversi per cose che fanno lo stesso lavoro. Ogni passo si deve poter dire in una frase. Una complicazione si propone solo con il vantaggio concreto, e decide Mattia prima che venga scritta. Nel dubbio, la versione più semplice.**
- **REGOLA DI MATTIA (06/12/2026): non aggiungere pezzi che possono compromettere inutilmente la pipeline. Ogni controllo, filtro, soglia o confronto in più scarta strategie; messi in fila rendono la ricerca tarata per non far passare niente (un "overfitting al contrario"). Un pezzo nuovo si propone con cosa può scartare e il vantaggio concreto; decide Mattia; nel dubbio non si aggiunge.**
- Vale la regola di `docs/00`: i risultati servono a collaudare lo strumento, non sono un verdetto.
- Riuso prima di tutto. Codice nuovo in `engine/fabbrica/` (file nuovi). Altri file solo con modifiche additive,
  dichiarate. Dal 07/12 Lab Crypto e Grid Search sono sospesi: niente prove di identità su di loro.
- La fabbrica non legge e non scrive nulla del Lab: né il suo conto delle prove, né il diario dello studio.
- L'ottimizzatore è separato e non sa nulla di trading (funzione → numero). Si collauda su funzioni di prova note
  (es. Rastrigin) prima che sul mercato.
- Nessun lookahead: ogni blocco nuovo passa `verifica_lookahead` e `verifica_degenerazione`. Nessuna statistica
  (percentili, normalizzazioni) calcolata su tutto il periodo.
- Nessun valore legato a un timeframe: i parametri si scrivono in ore e diventano barre, arrotondate alla barra più
  vicina (minimo 1; minimo 5 per periodo di RSI, periodo di ADX e ATR lungo); il calcolo è tutto in barre, al passo di 1 barra.
  Eccezione dal 15/11 (Mattia, `docs/82` §12, D5 = A): i valori standard di RSI, Donchian, ADX e ATR relativo sono in
  barre, gli stessi su ogni timeframe da M1 a D1, come i blocchi del catalogo. Dal 29/11 (`docs/82` §16) anche le uscite
  sono in barre: la durata è l'orizzonte della rosa (4, 16 o 32 barre), la finestra dello stop 500 barre su ogni
  timeframe.
- Ogni strategia valutata è una prova, anche se scartata subito.
- La cassaforte non si legge prima del passo 8: un test lo garantisce.
- Seed fisso → stessi risultati. Una ricerca interrotta deve poter riprendere.
- Velocità: nella proposta, stima del tempo per backtest × budget su BINANCE_PERP_BTCUSDT M15, e un tempo obiettivo
  per una ricerca standard sul PC di Mattia. Nessun calcolo che chieda ore a ogni ricerca. Eccezione (Mattia, 20/11,
  `docs/82` §14.8, S1 = A): su M5 con più monete la ricerca dura più di 2 ore e si accetta (riprende se interrotta).
- Solo OHLCV e funding, gli stessi del Lab: nessun tipo di dato nuovo. Dal 09/11 la cella 1 li aggiorna dall'exchange
  a ogni avvio.

## §5 · Il notebook `Fabbrica_Strategie_Crypto.ipynb`

- Come il Lab: nelle celle solo la chiamata a una funzione di `engine/vetrina_fabbrica.py`.
- Schermate: Avvio · 1 Configura · 2 La ricerca (lancio, avanzamento, ripresa) · 3 L'imbuto · 4 Le strategie
  rimaste · 5 La cassaforte · 6 MM, stress test e verifica dei trade · 7 Le schede (versione approvata in `docs/82` §7).
- **1 Configura:** timeframe da M1 a D1; i blocchi tolti su quel timeframe si mostrano con il motivo e la cella
  prosegue; si ferma solo se mancano i dati o se non resta un trigger o un'uscita.
- **L'imbuto è la figura principale:** teorie del turno 1 → tenute → teorie del turno 2 → tenute → altopiano (teorie →
  reggono) → selezione → scelte → cassaforte, con il numero a ogni passo.
- **Testi per un novizio del trading:**
  - in testa un glossario di circa 10 righe (§2, più long/short, bp, costo, funding, drawdown, t, MM);
  - ogni cella di codice è preceduta da una cella di massimo 6 righe: **Cosa fa** (una frase), **Come leggere**
    (cosa guardare, con un esempio numerico), **Poi** (cosa fare);
  - nessuna sigla senza spiegarla la prima volta;
  - avvisi evidenti solo per ciò che non si può annullare.

## §6 · Cosa contiene la proposta (`docs/82`)

Per ogni punto di §3: come si fa, cosa si riusa (file e funzione), cosa è nuovo (file, funzioni con firma e cosa
restituiscono), come si collauda. Inoltre: la stima di velocità; il formato di config e scheda; le schermate del
notebook con la bozza delle celle markdown; le domande aperte per Mattia, ognuna con un consiglio; i lavori di §7
con i tempi stimati.

## §7 · Lavori (un ramo e una PR ciascuno, in quest'ordine)

- **L1** ottimizzatore (griglia a passo largo e algoritmo genetico), collaudo sulle funzioni di prova.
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
