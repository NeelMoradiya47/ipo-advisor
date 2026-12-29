"""Builds report.html: one self-contained page, readable on a phone, light and dark."""
from html import escape as e

from scoring import VERDICTS, market_summary

ICON = {"good": "✔", "warn": "!", "bad": "✕", "info": "i"}
TONE = {"APPLY": "good", "RISKY": "warn", "AVOID": "bad"}
EARLY_LABEL = {"APPLY": "On track", "RISKY": "Undecided", "AVOID": "Weak so far"}
PART_LABELS = [("gmp", "Grey market", "weight_gmp"), ("subscription", "Subscription", "weight_subscription"),
               ("fundamentals", "Fundamentals", "weight_fundamentals"), ("market", "Market mood", "weight_market")]

CSS = """
:root{
  /* Layout: one reading column; closing-day verdict cards first, reference tables after. */
  --bg:#f3f4f8; --surface:#ffffff; --ink:#151a2e; --muted:#5a6079; --line:#dde0ea;
  --accent:#2946c9; --track:#e6e8f0;
  --good:#0aac23; --good-ink:#006c10; --warn:#fbb315; --warn-ink:#7a5300; --bad:#dc3c3d; --bad-ink:#b42324;
  --display:"Archivo","Segoe UI",system-ui,sans-serif; --body:"IBM Plex Sans","Segoe UI",system-ui,sans-serif;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    color-scheme:dark;
    --bg:#0f1117; --surface:#181b25; --ink:#eceef6; --muted:#a3a9be; --line:#2b3042;
    --accent:#8fa5ff; --track:#262b3b;
    --good-ink:#53c556; --warn-ink:#fbb315; --bad-ink:#ff8b86;
  }
}
:root[data-theme="dark"]{
  color-scheme:dark;
  --bg:#0f1117; --surface:#181b25; --ink:#eceef6; --muted:#a3a9be; --line:#2b3042;
  --accent:#8fa5ff; --track:#262b3b;
  --good-ink:#53c556; --warn-ink:#fbb315; --bad-ink:#ff8b86;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 var(--body);font-variant-numeric:tabular-nums}
main{max-width:940px;margin:0 auto;padding:28px 16px 56px;display:flex;flex-direction:column;gap:34px}
h1,h2,h3{font-family:var(--display);text-wrap:balance;margin:0;line-height:1.2}
h1{font-size:30px;font-weight:800;letter-spacing:-.01em}
h2{font-size:20px;font-weight:700}
h3{font-size:19px;font-weight:700}
p{margin:0}
a{color:var(--accent)}
a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.muted{color:var(--muted)}
.small{font-size:14px}
.top{display:flex;flex-direction:column;gap:10px}
.stamp{color:var(--muted);font-size:14px}
.headline{font-size:19px;max-width:65ch}
section{display:flex;flex-direction:column;gap:14px}
.lede{color:var(--muted);max-width:65ch;font-size:15px}
.strip{display:flex;flex-wrap:wrap;gap:10px 26px;background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.strip div{display:flex;flex-direction:column}
.strip span{color:var(--muted);font-size:13px}
.strip b{font-family:var(--display);font-size:17px}
.strip .mood{flex-basis:100%;flex-direction:row;gap:8px;align-items:center;font-size:15px}
.card{background:var(--surface);border:1px solid var(--line);border-left:5px solid var(--line);border-radius:10px;padding:18px;display:flex;flex-direction:column;gap:16px}
.card.good{border-left-color:var(--good)} .card.warn{border-left-color:var(--warn)} .card.bad{border-left-color:var(--bad)}
.head{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:flex-start}
.rank{font-family:var(--display);font-weight:800;font-size:15px;min-width:34px;height:34px;border-radius:50%;border:2px solid var(--ink);display:grid;place-items:center}
.title{flex:1 1 220px;min-width:0;display:flex;flex-direction:column;gap:2px}
.pill{display:inline-flex;align-items:center;gap:7px;font-family:var(--display);font-weight:700;font-size:15px;padding:5px 12px;border-radius:999px;border:1.5px solid currentColor;white-space:nowrap}
.pill i{font-style:normal;font-weight:800}
.pill.good{color:var(--good-ink)} .pill.warn{color:var(--warn-ink)} .pill.bad{color:var(--bad-ink)} .pill.info{color:var(--muted)}
.pill.sm{font-size:13px;padding:2px 9px}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px 18px;margin:0}
.facts div{display:flex;flex-direction:column}
.facts dt{color:var(--muted);font-size:13px}
.facts dd{margin:0;font-weight:600}
.facts dd small{font-weight:400;color:var(--muted);font-size:13px}
.facts .key dd{font-family:var(--display);font-weight:800;font-size:24px;line-height:1.15}
.facts .key dd small{display:block;font-family:var(--body)}
.split{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px 28px}
.block{display:flex;flex-direction:column;gap:8px;min-width:0}
.block h4{margin:0;font:600 13px var(--body);color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.total{font-family:var(--display);font-weight:800;font-size:30px;line-height:1}
.total small{font-size:15px;font-weight:600;color:var(--muted)}
.bar{display:grid;grid-template-columns:104px 1fr 56px;gap:10px;align-items:center;font-size:14px}
.bar .t{height:8px;border-radius:4px;background:var(--track);overflow:hidden}
.bar .f{display:block;height:100%;border-radius:4px;background:var(--accent)}
.bar .v{text-align:right;color:var(--muted)}
ul.why,ul.gates{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px}
ul.why li,ul.gates li{display:grid;grid-template-columns:20px 1fr;gap:8px;font-size:15px}
ul.why i,ul.gates i{font-style:normal;font-weight:800;text-align:center}
li.good i{color:var(--good-ink)} li.warn i{color:var(--warn-ink)} li.bad i{color:var(--bad-ink)} li.info i{color:var(--muted)}
.empty{background:var(--surface);border:1px dashed var(--line);border-radius:10px;padding:16px;color:var(--muted)}
.scroll{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:14.5px}
th,td{padding:9px 12px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}
th{font-weight:600;color:var(--muted);font-size:13px}
tr:last-child td{border-bottom:0}
td.n,th.n{text-align:right}
.up{color:var(--good-ink);font-weight:600} .down{color:var(--bad-ink);font-weight:600}
dl.gloss{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:14px 26px;margin:0}
dl.gloss dt{font-weight:600}
dl.gloss dd{margin:0;color:var(--muted);font-size:15px}
.notes{border:1px solid var(--warn);border-radius:10px;padding:12px 16px;font-size:15px}
footer{color:var(--muted);font-size:13.5px;max-width:70ch;display:flex;flex-direction:column;gap:8px}
@media (max-width:480px){h1{font-size:25px}.bar{grid-template-columns:92px 1fr 50px}}
"""


