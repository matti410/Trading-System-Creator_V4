# 85 · Proposta: il ML sulla pipeline della fabbrica

**Stato: decisa il 01/12 tranne Q9.**

**Data:** 29 novembre 2026, aggiornata il 2 dicembre con le decisioni di Mattia del 01/12. **Risponde a:** l'incarico di
Mattia del 29/11 (in chat), lavoro grande. Solo testo, nessun codice. Decise (§13): Q1 = E-a, Q2 = L-a, Q3 = M-a,
**Q4 = D-b**, Q5 = S-a, Q6 = P-a, Q7 = N-a, Q8 = K-a; in più **il peso del rendimento** (§6) e **il gemello delle
strategie ML** (§7). Aperta: **Q9, quali trigger danno i casi** (§13, con la misura). Poi il via, lavoro per lavoro (§15).
Ramo `proposta-ml-fabbrica`, PR #127 in bozza.

**Indice:** §0 In breve · §1 Perché, e cosa è già deciso · §2 La strada in sette passi · §3 Il caso · §4 L'etichetta ·
§5 Le feature · §6 Il modello ML e le informazioni che non devono passare · §7 La soglia e la strategia ML · §8 Il conto
delle prove · §9 Il notebook · §10 Tempi e memoria · §11 I file · §12 I collaudi · §13 Le scelte per Mattia · §14 Visto a
parte · §15 I lavori e i tempi · §16 Cosa ho letto

**Una parola da non confondere.** Nella fabbrica «modello» vuol dire già lo schema di una teoria («1 trigger + fino a 2
filtri + 1 uscita», `docs/81` §2). Qui si dice sempre **modello ML**, mai «modello» da solo; nel codice `ml`.

---

## §0 · In breve

- **Che cosa fa.** Un modello ML guarda ogni volta che un trigger è scattato (un **caso**) e impara, dai filtri
  veri o falsi in quel momento, quali casi **battono il mercato della stessa ora al netto dei costi**. Poi tiene solo i casi
  con la probabilità più alta.
- **Su che cosa.** Gli stessi dati, pezzi, costi, rosa e conto delle prove della fabbrica; le 5 monete insieme, un modello ML
  solo. **Quali trigger danno i casi è Q9, ancora aperta** (§13). Misura sulla ricerca H4 del 29/11, solo pezzo di ricerca:
  con la rosa (A) **9.353 casi**, 18 tipi; con i trigger a scarto netto positivo (B) 3,7 milioni di casi, 2.035 tipi; con
  tutti (C) 26 milioni, 7.965 tipi. Con B e C i trigger scattano sul 95–99% delle barre (§13, Q9).
- **Il modello ML (deciso):** la regressione logistica, il più semplice che regge: **un peso per filtro e per lato** (D-b),
  più il tipo di caso; nessun numero cercato sui dati. Nell'addestramento **ogni caso pesa |scarto netto|** (il peso del
  rendimento): il modello punta all'EV, non alla sola frequenza dei casi buoni (§6).
- **Le strategie ML:** 6 gruppi (lato × orizzonte della rosa) × 3 soglie = **18 strategie**. La soglia si sceglie sulla
  selezione con il test individuale; la cassaforte giudica con il test individuale, dopo il sigillo, come oggi (§7).
  Accanto a ognuna, **il gemello**: gli stessi casi del gruppo pescati a caso invece che dal modello ML, solo da leggere (§7).
- **Dove:** una cella nuova, **4b · Il modello ML**, nel notebook della fabbrica, sulla ricerca della cella 2; le celle 5, 6 e 7
  accettano anche le strategie ML (§9).
- **Quanto costa** (misurato sul pezzo di ricerca, §10): su H4 10–20 secondi in più con A, circa un minuto con B; RAM sotto
  1 GB con A, circa 3 GB con B.
- **Il conto:** una prova per ogni strategia ML per pezzo, 36 fra ricerca e selezione su H4, con qualunque Q9 (§8); il
  gemello non conta.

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
3. i casi sono gli eventi dei trigger entrati nella rosa della fabbrica (Mattia la riapre con Q9, il 01/12);
4. i filtri diventano feature;
5. etichetta = «il trade batte il mercato della stessa ora dopo i costi»;
6. addestramento sul pezzo di ricerca, soglia del modello ML scelta sul pezzo di selezione, giudizio in cassaforte con il test
   individuale (t netto contro 1,96), dopo il sigillo, come oggi;
7. la PR #12 del repo ML non si unisce;
8. tutto super semplice, una strada sola, niente interruttori; tempi di calcolo sempre ottimizzati (`docs/81` §4).

**Decisioni di Mattia del 01/12** (dettagli in §13): le otto scelte Q1–Q8 come i consigli, tranne **Q4 = D-b** (un peso per
filtro e per lato); **il peso del rendimento** nell'addestramento (§6); **il gemello delle strategie ML**, solo da leggere
(§7). Q9 (quali trigger danno i casi) resta aperta.

**Una regola in più per questa proposta:** nessuna scelta usa i risultati della cassaforte. Non ho letto niente della
cassaforte (§16).

---

## §2 · La strada in sette passi

Ogni passo si dice in una frase.

1. **I casi:** ogni volta che un trigger scelto (Q9; oggi la rosa) scatta su una moneta, per ogni orizzonte a cui è scelto,
   è un caso.
2. **L'etichetta:** sul pezzo di ricerca un caso è buono (1) se il suo scarto netto della rosa è positivo, cioè se batte il
   mercato della stessa ora dopo i costi; altrimenti 0.
3. **Le feature:** di ogni caso si guarda quale tipo di caso è e quali filtri sono veri alla barra del segnale, per il suo
   lato.
4. **Il modello ML:** una regressione logistica impara dai casi della ricerca la probabilità che un caso sia buono; ogni caso
   pesa quanto il suo scarto netto, in valore assoluto.
5. **Le strategie ML:** per ogni lato e orizzonte, si entra solo nei casi con la probabilità sopra una soglia (3 soglie: il
   50%, il 30% e il 20% più alto dei casi della ricerca), con l'uscita standard della fabbrica.
6. **La selezione:** le 18 strategie ML si provano sulla selezione con la condizione di qualità 2 e il test individuale; in
   ogni gruppo resta la soglia con il t più alto, poi le famiglie come oggi. Accanto, solo da leggere, il gemello: gli
   stessi casi pescati a caso.
7. **La cassaforte, MM e scheda:** come per le strategie della fabbrica, gemello compreso.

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

- **Ricerca:** 9.353 casi (5.150 long, 4.203 short), da 8.175 eventi dei 14 trigger. Misurato il 02/12 (§13, Q9): 263 casi
  (2,8%) cadono sulla stessa barra di un altro caso dello stesso gruppo (lato, H), al più 3 su una barra.
