#!/usr/bin/env python3
"""Génère les calendriers économiques US (.ics) pour l'abonnement iPhone.

Source : flux Forex Factory (heures avec décalage horaire explicite, heure de New York).
Usage :
  python scripts/build_calendars.py            # télécharge le flux et reconstruit tout
  python scripts/build_calendars.py --offline  # reconstruit depuis data/events.json (sans réseau)
  python scripts/build_calendars.py --feed fichier.json  # utilise un flux local
"""
import argparse, json, re, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
NY, PARIS, UTC = ZoneInfo("America/New_York"), ZoneInfo("Europe/Paris"), timezone.utc
KEEP_WEEKS = 8  # historique conservé dans les calendriers
TAG = "#ECO"  # mot-clé à taper dans la recherche de l'agenda pour tout retrouver

# --- Catalogue validé par Yanis -------------------------------------------------
# key: (regex sur le titre FF, calendrier, titre affiché, durée min, alertes min, note)
CATALOG = [
    ("fomc",   r"^(Federal Funds Rate|FOMC Statement)$",                "fort",   "🇺🇸 FED – Décision sur les taux",            90, [300, 120, 30]),
    ("cpi",    r"^(Core )?CPI (m/m|y/y)$",                             "fort",   "🇺🇸 CPI – Inflation ({period})",              15, [60, 30]),
    ("nfp",    r"^(Non-Farm Employment Change|Unemployment Rate|Average Hourly Earnings m/m)$",
                                                                         "fort",   "🇺🇸 NFP – Rapport sur l'emploi ({period})",   30, [60, 30]),
    ("pce",    r"^Core PCE Price Index (m/m|y/y)$",                    "fort",   "🇺🇸 PCE core – Inflation ({period})",         15, [60, 30]),
    ("gdp",    r"^(Advance|Prelim|Final) GDP q/q$",                    "fort",   "🇺🇸 PIB – Croissance ({stage})",               15, [60, 30]),
    ("ppi",    r"^(Core )?PPI (m/m|y/y)$",                             "moyen",  "🇺🇸 PPI – Prix à la production ({period})",   15, [30]),
    ("jolts",  r"^JOLTS Job Openings$",                                "moyen",  "🇺🇸 JOLTS – Offres d'emploi ({period})",      15, [30]),
    ("claims", r"^Unemployment Claims$",                               "moyen",  "🇺🇸 Inscriptions hebdo au chômage",            15, [30]),
    ("powell", r"^(Fed Chair Powell|Fed Chair \w+) (Speaks|Testifies)$", "fed",  "🇺🇸 Discours du président de la Fed",          60, [30]),
    ("fedspk", r"^FOMC Member (.+) Speaks$",                           "fed",    "🇺🇸 Discours Fed – {who}",                    60, [30]),
]
CALENDARS = {
    "fort":  ("macro-us-impact-fort.ics",   "Macro US · Impact fort"),
    "moyen": ("macro-us-impact-moyen.ics",  "Macro US · Impact moyen"),
    "fed":   ("fed-discours-decisions.ics", "Fed · Discours & décisions"),
}
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
STAGE = {"Advance": "1re estimation", "Prelim": "2e estimation", "Final": "estimation finale"}


def ref_period(key, ny_dt):
    """Mois de référence probable de la donnée (mois précédent la publication)."""
    if key == "jolts":  # JOLTS = deux mois avant
        m = (ny_dt.month - 3) % 12
    else:
        m = (ny_dt.month - 2) % 12
    return MOIS[m]


def classify(ev):
    if ev.get("country") != "USD":
        return None
    title = ev["title"].strip()
    for key, rx, cal, label, dur, alarms in CATALOG:
        m = re.match(rx, title)
        if not m:
            continue
        if key == "fedspk" and ev.get("impact") != "High":
            return None  # autres membres : impact élevé uniquement
        return key, cal, label, dur, alarms, m
    return None


def from_feed(feed):
    """Regroupe les lignes du flux en événements (une publication = un événement)."""
    groups = {}
    for ev in feed:
        c = classify(ev)
        if not c:
            continue
        key, cal, label, dur, alarms, m = c
        start = datetime.fromisoformat(ev["date"]).astimezone(UTC)
        ny = start.astimezone(NY)
        who = m.group(1) if key == "fedspk" else ""
        gk = (key, start.isoformat(), who)
        g = groups.setdefault(gk, {
            "uid": f"{key}{('-' + re.sub(r'[^a-z]', '', who.lower())) if who else ''}-{ny:%Y-%m-%d}@macro-us-yanis",
            "key": key, "calendar": cal, "duration": dur, "alarms": alarms,
            "start_utc": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "title": label.format(period=ref_period(key, ny), stage=STAGE.get(ev["title"].split()[0], ""), who=who),
            "lines": [],
        })
        g["lines"].append(ev["title"].strip())
    return list(groups.values())


