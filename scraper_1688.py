"""
scraper_1688 - scrape 1688 Global product search in one line.

    from scraper_1688 import search, save

    offers = search("phone case", pages=5)      # list of dicts
    save(offers, "phone_cases.xlsx")            # .xlsx / .csv / .json

No browser, no API key. Proxy is optional.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from curl_cffi import requests

__all__ = ["search", "save", "load_keywords"]
__version__ = "1.0.2"

_APPKEY = "12574478"
_API = "mtop.cbu.global.marketing.search.keyword.query"
_URL = f"https://h5api.m.1688.com/h5/{_API.lower()}/1.0/"
# ("EXOIRED" is Alibaba's own typo, both spellings are matched)
_TOKEN_ERRORS = ("TOKEN_EMPTY", "TOKEN_EXOIRED", "TOKEN_EXPIRED")


# =========================================================== public functions
def search(
    keywords,
    pages: int = 5,
    workers: int = 5,
    delay: float = 0.5,
    proxy: str | None = None,
    lang: str = "en",
    currency: str = "USD",
    min_price: float | None = None,
    max_price: float | None = None,
    max_moq: int | None = None,
    page_size: int = 20,
    verbose: bool = True,
) -> list[dict]:
    """Search 1688 Global and return a list of offers (one dict per product).

    keywords   a keyword or a list of keywords
    pages      pages per keyword, 20 offers each (0 = everything available)
    workers    parallel requests (default 5, raise for speed, lower if blocked)
    delay      seconds each worker waits before a request (default 0.5)
    proxy      optional, e.g. "http://user:pass@host:port" or "socks5://host:port"
               (or set the PROXY_1688 environment variable)
    lang       language code for titles, default "en"
    currency   price currency, default "USD"
    min_price / max_price / max_moq   optional filters
    """
    if isinstance(keywords, str):
        keywords = [keywords]
    cfg = _Cfg(lang, currency, proxy or os.environ.get("PROXY_1688"),
               page_size, delay, max(1, workers), verbose)

    seen: set[str] = set()
    rows: list[dict] = []
    dups = filtered = 0
    for kw in keywords:
        for offer in _search_keyword(kw, pages, cfg):
            oid = str(offer.get("offerId", ""))
            if oid and oid in seen:
                dups += 1
                continue
            seen.add(oid)
            row = _flatten(offer, kw, currency)
            if _passes(row, min_price, max_price, max_moq):
                rows.append(row)
            else:
                filtered += 1
    extra = []
    if dups:
        extra.append(f"{dups} duplicates skipped (1688 repeats some products across pages)")
    if filtered:
        extra.append(f"{filtered} removed by your filters")
    _log(cfg, f"Done: {len(rows)} offers" + (f" ({'; '.join(extra)})" if extra else ""))
    return rows


def save(offers: list[dict], path: str = "1688_offers.xlsx") -> str | None:
    """Save offers to .xlsx, .csv or .json (picked from the file extension)."""
    if not offers:
        print("Nothing to save.")
        return None
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".xlsx":
        import pandas as pd  # only needed for Excel
        pd.DataFrame(offers).to_excel(p, index=False)
    elif ext == ".csv":
        with open(p, "w", newline="", encoding="utf-8-sig") as f:  # opens cleanly in Excel
            w = csv.DictWriter(f, fieldnames=list(offers[0].keys()))
            w.writeheader()
            w.writerows(offers)
    elif ext == ".json":
        p.write_text(json.dumps(offers, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        raise ValueError("path must end with .xlsx, .csv or .json")
    print(f"Saved {len(offers)} offers to {p}")
    return str(p)


def load_keywords(path: str) -> list[str]:
    """Read keywords from a text file (one per line, '#' lines are ignored)."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]


# ================================================================== internals
@dataclass
class _Cfg:
    lang: str
    currency: str
    proxy: str | None
    page_size: int
    delay: float
    workers: int
    verbose: bool


def _log(cfg: _Cfg, msg: str):
    if cfg.verbose:
        print(msg, flush=True)


