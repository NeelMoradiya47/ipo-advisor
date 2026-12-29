"""Turns the collected numbers into a 0-100 score and an Apply / Risky / Avoid verdict.

The rules are deliberately cautious: an IPO gets "Apply" only when the grey
market, the subscription demand and the overall score all agree. Change the
numbers in SETTINGS to make the tool stricter or looser.
"""
import math

SETTINGS = {
    # Points available per signal group (sum = 100)
    "weight_gmp": 40,
    "weight_subscription": 30,
    "weight_fundamentals": 15,
    "weight_market": 15,

    # Safety gates. Every one must pass for an "Apply" verdict.
    "apply_min_score": 60,
    "apply_min_gmp_pct": 8.0,        # grey market premium as % of issue price
    "apply_min_gmp_held": 0.5,       # current GMP must be at least half of its peak
    "apply_min_total_sub": 10.0,     # whole issue subscribed at least this many times
    "apply_min_qib_sub": 3.0,        # institutional portion subscribed at least this many times

    # Below "Apply": still shown as "Risky" if it clears these, otherwise "Avoid".
    "risky_min_score": 45,
    "risky_min_gmp_pct": 4.0,
    "risky_min_total_sub": 3.0,
}

VERDICTS = {
    "APPLY": "Apply",
    "RISKY": "Risky",
    "AVOID": "Avoid",
}


