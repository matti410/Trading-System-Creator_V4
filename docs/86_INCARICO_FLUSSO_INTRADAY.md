# 86 · Incarico: flusso degli scambi e intraday senza limite di durata

**Incarico del 05/12/2026** (Mattia e il revisore, per Claude Code). **Repo: V4.**
Flusso: proposta in testo senza codice (`docs/87_PROPOSTA_FLUSSO_INTRADAY.md`) → revisione → via di Mattia → codice, una
PR per lavoro → merge fatto da Mattia.
**Stato al 07/12/2026:** lavori 1 e 2, Fase A e Fase B fatti; lavoro 3 tolto; il lavoro 4 diventa il flusso nuovo di
§7 (bozza decisa il 07/12, `docs/88` con la proposta). Dove §2–§6 divergono da §7, vale §7.
**Indice:** §1 Perché · §2 Decisioni · §3 Tabella sorgente e due viste · §4 Lavori in ordine · §5 Regole · §6 Regole sui modelli ML · §7 Il flusso nuovo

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
   trovare da solo le configurazioni). *Dal 07/12 i blocchi a terzili sono solo filtri: i trigger di flusso si tolgono
   (§7).*
5. ~~Funding nella rosa: sì~~ *Superata il 07/12 (§7): la classifica dei trigger è prima dei costi; il funding resta un
   costo vero nel valutatore e nell'etichetta del ML.*
6. **Filtri di flusso nella fabbrica solo dopo la Fase B** (05/12). *Via dato da Mattia il 07/12 (§7).*
7. **Modelli della vista ML:** LightGBM, XGBoost e AdaBoost (05/12). *Dal 07/12, per ora, solo LightGBM, uno per lato
   (§6 e §7).*
8. ~~Griglia degli orizzonti, in barre: 4 / 8 / 12 / 16 / 24 / 32 / 64 / 128~~ *Superata il 07/12: diventa la curva
   dell'orizzonte di §7.*
9. **Vista fabbrica: finestra W = 14 barre** (05/12) per `sbil`, `accordo` e `assorb`; percentile e mediana su 200
   barre.
10. **Vista ML: più finestre, 5 / 14 / 50 / 200 barre** (05/12), perché è il modello a scegliere.
11. ~~Funding nella rosa = funding dell'evento meno il funding medio~~ *Superata il 07/12 (§7), con il lavoro 3. Resta
    la lettura della Fase A: con il funding intero lo short incassa il carry qualunque sia il trigger (H2 a 128 barre:
    lordo −0,040, costo 0,020, funding incassato 0,074, netto +0,014).*
12. **Fase B su M30, H1, H2** (05/12, Q8 di `docs/87`). Fatta.

**Aggiornamento di `77`:** il funding come **segnale o stato** resta fuori (decisione del 29/10); come **costo** c'è già
nel valutatore (`exchange.funding_per_trade`, aggiornato a ogni avvio con le candele). Il flusso degli scambi non è
«meccanica dello strumento»: è dato di mercato. Il limite «trade da 1 a 8 ore» di `77` cade.

## §3 · La tabella sorgente e le due viste

**Sorgente.** Le barre di ogni moneta (OHLCV, ATR giornaliero, funding sui perpetual) più la colonna del volume
comprato a mercato e le **colonne di flusso**, calcolate da **una sola funzione** (`indicatori.colonne_flusso`), sul
passato e senza unità. Nessun file nuovo da gestire: la colonna in più nei CSV delle candele, le colonne derivate al
volo come gli altri indicatori. Finestre **in barre**.

| colonna | formula | lettura |
|---|---|---|
| `delta` | 2 × volume comprato − volume | chi ha spinto nella barra |
| `sbil_W` | Σ delta / Σ volume su W barre (da −1 a +1) | sbilanciamento |
| `accordo_W` | segno(`sbil_W`) × segno(rendimento cumulato su W) | + flusso sostenuto dal prezzo, − divergenza |
| `assorb_W` | \|Σ delta\| / Σ \|r\| su W barre, diviso la sua mediana su una finestra più lunga | alto = flusso forte, prezzo fermo |
| `pct_W` | percentile di `sbil_W` nella sua storia recente | sbilanciamento estremo o no |