- **Questi numeri sono quelli di Q9 = A** (la rosa). Con B o C i casi diventano milioni: §13, Q9. La regola del caso resta
  la stessa con ogni Q9; cambia solo l'elenco dei tipi di caso.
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
non ne hanno bisogno (lì decide il t dei trade, §7). **I casi senza ATR noto al segnale** non hanno etichetta né peso e non
entrano nell'addestramento, come nella rosa, che li conta negli eventi ma non nello scarto: nella misura del 02/12 sono 3 su
9.353 con A (si addestra su 9.350) e 203 su 3.675.245 con B.

**Collaudo.** Per ogni tipo di caso la media degli scarti netti = `scarto_atr` della rosa, al bit; un costo costante noto c
→ scarto netto = lordo − c, long e short; prezzi × 10 = stesse etichette (con la commissione); il mercato della stessa ora
usa solo barre del pezzo di ricerca (cambiare la selezione non cambia nessuna etichetta).

---

## §5 · Le feature (punto c)

**Come si fa.** Ogni caso ha una riga di numeri 0/1, letti alla barra del segnale *i* (mai dopo). Con **D-b** (Q4,
decisa il 01/12) ogni filtro ha **due colonne, una per lato**:

| gruppo | quante (H4, 29/11) | che cosa |
|---|---|---|
| i filtri, lato long | **29** | per un caso long: 1 se il filtro è vero alla barra del segnale per il long (per esempio TREND_CONTEXT long = tendenza su), 0 se no; per un caso short sempre 0. Sono i filtri della ricerca, non degeneri (ADX, ALGOX_STATE, ATR_RELATIVO, F14_LOW_DRIFT_REGIME, … VWAP_SESSION_CLOSE) |
| i filtri, lato short | **29** | lo stesso per i casi short (TREND_CONTEXT short = tendenza giù); per un caso long sempre 0 |
| il tipo di caso | **18** | 1 nella colonna del suo (trigger, lato, H), 0 nelle altre: il modello ML sa quale trigger, quale lato e quale orizzonte. Con la rosa (Q9 = A); con le altre opzioni di Q9 vedi §13 |
| **totale** | **76** | 29 × 2 + 18; su H1 30 × 2 + i suoi tipi; il numero esatto lo dice la cella 4b |

Così uno stesso filtro ha un peso per il long e uno per lo short, nello stesso modello ML e nello stesso file: per i casi
long contano solo le colonne long, per gli short solo le short.

- **Nessun dato futuro:** ogni filtro della fabbrica passa già `verifica_lookahead` e `verifica_degenerazione`; i percentili
  dei generati sono sulle ultime 500 barre, barra esclusa. Nessuna statistica su tutto il periodo: le feature sono solo sì/no
  dei filtri e il tipo di caso.
- **In barre:** i filtri sono quelli della fabbrica, sui valori standard in barre (ADX 14 e 25, ATR relativo 14, 100 e 1,0).
- **Nessuna colonna della moneta:** il modello ML vale per tutte le monete, come una strategia della fabbrica, e in live gira su
  una moneta sola senza sapere quale sia. **Nessuna colonna dell'ora:** l'etichetta toglie già il mercato della stessa ora;
  le sessioni restano come filtri (F20_SESSION_*).

**Riuso.** Le maschere dei filtri e dei trigger dalla cache della lista (la stessa che `Valutatore.segnali` usa per
«candidate»); i filtri non degeneri dalla preparazione salvata (`rosa.json`, campo `rimaste`).

**Nuovo.** In `ml/casi.py`: `feature(valutatore_lista, tabella: pd.DataFrame, filtri: dict[int, list[str]], tipi: list) ->
tuple[np.ndarray, list[str]]`: la matrice 0/1 (int8, casi × 76) e i nomi delle colonne («TREND_CONTEXT long»,
«TREND_CONTEXT short», …), nello stesso ordine su ogni pezzo.

**Collaudo.** Troncamento: tagliare le barre dopo *i* non cambia la riga del caso di *i*; la colonna «filtro, lato» = la
maschera del filtro per quel lato alla barra del segnale, sui casi di quel lato, e 0 sui casi dell'altro lato; stessa
colonna e stesso ordine su ricerca, selezione e cassaforte; il tipo di caso ha un solo 1 per riga.

---

## §6 · Il modello ML e le informazioni che non devono passare (punto d)

**Il modello ML (M-a, deciso il 01/12, §13 Q3): la regressione logistica.** La probabilità che un caso sia buono è
p = 1 / (1 + e^−z), con z = intercetta + la somma dei pesi delle colonne a 1. Un peso positivo vuol dire «quando questo
filtro è vero, il caso è buono più spesso». Numeri fissati prima di guardare i dati, mai cercati:
- **regolarizzazione L2 con C = 1,0** (tiene i pesi piccoli, così una colonna rara non prende un peso enorme);
- **solutore lbfgs**, al massimo 1.000 iterazioni: è deterministico; il seme della ricerca (`config["seme"]`, 0) va comunque
  nel file, come `random_state`;
- **niente validazione incrociata, niente arresto anticipato, niente ricerca degli iperparametri:** sono i punti dove i casi
  sovrapposti passerebbero informazione da una parte all'altra, e ognuno sarebbe una scelta in più.

**Un lato o due (D-b, deciso da Mattia il 01/12, §13 Q4): un modello ML in un file, un peso per filtro e per lato.** Le
feature sono 29 × 2 + i tipi di caso (76 con la rosa, §5): «TREND_CONTEXT long» pesa sui casi long, «TREND_CONTEXT short» sui
casi short. **Il motivo:** è coerente con la decisione di Mattia del 30/10 (un modello long e uno short), e con la deriva vista
su H4 (148 strategie su 150 long, gemello a +0,07 ATR, §1): lì un filtro può valere diversamente per i due lati, e un peso
solo lo farebbe medio. Resta un file solo: un addestramento, un'impronta, una scheda.

**Il peso del rendimento (deciso da Mattia il 01/12).** Nell'addestramento ogni caso pesa **|scarto netto| in ATR**, come
`PESO_RENDIMENTO = True` del repo ML (decisione del 31/10). L'etichetta resta 0/1, il peso dice quanto conta l'errore su quel
caso.
- **Perché:** il modello ML punta all'EV, non alla sola frequenza dei casi buoni. Senza peso, dieci casi buoni da +0,05
  ATR battono tre cattivi da −0,50; con il peso no. Con il peso, p sopra 0,5 in un gruppo di casi simili vuol dire che lì la
  somma degli scarti positivi supera quella dei negativi, cioè scarto netto medio positivo.
- **Dove entra:** in `modello.addestra(X, y, scarto, …)`, passato a scikit-learn come `sample_weight`; il peso è
  |scarto netto| di `casi.etichette`, **riportato a media 1** (diviso per la sua media sui casi della ricerca, come nel repo
  ML): così la forza della regolarizzazione (C = 1,0) resta quella di un addestramento senza peso. Solo sulla ricerca: la
  probabilità, la soglia e i trade non usano pesi. Il peso è parte di `ML_STANDARD` versione 1, non un interruttore.
