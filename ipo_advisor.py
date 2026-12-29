"""IPO advisor: ranks mainboard IPOs by the chance of a listing-day gain.

Run:  python ipo_advisor.py            build report.html
      python ipo_advisor.py --open     also open it in the browser if an IPO closes today
      python ipo_advisor.py --show     always open it in the browser
      python ipo_advisor.py --publish  hosted run: write only the password-locked page
                                       docs/index.html (needs REPORT_PASSWORD set)

The verdict that matters is the one produced on an IPO's closing day (the
scheduled 2:30 PM run). Earlier runs give a preliminary view and record the
grey market premium so its trend can be shown.
"""
import datetime as dt
import json
import os
import sys
import traceback
from pathlib import Path

import lock
import report
import scoring
import sources

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
HISTORY_FILE = DATA / "history.json"
REPORT_FILE = HERE / "report.html"
LOG_FILE = DATA / "log.txt"
HISTORY_LOCKED = DATA / "history.enc"          # encrypted history, used by hosted runs
PUBLISH_FILE = HERE / "docs" / "index.html"    # the password-locked page that gets hosted
PASSWORD = os.environ.get("REPORT_PASSWORD", "")
SNAPSHOT_GAP_MINUTES = 170                     # record the premium about every three hours
VERDICT_ORDER = {"APPLY": 0, "RISKY": 1, "AVOID": 2}