W = quante barre si guardano indietro per calcolare la colonna (come il 14 dell'RSI). Vista fabbrica: **W = 14**;
percentile e mediana su **200 barre** (decisione 9). Vista ML: W = **5, 14, 50, 200** (decisione 10).

**Vista fabbrica (filtri sì/no).** Soglie fisse dai **terzili del solo pezzo di ricerca**, le stesse per tutte le
monete, mai dalla selezione o dalla cassaforte: `sbil_14` 3 stati (forte sell, neutro, forte buy); `pct_14` 3 stati;
`accordo_14` sì/no; `assorb_14` sì/no (sopra o sotto la mediana). **10 filtri**, provati a rotazione sui trigger come
gli altri filtri (§7). I trigger di flusso (le 36 configurazioni) si tolgono il 07/12: nella Fase B corretta erano
circa la fortuna, e la Misura 1 del 06/12 dice che il flusso è uno stato.

**Vista ML (valori continui).** Le stesse colonne, senza soglie, a 5/14/50/200 barre, accanto ai filtri sì/no: il
modello trova da solo le configurazioni (§7).

## §4 · Lavori, in ordine

**Fase A · Misura intraday senza flusso.** **Fatta il 05/12** (resoconto fuori repo,
`Analisi_fabbrica_fuori_repo\20261205_fase_A_intraday`; `docs/87` §6.1).

**Lavoro 1 · Dati: volume comprato a mercato.** **Fatto** (PR #129): colonna `TakerBuyVolume` nei CSV di Binance.

**Lavoro 2 · Colonne di flusso.** **Fatto** (PR #130): `indicatori.colonne_flusso`.

**Fase B · Mappa del flusso.** **Fatta** (05–06/12, fuori repo; la versione corretta in
`20261206_misure_rapide\resoconto_fase_B_corretta.md`; `docs/87` §6.1).

**Lavoro 3 · Funding e orizzonti lunghi nella rosa.** **Tolto il 07/12** (§7): la rosa netta non c'è più.

**Lavoro 4 · Flusso nella fabbrica e nel ML.** **Diventa il flusso nuovo di §7** (incarico in `docs/88`).

## §5 · Regole

- **REGOLA DI MATTIA (06/12/2026): non aggiungere pezzi che possono compromettere inutilmente la pipeline.** Ogni
  controllo, filtro, soglia o confronto in più scarta strategie; messi in fila rendono la ricerca tarata per non far
  passare niente (un «overfitting al contrario»). Un pezzo nuovo si propone con cosa può scartare e il vantaggio
  concreto; decide Mattia; nel dubbio non si aggiunge.
- **Tutto super semplice e intuitivo** (20/11): una strada sola, niente interruttori, ogni passo in una frase.
- **Tempi di calcolo** (22/11): ogni proposta dice il tempo in più.
- Stati e soglie **fissati prima** di guardare i risultati.
- **La cassaforte non guida le modifiche.**
- Timeframe e strumento sono parametri aperti: M15 non è la regola.
- Finestre in barre. Notebook: aggiornare anche i markdown. Suite completa V4 (`python suite_rapida.py --tutte`).
- Spiegare a Mattia come si lancia ogni cosa e cosa si vede. Il merge lo fa Mattia.

## §6 · Regole sui modelli ML (dal 07/12)

- **un LightGBM per il long e uno per lo short**, per ora (XGBoost e AdaBoost dopo, se serve);
- parametri **fissati prima**, non ottimizzati, alberi poco profondi (profondità 2–3);
- niente logistica di controllo e niente scelta fra modelli in selezione (07/12: un confronto in meno);
- **reti neurali: sconsigliate ora.** Su dati tabellari con segnale debole fanno di solito peggio dei modelli ad
  alberi. Da riprendere solo se gli alberi mostrano un segnale.

## §7 · Dopo il test del 06/12: direzione di Mattia

**Il test del 06/12:** una regola sola, fuori dal repo: H1, 5 monete, long con `sbil_14` nel decile 10 e short nel
decile 1 (confini della Misura 1 del 06/12), uscita dopo 8 barre, costi e funding veri; prima sul pezzo di ricerca,
poi una volta sul pezzo di selezione (`20261206_test_regola_flusso\resoconto_test.md`).

**Poi si rivede tutto il flusso, in modo semplice.** Le indicazioni di Mattia:
- l'**event study** si è dimostrato utile;
- **addestrare i modelli su trigger che mostrano un andamento positivo**, sia long sia short, è più di qualcosa;
- i rendimenti medi di un trigger possono non superare i costi, ma **raggruppati per decili (o quintili)** possono
  mostrare una classificazione: decili di eventi che battono i costi;
- obiettivo (stima, non condizione): **12–20 trigger**, per avere un df abbastanza grande da addestrare il modello.
  **Non un trigger solo.**
- vale la regola di §5: nessun pezzo che comprometta inutilmente la pipeline.

**Decisioni di Mattia (06/12, sera) — il concetto, nelle sue parole:**
- i trigger si dividono per lato, **LONG e SHORT**, come sempre. Un trigger entra se sull'orizzonte scelto **porta un
  guadagno medio sopra lo zero**, prima dei costi, sul pezzo di ricerca. Non conta in che direzione stava il mercato:
  i filtri, calcolati intraday (M15, M30, H1), cambiano stato di continuo e non dicono «uptrend» per tutto il periodo.
  **Un trigger non si esclude perché in media non copre i costi.**
- **Fabbrica:** su quei trigger i filtri si provano **a rotazione**: si vede se, togliendo alcuni trade, si battono i
  costi e si guadagna. È lo scopo della ricerca sui filtri.
- **ML:** parte dagli stessi trigger della fabbrica; **un modello per il lato long** (eventi dei trigger long) e **uno
  per il lato short** (eventi dei trigger short). Le feature sono i «filtri» (trend, volatilità, volumi, flusso…): è il
  modello a dare una probabilità a ogni trade. Il modello impara il **rendimento netto vero del trade**.
- **Giudizio:** backtest con le previsioni fatte su dati non visti, con i costi veri: il modello è buono se batte i
  costi e, magari, anche il buy & hold.
- **Quanti trigger:** nessun numero fisso. L'event study mostra, per lato, la classifica dei trigger con guadagno medio
  sopra lo zero (dal più alto); **Mattia sceglie quanti prenderne fra i migliori** (un numero, per lato). I «12–20»
  erano solo una stima, non una condizione.
- La rosa netta (`docs/82` §15: netto dei costi e t netto ≥ 1,96 sul trigger da solo, due metà, famiglie, rho) va
  nella direzione opposta e si toglie.

**Il flusso nuovo (07/12), bozza decisa da Mattia (`docs/88`).** Scelte di Mattia del 07/12:
- **orizzonte:** H teorico per la classifica → Mattia sceglie il portafoglio di trigger → curva del guadagno medio di
  tutti gli eventi del portafoglio per ogni H (da 1 a 2 × H teorico) → Mattia sceglie **un H per lato** guardando la
  curva;
- **uscita:** a H barre con lo stop di emergenza al 90° percentile; X1 e X3 tolte;
- **controlli della fabbrica** dopo l'event study: come oggi per il primo giro; decide Mattia guardando l'imbuto;
- **ML:** solo LightGBM, uno per lato, per ora;
- **flusso nella fabbrica:** i 10 stati di §3 come filtri;
- **l'ottimizzatore genetico sui valori si toglie:** le combinazioni trigger/filtro le provano già i due turni.
