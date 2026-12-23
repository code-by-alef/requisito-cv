from pathlib import Path
import re

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from . import local_ai
from .coaching import coaching
from .documents import (DOCX_MIME, ats_docx, convert_documents, convert_pdf, office_path, pdf_text,
                        read_docx, read_resume, verify_order)
from .errors import UserError
from .posting import parse_posting
from .tailoring import tailor
from .schemas import AdaptRequest, Draft, ExportRequest, Inputs, Vacancy, compact
from .templates import example_template, field_values, fill_template, template_info
from .vacancies import PROFILES, import_vacancy


ASSETS = Path(__file__).resolve().parent / "static"
MAX_UPLOAD = 7_000_000
app = FastAPI(title="RequisitoCV", docs_url=None, redoc_url=None, openapi_url=None)


def error(message, status):
    return JSONResponse({"message": message}, status_code=status)


@app.middleware("http")
async def local_only(request: Request, call_next):
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if (not re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", host, re.I)
            or request.headers.get("sec-fetch-site") == "cross-site"
            or (origin and origin != "http://" + host)):
        return error("Abra o aplicativo pelo endereço local do lançador.", 403)
    length = request.headers.get("content-length")
    if length and (not length.isdecimal() or int(length) > 15_000_000):
        return error("A soma dos arquivos ultrapassa o limite de envio.", 413)
    response = await call_next(request)
    response.headers.update({
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer", "X-Frame-Options": "SAMEORIGIN",
        "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; frame-src 'self' blob:; "
                                    "object-src 'none'; frame-ancestors 'self'; form-action 'self'; base-uri 'none'",
    })
    return response


@app.exception_handler(UserError)
async def user_error(_request, exc):
    return error(str(exc), exc.status)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, _exc):
    return error("Revise os campos. Use os formatos aceitos e respeite os limites de texto e tamanho.", 422)


async def read_upload(file: UploadFile) -> bytes:
    try:
        blob = await file.read(MAX_UPLOAD + 1)
        if not blob:
            raise UserError("Selecione um arquivo com conteúdo.")
        if len(blob) > MAX_UPLOAD:
            raise UserError("Cada arquivo pode ter até 7 MB.", 413)
        return blob
    finally:
        await file.close()


def checked_docx_name(filename: str | None):
    if not filename or Path(filename).suffix.lower() != ".docx":
        raise UserError("Selecione um modelo do Word no formato DOCX.")


def send_file(blob, mime, filename, preview=False):
    disposition = "inline" if preview else "attachment"
    return Response(blob, media_type=mime, headers={"Content-Disposition": f'{disposition}; filename="{filename}"'})


@app.get("/")
def index():
    return Response((ASSETS / "index.html").read_bytes(), media_type="text/html")


@app.get("/assets/{name}")
def asset(name: str):
    allow = {"app.js": "text/javascript", "style.css": "text/css"}
    if name not in allow:
        return error("Arquivo indisponível.", 404)
    return Response((ASSETS / name).read_bytes(), media_type=allow[name])


@app.get("/api/health")
def health():
    return {"service": "RequisitoCV"}


@app.get("/api/status")
def status():
    return {"ollama": local_ai.runtime_status(), "model": local_ai.MODEL, "office": bool(office_path())}


@app.get("/api/profiles")
def profiles():
    return PROFILES


@app.post("/api/vacancy")
def vacancy(inputs: Vacancy):
    return import_vacancy(inputs.url)


@app.post("/api/resume")
async def resume(file: UploadFile = File(...)):
    blob = await read_upload(file)
    return await run_in_threadpool(read_resume, file.filename or "", blob)


@app.post("/api/analyze")
def analysis(inputs: Inputs):
    return local_ai.analyze(inputs)


@app.post("/api/prepare")
def prepare(inputs: Inputs):
    posting = parse_posting(inputs.job)
    return {"role": posting.role, "company": posting.company, "count": len(posting.criteria)}


@app.post("/api/draft")
def draft(inputs: AdaptRequest):
    result, changes, focus = tailor(inputs)
    return {**result.model_dump(), "changes": changes, "coaching": coaching(inputs, result),
            "profile_suggestions": focus.proposals}


@app.post("/api/adapt")
def adaptation(inputs: AdaptRequest):
    draft, suggestions = local_ai.adapt(inputs)
    return {"draft": draft, "suggestions": suggestions}


@app.post("/api/export/{kind}")
def export(kind: str, inputs: ExportRequest):
    if kind not in ("docx", "pdf"):
        return error("Formato indisponível.", 404)
    blob = ats_docx(inputs.draft)
    if kind == "docx":
        extracted, mime = read_docx(blob), DOCX_MIME
    else:
        blob = convert_pdf(blob)
        extracted, _ = pdf_text(blob)
        mime = "application/pdf"
    if verify_order(extracted, inputs.draft):
        raise UserError("O arquivo não preservou todo o texto na ordem esperada. Revise a prévia e tente exportar novamente.")
    if inputs.profile == "greenhouse" and len(blob) > 2_500_000:
        raise UserError("O arquivo excede o limite documentado de 2,5 MB para leitura no Greenhouse.")
    return send_file(blob, mime, f"RequisitoCV-ATS.{kind}")


@app.get("/api/template/example/{kind}")
def sample_template(kind: str):
    if kind not in ("photo", "plain"):
        return error("Modelo indisponível.", 404)
    suffix = "com-foto" if kind == "photo" else "sem-foto"
    return send_file(example_template(kind == "photo"), DOCX_MIME, f"Modelo-RequisitoCV-{suffix}.docx")


@app.post("/api/template/inspect")
async def inspect(file: UploadFile = File(...)):
    checked_docx_name(file.filename)
    return await run_in_threadpool(template_info, await read_upload(file))


def _custom(kind, source, draft, photo):
    result = fill_template(source, draft, photo)
    if kind == "docx":
        return send_file(result, DOCX_MIME, "RequisitoCV-Personalizado.docx")
    original_pdf, pdf = convert_documents(source, result)
    _, template_pages = pdf_text(original_pdf)
    rendered, output_pages = pdf_text(pdf)
    fields, values = template_info(source)["fields"], field_values(draft)
    selected = [phrase for field in fields if field != "photo" for phrase in values[field].splitlines() if phrase.strip()]
    missing = any(compact(phrase) not in compact(rendered).replace("\u00ad", "") for phrase in selected)
    response = send_file(pdf, "application/pdf", "RequisitoCV-Previa.pdf", preview=True)
    if missing or output_pages > template_pages:
        response.headers["X-Template-Review"] = "needed"
    return response


@app.post("/api/template/{kind}")
async def template_output(kind: str, draft: str = Form(...), file: UploadFile = File(...),
                          photo: UploadFile | None = File(None)):
    if kind not in ("preview", "docx"):
        return error("Formato indisponível.", 404)
    checked_docx_name(file.filename)
    try:
        content = Draft.model_validate_json(draft)
    except ValidationError:
        raise UserError("Revise a prévia antes de preencher o modelo.") from None
    source = await read_upload(file)
    image = await read_upload(photo) if photo else None
    return await run_in_threadpool(_custom, kind, source, content, image)
