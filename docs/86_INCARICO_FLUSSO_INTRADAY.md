# 86 · Incarico: flusso degli scambi e intraday senza limite di durata

**Incarico del 05/12/2026** (Mattia e il revisore, per Claude Code). **Repo: V4.**
Flusso: proposta in testo senza codice (`docs/87_PROPOSTA_FLUSSO_INTRADAY.md`) → revisione → via di Mattia → codice, una
PR per lavoro → merge fatto da Mattia.
**Indice:** §1 Perché · §2 Decisioni · §3 Tabella sorgente e due viste · §4 Lavori in ordine · §5 Regole · §6 Regole sui modelli ML

## §1 · Perché

- Nei giri su M15 e H4 nessuna strategia regge (H4, 5 monete: cassaforte 0 su 7). Lo scarto lordo tipico, in ATR
  giornaliero, è M15 0,001–0,002, H1 0,003–0,009, H4 0,013–0,031; il costo di andata e ritorno è circa 0,02 ATR su
  ogni timeframe. Lo scarto cresce con le **ore di permanenza**, non con la dimensione della barra.
- **Potenza statistica** (esempio semplificato, trade con oscillazione di circa 1 ATR): per vedere t = 2 su +0,02 ATR
  netti servono circa 10.000 trade indipendenti; su +0,1 ATR ne bastano circa 400. Intraday i casi sono molti, quindi
  il limite diventa **scarto contro costo**; su H4 e oltre i casi sono pochi.
- Tre leve scelte da Mattia: **durata libera**, **funding giusto nella misura**, **informazione che il prezzo non
  contiene** (flusso degli scambi).

## §2 · Decisioni di Mattia (04–05/12/2026)

1. **Lavora soprattutto intraday**, anche sotto H4. Nessun orizzonte fisso; **nessun limite di fine giornata**: nel
   crypto perp non c'è costo overnight né overweek, l'unico costo di durata è il **funding** (circa 1 bp ogni 8 ore in
   condizioni normali, pagato dal long se positivo).
2. **Il flusso entra in parallelo ai trigger di prezzo, non al loro posto.** I trigger di prezzo restano il termine di
   confronto.
3. **Livello 1 = buy contro sell per candela** (taker buy volume). Il livello 2 (footprint per fascia di prezzo da
   aggTrades) è rimandato: si fa solo se il livello 1 mostra qualcosa.
4. **Una tabella sorgente, due viste:** vista fabbrica con blocchi a terzili, vista ML con valori continui (il ML può
   trovare da solo le configurazioni).
5. **Funding nella rosa: sì** (05/12), nella forma della decisione 11.
6. **Filtri di flusso nella fabbrica solo dopo la Fase B** (05/12): Mattia dà il via a Fase B conclusa.
7. **Modelli della vista ML:** LightGBM, XGBoost e AdaBoost (05/12). Reti neurali semplici: solo se il revisore le
   ritiene utili (parere in §6).
8. **Griglia degli orizzonti, in barre: 4 / 8 / 12 / 16 / 24 / 32 / 64 / 128** (05/12).
9. **Vista fabbrica: finestra W = 14 barre** (05/12) per `sbil`, `accordo` e `assorb`; percentile e mediana su 200
   barre.
10. **Vista ML: più finestre, 5 / 14 / 50 / 200 barre** (05/12), perché è il modello a scegliere.
11. **Funding nella rosa = funding dell'evento meno il funding medio** (05/12, dopo la Fase A): ogni evento paga il suo
    funding reale meno il funding medio di una posizione dello stesso lato, sulla stessa moneta, che entra alla stessa
    ora UTC e dura lo stesso orizzonte, sul pezzo di ricerca: lo stesso trattamento del «mercato della stessa ora».
    Motivo: con il funding intero lo short incassa il carry qualunque sia il trigger (Fase A, H2 a 128 barre: lordo
    −0,040, costo 0,020, funding incassato 0,074, netto +0,014; short con t ≥ 1,96 ad almeno un orizzonte 317 su H1 e
    230 su H2, che scendono a 10 e 14 con il funding relativo). In selezione e in cassaforte il funding resta intero
    (valutatore, come oggi). Vale per la rosa (lavoro 3) e per il netto della Fase B.
12. **Fase B su M30, H1, H2** (05/12, Q8 di `docs/87`). H2 solo negli script della Fase B, come nella Fase A.

