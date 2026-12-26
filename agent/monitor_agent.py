"""
monitor_agent.py
Monitor de alertas — executado pelo scheduler a cada 15 minutos no horário do pregão.
Fluxo: lê os alertas → busca as cotações → avalia as regras → escreve a mensagem → envia (SSE).
"""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Dict, List, Optional

import market_data
import notifications_db
from cognitive_filter import humanize_alert, mensagem_pronta
from notification_state import dispatch_notification

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="alertas")
_em_andamento = asyncio.Lock()
_INTERVALO_MIN = 12 * 60  # um aviso por pregão para cada alerta

CONDICOES = ("price_drop", "price_rise", "volume_spike", "rsi_oversold", "rsi_overbought")


def _rsi(fechamentos: List[float], periodo: int = 14) -> Optional[float]:
    """RSI de Wilder, igual ao da tela de Análise Técnica."""
    if len(fechamentos) <= periodo:
        return None
    variacoes = [b - a for a, b in zip(fechamentos, fechamentos[1:])]
    ganho = sum(max(v, 0) for v in variacoes[:periodo]) / periodo
    perda = sum(max(-v, 0) for v in variacoes[:periodo]) / periodo
    for v in variacoes[periodo:]:
        ganho = (ganho * (periodo - 1) + max(v, 0)) / periodo
        perda = (perda * (periodo - 1) + max(-v, 0)) / periodo
    return 100.0 if perda == 0 else 100 - 100 / (1 + ganho / perda)


def _montar_cotacoes(alertas: List[Dict]) -> Dict[str, Dict]:
    """Cotação de cada ativo. O histórico só é buscado para quem tem alerta de RSI ou de volume."""
    hoje = market_data.cotacoes(sorted({a["ticker"] for a in alertas}))
    com_historico = {a["ticker"] for a in alertas if a["condition"] in ("volume_spike", "rsi_oversold", "rsi_overbought")}
    prontas = {}
    for ticker, c in hoje.items():
        cotacao = {"price": c["preco"], "change_pct": c["variacao"], "volume": c["volume"], "avg_volume": 0,
                   "rsi": None, "data": c["data"]}
        if ticker in com_historico:
            try:
                h = market_data.historico(ticker, "2y")
                fechamentos = [float(x) for x in h["Close"]]
                if h.index[-1].strftime("%Y-%m-%d") == c["data"]:
                    fechamentos[-1] = c["preco"]
                else:
                    fechamentos.append(c["preco"])
                cotacao["rsi"] = _rsi(fechamentos)
                cotacao["avg_volume"] = float(h["Volume"].iloc[-21:-1].mean())
            except Exception as e:
                logger.warning("[Monitor] Histórico de %s indisponível: %s", ticker, type(e).__name__)
        prontas[ticker] = cotacao
    return prontas


def _disparou(regra: Dict, c: Dict) -> bool:
    limite, condicao = float(regra["threshold"]), regra["condition"]
    if condicao == "price_drop":
        return c["change_pct"] is not None and c["change_pct"] <= -limite
    if condicao == "price_rise":
        return c["change_pct"] is not None and c["change_pct"] >= limite
    if condicao == "volume_spike":
        return c["avg_volume"] > 0 and c["volume"] / c["avg_volume"] >= limite
    if condicao == "rsi_oversold":
        return c["rsi"] is not None and c["rsi"] <= limite
    if condicao == "rsi_overbought":
        return c["rsi"] is not None and c["rsi"] >= limite
    return False


def _preparar(client_id: Optional[str]) -> List[Dict]:
    """Parte bloqueante: devolve as notificações já gravadas, prontas para enviar."""
    alertas = notifications_db.get_all_active_alerts(client_id)
    if not alertas:
        return []
    cotacoes = _montar_cotacoes(alertas)
    if not client_id:
        # Na verificação automática só vale o pregão de hoje: na abertura (ou num feriado) a fonte ainda
        # mostra o pregão anterior, e a pessoa receberia de novo o alerta de ontem.
        hoje = datetime.now(market_data.FUSO_B3).strftime("%Y-%m-%d")
        cotacoes = {t: c for t, c in cotacoes.items() if c["data"] == hoje}
    notificacoes = []
    for regra in alertas:
        c = cotacoes.get(regra["ticker"])
        # A reserva vem ANTES do envio: se algo falhar no meio, o cliente não recebe o aviso repetido.
        if not c or not _disparou(regra, c) or not notifications_db.reservar_aviso(regra["id"], _INTERVALO_MIN):
            continue
        try:
            aviso = humanize_alert(regra, c)
        except Exception:
            aviso = mensagem_pronta(regra, c)
        aviso.update(client_id=regra["client_id"], alert_id=regra["id"], timestamp=datetime.now(timezone.utc).isoformat())
        notifications_db.save_notification(aviso)
        notificacoes.append(aviso)
    return notificacoes


async def check_all_alerts(client_id: Optional[str] = None) -> int:
    """Verifica todos os alertas ativos ou só os de um cliente. Retorna quantos avisos foram enviados."""
    async with _em_andamento:
        try:
            avisos = await asyncio.get_running_loop().run_in_executor(_executor, _preparar, client_id)
        except Exception as e:
            logger.error("[Monitor] Verificação interrompida: %s: %s", type(e).__name__, str(e)[:200])
            return 0
    for aviso in avisos:
        await dispatch_notification(aviso["client_id"], aviso)
    if avisos or not client_id:
        logger.info("[Monitor] Verificação concluída: %d aviso(s) enviado(s).", len(avisos))
    return len(avisos)
