"""Offerte di lavoro di strutture private della provincia di Brescia (non concorsi pubblici).

Fonti:
- Jobijoba (raccoglie gli annunci di molti siti: Synlab, Gruppo San Donato, Poliambulanza, case di cura...)
- Fondazione Poliambulanza, pagina "Lavora con noi"
- Gruppo San Donato (Istituto Clinico Sant'Anna, Città di Brescia, San Rocco), pagine per profilo
- Fatebenefratelli, bandi di selezione (IRCCS San Giovanni di Dio di Brescia)
"""
import datetime as dt
import html
import re
import sys

import requests

# intestazioni da browser normale: alcuni siti (es. Gruppo San Donato) rifiutano le richieste "da programma"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
      "Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]

# per ogni profilo: parole da cercare su Jobijoba, filtro sul titolo dell'annuncio, pagina San Donato
PROFILI = {
    "laboratorio": {
        "ricerche": ["tecnico laboratorio biomedico", "tecnico di laboratorio analisi"],
        # solo laboratori sanitari (non chimica industriale, gomma, alimentare...)
        "titolo": re.compile(r"biomedic|sanitari[oa] di lab|anatomia patologica|analisi cliniche|tecnici di laboratorio|"
                             r"\bTSLB\b|istolog|patologia clinica|microbiolog|ematolog|immunochimic|genetica medica", re.I),
        "scarta": re.compile(r"\bmedico\b(?! ?\w* ?laborator)|biologo|veterinari|stage|tirocinio|commercial|vendit|"
                             r"informatore|gomma|mescole|alimentar|ambiental|cosmetic|metallurg", re.I),
        "san_donato": "tecnico-di-laboratorio",
    },
    "informatica": {
        "ricerche": ["sistemi informativi ospedale", "ingegnere clinico", "it sanità"],
        "titolo": re.compile(r"informatic|\bict\b|sistemi informativi|software|data|ingegnere clinico|biomedical engineer", re.I),
        "scarta": re.compile(r"stage|tirocinio|commercial|vendit", re.I),
        "san_donato": "it",
    },
}


def _pulisci(t):
    t = re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", t or "")
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def _get(url, **kw):
    r = requests.get(url, headers=UA, timeout=45, **kw)
    r.raise_for_status()
    return r.text


def _data_relativa(testo, oggi):
    """'20 novembre', 'Oggi', 'Ieri', 'Più di 30 giorni fa' -> data."""
    t = testo.lower().strip()
    if "oggi" in t:
        return oggi
    if "ieri" in t:
        return oggi - dt.timedelta(days=1)
    m = re.search(r"(\d{1,2}) (" + "|".join(MESI) + ")", t)
    if m:
        d = dt.date(oggi.year, MESI.index(m.group(2)) + 1, int(m.group(1)))
        return d if d <= oggi else d.replace(year=oggi.year - 1)
    return None


def da_jobijoba(ricerca, oggi):
    pagina = _get("https://www.jobijoba.it/query/", params={
        "what": ricerca, "where": "citta-di-Brescia", "where_type": "city", "perimeter": "40", "period": "30_days"})
    out = []
    for blocco in pagina.split('<div class="offer" data-id="')[1:]:
        titolo = re.search(r'class="offer-header-title">(.*?)</p>', blocco, re.S)
        if not titolo:
            continue
        brand = re.search(r'&quot;brand&quot;:&quot;(.*?)&quot;', blocco)
        luogo = re.search(r'icon-map-marker"></span>\s*</span>\s*<span>(.*?)</span>', blocco, re.S)
        data = re.search(r'class="text-primary publication_date">(.*?)</span>', blocco, re.S)
        link = re.search(r'href="((?:https://www\.jobijoba\.it)?/(?:redirect/offer|annunci-di-lavoro)/[^"]+)"', blocco)
        out.append({
            "titolo": _pulisci(titolo.group(1)),
            "azienda": _pulisci(brand.group(1)).replace("\\u2013", "–") if brand else "",
            "luogo": _pulisci(luogo.group(1)) if luogo else "",
            "data": _data_relativa(_pulisci(data.group(1)), oggi) if data else None,
            "link": requests.compat.urljoin("https://www.jobijoba.it", html.unescape(link.group(1))) if link
            else "https://www.jobijoba.it/query/?what=" + requests.utils.quote(ricerca) + "&where=citta-di-Brescia",
            "fonte": "Jobijoba",
        })
    return out