# ---------- formatting ----------

def rupees(v, decimals=0):
    return "n/a" if v is None else f"₹{v:,.{decimals}f}"


def times(v):
    return "n/a" if v is None else f"{v:,.2f}x"


def pct(v, signed=True):
    if v is None:
        return "n/a"
    return f"{v:+.1f}%" if signed else f"{v:.1f}%"


def day(d):
    return d.strftime("%d %b").lstrip("0") if d else "n/a"


def pill(tone, label, small=False):
    return (f'<span class="pill {tone}{" sm" if small else ""}">'
            f'<i aria-hidden="true">{ICON[tone]}</i>{e(label)}</span>')


def gain_cell(v):
    if v is None:
        return '<td class="n">n/a</td>'
    return f'<td class="n {"up" if v > 0 else "down" if v < 0 else ""}">{v:+.2f}%</td>'


def name_link(ipo):
    name = e(ipo["name"])
    url = ipo.get("url") or ""
    return f'<a href="{e(url)}">{name}</a>' if url.startswith("https://") else name


# ---------- pieces ----------

def card(ipo, rank, settings):
    res, sub = ipo["result"], ipo.get("sub") or {}
    final = ipo.get("final")
    tone = TONE[res["verdict"]]
    label = VERDICTS[res["verdict"]] if final else EARLY_LABEL[res["verdict"]]
    price, lot, gmp_abs = ipo.get("price"), ipo.get("lot"), ipo.get("gmp_abs")
    when = "Closes today" if final else f"Closes {day(ipo['close'])}, final verdict that day at 2:30 PM"
    facts = [
        ("GMP %", pct(ipo.get("gmp_pct")), "expected listing gain"),
        ("Issue price", rupees(price), ""),
        ("Minimum investment", rupees(price * lot) if price and lot else "n/a",
         f"{lot:,.0f} shares" if lot else ""),
        ("GMP in rupees", rupees(gmp_abs, 2 if gmp_abs and gmp_abs % 1 else 0),
         f"peak {rupees(ipo.get('max_gmp'), 2 if ipo.get('max_gmp') and ipo['max_gmp'] % 1 else 0)}" if ipo.get("max_gmp") else ""),
        ("Gain per lot at that premium", rupees(gmp_abs * lot) if gmp_abs is not None and lot else "n/a",
         "if allotted, not assured"),
        ("Subscribed overall", times(sub.get("total") if sub.get("total") is not None else ipo.get("sub_total")), ""),
        ("Institutions (QIB)", times(sub.get("qib")), ""),
        ("Big investors (NII)", times(sub.get("nii")), ""),
        ("Retail", times(sub.get("retail")), ""),
        ("P/E", f"{ipo['pe']:g}" if ipo.get("pe") else "n/a", ""),
        ("Issue size", f"{rupees(ipo.get('size_cr'))} Cr" if ipo.get("size_cr") else "n/a",
         ipo.get("issue_type") or ""),
    ]
    facts_html = "".join(
        f"<div{' class=\"key\"' if k == 'GMP %' else ''}><dt>{e(k)}</dt><dd>{e(v)}{f' <small>{e(s)}</small>' if s else ''}</dd></div>"
        for k, v, s in facts)
    bars = "".join(
        f'<div class="bar"><span>{e(lbl)}</span><span class="t"><span class="f" '
        f'style="width:{max(0, min(100, 100 * res["parts"][key] / settings[w])):.0f}%"></span></span>'
        f'<span class="v">{res["parts"][key]:g} / {settings[w]}</span></div>'
        for key, lbl, w in PART_LABELS)
    why = "".join(f'<li class="{t}"><i aria-hidden="true">{ICON[t]}</i><span>{e(text)}</span></li>'
                  for t, text in res["reasons"])
    gates = "".join(
        f'<li class="{"good" if g["ok"] else "bad"}"><i aria-hidden="true">{ICON["good" if g["ok"] else "bad"]}</i>'
        f'<span>{e(g["label"])}{"" if g["ok"] else " (not met)"}</span></li>' for g in res["gates"])
    trail = ipo.get("gmp_trail") or []
    trail_html = ""
    if len(trail) >= 2:
        trail_html = ('<p class="small muted">Premium by day: '
                      + " → ".join(f"{e(d)} ₹{v:g}" for d, v in trail[-6:]) + "</p>")
    nse_line = ("Issue price and closing date match NSE's official record."
                if ipo.get("nse_checked") else "Not found on NSE's open-issue list, so price and dates are unverified.")
    src = (f'<p class="small muted">{e(nse_line)} Subscription from {e(sub.get("source") or "InvestorGain")}, '
           f'as on {e(sub.get("as_on") or "n/a")}. GMP from InvestorGain (unofficial), updated {e(ipo.get("gmp_updated") or "n/a")}.</p>')
    return f"""
<article class="card {tone}">
  <div class="head">
    <span class="rank" title="Rank">{rank}</span>
    <div class="title"><h3>{name_link(ipo)}</h3><span class="small muted">{e(when)} · Lists {day(ipo.get('listing'))}</span></div>
    {pill(tone, label)}
  </div>
  <dl class="facts">{facts_html}</dl>
  <div class="split">
    <div class="block"><h4>Score</h4><div class="total">{res['score']}<small> / 100</small></div>{bars}</div>
    <div class="block"><h4>Why</h4><ul class="why">{why}</ul>{trail_html}</div>
    <div class="block"><h4>{'Safety checks for Apply' if final else 'Safety checks so far'}</h4><ul class="gates">{gates}</ul></div>
  </div>
  {src}
</article>"""