- **Collaudo:** pesi tutti uguali = senza peso, al bit (stesso `modello.json`; con la media 1 i pesi uguali diventano tutti
  1, cioè quello che scikit-learn usa senza `sample_weight`); i pesi hanno media 1 e sono proporzionali a |scarto netto|;
  su dati costruiti con un filtro che dà molti piccoli guadagni e poche grandi perdite, senza peso il filtro ha peso
  positivo, con il peso negativo.
- **Il contro, onesto:** pochi trade enormi pesano molto. Un crollo di una settimana che dà scarti da 5 ATR pesa come
  cinquanta casi normali: il modello ML può imparare un filtro che era vero solo in quella settimana. Il repo ML aveva per
  questo un tetto al peso (il 95° percentile); qui, come deciso, non c'è (Visto a parte, §14). La selezione e la cassaforte
  restano il giudice.

**Dove vive il modello ML:** un file JSON (`ml/modello.json` nella cartella della ricerca) con colonne, pesi, intercetta, C,
seme, casi, quota di buoni (con e senza peso) e la sua impronta. **La probabilità si calcola sempre dal JSON con numpy**:
scikit-learn serve solo ad addestrare, e i trade si rifanno dalla sola scheda (come `docs/82` P10), su PC e Colab.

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
   prezzo: i periodi con molti casi pesano di più. Non propongo pesi per i casi sovrapposti (Visto a parte, §14); il peso
   del rendimento (sopra) è un'altra cosa e non tocca questo punto.
5. **Trade sovrapposti nel t:** il t delle strategie ML è quello della fabbrica, `valutatore.t_sovrapposti` sull'orologio
   comune.
6. **Le soglie** si fissano sulle probabilità della ricerca, prima di guardare la selezione (§7).
7. **La cassaforte** resta sigillata fino alla cella 5; le strategie ML si congelano nel registro prima di leggerla.

**Riuso.** scikit-learn (`LogisticRegression`), da mettere fra le **versioni bloccate** (`scikit-learn==1.9.1`, quella del
PC, accanto a TA-Lib, backtesting e numba nella cella d'Avvio; oggi il repo non lo usa: è una dipendenza nuova, K-a decisa
il 01/12, §13 Q8); `registro.json_riga` e `registro.nativo` per il file.

**Nuovo.** `engine/fabbrica/ml/modello.py`:
- `ML_STANDARD = {"versione": 1, "C": 1.0, "quote": [0.5, 0.3, 0.2], "uscita": "X0"}`: tutti i numeri del ML, scritti per
  intero; un numero cambiato è un ML nuovo. La versione 1 vuol dire anche: un peso per filtro e per lato (D-b) e il peso del
  rendimento a media 1.
- `impronta_ml(ml: dict, impronta_config: str) -> str`: sha256 di `ML_STANDARD` e dell'impronta della config della ricerca.
- `addestra(X: np.ndarray, y: np.ndarray, scarto: np.ndarray, colonne: list[str], ml: dict, seme: int) -> dict`: il modello
  ML come dizionario (colonne, pesi, intercetta, C, seme, casi, quota di buoni, impronta); il peso di ogni caso è
  |scarto| / media(|scarto|), passato come `sample_weight`.
- `probabilita(modello: dict, X: np.ndarray) -> np.ndarray`: p di ogni caso, con numpy dal dizionario.
- `pesi_in_parole(modello: dict, quanti: int = 10) -> pd.DataFrame`: i pesi più grandi, con il nome in chiaro del filtro e
  il lato.

**Collaudo.** Stessi casi = stesso `modello.json` al bit (due volte, 1 processo e 3); `probabilita` dal JSON = `predict_proba`
di scikit-learn (scarto sotto 1e-12); un filtro piantato che rende buoni i casi long prende il peso più alto nella sua colonna
long, e non in quella short; etichette a caso → pesi vicini a zero; il peso del rendimento come sopra; selezione avvelenata
(prezzi cambiati) → `modello.json` identico; cassaforte avvelenata → tutto identico fino alla cella 5.

---

## §7 · La soglia e la strategia ML (punto e)

**Che cos'è una strategia ML.** Quattro cose: **lato, orizzonte H, quota, modello ML**. Si entra alla barra *i* se scatta
almeno un trigger scelto (Q9) di quel lato a quell'orizzonte e la probabilità del caso è almeno la soglia (con più casi sulla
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
TREND_CONTEXT long è vero + 0,31 se F3_VOLUME_ABOVE_AVG long … (tutti i 76 pesi nel `.json`). Esce dopo 16 barre (2,7
giorni) o allo stop del 90° percentile; target spento.» Poi, come oggi: dati usati, prove contate, esito di ogni passo,
tabella per moneta, e la riga del gemello per pezzo (sotto).

**In live, una moneta alla volta:** le feature sono della moneta sola, la soglia è un numero fisso: basta il `.json` della
scheda.

**Il gemello delle strategie ML (deciso da Mattia il 01/12; era in Visto a parte).** Solo da leggere, **fuori dal conto delle
prove**, come il gemello della fabbrica (`docs/82` §16.5). Dice se il modello ML sceglie i casi meglio del caso.
- **Che cos'è:** per ogni strategia ML e ogni pezzo (ricerca, selezione; la cassaforte solo per le strategie ML entrate,
  dopo il sigillo), la stessa strategia con i segnali **pescati a caso fra gli stessi casi del gruppo (lato, H)** invece che
  dal modello ML. Le barre candidate di una moneta sono quelle dove la strategia può entrare: scatta almeno un trigger del
  gruppo, e la barra è candidata per il valutatore (fuori dalla quarantena, stop noto alla barra d'ingresso, ATR noto al
  segnale). Si pescano **tanti segnali quanti quelli della strategia ML su quella moneta**, senza ripetere una barra;
  stesse uscite, costi e funding; un trade alla volta per moneta.
- **Quante e con che seme:** 50 estrazioni (`gemello.ESTRAZIONI`), seme fisso `gemello.seme_gemello(config["seme"], id della
  strategia ML, pezzo)`: la stessa strategia ML ha sempre gli stessi gemelli.
- **Riuso:** `gemello.py`. `pesca` va bene così com'è; `gemello(…)` accetta in più le basi già fatte (facoltative, solo
  aggiunta), perché le candidate qui non sono quelle dei filtri ma quelle dei casi del gruppo.
- **Cosa si vede:** nella cella 4b, accanto a ricerca e selezione di ogni strategia ML, «EV gemello (mediana)» e «gemelli
  meglio (su 50)», come la cella 4; nella cella 5 le stesse due colonne sulla cassaforte, per le strategie ML entrate; nella
  scheda una riga per pezzo (`gemello.in_parole`; numeri inventati): «Gemello (i casi del gruppo pescati a caso, 50
  estrazioni): EV 0,097 ATR contro una mediana di 0,061; 3 gemelli su 50 fanno meglio».
