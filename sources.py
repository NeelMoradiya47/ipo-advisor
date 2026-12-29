"""Fetches mainboard IPO data from public web pages.

Three sources, each independent so one failing does not stop the others:
  - InvestorGain  : grey market premium (GMP), price, lot size, P/E, dates, listing result
  - NSE India     : official live subscription by investor category, issue type, Nifty and VIX
  - Chittorgarh   : subscription by investor category (backup, and for past IPOs)

None of these are official APIs. If a site changes its layout the matching
function here is the only place that needs fixing.
"""
import datetime as dt
import difflib
import html
import re
import time

import requests

TIMEOUT = 25
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


# ---------- small helpers ----------

def now_ist():
    """Current Indian time, whatever the clock of the machine running this is set to."""
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    return dt.datetime.now(ist).replace(tzinfo=None)


def clean(value):
    """Turn an HTML fragment into plain text."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(str(value)))).strip()


def num(value):
    """First number in a string such as '₹435.00 Cr', '0.33x', '1,600'. None if there is none."""
    if isinstance(value, (int, float)):
        return float(value)
    m = re.search(r"-?\d+(?:\.\d+)?", clean(value).replace(",", ""))
    return float(m.group(0)) if m else None


def parse_date(value):
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


_DROP = {"ltd", "limited", "ipo", "the", "pvt", "private"}


def norm_name(name):
    """Company name reduced to comparable words: 'Oswal Cables Ltd.' -> 'oswal cables'."""
    words = re.sub(r"[^a-z0-9]+", " ", clean(name).lower().replace("&", " and ")).split()
    return " ".join(w for w in words if w not in _DROP)


def match_name(name, table):
    """Find `name` in a dict keyed by norm_name. Exact first, then a close spelling."""
    key = norm_name(name)
    if key in table:
        return table[key]
    for other in table:
        if other.startswith(key + " ") or key.startswith(other + " "):
            return table[other]
    close = difflib.get_close_matches(key, list(table), n=1, cutoff=0.85)
    return table[close[0]] if close else None


def financial_year(day):
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


# ---------- InvestorGain: grey market premium ----------

def fetch_gmp(today):
    """Mainboard IPOs of roughly the last three weeks plus open and upcoming ones."""
    url = ("https://webnodejs.investorgain.com/cloud/v2/report/data-read/331/1/"
           f"{today.month}/{today.year}/{financial_year(today)}/0/ipo"
           f"?search=&v={int(time.time() / 900)}")
    r = requests.get(url, headers={**HEADERS, "Referer": "https://www.investorgain.com/"},
                     timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for row in r.json().get("reportTableData", []):
        name = clean(row.get("~ipo_name"))
        if not name:
            continue
        price_key = next((k for k in row if k.startswith("Price")), None)
        price = num(row.get(price_key)) if price_key else None
        gmp_pct = num(row.get("~gmp_percent_calc"))
        listed = re.search(r"L@\s*([\d.,]+)\s*\(\s*(-?[\d.]+)\s*%\)", clean(row.get("Name")))
        path = str(row.get("~urlrewrite_folder_name") or "")
        out.append({
            "id": str(row.get("~id")),
            "name": name,
            "status_code": clean(row.get("~ipo_status1")),
            "price": price,
            "lot": num(row.get("Lot")),
            "size_cr": num(row.get("IPO Size")),
            "pe": num(row.get("~P/E")),
            "anchor": "✅" in str(row.get("Anchor")) if row.get("Anchor") else None,
            "gmp_pct": gmp_pct,
            "gmp_abs": round(price * gmp_pct / 100, 2) if price and gmp_pct is not None else None,
            "max_gmp": num(row.get("~max_gmp1")),
            "sub_total": num(row.get("Sub")),
            "open": parse_date(row.get("~Srt_Open")),
            "close": parse_date(row.get("~Srt_Close")),
            "listing": parse_date(row.get("~Str_Listing")),
            "gmp_updated": clean(row.get("Updated-On")),
            "list_price": num(listed.group(1)) if listed else None,
            "list_gain_pct": float(listed.group(2)) if listed else None,
            "url": "https://www.investorgain.com" + path if path.startswith("/") else "",
            "is_trust": bool(re.search(r"\b(invit|reit)\b", name, re.I)),
        })
    return out


# ---------- Chittorgarh: subscription by category ----------

def _chittorgarh_year(month, year, fy):
    url = ("https://webnodejs.chittorgarh.com/cloud/report/data-read/21/1/"
           f"{month}/{year}/{fy}/0/mainboard?search=&v={int(time.time() / 900)}")
    r = requests.get(url, headers={**HEADERS, "Referer": "https://www.chittorgarh.com/"},
                     timeout=TIMEOUT)
    r.raise_for_status()
    return r.json().get("reportTableData", [])


def fetch_subscription_table(today):
    """Subscription multiples for this year's mainboard IPOs, keyed by norm_name."""
    rows = _chittorgarh_year(today.month, today.year, financial_year(today))
    if today.month == 1:  # early January still needs December's IPOs
        last = dt.date(today.year - 1, 12, 31)
        try:
            rows += _chittorgarh_year(12, last.year, financial_year(last))
        except requests.RequestException:
            pass
    table = {}
    for row in rows:
        link = re.search(r">([^<]+)</a>", str(row.get("Company", "")))
        name = clean(link.group(1)) if link else clean(row.get("Company"))
        if not name:
            continue
        table.setdefault(norm_name(name), {
            "qib": num(row.get("QIB (x)")),
            "nii": num(row.get("NII (x)")),
            "bnii": num(row.get("bNII (x)")),
            "snii": num(row.get("sNII (x)")),
            "retail": num(row.get("Retail (x)")),
            "total": num(row.get("Total (x)")),
            "as_on": clean(row.get("Subscription as on")),
            "source": "Chittorgarh",
        })
    return table


