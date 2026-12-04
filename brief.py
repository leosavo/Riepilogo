"""Riepilogo mattutino: impegni FamilyWall, meteo, lista Todoist e concorsi pubblici.

Manda ogni mattina a ogni persona di persone.json un messaggio Telegram con il suo riepilogo
e la pagina grafica allegata. Chiavi segrete (su GitHub: Settings > Secrets and variables > Actions):
  FAMILYWALL_ICS_URL   link iCal del calendario FamilyWall (condiviso)
  TELEGRAM_BOT_TOKEN   token del bot creato con @BotFather (condiviso)
  più quelle indicate per ogni persona in persone.json (es. TELEGRAM_CHAT_ID, TODOIST_TOKEN)
Opzioni da riga di comando:
  --prova      non manda niente su Telegram, salva solo riepilogo.html e stampa il testo
  --sempre     ignora il controllo dell'orario (utile per lanciarlo a mano)
  --data AAAA-MM-GG   genera il riepilogo per un altro giorno
"""
import argparse
import datetime as dt
import html
import json
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from pagina import genera_pagina

TZ = ZoneInfo("Europe/Rome")
ORA_INVIO = 6    # ora locale in cui deve partire il riepilogo
ORA_FINE = 12    # GitHub a volte avvia con ore di ritardo: fino a quest'ora il riepilogo parte comunque
CARTELLA = Path(__file__).parent
PERSONE = CARTELLA / "persone.json"
STATI = CARTELLA / "stato"   # concorsi già visti e data dell'ultimo invio, per persona
UA = {"User-Agent": "Mozilla/5.0 (riepilogo personale)"}

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]
GIORNI = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"]


# ---------------------------------------------------------------- impegni
_impegni_cache = {}


def leggi_impegni(giorno):
    if giorno not in _impegni_cache:
        _impegni_cache[giorno] = _leggi_impegni(giorno)
    return _impegni_cache[giorno]


def _leggi_impegni(giorno):
    import icalendar
    import recurring_ical_events

    url = os.environ["FAMILYWALL_ICS_URL"]
    r = requests.get(url, timeout=60, headers=UA)
    r.raise_for_status()
    cal = icalendar.Calendar.from_ical(r.content)

    def nome(x):
        cn = getattr(x, "params", {}).get("CN") if hasattr(x, "params") else None
        return cn or str(x).replace("mailto:", "")

    out = []
    for e in recurring_ical_events.of(cal).between(giorno, giorno + dt.timedelta(days=1)):
        att, org = e.get("ATTENDEE"), e.get("ORGANIZER")
        if att is not None:
            att = att if isinstance(att, list) else [att]
            chi = ", ".join(nome(a) for a in att)
        else:
            chi = nome(org) if org else "tutti"
        s = e["DTSTART"].dt
        fine = e.get("DTEND").dt if e.get("DTEND") else None
        if isinstance(s, dt.datetime):
            ora = s.astimezone(TZ).strftime("%H:%M")
            if isinstance(fine, dt.datetime):
                ora += "–" + fine.astimezone(TZ).strftime("%H:%M")
        else:
            ora = "Tutto il giorno"
        out.append({"ora": ora, "titolo": str(e.get("SUMMARY", "")).strip(), "chi": chi,
                    "note": str(e.get("DESCRIPTION") or "").strip()[:120]})
    out.sort(key=lambda e: "00" if e["ora"].startswith("Tutto") else e["ora"])
    return out


# ---------------------------------------------------------------- meteo
def _cond(c):
    if c == 0: return "sole"
    if c in (1, 2): return "poco nuvoloso"
    if c == 3: return "nuvoloso"
    if c in (45, 48): return "nebbia"
    if c in (51, 53, 55, 56, 57): return "pioviggine"
    if c in (61, 63, 65, 66, 67, 80, 81, 82): return "pioggia"
    if c in (71, 73, 75, 77, 85, 86): return "neve"
    if c >= 95: return "temporale"
    return "nuvoloso"


