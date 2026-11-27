"""Ricerca dei concorsi pubblici da due fonti ufficiali e strutturate.

1. inPA (portale ufficiale del reclutamento pubblico): tutti i bandi aperti, filtrati per sede "Brescia".
   Copre bene comuni, Provincia, Università e altri enti locali.
2. Gazzetta Ufficiale, 4a serie speciale Concorsi ed esami (ultimi 30 giorni): elenco per ente con scadenza.
   Copre la sanità (ASST, ATS, IZSLER), che spesso pubblica solo lì.
"""
import datetime as dt
import html
import re
import sys

import requests

UA = {"User-Agent": "Mozilla/5.0 (riepilogo personale)"}
INPA_API = "https://portale.inpa.gov.it/concorsi-smart/api/concorso-public-area/search-better"
INPA_BANDO = "https://www.inpa.gov.it/bandi-e-avvisi/dettaglio-bando-avviso/?concorso_id={}"
GU = "https://www.gazzettaufficiale.it"

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]

# --- filtri -------------------------------------------------------------------------------
# profilo adatto a un ingegnere informatico
PROFILO = re.compile(r"informatic|\bict\b|sistemi informativi|analista|programmator|sviluppator|"
                     r"transizione digitale|ingegner[ei] (informatic|dell.informazione|gestional|biomedic|clinic)|dirigente ingegnere|"
                     r"data (scien|analyst|engineer)|cyber|sicurezza informatica|statistic", re.I)
# profilo adatto a un tecnico di laboratorio (sanitario, biomedico, di ricerca, universitario)
PROFILO_LAB = re.compile(r"\blaborator|biomedic|analisi cliniche|settore tecnico,? scientifico|"
                         r"collaboratore professionale di ricerca sanitaria|tecnico di ricerca", re.I)
MAI = re.compile(r"(?!x)x")
# cose da scartare anche se il profilo va bene
ESCLUDI = re.compile(r"mobilit[àa]|stabilizzazion|interpello|prestazion[ei] d.opera|borsa|assegno di ricerca|"
                     r"incarico (quinquennale|di direttore|libero)|direttore (di )?struttura|progressione|"
                     r"riservat[oa] (esclusivamente )?al personale interno|comando|ricercatore a tempo determinato|"
                     r"docent[ei]|tirocini", re.I)
# etichetta contrattuale delle università che contiene "informatico" anche per ruoli non informatici
GENERICO = re.compile(r"settore tecnico,? scientifico,? tecnologico,? informatico e dei servizi generali", re.I)
# enti della provincia di Brescia (per la Gazzetta, dove non c'è la sede)
ENTE_BRESCIA = re.compile(r"brescia|bresciano|franciacorta|valcamonica|\bdel garda\b|desenzano|chiari|"
                          r"zooprofilattico.*lombardia", re.I)
SANITA = re.compile(r"\basst\b|\bats\b|socio[- ]sanitari|tutela della salute|zooprofilattico|izs|ospedal|"
                    r"sanitari|spedali|\bareu\b|irccs", re.I)

ABBREVIAZIONI = [
    (r"^Istituto Zooprofilattico Sperimentale.*", "IZSLER"),
    (r"^Azienda Socio[- ]?Sanitaria Territoriale (degli |della |del |di )?", "ASST "),
    (r"^Agenzia (di )?Tutela della Salute (di |della )?", "ATS "),
    (r"^Universit[àa'`]* (degli Studi )?di Brescia$", "Università di Brescia"),
]


PROFILI = {
    "informatica": (PROFILO, GENERICO),
    "laboratorio": (PROFILO_LAB, MAI),
}

# le pagine scaricate restano in memoria: con più persone si scaricano una volta sola
_cache = {}


def _get(url, **kw):
    if ("GET", url) not in _cache:
        r = requests.get(url, headers=UA, timeout=60, **kw)
        r.raise_for_status()
        _cache[("GET", url)] = r.text
    return _cache[("GET", url)]


def _post_json(url, params, corpo):
    k = ("POST", url, str(sorted(params.items())), str(corpo))
    if k not in _cache:
        import time
        for tentativo in range(4):  # inPA ogni tanto risponde con un errore temporaneo
            r = requests.post(url, params=params, json=corpo, headers=UA, timeout=60)
            if r.status_code < 500:
                break
            time.sleep(10 * (tentativo + 1))
        r.raise_for_status()
        _cache[k] = r.json()
    return _cache[k]


def _pulisci(t):
    t = re.sub(r"(?s)<[^>]+>", " ", t or "")
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def _ente(nome):
    nome = _pulisci(nome).strip(" -").replace("«", "").replace("»", "")
    if nome.isupper():
        nome = nome.title()
        nome = re.sub(r"\b(Di|Del|Della|Dei|Degli|Delle|E|Dell'|D')\b", lambda m: m.group(1).lower(), nome)
        nome = re.sub(r"\b(Asst|Ats|Izs\w*)\b", lambda m: m.group(1).upper(), nome)
    for lungo, corto in ABBREVIAZIONI:
        nome = re.sub(lungo, corto, nome, flags=re.I)
    return nome.strip()


