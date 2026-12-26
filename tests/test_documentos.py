"""Leitura dos arquivos enviados: todos os formatos aceitos e os arquivos feitos para derrubar o servidor."""
import io
import subprocess
import sys
import zipfile

import pytest

import doc_extract
from erros import ErroUsuario


def _salvar(objeto) -> bytes:
    saida = io.BytesIO()
    objeto.save(saida)
    return saida.getvalue()


def _xlsx() -> bytes:
    import openpyxl
    pasta = openpyxl.Workbook()
    pasta.active.append(["Receita líquida", 1234.5])
    return _salvar(pasta)


def _docx() -> bytes:
    import docx
    documento = docx.Document()
    documento.add_paragraph("Relatório da administração")
    documento.add_table(1, 2).rows[0].cells[1].text = "Receita líquida"
    return _salvar(documento)


def _pptx() -> bytes:
    from pptx import Presentation
    apresentacao = Presentation()
    apresentacao.slides.add_slide(apresentacao.slide_layouts[1]).shapes.title.text = "Receita líquida"
    return _salvar(apresentacao)


def _pdf(texto: bytes = b"(Receita liquida) Tj") -> bytes:
    conteudo = b"BT /F1 12 Tf 40 700 Td " + texto + b" ET"
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(conteudo), conteudo),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf, posicoes = b"%PDF-1.4\n", []
    for n, objeto in enumerate(objetos, 1):
        posicoes.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (n, objeto)
    tabela = b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % p for p in posicoes)
    return pdf + tabela + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % len(pdf)


@pytest.mark.parametrize("nome,gerar,trecho", [
    ("balanco.xlsx", _xlsx, "Receita líquida | 1234.5"),
    ("relatorio.docx", _docx, "Receita líquida"),
    ("aula.pptx", _pptx, "Receita líquida"),
    ("release.pdf", _pdf, "Receita liquida"),
    ("excel.csv", lambda: "ação;preço".encode("cp1252"), "ação;preço"),
])
def test_le_os_formatos_aceitos(nome, gerar, trecho):
    assert trecho in doc_extract.extrair(gerar(), nome)["texto"]


def _bomba() -> bytes:
    """20 mil vezes menor do que o que ocupa depois de aberto."""
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for i in range(3):
            z.writestr(f"word/{i}.xml", b"0" * (30 * 1024 * 1024))
    return saida.getvalue()


@pytest.mark.parametrize("nome,conteudo,motivo", [
    ("virus.exe", b"MZ", "Formato não aceito"),
    ("vazio.pdf", b"", "vazio"),
    ("falso.pdf", b"MZ isto nao e um PDF", "não é um PDF válido"),
    ("falso.xlsx", b"PK texto qualquer", "não corresponde ao formato"),
    ("binario.txt", b"\x00\x01\x02", "não é um texto legível"),
    ("escaneado.pdf", _pdf(b""), "não tem texto selecionável"),
    ("bomba.docx", _bomba(), "grande demais depois de descompactado"),
])
def test_recusa_com_o_motivo(nome, conteudo, motivo):
    with pytest.raises(ErroUsuario, match=motivo):
        doc_extract.extrair(conteudo, nome)


def test_o_leitor_nao_carrega_o_numpy():
    """No Linux, o numpy reserva memória por núcleo e estouraria o limite do leitor num servidor grande."""
    r = subprocess.run([sys.executable, "-I", "-X", "importtime", doc_extract.__file__, "xlsx"], input=_xlsx(), capture_output=True)
    assert b"openpyxl" in r.stderr and b"numpy._core" not in r.stderr


def test_arquivo_que_trava_o_leitor_e_interrompido(monkeypatch):
    monkeypatch.setattr(doc_extract, "TEMPO_LIMITE", 0.01)
    with pytest.raises(ErroUsuario, match="complexo demais"):
        doc_extract.extrair(_pdf(), "lento.pdf")
