"""
doc_extract.py
Extrai o texto dos arquivos enviados (PDF, Word, Excel, PowerPoint, CSV e texto).

Um arquivo enviado por qualquer pessoa é perigoso: um PDF malformado prende o leitor num laço, e um .docx
de 1 MB pode virar 10 GB ao descompactar. Por isso a leitura roda em OUTRO processo, com tempo e memória
limitados e sem acesso às chaves do servidor. Se ele travar, é encerrado e o site continua no ar.

Uso: extrair(conteudo, nome) → {"texto", "info", "cortado"}; lança ErroUsuario com o motivo.
"""
import io
import json
import os
import subprocess
import sys

TEMPO_LIMITE = 30                          # segundos
MEMORIA_LIMITE = 700 * 1024 * 1024         # bytes (só no Linux, que é onde roda em produção)
MAX_CARACTERES = 200_000
MAX_PAGINAS = 300
MAX_DESCOMPACTADO = 80 * 1024 * 1024
MAX_LINHAS_PLANILHA = 5_000

EXTENSOES = ("pdf", "docx", "xlsx", "pptx", "csv", "txt", "md")


# ══════════════════════════════════════════════════════════════════════════════
# LADO DO SERVIDOR
# ══════════════════════════════════════════════════════════════════════════════

def extrair(conteudo: bytes, nome: str) -> dict:
    from erros import ErroUsuario

    ext = nome.rsplit(".", 1)[-1].lower() if "." in nome else ""
    if ext not in EXTENSOES:
        raise ErroUsuario("Formato não aceito. Envie PDF, Word (.docx), Excel (.xlsx), PowerPoint (.pptx), CSV ou texto.", 415)
    if not conteudo:
        raise ErroUsuario("O arquivo está vazio.", 422)

    # Ambiente mínimo: o processo filho não recebe DATABASE_URL, chaves de API nem chaves RSA.
    ambiente = {k: v for k, v in os.environ.items() if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "LANG")}
    try:
        filho = subprocess.run(
            [sys.executable, "-I", os.path.abspath(__file__), ext],
            input=conteudo, capture_output=True, timeout=TEMPO_LIMITE, env=ambiente,
        )
        resultado = json.loads(filho.stdout.decode("utf-8"))
    except subprocess.TimeoutExpired:
        raise ErroUsuario("O arquivo é complexo demais para ser lido. Tente uma versão menor ou em texto.", 422)
    except ValueError:
        raise ErroUsuario("Não foi possível ler este arquivo. Ele pode estar corrompido.", 422)
    if resultado.get("erro"):
        raise ErroUsuario(resultado["erro"], 422)
    return resultado


# ══════════════════════════════════════════════════════════════════════════════
# LADO DO PROCESSO ISOLADO
# ══════════════════════════════════════════════════════════════════════════════

class _Recusado(Exception):
    pass


def _conferir_zip(dados: bytes) -> None:
    """docx, xlsx e pptx são arquivos zip: confere o tamanho real antes de abrir."""
    import zipfile
    if not zipfile.is_zipfile(io.BytesIO(dados)):
        raise _Recusado("O arquivo não corresponde ao formato indicado no nome.")
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        itens = z.infolist()
        if len(itens) > 5000 or sum(i.file_size for i in itens) > MAX_DESCOMPACTADO:
            raise _Recusado("O arquivo é grande demais depois de descompactado.")


def _pdf(dados: bytes) -> tuple:
    import pypdf
    if b"%PDF-" not in dados[:1024]:
        raise _Recusado("O arquivo não é um PDF válido.")
    leitor = pypdf.PdfReader(io.BytesIO(dados))
    if leitor.is_encrypted and not leitor.decrypt(""):
        raise _Recusado("O PDF está protegido por senha. Remova a proteção e envie de novo.")
    total, partes, tamanho = len(leitor.pages), [], 0
    for i in range(min(total, MAX_PAGINAS)):
        texto = (leitor.pages[i].extract_text() or "").strip()
        if texto:
            partes.append(f"--- Página {i + 1} ---\n{texto}")
            tamanho += len(texto)
        if tamanho > MAX_CARACTERES:
            break
    if not partes:
        raise _Recusado("Este PDF não tem texto selecionável (parece uma imagem digitalizada).")
    return "\n\n".join(partes), f"{total} página(s)", total > MAX_PAGINAS


