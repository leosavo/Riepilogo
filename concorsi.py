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
ESCLUDI = re.compile(r"stabilizzazion|interpello|prestazion[ei] d.opera|borsa|assegno di ricerca|"
                     r"incarico (quinquennale|di direttore|libero)|direttore (di )?struttura|progressione|"
                     r"riservat[oa] (esclusivamente )?al personale interno|ricercatore a tempo determinato|"
                     r"docent[ei]|tirocini", re.I)
# avvisi riservati a chi è già dipendente pubblico (mobilità, comando)
MOBILITA = re.compile(r"mobilit[àa]|\bcomando\b", re.I)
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


# titoli di studio che vanno bene, cercati nei requisiti del bando (PDF)
LAUREA_INFORMATICA = re.compile(r"LM\s?-\s?32\b|\bL\s?-\s?0?8\b|ingegneria informatica|ingegneria dell.?\s?informazione|"
                                r"qualsiasi (diploma di )?laurea|laurea (triennale |magistrale )?in qualsiasi|"
                                r"qualunque (diploma di )?laurea|tutte le (classi di )?laure", re.I)
LAUREA_LAB = re.compile(r"tecnico sanitario di laboratorio|tecniche di laboratorio biomedico|"
                        r"qualsiasi (diploma di )?laurea|qualunque (diploma di )?laurea", re.I)
# nota: la classe L/SNT3 da sola non basta, comprende anche radiologia, audiometria, ecc.

PROFILI = {
    "informatica": (PROFILO, GENERICO, LAUREA_INFORMATICA, False),
    "laboratorio": (PROFILO_LAB, MAI, LAUREA_LAB, True),   # Emily è già dipendente pubblica
}
TITOLO_OK = LAUREA_INFORMATICA
CON_MOBILITA = False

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


INPA_DETTAGLIO = "https://portale.inpa.gov.it/concorsi-smart/api/concorso-public-area/{}"
INPA_MEDIA = "https://portale.inpa.gov.it/api/media/{}"


def testo_bando(cid):
    """Testo del bando inPA: descrizione + PDF del bando (se c'è). Rimane in memoria per il giro."""
    k = ("BANDO", cid)
    if k in _cache:
        return _cache[k]
    testi = []
    try:
        d = requests.get(INPA_DETTAGLIO.format(cid), headers=UA, timeout=60).json()
        testi.append(_pulisci(d.get("descrizione")))
        allegati = d.get("allegati") or []
        allegati.sort(key=lambda a: a.get("tipo") != "BANDO_CONCORSO")
        for a in allegati[:2]:
            r = requests.get(INPA_MEDIA.format(a["mediaId"]), headers=UA, timeout=90)
            if r.ok and r.content[:4] == b"%PDF":
                from pypdf import PdfReader
                import io
                testi.append(" ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages))
                break
    except Exception as ex:
        print(f"[concorsi] bando {cid} non leggibile: {ex}", file=sys.stderr)
    _cache[k] = re.sub(r"\s+", " ", " ".join(testi))
    return _cache[k]


def requisiti_titolo(testo):
    """La parte del bando che parla del titolo di studio richiesto."""
    m = re.search(r"titolo di studio|requisiti specifici|diploma di laurea|laurea (magistrale|specialistica|triennale)",
                  testo, re.I)
    return testo[m.start():m.start() + 4000] if m else ""


def _riassunto_requisito(req):
    m = re.search(r"(?:titolo di studio[^:]{0,40}:|requisiti specifici[^:]{0,60}:)\s*(.{20,220}?)(?:\.\s|;|$)", req, re.I)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:200] if m else ""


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
        e_mobilita = any("mobilit" in x.lower() for x in c.get("categorie") or []) or \
            bool(MOBILITA.search(_pulisci(c.get("titolo"))))
        if e_mobilita and not CON_MOBILITA:
            continue
        testo = " ".join(_pulisci(c.get(k)) for k in ("titolo", "descrizione", "descrizioneBreve", "figuraRicercata"))
        # il profilo si giudica solo da titolo e figura ricercata: nella descrizione compaiono spesso
        # frasi come "conoscenza delle applicazioni informatiche" che valgono per qualsiasi ruolo
        titolo = GENERICO.sub(" ", _pulisci(c.get("titolo")) + " " + _pulisci(c.get("figuraRicercata")))
        if ESCLUDI.search(_pulisci(c.get("titolo"))) or not _indeterminato(testo):
            continue
        scad = dt.datetime.fromisoformat(c["dataScadenza"].replace("Z", "+00:00")).date() if c.get("dataScadenza") else None
        if scad and scad < oggi:
            continue
        # si legge il bando: va bene se il profilo è quello giusto e il titolo di studio non lo esclude,
        # oppure se il bando accetta espressamente il titolo di studio della persona
        req = requisiti_titolo(testo_bando(c["id"]))
        profilo_ok = bool(PROFILO.search(titolo))
        titolo_ok = bool(TITOLO_OK.search(req))
        # bando che elenca titoli specifici (classi di laurea, diplomi di perito/geometra...) senza quello giusto
        restrittivo = bool(re.search(r"\bclass[ei] (di laurea|L|LM)|\bLM\s?-\s?\d|\bL\s?-\s?\d|perito|geometra|"
                                     r"ragioneri|indirizzo|laurea in [a-z]", req, re.I))
        if not (profilo_ok or titolo_ok) or (restrittivo and not titolo_ok):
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
            "mobilita": e_mobilita,
            "requisito": _riassunto_requisito(req),
            "titolo_verificato": titolo_ok,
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
                e_mobilita = tipo.upper().startswith("MOBILIT")
                if not (tipo.upper().startswith("CONCORSO") or riapertura or (e_mobilita and CON_MOBILITA)):
                    continue
                scad = _data_it(tipo)
                link = re.search(r'href="(/atto/concorsi/caricaDettaglioAtto/[^"]+)"', ris)
                ancore = re.findall(r"(?s)<a [^>]*>(.*?)</a>", ris)
                desc = _pulisci(re.sub(r"(?s)<!--.*?-->|<span class=\"(riferimento|pagina)\">.*?</span>", "", ancore[-1])) if ancore else ""
                desc = re.sub(r"\(\d{2}E\d{5}\)", "", desc).strip()
                if MOBILITA.search(desc) and not CON_MOBILITA:
                    continue
                e_mobilita = e_mobilita or bool(MOBILITA.search(desc))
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
                    "mobilita": e_mobilita,
                    "requisito": "",
                    "titolo_verificato": False,
                    "_testo": desc,
                })
    return out