DESCR = {"sole": "Sereno", "poco nuvoloso": "Poco nuvoloso", "nuvoloso": "Nuvoloso", "nebbia": "Nebbia",
         "pioviggine": "Pioviggine", "pioggia": "Pioggia", "neve": "Neve", "temporale": "Temporali"}


_meteo_cache = {}

# simboli MET Norway -> condizioni usate nella pagina
def _cond_met(simbolo):
    s = simbolo or ""
    if "thunder" in s: return "temporale"
    if "snow" in s or "sleet" in s: return "neve"
    if "fog" in s: return "nebbia"
    if "lightrain" in s or "drizzle" in s: return "pioviggine"
    if "rain" in s: return "pioggia"
    if "partlycloudy" in s or "fair" in s: return "poco nuvoloso"
    if "clearsky" in s: return "sole"
    return "nuvoloso"


def _meteo_met_norway(giorno, LAT, LON, LUOGO):
    r = requests.get("https://api.met.no/weatherapi/locationforecast/2.0/compact", timeout=40,
                     params={"lat": LAT, "lon": LON},
                     headers={"User-Agent": "riepilogo-mattutino github.com/leosavo/riepilogo"})
    r.raise_for_status()
    orario, temps = [], []
    for p in r.json()["properties"]["timeseries"]:
        t = dt.datetime.fromisoformat(p["time"].replace("Z", "+00:00")).astimezone(TZ)
        if t.date() != giorno:
            continue
        temp = p["data"]["instant"]["details"]["air_temperature"]
        temps.append(temp)
        if 6 <= t.hour <= 22:
            nxt = p["data"].get("next_1_hours") or p["data"].get("next_6_hours") or {}
            mm = (nxt.get("details") or {}).get("precipitation_amount", 0) or 0
            orario.append({"ora": f"{t.hour:02d}", "cond": _cond_met((nxt.get("summary") or {}).get("symbol_code")),
                           "temp": round(temp), "pioggia": 70 if mm >= 0.5 else (30 if mm > 0 else 0)})
    conds = [o["cond"] for o in orario] or ["nuvoloso"]
    principale = max(set(conds), key=conds.count)
    return {"luogo": LUOGO, "cond": principale, "descr": DESCR[principale],
            "max": round(max(temps)) if temps else "–", "min": round(min(temps)) if temps else "–",
            "orario": orario}


def leggi_meteo(giorno, lat, lon, luogo):
    k = (giorno, lat, lon)
    if k not in _meteo_cache:
        _meteo_cache[k] = _leggi_meteo(giorno, lat, lon, luogo)
    return _meteo_cache[k]


def _leggi_meteo(giorno, LAT, LON, LUOGO):
    """Open-Meteo con più tentativi; se non risponde, il servizio meteo norvegese (MET Norway)."""
    import time
    r, ultimo_errore = None, None
    for tentativo in range(4):
        try:
            r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=40, params={
                "latitude": LAT, "longitude": LON, "timezone": "Europe/Rome",
                "hourly": "temperature_2m,precipitation_probability,weather_code",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "start_date": giorno.isoformat(), "end_date": giorno.isoformat()})
            if r.status_code < 400:
                break
            ultimo_errore = f"HTTP {r.status_code}"
        except requests.RequestException as ex:  # timeout, connessione caduta...
            ultimo_errore, r = ex, None
        time.sleep(15 * (tentativo + 1))
    if r is None or r.status_code >= 400:
        print(f"[meteo] Open-Meteo non risponde ({ultimo_errore}), uso MET Norway", file=sys.stderr)
        return _meteo_met_norway(giorno, LAT, LON, LUOGO)
    w = r.json()
    h, d = w["hourly"], w["daily"]
    orario = []
    for t, temp, p, c in zip(h["time"], h["temperature_2m"], h["precipitation_probability"], h["weather_code"]):
        ora = int(t[11:13])
        if 6 <= ora <= 22:
            orario.append({"ora": t[11:13], "cond": _cond(c), "temp": round(temp), "pioggia": p or 0})
    # condizione "principale": quella più frequente nelle ore di giorno
    conds = [o["cond"] for o in orario] or ["nuvoloso"]
    principale = max(set(conds), key=conds.count)
    descr = DESCR[principale]
    if conds[0] == "nebbia" and principale != "nebbia":
        descr = "Nebbia al mattino, poi " + descr.lower()
    piove = [o["ora"] for o in orario if o["pioggia"] >= 40]
    if piove:
        descr += f", pioggia dalle {piove[0]}"
    return {"luogo": LUOGO, "cond": principale, "descr": descr,
            "max": round(d["temperature_2m_max"][0]), "min": round(d["temperature_2m_min"][0]),
            "orario": orario}


