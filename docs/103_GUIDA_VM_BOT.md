# docs/103 · Guida: il bot della fabbrica sulla VM

Come far girare sulla VM Windows, su un conto **demo** Pepperstone, le strategie esportate dalla cella 10 del notebook
della fabbrica. Una cosa per paragrafo, con cosa devi vedere. Il progetto è descritto in docs/103_PROPOSTA_BOT.md.

**Indice:** §0 Un bot per conto demo · §1 Python e l'ambiente · §2 MetaTrader 5 · §3 Il repo al commit giusto ·
§4 Le credenziali · §5 La cartella esportata e il .bat · §6 L'avvio e il log · §7 L'avvio automatico (facoltativo) ·
§8 Aggiornare · §9 Fermare · §10 I file che il bot scrive

---

## §0 · Un bot per conto demo

**Un bot per conto demo** (decisione di Mattia, 19/12). Il bot calcola i lotti dal saldo del conto e considera sue
tutte le posizioni con i suoi magic number. Un secondo bot o dei trade a mano sullo stesso conto cambierebbero saldo,
margine e tetto della leva. Per far girare due esportazioni insieme servono due conti demo, ognuno con il suo file
delle credenziali e il suo `.bat`.

Il bot manda ordini veri sul conto a cui MetaTrader 5 è collegato. Prima di avviarlo controlla che sia il conto **demo**.
Il bot controlla solo che il server sia quello del profilo (`PepperstoneUK-Demo`).

## §1 · Python e l'ambiente

1. Installa Miniconda (per il tuo utente) da <https://docs.anaconda.com/miniconda/>. Lascia le scelte di base.
2. Apri «Anaconda Prompt» dal menu Start e crea l'ambiente `bot` con le versioni bloccate del progetto:

   ```
   conda create -n bot python=3.12 -y
   conda activate bot
   pip install TA-Lib==0.8.1 numba==0.68.0 lightgbm==4.7.0 MetaTrader5==5.0.6231 pandas numpy scipy
   ```

   **Cosa devi vedere:** alla fine «Successfully installed …», senza righe rosse «ERROR».
3. Le altre librerie che il motore usa si installano dal repo (§3): `pip install -r requirements.txt` dentro la cartella
   del repo, se il file c'è. Se all'avvio il bot si ferma con «No module named …», installa quel nome con `pip install`
   e riavvia.

## §2 · MetaTrader 5

1. Installa MetaTrader 5 di Pepperstone e accedi al conto **demo** (server `PepperstoneUK-Demo`).
   **Il saldo del demo** si sceglie quando apri il conto, con la tabella del lotto minimo di
   `docs/104_PROPOSTA_PIU_BOT.md` (§1.1): se il saldo è piccolo, molti ingressi saltano perché i lotti sono sotto il
   minimo del broker. Con più bot sullo stesso conto ognuno usa saldo ÷ numero di bot, quindi serve un saldo più alto:
   per esempio **100.000 $ per 8 bot** (12.500 $ a bot). Con quel saldo e il rischio 0,5% a trade, nel conto di
   collaudo sulle valute non salta nessun ingresso e sull'oro ne salta il 34%; con 200.000 $ il 3%.
2. Nel «Market Watch» (Ctrl+M), con il tasto destro → «Simboli», aggiungi tutti i simboli dell'esportazione e quelli
   per il cambio in dollari. La cella 10 li scrive nel `bot.json`, alle voci `simboli` e `simboli_cambio` (per esempio
   EURUSD, GBPUSD, USDJPY, NZDUSD, XAUUSD).
3. Strumenti → Opzioni → Grafici → «Barre max nel grafico»: metti il valore più alto («Unlimited»), poi chiudi e riapri
   MT5. Il bot scarica a ogni barra la finestra scritta nel `bot.json` (per esempio 2.000 barre più la settimana).
4. Strumenti → Opzioni → Expert Advisor: spunta «Consenti il trading algoritmico». In alto il pulsante «Algo Trading»
   deve essere **verde**: se è rosso, MT5 rifiuta gli ordini del bot.
5. Annota il percorso di `terminal64.exe` (di solito `C:\Program Files\Pepperstone MetaTrader 5\terminal64.exe`):
   serve al §4.

## §3 · Il repo al commit giusto

Il bot usa le funzioni della ricerca. Per questo non parte se il codice della VM è diverso da quello con cui la cella
10 ha esportato (decisione 7): rispetto al commit scritto nel `bot.json` (voce `commit`) non deve essere cambiato niente
fuori da `bot/`, `docs/` e dai notebook, nemmeno con modifiche non salvate.