def log(message):
    DATA.mkdir(exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(f"{sources.now_ist():%Y-%m-%d %H:%M:%S}  {message}\n")


def load_history():
    """With a password set the history is kept encrypted, so a public host cannot read it."""
    try:
        if PASSWORD:
            box = json.loads(HISTORY_LOCKED.read_text(encoding="utf-8"))
            return json.loads(lock.decrypt(box, PASSWORD))
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except Exception:  # missing file, damaged file or a changed password: start a fresh history
        return {}


def save_history(history):
    DATA.mkdir(exist_ok=True)
    text = json.dumps(history, indent=1, ensure_ascii=False)
    if PASSWORD:
        target, text = HISTORY_LOCKED, json.dumps(lock.encrypt(text.encode("utf-8"), PASSWORD))
    else:
        target = HISTORY_FILE
    tmp = target.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(target)


def attempt(label, notes, fn, default):
    """Run one fetch; on failure record a plain note and carry on with `default`."""
    try:
        return fn()
    except Exception as e:  # any site can fail in its own way; the report must still build
        notes.append(f"{label} could not be read ({type(e).__name__}).")
        log(f"{label} failed: {e!r}")
        return default


def stage_of(ipo, today):
    if ipo.get("list_gain_pct") is not None:
        return "listed"
    if ipo["open"] and ipo["open"] > today:
        return "upcoming"
    if ipo["close"] and ipo["close"] < today:
        return "closed"
    if ipo["open"] and ipo["close"] and ipo["open"] <= today <= ipo["close"]:
        return "open"
    return "listed" if ipo["status_code"].startswith("L") else "upcoming"


def build(now):
    today = now.date()
    notes = []

    gmp_rows = attempt("Grey market premium (InvestorGain)", notes,
                       lambda: sources.fetch_gmp(today), [])
    sub_table = attempt("Subscription table (Chittorgarh)", notes,
                        lambda: sources.fetch_subscription_table(today), {})
    nse = attempt("NSE India", notes, sources.Nse, None)
    nse_issues = attempt("NSE open issues", notes, nse.current_issues, {}) if nse else {}
    market = attempt("NSE market indices", notes, nse.market, {}) if nse else {}

    skipped = [r["name"] for r in gmp_rows if r["is_trust"]]
    ipos = [r for r in gmp_rows if not r["is_trust"]]
    for ipo in ipos:
        ipo["stage"] = stage_of(ipo, today)

    # Market mood includes how the last ten mainboard IPOs listed.
    listed = sorted((i for i in ipos if i["stage"] == "listed" and i["list_gain_pct"] is not None),
                    key=lambda i: i["listing"] or i["close"] or today, reverse=True)
    recent = listed[:10]
    if len(recent) >= 3:
        market["recent_count"] = len(recent)
        market["recent_positive"] = sum(1 for i in recent if i["list_gain_pct"] > 0)
        market["recent_positive_share"] = market["recent_positive"] / len(recent)
        market["recent_avg_gain"] = sum(i["list_gain_pct"] for i in recent) / len(recent)

    history = load_history()
    before = json.dumps(history, sort_keys=True)
    stamp = now.strftime("%Y-%m-%d %H:%M")

    for ipo in ipos:
        nse_row = sources.match_name(ipo["name"], nse_issues) if nse_issues else None
        ipo["nse_checked"] = False
        if nse_row:
            ipo["issue_type"] = nse_row["issue_type"]
            # NSE is the official record: where it disagrees, NSE wins and the report says so.
            ipo["nse_checked"] = True
            official = nse_row.get("price_high")
            if official and ipo["price"] and abs(official - ipo["price"]) > 0.01:
                notes.append(f"{ipo['name']}: issue price corrected from ₹{ipo['price']:g} to NSE's ₹{official:g}.")
                ipo["price"] = official
                if ipo["gmp_abs"] is not None:
                    ipo["gmp_pct"] = round(100 * ipo["gmp_abs"] / official, 2)
            if nse_row.get("close") and ipo["close"] and nse_row["close"] != ipo["close"]:
                notes.append(f"{ipo['name']}: closing date corrected from {ipo['close']} to NSE's {nse_row['close']}.")
                ipo["close"] = nse_row["close"]
                ipo["stage"] = stage_of(ipo, today)
        sub = None
        if ipo["stage"] == "open" and nse and nse_row and nse_row.get("symbol"):
            sub = attempt(f"NSE subscription for {ipo['name']}", notes,
                          lambda: nse.category_subscription(nse_row["symbol"]), None)
        if not sub and sub_table:
            sub = sources.match_name(ipo["name"], sub_table)
        ipo["sub"] = sub or {}
        if ipo["sub"].get("total") is None and nse_row and nse_row.get("total"):
            ipo["sub"]["total"] = round(nse_row["total"], 2)

        rec = history.get(ipo["id"]) or {"name": ipo["name"]}
        if ipo["stage"] == "open":
            history[ipo["id"]] = rec
        if not ipo.get("issue_type"):
            ipo["issue_type"] = rec.get("issue_type")
        elif ipo["stage"] == "open":
            rec["issue_type"] = ipo["issue_type"]

        if ipo["stage"] in ("open", "upcoming"):
            ipo["final"] = ipo["stage"] == "open" and ipo["close"] == today
            ipo["result"] = scoring.score_ipo(ipo, market, final=ipo["final"])
        if ipo["stage"] == "open":
            snaps = rec.setdefault("snapshots", [])
            last = dt.datetime.strptime(snaps[-1]["at"], "%Y-%m-%d %H:%M") if snaps else None
            if last is None or (now - last).total_seconds() >= SNAPSHOT_GAP_MINUTES * 60:
                snaps.append({"at": stamp, "gmp_abs": ipo["gmp_abs"], "gmp_pct": ipo["gmp_pct"],
                              "total": ipo["sub"].get("total"), "qib": ipo["sub"].get("qib")})
                del snaps[:-40]
            # The recorded verdict is the first one given at or after 2:30 PM on closing day,
            # so the track record shows what was known while there was still time to apply.
            old = rec.get("final")
            frozen = old and old["at"][:10] == stamp[:10] and old["at"][11:] >= "14:30"
            if ipo["final"] and not frozen:
                rec["final"] = {"at": stamp, "verdict": ipo["result"]["verdict"],
                                "score": ipo["result"]["score"], "gmp_pct": ipo["gmp_pct"],
                                "total": ipo["sub"].get("total"), "qib": ipo["sub"].get("qib")}
        if ipo["stage"] == "listed":
            # Rule check: what would the closing-day rules have said, using final figures?
            ipo["result"] = scoring.score_ipo(ipo, {}, final=True)
            if rec.get("final"):
                rec["listing"] = {"date": str(ipo["listing"] or ""), "gain_pct": ipo["list_gain_pct"]}
                rec.pop("snapshots", None)
            else:
                history.pop(ipo["id"], None)  # never rated, nothing worth keeping
        ipo["recorded_final"] = rec.get("final")
        ipo["gmp_trail"] = daily_trail(rec.get("snapshots", []), today, ipo.get("gmp_abs"))

    if json.dumps(history, sort_keys=True) != before:
        save_history(history)

    def ranked(rows):
        return sorted(rows, key=lambda i: (VERDICT_ORDER[i["result"]["verdict"]], -i["result"]["score"]))

    open_now = [i for i in ipos if i["stage"] == "open"]
    track = [{"name": r.get("name", "?"), **r["final"], "gain_pct": r["listing"]["gain_pct"],
              "date": r["listing"].get("date", "")}
             for r in history.values() if r.get("final") and r.get("listing")
             and r["listing"].get("gain_pct") is not None]
    track.sort(key=lambda t: t["date"], reverse=True)

    return {
        "now": now,
        "today": today,
        "market": market,
        "closing_today": ranked([i for i in open_now if i["final"]]),
        "open_later": ranked([i for i in open_now if not i["final"]]),
        "upcoming": sorted((i for i in ipos if i["stage"] == "upcoming"),
                           key=lambda i: i["open"] or today),
        "closed": [i for i in ipos if i["stage"] == "closed"],
        "listed": listed,
        "track": track,
        "skipped": skipped,
        "notes": notes,
        "have_gmp": bool(gmp_rows),
        "settings": scoring.SETTINGS,
        "schedule_note": os.environ.get("IPO_SCHEDULE_NOTE", "refreshes on weekdays at 10:15 AM, 12:30 PM and 2:30 PM"),
    }


def daily_trail(snapshots, today, current):
    """Last recorded grey market premium of each day, ending with now: [('28 Dec', 8.0), ...]."""
    by_day = {}
    for snap in snapshots:
        if snap.get("gmp_abs") is not None:
            by_day[snap["at"][:10]] = snap["gmp_abs"]
    if current is not None and by_day:
        by_day[str(today)] = current
    return [(dt.date.fromisoformat(d).strftime("%d %b").lstrip("0"), v) for d, v in sorted(by_day.items())]


def publish(now):
    """Hosted run. Writes only the locked page; the readable report never touches the disk."""
    if not PASSWORD:
        sys.exit("REPORT_PASSWORD is not set. Refusing to publish an unlocked report.")
    data = build(now)
    for n in data["notes"]:
        print("Note:", n)
    if not data["have_gmp"]:
        sys.exit("Grey market data could not be read. Keeping the previous page.")
    PUBLISH_FILE.parent.mkdir(exist_ok=True)
    PUBLISH_FILE.write_text(lock.locked_page(report.render(data), PASSWORD), encoding="utf-8")
    print(f"Locked page written. Open IPOs: {len(data['closing_today']) + len(data['open_later'])}, "
          f"closing today: {len(data['closing_today'])}.")


def main(argv):
    now = sources.now_ist()
    if "--publish" in argv:
        return publish(now)
    try:
        data = build(now)
        REPORT_FILE.write_text(report.render(data), encoding="utf-8")
    except Exception:
        log("Run failed:\n" + traceback.format_exc())
        raise
    closing = data["closing_today"]
    log(f"Report built. Closing today: {len(closing)}"
        + "".join(f" | {i['name']}: {i['result']['verdict']} {i['result']['score']}" for i in closing)
        + (f" | notes: {data['notes']}" if data["notes"] else ""))
    if sys.stdout:
        print(f"Report written to {REPORT_FILE}")
        for i in closing:
            print(f"  Closing today: {i['name']} -> {i['result']['verdict']} (score {i['result']['score']})")
        for i in data["open_later"]:
            print(f"  Open, closes {i['close']}: {i['name']} -> preliminary {i['result']['verdict']} "
                  f"(score {i['result']['score']})")
        for n in data["notes"]:
            print("  Note:", n)
    if hasattr(os, "startfile") and ("--show" in argv or ("--open" in argv and closing)):
        os.startfile(REPORT_FILE)  # Windows: opens in the default browser


if __name__ == "__main__":
    main(sys.argv[1:])
