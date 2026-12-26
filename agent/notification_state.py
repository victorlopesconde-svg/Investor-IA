"""
notification_state.py
Canais de notificação em tempo real (SSE), compartilhados entre api.py e monitor_agent.py.

Cada aba aberta tem a sua própria fila. Com uma fila por cliente, duas abas disputavam o mesmo aviso e só
uma delas o mostrava.
"""
import asyncio
from typing import Dict, Set

MAX_ABAS = 5  # por cliente; acima disso a mais antiga é encerrada

_filas: Dict[str, Set[asyncio.Queue]] = {}
_ordem: Dict[str, list] = {}


def abrir_canal(client_id: str) -> asyncio.Queue:
    fila: asyncio.Queue = asyncio.Queue(maxsize=50)
    _filas.setdefault(client_id, set()).add(fila)
    ordem = _ordem.setdefault(client_id, [])
    ordem.append(fila)
    if len(ordem) > MAX_ABAS:
        antiga = ordem.pop(0)
        _filas[client_id].discard(antiga)
        _colocar(antiga, None)  # None encerra a conexão
    return fila


def fechar_canal(client_id: str, fila: asyncio.Queue) -> None:
    _filas.get(client_id, set()).discard(fila)
    if fila in _ordem.get(client_id, []):
        _ordem[client_id].remove(fila)
    if not _filas.get(client_id):
        _filas.pop(client_id, None)
        _ordem.pop(client_id, None)


def _colocar(fila: asyncio.Queue, item) -> None:
    try:
        fila.put_nowait(item)
    except asyncio.QueueFull:
        fila.get_nowait()  # descarta a mais antiga
        fila.put_nowait(item)


async def dispatch_notification(client_id: str, notification: dict) -> None:
    """Entrega a notificação a todas as abas abertas do cliente. Chamado pelo monitor."""
    for fila in list(_filas.get(client_id, ())):
        _colocar(fila, notification)