# ---------- NSE India: official live figures ----------

class Nse:
    """One browser-like session; NSE needs the cookies its own page sets."""
    PAGE = "https://www.nseindia.com/market-data/all-upcoming-issues-ipo"

    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        self.s.get(self.PAGE, timeout=TIMEOUT)

    def _json(self, path):
        r = self.s.get("https://www.nseindia.com/api/" + path,
                       headers={"Referer": self.PAGE}, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()

    def current_issues(self):
        """Open mainboard issues keyed by norm_name: symbol and fresh issue vs offer for sale."""
        table = {}
        for row in self._json("ipo-current-issue"):
            if str(row.get("series", "")).upper() != "EQ":
                continue  # SME issues carry another series
            band = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", clean(row.get("issuePrice")).replace(",", ""))]
            try:
                close = dt.datetime.strptime(clean(row.get("issueEndDate")), "%d-%b-%Y").date()
            except ValueError:
                close = None
            table[norm_name(row.get("companyName"))] = {
                "symbol": row.get("symbol"),
                "issue_type": clean(row.get("issueType")),
                "price_high": max(band) if band else None,
                "close": close,
                "total": num(row.get("noOfTotalMeantcons")) or num(row.get("noOfTime")),
            }
        return table

    def category_subscription(self, symbol):
        """Times subscribed per investor category, BSE and NSE bids combined."""
        got = {}
        for row in self._json(f"ipo-active-category?symbol={symbol}").get("dataList", []):
            times = num(row.get("noOfTotalMeant"))
            sr = str(row.get("srNo") or "").strip()
            label = clean(row.get("category")).lower()
            key = {"1": "qib", "2": "nii", "2.1": "bnii", "2.2": "snii", "3": "retail"}.get(sr)
            if label.startswith("total"):
                key = "total"
            if key and times is not None and key not in got:
                got[key] = round(times, 2)
        if "qib" not in got and "retail" not in got:
            return None
        got["source"] = "NSE"
        got["as_on"] = now_ist().strftime("%d-%b-%Y %H:%M")
        return got

    def market(self):
        out = {}
        for row in self._json("allIndices").get("data", []):
            if row.get("index") == "NIFTY 50":
                out.update(nifty=num(row.get("last")), nifty_day_pct=num(row.get("percentChange")),
                           nifty_30d_pct=num(row.get("perChange30d")))
            elif row.get("index") == "INDIA VIX":
                out["vix"] = num(row.get("last"))
        return out
