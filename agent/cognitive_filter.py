"""
cognitive_filter.py
Texto das notificações de alerta.

Os alertas são gratuitos e usam mensagens prontas. Para assinantes, a IA reescreve a mensagem com o
contexto do movimento; se ela falhar, vale a mensagem pronta.
"""
import logging
from typing import Dict

import ai_client
from erros import ErroUsuario
from relatorios_ia import frase_ok, numeros

logger = logging.getLogger(__name__)

_CONDITION_LABELS = {
    "price_drop":      "queda de preço no dia",
    "price_rise":      "alta de preço no dia",
    "volume_spike":    "volume acima da média",
    "rsi_oversold":    "RSI em zona de sobrevenda",
    "rsi_overbought":  "RSI em zona de sobrecompra",
}

_MENSAGENS = {
    "price_drop":     ("{ticker} caiu {variacao}% hoje", "Preço em R$ {preco}. Seu limite era {limite}% de queda."),
    "price_rise":     ("{ticker} subiu {variacao}% hoje", "Preço em R$ {preco}. Seu limite era {limite}% de alta."),
    "volume_spike":   ("Volume incomum em {ticker}", "O volume de hoje está em {volume}x a média. Seu limite era {limite}x."),
    "rsi_oversold":   ("{ticker} em zona de sobrevenda", "O RSI está em {rsi}, abaixo do seu limite de {limite}."),
    "rsi_overbought": ("{ticker} em zona de sobrecompra", "O RSI está em {rsi}, acima do seu limite de {limite}."),
}


def _br(valor, casas: int = 2) -> str:
    return "—" if valor is None else f"{abs(valor):.{casas}f}".replace(".", ",")


def mensagem_pronta(rule: Dict, quote: Dict) -> Dict:
    titulo, corpo = _MENSAGENS.get(rule["condition"], ("Alerta: {ticker}", "Sua regra foi ativada."))
    volume = quote["volume"] / quote["avg_volume"] if quote.get("avg_volume") else None
    campos = {
        "ticker": rule["ticker"], "variacao": _br(quote.get("change_pct"), 1), "preco": _br(quote.get("price")),
        "limite": f"{rule['threshold']:g}".replace(".", ","), "volume": _br(volume, 1), "rsi": _br(quote.get("rsi"), 0),
    }
    return {
        "title":     titulo.format(**campos),
        "body":      corpo.format(**campos),
        "severity":  "warning",
        "ticker":    rule["ticker"],
        "condition": rule["condition"],
        "value":     round(quote.get("change_pct") or 0, 2),
        "price":     round(quote.get("price") or 0, 2),
    }


_SISTEMA = """Você escreve notificações do InvestorIA, um aplicativo de educação para investidores da B3.
Reescreva o alerta recebido em português do Brasil, com calma e sem alarme.
- "title": até 55 caracteres, com um emoji.
- "body": até 140 caracteres, com o número que disparou o alerta e um ponto a verificar.
- "severity": "info", "warning" ou "danger", conforme a intensidade.
Nunca diga para comprar, vender ou manter, nem preveja o preço. Use só os números recebidos.
Responda apenas com JSON: {"title": "...", "body": "...", "severity": "..."}"""


def humanize_alert(rule: Dict, quote: Dict) -> Dict:
    """
    Mensagem final do alerta. Bloqueante: chamar fora do event loop.
    ai_client recusa quem não assina ou está sem cota, e aí fica a mensagem pronta.
    """
    pronta = mensagem_pronta(rule, quote)
    pedido = (f"Condição: {_CONDITION_LABELS.get(rule['condition'], rule['condition'])}\n"
              f"Alerta: {pronta['title']}. {pronta['body']}")

    def validar(d: Dict) -> Dict:
        titulo, corpo = str(d["title"]).strip(), str(d["body"]).strip()
        if not titulo or not corpo:
            raise ValueError("título ou texto vazio")
        if not frase_ok(f"{titulo}. {corpo}", numeros(pedido)):
            raise ValueError("traz número que não está no alerta ou diz para comprar, vender ou manter")
        gravidade = d.get("severity") if d.get("severity") in ("info", "warning", "danger") else "info"
        return {"title": titulo[:80], "body": corpo[:200], "severity": gravidade}

    try:
        return {**pronta, **ai_client.gerar_json(rule["client_id"], _SISTEMA, pedido, validar, max_tokens=200)}
    except ErroUsuario:
        return pronta
    except Exception as e:
        logger.warning("[Alertas] Texto da IA falhou (%s): usando a mensagem pronta.", type(e).__name__)
        return pronta
