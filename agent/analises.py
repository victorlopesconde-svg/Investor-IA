"""
analises.py
Cálculos dos recursos GRATUITOS: indicadores, análise técnica, insights, backtesting, Fórmula Mágica e
comparação de ações. São contas sobre dados públicos: aqui não entra IA (ver relatorios_ia.py).
"""
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np

from erros import ErroUsuario, NaoEncontrado
from market_data import (
    SETORES, cotacoes, dividendos, historico, informacoes, informacoes_de_varios, noticias, normalizar_lista, numero, taxas,
)

# ══════════════════════════════════════════════════════════════════════════════
# ANÁLISE TÉCNICA
# ══════════════════════════════════════════════════════════════════════════════

def analise_tecnica(ticker: str, period: str) -> dict:
    """
    Preços, indicadores e padrões do período pedido (1mo, 3mo, 6mo ou 1y).

    Busca sempre 2 anos: a média de 200 dias precisa de 200 pregões ANTES do primeiro ponto do gráfico.
    Calculada só com os 3 meses exibidos, ela era outra média com o nome errado.
    """
    completo = historico(ticker, "2y")
    hist = completo.reset_index()

    # ── Candles (OHLCV) ────────────────────────────────────────────────────────
    candles = []
    for _, row in hist.iterrows():
        dt = row["Date"]
        date_str = dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt)[:10]
        candles.append({
            "date":   date_str,
            "open":   round(float(row["Open"]),  2),
            "high":   round(float(row["High"]),  2),
            "low":    round(float(row["Low"]),   2),
            "close":  round(float(row["Close"]), 2),
            "volume": int(row["Volume"]),
        })

    closes = [c["close"] for c in candles]

    # ── Médias Móveis ──────────────────────────────────────────────────────────
    def sma(data, n):
        result = []
        for i in range(len(data)):
            if i < n - 1:
                result.append(None)
            else:
                result.append(round(sum(data[i-n+1:i+1]) / n, 2))
        return result

    sma20  = sma(closes, 20)
    sma50  = sma(closes, 50)
    sma200 = sma(closes, 200)

    for i, c in enumerate(candles):
        c["sma20"]  = sma20[i]
        c["sma50"]  = sma50[i]
        c["sma200"] = sma200[i]

    # ── RSI (14) ───────────────────────────────────────────────────────────────
    def compute_rsi(data, period=14):
        result = [None] * len(data)
        if len(data) <= period:
            return result
        gains, losses = [], []
        for i in range(1, period + 1):
            diff = data[i] - data[i - 1]
            gains.append(max(diff, 0))
            losses.append(max(-diff, 0))
        avg_gain = sum(gains) / period
        avg_loss = sum(losses) / period
        for i in range(period, len(data)):
            diff   = data[i] - data[i - 1]
            gain   = max(diff, 0)
            loss   = max(-diff, 0)
            avg_gain = (avg_gain * (period - 1) + gain) / period
            avg_loss = (avg_loss * (period - 1) + loss) / period
            rs     = avg_gain / avg_loss if avg_loss != 0 else 100
            result[i] = round(100 - (100 / (1 + rs)), 2)
        return result

    rsi_values = compute_rsi(closes)
    for i, c in enumerate(candles):
        c["rsi"] = rsi_values[i]

    # ── MACD ───────────────────────────────────────────────────────────────────
    def ema(data, n):
        result = [None] * len(data)
        k = 2 / (n + 1)
        for i in range(len(data)):
            if i < n - 1:
                continue
            if i == n - 1:
                result[i] = sum(data[:n]) / n
            else:
                result[i] = data[i] * k + result[i-1] * (1 - k)
        return result

    ema12 = ema(closes, 12)
    ema26 = ema(closes, 26)
    macd_line = [
        round(a - b, 4) if a is not None and b is not None else None
        for a, b in zip(ema12, ema26)
    ]
    macd_vals = [v for v in macd_line if v is not None]
    signal_raw = ema(macd_vals, 9)
    signal_line = [None] * len(macd_line)
    offset = len(macd_line) - len(signal_raw)
    for i, v in enumerate(signal_raw):
        signal_line[offset + i] = round(v, 4) if v is not None else None

    for i, c in enumerate(candles):
        c["macd"]   = macd_line[i]
        c["signal"] = signal_line[i]
        c["histogram"] = (
            round(macd_line[i] - signal_line[i], 4)
            if macd_line[i] is not None and signal_line[i] is not None
            else None
        )

    # ── Bollinger Bands (20, 2σ) ───────────────────────────────────────────────
    for i, c in enumerate(candles):
        if i < 19:
            c["bb_upper"] = c["bb_lower"] = c["bb_mid"] = None
            continue
        window = closes[i-19:i+1]
        mid    = sum(window) / 20
        std    = math.sqrt(sum((x - mid) ** 2 for x in window) / 20)
        c["bb_upper"] = round(mid + 2 * std, 2)
        c["bb_mid"]   = round(mid, 2)
        c["bb_lower"] = round(mid - 2 * std, 2)

    # ── Daqui em diante, só o período que aparece no gráfico ───────────────────
    pregoes = {"1mo": 21, "3mo": 63, "6mo": 126, "1y": 252}[period]
    candles = candles[-pregoes:]
    closes  = closes[-pregoes:]
    rsi_values = rsi_values[-pregoes:]

    # ── Suporte & Resistência (pivot de swing) ─────────────────────────────────
    def find_pivots(data_list, field, window=5, is_high=True):
        pivots = []
        for i in range(window, len(data_list) - window):
            val = data_list[i][field]
            neighbors = [data_list[j][field] for j in range(i - window, i + window + 1) if j != i]
            if is_high and all(val >= n for n in neighbors):
                pivots.append({"index": i, "price": val, "date": data_list[i]["date"]})
            elif not is_high and all(val <= n for n in neighbors):
                pivots.append({"index": i, "price": val, "date": data_list[i]["date"]})
        return pivots

    resistance_pivots = find_pivots(candles, "high", window=5, is_high=True)
    support_pivots    = find_pivots(candles, "low",  window=5, is_high=False)

    # Agrupa níveis próximos (dentro de 1.5%)
    def cluster_levels(pivots, tolerance=0.015):
        if not pivots:
            return []
        prices  = sorted(set(p["price"] for p in pivots))
        clusters = []
        current  = [prices[0]]
        for p in prices[1:]:
            if (p - current[-1]) / current[-1] < tolerance:
                current.append(p)
            else:
                clusters.append(round(sum(current) / len(current), 2))
                current = [p]
        clusters.append(round(sum(current) / len(current), 2))
        return clusters

    # Suporte é o nível abaixo do preço e resistência, o de cima: um suporte rompido vira resistência.
    niveis = cluster_levels(support_pivots + resistance_pivots)
    support_levels    = [n for n in niveis if n < closes[-1]][-5:]
    resistance_levels = [n for n in niveis if n > closes[-1]][:5]

    # ── Fibonacci (sobre janela recente de ~60 dias) ───────────────────────────
    window_candles = candles[-min(60, len(candles)):]
    fib_high = max(c["high"] for c in window_candles)
    fib_low  = min(c["low"]  for c in window_candles)
    fib_diff = fib_high - fib_low
    fib_ratios = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0]
    fibonacci_levels = {
        f"{r*100:.1f}%".replace(".0%", "%"): round(fib_high - fib_diff * r, 2)
        for r in fib_ratios
    }

    # ── Linha de Tendência (regressão linear sobre fechamentos) ───────────────
    def linear_regression(y_list):
        n = len(y_list)
        x_list = list(range(n))
        sx = sum(x_list); sy = sum(y_list)
        sxy = sum(x * y for x, y in zip(x_list, y_list))
        sxx = sum(x * x for x in x_list)
        denom = n * sxx - sx * sx
        if denom == 0:
            return None, None, None
        slope     = (n * sxy - sx * sy) / denom
        intercept = (sy - slope * sx) / n
        y_pred    = [round(intercept + slope * x, 2) for x in x_list]
        return slope, intercept, y_pred

    slope, intercept, trend_values = linear_regression(closes)
    trend_direction = "alta" if slope and slope > 0 else "baixa"

    for i, c in enumerate(candles):
        c["trend"] = trend_values[i] if trend_values else None

    # ── Detecção de Padrões de Candles ────────────────────────────────────────
    patterns = []

    for i in range(2, len(candles)):
        c0, c1, c2 = candles[i-2], candles[i-1], candles[i]
        o0,h0,l0,cl0 = c0["open"],c0["high"],c0["low"],c0["close"]
        o1,h1,l1,cl1 = c1["open"],c1["high"],c1["low"],c1["close"]
        o2,h2,l2,cl2 = c2["open"],c2["high"],c2["low"],c2["close"]
        body0 = abs(cl0 - o0); body1 = abs(cl1 - o1); body2 = abs(cl2 - o2)
        range0 = h0 - l0 or 0.001; range1 = h1 - l1 or 0.001; range2 = h2 - l2 or 0.001

        # Doji
        if body2 / range2 < 0.1:
            patterns.append({"date": c2["date"], "pattern": "Doji", "type": "neutro",
                              "desc": "Abriu e fechou quase no mesmo preço: indecisão."})

        # Martelo (Hammer) — reversão de baixa
        lower_shadow = min(o2, cl2) - l2
        upper_shadow = h2 - max(o2, cl2)
        if (lower_shadow > body2 * 2 and upper_shadow < body2 * 0.5
                and cl1 < o1):  # tendência de baixa antes
            patterns.append({"date": c2["date"], "pattern": "Martelo", "type": "alta",
                              "desc": "Caiu bastante durante o dia e se recuperou até o fechamento: pode ser o fim de uma queda."})

        # Shooting Star — reversão de alta
        if (upper_shadow > body2 * 2 and lower_shadow < body2 * 0.5
                and cl1 > o1):
            patterns.append({"date": c2["date"], "pattern": "Estrela Cadente", "type": "baixa",
                              "desc": "Subiu bastante durante o dia e devolveu até o fechamento: pode ser o fim de uma alta."})

        # Engolfo de alta (Bullish Engulfing)
        if (cl1 < o1 and cl2 > o2  # candle anterior baixista, atual altista
                and o2 < cl1 and cl2 > o1):
            patterns.append({"date": c2["date"], "pattern": "Engolfo de Alta", "type": "alta",
                              "desc": "O dia de alta cobriu todo o corpo do dia anterior, que foi de queda: a compra tomou a frente."})

        # Engolfo de baixa (Bearish Engulfing)
        if (cl1 > o1 and cl2 < o2
                and o2 > cl1 and cl2 < o1):
            patterns.append({"date": c2["date"], "pattern": "Engolfo de Baixa", "type": "baixa",
                              "desc": "O dia de queda cobriu todo o corpo do dia anterior, que foi de alta: a venda tomou a frente."})

        # Três Soldados Brancos
        if (cl0 > o0 and cl1 > o1 and cl2 > o2
                and cl1 > cl0 and cl2 > cl1
                and body1 > range1 * 0.6 and body2 > range2 * 0.6):
            patterns.append({"date": c2["date"], "pattern": "Três Soldados Brancos", "type": "alta",
                              "desc": "Três altas seguidas, todas com corpo grande: a compra dominou os três dias."})

        # Três Corvos Negros
        if (cl0 < o0 and cl1 < o1 and cl2 < o2
                and cl1 < cl0 and cl2 < cl1
                and body1 > range1 * 0.6 and body2 > range2 * 0.6):
            patterns.append({"date": c2["date"], "pattern": "Três Corvos Negros", "type": "baixa",
                              "desc": "Três quedas seguidas, todas com corpo grande: a venda dominou os três dias."})

    # Deduplica padrões por data (mantém o mais recente)
    seen_dates = {}
    for p in patterns:
        seen_dates[p["date"]] = p
    patterns_clean = list(seen_dates.values())[-10:]  # últimos 10

    # ── Resumo final ──────────────────────────────────────────────────────────
    last_close = closes[-1]
    last_rsi   = next((v for v in reversed(rsi_values) if v is not None), None)

    if last_rsi:
        if last_rsi > 70:   rsi_signal = "Sobrecomprado"
        elif last_rsi < 30: rsi_signal = "Sobrevendido"
        else:               rsi_signal = "Neutro"
    else:
        rsi_signal = "—"

    return {
        "ticker":    ticker,
        "candles":   candles,
        "summary": {
            "last_close":      last_close,
            "trend_direction": trend_direction,
            "trend_slope":     round(slope, 4) if slope else None,
            "rsi":             last_rsi,
            "rsi_signal":      rsi_signal,
        },
        "support_levels":    support_levels,      # os 5 mais próximos do preço
        "resistance_levels": resistance_levels,
        "fibonacci":         fibonacci_levels,
        "fib_range":         {"high": fib_high, "low": fib_low},
        "patterns":          patterns_clean,
    }