- **Come leggerlo:** il gemello entra negli stessi casi della strategia (stessi trigger, stesso lato, stesso H), quindi la
  deriva del mercato ce l'ha anche lui: la differenza fra strategia e gemello è quello che aggiunge il modello ML. Sul pezzo
  di ricerca dice poco (il modello ML ha imparato lì); sulla selezione di più; in cassaforte è pulito.
- **Collaudi:** con i segnali della strategia il gemello ridà la strategia al bit (trade, EV, t); stesso seme = stessi
  numeri, 1 processo = 3; i segnali pescati sono quanti quelli della strategia, solo su barre dei casi del gruppo; il file
  delle prove e il conto identici con e senza gemello; il gemello della cassaforte solo dopo il sigillo.
- **Tempo:** 18 strategie × 2 pezzi × 50 = 1.800 estrazioni, circa 1 ms l'una (`docs/82` §16.6): circa 2 secondi su H4.

**Nuovo.** `engine/fabbrica/ml/strategie.py`:
- `StrategiaML` (dataclass: lato, H, quota, soglia_p, trigger, impronta del modello ML) e `id_strategia_ml(sml, monete,
  timeframe) -> str` («ML_» + impronta: non si confonde con gli id della fabbrica).
- `strategie_ml(modello: dict, casi: Casi, p: np.ndarray, quote: list[float]) -> list[StrategiaML]`: le 18 strategie, con
  le soglie dalla ricerca.
- `strategia_uscita(sml: StrategiaML, config: dict) -> Strategia`: la strategia per il motore (sopra).
- `segnali_ml(sml: StrategiaML, casi: Casi, p: np.ndarray, candidate: dict) -> dict[str, np.ndarray]`: {moneta: segnale}.
- `seleziona_ml(cartella_dati: str, id_ricerca: str, ml: dict = ML_STANDARD) -> EsitoML`: tutta la cella 4b; scrive
  `ml/modello.json` e `ml/selezione_ml.json`; se ci sono già con la stessa impronta, li rilegge (nessuna prova in più).
  `EsitoML` ha `modello`, `tabella` (le colonne della selezione più `numero`, «M1», «M2», …, e le quattro del gemello),
  `per_moneta`, `casi` (il riepilogo per tipo), `gemello` (anche in `ml/selezione_ml.json`, riletto come il resto).
- `basi_gemello(sml: StrategiaML, casi: Casi, candidate: dict, segnali: dict) -> dict`: per moneta (segnali della strategia
  ML, barre dei casi del gruppo che sono candidate, barre del pezzo), la forma di `gemello.basi`.

**Collaudo.** Con la quota 100% il segnale è «uno dei trigger del gruppo» e i trade sono quelli di `MotoreVeloce.run` con lo
stesso segnale, al bit (`trade_completi`); i segnali cadono solo su barre candidate; le tre quote sono annidate (20% dentro
30% dentro 50%); su un vantaggio piantato in un filtro la strategia ML a quota 20% ha EV più alto di quella a 100%; il t =
`t_sovrapposti` come la fabbrica; in un gruppo con due quote che passano resta quella con il t più alto, l'altra
«stessa soglia»; le famiglie fra gruppi come `selezione.famiglie_strategie`.

---

## §8 · Il conto delle prove (punto f)

**Deciso (P-a, Mattia il 01/12, §13 Q6): una prova è una strategia ML valutata su un pezzo**, la stessa chiave di oggi (id
della ricerca, pezzo, id della strategia), nello stesso file delle prove della ricerca (`registro.FileProve`), con fase «ml».

| che cosa | prove su H4 |
|---|---|
| la rosa | già contata (le stesse 7.965 righe, nessuna in più), con qualunque Q9: anche B e C prendono i trigger da quelle righe |
| l'addestramento | 0: è uno solo, con numeri fissati prima; i suoi pesi (76 con la rosa) si scrivono sulla scheda, da leggere |
| le 18 strategie ML sulla ricerca | 18 |
| le 18 strategie ML sulla selezione | 18 |
| il gemello delle strategie ML | 0: solo da leggere, come il gemello della fabbrica |
| la cassaforte | una per ogni ingresso, come oggi |

Il conto dell'asset (`registro.conto_prove`) le somma da solo a quelle della fabbrica (14.376 nella ricerca del 29/11): la
scheda mostra il totale e la soglia che gli corrisponderebbe, solo da leggere; **decide il test individuale**, come oggi. Un
ML con un numero diverso in `ML_STANDARD` è un ML nuovo (cartella nuova): le sue prove si sommano. Rilanciare la cella 4b
sulla stessa ricerca non aggiunge prove.

**Collaudo.** 36 righe con fase «ml» dopo la cella 4b, una volta sola anche lanciandola due volte; il conto dell'asset sale
di 36; il file delle prove della fabbrica identico al bit nelle righe di prima; con e senza gemello lo stesso file delle prove.

---

## §9 · Il notebook (punto g)

**Deciso (N-a, Mattia il 01/12, §13 Q7): una cella nuova, 4b, nel notebook della fabbrica**, fra la 4 e la 5. Lavora sulla ricerca della
cella 2 (anche una già finita della versione 7, come la `20261129_d7b44c752200`, senza rilanciarla e senza contare di nuovo
la rosa). Nessun campo da riempire. Le celle 5, 6 e 7 accettano anche le strategie ML con il loro numero: «1, 3, M2».

**Bozza del testo sopra la cella 4b** (massimo 6 righe, `docs/81` §5):
> **Cosa fa:** il modello ML guarda ogni volta che un trigger della rosa è scattato (un caso) e impara, dai filtri veri in quel
> momento, quali casi battono il mercato della stessa ora al netto dei costi; poi prova sulla selezione le strategie che
> entrano solo nei casi migliori.
> **Come leggere:** «Casi: 9.353 sulla ricerca, buoni il 54%» (esempio); la tabella dei pesi più grandi («TREND_CONTEXT long
> +0,42: quando è vero, i casi long sono buoni più spesso»); le 18 strategie ML con ricerca e selezione, «scelta» per quelle
> che passano; accanto il gemello (quanti dei 50 casi pescati a caso fanno meglio).
> **Poi:** scrivi i numeri «M…» delle scelte nella cella 5, insieme a quelli della 4 se vuoi.

**Cosa mostra la cella 4b:** una riga dei casi (quanti, per lato, quota di buoni); i pesi più grandi; la tabella delle 18
strategie ML (numero M1…M18, regola breve «ML long, 16 barre, il 30% dei casi», ricerca: trade, EV, t; selezione: trade, EV,
t, esito, motivo; gemello su ricerca e selezione: EV mediano e gemelli meglio su 50), le scartate in una sezione chiusa; il
conto delle prove accanto. **Cella 5:** «M2» entra in cassaforte come «2», con le due colonne del gemello sulla cassaforte.
**Cella 6:** `numero="M2"`. **Cella 7:** le schede ML accanto alle altre. **Glossario:** voci nuove *Modello ML*, *Caso*,
*Etichetta*, *Feature*, *Peso del rendimento*, *Strategia ML*; la voce *Gemello a ingresso casuale* dice anche che per una
strategia ML si pescano i casi del suo gruppo.