1. Installa Git per Windows (<https://git-scm.com/download/win>), con le scelte di base.
2. Nell'Anaconda Prompt:

   ```
   cd C:\
   git clone https://github.com/matti410/Trading-System-Creator_V4.git
   cd Trading-System-Creator_V4
   git checkout <commit>
   ```

   Al posto di `<commit>` scrivi il numero alla voce `"commit"` del `bot.json` (40 lettere e cifre).
   **Cosa devi vedere:** «HEAD is now at …» con l'inizio di quel numero.

Se il bot si ferma con «rispetto al commit … sono cambiati N file …», il messaggio elenca i file cambiati. Riporta il
repo a quel commit: `git status` mostra cosa è cambiato e `git checkout <commit>` lo riporta.

## §4 · Le credenziali

Il repo è pubblico: le credenziali stanno in un file **fuori dal repo**, per esempio `C:\bot\credenziali_mt5.txt`, con
quattro righe:

```
login=12345678
password=la-password-del-conto-demo
server=PepperstoneUK-Demo
path=C:\Program Files\Pepperstone MetaTrader 5\terminal64.exe
```

Il bot legge il file all'avvio. Login e password non finiscono mai nel log. Non mettere mai questo file nella cartella
del repo.

## §5 · La cartella esportata e il .bat

1. Copia sulla VM la cartella che la cella 10 ha scritto nella cartella della ricerca, per esempio in
   `C:\bot\bot_20261219_0926_1-2-3-4-5-6-7`. Dentro ci sono `bot.json` e la copia del profilo (`PEPPERSTONE_RAZOR.json`).
2. Apri `C:\Trading-System-Creator_V4\bot\avvia_bot.bat` con il Blocco note e scrivi nella parte CONFIG:
   - `CARTELLA` = la cartella copiata al punto 1;
   - `CREDENZIALI` = il file del §4;
   - `PYTHON_ENV` = `bot` e `MINICONDA` = la cartella di Miniconda (di solito va bene com'è).
3. Salva. Il `.bat` sta in `bot/` e quindi non ferma il bot (decisione 7).

## §6 · L'avvio e il log

Apri MT5 (§2), poi fai doppio clic su `bot\avvia_bot.bat`. Si apre una finestra nera con il log. Ogni riga comincia
con l'ora UTC e un'etichetta:

| etichetta | cosa vuol dire |
|---|---|
| `[STATO]` | all'avvio: commit, esportazione, simboli, rischio, finestra, strategie con il magic; posizioni ritrovate |
| `[LOOP]` | una barra nuova di un simbolo lavorata, con i secondi di calcolo e le posizioni aperte |
| `[SEGNALE]` | una strategia ha il segnale sulla barra appena chiusa (con lo stop in %) |
| `[ENTRY]` | ordine eseguito: lotti, prezzo, stop, ticket |
| `[EXIT]` | posizione chiusa dal bot dopo N barre |
| `[SL]` | posizione chiusa dal broker allo stop di emergenza |
| `[SKIP]` | ingresso saltato: lotto sotto il minimo, margine che non basta, ordine rifiutato 3 volte |
| `[REGISTRO]` | riga scritta nel registro dei trade: netto teorico accanto a quello vero |
| `[ERRORE]` | qualcosa non va: il messaggio dice cosa e a che tentativo; il bot rifà la stessa barra al giro dopo (ogni secondo), finché riesce o finché arriva la barra successiva (allora una riga dice che la barra è stata lasciata) |

**Cosa devi vedere nei primi minuti:**
1. Alcune righe `[STATO]`, con «MT5 collegato al server PepperstoneUK-Demo» e alla fine «pronto: 0 posizioni aperte del
   bot; si comincia dalla prossima barra nuova». Se ci sono strategie ML, prima le righe «ML …: N casi recuperati».
2. All'inizio della barra dopo (su M15: al quarto d'ora) una riga `[LOOP]` per simbolo. Il calcolo dura meno di un
   secondo per simbolo con la finestra di 2.000 barre.
3. Le righe `[SEGNALE]` ed `[ENTRY]` solo quando una strategia ha il segnale: anche per ore può non succedere niente.

Il log si scrive anche in `<cartella esportata>\log\AAAAMMGG.log`, un file al giorno.

## §7 · L'avvio automatico (facoltativo)

Per far ripartire il bot quando la VM si riaccende: Utilità di pianificazione di Windows → «Crea attività di base» →
«All'accesso» → «Avvia programma» → scegli `avvia_bot.bat`. Al riavvio il bot ritrova le sue posizioni aperte dai
magic number e dal commento degli ordini, conta le barre già passate e chiude subito quelle oltre le N barre.

## §8 · Aggiornare

- **Strategie nuove:** lancia la cella 10 per le nuove strategie, copia la nuova cartella sulla VM e cambia `CARTELLA`
  nel `.bat`. Se la nuova cartella ha un commit diverso, porta prima il repo a quel commit (§3).
- **Le posizioni aperte quando cambi esportazione:** il nuovo bot non tocca le posizioni con magic number che non
  conosce (lo scrive in una riga `[STATO]`). Prima di cambiare, aspetta che le vecchie posizioni si chiudano (al più N
  barre) oppure chiudile a mano in MT5.
- **Codice nuovo:** il repo va sempre al commit dell'esportazione (`git fetch`, poi `git checkout <commit>`), mai a un
  commit più nuovo.

## §9 · Fermare

Chiudi la finestra nera (o premi Ctrl+C). Gli stop di emergenza restano sul broker. Le posizioni aperte restano aperte:
il bot le ritrova quando lo riavvii (§7). Se non vuoi riavviarlo, chiudile a mano in MT5.

## §10 · I file che il bot scrive

Tutti nella cartella esportata:
- `registro_trade.csv`: una riga per trade arrivato a N barre (anche per un ingresso saltato, con il motivo). Accanto
  ci sono il trade teorico del motore e quello vero del broker, con le differenze in % e in ATR. Il file si scrive
  solo in aggiunta.
- `registro_in_attesa.json`: i trade che non sono ancora arrivati a N barre (serve al riavvio).
- `casi_ml.csv`: solo con strategie ML, i casi del modello visti dal bot (servono al percentile dopo un riavvio).
- `dati/`: le barre dell'ultima finestra scaricata (si riscrivono a ogni barra).
- `log/`: il log, un file al giorno.