# ══════════════════════════════════════════════════════════════════════════════
# INSIGHTS
# ══════════════════════════════════════════════════════════════════════════════

def insights(ticker: str) -> dict:
    """
    Dez leituras estatísticas de preço e volume. São contas, não IA, e descrevem o passado: os textos
    evitam prometer o que o preço vai fazer.
    """
    cinco_anos = historico(ticker, "5y")
    hist = cinco_anos.iloc[-252:]
    # No pregão mais recente o Yahoo às vezes ainda não tem o volume: sem isto, pareceria "volume baixo".
    if len(hist) > 30 and hist["Volume"].iloc[-1] == 0:
        com_volume = hist.iloc[:-1]
    else:
        com_volume = hist
    if len(hist) < 30:
        raise NaoEncontrado(f"{ticker} tem poucos pregões para esta análise (mínimo de 30).")

    closes  = hist["Close"].values.astype(float)
    volumes = com_volume["Volume"].values.astype(float)
    highs   = hist["High"].values.astype(float)
    lows    = hist["Low"].values.astype(float)
    price   = closes[-1]
    cards   = []

    # ── 1. ANOMALIA DE VOLUME ──────────────────────────────────────────────────
    avg_v20 = np.mean(volumes[-20:])
    curr_v  = volumes[-1]
    vratio  = curr_v / avg_v20 if avg_v20 > 0 else 1
    vstd    = np.std(volumes[-20:])
    vz      = (curr_v - avg_v20) / vstd if vstd > 0 else 0
    if vratio > 2:
        vsig, vdesc = "warning", f"O volume foi {vratio:.1f} vezes a média de 20 pregões, bem fora do comum. Vale conferir se saiu alguma notícia."
    elif vratio > 1.4:
        vsig, vdesc = "neutral", f"O volume foi {vratio:.1f} vezes a média de 20 pregões: mais negócios que o normal."
    elif vratio < 0.7:
        vsig, vdesc = "neutral", f"O volume foi {vratio:.1f} vez a média de 20 pregões: poucos negócios, então o preço diz menos."
    else:
        vsig, vdesc = "neutral", f"O volume foi {vratio:.1f} vez a média de 20 pregões, dentro do normal."
    cards.append({"id":"volume_anomaly","category":"technical","title":"Anomalia de Volume",
        "signal":vsig,"value":f"{vratio:.1f}x","description":vdesc,
        "horizon":"short",
        "sparkline":[float(v) for v in volumes[-14:]]})

    # ── 2. TENDÊNCIA RECENTE (reta dos últimos 20 pregões) ────────────────────
    x20 = np.arange(20, dtype=float)
    c20 = closes[-20:]
    slope, intercept = np.polyfit(x20, c20, 1)
    y_pred = slope * x20 + intercept
    ss_tot = np.sum((c20 - np.mean(c20))**2)
    r2     = max(0.0, 1 - np.sum((c20 - y_pred)**2) / ss_tot) if ss_tot > 0 else 0
    inclinacao = (y_pred[-1] / y_pred[0] - 1) * 100
    chg20  = (price / closes[-21] - 1) * 100 if len(closes) > 20 else (price / c20[0] - 1) * 100
    tsig   = "neutral" if abs(inclinacao) < 3 or r2 < 0.4 else "bullish" if inclinacao > 0 else "bearish"
    tdesc  = {"bullish": f"O caminho dos últimos 20 pregões foi para cima, e com regularidade: uma reta explica {r2:.0%} dele.",
              "bearish": f"O caminho dos últimos 20 pregões foi para baixo, e com regularidade: uma reta explica {r2:.0%} dele.",
              "neutral": f"O preço andou de lado ou aos trancos nos últimos 20 pregões: uma reta explica só {r2:.0%} do caminho."
                         if r2 < 0.4 else "O preço quase não saiu do lugar nos últimos 20 pregões."}[tsig]
    cards.append({"id":"trend_projection","category":"predictive","title":"Tendência em 20 Pregões",
        "signal":tsig,"value":f"{chg20:+.1f}%","description":tdesc + " Isso descreve o passado, não o que vem depois.",
        "horizon":"short","sparkline":[float(c) for c in c20]})

    # ── 3. SCORE DE MOMENTUM (RSI + MAs) ─────────────────────────────────────
    delta = np.diff(closes[-15:])
    gains = np.where(delta>0, delta, 0.0)
    losses = np.where(delta<0, -delta, 0.0)
    ag, al = np.mean(gains[-14:]), np.mean(losses[-14:])
    rsi = 100 - (100/(1+ag/al)) if al > 0 else 100.0
    ma50  = np.mean(closes[-50:])  if len(closes)>=50  else np.mean(closes)
    ma200 = np.mean(closes[-200:]) if len(closes)>=200 else np.mean(closes)
    v50  = (price/ma50  - 1)*100
    v200 = (price/ma200 - 1)*100
    mscore = rsi*0.4 + min(100,max(0,50+v50*2))*0.35 + min(100,max(0,50+v200*1.5))*0.25
    msig = "bullish" if mscore>65 else ("bearish" if mscore<35 else "neutral")
    cards.append({"id":"momentum_score","category":"technical","title":"Força do Movimento",
        "signal":msig,"value":f"{mscore:.0f}/100",
        "description":f"{'O preço vem forte.' if mscore>65 else 'O preço vem fraco.' if mscore<35 else 'Sem direção clara.'} Junta o RSI ({rsi:.0f}) e a distância do preço para as médias de 50 pregões ({v50:+.1f}%) e de 200 ({v200:+.1f}%).",
        "horizon":"medium",
        "sparkline":[float(c) for c in closes[-14:]]})

    # ── 4. REGIME DE VOLATILIDADE ─────────────────────────────────────────────
    lr = np.diff(np.log(np.where(closes>0, closes, 1e-9)))
    v20  = np.std(lr[-20:])*np.sqrt(252)*100
    v1y  = np.std(lr)*np.sqrt(252)*100
    vreg = v20/v1y if v1y>0 else 1
    if vreg>1.3:
        vrsig,vrlabel = "warning","Alta"
        vrdesc = f"O preço está balançando {(vreg-1)*100:.0f}% mais que a média do último ano ({v1y:.1f}% ao ano)."
    elif vreg<0.7:
        vrsig,vrlabel = "neutral","Comprimida"
        vrdesc = f"O preço está balançando menos que a média do último ano ({v1y:.1f}% ao ano). Períodos calmos não duram para sempre."
    else:
        vrsig,vrlabel = "neutral","Normal"
        vrdesc = f"O preço está balançando como de costume. A média do último ano é {v1y:.1f}% ao ano."
    cards.append({"id":"volatility_regime","category":"risk","title":"Volatilidade",
        "signal":vrsig,"value":f"{v20:.1f}% ao ano","description":vrdesc,
        "horizon":"medium","sparkline":[]})

    # ── 5. SINAL DE REVERSÃO À MÉDIA (Bollinger) ──────────────────────────────
    ma20b = np.mean(closes[-20:])
    std20 = np.std(closes[-20:])
    ub, lb = ma20b+2*std20, ma20b-2*std20
    bbpos = (price-lb)/(ub-lb) if (ub-lb)>0 else 0.5
    zs    = (price-ma20b)/std20 if std20>0 else 0
    if bbpos<0.1:   rsig = "warning"
    elif bbpos>0.9: rsig = "warning"
    else:           rsig = "neutral"
    cards.append({"id":"mean_reversion","category":"technical","title":"Distância da Média",
        "signal":rsig,"value":f"{(price/ma20b-1)*100:+.1f}%",
        "description":f"{'O preço está bem abaixo' if bbpos<0.1 else 'O preço está bem acima' if bbpos>0.9 else 'O preço está perto'} da média de 20 pregões (R$ {ma20b:.2f}): a distância é de {abs(zs):.1f} desvio-padrão, a régua das Bandas de Bollinger.",
        "horizon":"short",
        "sparkline":[float(c) for c in closes[-14:]]})

    # ── 6. SAZONALIDADE MENSAL ────────────────────────────────────────────────
    # Média de cada mês em até 5 anos, usando só meses completos. Antes havia um único ano de dados, e o
    # mês atual comparava o preço de hoje com o do mesmo mês do ano passado.
    mensal = cinco_anos["Close"].groupby(cinco_anos.index.tz_localize(None).to_period("M")).last().pct_change().dropna()[:-1] * 100
    por_mes = {m: mensal[mensal.index.month == m] for m in range(1, 13)}
    mret = {m: float(v.mean()) for m, v in por_mes.items() if len(v) >= 2}
    mnames = ["janeiro","fevereiro","março","abril","maio","junho","julho","agosto","setembro","outubro","novembro","dezembro"]
    cm = int(hist.index[-1].month)
    if cm in mret:
        mr, amostra = mret[cm], por_mes[cm]
        ssig = "bullish" if mr>2 else ("bearish" if mr<-2 else "neutral")
        altas = int((amostra > 0).sum())
        cards.append({"id":"seasonality","category":"predictive","title":"Histórico do Mês",
            "signal":ssig,"value":f"{mr:+.1f}%",
            "description":f"Nos últimos {len(amostra)} anos, {mnames[cm-1]} variou em média {mr:+.1f}% e fechou em alta {altas} {'vez' if altas == 1 else 'vezes'}. É pouca amostra: vale como curiosidade, não como previsão.",
        "horizon":"medium",
            "sparkline":[mret.get(i,0) for i in range(1,13)]})

    # ── 7. POTENCIAL DE ROMPIMENTO (52 semanas) ────────────────────────────────
    h52 = float(np.max(highs[-252:])) if len(highs)>=252 else float(np.max(highs))
    l52 = float(np.min(lows[-252:]))  if len(lows)>=252  else float(np.min(lows))
    rng = h52 - l52
    rpos = (price-l52)/rng if rng>0 else 0.5
    pfh  = (price/h52-1)*100
    pfl  = (price/l52-1)*100
    if rpos>0.85:   bsig = "bullish"
    elif rpos<0.15: bsig = "warning"
    else:           bsig = "neutral"
    lugar = "Perto da máxima" if rpos>0.85 else "Perto da mínima" if rpos<0.15 else "No meio da faixa"
    bdesc = f"Em 52 semanas, foi de R$ {l52:.2f} a R$ {h52:.2f}. O preço está {abs(pfh):.1f}% abaixo da máxima e {pfl:.1f}% acima da mínima."
    cards.append({"id":"breakout_potential","category":"predictive","title":"Posição em 52 Semanas",
        "signal":bsig,"value":lugar,"description":bdesc,
        "horizon":"medium","sparkline":[float(c) for c in closes[-14:]]})

    # ── 8. FLUXO SMART MONEY (OBV) ────────────────────────────────────────────
    obv = [0.0]
    for i in range(1,len(volumes)):
        obv.append(obv[-1]+volumes[i] if closes[i]>closes[i-1] else obv[-1]-volumes[i] if closes[i]<closes[i-1] else obv[-1])
    obv_arr = np.array(obv)
    obs20   = obv_arr[-20:]
    osl = np.polyfit(np.arange(20),obs20,1)[0]
    psl = np.polyfit(np.arange(20),closes[-20:],1)[0]
    pup,oup = psl>0, osl>0
    if abs(inclinacao) < 1: smsig,smval = "neutral","Sem direção"
    elif pup and oup:     smsig,smval = "bullish","Subindo juntos"
    elif not pup and not oup: smsig,smval = "bearish","Caindo juntos"
    elif pup and not oup: smsig,smval = "warning","Alta com pouco volume"
    else:                 smsig,smval = "neutral","Queda com pouco volume"
    smdesc = {"Sem direção": "O preço andou de lado nos últimos 20 pregões, então o volume não confirma nem desmente nada.",
              "Subindo juntos": "O preço e o volume acumulado (OBV) sobem juntos: há mais negócios nos dias de alta.",
              "Caindo juntos": "O preço e o volume acumulado (OBV) caem juntos: há mais negócios nos dias de queda.",
              "Alta com pouco volume": "O preço sobe, mas o volume acumulado (OBV) cai: a alta tem poucos negócios por trás.",
              "Queda com pouco volume": "O preço cai, mas o volume acumulado (OBV) sobe: há mais negócios nos dias de alta."}[smval]
    cards.append({"id":"smart_money_flow","category":"predictive","title":"Preço e Volume",
        "signal":smsig,"value":smval,"description":smdesc,
        "horizon":"medium","sparkline":[float(o) for o in obs20]})

    # ── 9. SCORE DE RISCO COMPOSTO ────────────────────────────────────────────
    rm = np.maximum.accumulate(closes[-60:])
    dds = (closes[-60:]-rm)/rm*100
    mdd = abs(float(np.min(dds)))
    rscore = min(100,v20/50*100)*0.5 + min(100,mdd/30*100)*0.5
    if rscore>60:   risksig,riskl = "warning","Alto"
    elif rscore<30: risksig,riskl = "neutral","Baixo"
    else:           risksig,riskl = "neutral","Moderado"
    cards.append({"id":"risk_score","category":"risk","title":"Nota de Risco",
        "signal":risksig,"value":f"{riskl} ({rscore:.0f}/100)",
        "description":f"Metade da nota vem da volatilidade ({v20:.1f}% ao ano) e metade da maior queda em 60 pregões ({mdd:.1f}%).",
        "horizon":"medium","sparkline":[float(d) for d in dds]})

    # ── 10. ANÁLISE DE ACELERAÇÃO DE PREÇO ───────────────────────────────────
    # Compara velocidade da mudança de preço: últimos 5 dias vs 10-20 dias atrás
    if len(closes) >= 25:
        vel_recente = (closes[-1]-closes[-6])/closes[-6]*100
        vel_anterior = (closes[-11]-closes[-21])/closes[-21]*100
        accel = vel_recente - vel_anterior
        if accel > 3:   asig = "bullish"
        elif accel < -3: asig = "bearish"
        else:           asig = "neutral"
        adesc = ("O preço ganhou velocidade para cima" if accel>3
                 else "O preço perdeu velocidade" if accel<-3
                 else "O ritmo do preço quase não mudou") + f": {vel_recente:+.1f}% nos últimos 5 pregões, contra {vel_anterior:+.1f}% nos 10 pregões de um mês atrás."
        cards.append({"id":"price_acceleration","category":"predictive","title":"Aceleração do Preço",
            "signal":asig,"value":f"{accel:+.1f} pontos",
            "description":adesc,"horizon":"short",
            "sparkline":[float(c) for c in closes[-20:]]})

    for c in cards:  # vírgula decimal nos textos
        c["value"], c["description"] = (re.sub(r"(\d)\.(\d)", r"\1,\2", c[k]) for k in ("value", "description"))
    return {"ticker":ticker,"price":round(float(price),2),
            "cards":cards,"generated_at":datetime.now(timezone.utc).isoformat()}

