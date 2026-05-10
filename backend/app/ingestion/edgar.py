"""SEC EDGAR fetch via edgartools."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date as date_t

from edgar import Company as EdgarCompany
from edgar import set_identity

from app.config import get_settings

log = logging.getLogger(__name__)


@dataclass(slots=True)
class FetchedFiling:
    ticker: str
    company_name: str
    cik: str | None
    filing_type: str
    filing_date: date_t
    period_end: date_t | None
    accession_number: str
    url: str | None
    text: str


_identity_set = False


def _ensure_identity() -> None:
    global _identity_set
    if not _identity_set:
        set_identity(get_settings().sec_user_agent)
        _identity_set = True


def fetch_filings(
    ticker: str,
    filing_types: list[str] | None = None,
    n_recent: int = 3,
) -> list[FetchedFiling]:
    """Fetch the most recent filings for a ticker.

    Defaults to the last 1 10-K + 4 10-Qs + 4 8-Ks; tweak via filing_types
    and n_recent. Returns plain-text contents extracted from each filing.
    """
    _ensure_identity()
    types = filing_types or ["10-K", "10-Q", "8-K"]

    company = EdgarCompany(ticker)
    name = getattr(company, "name", ticker)
    cik = str(getattr(company, "cik", "")) or None

    out: list[FetchedFiling] = []
    for ft in types:
        try:
            filings = company.get_filings(form=ft).head(n_recent)
        except Exception as exc:
            log.warning("edgar_fetch_failed ticker=%s type=%s err=%s", ticker, ft, exc)
            continue

        for f in filings:
            try:
                text = _extract_text(f)
                if not text:
                    continue
                accession = str(getattr(f, "accession_no", "")) or str(getattr(f, "accession_number", ""))
                # Build unique SEC EDGAR URL from CIK + accession number
                filing_url = _build_edgar_url(cik, accession, f)
                out.append(
                    FetchedFiling(
                        ticker=ticker,
                        company_name=name,
                        cik=cik,
                        filing_type=ft,
                        filing_date=_to_date(getattr(f, "filing_date", None)),
                        period_end=_to_date(getattr(f, "period_of_report", None)),
                        accession_number=accession,
                        url=filing_url,
                        text=text,
                    )
                )
            except Exception as exc:
                log.warning("edgar_extract_failed ticker=%s type=%s err=%s", ticker, ft, exc)
    log.info("edgar_fetched ticker=%s count=%d", ticker, len(out))
    return out


def _build_edgar_url(cik: str | None, accession: str, filing_obj: object) -> str | None:
    """Build a unique SEC EDGAR filing URL from CIK and accession number."""
    # Try the edgartools URL first — if it's unique and valid
    obj_url = str(getattr(filing_obj, "url", "")).strip()
    if obj_url and accession.replace("-", "") in obj_url.replace("-", ""):
        return obj_url

    # Build from CIK + accession: https://www.sec.gov/Archives/edgar/data/{CIK}/{accession-no-dashes}/{accession}.htm
    if cik and accession:
        acc_no_dashes = accession.replace("-", "")
        return f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc_no_dashes}/{accession}-index.htm"

    return obj_url or None

def _to_date(value: object) -> date_t:
    if isinstance(value, date_t):
        return value
    if value is None:
        return date_t.today()
    try:
        return date_t.fromisoformat(str(value))
    except ValueError:
        return date_t.today()


def _extract_text(filing: object) -> str:
    """Pull plain text out of an edgartools Filing object."""
    for attr in ("text", "html_to_text"):
        method = getattr(filing, attr, None)
        if callable(method):
            try:
                value = method()
                if value:
                    return str(value)
            except Exception:
                continue
    obj_method = getattr(filing, "obj", None)
    if callable(obj_method):
        try:
            obj = obj_method()
            if obj is not None and hasattr(obj, "text"):
                return str(obj.text)
        except Exception:
            pass
    html = getattr(filing, "html", None)
    if html:
        from bs4 import BeautifulSoup

        return BeautifulSoup(html, "lxml").get_text(separator="\n")
    return ""
