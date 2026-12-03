"""Henter Æra Tønsbergs offentlige timeplan fra Wondr og skriver data/wondr.json.

Leser kun den åpne timeplansiden (ingen innlogging, ingen booking).
Skriver bare fila hvis minst én time ble funnet, så en feil aldri tømmer skjermen.
"""
import json
import re
import sys
from datetime import datetime, date
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

URL = "https://aeratonsberg.com/timeplan"
OUT = Path(__file__).resolve().parent.parent / "data" / "wondr.json"
TZ = ZoneInfo("Europe/Oslo")
MND = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "mai": 5, "jun": 6,
       "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "des": 12}

# Går gjennom siden i dokumentrekkefølge: dagsoverskrifter (h4) og timekort.
JS = r"""
() => {
  const out = [];
  let day = null;
  const label = el => (el.getAttribute('aria-label') || el.getAttribute('title') || '').trim();
  const nodes = document.querySelectorAll('h4, [aria-label^="Aktivitet "]');
  for (const el of nodes) {
    if (el.tagName === 'H4') { day = el.textContent.trim(); continue; }
    // finn kortet: nærmeste forelder som også har tid og plasser
    let card = el.parentElement;
    while (card && !/\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}/.test(card.innerText || '')) card = card.parentElement;
    if (!card) continue;
    const txt = card.innerText || '';
    const tm = txt.match(/(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})/);
    const strong = el.querySelector('strong');
    const name = strong ? strong.textContent.trim() : label(el).replace(/^Aktivitet\s+/, '').replace(/\s+på\s+.*$/, '');
    const ins = Array.from(card.querySelectorAll('[aria-label^="Instruktør"]'))
      .map(x => label(x).replace(/^Instruktør\d*\s*/, '')).filter(Boolean).join(', ');
    let b = null, p = null, k = null, kp = null;
    for (const x of card.querySelectorAll('[aria-label], [title]')) {
      const l = label(x);
      let m = l.match(/(\d+)\s+av\s+(\d+)\s+Bookede/i); if (m) { b = +m[1]; p = +m[2]; }
      m = l.match(/(\d+)\s+av\s+(\d+)\s+Køplasser/i); if (m) { k = +m[1]; kp = +m[2]; }
    }
    if (b === null) { const m = txt.match(/(\d+)\s*\/\s*(\d+)/); if (m) { b = +m[1]; p = +m[2]; } }
    out.push({ day, f: tm[1], t: tm[2], n: name, i: ins, b, p, k, kp });
  }
  return out;
}
"""


OKT_JS = r"""
() => {
  const h = Array.from(document.querySelectorAll('h1,h2,h3,h5,h6'))
    .find(x => /^dagens\s+økt$/i.test(x.textContent.trim()));
  if (!h) return null;
  const p = h.parentElement.querySelector('p');
  return (p ? p.innerText : h.parentElement.innerText.replace(h.textContent, '')).trim();
}
"""


def parse_day(h, today):
    m = re.search(r"(\d{1,2})\.?\s+([a-zæøå]{3})", (h or "").lower())
    if not m or m.group(2) not in MND:
        return None
    d, mo = int(m.group(1)), MND[m.group(2)]
    year = today.year + (1 if mo < today.month - 6 else 0)
    return date(year, mo, d)


def hhmm(s):
    h, m = s.split(":")
    return f"{int(h):02d}:{m}"


def main():
    now = datetime.now(TZ)
    today = now.date()
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(locale="nb-NO", timezone_id="Europe/Oslo")
        pg.goto(URL, wait_until="networkidle", timeout=60000)
        for txt in ("Kun nødvendig",):
            btn = pg.get_by_role("button", name=txt)
            if btn.count():
                btn.first.click()
        pg.wait_for_selector('[aria-label^="Aktivitet "]', timeout=30000)
        okt_txt = None
        try:
            pg.get_by_text("Dagens økt", exact=True).first.click(timeout=5000)
            pg.wait_for_timeout(1500)
            okt_txt = pg.evaluate(OKT_JS)
        except Exception as e:
            print("Fant ikke dagens økt:", e)
        for _ in range(4):  # hent minst en uke fram i tid
            more = pg.get_by_role("button", name="Hente flere")
            if not more.count():
                break
            more.first.click()
            pg.wait_for_timeout(2500)
        rows = pg.evaluate(JS)
        br.close()

    dager = {}
    for r in rows:
        d = parse_day(r["day"], today)
        if not d or d < today:
            continue
        item = {"f": hhmm(r["f"]), "t": hhmm(r["t"]), "n": " ".join((r["n"] or "").split()), "i": " ".join((r["i"] or "").split())}
        if r["b"] is not None:
            item["b"], item["p"] = r["b"], r["p"]
        if r["kp"]:
            item["k"], item["kp"] = r["k"] or 0, r["kp"]
        dager.setdefault(d.isoformat(), [])
        if item not in dager[d.isoformat()]:
            dager[d.isoformat()].append(item)

    n = sum(len(v) for v in dager.values())
    if not n:
        print("Fant ingen timer – lar wondr.json stå urørt.")
        sys.exit(1)
    for v in dager.values():
        v.sort(key=lambda x: x["f"])
    data = {"oppdatert": now.strftime("%Y-%m-%dT%H:%M"), "dager": dict(sorted(dager.items()))}
    if okt_txt:
        linjer = [" ".join(l.split()) for l in okt_txt.splitlines() if l.strip()]
        if linjer:
            data["okt"] = {"dato": today.isoformat(), "linjer": linjer}
            # ukeprogram: øktene gjentas ut året, så lagre per ukedag
            dager_no = ["mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag", "søndag"]
            ok_fil = OUT.parent / "okter.json"
            try:
                okter = json.loads(ok_fil.read_text(encoding="utf-8"))
            except Exception:
                okter = {}
            okter[dager_no[today.weekday()]] = {"dato": today.isoformat(), "linjer": linjer}
            ok_fil.write_text(json.dumps(okter, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Oppdatert: {n} timer over {len(dager)} dager.")


if __name__ == "__main__":
    main()
