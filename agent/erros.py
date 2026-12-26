"""
erros.py
Erros que podem ser mostrados ao usuário. Todo o resto vira uma mensagem genérica (o detalhe técnico
fica só no log), para não vazar caminhos, consultas SQL ou pedaços de chaves.
"""


class ErroUsuario(Exception):
    """Erro com mensagem em português pronta para a tela."""

    status = 400
    codigo = "erro"

    def __init__(self, mensagem: str, status: int | None = None, codigo: str | None = None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        if status is not None:
            self.status = status
        if codigo is not None:
            self.codigo = codigo


class NaoEncontrado(ErroUsuario):
    status = 404
    codigo = "nao_encontrado"


class AssinaturaNecessaria(ErroUsuario):
    """O recurso usa IA e a conta não tem assinatura ativa."""

    status = 402
    codigo = "assinatura_necessaria"

    def __init__(self, mensagem: str = "Este recurso usa IA e é exclusivo para assinantes Pro e Elite."):
        super().__init__(mensagem)


class CotaEsgotada(ErroUsuario):
    status = 429
    codigo = "cota_esgotada"


class IAIndisponivel(ErroUsuario):
    status = 503
    codigo = "ia_indisponivel"

    def __init__(self, mensagem: str = "A IA está indisponível no momento. Tente de novo em alguns minutos."):
        super().__init__(mensagem)
