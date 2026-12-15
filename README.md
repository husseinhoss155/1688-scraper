<h1 align="center">🛒 1688 Scraper</h1>
<p align="center"><b>Scrape 1688 Global product search results in one line of Python.</b><br>
No browser. No API key. Proxy optional. Excel / CSV / JSON out.</p>

<p align="center"><sub>1688 爬虫 · 阿里巴巴 1688 商品搜索抓取 · Python 导出 Excel / CSV / JSON</sub></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.9%2B-blue" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT">
  <img src="https://img.shields.io/badge/browser-not%20needed-brightgreen" alt="No browser">
  <a href="https://www.paypal.me/husseinhoss155"><img src="https://img.shields.io/badge/Tip%20me-PayPal-00457C?logo=paypal&logoColor=white" alt="Tip via PayPal"></a>
  <a href="https://pypi.org/project/1688/"><img src="https://img.shields.io/pypi/v/1688" alt="PyPI version"></a>
</p>

```python
from scraper_1688 import search, save

offers = search("Household appliances", pages=5)   # 100 products in seconds
save(offers, "appliances.xlsx")
```

That's it. 👆 Every offer comes back with title, price, MOQ, supplier, images, services and the product link.

<p align="center"><img src="https://raw.githubusercontent.com/husseinhoss155/1688-scraper/main/assets/demo.gif" alt="Search, save, open in Excel" width="800"></p>

## ✨ Why this 1688 scraper
- **Function, not framework.** `import`, call, done. A CLI exists too, but you don't need it.
- **Fast.** 5 parallel workers by default (`workers=`), polite 0.5 s delay (`delay=`). Both optional.
- **No browser, no Selenium, no API key.** Pure HTTP with Chrome TLS fingerprint ([curl_cffi](https://github.com/lexiforest/curl_cffi)).
- **Proxy optional**, HTTP or SOCKS5, one argument or one environment variable.
- **Filters built in:** `min_price`, `max_price`, `max_moq`.
- **Clean data:** prices and MOQ are real numbers, so sort and filter them straight away.
- **Self-healing:** retries, fresh sessions on network errors, and a safety net that re-fetches pages that came back empty.

## 📦 Install
```bash
git clone https://github.com/husseinhoss155/1688-scraper.git
cd 1688-scraper
pip install -r requirements.txt
```
or from PyPI: `pip install 1688` (then `from scraper_1688 import search, save`)

## 🚀 Scrape 1688 products to Excel, CSV or JSON

```python
from scraper_1688 import search, save, load_keywords

# one keyword
offers = search("phone case")

# many keywords (from a list or a text file), more pages, only cheap low-MOQ offers
offers = search(load_keywords("keywords.txt"), pages=10, max_price=5, max_moq=100)

# everything available for a keyword (1688 caps results at about 2,000)
offers = search("led light", pages=0)

save(offers, "result.xlsx")     # or .csv / .json
```

Prefer the terminal?
```bash
python scraper_1688.py "phone case" -p 10 -o phone_cases.xlsx
python scraper_1688.py -f keywords.txt --max-price 5 -o cheap.csv
```

### All options of `search()`
| Argument | Default | What it does |
|---|---|---|
| `keywords` | required | a keyword or a list of keywords |
| `pages` | `5` | pages per keyword, 20 offers each. `0` = everything available |
| `workers` | `5` | parallel requests |
| `delay` | `0.5` | seconds each worker waits before a request |
| `proxy` | `None` | `"http://user:pass@host:port"` or `"socks5://host:port"` |
| `lang` | `"en"` | language of titles |
| `currency` | `"USD"` | price currency |
| `min_price`, `max_price` | `None` | price filter (in `currency`) |
| `max_moq` | `None` | keep offers with minimum order quantity up to this |
| `verbose` | `True` | print progress |

## 🔒 Using a proxy (optional)
You don't need one for small runs. For big runs, or if you get blocked, add one:

```python
# 1) as an argument
search("phone case", proxy="http://user:pass@host:port")
search("phone case", proxy="socks5://user:pass@host:port")
```
```bash
# 2) or once as an environment variable, then no code change is needed
export PROXY_1688="http://user:pass@host:port"          # macOS / Linux
$env:PROXY_1688="http://user:pass@host:port"            # Windows PowerShell
set PROXY_1688=http://user:pass@host:port               # Windows cmd

# 3) or on the command line
python scraper_1688.py "phone case" --proxy http://user:pass@host:port
```
Tips: rotating residential proxies work best with higher `workers`. If you see token errors with a rotating proxy, try a sticky-session proxy. Lower `workers` and raise `delay` if you get blocked.

## 📊 What you get: 1688 product data fields
`keyword, offerId, title, price, currency, price_text, price_cny, moq, company, loginId, memberId, image, all_images, services, certifications, url`

## 🧪 Tests
```bash
python tests/test_offline.py
```
The tests run against a fake server, so they need no internet.

## ⚠️ Notes
- Be polite with the request rate. Don't hammer the site.
- Unofficial tool for research and educational use. You are responsible for following 1688's terms and the laws that apply to you.
- If it stops working, the site probably changed its API. Open an issue and I'll look at it.

## 📝 Article
[Scrape 1688 product search in one line of Python](https://dev.to/al_husseinelabeedy_2869/scrape-1688-product-search-in-one-line-of-python-no-browser-no-api-key-180m)

## ☕ Support
If this saved you time, a tip keeps it maintained:

**[💸 paypal.me/husseinhoss155](https://www.paypal.me/husseinhoss155)**  and a ⭐ on the repo helps a lot.

## 💼 Need something custom?
I build scrapers and automation for hire: anti-bot sites, marketplaces, monitoring, data pipelines.
Find me on **Freelancer.com: [husseinhoss](https://www.freelancer.com/u/husseinhoss)**