# ══════════════════════════════════════════════════════════════════════════════
# BACKTESTING
# ══════════════════════════════════════════════════════════════════════════════

def backtesting(ticker: str, period: str, strategy: str, params: dict) -> dict:
    """Simula a estratégia em preços já ajustados por dividendos (rentabilidade total)."""
    hist = historico(ticker, period)

    hist = hist.reset_index()
    candles = []
    for _, row in hist.iterrows():
        dt = row["Date"]
        date_str = dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt)[:10]
        candles.append({
            "date":   date_str,
            "open":   float(row["Open"]),
            "high":   float(row["High"]),
            "low":    float(row["Low"]),
            "close":  float(row["Close"]),
            "volume": int(row["Volume"]),
        })

    closes = [c["close"] for c in candles]
    n = len(candles)
    if n < 30:
        raise NaoEncontrado(f"{ticker} tem poucos pregões para simular (mínimo de 30).")

    # ── Helpers ────────────────────────────────────────────────────────────────
    def compute_sma(data, period):
        result = [None] * len(data)
        for i in range(period - 1, len(data)):
            result[i] = sum(data[i - period + 1:i + 1]) / period
        return result

    def compute_rsi_series(data, period):
        result = [None] * len(data)
        if len(data) <= period:
            return result
        gains, losses = [], []
        for i in range(1, period + 1):
            diff = data[i] - data[i - 1]
            gains.append(max(diff, 0))
            losses.append(max(-diff, 0))
        avg_gain = sum(gains) / period
        avg_loss = sum(losses) / period
        for i in range(period, len(data)):
            diff = data[i] - data[i - 1]
            avg_gain = (avg_gain * (period - 1) + max(diff, 0)) / period
            avg_loss = (avg_loss * (period - 1) + max(-diff, 0)) / period
            rs = avg_gain / avg_loss if avg_loss != 0 else 100
            result[i] = 100 - (100 / (1 + rs))
        return result

    def compute_bb(data, period, std_mult):
        upper = [None] * len(data)
        lower = [None] * len(data)
        mid   = [None] * len(data)
        for i in range(period - 1, len(data)):
            w = data[i - period + 1:i + 1]
            m = sum(w) / period
            s = math.sqrt(sum((x - m) ** 2 for x in w) / period)
            upper[i] = m + std_mult * s
            lower[i] = m - std_mult * s
            mid[i]   = m
        return upper, lower, mid

    # ── Gerar sinais por estratégia ────────────────────────────────────────────
    signals    = [0] * n    # 1=compra, -1=venda, 0=nenhum
    indicators = {}         # dados extras para o gráfico

    if strategy == "buy_hold":
        signals[0]  = 1
        signals[-1] = -1

    elif strategy == "ma_crossover":
        fast_p = params["fast_ma"]
        slow_p = params["slow_ma"]
        sma_f  = compute_sma(closes, fast_p)
        sma_s  = compute_sma(closes, slow_p)
        indicators["fast_ma"] = [round(v, 2) if v else None for v in sma_f]
        indicators["slow_ma"] = [round(v, 2) if v else None for v in sma_s]
        in_pos = False
        for i in range(1, n):
            if sma_f[i] is None or sma_s[i] is None or sma_f[i-1] is None or sma_s[i-1] is None:
                continue
            cross_up   = sma_f[i] > sma_s[i] and sma_f[i-1] <= sma_s[i-1]
            cross_down = sma_f[i] < sma_s[i] and sma_f[i-1] >= sma_s[i-1]
            if not in_pos and cross_up:
                signals[i] = 1; in_pos = True
            elif in_pos and cross_down:
                signals[i] = -1; in_pos = False
        if in_pos: signals[-1] = -1

    elif strategy == "rsi":
        rsi_p    = params["rsi_period"]
        oversold = params["rsi_oversold"]
        overbought = params["rsi_overbought"]
        rsi_vals = compute_rsi_series(closes, rsi_p)
        indicators["rsi"] = [round(v, 2) if v else None for v in rsi_vals]
        in_pos = False
        for i in range(1, n):
            if rsi_vals[i] is None or rsi_vals[i-1] is None:
                continue
            if not in_pos and rsi_vals[i] <= oversold and rsi_vals[i-1] > oversold:
                signals[i] = 1; in_pos = True
            elif in_pos and rsi_vals[i] >= overbought and rsi_vals[i-1] < overbought:
                signals[i] = -1; in_pos = False
        if in_pos: signals[-1] = -1

    elif strategy == "bollinger":
        bb_p    = params["bb_period"]
        bb_std_val = params["bb_std"]
        bb_u, bb_l, bb_m = compute_bb(closes, bb_p, bb_std_val)
        indicators["bb_upper"] = [round(v, 2) if v else None for v in bb_u]
        indicators["bb_lower"] = [round(v, 2) if v else None for v in bb_l]
        indicators["bb_mid"]   = [round(v, 2) if v else None for v in bb_m]
        in_pos = False
        for i in range(bb_p, n):
            if bb_l[i] is None or bb_u[i] is None:
                continue
            if not in_pos and closes[i] < bb_l[i] and closes[i-1] >= (bb_l[i-1] or 0):
                signals[i] = 1; in_pos = True
            elif in_pos and closes[i] > bb_u[i] and closes[i-1] <= (bb_u[i-1] or 9999999):
                signals[i] = -1; in_pos = False
        if in_pos: signals[-1] = -1

    # ── Simular portfólio ──────────────────────────────────────────────────────
    initial_capital = params["initial_capital"]
    commission      = params["commission"]
    cash     = initial_capital
    shares   = 0.0
    in_pos   = False
    buy_price = 0.0
    trades   = []
    equity_curve = []
    bh_shares    = initial_capital / closes[0]  # Buy & Hold desde o dia 1

    for i, c in enumerate(candles):
        price = c["close"]
        sig   = signals[i]

        if sig == 1 and not in_pos:
            # COMPRA
            investable = cash * (1 - commission)
            shares     = investable / price
            cash       = 0.0
            in_pos     = True
            buy_price  = price
            trades.append({
                "index":      i,
                "date":       c["date"],
                "type":       "compra",
                "price":      round(price, 2),
                "shares":     round(shares, 4),
                "value":      round(shares * price, 2),
                "return_pct": None,
                "profit_loss": None,
            })

        elif sig == -1 and in_pos:
            # VENDA
            saved_shares = shares
            gross        = saved_shares * price
            net          = gross * (1 - commission)
            ret_pct      = (price / buy_price - 1) * 100
            cost_basis   = saved_shares * buy_price / (1 - commission)  # o que saiu do caixa na compra
            pl            = net - cost_basis
            cash          = net
            shares        = 0.0
            in_pos        = False
            trades.append({
                "index":       i,
                "date":        c["date"],
                "type":        "venda",
                "price":       round(price, 2),
                "shares":      round(saved_shares, 4),
                "value":       round(net, 2),
                "return_pct":  round(ret_pct, 2),
                "profit_loss": round(pl, 2),
            })

        # Equity atual
        curr_eq = cash + shares * price
        bh_eq   = bh_shares * price

        row_data = {
            "date":       c["date"],
            "close":      round(price, 2),
            "equity":     round(curr_eq, 2),
            "bh_equity":  round(bh_eq, 2),
            "signal":     sig,
        }
        # Adiciona indicadores ao ponto
        for k, arr in indicators.items():
            if arr[i] is not None:
                row_data[k] = arr[i]
        equity_curve.append(row_data)

    # ── Métricas ───────────────────────────────────────────────────────────────
    final_eq   = equity_curve[-1]["equity"]
    bh_final   = equity_curve[-1]["bh_equity"]
    total_ret  = (final_eq  / initial_capital - 1) * 100
    bh_ret     = (bh_final  / initial_capital - 1) * 100

    # Retorno anualizado
    years       = n / 252.0
    ann_ret     = ((final_eq / initial_capital) ** (1 / max(years, 0.01)) - 1) * 100

    # Max drawdown
    def maior_queda(campo):
        pico, queda = initial_capital, 0.0
        for e in equity_curve:
            pico = max(pico, e[campo])
            queda = max(queda, (pico - e[campo]) / pico * 100)
        return queda

    # Win rate
    sells      = [t for t in trades if t["type"] == "venda"]
    wins       = [t for t in sells if t["profit_loss"] > 0]  # já descontada a corretagem
    win_rate   = (len(wins) / len(sells) * 100) if sells else 0

    # Sharpe ratio simplificado
    daily_rets = []
    for i in range(1, len(equity_curve)):
        prev = equity_curve[i-1]["equity"]
        curr = equity_curve[i]["equity"]
        if prev > 0: daily_rets.append((curr - prev) / prev)
    if daily_rets:
        mu  = sum(daily_rets) / len(daily_rets)
        sig2 = math.sqrt(sum((r - mu)**2 for r in daily_rets) / len(daily_rets))
        sharpe = (mu / sig2 * math.sqrt(252)) if sig2 > 0 else 0.0
    else:
        sharpe = 0.0

    # Profit factor
    gross_profit = sum(t["profit_loss"] for t in sells if (t["profit_loss"] or 0) > 0)
    gross_loss   = abs(sum(t["profit_loss"] for t in sells if (t["profit_loss"] or 0) < 0))
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else float("inf")

    return {
        "ticker":       ticker,
        "strategy":     strategy,
        "period":       period,
        "params":       params,
        "equity_curve": equity_curve,
        "trades":       trades,
        "metrics": {
            "initial_capital":   round(initial_capital, 2),
            "final_equity":      round(final_eq, 2),
            "total_return":      round(total_ret, 2),
            "annualized_return": round(ann_ret, 2),
            "bh_return":         round(bh_ret, 2),
            "bh_final":          round(bh_final, 2),
            "max_drawdown":      round(maior_queda("equity"), 2),
            "bh_max_drawdown":   round(maior_queda("bh_equity"), 2),
            "win_rate":          round(win_rate, 2),
            "num_trades":        len(sells),
            "sharpe_ratio":      round(sharpe, 3),
            "profit_factor":     round(min(profit_factor, 999), 2),
            "total_days":        n,
        },
    }


