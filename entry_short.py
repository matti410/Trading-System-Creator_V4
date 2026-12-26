"""
Trigger di ingresso SHORT.

Ogni funzione `entry_*` prende il DataFrame di mercato (OHLCV +
indicatori: rsi, ema20, ema50, zlema50) e restituisce una Series
booleana della stessa lunghezza: True dove il trigger scatta.

Tutte le funzioni restituiscono EVENTI (una sola barra True per
occorrenza), non stati.

Due funzioni d'uso, in fondo al file:

  aggiungi_trigger_short(df)   calcola tutti i trigger e li aggiunge come
                                colonne al df (usalo quando ti servono le
                                colonne, es. per ispezionarle a mano).

  registra_trigger_short()     registra tutte le funzioni nel motore
                                (engine.registry), cosi' run_event_study
                                le trova da solo. Va chiamata prima di
                                run_event_study.

Per aggiungere un nuovo trigger:
1. scrivere una nuova funzione `entry_*(df) -> pd.Series`
2. aggiungerla al dizionario `TRIGGER_SHORT` qui sotto
"""
import pandas as pd
import talib

from helpers import (
    _evento,
    _vsa_figure,
    _cross_up,
    _cross_down,
    _cross_down_zlema,
    _ts_rank,
    _cdl_bear,
    _confermato,
    _conferma_ribassista,
)
from engine.indicatori import entra_nel_quintile_r4h
from engine.indicatori import (area_rumore_uscita, canale_24h_impulso, compressione_rottura,
                               massimi_uguali_rottura, movimento_volume_calo, salto_contro, sweep_reclaim)
from engine.indicatori import canale_regressione_piatto, canale_regressione_trend, ritracciamento_trend
from engine.livelli import primo_del_giorno, quarantena_cached, range_finestra
from engine.sessioni import in_sessione


# ------------------------------------------------------------- E1 --------
def entry_short_rsi_cross_overbought(df: pd.DataFrame, threshold: float = 70.0) -> pd.Series:
    """L'RSI attraversa la soglia di ipercomprato verso l'alto -> short."""
    return _evento(_cross_up(df["rsi"], pd.Series(threshold, index=df.index)))


# ------------------------------------------------------------- E2 --------
def entry_short_zlema_cross_down(df: pd.DataFrame) -> pd.Series:
    """Il prezzo attraversa la ZLEMA dall'alto verso il basso -> short."""
    return _evento(_cross_down_zlema(df["Open"], df["Close"], df["zlema50"]))


# ------------------------------------------------------------- E3 --------
def entry_short_intrabar_strength_fade(
    df: pd.DataFrame,
    pos_window: float = 10,
    rank_window: float = 20,
    threshold: float = 0.85,
) -> pd.Series:
    """
    Close nella parte alta del range recente E barra chiusa forte
    rispetto all'apertura -> fade ribassista.
    """
    posizione = _ts_rank(df["Close"], pos_window)
    forza = _ts_rank(df["Close"] / df["Open"], rank_window)
    return _evento((posizione > threshold) & (forza > threshold))


# ------------------------------------------------------------- E4 --------
def entry_short_ema_cross_down(df: pd.DataFrame) -> pd.Series:
    """EMA20 attraversa EMA50 dall'alto verso il basso -> short."""
    return _evento(_cross_down(df["ema20"], df["ema50"]))


# ------------------------------------------------------------- E5 --------
def entry_short_quick_pullback(df: pd.DataFrame) -> pd.Series:
    """Speculare del pullback rapido: rottura ribassista dopo pullback."""
    high2, high1 = df["High"].shift(2), df["High"].shift(1)
    low2, low1 = df["Low"].shift(2), df["Low"].shift(1)
    cond = (low2 < low1) & (high2 > high1) & (df["Close"] < low2)
    return _evento(cond)


# ------------------------------------------------------------- E6 --------
def entry_short_back_in_style(df: pd.DataFrame) -> pd.Series:
    """Speculare di back-in-style, con Low al posto di High."""
    h, l = df["High"], df["Low"]
    cond = (
        (l.shift(3) > h)
        & (h > l.shift(1))
        & (l > l.shift(2))
        & (l.shift(1) > l.shift(2))
    )
    return _evento(cond)


# ------------------------------------------------------------- E7 --------
def entry_short_big_tail_bars(
    df: pd.DataFrame,
    period: float = 10,
    window: float = 2000,
    percentile: float = 0.90,
) -> pd.Series:
    """Prevalenza di bear tail bars nel decile alto della propria storia recente."""
    o, h, l, c = df["Open"], df["High"], df["Low"], df["Close"]
    bull_tail = (c > o) & ((o - l) > (c - o)) & (h > h.shift(1))
    bear_tail = (c < o) & ((h - o) > (o - c)) & (l < l.shift(1))
    bull_count = bull_tail.rolling(int(period)).sum()
    bear_count = bear_tail.rolling(int(period)).sum()

    soglia = bear_count.rolling(int(window)).quantile(percentile).shift(1)
    cond = (bull_count < bear_count) & (bear_count > soglia)
    return _evento(cond)


# ------------------------------------------------------------- E8 --------
def entry_short_closing_pattern_only(df: pd.DataFrame) -> pd.Series:
    """Speculare di closing-pattern-only: chiusure in accelerazione ribassista."""
    c = df["Close"]
    cond = (c.shift(1) < c.shift(3)) & (c < c.shift(2)) & (c.shift(2) < c.shift(1))
    return _evento(cond)