# ---------------------------------------------------------------- todoist
def leggi_todoist(giorno, token):
    if not token:
        return None
    hdr = {"Authorization": f"Bearer {token}"}
    tasks, cursor = [], None
    while True:
        params = {"limit": 200}
        if cursor:
            params["cursor"] = cursor
        r = requests.get("https://api.todoist.com/api/v1/tasks", headers=hdr, params=params, timeout=30)
        if r.status_code == 404:  # vecchia API REST v2
            r = requests.get("https://api.todoist.com/rest/v2/tasks", headers=hdr, timeout=30)
            r.raise_for_status()
            tasks = r.json()
            break
        r.raise_for_status()
        data = r.json()
        if isinstance(data, list):
            tasks = data
            break
        tasks += data.get("results", [])
        cursor = data.get("next_cursor")
        if not cursor:
            break

    voci = []
    for t in tasks:
        due = (t.get("due") or {}).get("date")
        if due:
            d = dt.date.fromisoformat(due[:10])
            if d < giorno:
                testo, chiave = f"{t['content']} (scaduta {d:%d/%m})", (0, d)
            elif d == giorno:
                testo, chiave = f"{t['content']} (oggi)", (1, d)
            else:
                testo, chiave = f"{t['content']} ({d:%d/%m})", (2, d)
        else:
            testo, chiave = t["content"], (3, dt.date.max)
        voci.append((chiave, testo))
    return [v for _, v in sorted(voci)]


# ---------------------------------------------------------------- concorsi
def cerca_concorsi(oggi, profilo, STATO):
    """Concorsi da inPA e Gazzetta Ufficiale (vedi concorsi.py), con il segno NUOVO."""
    import concorsi
    trovati, errori = concorsi.cerca(oggi, profilo)
    if errori and not trovati:
        raise RuntimeError("fonti non raggiungibili: " + ", ".join(errori))

    # NUOVO = pubblicato negli ultimi 3 giorni, oppure mai visto nei giorni precedenti
    stato = json.loads(STATO.read_text()) if STATO.exists() else {}
    primo_giro = not stato  # la prima volta non segna tutto come nuovo
    out = []
    for c in trovati:
        recente = c["pubblicazione"] and (oggi - c["pubblicazione"]).days <= 3
        mai_visto = not primo_giro and c["link"] not in stato
        stato.setdefault(c["link"], oggi.isoformat())
        profilo = c["profilo"] + (" (mobilità)" if c.get("mobilita") else "")
        out.append({"ente": c["ente"], "profilo": profilo,
                    "scadenza": c["scadenza"].strftime("%d/%m") if c["scadenza"] else "?",
                    "sanita": c["sanita"], "nuovo": bool(recente or mai_visto),
                    "avviso": c["avviso"], "link": c["link"], "requisito": c.get("requisito", ""),
                    "titolo_verificato": c.get("titolo_verificato", False)})
    limite = (oggi - dt.timedelta(days=120)).isoformat()
    STATO.write_text(json.dumps({k: v for k, v in stato.items() if v >= limite}, indent=1))
    return out