# ══════════════════════════════════════════════════════════════════════════════
# INDICADORES DE UMA AÇÃO
# ══════════════════════════════════════════════════════════════════════════════

def _dinheiro(v: Optional[float]) -> str:
    if v is None:
        return "—"
    for limite, sufixo in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(v) >= limite:
            return f"R$ {v / limite:.2f}{sufixo}".replace(".", ",")
    return "R$ " + f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _com_sufixo(v: Optional[float], sufixo: str = "", fator: float = 1) -> str:
    return "—" if v is None else f"{v * fator:.2f}{sufixo}".replace(".", ",")


def _yield_12m(ticker: str) -> Optional[float]:
    """Dividend yield em %, somando o que foi pago em 12 meses."""
    try:
        return dividendos(ticker)["yield_12m"]
    except Exception:
        return None


def indicadores(ticker: str) -> dict:
    info = informacoes(ticker)
    n = {k: numero(info.get(k)) for k in (
        "currentPrice", "regularMarketPrice", "previousClose", "trailingPE", "priceToBook", "enterpriseToEbitda",
        "returnOnEquity", "returnOnAssets", "profitMargins", "grossMargins", "marketCap", "ebitda", "totalRevenue",
        "netIncomeToCommon", "totalDebt", "totalCash", "beta")}
    cotacao = cotacoes([ticker]).get(ticker, {})
    preco = cotacao.get("preco") or n["currentPrice"] or n["regularMarketPrice"]
    variacao = cotacao.get("variacao")
    if variacao is None and preco and n["previousClose"]:
        variacao = (preco / n["previousClose"] - 1) * 100
    return {
        "indicadores": {
            "nome":              info.get("longName") or info.get("shortName") or ticker,
            "preco_atual":       _dinheiro(preco),
            "variacao_dia":      "—" if variacao is None else f"{variacao:+.2f}%".replace(".", ","),
            "variacao_positiva": None if variacao is None else variacao >= 0,
            "pl":                _com_sufixo(n["trailingPE"], "x"),
            "pvp":               _com_sufixo(n["priceToBook"], "x"),
            "ev_ebitda":         _com_sufixo(n["enterpriseToEbitda"], "x"),
            "roe":               _com_sufixo(n["returnOnEquity"], "%", 100),
            "roa":               _com_sufixo(n["returnOnAssets"], "%", 100),
            "dividend_yield":    _com_sufixo(_yield_12m(ticker), "%"),
            "margem_liquida":    _com_sufixo(n["profitMargins"], "%", 100),
            "margem_bruta":      _com_sufixo(n["grossMargins"], "%", 100),
            "market_cap":        _dinheiro(n["marketCap"]),
            "ebitda":            _dinheiro(n["ebitda"]),
            "receita":           _dinheiro(n["totalRevenue"]),
            "lucro_liquido":     _dinheiro(n["netIncomeToCommon"]),
            "divida_bruta":      _dinheiro(n["totalDebt"]),
            "caixa":             _dinheiro(n["totalCash"]),
            "beta":              _com_sufixo(n["beta"]),
            "setor":             SETORES.get(info.get("sector"), info.get("sector")) or "—",
            "industria":         info.get("industry") or "—",
        },
        "fatos_relevantes": noticias(ticker, 3),
    }