**Riuso.** `vetrina_fabbrica.strategie_rimaste` e `_per_moneta` (stessa forma della tabella), `numeri_strategie` (allargato a
«M…»), `cassaforte`, `mm_e_stress`, `schede`.

**Nuovo.** `vetrina_fabbrica.modello_ml(r) -> pd.DataFrame` (cella 4b), che chiama `ml.strategie.seleziona_ml`.

**Collaudo.** Il notebook intero due volte (`test_notebook_fabbrica`): la seconda volta la 4b rilegge e non aggiunge prove;
le celle 4–7 su una ricerca senza ML come oggi.

---

## §10 · Tempi e memoria (punto h)

**Misurato il 02/12 sul pezzo di ricerca della ricerca H4 del 29/11** (PC di Mattia, un processo, sola lettura, §13 Q9 e
§16): dati e indicatori delle 5 monete 3,2 s; le maschere di **tutti** i 1.329 trigger sui due lati 19 s; le basi della rosa
0,1 s; le maschere dei 29 filtri sui due lati 1,4 s. Addestramento con il peso del rendimento e D-b: con A (9.350 casi × 76
colonne) 0,1 s, RAM del processo 0,5 GB; con B (3.675.042 casi × 64 o 2.093 colonne) 18–19 s, picco 2,9 GB. La selezione è
**stimata** in proporzione alle barre (circa 0,56 volte la ricerca): non l'ho aperta.