**Aggiornamento di `77`:** il funding come **segnale o stato** resta fuori (decisione del 29/10); come **costo** c'è già
nel valutatore (`exchange.funding_per_trade`, aggiornato a ogni avvio con le candele: `docs/82` §8) e qui entra anche
nella rosa (decisione 11). Il flusso degli scambi non è «meccanica dello strumento»: è dato di mercato. Il limite
«trade da 1 a 8 ore» di `77` cade.

## §3 · La tabella sorgente e le due viste

**Sorgente.** Le barre di ogni moneta (OHLCV, ATR giornaliero, funding sui perpetual) più la colonna del volume
comprato a mercato e le **colonne di flusso**, calcolate da **una sola funzione** in `engine/` (nome indicativo
`engine/flusso.py`), sul passato e senza unità. Nessun file nuovo da gestire: la colonna in più nei CSV delle candele,
le colonne derivate al volo come gli altri indicatori. Finestre **in barre**, non in ore (regola del 15/11: la formula
in ore di `ML_03` §6.2 è superata).

| colonna | formula | lettura |
|---|---|---|
| `delta` | 2 × volume comprato − volume | chi ha spinto nella barra |
| `sbil_W` | Σ delta / Σ volume su W barre (da −1 a +1) | sbilanciamento |
| `accordo_W` | segno(`sbil_W`) × segno(rendimento cumulato su W) | + flusso sostenuto dal prezzo, − divergenza |
| `assorb_W` | \|Σ delta\| / Σ \|r\| su W barre, diviso la sua mediana su una finestra più lunga | alto = flusso forte, prezzo fermo |
| `pct_W` | percentile di `sbil_W` nella sua storia recente | sbilanciamento estremo o no |

