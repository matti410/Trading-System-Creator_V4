# 85 · Proposta: il ML sulla pipeline della fabbrica

**Data:** 29 novembre 2026. **Risponde a:** l'incarico di Mattia del 29/11 (in chat), lavoro grande. **Stato:** proposta,
solo testo, nessun codice; in attesa delle scelte di Mattia (§13) e del via, lavoro per lavoro (§15). Ramo
`proposta-ml-fabbrica`, PR in bozza.

**Indice:** §0 In breve · §1 Perché, e cosa è già deciso · §2 La strada in sette passi · §3 Il caso · §4 L'etichetta ·
§5 Le feature · §6 Il modello ML e le informazioni che non devono passare · §7 La soglia e la strategia ML · §8 Il conto
delle prove · §9 Il notebook · §10 Tempi e memoria · §11 I file · §12 I collaudi · §13 Le scelte per Mattia · §14 Visto a
parte · §15 I lavori e i tempi · §16 Cosa ho letto

**Una parola da non confondere.** Nella fabbrica «modello» vuol dire già lo schema di una teoria («1 trigger + fino a 2
filtri + 1 uscita», `docs/81` §2). Qui si dice sempre **modello ML**, mai «modello» da solo; nel codice `ml`.

---

## §0 · In breve

- **Che cosa fa.** Un modello ML guarda ogni volta che un trigger della rosa è scattato (un **caso**) e impara, dai filtri
  veri o falsi in quel momento, quali casi **battono il mercato della stessa ora al netto dei costi**. Poi tiene solo i casi
  con la probabilità più alta.
- **Su che cosa.** Gli stessi dati, pezzi, costi, rosa e conto delle prove della fabbrica; le 5 monete insieme, un modello ML
  solo. Su H4, nel giro del 29/11, sono **9.353 casi** sul pezzo di ricerca, 18 tipi di caso (§3).
- **Il modello ML proposto:** la regressione logistica, il più semplice che regge: un peso per ogni feature, scritto nella
  scheda; nessun numero cercato sui dati (§6).
- **Le strategie ML:** 6 gruppi (lato × orizzonte della rosa) × 3 soglie = **18 strategie**. La soglia si sceglie sulla
  selezione con il test individuale; la cassaforte giudica con il test individuale, dopo il sigillo, come oggi (§7).
- **Dove:** una cella nuova, **4b · Il modello ML**, nel notebook della fabbrica, sulla ricerca della cella 2; le celle 5, 6 e 7
  accettano anche le strategie ML (§9).
- **Quanto costa:** su H4 circa mezzo minuto in più, su M15 circa 2–3 minuti; la RAM resta quella della selezione (§10).
- **Il conto:** una prova per ogni strategia ML per pezzo, 36 fra ricerca e selezione su H4 (§8).

I numeri dei dati qui sono collaudo e dimensioni del lavoro, non un verdetto (`docs/00`).

---

## §1 · Perché, e cosa è già deciso

**Perché.** Nel giro H4 del 29/11 (ricerca `20261129_d7b44c752200`, 5 monete Binance perp) 148 strategie su 150 sono long,
e il gemello a ingresso casuale in selezione ha EV mediano **+0,07 ATR**: entrare a caso con gli stessi filtri e le stesse
uscite guadagna già. Una parte del guadagno è la deriva del mercato, non il trigger. Il modello ML deve imparare il
vantaggio **contro** il mercato: per questo l'etichetta (§4) toglie il mercato della stessa ora.

**Decisioni già prese da Mattia (29/11), che questa proposta non riapre:**
1. il codice sta in V4, accanto alla fabbrica, con gli stessi dati, pezzi, costi e conto delle prove;
2. un modello ML solo, addestrato sulle 5 monete insieme; in live gira su una moneta alla volta;
3. i casi sono gli eventi dei trigger entrati nella rosa della fabbrica;
4. i filtri diventano feature;
5. etichetta = «il trade batte il mercato della stessa ora dopo i costi»;
6. addestramento sul pezzo di ricerca, soglia del modello ML scelta sul pezzo di selezione, giudizio in cassaforte con il test
   individuale (t netto contro 1,96), dopo il sigillo, come oggi;
7. la PR #12 del repo ML non si unisce;
8. tutto super semplice, una strada sola, niente interruttori; tempi di calcolo sempre ottimizzati (`docs/81` §4).

**Una regola in più per questa proposta:** nessuna scelta usa i risultati della cassaforte. Non ho letto niente della
cassaforte (§16).

---

## §2 · La strada in sette passi

Ogni passo si dice in una frase.

1. **I casi:** ogni volta che un trigger della rosa scatta su una moneta, per ogni orizzonte a cui è nella rosa, è un caso.
2. **L'etichetta:** sul pezzo di ricerca un caso è buono (1) se il suo scarto netto della rosa è positivo, cioè se batte il
   mercato della stessa ora dopo i costi; altrimenti 0.
3. **Le feature:** di ogni caso si guarda quale tipo di caso è e quali filtri sono veri alla barra del segnale.
4. **Il modello ML:** una regressione logistica impara dai casi della ricerca la probabilità che un caso sia buono.
5. **Le strategie ML:** per ogni lato e orizzonte, si entra solo nei casi con la probabilità sopra una soglia (3 soglie: il
   50%, il 30% e il 20% più alto dei casi della ricerca), con l'uscita standard della fabbrica.
6. **La selezione:** le 18 strategie ML si provano sulla selezione con la condizione di qualità 2 e il test individuale; in
   ogni gruppo resta la soglia con il t più alto, poi le famiglie come oggi.
7. **La cassaforte, MM e scheda:** come per le strategie della fabbrica.

---

## §3 · Il caso (punto a)

**Come si fa.** Un caso è una coppia (evento, orizzonte): un trigger della rosa scatta alla barra *i* di una moneta, ed è
nella rosa all'orizzonte H. Ingresso all'Open di *i*+1, uscita al Close di *i*+H, come l'evento della rosa (`docs/82`
§15.1 punto 1). Un trigger nella rosa a più orizzonti dà un caso per orizzonte. Il **tipo di caso** è (trigger, lato, H).

