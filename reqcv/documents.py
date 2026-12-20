import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from lxml import etree
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .errors import UserError
from .schemas import Draft, compact


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML = "http://www.w3.org/XML/1998/namespace"
ZIP_TOTAL = 40_000_000
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def parse_xml(data: bytes):
    root = etree.fromstring(data, parser=etree.XMLParser(resolve_entities=False, no_network=True, recover=False))
    if root.getroottree().docinfo.doctype:
        raise UserError("O documento contém uma definição XML incompatível.")
    return root


def docx_entries(blob: bytes) -> dict[str, bytes]:
    try:
        with ZipFile(io.BytesIO(blob)) as archive:
            entries = archive.infolist()
            if (len(entries) > 1000 or sum(info.file_size for info in entries) > ZIP_TOTAL
                    or len({info.filename for info in entries}) != len(entries)):
                raise UserError("O DOCX ultrapassa os limites de leitura.")
            parts = {info.filename: archive.read(info) for info in entries if not info.is_dir()}
        if not {"word/document.xml", "[Content_Types].xml", "_rels/.rels"} <= parts.keys():
            raise UserError("Selecione um arquivo DOCX válido.")
        return parts
    except (BadZipFile, RuntimeError, NotImplementedError, OSError):
        raise UserError("Não foi possível abrir o DOCX. Confira o arquivo ou cole o texto.") from None


def paragraphs_in_xml(root):
    for paragraph in root.iter(f"{{{W}}}p"):
        text = []
        for node in paragraph.iter():
            if node.tag == f"{{{W}}}t":
                text.append(node.text or "")
            elif node.tag in (f"{{{W}}}tab", f"{{{W}}}br"):
                text.append(" ")
        if result := "".join(text).strip():
            yield result


def read_docx(blob: bytes) -> str:
    entries = docx_entries(blob)
    # Headers and footers can contain contact lines in the imported original.
    headers = sorted(name for name in entries if re.fullmatch(r"word/header\d+\.xml", name))
    footers = sorted(name for name in entries if re.fullmatch(r"word/footer\d+\.xml", name))
    try:
        return "\n".join(
            line for part in [*headers, "word/document.xml", *footers]
            for line in paragraphs_in_xml(parse_xml(entries[part]))
        )
    except etree.XMLSyntaxError:
        raise UserError("O DOCX contém uma parte que não pôde ser lida.") from None


def pdf_text(blob: bytes) -> tuple[str, int]:
    try:
        reader = PdfReader(io.BytesIO(blob))
        if reader.is_encrypted or len(reader.pages) > 28:
            raise UserError("Use um PDF sem senha e com até 28 páginas ou cole o texto.")
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip(), len(pages)
    except (PdfReadError, ValueError, KeyError, TypeError, RecursionError, NotImplementedError):
        raise UserError("O PDF não pôde ser lido. Selecione um PDF com texto ou cole o currículo.") from None


def read_resume(filename: str, blob: bytes) -> dict:
    suffix = Path(filename).suffix.lower()
    if suffix == ".docx":
        text = read_docx(blob)
    elif suffix == ".pdf":
        text, _ = pdf_text(blob)
    else:
        raise UserError("Selecione DOCX ou PDF com texto selecionável.")
    if len(text.strip()) < 15:
        raise UserError("O arquivo não tem texto legível. Cole o texto do currículo para continuar.")
    return {"text": text[:18000], "truncated": len(text) > 18000}


def ats_docx(draft: Draft) -> bytes:
    if not draft.name or not any(section.lines for section in draft.sections):
        raise UserError("Informe o nome e pelo menos uma seção do currículo.")
    document = Document()
    properties = document.core_properties
    properties.author = draft.name
    properties.title = draft.name
    properties.last_modified_by = ""
    properties.comments = ""
    section = document.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21)
    section.top_margin = section.bottom_margin = Cm(2)
    section.left_margin = section.right_margin = Cm(2.1)
    styles = document.styles
    for name, size in [("Normal", 11), ("Title", 19), ("Heading 1", 13), ("List Bullet", 11)]:
        style = styles[name]
        style.font.name = "Arial"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string("161616")
    styles["Normal"].paragraph_format.space_after = Pt(4)
    styles["Normal"].paragraph_format.line_spacing = 1.12
    styles["Heading 1"].paragraph_format.space_before = Pt(11)
    styles["Heading 1"].paragraph_format.space_after = Pt(3)
    styles["Heading 1"].font.bold = True
    styles["Title"].paragraph_format.space_after = Pt(6)
    for border in styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    document.add_paragraph(draft.name, "Title")
    for line in draft.contact.splitlines():
        if line.strip():
            document.add_paragraph(line.strip())
    for block in draft.sections:
        if block.lines:
            document.add_heading(block.heading, 1)
            for line in block.lines:
                document.add_paragraph(line)
    target = io.BytesIO()
    document.save(target)
    return target.getvalue()


def office_path() -> str | None:
    override = os.environ.get("REQUISITOCV_OFFICE")
    if override:
        return str(Path(override).resolve()) if Path(override).is_file() else None
    for name in ("soffice.com", "soffice"):
        if found := shutil.which(name):
            return found
    for env in ("ProgramFiles", "ProgramFiles(x86)"):
        if root := os.environ.get(env):
            candidate = Path(root) / "LibreOffice" / "program" / "soffice.com"
            if candidate.is_file():
                return str(candidate)
    return None


def convert_documents(*documents: bytes) -> tuple[bytes, ...]:
    office = office_path()
    if not office:
        raise UserError("Configure o LibreOffice para gerar o PDF e a prévia do modelo.", 503)
    with tempfile.TemporaryDirectory(prefix="requisitocv-") as workspace:
        directory = Path(workspace)
        sources = [directory / f"resume-{index}.docx" for index in range(len(documents))]
        for source, content in zip(sources, documents):
            source.write_bytes(content)
        profile = (directory / "profile").as_uri()
        try:
            result = subprocess.run([
                office, f"-env:UserInstallation={profile}", "--headless", "--nologo", "--nodefault",
                "--convert-to", "pdf:writer_pdf_Export", "--outdir", str(directory), *map(str, sources),
            ], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=75, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (subprocess.TimeoutExpired, OSError):
            raise UserError("O LibreOffice não conseguiu preparar o PDF. Tente novamente.", 503) from None
        targets = [source.with_suffix(".pdf") for source in sources]
        if result.returncode or any(not target.is_file() or not target.stat().st_size for target in targets):
            raise UserError("O LibreOffice não conseguiu converter este documento.")
        return tuple(target.read_bytes() for target in targets)


def convert_pdf(blob: bytes) -> bytes:
    return convert_documents(blob)[0]


def verify_order(extracted: str, draft: Draft) -> list[str]:
    text = compact(extracted).replace("\u00ad", "")
    expected = [
        draft.name, *draft.contact.splitlines(),
        *(value for section in draft.sections if section.lines for value in [section.heading, *section.lines]),
    ]
    position, missing = 0, []
    for value in expected:
        if search := compact(value):
            found = text.find(search, position)
            if found < 0:
                missing.append(value)
            else:
                position = found + len(search)
    return missing