# --- Bollettino Regione Lombardia ---------------------------------------------------------
PAGINE_ENTI = [
    (r"spedali civili", "https://www.asst-spedalicivili.it/servizi/concorsi/concorsi_fase01.aspx"),
    (r"valcamonica", "https://amministrazionedigitale.asst-valcamonica.it/Pages/Bandi/procedure/diconcorso/"),
    (r"franciacorta", "https://www.asst-franciacorta.it"),
    (r"garda", "https://www.asst-garda.it"),
    (r"\(ATS\)|tutela della salute", "https://www.ats-brescia.it"),
    (r"zooprofilattico", "https://www.izsler.it"),
]


def da_burl(oggi):
    import burl
    if "BURL" not in _cache:  # scaricato una volta sola anche con più persone
        _cache["BURL"] = burl.voci_brescia(8)
    out = []
    for v in _cache["BURL"]:
        titolo, testo = v["titolo"], v["testo"]
        e_mobilita = bool(MOBILITA.search(titolo))
        if e_mobilita and not CON_MOBILITA:
            continue
        if ESCLUDI.search(titolo) or not _indeterminato(titolo + " " + testo[:3000]):
            continue
        req = requisiti_titolo(testo)
        profilo_ok = bool(PROFILO.search(GENERICO.sub(" ", titolo)))
        titolo_ok = bool(TITOLO_OK.search(req))
        restrittivo = bool(re.search(r"\bclass[ei]\b|\bLM\s?-\s?\d|\bL\s?-\s?\d|perito|geometra|ragioneri|"
                                     r"indirizzo|laurea in [a-z]", req, re.I))
        if not (profilo_ok or titolo_ok) or (restrittivo and not titolo_ok):
            continue
        scad = burl.scadenza_burl(testo)
        if scad and scad < oggi:
            continue
        if not scad and (oggi - v["data"]).days > 70:  # troppo vecchio: ormai scaduto
            continue
        ente = _ente(re.sub(r"\s*\((ASST|ATS)\)\s*", " ", v["ente"]).replace("Azienda Socio Sanitaria Territoriale", "ASST")
                     .replace("Agenzia di Tutela della Salute", "ATS"))
        link = next((u for p, u in PAGINE_ENTI if re.search(p, v["ente"], re.I)),
                    "https://www.consultazioniburl.servizirl.it/ConsultazioneBurl/")
        out.append({
            "ente": ente, "profilo": _profilo(titolo), "scadenza": scad, "pubblicazione": v["data"],
            "sanita": bool(SANITA.search(v["ente"])), "link": link,
            "fonte": f"BURL n.{v['numero']} del {v['data']:%d/%m}, pag. {v['pagina']}",
            "mobilita": e_mobilita, "requisito": _riassunto_requisito(req), "titolo_verificato": titolo_ok,
            "_testo": titolo,
        })
    return out


# --- unione -------------------------------------------------------------------------------
def _chiave(c):
    ente = re.sub(r"[^a-z]", "", c["ente"].lower())[:12]
    return (ente, c["scadenza"])


def cerca(oggi, profilo="informatica"):
    """Concorsi aperti in provincia di Brescia per il profilo indicato (vedi PROFILI)."""
    global PROFILO, GENERICO, TITOLO_OK, CON_MOBILITA
    PROFILO, GENERICO, TITOLO_OK, CON_MOBILITA = PROFILI[profilo]
    risultati, errori = [], []
    for nome, funz in (("inPA", da_inpa), ("Gazzetta Ufficiale", da_gazzetta), ("Bollettino Lombardia", da_burl)):
        try:
            risultati += funz(oggi)
        except Exception as ex:
            print(f"[concorsi] {nome} non raggiungibile: {ex}", file=sys.stderr)
            errori.append(nome)
    # lo stesso bando può stare su più fonti: si tiene una voce sola, unendo le informazioni
    # (scadenza dalla Gazzetta, requisiti dal Bollettino o da inPA)
    def parole(c):
        return set(w for w in re.findall(r"[a-zà-ù]{5,}", c["profilo"].lower()) if w not in
                   ("posto", "posti", "copertura", "tempo", "indeterminato", "pieno", "professionisti", "salute"))
    unici = []
    for c in sorted(risultati, key=lambda c: {"inPA": 0}.get(c["fonte"], 1 if c["fonte"].startswith("Gazzetta") else 2)):
        gemello = next((u for u in unici if _chiave(u)[0] == _chiave(c)[0] and
                        len(parole(u) & parole(c)) >= min(2, len(parole(c)))), None)
        if gemello:
            if not gemello.get("requisito") and c.get("requisito"):
                gemello["requisito"], gemello["titolo_verificato"] = c["requisito"], c["titolo_verificato"]
            if not gemello.get("scadenza") and c.get("scadenza"):
                gemello["scadenza"] = c["scadenza"]
            continue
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