# ------------------------------------------------------------- E9 --------
def entry_short_closing_pattern_only_ii(df: pd.DataFrame) -> pd.Series:
    """Speculare di closing-pattern-only-II, disuguaglianze invertite."""
    c = df["Close"]
    cond = (
        (c.shift(1) > c.shift(2))
        & (c.shift(2) > c.shift(5))
        & (c.shift(5) > c.shift(3))
        & (c.shift(3) > c.shift(4))
    )
    return _evento(cond)


# ------------------------------------------------------------ E10 --------
def entry_short_hanging_man(df: pd.DataFrame) -> pd.Series:
    """Hanging Man -> stessa geometria dell'Hammer, ma in coda a un uptrend."""
    return _cdl_bear(df, talib.CDLHANGINGMAN)


# ------------------------------------------------------------ E11 --------
def entry_short_shooting_star(df: pd.DataFrame) -> pd.Series:
    """Shooting Star -> reversal ribassista dopo un uptrend."""
    return _cdl_bear(df, talib.CDLSHOOTINGSTAR)


def entry_short_shooting_star_confirmed(df: pd.DataFrame) -> pd.Series:
    """Shooting Star + chiusura ribassista sulla barra successiva."""
    return _confermato(_cdl_bear(df, talib.CDLSHOOTINGSTAR), _conferma_ribassista(df))


# ------------------------------------------------------------ E12 --------
def entry_short_engulfing(df: pd.DataFrame) -> pd.Series:
    """Bearish Engulfing."""
    return _cdl_bear(df, talib.CDLENGULFING)


def entry_short_engulfing_confirmed(df: pd.DataFrame) -> pd.Series:
    """Bearish Engulfing + chiusura ribassista sulla barra successiva."""
    return _confermato(_cdl_bear(df, talib.CDLENGULFING), _conferma_ribassista(df))


# ------------------------------------------------------------ E13 --------
def entry_short_harami(df: pd.DataFrame) -> pd.Series:
    """Bearish Harami."""
    return _cdl_bear(df, talib.CDLHARAMI)


def entry_short_harami_confirmed(df: pd.DataFrame) -> pd.Series:
    """Bearish Harami + chiusura ribassista sulla barra successiva."""
    return _confermato(_cdl_bear(df, talib.CDLHARAMI), _conferma_ribassista(df))


# ------------------------------------------------------------ E14 --------
def entry_short_harami_cross(df: pd.DataFrame) -> pd.Series:
    """Bearish Harami Cross."""
    return _cdl_bear(df, talib.CDLHARAMICROSS)


def entry_short_harami_cross_confirmed(df: pd.DataFrame) -> pd.Series:
    """Bearish Harami Cross + chiusura ribassista sulla barra successiva."""
    return _confermato(_cdl_bear(df, talib.CDLHARAMICROSS), _conferma_ribassista(df))


# ------------------------------------------------------------ E15 --------
def entry_short_dark_cloud_cover(df: pd.DataFrame) -> pd.Series:
    """Dark Cloud Cover -> reversal ribassista dopo un uptrend."""
    return _cdl_bear(df, talib.CDLDARKCLOUDCOVER)


# ------------------------------------------------------------ E16 --------
def entry_short_evening_star(df: pd.DataFrame) -> pd.Series:
    """Evening Star -> reversal ribassista dopo un uptrend."""
    return _cdl_bear(df, talib.CDLEVENINGSTAR)


# ------------------------------------------------------------ E17 --------
def entry_short_three_inside(df: pd.DataFrame) -> pd.Series:
    """Three Inside Down."""
    return _cdl_bear(df, talib.CDL3INSIDE)


# ------------------------------------------------------------ E18 --------
def entry_short_three_outside(df: pd.DataFrame) -> pd.Series:
    """Three Outside Down."""
    return _cdl_bear(df, talib.CDL3OUTSIDE)


# ------------------------------------------------------------ E19 --------
def entry_short_three_black_crows(df: pd.DataFrame) -> pd.Series:
    """Three Black Crows -> speculare di Three White Soldiers."""
    return _cdl_bear(df, talib.CDL3BLACKCROWS)


# ------------------------------------------------------------ E20 --------
def entry_short_marubozu(df: pd.DataFrame) -> pd.Series:
    """Bearish Marubozu -> candela di piena convinzione ribassista."""
    return _cdl_bear(df, talib.CDLMARUBOZU)


# ------------------------------------------------------------ E21 --------
def entry_short_belt_hold(df: pd.DataFrame) -> pd.Series:
    """Bearish Belt-hold."""
    return _cdl_bear(df, talib.CDLBELTHOLD)


def entry_short_belt_hold_confirmed(df: pd.DataFrame) -> pd.Series:
    """Bearish Belt-hold + chiusura ribassista sulla barra successiva."""
    return _confermato(_cdl_bear(df, talib.CDLBELTHOLD), _conferma_ribassista(df))


# =========================================================================
# TEMPO + PREZZO
# Speculari delle omonime long in entry_long.py. Stesse garanzie: nessun
# lookahead, quarantena esclusa dal calcolo dei livelli, nessun parametro.
# =========================================================================