class _Client:
    """One HTTP session (own cookies + token). Not shared between threads."""

    def __init__(self, cfg: _Cfg):
        self.cfg = cfg
        self._new_session()

    def _new_session(self):
        proxies = {"http": self.cfg.proxy, "https": self.cfg.proxy} if self.cfg.proxy else None
        self.s = requests.Session(impersonate="chrome", proxies=proxies)
        self.s.headers.update({"Referer": "https://air.1688.com/",
                               "Origin": "https://air.1688.com",
                               "Accept-Language": "en-US,en;q=0.9"})
        for k, v in {"oversealanguage": self.cfg.lang, "overseacurrency": self.cfg.currency,
                     "language": self.cfg.lang, "currency": self.cfg.currency}.items():
            self.s.cookies.set(k, v, domain=".1688.com")

    def request(self, data: dict, retries: int = 6) -> str:
        data_str = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        last = "unknown error"
        for attempt in range(1, retries + 1):
            try:
                # the very first call only sets the _m_h5_tk token cookie
                token = (self.s.cookies.get("_m_h5_tk") or "").split("_")[0]
                t = str(int(time.time() * 1000))
                sign = hashlib.md5(f"{token}&{t}&{_APPKEY}&{data_str}".encode()).hexdigest()
                params = {"jsv": "2.7.3", "appKey": _APPKEY, "t": t, "sign": sign,
                          "api": _API, "v": "1.0", "timeout": "15000",
                          "xAcceptStream": "true", "type": "originaljson",
                          "dataType": "json"}
                text = self.s.post(_URL, params=params, data={"data": data_str},
                                   timeout=60).text
            except Exception as e:  # network / TLS / proxy error
                last = f"{type(e).__name__}: {e}"
                time.sleep(min(2 * attempt, 10))
                self._new_session()
                continue
            if any(err in text for err in _TOKEN_ERRORS):
                last = "token handshake"
                time.sleep(0.3)
                continue
            return text
        raise RuntimeError(f"request failed after {retries} attempts ({last})")


def _parse_sse(text: str):
    for block in text.split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data:"):
                try:
                    doc = json.loads(line[5:].strip())
                except Exception:
                    continue
                if isinstance(doc, dict) and isinstance(doc.get("data"), dict):
                    yield doc["data"]


def _fetch(client, kw, page, page_id, session_id, cfg) -> dict:
    data = {"query": kw, "language": cfg.lang, "currency": cfg.currency,
            "beginPage": page, "pageSize": cfg.page_size, "pageId": page_id}
    if session_id:
        data["sessionId"] = session_id
    text = client.request(data)
    out = {"offers": [], "has_more": None, "total": None, "session_id": session_id}
    for d in _parse_sse(text):
        if d.get("type") == "error":
            _log(cfg, f"  API error: {d.get('errorCode')} {d.get('errorMessage')}")
        out["session_id"] = d.get("sessionId") or out["session_id"]
        out["total"] = d.get("totalCount") or out["total"]
        if "hasMore" in d:
            out["has_more"] = d["hasMore"]
        out["offers"].extend(d.get("offerList") or [])
    return out


def _search_keyword(kw: str, pages: int, cfg: _Cfg) -> list[dict]:
    main = _Client(cfg)
    page_id = uuid.uuid4().hex
    first = None
    for attempt in range(1, 4):
        try:
            first = _fetch(main, kw, 1, page_id, None, cfg)
            if first["offers"]:
                break
            _log(cfg, f"[{kw}] page 1 came back empty (attempt {attempt}/3), "
                      "retrying with a fresh session...")
        except RuntimeError as e:
            _log(cfg, f"[{kw}] page 1 failed (attempt {attempt}/3): {e}")
        main = _Client(cfg)
        page_id = uuid.uuid4().hex
        time.sleep(3 * attempt)
    if not first or not first["offers"]:
        _log(cfg, f"[{kw}] no results. 1688 may be rate-limiting you: wait a minute, "
                  "use workers=1 and a larger delay, or add a proxy.")
        return []

    total = first["total"]
    total_pages = math.ceil(total / cfg.page_size) if total else None
    last = pages if pages > 0 else (total_pages or 1)
    if total_pages:
        last = min(last, total_pages)
    _log(cfg, f"[{kw}] page 1/{last}: {len(first['offers'])} offers"
              f"{f' (of {total} total)' if total else ''}")

    by_page = {1: first["offers"]}
    todo = [] if (not first["offers"] or first["has_more"] is False) else list(range(2, last + 1))

    if todo:
        local = threading.local()
        warmup = threading.Lock()   # serialises each thread's first request (DNS lookup)

        def work(p):
            try:
                is_first = not hasattr(local, "client")
                if is_first:
                    local.client = _Client(cfg)
                time.sleep(cfg.delay)
                if is_first:
                    with warmup:        # one DNS lookup at a time, then requests run in parallel
                        try:
                            socket.getaddrinfo("h5api.m.1688.com", 443)
                        except OSError:
                            pass
                res = _fetch(local.client, kw, p, page_id, first["session_id"], cfg)
                _log(cfg, f"[{kw}] page {p}/{last}: {len(res['offers'])} offers")
                return p, res["offers"]
            except Exception as e:
                _log(cfg, f"[{kw}] page {p}: {str(e)[:140]} (will retry)")
                return p, []

        with ThreadPoolExecutor(max_workers=cfg.workers) as pool:
            for p, offers in pool.map(work, todo):
                by_page[p] = offers

        # safety net: retry any empty page one by one, fresh session, growing wait
        for p in todo:
            for attempt in range(1, 4):
                if by_page.get(p):
                    break
                try:
                    time.sleep(cfg.delay + 2 * attempt)
                    cl = main if attempt == 1 else _Client(cfg)
                    by_page[p] = _fetch(cl, kw, p, page_id,
                                        first["session_id"], cfg)["offers"]
                    _log(cfg, f"[{kw}] page {p}/{last}: retry {attempt}, "
                              f"{len(by_page[p])} offers")
                except Exception as e:
                    _log(cfg, f"[{kw}] page {p}: retry {attempt} failed: {e}")

    return [o for p in sorted(by_page) for o in by_page[p]]