def table(headers, rows):
    head = "".join(f'<th class="{"n" if right else ""}">{e(h)}</th>' for h, right in headers)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def glance(data):
    """Every open IPO in one table, GMP % first, so the page answers at a glance."""
    rows = []
    for i in data["closing_today"] + data["open_later"]:
        res, sub = i["result"], i.get("sub") or {}
        label = VERDICTS[res["verdict"]] if i.get("final") else EARLY_LABEL[res["verdict"]]
        gmp = i.get("gmp_pct")
        cls = "up" if gmp and gmp > 0 else "down" if gmp is not None and gmp <= 0 else ""
        rows.append(f"<tr><td>{name_link(i)}</td><td>{'Today' if i.get('final') else day(i['close'])}</td>"
                    f"<td class='n {cls}'>{pct(gmp)}</td>"
                    f"<td class='n'>{rupees(i.get('gmp_abs'), 2 if i.get('gmp_abs') and i['gmp_abs'] % 1 else 0)}</td>"
                    f"<td class='n'>{times(sub.get('total') if sub.get('total') is not None else i.get('sub_total'))}</td>"
                    f"<td class='n'>{times(sub.get('qib'))}</td><td class='n'>{res['score']}</td>"
                    f"<td>{pill(TONE[res['verdict']], label, small=True)}</td></tr>")
    if not rows:
        return ""
    return table([("Open IPO", 0), ("Closes", 0), ("GMP %", 1), ("GMP ₹", 1), ("Subscribed", 1),
                  ("QIB", 1), ("Score", 1), ("Verdict", 0)], rows)