def entry_short_asian_range_breakdown(df: pd.DataFrame) -> pd.Series:
    """
    La chiusura esce sotto il minimo del range asiatico -> short.

    Range dall'apertura di Tokyo all'apertura di Londra; trigger
    dall'apertura di Londra alla chiusura di New York, una volta al giorno.
    """
    livelli = range_finestra(df, "TOKYO", "LONDRA")
    finestra = in_sessione(df, "LONDRA") | in_sessione(df, "NEW_YORK")
    rottura = (df["Close"] < livelli["minimo"]) & livelli["pronto"] & finestra
    pulita = ~quarantena_cached(df)["totale"]
    return primo_del_giorno(rottura & pulita, df)


def entry_short_prev_day_low_breakdown(df: pd.DataFrame) -> pd.Series:
    """
    La chiusura esce sotto il minimo della giornata FX precedente -> short.

    Giornata ancorata al rollover delle 17:00 di New York. Trigger valido
    per tutta la giornata, una volta sola.
    """
    livelli = range_finestra(df, "ROLLOVER")
    rottura = (df["Close"] < livelli["minimo"]) & livelli["pronto"]
    pulita = ~quarantena_cached(df)["totale"]
    return primo_del_giorno(rottura & pulita, df)


# ------------------------------------------------------------ E24 --------
def entry_short_cycle_turn_down(df: pd.DataFrame) -> pd.Series:
    """
    Il ciclo dominante smette di salire e inizia a scendere -> short.

    Speculare di E24_CYCLE_TURN_UP: `ciclo_pendenza` passa da positiva a
    negativa.

    Fonte dell'idea: Sofien Kaabar, "Forecasting Market Cycles with Fourier
    Transform in Python", 29/9/2026, https://medium.com/@kaabar-sofien/forecasting-market-cycles-with-fourier-transform-in-python-9b29c110cd3c
    """
    zero = pd.Series(0.0, index=df.index)
    return _evento(_cross_down(df["ciclo_pendenza"], zero))


# ------------------------------------------------------------ E25 --------
def entry_short_atc_pvo_setup_down(df: pd.DataFrame) -> pd.Series:
    """
    Setup completo della fonte, lato short (speculare di E25_ATC_PVO_SETUP_UP,
    come lo scrive l'autore): il canale adattivo passa da rialzista a
    ribassista, la barra del segnale e la precedente chiudono sotto
    l'apertura, l'istogramma del PVO e' sotto zero.

    Dal 9/10/2026 sostituisce E25_SHORT_ADAPTIVE_CHANNEL_DOWN.

    Fonte: "Adaptive Trend Channel" di MarketStructureLab (TradingView,
    licenza CC BY-NC-SA 4.0), usato in Sayedali Richu, "Want to Find Better
    Trading Opportunities? Start With These 2 Indicators", 24/9/2026,
    https://medium.com/@sayedali_3166/want-to-find-better-trading-opportunities-start-with-these-2-indicators-ea37c3ee6f55
    """
    regime = df["atc_regime"]
    cambio = (regime == -1) & (regime.shift(1) == 1)
    rossa = df["Close"] < df["Open"]
    due_rosse = rossa & rossa.shift(1, fill_value=False)
    return _evento(cambio & due_rosse & (df["pvo_hist"] < 0))


# ------------------------------------------------------------ E26 --------
def entry_short_supertrend_iix_setup_down(df: pd.DataFrame) -> pd.Series:
    """
    Setup completo della fonte, lato short (speculare di
    E26_SUPERTREND_IIX_SETUP_UP): il Supertrend passa da rialzista a
    ribassista, la barra precedente chiude sotto l'apertura, l'Intraday
    Intensity a 21 barre e' sotto zero.

    Dal 9/10/2026 sostituisce E26_SHORT_SUPERTREND_DOWN.

    Fonte: Sayedali Richu, "My Simple Formula for Filtering Intraday Buy &
    Sell Signals", 27/9/2026, https://medium.com/@sayedali_3166/my-simple-formula-for-filtering-intraday-buy-sell-signals-0267e115d0f5
    """
    direzione = df["st_dir"]
    cambio = (direzione == -1) & (direzione.shift(1) == 1)
    precedente_rossa = (df["Close"] < df["Open"]).shift(1, fill_value=False)
    return _evento(cambio & precedente_rossa & (df["iix"] < 0))


# ------------------------------------------------------------ E27 --------
def entry_short_vsa_bearish(df: pd.DataFrame) -> pd.Series:
    """
    Figura VSA ribassista: "climax" oppure "no demand" -> short.
    Speculare di E27_VSA_BULLISH.

    Fonte: PyQuantLab, "Volume Spread Analysis (VSA) Strategy: Quantifying
    Market Action for Trading Signals with Rolling Backtesting", 20/6/2025,
    https://medium.com/@pyquantlab/volume-spread-analysis-vsa-strategy-quantifying-market-action-for-trading-signals-with-rolling-9aa57fb79fe9
    """
    figure = _vsa_figure(df)
    return _evento(figure["climax_sell"] | figure["no_demand"])