W = quante barre si guardano indietro per calcolare la colonna (come il 14 dell'RSI). Vista fabbrica: **W = 14**;
percentile e mediana su **200 barre** (decisione 9). Vista ML: W = **5, 14, 50, 200** (decisione 10).

**Vista fabbrica (blocchi sì/no).** Soglie fisse dai **terzili del solo pezzo di ricerca**, le stesse per tutte le
monete (`docs/62` §4, regola 1), mai dalla selezione o dalla cassaforte:
- `sbil_W`: 3 stati (forte sell, neutro, forte buy); `pct_W`: 3 stati; `accordo_W`: sì/no; `assorb_W`: sì/no (sopra o
  sotto la mediana);
- **trigger:** la prima barra in cui la configurazione diventa vera (`_evento`, `78` §3.2). 3 × 2 × 2 × 3 = **36
  configurazioni**, long e short separati = 72 trigger, ognuno una prova per orizzonte. Passano dalla **stessa rosa
  netta** di oggi: nessuna strada nuova;
- **filtri:** gli stati singoli, per vedere se il flusso migliora i trigger di prezzo; solo dopo la Fase B (decisione 6).

**Vista ML (valori continui).** Le stesse colonne, senza soglie, su più finestre: il modello trova da solo le
configurazioni. Si innesta su `docs/85` (casi = eventi della rosa × orizzonte; etichetta = scarto netto; gruppi; pesi),
aggiungendo le colonne continue ai filtri sì/no. Controlli: modello poco profondo, soglia sul pezzo di selezione,
giudizio in cassaforte, gemello a ingresso casuale. La regressione logistica di `docs/85` è lineare e non trova
configurazioni (somma pesi, non vede «A e B insieme»): serve un modello ad alberi (§6).

## §4 · Lavori, in ordine

**Fase A · Misura intraday senza flusso** (sola lettura, fuori repo, nessuna riga nel conto, solo pezzo di ricerca).
Rosa al netto di commissione, spread e **funding reale** su M15, M30, H1, H2 (i CSV mancanti si scaricano con le
funzioni esistenti), con la griglia di orizzonti decisa (4/8/12/16/24/32/64/128 barre). Per ogni timeframe × orizzonte:
scarto lordo, netto, funding medio, numero di eventi, t, **edge minimo visibile** (circa 2 × dev. standard / √eventi),
trigger con t netto ≥ 1,96 e due metà positive; costo in ATR per fascia oraria e weekend contro giorni feriali; tempo
di calcolo. Serve a decidere dove vale lavorare. Numeri senza verdetto.
**Fatta il 05/12** (resoconto fuori repo, `Analisi_fabbrica_fuori_repo\20261205_fase_A_intraday`): collaudo al bit
passato su 4 timeframe, 94.600 prove viste, nessuna riga nel conto. Lettura con il funding relativo (decisione 11): su
ogni timeframe i trigger che passano sono molto sotto gli attesi per sola fortuna (circa 150 per lato).

**Lavoro 1 · Dati: volume comprato a mercato.** La proposta deve dire:
- come si legge dall'API grezza di Binance (**ccxt scarta il campo**: «via ccxt» in `77` lavoro 4 era sbagliato) per i
  perpetual delle 5 monete e per ogni timeframe usato; se esiste anche su Bybit;
- come `aggiorna_dati` lo scarica insieme alle candele; i CSV già salvati senza la colonna; controlli di copertura (lo
  stesso storico delle candele) e di buchi; tempo di download;
- prove: valori noti, dati inventati, nessun cambiamento ai numeri esistenti (identità al bit).

**Lavoro 2 · Colonne di flusso.** La funzione unica di §3, con: collaudo di lookahead (troncamento), di
degenerazione, di valori noti su dati inventati (buy = sell → `delta` = 0), niente valori dopo un buco nei dati;
identità di tutto il resto. Il tempo di calcolo delle colonne su 5 monete.

**Fase B · Mappa del flusso** (sola lettura, fuori repo, solo pezzo di ricerca; dopo i lavori 1–2; **M30, H1, H2**,
decisione 12). Le 36 configurazioni × lato × orizzonte: lordo e netto con il funding della decisione 11, **curva per
orizzonte** (dove l'effetto compare e dove sparisce), confronto con il gemello a ingresso casuale, edge minimo visibile.
Prima il lordo (c'è informazione?), poi il netto. Numeri senza verdetto; decide Mattia con il revisore.

**Lavoro 3 · Funding e orizzonti lunghi nella rosa** (dopo la Fase A). La proposta deve dire:
- la rosa al netto di commissione, spread e funding con la regola della decisione 11: il funding di ogni evento con la
  **stessa funzione del valutatore** (`exchange.funding_per_trade`), meno il funding medio della stessa moneta, lato,
  ora UTC d'ingresso e orizzonte sul pezzo di ricerca; long e short ognuno per sé; sugli spot nessun funding;
- la griglia di 8 orizzonti (invece di 3) e il tempo in più della cella 1; come si contano le prove in più (una per
  trigger × lato × orizzonte, come oggi); **quanti trigger in più entrano per sola fortuna** con 8 orizzonti (quelli
  vicini sono molto correlati, ma la probabilità di passare ad almeno uno sale);
- prova d'identità: con funding spento e griglia vecchia, la rosa è uguale a oggi al bit (come per §15). Cambia
  `docs/82` §15, dove il funding era «solo nel valutatore»; markdown del notebook.

**Lavoro 4 · Flusso nella fabbrica e nel ML** (dopo la Fase B e il via di Mattia). Blocchi a terzili (trigger e filtri)
nel catalogo; vista ML con le colonne continue su `docs/85`. La proposta dice cosa cambia in `docs/85` e nei lavori
ML1–ML3.

## §5 · Regole

- **Tutto super semplice e intuitivo** (20/11): una strada sola, niente interruttori, ogni passo in una frase.
- **Tempi di calcolo** (22/11): ogni proposta dice il tempo in più.
- Stati e soglie **fissati prima** di guardare i risultati. Ogni configurazione × lato × orizzonte è una prova nel conto.
- **La cassaforte non guida le modifiche**; le fasi A e B toccano solo il pezzo di ricerca.
- Timeframe e strumento sono parametri aperti: M15 non è la regola.
- Finestre in barre. Notebook: aggiornare anche i markdown. Suite completa V4 (`python suite_rapida.py --tutte`).
- Spiegare a Mattia come si lancia ogni cosa e cosa si vede. Il merge lo fa Mattia.

## §6 · Regole sui modelli ML (decisione 7 di Mattia; regole del revisore)

- parametri **fissati prima**, non ottimizzati, alberi poco profondi (profondità 2–3);
- la scelta fra i tre modelli si fa sul **pezzo di selezione** con una regola scritta prima, mai sulla cassaforte;
  ogni modello provato conta come una prova;
- la logistica di `docs/85` resta come controllo: se un modello ad alberi non la batte, impara rumore;
- **reti neurali: sconsigliate ora.** Non riducono l'overfitting: su dati tabellari con segnale debole fanno di solito
  peggio dei modelli ad alberi (`ML_03` §3). Da riprendere solo se gli alberi mostrano un segnale.
