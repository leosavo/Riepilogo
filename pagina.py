"""Genera la pagina HTML del riepilogo a partire dal dizionario dei dati."""
import html

COL={"Leonardo":"#4F7DF3","tu":"#4F7DF3","Annalisa":"#E0679A","Elena":"#2FB38A","Emily":"#F2A33A","tutti":"#8E7CF0"}
def col(p): return COL.get(p,"#9AA3AF")
ICON={"sole":"☀️","poco nuvoloso":"🌤️","nuvoloso":"☁️","coperto":"☁️","nebbia":"🌫️","pioggia":"🌧️","pioviggine":"🌦️","temporale":"⛈️","neve":"❄️"}
def ic(c): return ICON.get(c.lower(),"🌡️")
def genera_pagina(d, mostra_concorsi=True, mostra_da_fare=True):
    w=d.get("meteo") or {"luogo":"Bagnolo Mella","cond":"","descr":"Meteo non disponibile","max":"–","min":"–","orario":[]}
    hours="".join(f'<div class="h"><div class="ht">{h["ora"]}:00</div><div class="hi">{ic(h["cond"])}</div><div class="hv">{h["temp"]}°</div><div class="hp">{h.get("pioggia",0)}%</div></div>' for h in w["orario"])
    ev=""
    for e in sorted(d["impegni"],key=lambda e:e["ora"]):
        p=e["chi"]; c=col(p); name="Tu" if p in (d.get("nome","Leonardo"),"tu") else ("Tutti" if p=="tutti" else p)
        ev+=f'<div class="pg" style="background:{c}1F;border-color:{c}66;border-left:5px solid {c}"><div class="ph"><span class="av" style="background:{c}">{html.escape(name[0])}</span><span class="pnm" style="color:{c}">{html.escape(name)}</span><span class="cnt">{html.escape(e["ora"])}</span></div><div class="pn">{html.escape(e["titolo"])}</div>'+(f'<div class="pd" style="margin-left:34px">{html.escape(e["note"])}</div>' if e.get("note") else "")+'</div>'
    if not d["impegni"]: ev='<div class="empty">Nessun impegno in calendario</div>'
    td=""
    for i,t in enumerate(d.get("da_fare",[])):
        td+=f'<label class="td"><input type="checkbox" data-k="{html.escape(t)}"><span>{html.escape(t)}</span></label>'
    if not d.get("da_fare"): td='<div class="empty">Lista vuota</div>'
    cc=""
    for c in d["concorsi"]:
        tag='<span class="new">NUOVO</span>' if c.get("nuovo") else ""
        san='<span class="san">Sanità</span>' if c.get("sanita") else ""
        warn=f'<div class="warn">⚠️ {html.escape(c["avviso"])}</div>' if c.get("avviso") else ""
        if c.get("requisito"):
            spunta = "✓ " if c.get("titolo_verificato") else ""
            warn += f'<div class="req">{spunta}Titolo richiesto: {html.escape(c["requisito"])}</div>'
        cc+=f'<a class="cc" href="{html.escape(c.get("link","#"))}"><div class="ct">{tag}{san}<span class="sc">scad. {html.escape(c["scadenza"])}</span></div><div class="cn">{html.escape(c["profilo"])}</div><div class="ce">{html.escape(c["ente"])}</div>{warn}</a>'
    if not d["concorsi"]: cc='<div class="empty">Nessun concorso aperto con i tuoi filtri</div>'
    sez_td = f'<div class="card"><div class="lbl">Da fare</div>{td}</div>' if mostra_da_fare else ""
    pv=""
    for o in d.get("privati") or []:
        tag='<span class="new">NUOVO</span>' if o.get("nuovo") else ""
        info=" · ".join(x for x in (o.get("luogo",""), ("pubblicata il "+o["quando"]) if o.get("quando") else "", ("scad. "+o["scadenza"]) if o.get("scadenza") else "") if x)
        pv+=f'<a class="cc" href="{html.escape(o["link"])}"><div class="ct">{tag}<span class="sc">{html.escape(info)}</span></div><div class="cn">{html.escape(o["titolo"])}</div><div class="ce">{html.escape(o["azienda"])}</div></a>'
    if d.get("privati") is not None and not pv: pv='<div class="empty">Nessuna offerta al momento</div>'
    sez_pv = f'<div class="card"><div class="lbl">Offerte nel privato</div>{pv}</div>' if d.get("privati") is not None else ""
    a=d.get("aria")
    riga_aria=""
    if a:
        pol=", ".join(a["pollini"]) if a["pollini"] else "assenti"
        pm=f" · PM10 {a['pm10']} µg/m³" if a.get("pm10") is not None else ""
        riga_aria=f'<div class="aria">{a["icona"]} Qualità dell\'aria <b>{html.escape(a["qualita"])}</b>{pm}<br>🌼 Pollini: {html.escape(pol)}</div>'
    nz="".join(f'<a class="cc" href="{html.escape(x["link"])}"><div class="cn">{html.escape(x["titolo"])}</div><div class="ce">{html.escape(x.get("fonte",""))}</div></a>' for x in d.get("notizie") or [])
    sc=d.get("scuola")
    scv="".join(f'<a class="cc" href="{html.escape(x["link"])}"><div class="cn">{html.escape(x["titolo"])}</div><div class="ce">{html.escape(x.get("fonte",""))}</div></a>' for x in sc or [])
    if sc is not None and not scv: scv='<div class="empty">Nessuna novità da ieri</div>'
    sez_sc=f'<div class="card"><div class="lbl">Concorso scuola · infanzia e primaria</div>{scv}</div>' if sc is not None else ""
    sez_nz=f'<div class="card"><div class="lbl">Notizie da Brescia</div>{nz}</div>' if nz else ""
    sez_cc = f'<div class="card"><div class="lbl">Concorsi aperti</div>{cc}</div>' if mostra_concorsi else ""
    page=f'''<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(d["data"])}</title><style>
    :root{{--bg:#0F1115;--card:#181B22;--txt:#ECEEF2;--mut:#8B93A1;--line:#262A33}}
    @media (prefers-color-scheme:light){{:root{{--bg:#F4F5F8;--card:#FFF;--txt:#14171C;--mut:#6B7280;--line:#E6E8EC}}}}
    *{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--txt);font:15px/1.4 -apple-system,system-ui,Segoe UI,Roboto,sans-serif;padding:18px 14px 40px}}
    h1{{font-size:26px;margin:4px 2px 2px;letter-spacing:-.3px}}.sub{{color:var(--mut);margin:0 2px 16px}}
    .card{{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin-bottom:14px}}
    .lbl{{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.8px;color:var(--mut);margin-bottom:10px}}
    .wx{{display:flex;align-items:center;gap:14px}}.big{{font-size:44px}}.tt{{font-size:30px;font-weight:600}}.tt span{{color:var(--mut);font-weight:400;font-size:20px}}.wd{{color:var(--mut)}}
    .hours{{display:flex;gap:8px;overflow-x:auto;margin-top:14px;padding-bottom:4px}}.h{{min-width:54px;text-align:center;background:var(--bg);border-radius:12px;padding:8px 4px}}
    .ht{{font-size:12px;color:var(--mut)}}.hi{{font-size:20px;margin:2px 0}}.hv{{font-weight:600}}.hp{{font-size:11px;color:#5AA9F0}}
    .pg{{border:1px solid;border-radius:14px;padding:10px 12px 8px;margin-bottom:10px}}.ph{{display:flex;align-items:center;gap:8px;margin-bottom:6px}}.av{{width:26px;height:26px;border-radius:50%;color:#fff;font-weight:700;font-size:13px;display:flex;align-items:center;justify-content:center}}.pnm{{font-weight:700;font-size:16px}}.cnt{{margin-left:auto;font-size:14px;font-weight:600;font-variant-numeric:tabular-nums}}.pe{{display:flex;gap:10px;padding:5px 0}}.pt{{font-variant-numeric:tabular-nums;color:var(--mut);font-size:13px;min-width:84px}}.pn{{font-weight:600;font-size:16px;margin:0 0 2px 34px}}.pd{{font-size:12px;color:var(--mut);margin-top:2px}}.td{{display:flex;gap:12px;align-items:center;padding:9px 2px;border-bottom:1px solid var(--line);cursor:pointer}}.td:last-child{{border-bottom:0}}.td input{{width:20px;height:20px;accent-color:#4F7DF3}}.td input:checked+span{{text-decoration:line-through;color:var(--mut)}}.ev{{display:flex;align-items:center;gap:12px;border-left:4px solid;padding:10px 0 10px 12px;border-bottom:1px solid var(--line)}}.ev:last-child{{border-bottom:0}}
    .et{{font-variant-numeric:tabular-nums;color:var(--mut);font-size:13px;min-width:78px}}.eb{{flex:1}}.en{{font-weight:600}}.ed{{font-size:12px;color:var(--mut)}}
    .chip{{font-size:12px;font-weight:600;padding:3px 9px;border-radius:99px;white-space:nowrap}}
    .legend{{display:flex;flex-wrap:wrap;gap:10px;margin-top:10px;font-size:12px;color:var(--mut)}}.lg i{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}}
    .cc{{display:block;text-decoration:none;color:inherit;background:var(--bg);border-radius:14px;padding:12px;margin-bottom:8px}}
    .ct{{display:flex;gap:6px;align-items:center;margin-bottom:4px}}.new{{background:#E5484D;color:#fff;font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px}}
    .san{{background:#2FB38A22;color:#2FB38A;font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px}}.sc{{margin-left:auto;font-size:12px;color:var(--mut)}}
    .cn{{font-weight:600}}.ce{{font-size:13px;color:var(--mut)}}.aria{{margin-top:12px;font-size:14px;color:var(--mut);line-height:1.6}}.aria b{{color:var(--txt)}}.req{{font-size:12px;color:var(--mut);margin-top:4px}}.warn{{font-size:12px;color:#E0A43A;margin-top:4px}}.empty{{color:var(--mut);padding:6px 0}}
    </style></head><body>
    <h1>{html.escape(d["data"])}</h1><p class="sub">Buongiorno {html.escape(d.get("nome",""))}</p>
    <div class="card"><div class="lbl">Meteo · {html.escape(w["luogo"])}</div><div class="wx"><div class="big">{ic(w["cond"])}</div><div><div class="tt">{w["max"]}° <span>/ {w["min"]}°</span></div><div class="wd">{html.escape(w["descr"])}</div></div></div><div class="hours">{hours}</div>{riga_aria}</div>
    <div class="card"><div class="lbl">Impegni</div>{ev}</div>
    {sez_td}
    {sez_cc}
{sez_pv}
{sez_sc}
{sez_nz}
    <script>document.querySelectorAll(".td input").forEach(function(b){{var k="todo:"+b.dataset.k;try{{b.checked=localStorage.getItem(k)==="1"}}catch(e){{}}b.addEventListener("change",function(){{try{{localStorage.setItem(k,b.checked?"1":"0")}}catch(e){{}}}})}})</script></body></html>'''
    return page

