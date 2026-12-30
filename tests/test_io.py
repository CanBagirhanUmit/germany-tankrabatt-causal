import pytest

from tankrabatt import io
from tankrabatt.io import (
    ROLES,
    FetchError,
    list_excel_links,
    resolve_from_manifest,
    select_history_links,
    store_workbook,
    write_manifest,
)

PAGE = """
<a href="/document/download/aaa_en?filename=Weekly%20prices%20with%20Taxes%20-%202026.xlsx">x</a>
<a href="/document/download/bbb_en?filename=Weekly%20prices%20without%20taxes.xlsx">x</a>
<a href="/document/download/ccc_en?filename=Map%20diesel.pdf">x</a>
<a href="/document/download/ddd_en">unnamed</a>
{history}
"""
COMBINED = '<a href="/document/download/hhh_en?filename=Bulletin_Prices_History_4web.xlsx">x</a>'
SPLIT = (
    '<a href="/d/1_en?filename=History_with_taxes.xlsx">x</a>'
    '<a href="/d/2_en?filename=History_without_taxes.xlsx">x</a>'
)


def select(history):
    return select_history_links(list_excel_links(PAGE.format(history=history)))


def test_combined_history_serves_both_roles():
    urls = select(COMBINED)
    assert set(urls) == set(ROLES)
    assert urls["with_tax"] == urls["without_tax"]
    assert urls["with_tax"].startswith("https://energy.ec.europa.eu/document/download/hhh_en")


def test_split_history_is_matched_by_name():
    urls = select(SPLIT)
    assert "History_with_taxes" in urls["with_tax"]
    assert "History_without_taxes" in urls["without_tax"]


def test_weekly_snapshots_are_never_used_as_history():
    with pytest.raises(FetchError, match="--with-tax-url") as error:
        select("")
    assert "Weekly prices without taxes.xlsx" in str(error.value)


def test_local_file_manifest_round_trip(workbook_path, tmp_path):
    raw = tmp_path / "raw"
    entry = store_workbook(str(workbook_path), raw, list(ROLES), is_file=True)
    write_manifest([entry], raw / "manifest.json")
    paths = resolve_from_manifest(raw / "manifest.json")
    assert paths["with_tax"] == paths["without_tax"] == raw / entry["local_file"]

    paths["with_tax"].write_bytes(b"PK tampered")
    with pytest.raises(FetchError, match="SHA-256"):
        resolve_from_manifest(raw / "manifest.json")


def test_error_page_is_not_saved_as_workbook(monkeypatch, tmp_path):
    class HtmlResponse:
        content = b"<!DOCTYPE html>"
        headers: dict = {}  # noqa: RUF012

    monkeypatch.setattr(io, "http_get", lambda url: HtmlResponse())
    with pytest.raises(FetchError, match=r"not an \.xlsx"):
        store_workbook("https://example.org/x.xlsx", tmp_path, list(ROLES), is_file=False)
    assert list(tmp_path.iterdir()) == []


def test_rate_limit_is_retried(monkeypatch):
    class Response:
        def __init__(self, status, headers=None):
            self.status_code, self.headers, self.ok = status, headers or {}, status == 200

    replies = iter([Response(429, {"Retry-After": "40"}), Response(503), Response(200)])
    waits = []
    monkeypatch.setattr(io.requests, "get", lambda *args, **kwargs: next(replies))
    monkeypatch.setattr(io.time, "sleep", waits.append)
    assert io.http_get("https://example.org").ok
    assert waits == [40, 30]