**Sono esattamente gli eventi della rosa:** stesse barre, stesse monete, stessi eventi contati in `rosa.json` (colonna
`eventi`), comprese le barre dove scattano due trigger insieme (due casi). Le barre dove la strategia non può entrare
(quarantena, stop non ancora noto) restano casi per l'addestramento, ma lì la strategia ML non fa trade (§7): così i casi
sono la rosa al bit, e la rosa resta l'unico posto dove si decide che cosa è un evento.

**Quanti, su H4 con 5 monete** (dal `rosa.json` del giro del 29/11: 14 trigger × lato, 18 tipi di caso; solo pezzo di
ricerca):

| lato | 4 barre | 16 barre | 32 barre | totale |
|---|---|---|---|---|
| long | 394 (G0004_P75_SU) | 1.604 (G0072_ZERO_SU 207, G0051_P90_SU 365, G0009_ZERO_GIU 428, E29 604) | 3.152 (G0072_ZERO_SU 207, G0044_P50_SU 278, G0068_P75_SU 321, G0002_MEDIA20_GIU 2.346) | **5.150** |
| short | 332 (G0072_P25_GIU) | 1.981 (G0072_P25_GIU 332, G0004_P25_SU 486, G0060_P10_SU 307, G0002_P10_SU 856) | 1.890 (G0072_P25_GIU 332, G0002_P10_GIU 854, G0064_P50_GIU 397, G0060_P10_SU 307) | **4.203** |
| **totale** | 726 | 3.585 | 5.042 | **9.353** |

- **Ricerca:** 9.353 casi (5.150 long, 4.203 short), da 8.175 eventi dei 14 trigger.
- **Selezione:** circa 5.000 casi, stima in proporzione alle ore del pezzo (17.456 contro 31.124), **non misurata**: la
  selezione non l'ho aperta.
- **Su H1** (misura del 22/11, `docs/82` §15.8): 4 trigger nella rosa, poche migliaia di casi. **Su M15** oggi nessun trigger
  entra nella rosa al netto (§15.8): la cella 1 si ferma e non ci sono casi. Se un giorno entrano, i casi possono essere
  decine o centinaia di migliaia (§10).