# ------------------------------------------------------------ E28 --------
def entry_short_vfi_cross_down(df: pd.DataFrame) -> pd.Series:
    """
    Il Volume Flow Indicator (colonna `vfi`) passa sotto lo zero -> short.
    Speculare di E28_VFI_CROSS_UP.

    Fonte dell'indicatore: LazyBear, "Volume Flow Indicator [LazyBear]",
    TradingView, https://www.tradingview.com/script/MhlDpfdS-Volume-Flow-Indicator-LazyBear/
    (nessuna licenza dichiarata). Regola d'ingresso: docs/51 §3, V1.
    """
    zero = pd.Series(0.0, index=df.index)
    return _evento(_cross_down(df["vfi"], zero))


# ------------------------------------------------------------ E29 --------
def entry_short_squeeze_release_down(df: pd.DataFrame) -> pd.Series:
    """
    Rilascio dello squeeze con momentum negativo -> short. Speculare di
    E29_SQUEEZE_RELEASE_UP (stesso rilascio, `sqz_mom` sotto zero).

    Fonte dell'indicatore: LazyBear, "Squeeze Momentum Indicator [LazyBear]",
    TradingView, https://www.tradingview.com/script/nqQ1DT5a-Squeeze-Momentum-Indicator-LazyBear/
    (nessuna licenza dichiarata; moltiplicatore BB corretto, vedi
    engine.indicatori.squeeze_momentum). Regola: docs/51 §3, M1.
    """
    rilascio = (df["sqz_on"].shift(1) == 1) & (df["sqz_on"] == 0)
    return _evento(rilascio & (df["sqz_mom"] < 0))


# ------------------------------------------------------------ E30 --------
def entry_short_wavetrend_cross_down(df: pd.DataFrame, rank_window: int = 500,
                                     percentile: float = 0.90) -> pd.Series:
    """
    WaveTrend: WT1 incrocia sotto WT2 mentre WT1 e' in ipercomprato (nel 10%
    piu' alto delle proprie ultime 500 barre) -> short. Speculare di
    E30_WAVETREND_CROSS_UP.

    Fonte dell'indicatore: LazyBear, "WaveTrend Oscillator [WT]", TradingView,
    https://www.tradingview.com/script/2KE8wTuF-Indicator-WaveTrend-Oscillator-WT/
    (nessuna licenza dichiarata). Regola: docs/51 §3, M2; soglia a percentile
    rolling al posto di +-60 (traduzione nostra, scelta di Mattia il 15/10/2026).
    """
    ipercomprato = _ts_rank(df["wt1"], rank_window) >= percentile
    return _evento(_cross_down(df["wt1"], df["wt2"]) & ipercomprato)


# ------------------------------------------------------------ E31 --------
def entry_short_triple_screen_down(df: pd.DataFrame) -> pd.Series:
    """
    Triple Screen di Elder, setup completo -> short. Speculare di
    E31_TRIPLE_SCREEN_UP, come lo descrive l'autore: pendenza del
    MACD-Histogram H4 in discesa, Force Index dell'ultima H1 chiusa sopra
    zero, chiusura M15 sotto il minimo dell'ultima H1 chiusa (evento).

    Fonte: A. Elder, "Trading for a Living", Wiley 1993, cap. 43 (pp. 235-243).
    """
    cond = ((df["mtf_h4_macdh_pend"] < 0) & (df["mtf_h1_force"] > 0)
            & (df["Close"] < df["mtf_h1_low"]))
    return _evento(cond)


def entry_short_algox_careful_down(df: pd.DataFrame) -> pd.Series:
    """
    AlgoXplorer 0.1c, setup completo con ingresso "careful" -> short. Come
    lo scrive lo script, NON speculare del long al punto 3:

      1. etichetta Sell: candela PVSRA climax ribassista, chiusura Heikin
         Ashi sotto la EMA a 50 dei minimi, massimo HA uguale all'apertura
         HA (nessuna ombra superiore), chiusura HA sotto il minimo HA della
         barra prima; l'ultimo segnale non era gia' un Sell
      2. ingresso: prima barra dopo il Sell, prima del Buy, il cui minimo HA
         scende sotto il minimo HA della candela del Sell

    Colonna `algox_careful` (engine.indicatori.algoxplorer).

    Fonte: "AlgoXplorer 0.1c", indicatore Pine v5 scritto da Mattia e da un
    amico, uso concordato (docs/50 §10, riga 13; 17/10/2026).
    """
    return _evento(df["algox_careful"] == -1)


def entry_short_algox_novol_careful_down(df: pd.DataFrame) -> pd.Series:
    """
    Come E32_SHORT_ALGOX_CAREFUL_DOWN ma senza la candela PVSRA
    (interruttore "Forex" acceso), su tutti i symbol. Colonna
    `algox_nv_careful`.

    Fonte: "AlgoXplorer 0.1c" (Mattia e un amico), docs/50 §10, riga 13.
    """
    return _evento(df["algox_nv_careful"] == -1)


def entry_short_vsa_trend_go_down(df: pd.DataFrame) -> pd.Series:
    """
    VSA · Modulo Unico, GO trend following -> short. Speculare di
    E34_VSA_TREND_GO_UP: asta ribassista confermata, momentum ribassista,
    forza >= 1, incongruenza VSA ribassista nelle 3 barre prima con il
    massimo a non piu' di 2 corpi mediani da uno swing, candela di conferma
    ribassista con corpo >= 50° percentile. Senza sessione. Colonna `vsa_go`.

    Fonte: "VSA · Modulo Unico" (Mattia), docs/50 §10, riga 14.
    """
    return _evento(df["vsa_go"] == -1)