def _interp(x, points):
    """Straight-line interpolation through (x, y) points; flat beyond the ends."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def _demand(times, full_at):
    """0..1 for a subscription multiple, on a log scale so 50x is not 10 times better than 5x."""
    if not times or times <= 0:
        return 0.0
    return min(1.0, math.log10(1 + times) / math.log10(1 + full_at))


def fmt_x(v):
    return "n/a" if v is None else f"{v:,.2f}x"


def score_ipo(ipo, market, final, settings=SETTINGS):
    """Score one IPO.

    final=True  -> closing-day verdict, all gates applied.
    final=False -> preliminary view: institutions bid mostly on the last day,
                   so subscription gates are not applied yet.
    Returns {score, parts, verdict, reasons, gates}; reasons are (tone, text)
    with tone in good / warn / bad / info.
    """
    s = settings
    reasons, parts, gates = [], {}, []
    sub = ipo.get("sub") or {}
    gmp_pct, gmp_abs, max_gmp = ipo.get("gmp_pct"), ipo.get("gmp_abs"), ipo.get("max_gmp")

    # --- 1. Grey market premium ---
    held = None
    if gmp_pct is None:
        parts["gmp"] = 0.0
        reasons.append(("bad", "Grey market premium is not available, so listing direction is unknown."))
    else:
        base = _interp(gmp_pct, [(0, 0), (5, 10), (10, 22), (20, 34), (30, 40)]) / 40
        factor = 1.0
        if max_gmp and max_gmp > 0 and gmp_abs is not None:
            held = min(1.0, max(0.0, gmp_abs / max_gmp))
            factor = 0.6 if held < 0.5 else 0.8 if held < 0.75 else 1.0
        parts["gmp"] = round(s["weight_gmp"] * base * factor, 1)
        if gmp_pct <= 0:
            reasons.append(("bad", "Grey market premium is zero: traders expect listing at or below the issue price."))
        elif gmp_pct < s["risky_min_gmp_pct"]:
            reasons.append(("bad", f"Grey market premium is only {gmp_pct:.1f}%, too thin to cover a weak listing day."))
        elif gmp_pct < s["apply_min_gmp_pct"]:
            reasons.append(("warn", f"Grey market premium is {gmp_pct:.1f}%, below the {s['apply_min_gmp_pct']:.0f}% safety line."))
        else:
            reasons.append(("good", f"Grey market points to a listing about {gmp_pct:.1f}% above the issue price."))
        if held is not None and held < 0.75 and max_gmp:
            tone = "bad" if held < s["apply_min_gmp_held"] else "warn"
            reasons.append((tone, f"Premium has fallen from a peak of ₹{max_gmp:g} to ₹{gmp_abs:g}. A falling premium often keeps falling."))

    # --- 2. Subscription demand ---
    qib, nii, retail, total = sub.get("qib"), sub.get("nii"), sub.get("retail"), sub.get("total")
    if total is None:
        total = ipo.get("sub_total")
    if qib is not None or nii is not None or retail is not None:
        frac = (15 * _demand(qib, 50) + 8 * _demand(nii, 50) + 4 * _demand(retail, 10)
                + 3 * _demand(total, 40)) / 30
    else:
        frac = _demand(total, 40)
    parts["subscription"] = round(s["weight_subscription"] * frac, 1)
    if total is None:
        reasons.append(("warn", "Subscription figures are not available."))
    elif final:
        if total >= 30:
            reasons.append(("good", f"Very strong demand: issue subscribed {fmt_x(total)}."))
        elif total >= s["apply_min_total_sub"]:
            reasons.append(("good", f"Healthy demand: issue subscribed {fmt_x(total)}."))
        elif total >= s["risky_min_total_sub"]:
            reasons.append(("warn", f"Moderate demand: issue subscribed {fmt_x(total)}."))
        else:
            reasons.append(("bad", f"Weak demand: issue subscribed only {fmt_x(total)}."))
        if qib is not None:
            if qib >= 20:
                reasons.append(("good", f"Institutions (QIB) bid {fmt_x(qib)}. Big funds want this issue."))
            elif qib < s["apply_min_qib_sub"]:
                reasons.append(("bad", f"Institutions (QIB) bid only {fmt_x(qib)}. Big funds are not interested."))
    else:
        reasons.append(("info", f"Subscribed {fmt_x(total)} so far. Institutions usually bid on the last day, so this number is early."))

    # --- 3. Fundamentals ---
    pts = 0.0
    issue_type = (ipo.get("issue_type") or "").lower()
    has_fresh, has_ofs = "fresh" in issue_type, "offer for sale" in issue_type
    if has_fresh and not has_ofs:
        pts += 5
        reasons.append(("good", "Entire issue is fresh capital going into the company."))
    elif has_fresh and has_ofs:
        pts += 3.5
    elif has_ofs:
        pts += 1
        reasons.append(("warn", "Pure offer for sale: existing owners are selling and the company gets no money."))
    else:
        pts += 2.5
    pe = ipo.get("pe")
    if pe is None or pe <= 0:
        pts += 1
        reasons.append(("warn", "P/E is not available or the company is loss-making."))
    elif pe <= 20:
        pts += 5
    elif pe <= 35:
        pts += 4
    elif pe <= 60:
        pts += 2.5
    else:
        pts += 1
        reasons.append(("warn", f"Expensive valuation: P/E of {pe:g}."))
    if ipo.get("anchor") is True:
        pts += 5
    elif ipo.get("anchor") is False:
        reasons.append(("warn", "No anchor investors took shares before the issue opened."))
    else:
        pts += 2.5
    parts["fundamentals"] = round(s["weight_fundamentals"] * pts / 15, 1)

    # --- 4. Market mood ---
    parts["market"] = round(s["weight_market"] * market_points(market) / 15, 1)

    score = round(sum(parts.values()))

    # --- Gates and verdict ---
    def gate(label, ok):
        gates.append({"label": label, "ok": bool(ok)})
        return bool(ok)

    g_gmp = gate(f"Grey market premium at least {s['apply_min_gmp_pct']:.0f}%",
                 gmp_pct is not None and gmp_pct >= s["apply_min_gmp_pct"])
    g_held = gate("Premium still at least half of its peak",
                  held is None or held >= s["apply_min_gmp_held"])
    if final:
        g_total = gate(f"Issue subscribed at least {s['apply_min_total_sub']:.0f}x",
                       total is not None and total >= s["apply_min_total_sub"])
        g_qib = gate(f"Institutions (QIB) subscribed at least {s['apply_min_qib_sub']:.0f}x",
                     qib is None or qib >= s["apply_min_qib_sub"])
        g_score = gate(f"Overall score at least {s['apply_min_score']}", score >= s["apply_min_score"])
        if g_gmp and g_held and g_total and g_qib and g_score:
            verdict = "APPLY"
        elif (score >= s["risky_min_score"] and gmp_pct is not None
              and gmp_pct >= s["risky_min_gmp_pct"] and (total or 0) >= s["risky_min_total_sub"]):
            verdict = "RISKY"
        else:
            verdict = "AVOID"
    else:
        if g_gmp and g_held:
            verdict = "APPLY"
        elif gmp_pct is not None and gmp_pct >= s["risky_min_gmp_pct"]:
            verdict = "RISKY"
        else:
            verdict = "AVOID"

    return {"score": score, "parts": parts, "verdict": verdict, "reasons": reasons, "gates": gates}


def market_points(market):
    """0..15 for the general market mood. Missing data counts as neutral."""
    m = market or {}
    pts = 0.0
    n30 = m.get("nifty_30d_pct")
    pts += 2 if n30 is None else 4 if n30 >= 3 else 3 if n30 >= 0 else 2 if n30 >= -3 else 1 if n30 >= -6 else 0
    day = m.get("nifty_day_pct")
    pts += 1 if day is None else 2 if day >= 0 else 1 if day >= -1 else 0
    vix = m.get("vix")
    pts += 1 if vix is None else 2 if vix < 14 else 1 if vix < 18 else 0
    share = m.get("recent_positive_share")
    pts += 3.5 if share is None else 7 * share
    return pts


def market_summary(market):
    """One plain sentence on the market mood, plus a tone."""
    pts = market_points(market)
    if pts >= 10.5:
        return "good", "Market mood is supportive for new listings."
    if pts >= 7:
        return "warn", "Market mood is mixed. Only strong IPOs are listing with gains."
    return "bad", "Market mood is weak. Even decent IPOs can list flat or lower."
