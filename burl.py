"""Bollettino Ufficiale Regione Lombardia, Serie Avvisi e Concorsi: bandi completi (anche mobilità) degli enti bresciani."""
import base64, datetime as dt, io, re, sys
import requests
from pypdf import PdfReader

API = "https://www.consultazioniburl.servizirl.it/ConsultazioneBurl/api"
UA = {"User-Agent": "Mozilla/5.0 (riepilogo personale)"}
ENTE_BS = re.compile(r"\(BS\)|spedali civili|franciacorta|asst\)? del garda|valcamonica|\(ATS\) (di )?brescia|"
                     r"tutela della salute.{0,10}brescia|zooprofilattico|provincia di brescia|universit.{1,20}brescia", re.I)
INIZIO_TITOLO = re.compile(r"\b(Concorso|Avviso|Bando|Graduatori|Selezione|Riapertura|Mobilit|Proroga|Sorteggio|Diario|"
                           r"Esito|Esiti|Rettifica|Revoca|Nomina|Calendario|Ammissione|Elenco|Procedura|Indizione|"
                           r"Pubblicazione|Approvazione|Comunicazione|Estratto|Convocazione|Modifica|Annullamento)", re.I)
UTILE = re.compile(r"^(Concorso|Avviso|Bando|Selezione|Riapertura|Mobilit|Procedura|Indizione)", re.I)
INUTILE = re.compile(r"graduatori|sorteggio|diario|esit[oi]|nomina|calendario|ammissione|convocazione|annullamento|"
                     r"revoca|incarico (quinquennale|di direzione|di direttore)|direttore (di )?struttura|stabilizzazion|"
                     r"libero.professional|borsa|tirocini", re.I)


def bollettini(n=8):
    r = requests.put(f"{API}/ricerca", params={"offset": 0, "limit": 40}, headers=UA, timeout=60,
                     json={"anno": str(dt.date.today().year), "serie": "Serie Avvisi e Concorsi"})
    r.raise_for_status()
    lista = [b for b in r.json().get("lista", []) if b.get("serie") == "Serie Avvisi e Concorsi"]
    if len(lista) < n:  # inizio anno: prendi anche l'anno prima
        r = requests.put(f"{API}/ricerca", params={"offset": 0, "limit": 40}, headers=UA, timeout=60,
                         json={"anno": str(dt.date.today().year - 1), "serie": "Serie Avvisi e Concorsi"})
        if r.ok:
            lista += [b for b in r.json().get("lista", []) if b.get("serie") == "Serie Avvisi e Concorsi"]
    lista.sort(key=lambda b: b["dataPubblicazione"], reverse=True)
    return lista[:n]


def pdf_bollettino(id_burl):
    r = requests.get(f"{API}/download", params={"id": id_burl}, headers=UA, timeout=300)
    r.raise_for_status()
    return PdfReader(io.BytesIO(base64.b64decode(r.json()["fileByte"])))


def voci_sommario(pdf):
    """Voci della sezione C) CONCORSI del sommario: (ente, titolo, pagina)."""
    testo = ""
    for i in range(min(25, len(pdf.pages))):
        t = pdf.pages[i].extract_text() or ""
        testo += " " + t
        if re.search(r"\bD\)\s+[A-Z]{4,}|\bE\)\s+[A-Z]{4,}", t) and "C) CONCORSI" in testo:
            break
    testo = re.sub(r"\s+", " ", testo)
    a = testo.find("C) CONCORSI")
    if a < 0:
        return []
    sez = testo[a + len("C) CONCORSI"):]
    sez = re.split(r"\s[D-Z]\) [A-Z]{4,}", sez)[0]
    voci = []
    for m in re.finditer(r"(.+?)\s?(?:\.\s?){4,}\s*(\d+)\s", sez + " "):
        riga = m.group(1).strip()
        k = INIZIO_TITOLO.search(riga)
        if not k:
            continue
        ente, titolo = riga[:k.start()].strip(), riga[k.start():].strip()
        if not ente and voci:  # stesso ente della voce precedente
            ente = voci[-1][0]
        voci.append((ente, titolo, int(m.group(2))))
    return voci


def testo_pagine(pdf, da, a):
    return re.sub(r"\s+", " ", " ".join((pdf.pages[i].extract_text() or "") for i in range(max(0, da - 1), min(a, len(pdf.pages)))))


def scadenza_burl(testo):
    mesi = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
            "ottobre", "novembre", "dicembre"]
    m = re.search(r"(?:entro|scadenza|termine)[^.]{0,80}?(\d{1,2})[./](\d{1,2})[./](\d{4})", testo, re.I)
    if m:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = re.search(r"(?:entro|scadenza|termine)[^.]{0,80}?(\d{1,2})\s+(" + "|".join(mesi) + r")\s+(\d{4})", testo, re.I)
    if m:
        return dt.date(int(m.group(3)), mesi.index(m.group(2).lower()) + 1, int(m.group(1)))
    return None


def voci_brescia(n=8):
    """Tutte le voci utili degli enti bresciani negli ultimi n bollettini, con il testo del bando."""
    out = []
    for b in bollettini(n):
        try:
            pdf = pdf_bollettino(b["idBurl"])
        except Exception as ex:
            print(f"[burl] bollettino {b['numeroBurl']} non scaricabile: {ex}", file=sys.stderr)
            continue
        voci = voci_sommario(pdf)
        for i, (ente, titolo, pag) in enumerate(voci):
            if not ENTE_BS.search(ente) or not UTILE.search(titolo) or INUTILE.search(titolo):
                continue
            fine = voci[i + 1][2] if i + 1 < len(voci) and voci[i + 1][2] > pag else pag + 6
            out.append({"ente": ente, "titolo": titolo, "pagina": pag,
                        "testo": testo_pagine(pdf, pag, min(fine, pag + 12)),
                        "numero": b["numeroBurl"], "data": dt.date.fromisoformat(b["dataPubblicazione"]),
                        "id_burl": b["idBurl"]})
    return out


if __name__ == "__main__":
    for v in voci_brescia(int(sys.argv[1]) if len(sys.argv) > 1 else 2):
        print(v["data"], "|", v["ente"][:50], "|", v["titolo"][:120], "| p.", v["pagina"], "| scad", scadenza_burl(v["testo"]))