def entry_short_vsa_stop_reverse_down(df: pd.DataFrame) -> pd.Series:
    """
    VSA · Modulo Unico, Stop & Reverse -> short: CHoCH al ribasso chiuso da
    una candela ribassista con corpo >= 65° percentile. Colonna `vsa_sr`.

    Fonte: "VSA · Modulo Unico" (Mattia), docs/50 §10, riga 14.
    """
    return _evento(df["vsa_sr"] == -1)


# ------------------------------------------------------------ E36 --------
def entry_short_intraday_momentum_down(df: pd.DataFrame) -> pd.Series:
    """
    Momentum intraday: il prezzo delle 09:30 di New York e' sotto quello
    delle 17:00 del giorno di trading prima (`imm_r1` < 0) -> short alle
    16:30, da chiudere alle 17:00 con X_ORA_@17:00. Rendimento zero: nessun
    trade. Una volta al giorno, sulla candela che finisce alle 16:30.

    Fonte: Shen, Urquhart, Wang, "Bitcoin Intraday Time-Series Momentum",
    Financial Review 57(2), 2022, §3.4, formula 7 (idea di Gao, Han, Li,
    Zhou, J. of Financial Economics 2018). Colonne: engine.indicatori.
    momentum_intraday.
    """
    return _evento(df["imm_r1"] < 0)


# ------------------------------------------------------------ E37 --------
def entry_short_intraday_momentum_combo_down(df: pd.DataFrame) -> pd.Series:
    """
    Momentum intraday combinato (setup in AND, come nella fonte) -> short
    alle 16:30, da chiudere alle 17:00 con X_ORA_@17:00:

      1. la «prima mezz'ora» e' scesa: 17:00 del giorno prima -> 09:30
         (`imm_r1` < 0)
      2. la penultima mezz'ora e' salita: 16:00 -> 16:30 (`imm_r12` > 0)

    Fonte: Shen, Urquhart, Wang, "Bitcoin Intraday Time-Series Momentum",
    Financial Review 57(2), 2022, §3.4, formula 8.
    """
    return _evento((df["imm_r1"] < 0) & (df["imm_r12"] > 0))


# ------------------------------------------------------------ E38 --------
def entry_short_hour_momentum_down(df: pd.DataFrame) -> pd.Series:
    """
    Coppia di ore 8~22 (momentum): l'ora 07:00 -> 08:00 UTC e' scesa
    (`ora_r8` < 0) -> short alle 21:00 UTC dello stesso giorno, da chiudere
    alle 22:00 con X_ORA_@22:00_UTC. Rendimento zero: nessun trade.

    Fonte: Wen, Bouri, Xu, Zhao, "Intraday return predictability in the
    cryptocurrency markets: momentum, reversal, or both", North American J.
    of Economics and Finance 62, 2022 (SSRN 4080253), Tab. 2 e §5.1 eq. 8.
    Colonna: engine.indicatori.rendimenti_ore_utc.
    """
    return _evento(df["ora_r8"] < 0)


# ------------------------------------------------------------ E39 --------
def entry_short_hour_reversal_down(df: pd.DataFrame) -> pd.Series:
    """
    Coppia di ore 12~13 (inversione): l'ora 11:00 -> 12:00 UTC e' salita
    (`ora_r12` > 0) -> short alle 12:00 UTC, da chiudere alle 13:00 con
    X_ORA_@13:00_UTC. Rendimento zero: nessun trade.

    Fonte: Wen, Bouri, Xu, Zhao, North American J. of Economics and Finance
    62, 2022 (SSRN 4080253), Tab. 2 e §5.1 eq. 8. Colonna:
    engine.indicatori.rendimenti_ore_utc.
    """
    return _evento(df["ora_r12"] > 0)


# ------------------------------------------------------------ E40 --------
def entry_short_jump_momentum_down(df: pd.DataFrame) -> pd.Series:
    """
    Momentum dopo un salto: al primo controllo di mezz'ora della giornata in
    cui il rendimento dalla chiusura di ieri (17:00 di New York) scende sotto
    il 10° percentile dei rendimenti giornalieri delle ultime 250 giornate
    (`salto` == -1) -> short, da chiudere alla chiusura con X_ORA_@17:00.
    Al massimo una volta al giorno.

    Fonte: Baltussen, Da, Lammers, Martens, "Hedging demand and market
    intraday momentum", J. of Financial Economics 2021 (SSRN 3760365),
    §4.3 e Tab. 10. Colonna: engine.indicatori.salto_giornaliero.
    """
    return _evento(df["salto"] == -1)


# ------------------------------------------------------------ E41 --------
def entry_short_daily_quintile_down(df: pd.DataFrame) -> pd.Series:
    """
    Quintili del rendimento giornaliero: la giornata appena chiusa (da una
    mezzanotte UTC alla successiva) ha un rendimento nel 1° quintile, cioe'
    sotto il 20° percentile delle 300 giornate chiuse prima
    (`quintile_giorno` == -1) -> short all'inizio della giornata dopo. Una
    volta al giorno, sulla candela che finisce a mezzanotte UTC; l'uscita e'
    quella del sistema (tempo o ora scelta).

    Fonte: Liu, Tsyvinski, "Risks and Returns of Cryptocurrency", Review of
    Financial Studies 2021 (NBER WP 24877), §4.1, Tab. 14-17; finestra di
    300 giornate e passo giornaliero di Mattia (19/10/2026). Colonna:
    engine.indicatori.quintile_giornaliero.
    """
    return _evento(df["quintile_giorno"] == -1)


