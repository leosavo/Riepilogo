"""Sezioni facoltative del riepilogo: qualità dell'aria, pollini, notizie locali."""
import datetime as dt
import html
import re
import xml.etree.ElementTree as ET

import requests

UA = {"User-Agent": "Mozilla/5.0 (riepilogo personale)"}

# Indice europeo della qualità dell'aria (EAQI)
FASCE_AQI = [(20, "buona", "🟢"), (40, "discreta", "🟢"), (60, "moderata", "🟡"),
             (80, "scadente", "🟠"), (100, "molto scadente", "🔴"), (10**9, "pessima", "🟣")]
POLLINI = {"grass_pollen": "graminacee", "birch_pollen": "betulla", "alder_pollen": "ontano",
           "olive_pollen": "olivo", "mugwort_pollen": "artemisia", "ragweed_pollen": "ambrosia"}


def _fascia_aqi(v):
    for soglia, nome, icona in FASCE_AQI:
        if v < soglia:
            return nome, icona
    return FASCE_AQI[-1][1:]


def _livello_polline(granuli):
    # granuli/m³: soglie indicative usate dai bollettini pollinici
    if granuli < 1:
        return None
    if granuli < 10:
        return "bassi"
    if granuli < 50:
        return "medi"
    return "alti"


def leggi_aria(giorno, lat, lon):
    r = requests.get("https://air-quality-api.open-meteo.com/v1/air-quality", headers=UA, timeout=30, params={
        "latitude": lat, "longitude": lon, "timezone": "Europe/Rome",
        "hourly": "european_aqi,pm10,pm2_5," + ",".join(POLLINI),
        "start_date": giorno.isoformat(), "end_date": giorno.isoformat()})
    r.raise_for_status()
    h = r.json()["hourly"]
    ore = [i for i, t in enumerate(h["time"]) if 7 <= int(t[11:13]) <= 21]

    def massimo(k):
        vals = [h[k][i] for i in ore if h.get(k) and h[k][i] is not None]
        return max(vals) if vals else None

    aqi, pm10, pm25 = massimo("european_aqi"), massimo("pm10"), massimo("pm2_5")
    nome, icona = _fascia_aqi(aqi or 0)
    pollini = []
    for k, it in POLLINI.items():
        liv = _livello_polline(massimo(k) or 0)
        if liv:
            pollini.append(f"{it} {liv}")
    return {"aqi": round(aqi) if aqi is not None else None, "qualita": nome, "icona": icona,
            "pm10": round(pm10) if pm10 is not None else None, "pm25": round(pm25) if pm25 is not None else None,
            "pollini": pollini}


FONTI_LOCALI = "(site:giornaledibrescia.it OR site:bresciatoday.it OR site:bresciaoggi.it)"


def leggi_notizie(n=3, ricerca=FONTI_LOCALI):
    """Titoli principali da Google News (raccoglie Giornale di Brescia, BresciaToday, Bresciaoggi...)."""
    r = requests.get("https://news.google.com/rss/search", headers=UA, timeout=30,
                     params={"q": f"{ricerca} when:1d", "hl": "it", "gl": "IT", "ceid": "IT:it"})
    r.raise_for_status()
    out, visti = [], set()
    for item in ET.fromstring(r.content).iter("item"):
        titolo = html.unescape(item.findtext("title") or "").strip()
        fonte = (item.findtext("source") or "").strip()
        if fonte and titolo.endswith(" - " + fonte):
            titolo = titolo[: -len(" - " + fonte)]
        chiave = re.sub(r"\W", "", titolo.lower())[:50]
        if not titolo or chiave in visti:
            continue
        visti.add(chiave)
        out.append({"titolo": titolo, "fonte": fonte, "link": item.findtext("link") or ""})
        if len(out) >= n:
            break
    return out


# --- concorso scuola ----------------------------------------------------------------------
FONTI_SCUOLA = ("(site:orizzontescuola.it OR site:tecnicadellascuola.it OR site:mim.gov.it OR "
                "site:scuolainforma.news OR site:orizzontedocenti.it OR site:skuola.net)")
GRADI = re.compile(r"primaria|infanzia|scuola dell.infanzia|maestr[ae]|ADMM|AAAA|EEEE", re.I)
CONCORSO = re.compile(r"concors|bando|graduatori|prova (scritta|orale)|ammess|calendario|PNRR|reclutamento", re.I)


def leggi_scuola(n=4, giorni=2):
    """Notizie sul concorso docenti, prima quelle su primaria e infanzia."""
    q = f'("concorso docenti" OR "concorso scuola" OR "concorso PNRR" OR "concorso ordinario") {FONTI_SCUOLA} when:{giorni}d'
    r = requests.get("https://news.google.com/rss/search", headers=UA, timeout=30,
                     params={"q": q, "hl": "it", "gl": "IT", "ceid": "IT:it"})
    r.raise_for_status()
    voci, visti = [], set()
    for item in ET.fromstring(r.content).iter("item"):
        titolo = html.unescape(item.findtext("title") or "").strip()
        fonte = (item.findtext("source") or "").strip()
        if fonte and titolo.endswith(" - " + fonte):
            titolo = titolo[: -len(" - " + fonte)]
        chiave = re.sub(r"\W", "", titolo.lower())[:50]
        if not titolo or chiave in visti or not CONCORSO.search(titolo):
            continue
        visti.add(chiave)
        voci.append({"titolo": titolo, "fonte": fonte, "link": item.findtext("link") or "",
                     "focus": bool(GRADI.search(titolo))})
    voci.sort(key=lambda v: not v["focus"])  # prima primaria/infanzia, poi il resto (ordine del feed)
    return voci[:n]


if __name__ == "__main__":
    oggi = dt.date.today()
    print(leggi_aria(oggi, 45.54, 10.22))
    for x in leggi_notizie():
        print(x)
    print("--- scuola")
    for x in leggi_scuola():
        print(x["focus"], x["titolo"], "|", x["fonte"])