# ---------------------------------------------------------------- concorso scuola
def notizie_scuola(STATO):
    """Notizie sul concorso docenti uscite da ieri, senza ripetere quelle già mandate."""
    import extra
    voci = extra.leggi_scuola(n=10)
    visti = json.loads(STATO.read_text()) if STATO.exists() else {}
    oggi = dt.date.today().isoformat()
    nuove = [v for v in voci if v["titolo"] not in visti]
    for v in nuove:
        visti[v["titolo"]] = oggi
    limite = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    STATO.write_text(json.dumps({k: x for k, x in visti.items() if x >= limite}, indent=1, ensure_ascii=False))
    return nuove[:4]


# ---------------------------------------------------------------- offerte nel privato
def cerca_privati(oggi, profilo, STATO):
    import privati
    trovate, errori = privati.cerca(oggi, profilo)
    if errori and not trovate:
        raise RuntimeError("fonti non raggiungibili: " + ", ".join(errori))
    stato = json.loads(STATO.read_text()) if STATO.exists() else {}
    primo_giro = not stato
    out = []
    for o in trovate:
        chiave = o["titolo"].lower() + "|" + o["azienda"].lower()
        recente = o.get("data") and (oggi - o["data"]).days <= 3
        nuovo = bool(recente or (not primo_giro and chiave not in stato))
        stato.setdefault(chiave, oggi.isoformat())
        out.append({"titolo": o["titolo"], "azienda": o["azienda"], "luogo": o.get("luogo", ""),
                    "link": o["link"], "nuovo": nuovo,
                    "quando": o["data"].strftime("%d/%m") if o.get("data") else "",
                    "scadenza": o["scadenza"].strftime("%d/%m") if o.get("scadenza") else ""})
    limite = (oggi - dt.timedelta(days=90)).isoformat()
    STATO.write_text(json.dumps({k: v for k, v in stato.items() if v >= limite}, indent=1))
    return out