Le righe della tabella sono le misure di sopra messe insieme, più la selezione stimata; la colonna C è tutta stimata in
proporzione ai casi (non l'ho addestrata: non sta nel PC).

| cella 4b, H4, 5 monete | A (la rosa) | B, un caso per riga | C, un caso per riga |
|---|---|---|---|
| pezzi e cache, ricerca + selezione attaccate | circa 5 s | circa 5 s | circa 5 s |
| maschere dei trigger scelti e dei 29 filtri, ricerca + selezione | circa 3 s | circa 25 s | circa 32 s |
| casi, etichette, pesi, feature | sotto 1 s | 3–8 s | 15–40 s |
| addestramento e probabilità | sotto 0,5 s | circa 20 s | 2–3 minuti |
| 18 strategie × 2 pezzi, e il gemello (1.800 estrazioni) | circa 3 s | circa 5 s | circa 5 s |
| **totale** | **circa 10–20 s** | **circa 1 minuto** | **4–5 minuti** |
| **RAM, picco del processo** | **sotto 1 GB** | **circa 3–3,5 GB** | **circa 20 GB: oltre i 16 GB del PC** |

- Con B o C e **una riga per barra** invece che per caso (§13, Q9, trattamento T-b) le righe sono circa 210.000:
  addestramento sotto 1 s, RAM sotto 1 GB, totale circa 35–45 s, quasi tutto per le maschere dei trigger.
- **Cella 5:** per ogni strategia ML entrata, casi, p e gemello sul pezzo di cassaforte: pochi secondi su H4 con A, qualche
  decina con B. Le celle 1, 2 e 4 non cambiano tempo.
- **M15:** oggi nessun trigger entra nella rosa (`docs/82` §15.8), quindi non c'è una ricerca su cui lanciare la 4b, con
  qualunque Q9. Se un giorno c'è, le barre sono circa 16 volte quelle di H4: con A dipende da quanti trigger entrano; con B
  un caso per riga sarebbero circa 60 milioni di righe (non sta nel PC), una riga per barra circa 3,4 milioni (come B su H4
  oggi: circa 20 s e 3 GB per l'addestramento).
- **RAM:** con A le feature pesano poco (9.350 × 76 byte); con B la matrice dei casi sono 3,7 milioni × 64 colonne, e
  scikit-learn ne fa copie in virgola mobile durante l'addestramento: per questo il picco sale a 3 GB.
- **Tempi ottimizzati:** tutto in un processo, una cache sola per ricerca e selezione, solo le maschere dei trigger scelti
  (non tutti i 1.329), le feature lette solo alle barre dei casi, le basi della rosa calcolate una volta per moneta, nessun
  file grande scritto.

---

## §11 · I file

| file | cosa | additivo? |
|---|---|---|
| `engine/fabbrica/ml/__init__.py`, `casi.py`, `modello.py`, `strategie.py` | §3–§7 | nuovi |
| `engine/fabbrica/valutatore.py` | `trade_completi(s, valutatore, costi, segnale=None)`: i segnali dati, come `trade` e `netti` | solo aggiunte |
| `engine/fabbrica/gemello.py` | `gemello(…, basi_=None)`: le basi già fatte (le candidate dei casi del gruppo, §7), facoltative; senza, tutto come oggi | solo aggiunte |
| `engine/fabbrica/cassaforte.py` | `entra` ed `esito_cassaforte` accettano gli id «ML_» (leggono `ml/`), gemello ML compreso; `trade_entrata` per le schede | solo aggiunte |
| `engine/fabbrica/selezione.py` | `controlla_ammessa` anche sulla tabella ML | solo aggiunte |
| `engine/fabbrica/sessione.py` | il segnale ML già calcolato come condizione temporanea, per le schermate 7, 8 e 9 | solo aggiunte |
| `engine/fabbrica/schede.py` | la scheda ML (regola in parole, pesi per lato, soglia, peso del rendimento, riga del gemello) | solo aggiunte |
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
  `scarto_atr` della rosa, al bit (con qualunque Q9: nella misura del 02/12 i casi ricontati sono gli `eventi` del
  `rosa.json` in tutte le 7.965 righe);
- **niente futuro:** troncamento delle barre dopo il segnale = stesse feature; nessun caso della ricerca con l'uscita nella
  selezione; selezione avvelenata = stesso modello ML; cassaforte avvelenata = tutto identico fino alla cella 5;
- **il modello ML:** stesso seme e stessi casi = stesso JSON; 1 processo = 3; numpy = scikit-learn; un filtro piantato sui
  casi long = il peso più alto nella sua colonna long, non in quella short (D-b); etichette a caso = pesi vicini a zero;
- **il peso del rendimento:** pesi tutti uguali = senza peso, al bit; pesi a media 1, proporzionali a |scarto netto|; un
  filtro con molti piccoli guadagni e poche grandi perdite ha peso positivo senza il peso del rendimento, negativo con;
- **le strategie:** quota 100% = `MotoreVeloce.run` sullo stesso segnale, al bit; quote annidate; un vantaggio piantato
  arriva oltre la selezione con la quota più stretta; famiglie;
- **il gemello delle strategie ML:** con i segnali della strategia = la strategia al bit; stesso seme = stessi numeri, 1
  processo = 3; segnali pescati quanti quelli della strategia, solo sulle barre dei casi del gruppo; il conto non cambia;
  in cassaforte solo dopo il sigillo; tempo (circa 2 s su H4);
- **il conto:** 36 righe «ml», una volta sola; il conto della fabbrica identico nelle righe di prima;
- **cassaforte:** il ML congelato nel registro prima del permesso; senza permesso si ferma; stessi trade rifatti dalla scheda;
- **notebook:** intero due volte; prima di ogni PR la suite completa.

---

## §13 · Le scelte per Mattia

Per ognuna le opzioni con pro e contro, e il mio consiglio. **Decise da Mattia il 01/12:** Q1 = E-a, Q2 = L-a, Q3 = M-a,
Q4 = D-b, Q5 = S-a, Q6 = P-a, Q7 = N-a, Q8 = K-a, più il peso del rendimento (§6) e il gemello delle strategie ML (§7).
**Aperta:** Q9, in fondo. Le opzioni non scelte restano scritte qui sotto, per memoria.

**Q1 · Quale trade misura l'etichetta.** *Decisa il 01/12: E-a.*
- **E-a: l'evento della rosa** (Open di *i*+1 → Close di *i*+H, nessuno stop, costo di commissione e passo, funding no).
  *Pro:* è lo scarto netto che la rosa calcola già; una definizione sola fra rosa e ML; collaudo al bit con la rosa.
  *Contro:* il trade vero ha lo stop di emergenza al 90° percentile e il funding: in rari casi l'etichetta dice «buono» e il
  trade è uscito prima allo stop.
- **E-b: il trade della fabbrica** (uscita standard X0, stop 90, funding), meno il mercato della stessa ora in H barre.
  *Pro:* misura proprio il trade che si fa. *Contro:* un trade fermato dallo stop dopo 3 barre si confronta con il mercato
  di 16; il calcolo è nuovo (il valutatore su ogni caso, anche sovrapposto) e non si collauda con la rosa.
- *Consiglio:* **E-a**. Lo stop al 90° percentile tocca pochi trade; il giudizio sui trade veri lo fanno selezione e
  cassaforte.

**Q2 · Quale «mercato della stessa ora».** *Decisa il 01/12: L-a.*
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
- *Consiglio:* **L-a**. Quanto resta della deriva dopo la selezione lo fa leggere il gemello delle strategie ML (§7, deciso il
  01/12).

**Q3 · Il modello ML.** *Decisa il 01/12: M-a.*
- **M-a: regressione logistica** (L2, C = 1). *Pro:* la più semplice; un peso per filtro, scritto in parole sulla scheda;
  deterministica; la probabilità si rifà dal JSON con una riga di numpy; 0,04 s su H4. *Contro:* non vede le combinazioni
  («il filtro A aiuta solo se c'è anche B»).
- **M-b: boosting ad alberi piccoli** (scikit-learn `HistGradientBoostingClassifier`, profondità 3, 200 alberi, numeri
  fissi). *Pro:* vede le combinazioni. *Contro:* una scatola nera: la scheda non dice la regola in parole; il file è un
  pickle legato alla versione di scikit-learn; con 9.000 casi rumorosi impara anche il rumore; 6 s su 400.000 casi.
- **M-c: un albero di decisione di profondità 2–3.** *Pro:* si legge («se A e non B → p 0,6»). *Contro:* instabile (un caso
  in più cambia l'albero) ed è quasi una teoria della fabbrica (trigger + 2 filtri): aggiunge poco.
- *Consiglio:* **M-a**. Le combinazioni di due filtri le prova già il turno 2 della fabbrica.

**Q4 · Un lato o due.** *Decisa il 01/12: D-b (non il mio consiglio, D-a).*
- **D-a: un modello ML, un peso per filtro** (47 feature). *Pro:* più casi per ogni peso; «il filtro dalla parte del trade
  è vero» ha lo stesso senso per long e short; l'effetto direzionale dell'ora lo toglie già l'etichetta. *Contro:* un filtro
  che aiuta il long e danneggia lo short prende un peso medio.
- **D-b: un modello ML, un peso per filtro e per lato** (29 × 2 + 18 = 76 feature). *Pro:* ogni lato i suoi pesi, sempre in
  un file. *Contro:* il doppio dei pesi con gli stessi casi (lo short ha 4.203 casi).
- **D-c: due modelli ML.** Come D-b, ma due file e due addestramenti.
- *Consiglio:* **D-a**.
- **Deciso da Mattia: D-b.** Il motivo: è coerente con la sua decisione del 30/10 (un modello long e uno short) e con la
  deriva vista su H4, dove i filtri possono valere diversamente per i due lati; resta un file solo (§6). Le feature sono
  29 × 2 + i tipi di caso.

**Q5 · Le soglie.** *Decisa il 01/12: S-a.*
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

**Q6 · Il conto delle prove.** *Decisa il 01/12: P-a.*
- **P-a:** una prova per strategia ML per pezzo (§8): 36 su H4, più la cassaforte. *Pro:* la regola di oggi, nessun numero
  inventato. *Contro:* l'addestramento «sceglie» fra 76 feature (con D-b) e non è contato.
- **P-b:** come P-a, più una prova per ogni peso del modello ML (+76 con D-b). *Pro:* fa vedere che il modello ML sceglie fra molte
  cose. *Contro:* un numero di convenzione: un peso non è una strategia provata.
- *Consiglio:* **P-a**, con la riga sulla scheda «il modello ML ha 76 pesi, stimati sul pezzo di ricerca» (76 con la rosa e
  D-b).

**Q7 · Dove sta nel notebook.** *Decisa il 01/12: N-a.*
- **N-a: la cella 4b** nel notebook della fabbrica (§9). *Pro:* un passo che si dice in una frase; vale anche su una ricerca
  già fatta, senza rilanciarla e senza contare di nuovo la rosa; il codice della ricerca non cambia; cassaforte, MM e schede
  sono le celle di oggi. *Contro:* una cella in più; i numeri «M…» accanto a quelli della 4.
- **N-b: dentro la cella 2**, dopo la selezione, come il gemello; le strategie ML nella tabella della 4. *Pro:* nessuna cella
  nuova. *Contro:* cambia la ricerca (config versione 8: le ricerche della 7, come quella del 29/11, non avrebbero il ML, e
  una ricerca nuova conta di nuovo le 7.965 prove della rosa); modifiche non additive in `ricerca.py`.
- **N-c: un notebook a parte.** *Contro:* ripete Avvio, cassaforte, MM e schede: un terzo notebook da tenere allineato.
- *Consiglio:* **N-a**.

**Q8 · scikit-learn.** *Decisa il 01/12: K-a.*
- **K-a: scikit-learn 1.9.1, bloccata**, solo per addestrare; la probabilità con numpy dal JSON. *Pro:* codice collaudato
  da milioni di persone. *Contro:* una dipendenza nuova (oggi il repo non la usa), da bloccare anche su Colab.
- **K-b: la regressione logistica scritta in numpy** (il metodo di Newton, circa 30 righe). *Pro:* nessuna dipendenza.
  *Contro:* codice nostro da collaudare (contro scikit-learn, che servirebbe comunque nel collaudo).
- *Consiglio:* **K-a**.

**Il peso del rendimento.** *Deciso da Mattia il 01/12 (nuovo).* Ogni caso pesa |scarto netto| in ATR, a media 1, come
`PESO_RENDIMENTO = True` del repo ML (31/10): dove entra, collaudo e contro in §6.

**Il gemello delle strategie ML.** *Deciso da Mattia il 01/12 (era in Visto a parte).* Regola, colonne, collaudi e tempo in
§7.

**Q9 · Quali trigger danno i casi.** *Aperta.*

**Perché la domanda (Mattia, 01/12).** La rosa esclude i trigger che in media fanno zero ma sono buoni in certe condizioni,
che è proprio quello che il modello ML deve trovare; e i casi oggi sono pochi (9.353).

- **A: la rosa** (t netto ≥ 1,96, due metà, famiglie e rho, come ora): 14 trigger × lato.
- **B: tutti i trigger misurati dalla rosa con scarto netto medio > 0** sul pezzo di ricerca, a quell'orizzonte (regola di
  Mattia del 01/11). Un tipo di caso per ogni (trigger, lato, H) che la passa.
- **C: tutti i trigger con abbastanza eventi** (i 7.965 misurati dalla rosa, almeno 200 eventi: `rosa.min_eventi`).

**La misura** (02/12, sola lettura, solo pezzo di ricerca della ricerca `20261129_d7b44c752200`; nessuna prova nel conto,
niente selezione né cassaforte; script e risultati fuori dal repo, `Analisi_fabbrica_fuori_repo/20261202_q9_casi/`). I pezzi
sono letti con `dati.carica_pezzi`, con le stesse impronte del `rosa.json`; le maschere dei trigger rifatte come nella cella 1.
**Collaudo:** i casi ricontati sono gli `eventi` del `rosa.json` in tutte le 7.965 righe, al bit.

| sul pezzo di ricerca, 5 monete, H4 | A · la rosa | B · scarto netto > 0 | C · tutti |
|---|---|---|---|
| trigger × lato | 14 | 1.064 (967 trigger) | 2.655 (1.329 trigger) |
| tipi di caso (trigger, lato, H) | 18 | 2.035 | 7.965 |
| eventi (trigger, lato, moneta, barra) | 8.175 | 2.164.065 | 8.758.482 |
| **casi** | **9.353** | **3.675.245** | **26.221.017** |
| casi long / short | 5.150 / 4.203 | 1.503.542 / 2.171.703 | 13.110.757 / 13.110.260 |
| barre diverse (moneta, barra, gruppo) | 9.090 | 208.390 | 212.477 |
| **casi sovrapposti** (sulla barra di un altro caso dello stesso gruppo) | **263 (2,8%)** | **3.466.855 (94,3%)** | **26.008.540 (99,2%)** |
| casi sulla stessa barra: in media / al più | 1,0 / 3 | 17,6 / 170 | 123 / 364 |
| **barre del gruppo con almeno un caso** (su 35.646 barre utili) | **1–9%** | **95–99%** | **99%** |
| tempo della cella 4b (§10) | 10–20 s | circa 1 minuto | 4–5 minuti |
| RAM, picco del processo (§10) | sotto 1 GB | 3–3,5 GB | circa 20 GB: non sta nel PC |

Per gruppo (lato, H): casi / barre diverse (tipi di caso).

| gruppo | A | B | C |
|---|---|---|---|
| long 4 | 394 / 394 (1) | 358.704 / 34.321 (280) | 4.379.322 / 35.484 (1.328) |
| long 16 | 1.604 / 1.547 (4) | 510.155 / 34.693 (329) | 4.370.962 / 35.424 (1.328) |
| long 32 | 3.152 / 3.069 (4) | 634.683 / 35.112 (355) | 4.360.473 / 35.344 (1.328) |
| short 4 | 332 / 332 (1) | 337.945 / 33.800 (223) | 4.379.160 / 35.475 (1.327) |
| short 16 | 1.981 / 1.935 (4) | 716.289 / 35.214 (368) | 4.370.799 / 35.415 (1.327) |
| short 32 | 1.890 / 1.813 (4) | 1.117.469 / 35.250 (480) | 4.360.301 / 35.335 (1.327) |

Solo per capire quanto toglie il resto della rosa (non è un'opzione): con il solo t netto ≥ 1,96, senza due metà, famiglie
e rho, sarebbero 61 trigger × lato, 91 tipi, 55.207 casi.

**Che cosa dicono i numeri.**
1. **Con A i casi sono eventi distinti:** stanno sull'1–9% delle barre, e solo il 2,8% divide la barra con un altro caso.
2. **Con B e C i trigger scattano quasi sempre:** in ogni gruppo il 95–99% delle barre ha almeno un caso, in media 18 (B) o
   123 (C) sulla stessa barra. L'etichetta, i filtri e il peso di un caso dipendono solo da moneta, barra, lato e H, non dal
   trigger: i casi sulla stessa barra sono la stessa riga ripetuta, diversi solo nella colonna del tipo. I 3,7 milioni di
   casi di B sono circa 208.000 situazioni diverse: rispetto ad A l'informazione nuova cresce di circa 23 volte, non di 400.
3. **Con B e C il trigger smette di scegliere.** La strategia ML entra «quando scatta almeno un trigger del gruppo e p ≥
   soglia», ma un trigger scatta quasi sempre: sceglie solo il modello ML, cioè i filtri. È un altro prodotto: un modello dei
   filtri su quasi tutte le barre.
4. **Il motivo della domanda, onestamente.** Con la regressione logistica (M-a, decisa) la probabilità è una somma di pesi:
   il modello ML può imparare «con il filtro F i casi sono migliori», per tutti i trigger insieme, e con la colonna del tipo
   una base per ogni trigger. Non può imparare «il trigger X è buono solo con il filtro F»: quella è una combinazione trigger
   × filtro, che vede il boosting (M-b) o che la fabbrica prova già con le teorie trigger + filtro. B risponde al motivo solo
   in parte.

**Con B (e C) i tipi di caso sono centinaia o migliaia: come trattarli.**
- **T-a: una colonna per tipo**, come con A: con B 58 + 2.035 = 2.093 colonne, 3,7 milioni di righe. *Pro:* la stessa regola
  di A; ogni trigger ha la sua base. *Contro:* i 2.035 pesi del tipo si stimano sullo stesso pezzo dove B ha scelto i trigger
  (scarto netto > 0 sulla ricerca): la base di ogni trigger è in buona parte il caso con cui è stato scelto; una scheda con
  2.093 pesi non si legge; circa 1 minuto e 3 GB su H4, su M15 non sta nel PC.
- **T-b: solo lato e H** (6 colonne), con **una riga per barra** (moneta, barra, lato, H): le righe ripetute diventano una.
  *Pro:* 64 pesi, una scheda che si legge; ogni barra conta una volta (con un caso per riga una barra dove scattano 170
  trigger conterebbe 170 volte, senza motivo); circa 210.000 righe, 35–45 s, sotto 1 GB. *Contro:* il trigger sparisce dal
  modello ML; «caso» non vuol più dire evento ma barra, quindi cambia la decisione 3 del 29/11 (§1).
- **T-c: niente colonna del tipo** (58 colonne). *Pro:* la più corta. *Contro:* le soglie sono per gruppo, quindi dentro un
  gruppo l'ordine dei casi è quasi quello di T-b; ma i pesi dei filtri si mescolano con le differenze fra i gruppi (un filtro
  vero più spesso a 32 barre prende anche l'effetto dell'orizzonte). Sei colonne in più (T-b) tolgono il problema.
- *Consiglio, se Mattia sceglie B:* **T-b**. *Cosa cambia nelle strategie ML:* restano i 6 gruppi lato × H, le 18 strategie e
  le 36 prove; la regola di ogni gruppo nomina da 223 a 480 trigger (elencati nel `.json` della scheda, non in parole); in
  live si calcolano tutti (il codice dei generati c'è); il gemello pesca fra il 95–99% delle barre, cioè misura i filtri
  contro una barra a caso. Con T-b, B e C differiscono per meno del 5% delle barre.

**Consiglio: A.** Con i numeri misurati:
- con B e C i trigger coprono il 95–99% delle barre: il trigger non sceglie più e la strategia ML diventa un modello dei soli
  filtri. Se è quello che si vuole, è un prodotto diverso, e la sua versione semplice è «tutte le barre, una riga per barra»,
  non B (stesso risultato, senza la lista di 1.064 trigger da calcolare in live): lo metto in Visto a parte (§14);
- i casi in più di B sono soprattutto ripetizioni (94,3% sovrapposti): le situazioni diverse crescono di 23 volte, non di 400;
- con la colonna del tipo (T-a) i 2.035 pesi dei trigger imparano il caso con cui B li ha scelti; senza (T-b) il trigger esce;
- la combinazione «trigger X buono solo con il filtro F», il motivo della domanda, la regressione logistica non la vede con
  nessuna delle tre;
- A costa 10–20 s e meno di 1 GB, 76 pesi da leggere, e il trigger sceglie ancora (1–9% delle barre).

*Il contro di A, onesto:* i casi restano pochi. Il gruppo short a 4 barre ne ha 332 e il long a 4 barre 394: lì le quote
strette cadono quasi sempre alla condizione 2; lo short ha 29 pesi dei filtri su 4.203 casi, circa 145 casi per peso (la
regolarizzazione L2 li tiene piccoli). E A cerca le condizioni buone solo per i trigger già buoni in media.

---

## §14 · Visto a parte (non entra nella proposta, si decide insieme)

- *Il gemello delle strategie ML è entrato nella proposta il 01/12 (§7).*
- **Un tetto al peso del rendimento** (il 95° percentile di |scarto netto| della ricerca, come nel repo ML): toglierebbe il
  contro di §6, i pochi trade enormi che pesano molto. Una riga di codice; non c'è, come deciso.
- **Un modello ML dei soli filtri su tutte le barre** (una riga per barra, moneta, lato e H, senza trigger): è dove portano B e
  C di Q9 (§13), detto nella forma più semplice. Un prodotto diverso dal «trigger + modello ML» del 29/11: si propone a parte
  se interessa.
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

Un ramo e una PR ciascuno, in quest'ordine, dopo la scelta di Q9 e il via. Ogni PR con la suite completa prima (circa 28
minuti). Tempi aggiornati il 02/12 con D-b, il peso del rendimento e il gemello; con Q9 = A.

| lavoro | ramo | cosa | tempo stimato |
|---|---|---|---|
| **ML1** | `ml-casi` | `ml/casi.py` (casi, etichette con lo scarto netto per il peso, feature per lato) e i collaudi di §3–§5; una misura in sola lettura sulla ricerca H4 del 29/11, solo pezzo di ricerca: casi per tipo, quota di buoni, tempi; nessuna prova nel conto | 5–7 ore |
| **ML2** | `ml-modello` | `ml/modello.py` (con il peso del rendimento), `ml/strategie.py` fino alla selezione, il gemello delle strategie ML su ricerca e selezione (`gemello.py`, solo aggiunte), il conto, `vetrina_fabbrica.modello_ml`, la cella 4b e il glossario, scikit-learn fra le versioni bloccate | 10–12 ore |
| **ML3** | `ml-cassaforte-schede` | cassaforte (con il gemello dopo il sigillo), MM e stress, schede per le strategie ML; celle 5, 6 e 7 con «M…»; `docs/00` e `docs/81` | 7–9 ore |

Con **Q9 = B e T-b** (una riga per barra) ML1 cresce di circa 2–3 ore (le righe per barra, i collaudi «una barra = una
riga», la lista dei trigger del gruppo nella scheda) e ML2 di circa 1 ora; con T-a o con C un caso per riga, la RAM di §10.

Dopo ML2 Mattia può lanciare la cella 4b sulla ricerca H4 e vedere i casi, i pesi, la selezione e il gemello; la cassaforte
arriva con ML3.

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
- **Per l'aggiornamento del 02/12:** l'incarico di Mattia del 01/12; `docs/82` §16.5–§16.7 e §16.10 (il gemello);
  `engine/fabbrica/gemello.py` per intero; `rosa_lista.py` (testa, `base_moneta`, `_misura`, `misura_trigger`); in
  `ricerca.py` `prepara`, `scrivi_rosa` e `leggi_rosa`; in `generatore.py` `segnali_trigger`, `rosa_dei_trigger`,
  `orizzonti_rosa`, `filtri_rimasti`; `dati.carica_pezzi` e `dati.orologio`; del repo ML `pesi.pesi_rendimento` e
  `modello.addestra` (il peso del rendimento). Della ricerca `20261129_d7b44c752200`, in sola lettura: **tutte le 7.965 righe
  del campo `rosa` di `rosa.json`** (eventi, scarto netto e t sul pezzo di ricerca), `rimaste`, le impronte e `config.json`.
- **La misura di Q9** (§13), sola lettura, script e log in `Analisi_fabbrica_fuori_repo/20261202_q9_casi/` (`q9_statico.py`,
  `q9_misura.py`, `log.txt`): pezzi letti con `dati.carica_pezzi` (le barre della cassaforte si buttano alla lettura), solo
  il pezzo di ricerca; le maschere di tutti i trigger e dei filtri, le basi della rosa, i casi di A, B e C, e un addestramento
  di prova con A e con B per tempi e RAM (i suoi pesi non li ho guardati). Nessuna riga nel conto, nessun file scritto nella
  cartella della ricerca, niente selezione né cassaforte.