def esc(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    b, out = line.encode(), []
    while len(b) > 73:
        cut = 73
        while (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut].decode()); b = b[cut:]
    out.append(b.decode())
    return "\r\n ".join(out)


def dst_gap_warning(start):
    ny, pa = start.astimezone(NY), start.astimezone(PARIS)
    gap = (pa.utcoffset() - ny.utcoffset()).total_seconds() / 3600
    if gap != 6:
        return f"⚠️ Semaine de décalage horaire US/Europe : écart de {gap:.0f} h au lieu de 6 h, heure inhabituelle.\n\n"
    return ""


def build_note(ev, context):
    start = datetime.strptime(ev["start_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    base = (ROOT / "notes" / f"{ev['key']}.md").read_text(encoding="utf-8").strip()
    ctx = context.get(ev["uid"]) or context.get(ev["key"])
    pa, ny = start.astimezone(PARIS), start.astimezone(NY)
    head = dst_gap_warning(start) + f"🕒 {pa:%H:%M} heure de Paris ({ny:%H:%M} à New York)\n\n"
    tail = "\n\n🧭 Contexte de la semaine\n" + (ctx.strip() if ctx else "Contexte non ajouté cette semaine (voir le compte rendu du dimanche).")
    return head + base + tail + f"\n\n🔎 Tape {TAG} dans la recherche de l'agenda pour voir toutes les publications."


def ics(name, events, context):
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Calendrier eco US//YASS157Y//FR", "CALSCALE:GREGORIAN",
         "METHOD:PUBLISH", f"X-WR-CALNAME:{name}", "X-WR-TIMEZONE:Europe/Paris",
         "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    for ev in sorted(events, key=lambda e: e["start_utc"]):
        s = datetime.strptime(ev["start_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        e = s + timedelta(minutes=ev["duration"])
        L += ["BEGIN:VEVENT", f"UID:{ev['uid']}", f"DTSTAMP:{stamp}", f"DTSTART:{s:%Y%m%dT%H%M%SZ}",
              f"DTEND:{e:%Y%m%dT%H%M%SZ}", f"SUMMARY:{esc(ev['title'] + ' ' + TAG)}", f"DESCRIPTION:{esc(build_note(ev, context))}"]
        for m in ev["alarms"]:
            L += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc(ev['title'])}", f"TRIGGER:-PT{m}M", "END:VALARM"]
        L.append("END:VEVENT")
    L.append("END:VCALENDAR")
    return "\r\n".join(fold(x) for x in L) + "\r\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--feed")
    a = ap.parse_args()
    data_file = ROOT / "data" / "events.json"
    stored = json.loads(data_file.read_text(encoding="utf-8")) if data_file.exists() else {"events": []}
    context = json.loads((ROOT / "data" / "context.json").read_text(encoding="utf-8")) if (ROOT / "data" / "context.json").exists() else {}

    if not a.offline:
        if a.feed:
            feed = json.loads(Path(a.feed).read_text(encoding="utf-8"))
        else:
            req = urllib.request.Request(FEED_URL, headers={"User-Agent": "calendrier-eco-us/1.0"})
            feed = json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
        if not isinstance(feed, list) or not feed:
            sys.exit("ÉCHEC : flux Forex Factory vide ou invalide")
        new = from_feed(feed)
        dates = sorted(datetime.fromisoformat(x["date"]) for x in feed)
        week = f"{dates[0]:%Y-%m-%d} → {dates[-1]:%Y-%m-%d}"
        merged = {e["uid"]: e for e in stored["events"]}
        merged.update({e["uid"]: e for e in new})
        cutoff = datetime.now(UTC) - timedelta(weeks=KEEP_WEEKS)
        events = [e for e in merged.values()
                  if datetime.strptime(e["start_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC) >= cutoff]
        stored = {"updated_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "feed_week": week,
                  "new_this_run": [e["uid"] for e in new], "events": sorted(events, key=lambda e: e["start_utc"])}
        data_file.parent.mkdir(exist_ok=True)
        data_file.write_text(json.dumps(stored, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    out = ROOT / "ics"; out.mkdir(exist_ok=True)
    for cal, (fname, name) in CALENDARS.items():
        (out / fname).write_text(ics(name, [e for e in stored["events"] if e["calendar"] == cal], context),
                                 encoding="utf-8", newline="")
    for e in stored["events"]:
        s = datetime.strptime(e["start_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        print(f"{e['calendar']:5} | {s.astimezone(PARIS):%a %d/%m %H:%M} Paris "
              f"({s.astimezone(NY):%H:%M %Z} NY) | {e['title']} | alertes {e['alarms']}")


if __name__ == "__main__":
    main()
