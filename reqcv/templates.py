import io
import posixpath
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from lxml import etree
from PIL import Image, ImageOps, UnidentifiedImageError

from .documents import XML, docx_entries, parse_xml
from .errors import UserError
from .schemas import Draft, compact


NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
}
TEXT_FIELDS = {"name", "contact", "summary", "experience", "education", "skills", "projects",
               "courses", "languages", "other", "body"}
FIELD_ALIAS = {"nome": "name", "contato": "contact", "foto": "photo", "resumo": "summary",
               "experiencia": "experience", "formacao": "education", "competencias": "skills",
               "projetos": "projects", "cursos": "courses", "idiomas": "languages"}
SECTIONS = {
    "summary": {"resumo profissional", "objetivo profissional", "professional summary"},
    "experience": {"experiência profissional", "work experience"},
    "education": {"formação acadêmica", "education"},
    "skills": {"competências", "conhecimentos técnicos", "skills"},
    "projects": {"projetos", "projects"},
    "courses": {"cursos", "certificações", "cursos e certificações", "certifications"},
    "languages": {"idiomas", "languages"},
}


def _xml(ns, local):
    return f"{{{NS[ns]}}}{local}"


def _parse_template(blob):
    parts = docx_entries(blob)
    controls = []
    try:
        for name, content in parts.items():
            lower = name.lower()
            if lower.startswith(("word/embeddings/", "word/activex/")) or "vbaproject" in lower:
                raise UserError("Use um DOCX com campos preparados, sem conteúdo ativo incorporado.")
            if lower.endswith(".rels"):
                root = parse_xml(content)
                for relation in root:
                    if relation.get("TargetMode", "").lower() == "external":
                        if relation.get("Type") != NS["r"] + "/hyperlink" or not relation.get(
                            "Target", ""
                        ).lower().startswith(("https://", "http://", "mailto:")):
                            raise UserError("O modelo tem um recurso externo incorporado. Use uma cópia com os recursos no arquivo.")
            if name.startswith("word/") and lower.endswith(".xml"):
                root = parse_xml(content)
                if root.xpath("//w:altChunk | //w:object | //w:control", namespaces=NS):
                    raise UserError("O modelo contém conteúdo incorporado incompatível.")
                codes = root.xpath("//w:instrText/text() | //w:fldSimple/@w:instr", namespaces=NS)
                if any(code.strip().split()[0].upper() not in {"PAGE", "NUMPAGES", "SECTIONPAGES"}
                       for code in codes if code.strip()):
                    raise UserError("Use um modelo sem campos de atualização automática.")
                if name == "word/document.xml" or name.startswith(("word/header", "word/footer")):
                    for control in root.xpath("//w:sdt[w:sdtPr/w:tag]", namespaces=NS):
                        tags = control.xpath("./w:sdtPr/w:tag/@w:val", namespaces=NS)
                        key = tags[0].strip().casefold().removeprefix("reqcv.") if tags else ""
                        key = FIELD_ALIAS.get(key, key)
                        picture = control.xpath("./w:sdtPr/w:picture", namespaces=NS)
                        body = control.find(_xml("w", "sdtContent"))
                        if body is None or body.xpath(".//w:sdt", namespaces=NS):
                            continue
                        if picture and key == "photo":
                            if (len(body.xpath(".//a:blip", namespaces=NS)) != 1
                                    or len(body.xpath(".//wp:extent", namespaces=NS)) != 1):
                                raise UserError("O campo de foto precisa conter uma imagem de exemplo no espaço desejado.")
                            controls.append((name, root, control, key))
                        elif not picture and key in TEXT_FIELDS and body.xpath(".//w:t", namespaces=NS):
                            controls.append((name, root, control, key))
    except etree.XMLSyntaxError:
        raise UserError("O modelo contém XML inválido.") from None
    if not any(key in TEXT_FIELDS for _, _, _, key in controls):
        raise UserError("Use um modelo DOCX com campos RequisitoCV. Baixe um dos exemplos para começar.")
    return parts, controls


def template_info(blob: bytes) -> dict:
    _, controls = _parse_template(blob)
    fields = list(dict.fromkeys(key for _, _, _, key in controls))
    return {"fields": fields, "photo": "photo" in fields}


def field_values(draft: Draft) -> dict:
    result = {"name": draft.name, "contact": draft.contact}
    used = set().union(*SECTIONS.values())
    for key, headings in SECTIONS.items():
        result[key] = "\n".join(text for section in draft.sections if compact(section.heading) in headings
                                for text in section.lines)
    result["other"] = "\n".join(text for section in draft.sections if compact(section.heading) not in used
                                for text in section.lines)
    result["body"] = "\n\n".join("\n".join([section.heading, *section.lines])
                                 for section in draft.sections if section.lines)
    return result


def _fill_text(body, value):
    nodes = body.xpath(".//w:t", namespaces=NS)
    for node in nodes:
        node.text = ""
    first = nodes[0]
    lines = value.splitlines() or [""]
    first.text = lines[0]
    first.set(f"{{{XML}}}space", "preserve")
    run = first.getparent()
    index = run.index(first) + 1
    for line in lines[1:]:
        run.insert(index, etree.Element(_xml("w", "br")))
        extra = etree.Element(_xml("w", "t"))
        extra.text = line
        extra.set(f"{{{XML}}}space", "preserve")
        run.insert(index + 1, extra)
        index += 2