def _pick(d: dict, *keys, default=""):
    for k in keys:
        v = d.get(k)
        if v not in (None, "", [], {}):
            return v
    return default


def _to_float(v):
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _to_int(v):
    f = _to_float(v)
    return int(f) if f is not None else None


def _flatten(o: dict, keyword: str, currency: str) -> dict:
    price = o.get("price") or {}
    images = o.get("imageList") or []
    cb = o.get("crossBorderAttributes") or {}
    title = _pick(o, "title", "subject", "offerTitle", "name", "productTitle")
    if not title:
        for k, v in o.items():
            if isinstance(v, str) and ("title" in k.lower() or "subject" in k.lower()):
                title = v
                break
    offer_id = str(o.get("offerId", ""))
    return {
        "keyword": keyword,
        "offerId": offer_id,
        "title": title,
        "price": _to_float(price.get("formatPriceDigit")),
        "currency": currency,
        "price_text": price.get("formatPrice"),
        "price_cny": _to_float(o.get("priceInYuan")),
        "moq": _to_int(o.get("moq")),
        "company": o.get("companyName"),
        "loginId": o.get("loginId"),
        "memberId": o.get("memberId"),
        "image": images[0] if images else "",
        "all_images": " | ".join(images),
        "services": ", ".join(x.get("text", "") for x in cb.get("valueAddedServices", [])),
        "certifications": ", ".join(str(x) for x in cb.get("certifications", [])),
        "url": f"https://detail.1688.com/offer/{offer_id}.html" if offer_id else "",
    }


def _passes(row, min_price, max_price, max_moq) -> bool:
    p, moq = row["price"], row["moq"]
    if min_price is not None and (p is None or p < min_price):
        return False
    if max_price is not None and (p is None or p > max_price):
        return False
    if max_moq is not None and (moq is None or moq > max_moq):
        return False
    return True


# ====================================================================== CLI
def cli():
    """Optional command line:  python scraper_1688.py "phone case" -p 10 -o out.xlsx"""
    import argparse
    ap = argparse.ArgumentParser(description="Scrape 1688 Global search results.")
    ap.add_argument("keywords", nargs="*", help="keywords to search")
    ap.add_argument("-f", "--file", help="text file with one keyword per line")
    ap.add_argument("-p", "--pages", type=int, default=5, help="pages per keyword (0 = all)")
    ap.add_argument("-w", "--workers", type=int, default=5)
    ap.add_argument("-d", "--delay", type=float, default=0.5)
    ap.add_argument("--proxy", help="http://user:pass@host:port or socks5://host:port")
    ap.add_argument("--currency", default="USD")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--min-price", type=float)
    ap.add_argument("--max-price", type=float)
    ap.add_argument("--max-moq", type=int)
    ap.add_argument("-o", "--out", default="1688_offers.xlsx", help=".xlsx / .csv / .json")
    a = ap.parse_args()
    kws = a.keywords + (load_keywords(a.file) if a.file else [])
    if not kws:
        ap.error("give at least one keyword or --file")
    save(search(kws, pages=a.pages, workers=a.workers, delay=a.delay, proxy=a.proxy,
                lang=a.lang, currency=a.currency, min_price=a.min_price,
                max_price=a.max_price, max_moq=a.max_moq), a.out)


if __name__ == "__main__":
    cli()