# ══════════════════════════════════════════════════════════════════════════════
# FÓRMULA MÁGICA
# ══════════════════════════════════════════════════════════════════════════════

def formula_magica(tickers_str: str) -> List[dict]:
    """
    Versão simplificada do ranking de Joel Greenblatt: soma a posição em P/L (barata) com a posição em
    ROE (rentável). Empresa com prejuízo ou sem dado fica no fim da lista.
    """
    tickers = normalizar_lista(tickers_str, 5, 10)
    dados = []
    for t, info in informacoes_de_varios(tickers).items():
        info = info or {}
        dados.append({"ticker": t, "pl": numero(info.get("trailingPE")), "roe": numero(info.get("returnOnEquity"))})
    if all(d["pl"] is None and d["roe"] is None for d in dados):
        raise NaoEncontrado("Não encontramos dados dessas empresas. Confira os códigos.")

    dados.sort(key=lambda d: d["pl"] if d["pl"] and d["pl"] > 0 else math.inf)
    for i, d in enumerate(dados):
        d["nota_pl"] = i + 1
    dados.sort(key=lambda d: d["roe"] if d["roe"] is not None else -math.inf, reverse=True)
    for i, d in enumerate(dados):
        d["nota_roe"] = i + 1
    dados.sort(key=lambda d: d["nota_pl"] + d["nota_roe"])
    return [{
        "Nome da Ação": d["ticker"],
        "P/L": "N/A" if d["pl"] is None else f"{d['pl']:.2f}",
        "Nota P/L": d["nota_pl"],
        "ROE (%)": "N/A" if d["roe"] is None else f"{d['roe'] * 100:.2f}%",
        "Nota ROE": d["nota_roe"],
        "Pontuação Final": d["nota_pl"] + d["nota_roe"],
    } for d in dados]