def da_poliambulanza(oggi):
    url = "https://www.poliambulanza.it/lavora-con-noi/poliambulanza-lavora-con-noi"
    s = _get(url)
    out = []
    for m in re.finditer(r'<div class="box_info" id="(id\d+)">\s*<span class="open_info">(.*?)</span>', s, re.S):
        out.append({"titolo": _pulisci(m.group(2)).capitalize() if _pulisci(m.group(2)).isupper() else _pulisci(m.group(2)),
                    "azienda": "Fondazione Poliambulanza", "luogo": "Brescia", "data": None,
                    "link": f"{url}#{m.group(1)}", "fonte": "Poliambulanza"})
    return out


def da_san_donato(sezione, oggi):
    base = "https://www.grupposandonato.it"
    s = _get(f"{base}/lavora-con-noi/{sezione}")
    i = s.find("Posizioni aperte in")
    out = []
    for m in re.finditer(r'<a[^>]+href="(/lavora-con-noi/' + re.escape(sezione) + r'/[^"]+)"[^>]*>(.*?)</a>', s[i:i + 8000], re.S):
        titolo = _pulisci(m.group(2))
        if "brescia" not in titolo.lower():
            continue
        posto, _, struttura = titolo.partition(",")
        out.append({"titolo": posto.strip(), "azienda": "Gruppo San Donato – " + struttura.replace("(Brescia)", "").strip(),
                    "luogo": "Brescia", "data": None, "link": base + m.group(1), "fonte": "Gruppo San Donato"})
    return out


def da_fatebenefratelli(oggi):
    base = "https://www.fatebenefratelli.it"
    t = _pulisci(_get(f"{base}/bandi-di-selezione").replace("</", " | </"))
    out = []
    for m in re.finditer(r"(Bando di selezione[^|]{10,200}?)\s*\|\s*Scadenza:\s*(\d{1,2} \w+ \d{4})", t):
        d = re.match(r"(\d{1,2}) (\w+) (\d{4})", m.group(2))
        try:
            scad = dt.date(int(d.group(3)), MESI.index(d.group(2).lower()) + 1, int(d.group(1)))
        except ValueError:
            scad = None
        if scad and scad < oggi:
            continue
        out.append({"titolo": m.group(1).strip(), "azienda": "Fatebenefratelli – IRCCS San Giovanni di Dio",
                    "luogo": "Brescia", "data": None, "scadenza": scad,
                    "link": f"{base}/bandi-di-selezione", "fonte": "Fatebenefratelli"})
    return out


def cerca(oggi, profilo):
    cfg = PROFILI[profilo]
    tutte, errori = [], []
    passi = [(f"Jobijoba ({r})", lambda r=r: da_jobijoba(r, oggi)) for r in cfg["ricerche"]]
    passi += [("Poliambulanza", lambda: da_poliambulanza(oggi)),
              ("Gruppo San Donato", lambda: da_san_donato(cfg["san_donato"], oggi)),
              ("Fatebenefratelli", lambda: da_fatebenefratelli(oggi))]
    for nome, f in passi:
        try:
            tutte += f()
        except Exception as ex:
            print(f"[privati] {nome} non raggiungibile: {ex}", file=sys.stderr)
            errori.append(nome)
    visti, out = set(), []
    for o in tutte:
        t = o["titolo"]
        # le pagine per profilo di San Donato sono già filtrate per mestiere
        if o["fonte"] != "Gruppo San Donato" and (not cfg["titolo"].search(t) or cfg["scarta"].search(t)):
            continue
        if o.get("data") and (oggi - o["data"]).days > 30:
            continue
        k = (re.sub(r"\W", "", t.lower())[:40], re.sub(r"\W", "", o["azienda"].lower())[:10])
        if k in visti:
            continue
        visti.add(k)
        out.append(o)
    out.sort(key=lambda o: o.get("data") or dt.date.min, reverse=True)
    return out, errori


if __name__ == "__main__":
    oggi = dt.date.today()
    res, err = cerca(oggi, sys.argv[1] if len(sys.argv) > 1 else "laboratorio")
    for o in res:
        print(f"{o['data'] or '-'} | {o['azienda'][:40]} | {o['titolo'][:70]} | {o['luogo']} | {o['fonte']}")
    print("errori:", err)