def headline(data):
    closing, later = data["closing_today"], data["open_later"]
    if not data["have_gmp"]:
        return "Grey market data could not be read, so no verdict is given today. Try again in a few minutes."
    if closing:
        picks = [i["name"] for i in closing if i["result"]["verdict"] == "APPLY"]
        n = len(closing)
        lead = f"{n} mainboard IPO{'s' if n > 1 else ''} close{'' if n > 1 else 's'} today. "
        if picks:
            return lead + "Apply to: " + ", ".join(picks) + "."
        return lead + "None passes all safety checks. Skip today."
    if later:
        first = min(i["close"] for i in later)
        names = [i["name"] for i in later if i["close"] == first]
        return (f"No mainboard IPO closes today. Next closing day is {day(first)}: {', '.join(names)}. "
                "The view below is preliminary.")
    return "No mainboard IPO is open right now."


def market_strip(m):
    if not m:
        return ""
    tone, text = market_summary(m)
    cells = []
    if m.get("nifty") is not None:
        cells.append(("Nifty 50", f"{m['nifty']:,.0f}", f"{pct(m.get('nifty_day_pct'))} today"))
    if m.get("nifty_30d_pct") is not None:
        cells.append(("Nifty, last 30 days", pct(m["nifty_30d_pct"]), ""))
    if m.get("vix") is not None:
        cells.append(("India VIX (fear gauge)", f"{m['vix']:.1f}", "below 14 is calm"))
    if m.get("recent_count"):
        cells.append((f"Last {m['recent_count']} mainboard listings",
                      f"{m['recent_positive']} listed with a gain", f"average {pct(m['recent_avg_gain'])}"))
    body = "".join(f"<div><span>{e(a)}</span><b>{e(b)}</b><span>{e(c)}</span></div>" for a, b, c in cells)
    return (f'<div class="strip">{body}<div class="mood">{pill(tone, "Market", small=True)}'
            f'<span>{e(text)}</span></div></div>')