# ------------------------------------------------------------ E45 --------
def entry_short_r4h_enters_q5(df: pd.DataFrame) -> pd.Series:
    """
    Rendimento recente estremo, inversione (scheda M07 della mappa): il
    rendimento delle ultime 4 ore ENTRA nel quintile piu' alto (Q5) -> short.
    Soglie e finestra della scheda: quintili sulle barre dei 365 giorni prima
    (mappa.fasce_quintili); la barra prima era in un altro quintile noto, senza
    buchi. Nessun parametro nuovo; l'orizzonte della scheda e' di 4 ore.

    Fonte: la mappa delle anomalie, scheda M07 (docs/74), trigger in docs/77
    lavoro 3 (29/10/2026). Funzione: engine.indicatori.entra_nel_quintile_r4h.
    """
    return _evento(entra_nel_quintile_r4h(df, 4))


# ------------------------------------------------------------- E46-E52 ---
# Trigger intraday (02/11/2026, docs/78 e docs/79): gli speculari dei long di
# entry_long.py; fonti, traduzioni e timeframe ammessi sono gli stessi.
# -------------------------------------------------------------------------
def entry_short_canale_24h_impulso_down(df: pd.DataFrame) -> pd.Series:
    """
    Rottura del canale di 24 ore con impulso (setup composto) -> short: il Close scende sotto il
    minimo dei Low delle 24 ore prima e il rendimento degli ultimi 45 minuti e' sotto il suo 40°
    percentile sulle 24 ore (della fonte). M5 e M15.

    Fonte: PyQuantLab, «Impulse Breakout Trading Strategy», Medium, 24/9/2025. Funzione:
    engine.indicatori.canale_24h_impulso.
    """
    return _evento(canale_24h_impulso(df, -1))


def entry_short_compressione_rottura_down(df: pd.DataFrame) -> pd.Series:
    """
    Compressione e rottura del canale (setup composto) -> short: compressione dell'ATR sulla barra
    prima e Close sotto il minimo dei Low delle 3 ore fino alla barra prima (della fonte). M5 e M15.

    Fonte: PyQuantLab, «An Intraday Volatility Breakout Strategy», Medium, 25/5/2025. Funzione:
    engine.indicatori.compressione_rottura.
    """
    return _evento(compressione_rottura(df, -1))


def entry_short_minimi_uguali_rottura_down(df: pd.DataFrame) -> pd.Series:
    """
    Rottura di minimi uguali -> short: gli ultimi 3 minimi locali delle chiusure gia' confermati,
    dentro 500 minuti, stanno entro lo 0,2% e il Close e' <= la loro media x 0,999 (della fonte).
    M5 e M15.

    Fonte: F. Ridder, «I Backtested S&R Breakouts in Python», Coinmonks, 25/11/2023. Funzione:
    engine.indicatori.massimi_uguali_rottura.
    """
    return _evento(massimi_uguali_rottura(df, -1))


def entry_short_sweep_reclaim_massimo(df: pd.DataFrame) -> pd.Series:
    """
    Sweep & reclaim sul massimo -> short (TRADUZIONE NOSTRA: la fonte scrive solo il long; D5 di
    docs/79): nell'ultima ora l'High e' andato sopra l'ultimo massimo confermato (3 ore per lato,
    tenuto fino al successivo) e il Close e' tornato sotto. M5-H1.

    Fonte: R. Shu, «Algo Trading Series, Part 3: The Concept — Hunting for Liquidity», CodeX,
    7/1/2026. Funzioni: engine.indicatori.livello_sweep, sweep_reclaim.
    """
    return _evento(sweep_reclaim(df, -1))


def entry_short_salto_su_contro(df: pd.DataFrame) -> pd.Series:
    """
    Salto di volatilita', contro -> short: il rendimento della barra diviso la deviazione standard
    delle 15 ore prima e' sopra +3 (della fonte). M5-H1.

    Fonte: A. Murtazin, «Intraday Volatility Jump Mean-Reversion Strategy for BTC-USD in Python»,
    DEV Community (regola di docs/78 §5, D2 di docs/79). Funzione: engine.indicatori.salto_z.
    """
    return _evento(salto_contro(df, -1))


def entry_short_movimento_volume_calo_su(df: pd.DataFrame) -> pd.Series:
    """
    Movimento forte con volume in calo, contro -> short: il movimento delle ultime 5 ore e' positivo
    e forte, il volume e' in calo (della fonte). Traduzione oraria tutta nostra. M5-H1.

    Fonte: A. K. Ghosh, «Quantitative Trading — Volume Reversal Strategy», Medium, 25/9/2023.
    Funzione: engine.indicatori.movimento_volume_calo.
    """
    return _evento(movimento_volume_calo(df, -1))


def entry_short_area_rumore_sotto(df: pd.DataFrame) -> pd.Series:
    """
    Area di rumore -> short: a un controllo di mezz'ora il Close esce sotto apertura x (1 - sigma) e
    al controllo prima della stessa giornata non era sotto. Ogni uscita e' un evento. M5, M15, M30.

    Fonte: C. Zarattini, A. Aziz, A. Barbon, «Beat the Market…», SFI Research Paper 24-97, versione
    3/2/2025, §3. Funzione: engine.indicatori.area_rumore_uscita.
    """
    return _evento(area_rumore_uscita(df, -1))