def _profilo(testo):
    """Ricava un profilo breve dal titolo del bando."""
    t = _pulisci(testo)
    m = re.search(r"(?:post[oi]|unit[àa]|figur[ae]|profilo)\s+(?:di\s+)?(?:personale\s+)?(?:nel profilo di\s+)?"
                  r"[«\"“]?([^,;.(«»\"“”]{6,90})", t, re.I)
    p = m.group(1) if m else t
    p = re.split(r"\s+(?:a tempo|da assegnare|per la|per l[’']|con rapporto|presso)\b|,\s*(?:a tempo|con rapporto)", p, flags=re.I)[0]
    p = re.sub(r"^nell[’']\s*", "", p.strip(" -–:")).lower()
    if p.startswith("area de"):
        settore = re.search(r"settore\s+([\w-]+)", t, re.I)
        if settore:
            p += f" – settore {settore.group(1).lower()}"
    return (p[:1].upper() + p[1:])[:80] or t[:80]


def _indeterminato(testo):
    """Vero se il bando non è dichiaratamente a tempo determinato.
    Molti riassunti (soprattutto in Gazzetta per la sanità) non scrivono "indeterminato",
    perché i concorsi del ruolo lo sono per definizione: quindi si scarta solo il determinato esplicito."""
    t = testo.lower()
    if "indeterminat" in t:
        return True
    return not re.search(r"\btempo determinato|\bdeterminato\b|formazione e lavoro|\bmesi\)|durata di \d+ (mesi|anni)", t)


def _nome_profilo(c):
    fig = _pulisci(c.get("figuraRicercata"))
    if len(fig) >= 12 and not re.match(r"area d", fig, re.I) and PROFILO.search(fig):
        return (fig[:1].upper() + fig[1:].lower())[:80]
    return _profilo(c.get("titolo"))


# --- inPA ---------------------------------------------------------------------------------
def da_inpa(oggi):
    tutti, pagina = [], 0
    corpo = {"text": "", "categoriaId": None, "regioneId": None, "status": ["OPEN"], "settoreId": None,
             "provinciaCodice": None, "dateFrom": None, "dateTo": None, "livelliAnzianitaIds": None,
             "tipoImpiegoId": None, "salaryMin": None, "salaryMax": None}
    while pagina < 60:
        d = _post_json(INPA_API, {"page": pagina, "size": 100}, corpo)
        tutti += d.get("content", [])
        if d.get("last", True):
            break
        pagina += 1

    out = []
    for c in tutti:
        if "Brescia" not in (c.get("sedi") or []):
            continue
        if any("mobilit" in x.lower() for x in c.get("categorie") or []):
            continue
        testo = " ".join(_pulisci(c.get(k)) for k in ("titolo", "descrizione", "descrizioneBreve", "figuraRicercata"))
        # il profilo si giudica solo da titolo e figura ricercata: nella descrizione compaiono spesso
        # frasi come "conoscenza delle applicazioni informatiche" che valgono per qualsiasi ruolo
        titolo = GENERICO.sub(" ", _pulisci(c.get("titolo")) + " " + _pulisci(c.get("figuraRicercata")))
        if not PROFILO.search(titolo) or ESCLUDI.search(_pulisci(c.get("titolo"))):
            continue
        if not _indeterminato(testo):
            continue
        scad = dt.datetime.fromisoformat(c["dataScadenza"].replace("Z", "+00:00")).date() if c.get("dataScadenza") else None
        if scad and scad < oggi:
            continue
        pub = c.get("dataPubblicazione")
        ente = _ente((c.get("entiRiferimento") or [""])[0])
        out.append({
            "ente": ente,
            "profilo": _nome_profilo(c),
            "scadenza": scad,
            "pubblicazione": dt.date.fromisoformat(pub[:10]) if pub else None,
            "sanita": bool(SANITA.search(ente + " " + testo)),
            "link": INPA_BANDO.format(c["id"]),
            "fonte": "inPA",
            "_testo": testo,
        })
    return out


# --- Gazzetta Ufficiale -------------------------------------------------------------------
def _data_it(s):
    m = re.search(r"(\d{1,2})\s+(" + "|".join(MESI) + r")\s+(\d{4})", s, re.I)
    return dt.date(int(m.group(3)), MESI.index(m.group(2).lower()) + 1, int(m.group(1))) if m else None