# ---------------------------------------------------------------- testo e invio
def testo_notifica(d, errori):
    chi = lambda p: "tu" if p == d["nome"] else p
    righe = [f"<b>Oggi, {d['data'][0].lower() + d['data'][1:]}</b>"]
    m = d.get("meteo")
    if m:
        righe.append(f"\n☁️ {html.escape(m['descr'])}, {m['min']}°/{m['max']}°")
        # ora per ora, ogni 3 ore: "06 🌫️ 5° · 09 ☁️ 7° · ..."
        icone = {"sole": "☀️", "poco nuvoloso": "🌤️", "nuvoloso": "☁️", "nebbia": "🌫️", "pioviggine": "🌦️",
                 "pioggia": "🌧️", "neve": "❄️", "temporale": "⛈️"}
        ore = [o for o in m.get("orario", []) if int(o["ora"]) in (6, 9, 12, 15, 18, 21)]
        if not ore:
            ore = m.get("orario", [])[::2]
        if ore:
            def cella(o):
                pioggia = f" {o['pioggia']}%" if o.get("pioggia", 0) >= 30 else ""
                return f"{o['ora']} {icone.get(o['cond'], '')} {o['temp']}°{pioggia}"
            righe.append(" · ".join(cella(o) for o in ore))
    a = d.get("aria")
    if a:
        riga = f"{a['icona']} Aria {a['qualita']}"
        if a.get("pm10") is not None:
            riga += f" (PM10 {a['pm10']})"
        riga += " · Pollini: " + (", ".join(a["pollini"]) if a["pollini"] else "assenti")
        righe.append(riga)
    righe.append("\n📅 <b>Impegni</b>")
    if d["impegni"]:
        for e in d["impegni"]:
            righe.append(f"{e['ora'].split('–')[0]} {html.escape(e['titolo'])} ({html.escape(chi(e['chi']))})")
    else:
        righe.append("Nessun impegno in calendario")
    if d.get("da_fare") is not None:
        righe.append(f"\n✅ <b>Da fare</b> ({len(d['da_fare'])})")
        righe += [f"• {html.escape(t)}" for t in d["da_fare"][:3]]
        if len(d["da_fare"]) > 3:
            righe.append(f"…e altre {len(d['da_fare']) - 3}")
    if d.get("concorsi") is not None:
        righe.append("\n📄 <b>Concorsi</b>")
    if d.get("concorsi") is None:
        pass
    elif d["concorsi"]:
        for c in d["concorsi"]:
            nuovo = "🆕 " if c.get("nuovo") else ""
            righe.append(f'{nuovo}<a href="{html.escape(c["link"])}">{html.escape(c["ente"])} – '
                         f'{html.escape(c["profilo"])}</a>, scad. {c["scadenza"]}')
    else:
        righe.append("Nessun concorso aperto con i tuoi filtri")
    if d.get("scuola") is not None:
        righe.append("\n🍎 <b>Concorso scuola – infanzia e primaria</b>")
        if d["scuola"]:
            for nz in d["scuola"]:
                fonte = f" ({html.escape(nz['fonte'])})" if nz.get("fonte") else ""
                righe.append(f'• <a href="{html.escape(nz["link"])}">{html.escape(nz["titolo"])}</a>{fonte}')
        else:
            righe.append("Nessuna novità da ieri")
    if d.get("notizie"):
        righe.append("\n📰 <b>Notizie da Brescia</b>")
        for nz in d["notizie"]:
            fonte = f" ({html.escape(nz['fonte'])})" if nz.get("fonte") else ""
            righe.append(f'• <a href="{html.escape(nz["link"])}">{html.escape(nz["titolo"])}</a>{fonte}')
    if d.get("privati") is not None:
        righe.append("\n🏥 <b>Offerte nel privato</b>")
        if d["privati"]:
            for o in d["privati"][:6]:
                nuovo = "🆕 " if o.get("nuovo") else ""
                righe.append(f'{nuovo}<a href="{html.escape(o["link"])}">{html.escape(o["azienda"])} – '
                             f'{html.escape(o["titolo"])}</a>')
            if len(d["privati"]) > 6:
                righe.append(f"…e altre {len(d['privati']) - 6} nella pagina")
        else:
            righe.append("Nessuna offerta al momento")
    if errori:
        righe.append("\n⚠️ " + html.escape("; ".join(errori)))
    righe.append("\nApri l'allegato per la pagina completa")
    return "\n".join(righe)


def invia_telegram(testo, file_html, chat):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    base = f"https://api.telegram.org/bot{token}"
    r = requests.post(f"{base}/sendMessage", timeout=30, data={
        "chat_id": chat, "text": testo, "parse_mode": "HTML", "disable_web_page_preview": "true"})
    r.raise_for_status()
    with open(file_html, "rb") as f:
        r = requests.post(f"{base}/sendDocument", timeout=60, data={"chat_id": chat, "disable_notification": "true"},
                          files={"document": (file_html.name, f, "text/html")})
    r.raise_for_status()


def _valore(p, chiave):
    """Valore scritto in persone.json, oppure letto dalla chiave segreta indicata con "<chiave>_secret"."""
    if p.get(chiave):
        return str(p[chiave])
    nome = p.get(chiave + "_secret")
    return os.environ.get(nome, "") if nome else ""