# ------------------------------------------------------------- E53-E55 ---
# Trigger di ritracciamento (25/12/2026, docs/108): gli speculari dei long di
# entry_long.py; fonti e finestre sono le stesse.
# -------------------------------------------------------------------------
def entry_short_ritracciamento_trend_su(df: pd.DataFrame) -> pd.Series:
    """
    Ritracciamento nel trend -> short: il Close e' sopra la media a 20 barre di oltre 3 deviazioni
    standard, e sotto la media a 1.920 barre. Funzione: engine.indicatori.ritracciamento_trend.
    """
    return _evento(ritracciamento_trend(df, -1))


def entry_short_canale_regressione_trend_su(df: pd.DataFrame) -> pd.Series:
    """
    Canale di regressione a favore -> short: il Close e' sopra la retta a 48 barre di oltre 2,5
    deviazioni dei residui, e la retta scende. Funzione: engine.indicatori.canale_regressione_trend.
    """
    return _evento(canale_regressione_trend(df, -1))


def entry_short_canale_regressione_piatto_su(df: pd.DataFrame) -> pd.Series:
    """
    Canale di regressione piatto -> short: il Close e' sopra la retta a 480 barre di oltre 2 deviazioni
    dei residui, e l'R2 della retta e' sotto 0,3. Funzione: engine.indicatori.canale_regressione_piatto.
    """
    return _evento(canale_regressione_piatto(df, -1))