def _docx(dados: bytes) -> tuple:
    import docx
    _conferir_zip(dados)
    documento = docx.Document(io.BytesIO(dados))
    linhas = [p.text for p in documento.paragraphs if p.text.strip()]
    for tabela in documento.tables:  # balanços e DREs costumam vir em tabelas
        linhas += [" | ".join(c.text.strip() for c in linha.cells) for linha in tabela.rows]
    return "\n".join(linhas), f"{len(documento.paragraphs)} parágrafos", False


def _xlsx(dados: bytes) -> tuple:
    import openpyxl
    _conferir_zip(dados)
    pasta = openpyxl.load_workbook(io.BytesIO(dados), read_only=True, data_only=True)
    partes, cortado = [], False
    for aba in pasta.worksheets:
        linhas = []
        for n, linha in enumerate(aba.iter_rows(values_only=True, max_col=60)):
            if n >= MAX_LINHAS_PLANILHA:
                cortado = True
                break
            if any(v is not None for v in linha):
                linhas.append(" | ".join("" if v is None else str(v) for v in linha).rstrip(" |"))
        if linhas:
            partes.append(f"### Planilha: {aba.title}\n" + "\n".join(linhas))
    return "\n\n".join(partes), f"{len(pasta.worksheets)} aba(s)", cortado


def _pptx(dados: bytes) -> tuple:
    from pptx import Presentation
    _conferir_zip(dados)
    apresentacao = Presentation(io.BytesIO(dados))
    partes = []
    for i, slide in enumerate(apresentacao.slides):
        textos = [f.text_frame.text for f in slide.shapes if f.has_text_frame and f.text_frame.text.strip()]
        if textos:
            partes.append(f"--- Slide {i + 1} ---\n" + "\n".join(textos))
    return "\n\n".join(partes), f"{len(apresentacao.slides)} slide(s)", False


def _texto(dados: bytes) -> tuple:
    if b"\x00" in dados[:4096]:
        raise _Recusado("O arquivo não é um texto legível.")
    try:
        texto = dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = dados.decode("cp1252", errors="replace")  # CSV exportado pelo Excel em português
    return texto, "Arquivo de texto", False


def _processo_isolado() -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORIA_LIMITE, MEMORIA_LIMITE))
        # Se faltar memória na máquina, o Linux encerra este processo, e não o site.
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write("1000")
    except (ImportError, ValueError, OSError):
        pass  # Windows (desenvolvimento)
    # O openpyxl carrega o numpy sem precisar, e no Linux ele reserva 41 MB por núcleo da máquina: num servidor
    # com 16 núcleos ou mais, isso passaria do limite acima e nenhuma planilha abriria.
    sys.modules["numpy"] = None

    leitores = {"pdf": _pdf, "docx": _docx, "xlsx": _xlsx, "pptx": _pptx}
    try:
        texto, info, cortado = leitores.get(sys.argv[1], _texto)(sys.stdin.buffer.read())
        texto = texto.replace("\x00", "").strip()  # o PostgreSQL não aceita o caractere nulo
        if not texto:
            raise _Recusado("Não encontramos texto neste arquivo.")
        saida = {"texto": texto[:MAX_CARACTERES], "info": info, "cortado": cortado or len(texto) > MAX_CARACTERES}
    except _Recusado as e:
        saida = {"erro": str(e)}
    except MemoryError:
        saida = {"erro": "O arquivo é grande demais para ser lido."}
    except Exception:
        saida = {"erro": "Não foi possível ler este arquivo. Ele pode estar corrompido."}
    # json.dumps escapa tudo para ASCII: alguns PDFs trazem metades de emoji, que não existem em UTF-8
    sys.stdout.buffer.write(json.dumps(saida).encode("ascii"))


if __name__ == "__main__":
    _processo_isolado()
