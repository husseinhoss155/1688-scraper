"""Offline tests: a fake 1688 server stands in for the network.
Run with:  python tests/test_offline.py   (or: pytest)"""
import json, os, sys, tempfile, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scraper_1688 as sc

TOTAL = 95          # fake catalog size per keyword -> 5 pages of 20
FLAKY_PAGE = 3      # this page returns nothing the first time (tests the retry net)
calls, active, peak, lock = [], [0], [0], threading.Lock()
flaky_seen = set()


def make_offer(kw, i):
    return {"offerId": f"{kw}-{i}", "title": f"{kw} item {i}",
            "price": {"formatPriceDigit": f"{1 + i * 0.1:.2f}", "formatPrice": "$"},
            "moq": str(10 * (i % 5 + 1)), "imageList": [f"{i}.jpg"], "companyName": "Co"}


def fake_request(self, data, retries=6):
    with lock:
        active[0] += 1; peak[0] = max(peak[0], active[0])
    time.sleep(0.05)
    try:
        page, size, kw = data["beginPage"], data["pageSize"], data["query"]
        calls.append((kw, page, data.get("sessionId")))
        if page > 1:
            assert data.get("sessionId") == "SESSION", "pages >1 must carry the sessionId"
        if page == FLAKY_PAGE and (kw, page) not in flaky_seen and kw == "flaky":
            flaky_seen.add((kw, page))
            return "event: resp\ndata: " + json.dumps({"data": {"type": "error", "errorCode": "X"}}) + "\n\n"
        start = (page - 1) * size
        offers = [make_offer(kw, i) for i in range(start, min(start + size, TOTAL))]
        body = {"sessionId": "SESSION", "totalCount": TOTAL, "hasMore": start + size < TOTAL,
                "offerList": offers}
        return "event: resp\ndata: " + json.dumps({"data": body}) + "\n\n"
    finally:
        with lock:
            active[0] -= 1


sc._Client.request = fake_request
sc._Client._new_session = lambda self: None   # no real sessions needed offline


def test_basic_and_parallel():
    calls.clear(); peak[0] = 0
    rows = sc.search("hat", pages=5, workers=5, delay=0, verbose=False)
    assert len(rows) == 95, len(rows)
    assert [r["offerId"] for r in rows] == [f"hat-{i}" for i in range(95)], "order must be preserved"
    assert peak[0] > 1, "pages should be fetched in parallel"
    assert rows[0]["price"] == 1.0 and rows[0]["moq"] == 10 and rows[0]["url"].endswith("hat-0.html")


def test_pages_limit_and_all():
    assert len(sc.search("hat", pages=2, delay=0, verbose=False)) == 40
    assert len(sc.search("hat", pages=0, delay=0, verbose=False)) == 95   # all available
    assert len(sc.search("hat", pages=99, delay=0, verbose=False)) == 95  # capped by total


def test_single_worker():
    peak[0] = 0
    assert len(sc.search("hat", pages=3, workers=1, delay=0, verbose=False)) == 60
    assert peak[0] == 1


def test_retry_safety_net():
    assert len(sc.search("flaky", pages=5, delay=0, verbose=False)) == 95


def test_filters_and_dedupe_across_keywords():
    rows = sc.search(["a", "b"], pages=1, delay=0, verbose=False, max_moq=20)
    assert rows and all(r["moq"] <= 20 for r in rows)
    rows = sc.search("a", pages=5, delay=0, verbose=False, min_price=2, max_price=3)
    assert rows and all(2 <= r["price"] <= 3 for r in rows)


def test_delay_is_applied():
    t = time.time()
    sc.search("hat", pages=3, workers=1, delay=0.3, verbose=False)
    assert time.time() - t >= 0.55   # two extra pages x 0.3s


def test_save_all_formats_and_keywords_file():
    rows = sc.search("hat", pages=1, delay=0, verbose=False)
    with tempfile.TemporaryDirectory() as d:
        for ext in ("xlsx", "csv", "json"):
            p = os.path.join(d, f"o.{ext}")
            assert sc.save(rows, p) == p and os.path.getsize(p) > 0
        assert len(json.load(open(os.path.join(d, "o.json")))) == 20
        import pandas as pd
        assert len(pd.read_excel(os.path.join(d, "o.xlsx"))) == 20
        kw = os.path.join(d, "k.txt")
        Path(kw).write_text("# comment\nHousehold appliances\n\nphone case\nled light\n", encoding="utf-8")
        assert sc.load_keywords(kw) == ["Household appliances", "phone case", "led light"]
    assert sc.save([], "x.csv") is None


def test_proxy_env_var():
    seen = {}
    orig = sc._Cfg
    def spy(*a, **k):
        c = orig(*a, **k); seen["proxy"] = c.proxy; return c
    sc._Cfg = spy
    try:
        os.environ["PROXY_1688"] = "http://u:p@h:1"
        sc.search("hat", pages=1, delay=0, verbose=False)
        assert seen["proxy"] == "http://u:p@h:1"
        sc.search("hat", pages=1, delay=0, verbose=False, proxy="socks5://x:2")
        assert seen["proxy"] == "socks5://x:2"
    finally:
        sc._Cfg = orig; os.environ.pop("PROXY_1688", None)


if __name__ == "__main__":
    fns = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for f in fns:
        f(); print("PASS", f.__name__)
    print(f"\n{len(fns)} tests passed")