def _link_gu(href):
    """Pagina col testo completo dell'avviso (requisiti, dove trovare il bando, contatti)."""
    href = html.unescape(href)
    q = re.search(r"dataPubblicazioneGazzetta=([\d-]+).*?codiceRedazionale=(\w+)", href)
    if not q:
        return GU + href
    return (f"{GU}/atto/vediMenuHTML?atto.dataPubblicazioneGazzetta={q.group(1)}"
            f"&atto.codiceRedazionale={q.group(2)}&tipoSerie=concorsi&tipoVigenza=originario")


def da_gazzetta(oggi):
    elenco = _get(f"{GU}/30giorni/concorsi")
    numeri = sorted(set(re.findall(r"dataPubblicazioneGazzetta=(\d{4}-\d{2}-\d{2})&(?:amp;)?numeroGazzetta=(\d+)", elenco)))
    out = []
    for data, num in numeri:
        a, m, g = data.split("-")
        try:
            testo_gu = _get(f"{GU}/eli/gu/{a}/{m}/{g}/{num}/s4/html")
        except Exception as ex:
            print(f"[concorsi] GU n.{num} non raggiungibile: {ex}", file=sys.stderr)
            continue
        pub = dt.date.fromisoformat(data)
        blocchi = testo_gu.split('<span class="emettitore">')[1:]
        for b in blocchi:
            ente_raw, _, resto = b.partition("</span>")
            if not ENTE_BRESCIA.search(ente_raw):
                continue
            for ris in resto.split('<span class="risultato">')[1:]:
                tipo = _pulisci(re.search(r'<span class="data">(.*?)</span>', ris, re.S).group(1)) if '<span class="data">' in ris else ""
                riapertura = tipo.upper().startswith("RETTIFICA") and re.search(r"riapertura (dei )?termini", ris, re.I)
                if not (tipo.upper().startswith("CONCORSO") or riapertura):
                    continue
                scad = _data_it(tipo)
                link = re.search(r'href="(/atto/concorsi/caricaDettaglioAtto/[^"]+)"', ris)
                ancore = re.findall(r"(?s)<a [^>]*>(.*?)</a>", ris)
                desc = _pulisci(re.sub(r"(?s)<!--.*?-->|<span class=\"(riferimento|pagina)\">.*?</span>", "", ancore[-1])) if ancore else ""
                desc = re.sub(r"\(\d{2}E\d{5}\)", "", desc).strip()
                if not PROFILO.search(GENERICO.sub(" ", desc)) or ESCLUDI.search(desc) or not _indeterminato(desc):
                    continue
                if scad and scad < oggi:
                    continue
                ente = _ente(ente_raw)
                out.append({
                    "ente": ente,
                    "profilo": _profilo(desc),
                    "scadenza": scad,
                    "pubblicazione": pub,
                    "sanita": bool(SANITA.search(ente_raw)),
                    "link": _link_gu(link.group(1)) if link else f"{GU}/eli/gu/{a}/{m}/{g}/{num}/s4/html",
                    "fonte": f"Gazzetta Ufficiale n.{num}",
                    "_testo": desc,
                })
    return out


# --- unione -------------------------------------------------------------------------------
def _chiave(c):
    ente = re.sub(r"[^a-z]", "", c["ente"].lower())[:12]
    return (ente, c["scadenza"])


def cerca(oggi, profilo="informatica"):
    """Concorsi aperti in provincia di Brescia per il profilo indicato (vedi PROFILI)."""
    global PROFILO, GENERICO
    PROFILO, GENERICO = PROFILI[profilo]
    risultati, errori = [], []
    for nome, funz in (("inPA", da_inpa), ("Gazzetta Ufficiale", da_gazzetta)):
        try:
            risultati += funz(oggi)
        except Exception as ex:
            print(f"[concorsi] {nome} non raggiungibile: {ex}", file=sys.stderr)
            errori.append(nome)
    # lo stesso bando può stare su entrambe le fonti: preferisci inPA (pagina del bando più completa)
    visti, unici = {}, []
    for c in sorted(risultati, key=lambda c: c["fonte"] != "inPA"):
        k = _chiave(c)
        if k in visti and c["scadenza"]:
            continue
        visti[k] = c
        unici.append(c)
    for c in unici:
        c["avviso"] = "requisiti: verifica laurea ed esperienza" if re.search(r"dirigent", c["_testo"], re.I) else ""
        del c["_testo"]
    unici.sort(key=lambda c: (not c["sanita"], c["scadenza"] or dt.date.max))
    return unici, errori


if __name__ == "__main__":
    oggi = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today()
    res, err = cerca(oggi, sys.argv[2] if len(sys.argv) > 2 else "informatica")
    for c in res:
        print(f"{'[SAN] ' if c['sanita'] else ''}{c['ente']} – {c['profilo']} | scad {c['scadenza']} | pub {c['pubblicazione']} | {c['fonte']}\n   {c['link']}")
    print("errori:", err)