# =========================================================================
# Dizionario nome -> funzione. E' l'unica cosa da toccare per aggiungere
# un trigger: scrivere la funzione qui sopra e aggiungere una riga qui.
# =========================================================================
TRIGGER_SHORT = {
    "E1_SHORT_RSI_CROSS_OVERBOUGHT": entry_short_rsi_cross_overbought,
    "E2_SHORT_ZLEMA_CROSS_DOWN": entry_short_zlema_cross_down,
    "E3_SHORT_INTRABAR_STRENGTH_FADE": entry_short_intrabar_strength_fade,
    "E4_SHORT_EMA_CROSS_DOWN": entry_short_ema_cross_down,
    "E5_SHORT_QUICK_PULLBACK": entry_short_quick_pullback,
    "E6_SHORT_BACK_IN_STYLE": entry_short_back_in_style,
    "E7_SHORT_BIG_TAIL_BARS": entry_short_big_tail_bars,
    "E8_SHORT_CLOSING_PATTERN_ONLY": entry_short_closing_pattern_only,
    "E9_SHORT_CLOSING_PATTERN_ONLY_II": entry_short_closing_pattern_only_ii,
    "E10_SHORT_HANGING_MAN": entry_short_hanging_man,
    "E11_SHORT_SHOOTING_STAR": entry_short_shooting_star,
    # "E11_SHORT_SHOOTING_STAR_CONFIRMED": entry_short_shooting_star_confirmed,   # SPENTO 17/10/2026, versione confermata, al 100% dentro la base (docs/50 §10 septies)
    "E12_SHORT_ENGULFING": entry_short_engulfing,
    # "E12_SHORT_ENGULFING_CONFIRMED": entry_short_engulfing_confirmed,   # SPENTO 17/10/2026, versione confermata, al 100% dentro la base (docs/50 §10 septies)
    "E13_SHORT_HARAMI": entry_short_harami,
    # "E13_SHORT_HARAMI_CONFIRMED": entry_short_harami_confirmed,   # SPENTO 17/10/2026, versione confermata, al 100% dentro la base (docs/50 §10 septies)
    # "E14_SHORT_HARAMI_CROSS": entry_short_harami_cross,   # SPENTO 17/10/2026, al 100% dentro E13 harami (docs/50 §10 septies)
    # "E14_SHORT_HARAMI_CROSS_CONFIRMED": entry_short_harami_cross_confirmed,   # SPENTO 17/10/2026, versione confermata, al 100% dentro la base (docs/50 §10 septies)
    # "E15_SHORT_DARK_CLOUD_COVER": entry_short_dark_cloud_cover,   # SPENTO 17/10/2026, rara: 56-99 eventi in-sample (docs/50 §10 septies)
    "E16_SHORT_EVENING_STAR": entry_short_evening_star,
    # "E17_SHORT_THREE_INSIDE": entry_short_three_inside,   # SPENTO 17/10/2026, al 100% dentro E13 harami (docs/50 §10 septies)
    # "E18_SHORT_THREE_OUTSIDE": entry_short_three_outside,   # SPENTO 17/10/2026, al 100% dentro E12 engulfing (docs/50 §10 septies)
    # "E19_SHORT_THREE_BLACK_CROWS": entry_short_three_black_crows,   # SPENTO 17/10/2026, rara: 7-25 eventi in-sample (docs/50 §10 septies)
    # "E20_SHORT_MARUBOZU": entry_short_marubozu,   # SPENTO 17/10/2026, al 100% dentro E21 belt hold (docs/50 §10 septies)
    "E21_SHORT_BELT_HOLD": entry_short_belt_hold,
    # "E21_SHORT_BELT_HOLD_CONFIRMED": entry_short_belt_hold_confirmed,   # SPENTO 17/10/2026, versione confermata, al 100% dentro la base (docs/50 §10 septies)
    "E22_SHORT_ASIAN_RANGE_BREAKDOWN": entry_short_asian_range_breakdown,
    "E23_SHORT_PREV_DAY_LOW_BREAKDOWN": entry_short_prev_day_low_breakdown,
    "E24_SHORT_CYCLE_TURN_DOWN": entry_short_cycle_turn_down,
    "E25_SHORT_ATC_PVO_SETUP_DOWN": entry_short_atc_pvo_setup_down,    "E26_SHORT_SUPERTREND_IIX_SETUP_DOWN": entry_short_supertrend_iix_setup_down,
    "E27_SHORT_VSA_BEARISH": entry_short_vsa_bearish,
    "E28_SHORT_VFI_CROSS_DOWN": entry_short_vfi_cross_down,
    "E29_SHORT_SQUEEZE_RELEASE_DOWN": entry_short_squeeze_release_down,
    "E30_SHORT_WAVETREND_CROSS_DOWN": entry_short_wavetrend_cross_down,
    "E31_SHORT_TRIPLE_SCREEN_DOWN": entry_short_triple_screen_down,
    "E32_SHORT_ALGOX_CAREFUL_DOWN": entry_short_algox_careful_down,
    "E33_SHORT_ALGOX_NOVOL_CAREFUL_DOWN": entry_short_algox_novol_careful_down,
    "E34_SHORT_VSA_TREND_GO_DOWN": entry_short_vsa_trend_go_down,
    "E35_SHORT_VSA_STOP_REVERSE_DOWN": entry_short_vsa_stop_reverse_down,
    "E36_SHORT_INTRADAY_MOMENTUM_DOWN": entry_short_intraday_momentum_down,
    "E37_SHORT_INTRADAY_MOMENTUM_COMBO_DOWN": entry_short_intraday_momentum_combo_down,
    "E38_SHORT_HOUR_MOMENTUM_DOWN": entry_short_hour_momentum_down,
    "E39_SHORT_HOUR_REVERSAL_DOWN": entry_short_hour_reversal_down,
    "E40_SHORT_JUMP_MOMENTUM_DOWN": entry_short_jump_momentum_down,
    "E41_SHORT_DAILY_QUINTILE_DOWN": entry_short_daily_quintile_down,
    "E45_SHORT_RENDIMENTO_4H_ENTRA_Q5": entry_short_r4h_enters_q5,   # 29/10/2026, scheda M07 della mappa (docs/77)
    # 02/11/2026, trigger intraday (docs/78, docs/79)
    "E46_SHORT_CANALE_24H_IMPULSO_DOWN": entry_short_canale_24h_impulso_down,
    "E47_SHORT_COMPRESSIONE_ROTTURA_DOWN": entry_short_compressione_rottura_down,
    "E48_SHORT_MINIMI_UGUALI_ROTTURA_DOWN": entry_short_minimi_uguali_rottura_down,
    "E49_SHORT_SWEEP_RECLAIM_MASSIMO": entry_short_sweep_reclaim_massimo,   # traduzione nostra (D5)
    # "E50_SHORT_SALTO_SU_CONTRO": entry_short_salto_su_contro,   # SPENTO 02/11/2026, doppione di E3 short (89,5-90,0%, lift >= 2,9; docs/79 §5)
    "E51_SHORT_MOVIMENTO_VOLUME_CALO_SU": entry_short_movimento_volume_calo_su,
    "E52_SHORT_AREA_RUMORE_SOTTO": entry_short_area_rumore_sotto,
    # 25/12/2026, trigger di ritracciamento (docs/108)
    "E53_SHORT_RITRACCIAMENTO_TREND_SU": entry_short_ritracciamento_trend_su,
    "E54_SHORT_CANALE_REGRESSIONE_TREND_SU": entry_short_canale_regressione_trend_su,
    "E55_SHORT_CANALE_REGRESSIONE_PIATTO_SU": entry_short_canale_regressione_piatto_su,
}


def aggiungi_trigger_short(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calcola tutti i trigger short e li aggiunge come colonne al df.
    Non modifica il df originale: ne restituisce una copia.
    """
    df = df.copy()
    for nome_colonna, funzione in TRIGGER_SHORT.items():
        df[nome_colonna] = funzione(df)
    return df


def registra_trigger_short():
    """
    Registra tutti i trigger short nel motore (engine.registry), cosi'
    run_event_study (e il resto del framework) li trova da solo.

    Va chiamata una volta prima di run_event_study. E' sicura da
    richiamare piu' volte nella stessa sessione: i nomi gia' registrati
    vengono saltati con un avviso, non sollevano errore.
    """
    from engine.registry import register_entry, list_entries

    gia_presenti = set(list_entries())
    nuovi = 0
    for nome, funzione in TRIGGER_SHORT.items():
        if nome in gia_presenti:
            print(f"[registra_trigger_short] '{nome}' gia' registrata, salto.")
            continue
        register_entry(nome, direction=-1)(funzione)
        nuovi += 1
    print(f"[registra_trigger_short] {nuovi} entry short registrate "
          f"({len(TRIGGER_SHORT) - nuovi} gia' presenti).")
