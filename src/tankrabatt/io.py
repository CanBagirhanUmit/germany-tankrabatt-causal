"""Discover, download and fingerprint the Weekly Oil Bulletin workbooks."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, unquote, urljoin, urlparse

import requests

SOURCE_PAGE = "https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en"
ROLES = ("with_tax", "without_tax")

_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; python-requests)"}
_RETRY_STATUS = {429, 500, 502, 503, 504}
_MANUAL_HINT = (
    "Pass the workbook explicitly with --with-tax-url/--without-tax-url or "
    "--with-tax-file/--without-tax-file (the same value may be given for both roles)."
)


class FetchError(RuntimeError):
    """The official files could not be located or downloaded."""


@dataclass(frozen=True)
class Link:
    url: str
    filename: str


class _HrefParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        href = dict(attrs).get("href")
        if tag == "a" and href:
            self.hrefs.append(href)


def link_filename(url: str) -> str:
    """File name of an EC download link, which normally sits in ``?filename=``."""
    parsed = urlparse(url)
    query_name = parse_qs(parsed.query).get("filename")
    return query_name[0] if query_name else unquote(Path(parsed.path).name)


def list_excel_links(html: str, base_url: str = SOURCE_PAGE) -> list[Link]:
    parser = _HrefParser()
    parser.feed(html)
    links = {}
    for href in parser.hrefs:
        url = urljoin(base_url, href)
        name = link_filename(url)
        if name.lower().endswith((".xlsx", ".xls")):
            links[url] = Link(url, name)
    return list(links.values())


def select_history_links(links: list[Link]) -> dict[str, str]:
    """Map each role to the URL of the *historical* price workbook.

    The page also links "with taxes" and "without taxes" files, but those hold a
    single week only. The history has been published as one workbook containing
    both price concepts; a split into two files is supported in case that changes.
    """
    history = [link for link in links if re.search(r"histor", link.filename, re.I)]
    if len(history) == 1:
        return dict.fromkeys(ROLES, history[0].url)

    without = [x for x in history if re.search(r"without|wo[_ -]?tax", x.filename, re.I)]
    with_tax = [
        x for x in history if x not in without and re.search(r"with|w[_ -]?tax", x.filename, re.I)
    ]
    if len(without) == 1 and len(with_tax) == 1:
        return {"with_tax": with_tax[0].url, "without_tax": without[0].url}

    found = "\n".join(f"  - {x.filename}: {x.url}" for x in links) or "  (none)"
    raise FetchError(
        f"Could not identify the historical price workbook on {SOURCE_PAGE}.\n"
        f"Excel links found:\n{found}\n{_MANUAL_HINT}"
    )


def http_get(url: str, attempts: int = 5, base_wait: float = 15.0) -> requests.Response:
    """GET with patient retries; the EC site rate-limits bursts with HTTP 429."""
    problem = ""
    for attempt in range(attempts):
        wait = base_wait * 2**attempt
        try:
            response = requests.get(url, headers=_HEADERS, timeout=120)
        except requests.RequestException as exc:
            problem = str(exc)
        else:
            if response.ok:
                return response
            problem = f"HTTP {response.status_code}"
            if response.status_code not in _RETRY_STATUS:
                break
            retry_after = response.headers.get("Retry-After", "")
            if retry_after.isdigit():
                wait = max(wait, float(retry_after))
        if attempt < attempts - 1:
            print(f"  {problem}; retrying in {wait:.0f}s")
            time.sleep(wait)
    raise FetchError(f"Download failed for {url}: {problem}\n{_MANUAL_HINT}")


def discover_history_urls() -> dict[str, str]:
    return select_history_links(list_excel_links(http_get(SOURCE_PAGE).text))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def store_workbook(source: str, raw_dir: Path, roles: list[str], *, is_file: bool) -> dict:
    """Save one workbook to ``raw_dir`` and return its manifest entry."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    stem = "history" if len(roles) == len(ROLES) else f"history_{roles[0]}"
    target = raw_dir / f"weekly_oil_bulletin_{stem}.xlsx"
    entry: dict = {"roles": roles, "local_file": target.name}

    if is_file:
        origin = Path(source).resolve()
        if not origin.is_file():
            raise FetchError(f"Local workbook not found: {origin}")
        content_start = origin.read_bytes()[:4]
        entry |= {"url": None, "original_filename": origin.name}
    else:
        response = http_get(source)
        content_start = response.content[:4]
        entry |= {
            "url": source,
            "original_filename": link_filename(source),
            "last_modified": response.headers.get("Last-Modified"),
        }

    # An .xlsx is a zip archive. Error pages served with HTTP 200 are not.
    if not content_start.startswith(b"PK"):
        raise FetchError(f"{source} is not an .xlsx workbook.\n{_MANUAL_HINT}")

    if not is_file:
        target.write_bytes(response.content)
    elif origin != target.resolve():
        shutil.copyfile(origin, target)

    return entry | {
        "retrieved_at_utc": _utc_now(),
        "size_bytes": target.stat().st_size,
        "sha256": sha256(target),
    }


def write_manifest(entries: list[dict], path: Path) -> None:
    manifest = {"source_page": SOURCE_PAGE, "files": entries}
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resolve_from_manifest(manifest_path: Path) -> dict[str, Path]:
    """Map each role to its local workbook, refusing files that differ from the manifest."""
    if not manifest_path.is_file():
        raise FetchError(f"{manifest_path} not found. Run scripts/fetch_data.py first.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    paths: dict[str, Path] = {}
    for entry in manifest["files"]:
        path = manifest_path.parent / entry["local_file"]
        if not path.is_file():
            raise FetchError(f"{path} is missing. Run scripts/fetch_data.py first.")
        if sha256(path) != entry["sha256"]:
            raise FetchError(f"{path} does not match the SHA-256 recorded in {manifest_path}.")
        paths |= dict.fromkeys(entry["roles"], path)
    if missing := set(ROLES) - set(paths):
        raise FetchError(f"{manifest_path} lists no workbook for: {sorted(missing)}")
    return paths