def render(data):
    s = data["settings"]
    now = data["now"]
    parts = []

    # Closing today
    closing = data["closing_today"]
    if closing:
        cards = "".join(card(i, n, s) for n, i in enumerate(closing, 1))
        parts.append(f"""<section><h2>Closing today: final verdict</h2>
<p class="lede">Ranked best first. Apply only to the ones marked Apply, before your broker's cut-off (usually 4 to 5 PM), and approve the UPI mandate the same day.</p>{cards}</section>""")
    else:
        parts.append('<section><h2>Closing today: final verdict</h2>'
                     '<div class="empty">No mainboard IPO closes today, so there is nothing to apply for.</div></section>')

    # Open, closing later
    if data["open_later"]:
        cards = "".join(card(i, n, s) for n, i in enumerate(data["open_later"], 1))
        parts.append(f"""<section><h2>Open now, closing later</h2>
<p class="lede">Preliminary view only. Wait for the closing day: institutions bid late and the grey market premium can change a lot.</p>{cards}</section>""")

    # Upcoming
    if data["upcoming"]:
        rows = [f"<tr><td>{name_link(i)}</td><td>{day(i['open'])}</td><td>{day(i['close'])}</td>"
                f"<td class='n'>{rupees(i.get('price'))}</td><td class='n'>{pct(i.get('gmp_pct'))}</td>"
                f"<td class='n'>{rupees(i.get('size_cr'))} Cr</td></tr>" for i in data["upcoming"]]
        parts.append("<section><h2>Opening soon</h2>" + table(
            [("IPO", 0), ("Opens", 0), ("Closes", 0), ("Price", 1), ("GMP %", 1), ("Size", 1)], rows)
            + "</section>")

    # Closed, waiting to list
    if data["closed"]:
        rows = []
        for i in data["closed"]:
            f = i.get("recorded_final")
            verdict = pill(TONE[f["verdict"]], VERDICTS[f["verdict"]], small=True) if f else '<span class="muted">not rated</span>'
            rows.append(f"<tr><td>{name_link(i)}</td><td>{day(i['close'])}</td><td>{day(i.get('listing'))}</td>"
                        f"<td>{verdict}</td><td class='n'>{pct(i.get('gmp_pct'))}</td>"
                        f"<td class='n'>{times(i.get('sub_total'))}</td></tr>")
        parts.append("<section><h2>Closed, waiting to list</h2>" + table(
            [("IPO", 0), ("Closed", 0), ("Lists", 0), ("Verdict given", 0), ("GMP % now", 1), ("Subscribed", 1)], rows)
            + "</section>")

    # Recent listings with rule check
    if data["listed"]:
        rows, applied = [], []
        for i in data["listed"]:
            v = i["result"]["verdict"]
            if v == "APPLY":
                applied.append(i["list_gain_pct"])
            rows.append(f"<tr><td>{name_link(i)}</td><td>{day(i.get('listing'))}</td>"
                        f"<td class='n'>{pct(i.get('gmp_pct'))}</td><td class='n'>{times(i.get('sub_total'))}</td>"
                        f"<td>{pill(TONE[v], VERDICTS[v], small=True)}</td>{gain_cell(i['list_gain_pct'])}</tr>")
        skipped = [i["list_gain_pct"] for i in data["listed"] if i["result"]["verdict"] != "APPLY"]
        check = ""
        if applied:
            check = (f"The rules would have said Apply for {len(applied)} of these {len(data['listed'])}: "
                     f"{sum(1 for g in applied if g > 0)} listed with a gain, average {sum(applied) / len(applied):+.1f}%. ")
        if skipped:
            check += (f"Of the {len(skipped)} they would have skipped, {sum(1 for g in skipped if g <= 0)} "
                      f"listed flat or lower, average {sum(skipped) / len(skipped):+.1f}%.")
        parts.append(f"""<section><h2>Recent listings and rule check</h2>
<p class="lede">{e(check)} This check uses the final premium and final subscription, which are a little better than what is known at 2:30 PM on closing day.</p>"""
                     + table([("IPO", 0), ("Listed", 0), ("GMP % before listing", 1), ("Subscribed", 1),
                              ("Rules say", 0), ("Listing gain", 1)], rows) + "</section>")

    # Own track record
    if data["track"]:
        rows = [f"<tr><td>{e(t['name'])}</td><td>{e(t['at'])}</td>"
                f"<td>{pill(TONE[t['verdict']], VERDICTS[t['verdict']], small=True)}</td>"
                f"<td class='n'>{t['score']}</td>{gain_cell(t['gain_pct'])}</tr>" for t in data["track"][:30]]
        parts.append("<section><h2>This tool's own record</h2>"
                     '<p class="lede">Verdicts it actually gave on closing day, against how the IPO then listed.</p>'
                     + table([("IPO", 0), ("Verdict given at", 0), ("Verdict", 0), ("Score", 1), ("Listing gain", 1)], rows)
                     + "</section>")

    notes = ""
    if data["notes"]:
        notes = ('<div class="notes"><b>Some data was missing in this run.</b> '
                 + " ".join(e(n) for n in data["notes"]) + "</div>")
    skipped_note = ""
    if data["skipped"]:
        skipped_note = "<p>Left out because they are trusts, not company IPOs: " + e(", ".join(data["skipped"])) + ".</p>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>IPO advisor</title>