def riepilogo_persona(p, giorno, adesso, a):
    nome = p["nome"]
    slug = nome.lower()
    chat = _valore(p, "chat_id")
    if not chat and not a.prova:
        print(f"[{nome}] manca l'id della chat Telegram: salto.")
        return
    ultimo = STATI / f"{slug}-ultimo-invio.txt"
    # --sempre (avvio da cron-job.org o a mano): ignora l'orario ma non manda due volte nello stesso giorno
    # --forza: manda comunque
    if not (a.forza or a.prova or a.data):
        gia = ultimo.exists() and ultimo.read_text().strip() == adesso.date().isoformat()
        fuori = not (ORA_INVIO <= adesso.hour < ORA_FINE) and not a.sempre
        if gia or fuori:
            print(f"[{nome}] {adesso:%H:%M} a Roma ({'già inviato oggi' if gia else 'fuori orario'}): salto.")
            return

    d = {"nome": nome, "data": f"{GIORNI[giorno.weekday()]} {giorno.day} {MESI[giorno.month - 1]}",
         "impegni": [], "meteo": None, "da_fare": None, "concorsi": None, "privati": None, "aria": None, "notizie": None, "scuola": None}
    lat, lon, luogo = p.get("lat", 45.43), p.get("lon", 10.18), p.get("luogo", "Bagnolo Mella")
    passi = [("impegni", lambda: leggi_impegni(giorno), "calendario FamilyWall non raggiungibile"),
             ("meteo", lambda: leggi_meteo(giorno, lat, lon, luogo), "meteo non disponibile")]
    token = _valore(p, "todoist")
    if token:
        passi.append(("da_fare", lambda: leggi_todoist(giorno, token), "Todoist non raggiungibile"))
    if p.get("concorsi"):
        passi.append(("concorsi", lambda: cerca_concorsi(giorno, p["concorsi"], STATI / f"{slug}-concorsi.json"),
                      "ricerca concorsi non riuscita"))
    if p.get("aria"):
        passi.append(("aria", lambda: __import__("extra").leggi_aria(giorno, lat, lon), "qualità dell'aria non disponibile"))
    if p.get("notizie"):
        passi.append(("notizie", lambda: __import__("extra").leggi_notizie(3), "notizie non disponibili"))
    if p.get("scuola"):
        passi.append(("scuola", lambda: notizie_scuola(STATI / f"{slug}-scuola.json"), "notizie sul concorso scuola non disponibili"))
    if p.get("privati"):
        passi.append(("privati", lambda: cerca_privati(giorno, p["privati"], STATI / f"{slug}-privati.json"),
                      "ricerca offerte private non riuscita"))
    errori = []
    for chiave, funz, msg in passi:
        try:
            d[chiave] = funz()
        except Exception as ex:
            print(f"[{nome}/{chiave}] errore: {ex}", file=sys.stderr)
            errori.append(msg)

    pagina_dati = dict(d, da_fare=d["da_fare"] or [], concorsi=d["concorsi"] or [], privati=d["privati"])
    out = CARTELLA / f"riepilogo-{slug}-{giorno.isoformat()}.html"
    out.write_text(genera_pagina(pagina_dati, mostra_concorsi=d["concorsi"] is not None,
                                 mostra_da_fare=d["da_fare"] is not None), encoding="utf-8")
    testo = testo_notifica(d, errori)
    print(f"===== {nome} =====\n{testo}")
    if a.prova:
        print(f"[prova] pagina salvata in {out}\n")
        return
    invia_telegram(testo, out, chat)
    if not a.data:
        ultimo.write_text(adesso.date().isoformat())
    print(f"[{nome}] inviato su Telegram.\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prova", action="store_true")
    ap.add_argument("--sempre", action="store_true", help="ignora l'orario (ma non invia due volte al giorno)")
    ap.add_argument("--forza", action="store_true", help="invia comunque, anche se già inviato oggi")
    ap.add_argument("--data")
    ap.add_argument("--solo", help="manda solo a questa persona (nome come in persone.json)")
    a = ap.parse_args()

    adesso = dt.datetime.now(TZ)
    giorno = dt.date.fromisoformat(a.data) if a.data else adesso.date()
    STATI.mkdir(exist_ok=True)
    errori = 0
    for p in json.loads(PERSONE.read_text(encoding="utf-8")):
        if a.solo and p["nome"].lower() != a.solo.lower():
            continue
        try:
            riepilogo_persona(p, giorno, adesso, a)
        except Exception as ex:  # un problema con una persona non blocca le altre
            print(f"[{p['nome']}] invio non riuscito: {ex}", file=sys.stderr)
            errori += 1
    if errori:
        sys.exit(1)


if __name__ == "__main__":
    main()
