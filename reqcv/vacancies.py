import ipaddress
import json
import re
import socket
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import urllib3

from .errors import UserError


PROFILES = {
    "general": {"name": "ATS geral", "format": "Siga o formato solicitado no anúncio.", "source": ""},
    "greenhouse": {
        "name": "Greenhouse", "format": "Documento textual em DOCX ou PDF. Para leitura automática, mantenha até 2,5 MB.",
        "source": "https://support.greenhouse.io/hc/en-us/articles/200989175-Unsuccessful-resume-parse",
    },
    "lever": {
        "name": "Lever", "format": "DOCX ou PDF com texto selecionável.",
        "source": "https://help.lever.co/s/article/Understanding-Resume-Parsing",
    },
}
HOSTS = {
    "boards.greenhouse.io": "greenhouse", "job-boards.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse", "boards.eu.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever", "jobs.eu.lever.co": "lever",
}
FALLBACK = "Não foi possível extrair a vaga pelo link. Cole a descrição para continuar."
BLOCKED = "O portal restringiu a leitura automática. Abra o anúncio no navegador e cole o título e a descrição abaixo."
BODY_LIMIT = 1_500_000


def _public_url(url: str):
    try:
        parsed = urlsplit(url)
        secure = parsed.scheme == "https"
        port = 443 if secure else 80
        hostname = parsed.hostname
        if (parsed.scheme not in ("http", "https") or not hostname or parsed.username is not None
                or parsed.password is not None or parsed.port not in (None, port)):
            raise ValueError
        addresses = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        ips = list(dict.fromkeys(record[4][0] for record in addresses))
        if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
            raise ValueError
        return parsed, hostname, port, ips
    except (OSError, ValueError, UnicodeError):
        raise UserError("Informe um link público HTTP ou HTTPS ou cole a descrição da vaga.") from None


def _get_public(url: str):
    parsed, host, port, ips = _public_url(url)
    target = parsed.path or "/"
    if parsed.query:
        target += "?" + parsed.query
    for ip in ips[:4]:
        options = {"timeout": urllib3.Timeout(connect=2, read=4), "retries": False}
        if parsed.scheme == "https":
            pool = urllib3.HTTPSConnectionPool(ip, port, assert_hostname=host, server_hostname=host, **options)
        else:
            pool = urllib3.HTTPConnectionPool(ip, port, **options)
        try:
            response = pool.urlopen("GET", target, headers={
                "Host": parsed.netloc, "Accept": "text/html,application/xhtml+xml,text/plain",
                "Accept-Encoding": "identity", "User-Agent": "RequisitoCV",
            }, redirect=False, preload_content=False)
            with response:
                if response.status in (301, 302, 303, 307, 308):
                    return response.headers.get("Location", ""), None
                if response.status in (401, 403, 429):
                    raise UserError(f"HTTP {response.status}. {BLOCKED}")
                if response.status in (404, 410):
                    raise UserError("Anúncio indisponível ou expirado. Confira o link ou cole a descrição.")
                if response.status != 200:
                    raise UserError(FALLBACK)
                kind = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
                if kind not in ("text/html", "application/xhtml+xml", "text/plain"):
                    raise UserError(FALLBACK)
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise UserError(FALLBACK)
                body = response.read(BODY_LIMIT + 1)
                if len(body) > BODY_LIMIT:
                    raise UserError(FALLBACK)
                return None, body
        except (urllib3.exceptions.HTTPError, OSError):
            continue
        finally:
            pool.close()
    raise UserError(FALLBACK)


def _posting(value):
    items = [value]
    for _ in range(500):
        if not items:
            return None
        current = items.pop(0)
        if isinstance(current, list):
            items.extend(current[:100])
        elif isinstance(current, dict):
            types = current.get("@type", "")
            if isinstance(types, (list, str)) and "JobPosting" in types and isinstance(current.get("description"), str):
                return current
            items.extend(entry for entry in current.values() if isinstance(entry, (list, dict)))
    return None


def _flow(node) -> str:
    # Keep inline emphasis inside its sentence and separate headings and list items.
    for tag in node.select("p, li, div, br, section, h1, h2, h3, h4, h5, h6"):
        tag.insert_before("\n")
        tag.insert_after("\n")
    return "\n".join(" ".join(line.split()) for line in node.get_text().splitlines() if line.strip())


def _with_title(title, company, description):
    parts = [title.strip()] if isinstance(title, str) and title.strip() else []
    if isinstance(company, str) and company.strip():
        parts.append(f"Empresa: {company.strip()}")
    return "\n".join([*parts, description])


def extract_article(html: bytes) -> str:
    try:
        page = BeautifulSoup(html.decode("utf-8-sig"), "html.parser")
    except UnicodeDecodeError:
        page = BeautifulSoup(html, "html.parser")
    for tag in page.select("script[type='application/ld+json']"):
        try:
            data = _posting(json.loads(tag.get_text()))
        except (ValueError, RecursionError):
            continue
        if data:
            description = _flow(BeautifulSoup(data["description"], "html.parser"))
            organization = data.get("hiringOrganization")
            if isinstance(organization, dict):
                organization = organization.get("name")
            if description:
                return _with_title(data.get("title"), organization, description)
    if page.select_one("#challenge-form, #cf-challenge-running, .g-recaptcha") and not page.select_one("#jobDescriptionText"):
        raise UserError(BLOCKED)
    if page.title and re.search(r"just a moment|access denied|security check|verificação de segurança|captcha",
                                page.title.get_text(), re.I):
        raise UserError(BLOCKED)
    description = page.select_one("#jobDescriptionText, [data-testid='job-description'], [itemprop='description']")
    if description:
        title = page.select_one("h1.jobsearch-JobInfoHeader-title, h1")
        company = page.select_one("[data-testid='inlineHeader-companyName'], [itemprop='hiringOrganization']")
        return _with_title(title and title.get_text(" ", strip=True),
                           company and company.get_text(" ", strip=True), _flow(description))
    for tag in page.select("script, style, header, footer, nav, aside, form, noscript"):
        tag.decompose()
    content = page.select_one("#content, .posting-page, article, main") or page.body or page
    return _flow(content)


def import_vacancy(url: str) -> dict:
    for _ in range(4):
        redirect, body = _get_public(url)
        if body is not None:
            text = extract_article(body)
            host = urlsplit(url).hostname or ""
            if (host == "indeed.com" or host.endswith(".indeed.com")) and not re.search(
                rb"jobDescriptionText|JobPosting|job-description", body, re.I
            ):
                raise UserError(BLOCKED)
            if len(text.split()) < 12:
                raise UserError(FALLBACK)
            profile = HOSTS.get(urlsplit(url).hostname, "general")
            return {"text": text[:14000], "truncated": len(text) > 14000, "profile": profile, "url": url}
        if not redirect:
            break
        url = urljoin(url, redirect)
    raise UserError(FALLBACK)