<meta name="claude:search" content="Daily report on Indian mainboard IPOs. It ranks the IPOs that close today and gives each an Apply, Risky or Avoid verdict based on grey market premium, subscription demand, fundamentals and market mood. Also lists open, upcoming and recently listed IPOs. An IPO screener and listing gain tracker.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;700;800&amp;family=IBM+Plex+Sans:wght@400;600&amp;display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>
<main>
  <div class="top">
    <h1>IPO advisor</h1>
    <span class="stamp">Mainboard IPOs · data fetched {now.strftime('%A, %d %b %Y, %I:%M %p').replace(' 0', ' ')} IST · {e(data.get('schedule_note') or '')}</span>
    <p class="headline">{e(headline(data))}</p>
    {glance(data)}
    {market_strip(data['market'])}
    {notes}
  </div>
  {''.join(parts)}
  <section><h2>How to read this</h2>
  <dl class="gloss">
    <div><dt>Verdict</dt><dd>Apply means every safety check passed. Risky means some passed: a gain is possible but so is a loss. Avoid means the signs point to a flat or negative listing.</dd></div>
    <div><dt>Grey market premium (GMP)</dt><dd>What unofficial traders pay above the issue price before listing. A premium of 10% suggests a listing about 10% higher. It is unofficial and can be wrong or manipulated.</dd></div>
    <div><dt>Subscription</dt><dd>How many times the shares on offer were bid for. 20x means bids for 20 times the shares available. Higher demand usually means a better listing, and a lower chance of allotment.</dd></div>
    <div><dt>QIB, NII, Retail</dt><dd>QIB are institutions such as mutual funds. NII are wealthy individuals bidding above ₹2 lakh. Retail is everyone bidding up to ₹2 lakh. Strong QIB demand is the most trusted sign.</dd></div>
    <div><dt>Fresh issue and offer for sale</dt><dd>Fresh issue money goes to the company. In an offer for sale, existing owners sell their shares and take the money.</dd></div>
    <div><dt>P/E</dt><dd>Price divided by yearly profit per share. A very high number means the IPO is priced expensively.</dd></div>
  </dl></section>
  <footer>
    {skipped_note}
    <p>Sources: InvestorGain (grey market premium, price, listing results), NSE India (live subscription, issue type, Nifty, VIX), Chittorgarh (subscription by category).</p>
    <p>This report is a rule-based screen for listing-day gains only. It is not investment advice and cannot guarantee a profit. Grey market figures are unofficial. Apply only with money you can keep blocked for a week and can afford to see fall.</p>
  </footer>
</main>
</body>
</html>
"""