**Riuso.** `generatore.orizzonti_rosa(rosa)` (i tipi di caso: {(trigger, lato): orizzonti}); la rosa salvata in
`rosa.json` (S2 di `docs/82` §14.8, non si rifà); `selezione.pezzo_selezione` e `selezione.valutatore_lista` (ricerca e
selezione attaccate, una cache sola per la lista: le maschere dei trigger su tutte e due i pezzi in un passaggio);
`dati.orologio` (la barra sull'orologio comune).

**Nuovo.** `engine/fabbrica/ml/casi.py`:
- `tipi_di_caso(rosa: list[dict]) -> list[tuple[str, int, int]]`: i (trigger, lato, H) della rosa, nell'ordine della rosa.
- `casi_lista(pezzi: dict, config: dict, rosa: list[dict], pezzo: str) -> Casi`: i casi di un pezzo («ricerca»,
  «selezione», «cassaforte») su tutte le monete. `Casi` ha `tabella` (una riga per caso: moneta, barra, barra
  sull'orologio, tipo, lato, H), `X` (le feature, §5), `colonne`, e sulla ricerca `scarto` ed `etichetta` (§4).

**Collaudo.** Per ogni tipo di caso, i casi della ricerca sono gli eventi della rosa: stesso numero (`eventi` di
`rosa.json`) e stesse barre, al bit; due trigger sulla stessa barra = due casi; un trigger a 16 e 32 barre = due casi per
evento; nessun caso della ricerca ha l'uscita fuori dal pezzo di ricerca (§6).

---

## §4 · L'etichetta (punto b)

**La definizione proposta (L-a con E-a, §13):** l'etichetta di un caso è **1 se il suo scarto netto della rosa è positivo**,
0 se no. È la misura che la rosa fa già su ogni evento, `docs/82` §15.1 punto 4:

> scarto netto = verso × (rendimento − mercato della stessa ora) − costo, tutto in ATR.

- **verso:** +1 long, −1 short.
- **rendimento:** (Close di *i*+H − Open di *i*+1) diviso l'ATR giornaliero a 5 giornate chiuse noto al segnale.
- **mercato della stessa ora:** la media, sul pezzo di ricerca della **stessa moneta**, del rendimento in H barre di tutte le
  barre utili della **stessa fascia oraria** (su H4 le barre che iniziano alla stessa ora UTC, 6 fasce), trigger compresi:
  è `stagionalita.scarto_orario` («la media della loro fascia oraria, stimata sulle barre `usa`»), in ATR. Resta lordo: è il
  riferimento, non un trade. Toglie la deriva media della moneta nel pezzo di ricerca e l'effetto dell'ora.
- **costo:** commissione taker × (prezzo d'ingresso + prezzo d'uscita) + un passo di prezzo, diviso lo stesso ATR; il
  funding no (come la rosa).

**Esempio numerico** (inventato, su BTC perp H4, il tipo G0072_ZERO_SU long a 16 barre). Ingresso all'Open delle 08:00 UTC
a 30.000 $, ATR giornaliero al segnale 1.200 $. Il mercato della stessa ora: le barre di BTC che iniziano alle 08:00, nel
pezzo di ricerca, in 16 barre hanno fatto in media +0,060 ATR.
- **Caso 1:** uscita dopo 16 barre a 30.900 $. Rendimento = 900 / 1.200 = +0,750 ATR. Costo = 0,05% × (30.000 + 30.900) +
  0,1 $ = 30,55 $ = 0,0255 ATR. Scarto netto = +1 × (0,750 − 0,060) − 0,0255 = **+0,664 → etichetta 1**.
- **Caso 2:** uscita a 30.090 $. Rendimento +0,075 ATR; costo 0,05% × 60.090 + 0,1 = 30,15 $ = 0,0251 ATR. Scarto netto =
  0,075 − 0,060 − 0,0251 = **−0,010 →
  etichetta 0**: il trade guadagna 90 $ lordi, ma non batte il mercato della stessa ora più i costi.
- **Caso 3, short** (G0072_P25_GIU a 16 barre, stessa ora): ingresso 30.000 $, uscita 29.400 $. Rendimento −0,500 ATR;
  costo 0,05% × 59.400 + 0,1 = 29,80 $ = 0,0248 ATR. Scarto netto = −1 × (−0,500 − 0,060) − 0,0248 = **+0,535 → etichetta
  1**. Con il mercato che in media sale, lo short deve battere anche la salita media.

**Perché questa e non le altre** (le opzioni sono in §13, Q1 e Q2): è la parola che V4 usa già dal Lab alla rosa, è già
calcolata barra per barra dalla rosa (nessun calcolo nuovo), toglie la deriva media della moneta, e per ogni tipo di caso la
media degli scarti netti dei casi è lo `scarto_atr` della rosa (un collaudo al bit). Il suo limite, onesto: toglie la
deriva **media** del pezzo di ricerca, non quella di un mese: in un mese di forte salita quasi tutti i long sono buoni.
La strada «stessa moneta nelle stesse H barre» detta nell'incarico non si può usare così: per un long il rendimento della
moneta nelle stesse barre è il trade stesso, e lo scarto sarebbe sempre zero; la versione che ha senso è la media della lista
(L-b in §13).

**Riuso.** `rosa_lista.base_moneta(df, pip, orizzonti, pos, meta, commissione, passo_pips)`: per ogni barra e orizzonte il
rendimento in ATR, il mercato della stessa ora e il costo in ATR, gli stessi della rosa; costi da `Pezzi.costi("ricerca")`
come in `ricerca.prepara`.

**Nuovo.** In `ml/casi.py`: `etichette(basi: dict, tabella: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]` (scarto netto in
ATR ed etichetta 0/1 di ogni caso della ricerca). Le etichette si calcolano **solo sulla ricerca**: selezione e cassaforte
non ne hanno bisogno (lì decide il t dei trade, §7).

**Collaudo.** Per ogni tipo di caso la media degli scarti netti = `scarto_atr` della rosa, al bit; un costo costante noto c
→ scarto netto = lordo − c, long e short; prezzi × 10 = stesse etichette (con la commissione); il mercato della stessa ora
usa solo barre del pezzo di ricerca (cambiare la selezione non cambia nessuna etichetta).

---

## §5 · Le feature (punto c)

**Come si fa.** Ogni caso ha una riga di numeri 0/1, letti alla barra del segnale *i* (mai dopo):

| gruppo | quante (H4, 29/11) | che cosa |
|---|---|---|
| i filtri | **29** | 1 se il filtro è vero alla barra del segnale **per il lato del caso** (per esempio TREND_CONTEXT long = tendenza su, short = tendenza giù), 0 se no. Sono i filtri della ricerca, non degeneri: gli stessi 29 nomi per i due lati (ADX, ALGOX_STATE, ATR_RELATIVO, F14_LOW_DRIFT_REGIME, … VWAP_SESSION_CLOSE) |
| il tipo di caso | **18** | 1 nella colonna del suo (trigger, lato, H), 0 nelle altre: il modello ML sa quale trigger, quale lato e quale orizzonte |
| **totale** | **47** | su H1 30 + i suoi tipi; il numero esatto lo dice la cella 4b |

- **Nessun dato futuro:** ogni filtro della fabbrica passa già `verifica_lookahead` e `verifica_degenerazione`; i percentili
  dei generati sono sulle ultime 500 barre, barra esclusa. Nessuna statistica su tutto il periodo: le feature sono solo sì/no
  dei filtri e il tipo di caso.
- **In barre:** i filtri sono quelli della fabbrica, sui valori standard in barre (ADX 14 e 25, ATR relativo 14, 100 e 1,0).
- **Nessuna colonna della moneta:** il modello ML vale per tutte le monete, come una strategia della fabbrica, e in live gira su
  una moneta sola senza sapere quale sia. **Nessuna colonna dell'ora:** l'etichetta toglie già il mercato della stessa ora;
  le sessioni restano come filtri (F20_SESSION_*).

**Riuso.** Le maschere dei filtri e dei trigger dalla cache della lista (la stessa che `Valutatore.segnali` usa per
«candidate»); i filtri non degeneri dalla preparazione salvata (`rosa.json`, campo `rimaste`).

**Nuovo.** In `ml/casi.py`: `feature(valutatore_lista, tabella: pd.DataFrame, filtri: list[str], tipi: list) ->
tuple[np.ndarray, list[str]]`: la matrice 0/1 (int8, casi × 47) e i nomi delle colonne, nello stesso ordine su ogni pezzo.

**Collaudo.** Troncamento: tagliare le barre dopo *i* non cambia la riga del caso di *i*; la colonna di un filtro = la
maschera del filtro alla barra del segnale, per il lato del caso; stessa colonna e stesso ordine su ricerca, selezione e
cassaforte; il tipo di caso ha un solo 1 per riga.

---

## §6 · Il modello ML e le informazioni che non devono passare (punto d)

**Il modello ML proposto (M-a, §13 Q3): la regressione logistica.** La probabilità che un caso sia buono è
p = 1 / (1 + e^−z), con z = intercetta + la somma dei pesi delle colonne a 1. Un peso positivo vuol dire «quando questo
filtro è vero, il caso è buono più spesso». Numeri fissati prima di guardare i dati, mai cercati:
- **regolarizzazione L2 con C = 1,0** (tiene i pesi piccoli, così una colonna rara non prende un peso enorme);
- **solutore lbfgs**, al massimo 1.000 iterazioni: è deterministico; il seme della ricerca (`config["seme"]`, 0) va comunque
  nel file, come `random_state`;
- **niente validazione incrociata, niente arresto anticipato, niente ricerca degli iperparametri:** sono i punti dove i casi
  sovrapposti passerebbero informazione da una parte all'altra, e ognuno sarebbe una scelta in più.

**Un lato o due (D-a, §13 Q4): un modello ML solo per i due lati.** Il lato sta già nel tipo di caso, e la colonna di un
filtro è il filtro del lato del caso: «il filtro dalla parte del trade è vero». Un filtro ha un peso solo per long e short.

**Dove vive il modello ML:** un file JSON (`ml/modello.json` nella cartella della ricerca) con colonne, pesi, intercetta, C,
seme, casi e quota di buoni, e la sua impronta. **La probabilità si calcola sempre dal JSON con numpy**: scikit-learn serve
solo ad addestrare, e i trade si rifanno dalla sola scheda (come `docs/82` P10), su PC e Colab.

**Le informazioni che non devono passare fra ricerca e selezione:**
1. **Eventi a cavallo del confine.** Un caso della ricerca entra solo se tutta la sua finestra (Open di *i*+1 … Close di
   *i*+H) è dentro il pezzo di ricerca. La rosa lo fa già: il pezzo è tagliato, il rendimento oltre la fine non c'è e
   l'evento non c'è. Nessuna etichetta usa una barra della selezione.
2. **Il mercato della stessa ora** si calcola sulle sole barre della ricerca.
3. **Le feature guardano solo indietro** (§5). Le barre della ricerca prima della selezione servono come storia degli
   indicatori della selezione, come oggi (`pezzo_selezione`): è passato, non futuro.
4. **Trade sovrapposti nell'addestramento.** I casi vicini nel tempo (la stessa moneta a meno di H barre, monete diverse
   sulla stessa barra, lo stesso evento a 16 e 32 barre) si assomigliano. Senza validazione incrociata non c'è niente da cui
   possano «filtrare»: il modello ML vede una volta sola tutti i casi della ricerca, e la prova pulita è la selezione. Il
   prezzo: i periodi con molti casi pesano di più. Non propongo pesi (Visto a parte, §14).
5. **Trade sovrapposti nel t:** il t delle strategie ML è quello della fabbrica, `valutatore.t_sovrapposti` sull'orologio
   comune.
6. **Le soglie** si fissano sulle probabilità della ricerca, prima di guardare la selezione (§7).
7. **La cassaforte** resta sigillata fino alla cella 5; le strategie ML si congelano nel registro prima di leggerla.

**Riuso.** scikit-learn (`LogisticRegression`), da mettere fra le **versioni bloccate** (`scikit-learn==1.9.1`, quella del
PC, accanto a TA-Lib, backtesting e numba nella cella d'Avvio; oggi il repo non lo usa: è una dipendenza nuova, §13 Q8); `registro.json_riga` e `registro.nativo` per il file.

**Nuovo.** `engine/fabbrica/ml/modello.py`:
- `ML_STANDARD = {"versione": 1, "C": 1.0, "quote": [0.5, 0.3, 0.2], "uscita": "X0"}`: tutti i numeri del ML, scritti per
  intero; un numero cambiato è un ML nuovo.
- `impronta_ml(ml: dict, impronta_config: str) -> str`: sha256 di `ML_STANDARD` e dell'impronta della config della ricerca.
- `addestra(X: np.ndarray, y: np.ndarray, colonne: list[str], ml: dict, seme: int) -> dict`: il modello ML come dizionario
  (colonne, pesi, intercetta, C, seme, casi, quota di buoni, impronta).
- `probabilita(modello: dict, X: np.ndarray) -> np.ndarray`: p di ogni caso, con numpy dal dizionario.
- `pesi_in_parole(modello: dict, quanti: int = 10) -> pd.DataFrame`: i pesi più grandi, con il nome in chiaro del filtro.

**Collaudo.** Stessi casi = stesso `modello.json` al bit (due volte, 1 processo e 3); `probabilita` dal JSON = `predict_proba`
di scikit-learn (scarto sotto 1e-12); un filtro piantato che rende buoni i casi prende il peso più alto; etichette a caso →
pesi vicini a zero; selezione avvelenata (prezzi cambiati) → `modello.json` identico; cassaforte avvelenata → tutto
identico fino alla cella 5.

---

## §7 · La soglia e la strategia ML (punto e)

**Che cos'è una strategia ML.** Quattro cose: **lato, orizzonte H, quota, modello ML**. Si entra alla barra *i* se scatta
almeno un trigger della rosa di quel lato a quell'orizzonte e la probabilità del caso è almeno la soglia (con più casi sulla
stessa barra, la più alta); l'uscita è **l'uscita standard della fabbrica con X0**: dura H barre, stop al 90° percentile
delle escursioni delle ultime 500 barre, target spento (`docs/82` §16.2). Un trade alla volta per moneta, come il
valutatore; dove la strategia non può entrare (quarantena, stop non noto) non entra.

**Le soglie.** Per ogni gruppo (lato, H) tre **quote**, fissate prima di guardare la selezione: si tiene il 50%, il 30% e
il 20% dei casi **della ricerca** con la p più alta. La soglia di p è il quantile corrispondente sulla ricerca (per esempio
p ≥ 0,57 per il 30% più alto), e resta quella anche su selezione e cassaforte. Su H4: 6 gruppi × 3 quote = **18 strategie
ML**. Le quote dipendono solo dall'ordine delle p, non da quanto il modello ML è tarato.

**Cosa succede a ogni passo.**

| passo | cosa | riuso |
|---|---|---|
| ricerca | le 18 strategie sul pezzo di ricerca: trade, EV in ATR, t; **solo da leggere**, nessuna condizione (il modello ML ha imparato lì) | `ValutatoreLista.valuta(s, segnali)` con i segnali dati, la strada del gemello |
| selezione | condizione di qualità 2 e test individuale (t netto ≥ 1,96). **La soglia:** in ogni gruppo, fra le quote che passano, resta quella con il t di selezione più alto (le altre «stessa soglia», come «stessa famiglia»). Poi le famiglie per lato fra le rimaste, come oggi. Al massimo 6 strategie ML «scelte» | `selezione.giudica`, `selezione.famiglie_strategie` (maschere in fila, `rosa_lista.in_fila`), colonne `selezione.COLONNE` |
| cassaforte | le strategie ML «scelte» entrano dalla cella 5 come le altre: elenco congelato nel registro, poi il permesso, poi i casi e le p sul pezzo di cassaforte, i trade con il motore completo, t netto contro 1,96 | `cassaforte.congela`, `dati.PermessoCassaforte`, `valutatore.trade_completi`, `cassaforte.misure_trade` |
| MM e stress | sui trade di tutte le monete insieme, come le strategie della fabbrica | `sessione.py`, `money_management.py`, `montecarlo.py` |
| scheda | un `.md` e un `.json` come oggi (§9) | `schede.py` |

**La strategia per il motore.** Il valutatore vuole una `Strategia` per lato e uscita: si usa la teoria «lato | il primo
trigger del gruppo | nessun filtro | X0» con durata H, e i segnali del ML **al posto** di quelli del trigger, come fa il
gemello (`ValutatoreLista.valuta(s, segnali)`). Le barre dove si può entrare sono la colonna «candidate» di
`Valutatore.segnali` di quella strategia (senza filtri: fuori dalla quarantena, stop noto alla barra d'ingresso).

**La scheda di una strategia ML, in parole** (esempio della forma, numeri inventati): «Entra long all'Open della barra dopo
il segnale quando scatta uno di questi trigger, nella rosa a 16 barre: G0072_ZERO_SU, G0051_P90_SU, G0009_ZERO_GIU, E29, e
il modello ML dà almeno 0,57 (il 30% più alto dei casi della ricerca). Il modello ML: p = 1 / (1 + e^−z), z = −0,10 + 0,42 se
TREND_CONTEXT è vero + 0,31 se F3_VOLUME_ABOVE_AVG … (tutti i 47 pesi nel `.json`). Esce dopo 16 barre (2,7 giorni) o allo
stop del 90° percentile; target spento.» Poi, come oggi: dati usati, prove contate, esito di ogni passo, tabella per moneta.

**In live, una moneta alla volta:** le feature sono della moneta sola, la soglia è un numero fisso: basta il `.json` della
scheda.

**Nuovo.** `engine/fabbrica/ml/strategie.py`:
- `StrategiaML` (dataclass: lato, H, quota, soglia_p, trigger, impronta del modello ML) e `id_strategia_ml(sml, monete,
  timeframe) -> str` («ML_» + impronta: non si confonde con gli id della fabbrica).
- `strategie_ml(modello: dict, casi: Casi, p: np.ndarray, quote: list[float]) -> list[StrategiaML]`: le 18 strategie, con
  le soglie dalla ricerca.
- `strategia_uscita(sml: StrategiaML, config: dict) -> Strategia`: la strategia per il motore (sopra).
- `segnali_ml(sml: StrategiaML, casi: Casi, p: np.ndarray, candidate: dict) -> dict[str, np.ndarray]`: {moneta: segnale}.
- `seleziona_ml(cartella_dati: str, id_ricerca: str, ml: dict = ML_STANDARD) -> EsitoML`: tutta la cella 4b; scrive
  `ml/modello.json` e `ml/selezione_ml.json`; se ci sono già con la stessa impronta, li rilegge (nessuna prova in più).
  `EsitoML` ha `modello`, `tabella` (le colonne della selezione più `numero`, «M1», «M2», …), `per_moneta`, `casi` (il
  riepilogo per tipo).

**Collaudo.** Con la quota 100% il segnale è «uno dei trigger del gruppo» e i trade sono quelli di `MotoreVeloce.run` con lo
stesso segnale, al bit (`trade_completi`); i segnali cadono solo su barre candidate; le tre quote sono annidate (20% dentro
30% dentro 50%); su un vantaggio piantato in un filtro la strategia ML a quota 20% ha EV più alto di quella a 100%; il t =
`t_sovrapposti` come la fabbrica; in un gruppo con due quote che passano resta quella con il t più alto, l'altra
«stessa soglia»; le famiglie fra gruppi come `selezione.famiglie_strategie`.

---

## §8 · Il conto delle prove (punto f)

**Proposta (P-a, §13 Q6): una prova è una strategia ML valutata su un pezzo**, la stessa chiave di oggi (id della ricerca,
pezzo, id della strategia), nello stesso file delle prove della ricerca (`registro.FileProve`), con fase «ml».

| che cosa | prove su H4 |
|---|---|
| la rosa | già contata (le stesse 7.965 righe, nessuna in più) |
| l'addestramento | 0: è uno solo, con numeri fissati prima; i suoi 47 pesi si scrivono sulla scheda, da leggere |
| le 18 strategie ML sulla ricerca | 18 |
| le 18 strategie ML sulla selezione | 18 |
| la cassaforte | una per ogni ingresso, come oggi |

Il conto dell'asset (`registro.conto_prove`) le somma da solo a quelle della fabbrica (14.376 nella ricerca del 29/11): la
scheda mostra il totale e la soglia che gli corrisponderebbe, solo da leggere; **decide il test individuale**, come oggi. Un
ML con un numero diverso in `ML_STANDARD` è un ML nuovo (cartella nuova): le sue prove si sommano. Rilanciare la cella 4b
sulla stessa ricerca non aggiunge prove.

**Collaudo.** 36 righe con fase «ml» dopo la cella 4b, una volta sola anche lanciandola due volte; il conto dell'asset sale
di 36; il file delle prove della fabbrica identico al bit nelle righe di prima.

---

## §9 · Il notebook (punto g)

**Proposta (N-a, §13 Q7): una cella nuova, 4b, nel notebook della fabbrica**, fra la 4 e la 5. Lavora sulla ricerca della
cella 2 (anche una già finita della versione 7, come la `20261129_d7b44c752200`, senza rilanciarla e senza contare di nuovo
la rosa). Nessun campo da riempire. Le celle 5, 6 e 7 accettano anche le strategie ML con il loro numero: «1, 3, M2».

**Bozza del testo sopra la cella 4b** (massimo 6 righe, `docs/81` §5):
> **Cosa fa:** il modello ML guarda ogni volta che un trigger della rosa è scattato (un caso) e impara, dai filtri veri in quel
> momento, quali casi battono il mercato della stessa ora al netto dei costi; poi prova sulla selezione le strategie che
> entrano solo nei casi migliori.
> **Come leggere:** «Casi: 9.353 sulla ricerca, buoni il 54%» (esempio); la tabella dei pesi più grandi («TREND_CONTEXT
> +0,42: quando è vero, i casi sono buoni più spesso»); le 18 strategie ML con ricerca e selezione, «scelta» per quelle che
> passano.
> **Poi:** scrivi i numeri «M…» delle scelte nella cella 5, insieme a quelli della 4 se vuoi.

**Cosa mostra la cella 4b:** una riga dei casi (quanti, per lato, quota di buoni); i pesi più grandi; la tabella delle 18
strategie ML (numero M1…M18, regola breve «ML long, 16 barre, il 30% dei casi», ricerca: trade, EV, t; selezione: trade, EV,
t, esito, motivo), le scartate in una sezione chiusa; il conto delle prove accanto. **Cella 5:** «M2» entra in cassaforte
come «2». **Cella 6:** `numero="M2"`. **Cella 7:** le schede ML accanto alle altre. **Glossario:** voci nuove *Modello ML*,
*Caso*, *Etichetta*, *Feature*, *Strategia ML*.

**Riuso.** `vetrina_fabbrica.strategie_rimaste` e `_per_moneta` (stessa forma della tabella), `numeri_strategie` (allargato a
«M…»), `cassaforte`, `mm_e_stress`, `schede`.

**Nuovo.** `vetrina_fabbrica.modello_ml(r) -> pd.DataFrame` (cella 4b), che chiama `ml.strategie.seleziona_ml`.

**Collaudo.** Il notebook intero due volte (`test_notebook_fabbrica`): la seconda volta la 4b rilegge e non aggiunge prove;
le celle 4–7 su una ricerca senza ML come oggi.

---

## §10 · Tempi e memoria (punto h)

**Stime, non misurate sui dati veri** (la misura è nel lavoro ML1). Una sola misura fatta ora, su dati inventati (PC di
Mattia, un processo): addestrare la regressione logistica su 9.400 × 47 casi richiede **0,04 s**, su 100.000 0,09 s, su
400.000 0,33 s; la probabilità di 400.000 casi 0,04 s. Per confronto, il boosting ad alberi (M-b) 0,3 s, 1,7 s e 6,0 s.

| cella 4b | H4, 5 monete | M15, 5 monete (se un giorno entrano trigger) |
|---|---|---|
| pezzi e cache, ricerca + selezione attaccate (come la selezione) | 5–15 s | 1–2 minuti |
| basi della rosa (rendimento, mercato, costo) e casi | 1–3 s | 15–30 s |
| feature (47 maschere alle barre dei casi) | 2–5 s | 20–60 s |
| addestramento e probabilità | sotto 0,1 s | sotto 1 s (fino a 400.000 casi) |
| 18 strategie × 2 pezzi | circa 1 s | 10–20 s |
| **totale** | **circa mezzo minuto** | **circa 2–3 minuti** |

- **Cella 5:** per ogni strategia ML entrata, casi e p sul pezzo di cassaforte: pochi secondi in più su H4, meno di un minuto
  su M15. Le celle 1, 2 e 4 non cambiano tempo.
- **M5:** circa 3 volte M15, quindi 6–9 minuti.
- **RAM:** su H4 sotto 1 GB; su M15 quella della selezione (un processo, cache della lista con il tetto di 1,5 GB, sotto 2,5
  GB). Le feature pesano poco: 400.000 casi × 47 colonne da un byte = 19 MB. Con 16 GB nessun problema.
- **Tempi ottimizzati:** tutto in un processo (sono secondi), una cache sola per ricerca e selezione, le feature lette solo
  alle barre dei casi, le basi della rosa calcolate una volta per moneta, nessun file grande scritto.

---

## §11 · I file

| file | cosa | additivo? |
|---|---|---|
| `engine/fabbrica/ml/__init__.py`, `casi.py`, `modello.py`, `strategie.py` | §3–§7 | nuovi |
| `engine/fabbrica/valutatore.py` | `trade_completi(s, valutatore, costi, segnale=None)`: i segnali dati, come `trade` e `netti` | solo aggiunte |
| `engine/fabbrica/cassaforte.py` | `entra` ed `esito_cassaforte` accettano gli id «ML_» (leggono `ml/`); `trade_entrata` per le schede | solo aggiunte |
| `engine/fabbrica/selezione.py` | `controlla_ammessa` anche sulla tabella ML | solo aggiunte |
| `engine/fabbrica/sessione.py` | il segnale ML già calcolato come condizione temporanea, per le schermate 7, 8 e 9 | solo aggiunte |
| `engine/fabbrica/schede.py` | la scheda ML (regola in parole, pesi, soglia) | solo aggiunte |
| `engine/vetrina_fabbrica.py` | `modello_ml` (cella 4b); «M…» nelle celle 5, 6 e 7 | solo aggiunte |
| `Fabbrica_Strategie_Crypto.ipynb` | la cella 4b e il suo testo, il glossario | aggiunte |
| `test_fabbrica_ml.py`, `suite_rapida.py` | la suite nuova | nuovo, aggiunta |
| versioni bloccate: la cella d'Avvio del notebook della fabbrica (l'elenco con TA-Lib 0.8.1, backtesting 0.6.6, numba 0.68.0) e `docs/00` | `scikit-learn==1.9.1` | aggiunta |
| `docs/00`, `docs/81_FABBRICA_STRATEGIE.md` (§2, §3, §5), questo file | lo stato | testo |

**Non cambiano:** il motore, `rosa.py`, `rosa_lista.py`, `ricerca.py`, la config della fabbrica (resta versione 7: le
ricerche fatte valgono), le celle 1–4, i cataloghi, Lab e Grid Search. Niente prove d'identità: bastano le suite.

---

## §12 · I collaudi

Dati sintetici (`engine/fabbrica/sintetici.py`, il mercato con il vantaggio piantato), più quelli già scritti nei §3–§9:
- **casi = rosa:** per ogni tipo di caso stesso numero e stesse barre degli eventi della rosa; media degli scarti netti =
  `scarto_atr` della rosa, al bit;
- **niente futuro:** troncamento delle barre dopo il segnale = stesse feature; nessun caso della ricerca con l'uscita nella
  selezione; selezione avvelenata = stesso modello ML; cassaforte avvelenata = tutto identico fino alla cella 5;
- **il modello ML:** stesso seme e stessi casi = stesso JSON; 1 processo = 3; numpy = scikit-learn; un filtro piantato = il
  peso più alto; etichette a caso = pesi vicini a zero;
- **le strategie:** quota 100% = `MotoreVeloce.run` sullo stesso segnale, al bit; quote annidate; un vantaggio piantato
  arriva oltre la selezione con la quota più stretta; famiglie;
- **il conto:** 36 righe «ml», una volta sola; il conto della fabbrica identico nelle righe di prima;
- **cassaforte:** il ML congelato nel registro prima del permesso; senza permesso si ferma; stessi trade rifatti dalla scheda;
- **notebook:** intero due volte; prima di ogni PR la suite completa.

---

## §13 · Le scelte per Mattia

Per ognuna le opzioni con pro e contro, e il mio consiglio.

**Q1 · Quale trade misura l'etichetta.**
- **E-a: l'evento della rosa** (Open di *i*+1 → Close di *i*+H, nessuno stop, costo di commissione e passo, funding no).
  *Pro:* è lo scarto netto che la rosa calcola già; una definizione sola fra rosa e ML; collaudo al bit con la rosa.
  *Contro:* il trade vero ha lo stop di emergenza al 90° percentile e il funding: in rari casi l'etichetta dice «buono» e il
  trade è uscito prima allo stop.
- **E-b: il trade della fabbrica** (uscita standard X0, stop 90, funding), meno il mercato della stessa ora in H barre.
  *Pro:* misura proprio il trade che si fa. *Contro:* un trade fermato dallo stop dopo 3 barre si confronta con il mercato
  di 16; il calcolo è nuovo (il valutatore su ogni caso, anche sovrapposto) e non si collauda con la rosa.
- *Consiglio:* **E-a**. Lo stop al 90° percentile tocca pochi trade; il giudizio sui trade veri lo fanno selezione e
  cassaforte.

**Q2 · Quale «mercato della stessa ora».**
- **L-a: la stessa moneta, la stessa fascia oraria, la media sul pezzo di ricerca** (quella della rosa, §4). *Pro:* è la
  parola di V4 dal Lab alla rosa, già calcolata, toglie la deriva media e l'effetto dell'ora. *Contro:* toglie la deriva
  media, non quella del mese: in un tratto di forte salita i long restano quasi tutti buoni.
- **L-b: la media delle 5 monete nelle stesse H barre.** *Pro:* toglie anche la salita del momento: un long è buono solo se
  la sua moneta fa meglio delle altre in quei giorni. *Contro:* misura la forza relativa fra monete, ma la strategia compra
  la moneta da sola, senza coprirsi: un long che perde meno delle altre in un mercato che scende è «buono» e perde soldi;
  dipende dalla lista (con una moneta sola non c'è).
- **L-c: il gemello.** *Pro:* è il metro che ha mostrato il problema (+0,07). *Contro:* è un numero solo per strategia e
  pezzo, non per caso; il gemello è già al netto, quindi trade netto − gemello netto fa sparire i costi dall'etichetta; e
  senza i filtri (qui sono feature) diventa la media di tutti gli ingressi possibili, cioè L-a senza l'ora.
- *Consiglio:* **L-a**. Se dopo la selezione si vuole leggere quanto resta della deriva, il gemello delle strategie ML è in
  Visto a parte.

**Q3 · Il modello ML.**
- **M-a: regressione logistica** (L2, C = 1). *Pro:* la più semplice; un peso per filtro, scritto in parole sulla scheda;
  deterministica; la probabilità si rifà dal JSON con una riga di numpy; 0,04 s su H4. *Contro:* non vede le combinazioni
  («il filtro A aiuta solo se c'è anche B»).
- **M-b: boosting ad alberi piccoli** (scikit-learn `HistGradientBoostingClassifier`, profondità 3, 200 alberi, numeri
  fissi). *Pro:* vede le combinazioni. *Contro:* una scatola nera: la scheda non dice la regola in parole; il file è un
  pickle legato alla versione di scikit-learn; con 9.000 casi rumorosi impara anche il rumore; 6 s su 400.000 casi.
- **M-c: un albero di decisione di profondità 2–3.** *Pro:* si legge («se A e non B → p 0,6»). *Contro:* instabile (un caso
  in più cambia l'albero) ed è quasi una teoria della fabbrica (trigger + 2 filtri): aggiunge poco.
- *Consiglio:* **M-a**. Le combinazioni di due filtri le prova già il turno 2 della fabbrica.

**Q4 · Un lato o due.**
- **D-a: un modello ML, un peso per filtro** (47 feature). *Pro:* più casi per ogni peso; «il filtro dalla parte del trade
  è vero» ha lo stesso senso per long e short; l'effetto direzionale dell'ora lo toglie già l'etichetta. *Contro:* un filtro
  che aiuta il long e danneggia lo short prende un peso medio.
- **D-b: un modello ML, un peso per filtro e per lato** (29 × 2 + 18 = 76 feature). *Pro:* ogni lato i suoi pesi, sempre in
  un file. *Contro:* il doppio dei pesi con gli stessi casi (lo short ha 4.203 casi).
- **D-c: due modelli ML.** Come D-b, ma due file e due addestramenti.
- *Consiglio:* **D-a**.

**Q5 · Le soglie.**
- **S-a: tre quote, 50%, 30% e 20%** dei casi della ricerca con la p più alta; in ogni gruppo resta quella con il t di
  selezione più alto. *Pro:* non dipende da come è tarato il modello ML; 18 strategie; anche la quota più stretta lascia
  abbastanza trade per la condizione 2 nei gruppi grandi.
  *Contro:* nei gruppi con un trigger solo (long a 4 barre, 394 casi) le quote strette hanno pochi trade e cadono alla
  condizione 2.
- **S-b: cinque quote** (60, 50, 40, 30, 20%). *Pro:* una scelta più fine. *Contro:* 30 strategie, più prove, e le quote
  vicine sono quasi gli stessi trade.
- **S-c: soglie di probabilità fisse** (0,50, 0,55, 0,60). *Contro:* se in un gruppo quasi tutti i casi hanno p sopra 0,5,
  le soglie non separano niente.
- *Consiglio:* **S-a**.

**Q6 · Il conto delle prove.**
- **P-a:** una prova per strategia ML per pezzo (§8): 36 su H4, più la cassaforte. *Pro:* la regola di oggi, nessun numero
  inventato. *Contro:* l'addestramento «sceglie» fra 47 feature e non è contato.
- **P-b:** come P-a, più una prova per ogni peso del modello ML (+47). *Pro:* fa vedere che il modello ML sceglie fra molte
  cose. *Contro:* un numero di convenzione: un peso non è una strategia provata.
- *Consiglio:* **P-a**, con la riga sulla scheda «il modello ML ha 47 pesi, stimati sul pezzo di ricerca».

**Q7 · Dove sta nel notebook.**
- **N-a: la cella 4b** nel notebook della fabbrica (§9). *Pro:* un passo che si dice in una frase; vale anche su una ricerca
  già fatta, senza rilanciarla e senza contare di nuovo la rosa; il codice della ricerca non cambia; cassaforte, MM e schede
  sono le celle di oggi. *Contro:* una cella in più; i numeri «M…» accanto a quelli della 4.
- **N-b: dentro la cella 2**, dopo la selezione, come il gemello; le strategie ML nella tabella della 4. *Pro:* nessuna cella
  nuova. *Contro:* cambia la ricerca (config versione 8: le ricerche della 7, come quella del 29/11, non avrebbero il ML, e
  una ricerca nuova conta di nuovo le 7.965 prove della rosa); modifiche non additive in `ricerca.py`.
- **N-c: un notebook a parte.** *Contro:* ripete Avvio, cassaforte, MM e schede: un terzo notebook da tenere allineato.
- *Consiglio:* **N-a**.

**Q8 · scikit-learn.**
- **K-a: scikit-learn 1.9.1, bloccata**, solo per addestrare; la probabilità con numpy dal JSON. *Pro:* codice collaudato
  da milioni di persone. *Contro:* una dipendenza nuova (oggi il repo non la usa), da bloccare anche su Colab.
- **K-b: la regressione logistica scritta in numpy** (il metodo di Newton, circa 30 righe). *Pro:* nessuna dipendenza.
  *Contro:* codice nostro da collaudare (contro scikit-learn, che servirebbe comunque nel collaudo).
- *Consiglio:* **K-a**.

---

## §14 · Visto a parte (non entra nella proposta, si decide insieme)

- **Il gemello delle strategie ML:** gli stessi casi della rosa del gruppo, ma scelti a caso invece che dal modello ML (tanti
  quanti i segnali). Direbbe se il modello ML sceglie meglio del caso; è un metro accanto, come il gemello di oggi.
- **La quota 100% come riferimento:** «tutti i casi del gruppo», cioè i trigger della rosa senza filtri: si vedrebbe
  quanto aggiunge il modello ML. Sarebbe una strategia in più per gruppo, contata.
- **Pesi per i casi sovrapposti** (ogni caso pesa meno se ne ha tanti vicini): toglie il peso in più dei periodi affollati,
  al prezzo di una regola nuova.
- **Le 8 situazioni dell'atlante come feature** (4 di volatilità × tendenza, 4 sessioni), in scaletta per la rosa
  (`docs/82` §15.7): 4 colonne nuove (le sessioni sono già filtri).
- **Le altre uscite (X3, X1)** per le strategie ML: il triplo delle strategie.
- **Un altopiano per la soglia** (la quota vicina deve reggere anche lei): un controllo in più sulla scelta della soglia.

---

## §15 · I lavori e i tempi

Un ramo e una PR ciascuno, in quest'ordine, dopo le scelte di §13. Ogni PR con la suite completa prima (circa 28 minuti).

| lavoro | ramo | cosa | tempo stimato |
|---|---|---|---|
| **ML1** | `ml-casi` | `ml/casi.py` (casi, etichette, feature) e i collaudi di §3–§5; una misura in sola lettura sulla ricerca H4 del 29/11, solo pezzo di ricerca: casi per tipo, quota di buoni, tempi; nessuna prova nel conto | 5–7 ore |
| **ML2** | `ml-modello` | `ml/modello.py`, `ml/strategie.py` fino alla selezione, il conto, `vetrina_fabbrica.modello_ml`, la cella 4b e il glossario, scikit-learn fra le versioni bloccate | 8–10 ore |
| **ML3** | `ml-cassaforte-schede` | cassaforte, MM e stress, schede per le strategie ML; celle 5, 6 e 7 con «M…»; `docs/00` e `docs/81` | 6–8 ore |

Dopo ML2 Mattia può lanciare la cella 4b sulla ricerca H4 e vedere i casi, i pesi e la selezione; la cassaforte arriva con
ML3.

---

## §16 · Cosa ho letto

- `CLAUDE.md`, `docs/00_SCOPO_E_STATO.md`, `docs/81_FABBRICA_STRATEGIE.md`, `docs/82_PROPOSTA_FABBRICA_STRATEGIE.md` §13–§16.
- Firme e docstring di `engine/fabbrica/` `dati.py`, `rosa_lista.py`, `valutatore.py`, `gemello.py`, `selezione.py`,
  `cassaforte.py`, `registro.py`, `config.py` e di `engine/vetrina_fabbrica.py`. Per la definizione esatta del mercato
  della stessa ora (§4), a cui `rosa_lista.py` rimanda, le docstring di `stagionalita.scarto_orario` ed
  `errore_sovrapposti` e di `rosa._contesto`.
- Della ricerca `20261129_d7b44c752200`, in sola lettura: `rosa.json` (i trigger che entrano e i loro eventi, solo pezzo di
  ricerca), `riepilogo.json` (imbuto e rosa), `config.json`, i nomi delle teorie del turno 1 (per contare i filtri), le sole
  chiavi di `selezione.json`. **Niente della cassaforte**, nessun numero di selezione o del gemello: il +0,07 e il 148 su 150
  sono quelli dell'incarico.
- Una misura di tempo su dati inventati (§10), fuori dal repo.
