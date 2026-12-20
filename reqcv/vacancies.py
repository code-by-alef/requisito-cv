import ipaddress
import json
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


def extract_article(html: bytes) -> str:
    page = BeautifulSoup(html, "html.parser")
    for tag in page.select("script[type='application/ld+json']"):
        try:
            data = _posting(json.loads(tag.get_text()))
        except (ValueError, RecursionError):
            continue
        if data:
            description = BeautifulSoup(data["description"], "html.parser").get_text("\n", strip=True)
            title = data.get("title", "")
            return "\n".join(item for item in [title if isinstance(title, str) else "", description] if item)
    for tag in page.select("script, style, header, footer, nav, aside, form, noscript"):
        tag.decompose()
    content = page.select_one("#content .content-intro, #content, .posting-page, article, main") or page.body or page
    return content.get_text("\n", strip=True)


def import_vacancy(url: str) -> dict:
    for _ in range(4):
        redirect, body = _get_public(url)
        if body is not None:
            text = extract_article(body)
            if len(text.split()) < 12:
                raise UserError(FALLBACK)
            profile = HOSTS.get(urlsplit(url).hostname, "general")
            return {"text": text[:14000], "truncated": len(text) > 14000, "profile": profile, "url": url}
        if not redirect:
            break
        url = urljoin(url, redirect)
    raise UserError(FALLBACK)