def _rels_name(part):
    folder, name = posixpath.split(part)
    return posixpath.join(folder, "_rels", name + ".rels")


def _insert_photo(parts, part, body, photo, counter):
    blip, = body.xpath(".//a:blip", namespaces=NS)
    extent, = body.xpath(".//wp:extent", namespaces=NS)
    try:
        width, height = int(extent.get("cx")), int(extent.get("cy"))
        if not (0 < width <= 8_000_000 and 0 < height <= 8_000_000):
            raise ValueError
        with Image.open(io.BytesIO(photo)) as raw:
            if raw.format not in ("JPEG", "PNG") or raw.width * raw.height > 24_000_000:
                raise ValueError
            scale = min(1000 / width, 1000 / height)
            size = (max(1, round(width * scale)), max(1, round(height * scale)))
            fitted = ImageOps.fit(ImageOps.exif_transpose(raw).convert("RGB"), size)
            image = io.BytesIO()
            fitted.save(image, format="PNG")
    except (UnidentifiedImageError, Image.DecompressionBombError, TypeError, ValueError, OSError):
        raise UserError("Use uma foto JPEG ou PNG válida de até 24 megapixels.") from None
    rel_path = _rels_name(part)
    relationships = (parse_xml(parts[rel_path]) if rel_path in parts else
                     etree.Element(_xml("rel", "Relationships"), nsmap={None: NS["rel"]}))
    used_ids = {entry.get("Id") for entry in relationships}
    rid = f"rIdRequisitoCV{counter}"
    while rid in used_ids or f"word/media/{rid}.png" in parts:
        rid += "X"
    etree.SubElement(relationships, _xml("rel", "Relationship"),
                     Id=rid, Type=NS["r"] + "/image", Target=f"media/{rid}.png")
    parts[rel_path] = etree.tostring(relationships, xml_declaration=True, encoding="UTF-8")
    parts[f"word/media/{rid}.png"] = image.getvalue()
    blip.set(_xml("r", "embed"), rid)
    blip.attrib.pop(_xml("r", "link"), None)
    for crop in body.xpath(".//a:srcRect", namespaces=NS):
        crop.getparent().remove(crop)


def fill_template(template: bytes, draft: Draft, photo: bytes | None):
    parts, controls = _parse_template(template)
    values = field_values(draft)
    needs_photo = any(key == "photo" for _, _, _, key in controls)
    if needs_photo and not photo:
        raise UserError("Este modelo contém um campo de foto. Selecione uma foto para preenchê-lo.")
    changed = {}
    for counter, (part, root, control, key) in enumerate(controls, 1):
        body = control.find(_xml("w", "sdtContent"))
        if key == "photo":
            _insert_photo(parts, part, body, photo, counter)
        else:
            _fill_text(body, values[key])
        # Word otherwise may replace custom placeholder text with its default placeholder.
        props = control.find(_xml("w", "sdtPr"))
        for placeholder in props.findall(_xml("w", "showingPlcHdr")):
            props.remove(placeholder)
        changed[part] = root
    if needs_photo:
        types = parse_xml(parts["[Content_Types].xml"])
        if not any(entry.get("Extension", "").lower() == "png" for entry in types):
            etree.SubElement(types, _xml("ct", "Default"), Extension="png", ContentType="image/png")
            changed["[Content_Types].xml"] = types
    result = io.BytesIO()
    with ZipFile(result, "w", ZIP_DEFLATED) as archive:
        for filename, content in parts.items():
            archive.writestr(filename, etree.tostring(changed[filename], xml_declaration=True, encoding="UTF-8")
                             if filename in changed else content)
    return result.getvalue()


def _wrapped_run(paragraph, run, field, photo=False):
    control, properties, content = (OxmlElement("w:sdt"), OxmlElement("w:sdtPr"), OxmlElement("w:sdtContent"))
    tag = OxmlElement("w:tag")
    tag.set(qn("w:val"), f"reqcv.{field}")
    properties.append(tag)
    properties.append(OxmlElement("w:picture" if photo else "w:text"))
    control.extend([properties, content])
    paragraph._p.replace(run._r, control)
    content.append(run._r)


def example_template(has_photo: bool) -> bytes:
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(2)
    section.left_margin = section.right_margin = Cm(2.2)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Arial", Pt(11)
    normal.font.color.rgb = RGBColor.from_string("223142")
    header = document.add_table(rows=1, cols=2 if has_photo else 1)
    header.autofit = False
    if has_photo:
        header.columns[0].width, header.columns[1].width = Cm(12.5), Cm(3.8)
    cell = header.cell(0, 0)
    line = cell.paragraphs[0]
    title = line.add_run("Nome completo")
    title.bold, title.font.size = True, Pt(21)
    _wrapped_run(line, title, "name")
    line = cell.add_paragraph()
    _wrapped_run(line, line.add_run("Contato profissional"), "contact")
    if has_photo:
        line = header.cell(0, 1).paragraphs[0]
        placeholder = io.BytesIO()
        Image.new("RGB", (280, 340), (226, 230, 243)).save(placeholder, "PNG")
        placeholder.seek(0)
        run = line.add_run()
        run.add_picture(placeholder, width=Cm(3), height=Cm(3.65))
        _wrapped_run(line, run, "photo", photo=True)
    line = document.add_paragraph()
    line.paragraph_format.space_before = Pt(15)
    _wrapped_run(line, line.add_run("Seções e conteúdo do currículo"), "body")
    target = io.BytesIO()
    document.save(target)
    return target.getvalue()