# ══════════════════════════════════════════════════════════════════════════════
# COMPARAÇÃO DE DUAS AÇÕES
# ══════════════════════════════════════════════════════════════════════════════

def metricas(ticker: str, info: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """
    Indicadores em número. Dado ausente é None, nunca zero: um P/L "0" aparecia como a melhor empresa.
    Porcentagens em fração (0.15 = 15%).
    """
    v = lambda k: numero(info.get(k))  # noqa: E731
    # Em bancos e seguradoras, dívida é matéria-prima e não há EBITDA: esses indicadores não se aplicam.
    financeira = info.get("sector") == "Financial Services"
    divida, caixa, ebitda = v("totalDebt"), v("totalCash"), v("ebitda")
    liquida = divida - caixa if divida is not None and caixa is not None and not financeira else None
    patrimonio_pct, dy = v("debtToEquity"), _yield_12m(ticker)
    return {
        "P/L": v("trailingPE"),
        "P/VP": v("priceToBook"),
        "ROE": v("returnOnEquity"),
        "ROA": v("returnOnAssets"),
        "Margem Líquida": v("profitMargins"),
        "Margem Bruta": v("grossMargins") or None,
        "Margem EBITDA": v("ebitdaMargins") or None,
        "Div/Patrimônio": patrimonio_pct / 100 if patrimonio_pct is not None and not financeira else None,
        "DL/EBITDA": liquida / ebitda if liquida is not None and ebitda and ebitda > 0 else None,
        "Dividend Yield": dy / 100 if dy is not None else None,
        "Cresc. Receita": v("revenueGrowth"),
        "Cresc. Lucro": v("earningsGrowth"),
        "Lucro Bruto": v("grossProfits"),
        "Lucro Líquido": v("netIncomeToCommon"),
        "Receita Líquida": v("totalRevenue"),
        "Patrimônio Líquido": v("patrimonioLiquido"),
        "Dívida Líquida": liquida,
    }


def comparar(tickers_str: str) -> dict:
    tickers = normalizar_lista(tickers_str, 2, 2)
    infos = informacoes_de_varios(tickers)
    for t, info in infos.items():
        if not info:
            raise NaoEncontrado(f"Não encontramos {t}. Confira o código.")
    return {
        "tickers": tickers,
        "nomes": {t: infos[t].get("longName") or infos[t].get("shortName") or t for t in tickers},
        "metrics": {t: {k: None if v is None else round(v, 4) for k, v in metricas(t, infos[t]).items()} for t in tickers},
    }


# ══════════════════════════════════════════════════════════════════════════════
# RENDA FIXA (só para o chat: no site, a conta é feita na tela)
# ══════════════════════════════════════════════════════════════════════════════

def _imposto_regressivo(dias: int) -> float:
    return 22.5 if dias <= 180 else 20 if dias <= 360 else 17.5 if dias <= 720 else 15


def _fator_do_indice(taxa_anual: float, percentual: float = 100) -> float:
    """Quanto rende um mês (21 dias úteis) a um percentual do CDI ou da Selic."""
    return (1 + ((1 + taxa_anual / 100) ** (1 / 252) - 1) * percentual / 100) ** 21


def renda_fixa(valor: float, meses: int, aporte: float = 0, cdb_pct: float = 100, lci_pct: float = 90, ir_lci: float = 0,
               prefixado: float = 0, ipca_mais: float = 0) -> Dict[str, Any]:
    """
    Quanto rende cada aplicação, já sem imposto e taxas, da que mais rende para a que menos rende.
    É a conta do simulador do site (compararRendaFixa, em src/lib/calculos.js): mudou uma, mude a outra. Os
    testes dos dois lados conferem os mesmos números.
    """
    if not (0 <= valor <= 1e9 and 0 <= aporte <= 1e7 and valor + aporte > 0 and 1 <= meses <= 480):
        raise ErroUsuario("Informe um valor maior que zero e um prazo de 1 a 480 meses.")
    if not all(0 < p <= 300 for p in (cdb_pct, lci_pct)) or not all(0 <= t <= 50 for t in (prefixado, ipca_mais)):
        raise ErroUsuario("Taxa fora do normal. O CDB e a LCI são em % do CDI (ex.: 100); os outros, em % ao ano.")
    t = taxas()
    cdi, selic, ipca, poupanca = (t[k]["valor"] for k in ("cdi", "selic", "ipca_12m", "poupanca_mes"))
    pct = lambda v: f"{v:g}".replace(".", ",")
    opcoes = [  # nome, rendimento de um mês, imposto conforme os dias, paga custódia?
        (f"CDB de {pct(cdb_pct)}% do CDI", _fator_do_indice(cdi, cdb_pct), _imposto_regressivo, False),
        (f"LCI ou LCA de {pct(lci_pct)}% do CDI", _fator_do_indice(cdi, lci_pct), lambda dias: ir_lci, False),
        ("Tesouro Selic", _fator_do_indice(selic), _imposto_regressivo, True),
        ("Poupança", 1 + poupanca / 100, lambda dias: 0, False),
    ]
    if prefixado:
        opcoes.append((f"Prefixado de {pct(prefixado)}% ao ano", (1 + prefixado / 100) ** (1 / 12), _imposto_regressivo, False))
    if ipca_mais:
        opcoes.append((f"IPCA + {pct(ipca_mais)}% ao ano", ((1 + ipca / 100) * (1 + ipca_mais / 100)) ** (1 / 12), _imposto_regressivo, False))

    # Cada aporte entra no fim do mês e tem prazo e imposto próprios, como na corretora.
    lotes = [(valor, meses)] + ([(aporte, meses - i - 1) for i in range(meses)] if aporte else [])

    def aplicar(fator, imposto):
        bruto = ir = 0.0
        for quantia, prazo in lotes:
            final = quantia * fator ** prazo
            bruto += final
            ir += (final - quantia) * imposto(math.floor(prazo * 365 / 12 + 0.5)) / 100
        return bruto, ir

    investido, linhas = valor + aporte * meses, []
    for nome, fator, imposto, custodia in opcoes:
        (bruto, ir), custos = aplicar(fator, imposto), 0.0
        if custodia:  # a B3 cobra 0,20% ao ano só sobre o que passa de R$ 10 mil
            saldo = valor
            for _ in range(meses):
                saldo *= fator
                custos += max(0.0, saldo - 10_000) * 0.002 / 12
                saldo += aporte
        liquido = bruto - ir - custos
        linhas.append((liquido, {
            "nome": nome, "ganho_liquido": round(liquido - investido, 2), "valor_final_liquido": round(liquido, 2),
            "imposto": round(ir, 2), "taxas": round(custos, 2),
            "em_dinheiro_de_hoje": round(liquido / (1 + ipca / 100) ** (meses / 12), 2),
        }))
    bruto, ir = aplicar(*opcoes[1][1:3])
    baixo, alto = 0.0, lci_pct * 2
    for _ in range(50):
        meio = (baixo + alto) / 2
        bruto_cdb, ir_cdb = aplicar(_fator_do_indice(cdi, meio), _imposto_regressivo)
        baixo, alto = (meio, alto) if bruto_cdb - ir_cdb < bruto - ir else (baixo, meio)
    return {
        "investido": round(investido, 2), "meses": meses,
        "da_que_mais_rende_para_a_que_menos_rende": [linha for _, linha in sorted(linhas, key=lambda l: -l[0])],
        "para_empatar_com_essa_lci_o_cdb_precisa_pagar_em_pct_do_cdi": round(baixo, 1),
        "taxas_usadas": {"cdi": cdi, "selic": selic, "ipca_12m": ipca, "observacao": "supõe as taxas de hoje até o fim do prazo"},
    }
