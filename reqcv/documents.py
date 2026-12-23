import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from lxml import etree
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .errors import UserError
from .schemas import Draft, compact, group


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


def _divider(paragraph):
    border = OxmlElement("w:pBdr")
    edge = OxmlElement("w:top")
    for key, value in {"val": "single", "sz": "8", "color": "222222", "space": "6"}.items():
        edge.set(qn("w:" + key), value)
    border.append(edge)
    paragraph._p.get_or_add_pPr().insert_element_before(border, "w:spacing", "w:jc")
    paragraph.paragraph_format.space_before = Pt(15)


def _contact(document, line):
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = True
    pattern = r"(https?://[^\s|]+|(?:www\.)?(?:linkedin|github)\.com/[^\s|]+|[\w.+-]+@[\w.-]+\.\w+)"
    for index, part in enumerate(re.split(pattern, line, flags=re.I)):
        if not part:
            continue
        run = paragraph.add_run(part)
        run.font.size = Pt(10)
        if index % 2:
            target = part
            if not re.match("https?://", part, re.I):
                target = ("mailto:" if "@" in part else "https://") + part
            link = OxmlElement("w:hyperlink")
            link.set(qn("r:id"), paragraph.part.relate_to(target, RT.HYPERLINK, is_external=True))
            run.font.color.rgb = RGBColor.from_string("153B94")
            run.underline = True
            link.append(run._r)
            paragraph._p.append(link)


MONTH = r"(?:(?:jan|fev|feb|mar|abr|apr|mai|may|jun|jul|ago|aug|set|sep|out|oct|nov|dez|dec)\w*\.? |(?:0?[1-9]|1[0-2])/)?"
DATE = MONTH + r"(?:19|20)\d\d"
DATE_RANGE = re.compile(rf"\s+({DATE}\s*[-–—]\s*(?:{DATE}|present|atual|hoje))$", re.I)


def _entry(document, line, kind, index):
    dates = DATE_RANGE.search(line) if kind == "experience" else None
    title = kind in ("experience", "projects") and (
        dates or ("|" in line and len(line) < 165) or (kind == "experience" and index == 0 and not line.endswith("."))
    )
    if title:
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.keep_with_next = True
        paragraph.paragraph_format.space_before = Pt(4)
        if kind == "projects":
            shading = OxmlElement("w:shd")
            shading.set(qn("w:fill"), "F1F1F1")
            paragraph._p.get_or_add_pPr().insert_element_before(shading, "w:spacing")
        elif dates:
            # A tab preserves the linear text flow while aligning a trailing date range.
            paragraph.paragraph_format.tab_stops.add_tab_stop(Cm(17.7), WD_TAB_ALIGNMENT.RIGHT)
            line = line[:dates.start()] + "\t" + dates[1]
        paragraph.add_run(line).bold = True
    elif kind in ("projects", "experience", "activities"):
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.left_indent = Cm(.38)
        paragraph.paragraph_format.first_line_indent = Cm(-.38)
        paragraph.add_run("•  " + line)
    else:
        document.add_paragraph(line)


def ats_docx(draft: Draft) -> bytes:
    if not draft.name or not any(section.lines for section in draft.sections):
        raise UserError("Informe o nome e pelo menos uma seção do currículo.")
    document = Document()
    properties = document.core_properties
    properties.author = properties.title = draft.name
    properties.last_modified_by = properties.comments = ""
    section = document.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21)
    # Leave short, focused applications readable after optional sections are removed.
    units = sum(2 + sum(1 + len(line) // 80 for line in block.lines) for block in draft.sections if block.lines)
    short = units <= 33
    section.top_margin = section.bottom_margin = Cm(2 if short else 1.35)
    section.left_margin = section.right_margin = Cm(2 if short else 1.65)
    styles = document.styles
    for name, size in [("Normal", 10.5), ("Title", 16), ("Heading 1", 11)]:
        style = styles[name]
        style.font.name = "Arial"
        style.font.size = Pt(size + 1 if short else size)
        style.font.color.rgb = RGBColor.from_string("151515")
        style.font.bold = name != "Normal"
        style.paragraph_format.space_after = Pt(5 if short else 3)
        style.paragraph_format.space_before = Pt(14 if short else 9) if name == "Heading 1" else Pt(0)
        style.paragraph_format.line_spacing = 1.18 if short else 1.08
        for node in style.element.xpath("./w:rPr/w:rFonts"):
            for attr in ("asciiTheme", "hAnsiTheme"):
                node.attrib.pop(qn("w:" + attr), None)
    for border in styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    title = document.add_paragraph(draft.name, "Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.keep_with_next = True
    for line in draft.contact.splitlines():
        if line.strip():
            _contact(document, line.strip())
    first = True
    for block in draft.sections:
        if not block.lines:
            continue
        kind = group(block.heading)
        if kind in ("summary", "objective"):
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(8)
            paragraph.add_run(block.heading.rstrip(":").upper() + ": ").bold = True
            paragraph.add_run(" ".join(block.lines))
        else:
            paragraph = document.add_heading(block.heading.upper(), 1)
            if kind == "skills":
                labels = block.lines
                if len(labels) >= 4 and len(" | ".join(labels)) > (79 if short else 92):
                    split = min(range(1, len(labels)), key=lambda i:
                                abs(len(" | ".join(labels[:i])) - len(" | ".join(labels[i:]))))
                    document.add_paragraph(" | ".join(labels[:split]) + "\n" + " | ".join(labels[split:]))
                else:
                    document.add_paragraph(" | ".join(labels))
            else:
                for index, line in enumerate(block.lines):
                    _entry(document, line, kind, index)
        if first or kind in ("activities", "experience"):
            _divider(paragraph)
        first = False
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
    text = compact(extracted).replace("\u00ad", "").replace(" ", "")
    expected = [
        draft.name, *draft.contact.splitlines(),
        *(value for section in draft.sections if section.lines for value in [section.heading, *section.lines]),
    ]
    position, missing = 0, []
    for value in expected:
        if search := compact(value).replace(" ", ""):
            found = text.find(search, position)
            if found < 0:
                missing.append(value)
            else:
                position = found + len(search)
    return missing
