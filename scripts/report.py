#!/usr/bin/env python3
"""Render a flight-search report (report.json) as a single static HTML page.

Usage: report.py flight-report/report.json flight-report/index.html

The page has a recommendation, an options table, a timeline of every option across the
day (origin time above, destination time below), and a card per option with a fixed grid
of six facts (changes, refund, fare, seat, bags, journey), flags for the exceptions (early
start, missed arrival need, upgrades, late-running flights), and a Book button that
reaches book_listener.py.

Times in report.json are ISO 8601 with the airport's UTC offset ("2026-12-18T12:50-08:00").
Prices are plain numbers in the report's currency; an option without a price shows
"Price not checked". examples/report.json shows every field.
"""
import html
import json
import math
import pathlib
import secrets
import sys
from datetime import datetime, timedelta, timezone

DEFAULT_FONTS = {
    "display": "Public Sans", "text": "Public Sans",
    "href": "https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&display=swap",
}

# Line icons, 24×24, stroke-based (drawn after Lucide's shapes).
ICONS = {
    "change": '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/><path d="m9 16 2 2 4-4"/>',
    "nochange": '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/><path d="m14 14-4 4"/><path d="m10 14 4 4"/>',
    "refund": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>',
    "fare": '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2"/><path d="M13 17v2"/><path d="M13 11v2"/>',
    "seat": '<path d="M19 9V6a2 2 0 0 0-2-2H7a2 2 0 0 0-2 2v3"/><path d="M3 16a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-5a2 2 0 0 0-4 0v1.5a.5.5 0 0 1-.5.5h-9a.5.5 0 0 1-.5-.5V11a2 2 0 0 0-4 0z"/><path d="M5 18v2"/><path d="M19 18v2"/>',
    "bag": '<rect x="6" y="7" width="12" height="14" rx="2"/><path d="M9 7V4h6v3"/><path d="M10 11v6"/><path d="M14 11v6"/>',
    "stops": '<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "land": '<path d="M2 22h20"/><path d="M3.77 10.77 2 9l2-4.5 1.1.55c.55.28.9.84.9 1.45s.35 1.17.9 1.45L8 8.5l3-6 1.05.53a2 2 0 0 1 1.09 1.52l.72 5.4a2 2 0 0 0 1.09 1.52l4.4 2.2c.42.22.78.55 1.01.96l.6 1.03c.49.88-.06 1.98-1.06 2.1l-1.18.15c-.47.06-.95-.02-1.37-.24L4.29 11.15a2 2 0 0 1-.52-.38Z"/>',
    "depart": '<path d="M2 22h20"/><path d="M6.36 17.4 4 17l-2-4 1.1-.55a2 2 0 0 1 1.8 0l.17.1a2 2 0 0 0 1.8 0L8 12 5 6l.9-.45a2 2 0 0 1 2.09.2l4.02 3a2 2 0 0 0 2.1.2l4.19-2.06a2.41 2.41 0 0 1 1.73-.17L21 7a1.4 1.4 0 0 1 .87 1.99l-.38.76c-.23.46-.6.84-1.07 1.08L7.58 17.2a2 2 0 0 1-1.22.18Z"/>',
    "upgrade": '<circle cx="12" cy="12" r="10"/><path d="m16 12-4-4-4 4"/><path d="M12 16V8"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
}

CSS = """
:root{--bg:#eae9e4;--card:#ffffff;--ink:#191917;--line:#dad8d0;--accent:#0d6767;--pick:#d9ebe8;--chip:#eceae4;
--shadow:rgba(30,30,20,.07);--ok:#2f6b3a;--ok-bg:#e0eee0;--mid:#7f540a;--mid-bg:#f4e6c6;--bad:#9a2f2f;--bad-bg:#f6dedb;--bar:#5d5c56}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#121211;--card:#1b1b19;--ink:#ecebe6;--line:#33332f;
--accent:#79d0cc;--pick:#17282a;--chip:#262623;--shadow:rgba(0,0,0,.35);--ok:#a3d3a8;--ok-bg:#1e3222;--mid:#ecc57c;--mid-bg:#3a2e17;--bad:#f2a49b;--bad-bg:#3e2220;--bar:#9b9a93}}
*{box-sizing:border-box}
button{font:inherit}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 var(--font-text),system-ui,sans-serif}
main{max-width:1080px;margin:0 auto;padding:32px 16px 80px}
h1,h2{font-family:var(--font-display),system-ui,sans-serif;font-weight:700;letter-spacing:-.01em;margin:0}
h1{font-size:2.1rem;line-height:1.1}
h2{font-size:1.45rem;line-height:1.2}
h3{font-size:1rem;margin:0 0 8px;font-weight:600}
a{color:var(--accent)}
.sub{margin:6px 0 24px;text-wrap:pretty}
.card{background:var(--card);border-radius:16px;box-shadow:0 0 0 1px var(--line),0 1px 2px var(--shadow),0 8px 24px var(--shadow)}
.rec{background:var(--pick);border-radius:14px;padding:18px 20px;margin-bottom:24px}
.rec .k{font-size:.74rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--accent);margin:0 0 2px}
.rec h2{margin-bottom:4px}.rec .total{font-weight:600;color:var(--accent);margin:0 0 6px}.rec p:last-child{margin:0}
table{width:100%;border-collapse:collapse;overflow:hidden;margin-bottom:28px;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}
tr:last-child td{border-bottom:0}
th{font-size:.78rem;text-transform:uppercase;letter-spacing:.05em;font-weight:600}
td.r,th.r{text-align:right}
tr.pick td{background:var(--pick);font-weight:600}
td a{color:inherit;text-decoration:none}
table.opts tbody tr{cursor:pointer}table.opts tbody tr:hover td{background:var(--chip)}table.opts tbody tr.pick:hover td{background:var(--pick)}
table.opts tbody tr:hover td:first-child a{text-decoration:underline}
.nowrap{white-space:nowrap}
.logo{width:20px;height:20px;border-radius:4px;vertical-align:-4px;margin-right:6px;background:#fff}
.num{display:inline-grid;place-items:center;flex:none;width:28px;height:28px;border-radius:50%;border:2px solid var(--ink);font:700 .85rem/1 var(--font-text),sans-serif;margin-right:10px;vertical-align:3px}
.num.pick{background:var(--accent);border-color:var(--accent);color:var(--card)}
.num.sm{width:22px;height:22px;font-size:.72rem;margin-right:8px;vertical-align:0;border-width:1.5px}
.tl{padding:16px 20px 14px;margin-bottom:32px;--lab:220px}
.tl h2{font-size:1.1rem;margin-bottom:10px}
.tl-axis,.tl-row{display:grid;grid-template-columns:var(--lab) minmax(0,1fr);align-items:center}
.tl-axis{font-size:.78rem;font-weight:600;min-height:22px}
.tl-axis .z{font-size:.74rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;line-height:1.15;padding-right:8px}
.tl-scale span.first{transform:none}.tl-scale span.last{transform:translateX(-100%)}
.tl-scale{position:relative;height:100%}
.tl-scale span{position:absolute;top:2px;transform:translateX(-50%);white-space:nowrap;font-variant-numeric:tabular-nums}
.tl-scale span.day{font-weight:700}
.tl-body{position:relative}
.tl-grid{position:absolute;top:0;bottom:0;left:var(--lab);right:0;pointer-events:none}
.tl-grid i{position:absolute;top:0;bottom:0;border-left:1px solid var(--line)}
.tl-grid i.day{border-left:1.5px solid var(--bar)}
.tl-grid b{position:absolute;top:0;bottom:0;background:var(--ok-bg);opacity:.55}
.tl-row{min-height:46px;color:inherit;text-decoration:none;border-radius:8px}
.tl-row:hover{background:var(--chip)}
.tl-row.pick{background:var(--pick)}
.tl-lab{display:flex;align-items:center;padding:4px 8px 4px 4px;font-size:.88rem;line-height:1.25;min-width:0}
.tl-lab small{display:block;font-size:.78rem}
.tl-lab .alt{display:none;font-size:.74rem;font-style:normal}
.tl-track{position:relative;height:46px}
.seg{position:absolute;top:15px;height:16px;border-radius:5px;background:var(--bar)}
.tl-row.pick .seg{background:var(--accent)}
.lay{position:absolute;top:22px;height:0;border-top:2px dotted var(--bar)}
.lay span{position:absolute;top:-21px;left:50%;transform:translateX(-50%);font-size:.7rem;font-weight:600;white-space:nowrap}
.tl-key{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:.8rem;margin:8px 0 0 var(--lab)}
.tl-key span{display:inline-flex;align-items:center;gap:6px}
.tl-key i{display:inline-block;width:22px;height:10px;border-radius:3px;background:var(--bar)}
.tl-key i.l{height:0;border-top:2px dotted var(--bar);border-radius:0;background:none}
.tl-key i.n{background:var(--ok-bg);height:12px}
.seg.gnd{opacity:.38}
.tl-key i.g{opacity:.38}
.opt{margin-bottom:24px;padding:18px 20px 16px;scroll-margin-top:16px}
.opt.pickcard{box-shadow:0 0 0 2px var(--accent),0 8px 24px var(--shadow)}
.opt.flash{box-shadow:0 0 0 3px var(--accent),0 8px 24px var(--shadow);transition:box-shadow .3s}
.opt-head{display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"ttl price" "facts facts";column-gap:20px;align-items:start}
.opt-head .ttl{grid-area:ttl}.opt-head .priceblock{grid-area:price}.opt-head .factbox{grid-area:facts}
.opt-head h2{display:flex;align-items:flex-start;gap:0}
.opt-head h2 .nm{flex:1;min-width:0;text-wrap:balance}
.opt-head h2 .num,.opt-head h2 .logo{margin-top:2px}
.opt-head h2 .logo{width:26px;height:26px;margin-right:8px}
.when{margin:6px 0 10px;font-variant-numeric:tabular-nums;text-wrap:pretty}
.priceblock{text-align:right}
.priceblock .p{font-size:1.45rem;font-weight:700;font-variant-numeric:tabular-nums;line-height:1.2;margin:0}
.priceblock .p.none{font-size:1rem}
.priceblock .pn{font-size:.85rem;margin:2px 0 0 auto;max-width:200px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 0;padding:0;list-style:none}
.factbox{margin:2px 0 14px}
.facts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr)) minmax(0,1.2fr) repeat(3,minmax(0,1fr));gap:0;margin:0;border:1px solid var(--line);border-radius:10px;overflow:hidden}
.facts .f{padding:8px 12px;border-left:1px solid var(--line);min-width:0}
.facts .f:first-child{border-left:0}
.facts dt{font-size:.72rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;margin-bottom:3px}
.facts dd{margin:0;display:flex;gap:6px;align-items:flex-start;font-size:.9rem;font-weight:600;line-height:1.3;min-height:2.4em}
.facts dd svg{width:16px;height:16px;margin-top:1px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;flex:none}
.facts .fs{display:block;font-size:.8rem;font-weight:400;color:var(--ink)}
.facts .ok dd{color:var(--ok)}.facts .mid dd{color:var(--mid)}.facts .bad dd{color:var(--bad)}
.facts .unk dd>span{font-weight:400;font-style:italic}
.facts .ok dd .fs,.facts .mid dd .fs,.facts .bad dd .fs{color:var(--ink)}
.chips li{display:inline-flex;align-items:center;gap:5px;font-size:.8rem;font-weight:500;background:var(--chip);border:1px solid transparent;border-radius:99px;padding:3px 10px 3px 7px}
.chips svg{width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;flex:none}
.chips li.ok{color:var(--ok);background:var(--ok-bg)}
.chips li.mid{color:var(--mid);background:var(--mid-bg)}
.chips li.bad{color:var(--bad);background:var(--bad-bg)}
.chips li.unk{border-color:var(--bar);border-style:dashed;background:transparent}
.legs{list-style:none;margin:0 0 12px;padding:0;border-top:1px solid var(--line)}
.legs li{display:grid;grid-template-columns:150px minmax(0,1fr);gap:2px 14px;padding:8px 0;border-bottom:1px solid var(--line);font-size:.9rem;font-variant-numeric:tabular-nums}
.legs .fn{font-weight:600}
.verdict{margin:0 0 6px}
.delta{margin:0 0 4px;font-size:.92rem}
.actions{display:flex;flex-wrap:wrap;align-items:center;gap:6px 16px;margin-top:10px}
.actions a{font-size:.9rem;padding:12px 0}
.bookbtn{font-weight:600;font-size:.88rem;color:var(--accent);background:transparent;border:1.5px solid var(--accent);border-radius:99px;padding:7px 16px;min-height:44px;cursor:pointer}
.bookbtn{min-width:180px}
.bookbtn:hover{background:var(--pick)}
.bookbtn.sent{background:var(--accent);color:var(--card)}
.bookbtn:disabled{cursor:default}
.booktext{flex-basis:100%;font-size:.8rem;margin:2px 0 0;padding:8px 10px;background:var(--chip);border-radius:8px;user-select:all;overflow-wrap:anywhere}
.also{padding:16px 20px}
.also h2{font-size:1.1rem;margin-bottom:6px}
.also ul{margin:0;padding-left:20px}.also li{margin:3px 0}
.bookbtn:focus-visible,a:focus-visible,.tl-row:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:720px){
 h1{font-size:1.7rem}
 table.opts,table.opts tbody{display:block}
 table.opts thead{display:none}
 table.opts tr{display:block;border-bottom:1px solid var(--line);padding:8px 12px}
 table.opts tr.pick{background:var(--pick)}
 table.opts td{display:block;border:0;padding:1px 0;background:transparent}
 table.opts td.r{text-align:left}
 table.opts td[data-l]::before{content:attr(data-l) ": "}
 .tl{--lab:118px;padding:14px 10px}
 .tl-lab small{display:none}
 .tl-lab .alt{display:block}
 .tl-scale span.odd:not(.day){display:none}
 .lay span{display:none}
 .tl-key{margin-left:0}
 .opt{padding:16px 14px}
 .opt-head{grid-template-columns:1fr;grid-template-areas:"ttl" "price" "facts"}
 .opt-head .when{margin-bottom:6px}
 .facts{grid-template-columns:repeat(2,minmax(0,1fr))}
 .facts .f{border-left:0;border-top:1px solid var(--line)}
 .facts .f:nth-child(-n+2){border-top:0}
 .facts .f:nth-child(even){border-left:1px solid var(--line)}
 .priceblock{margin-bottom:12px}
 .priceblock{text-align:left}.priceblock .pn{margin-left:0}
 .legs li{grid-template-columns:1fr}
 .legs li.conn{padding-left:0}
}
"""

BOOK_JS = """
document.addEventListener('click',async ev=>{const b=ev.target.closest('.bookbtn');if(!b||b.disabled)return;
 const d=JSON.parse(b.dataset.book);b.disabled=true;b.textContent='Sending…';
 try{const r=await fetch('http://127.0.0.1:'+BOOK.port+'/book',{method:'POST',headers:{'Content-Type':'text/plain'},body:JSON.stringify({...d,token:BOOK.token}),signal:AbortSignal.timeout(4000)});
  const j=await r.json();if(!j.ok)throw 0;b.textContent='Sent to the agent';b.classList.add('sent');}
 catch(e){const t='Book: '+d.option+', '+d.date+', '+d.fare+', '+d.price+' via '+d.where+(d.url?' ('+d.url+')':'');
  let p=b.parentElement.querySelector('.booktext');if(!p){p=document.createElement('p');p.className='booktext';b.parentElement.append(p);}p.textContent=t;
  const copied=await Promise.race([navigator.clipboard.writeText(t).then(()=>true,()=>false),new Promise(r=>setTimeout(()=>r(false),1000))]);
  b.textContent=copied?'Copied for the agent':'Copy the line below';b.classList.toggle('sent',copied);
  b.disabled=false;}});
document.addEventListener('click',ev=>{const r=ev.target.closest('table.opts tbody tr');if(!r||ev.target.closest('a'))return;r.querySelector('a').click();});
document.addEventListener('click',ev=>{const a=ev.target.closest('a[href^="#option-"]');if(!a)return;
 const t=document.querySelector(a.getAttribute('href'));if(!t)return;ev.preventDefault();
 t.scrollIntoView({behavior:'smooth',block:'start'});history.replaceState(null,'',a.getAttribute('href'));
 t.classList.add('flash');setTimeout(()=>t.classList.remove('flash'),1600);});
"""


def e(s):
    return html.escape(str(s)) if s is not None else ""


def icon(name):
    return f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>'


def chip(cls, ic, text):
    return f'<li class="{cls}">{icon(ic)}{text}</li>'


def t(s):
    return datetime.fromisoformat(s)


def dur(minutes):
    h, m = divmod(int(round(minutes)), 60)
    return f"{h} h {m:02d}" if h else f"{m} min"


def cap(s):
    """Capitalise the first letter only, for a place name that starts a line ("central London")."""
    return s[:1].upper() + s[1:]


def span_words(minutes):
    """'an hour', '2 hours', '1 h 30' for legend prose."""
    h, m = divmod(int(minutes), 60)
    if m:
        return dur(minutes)
    return "an hour" if h == 1 else f"{h} hours"


def hm(dt):
    return dt.strftime("%H:%M")


def day(dt, full=False):
    return dt.strftime("%a %-d %b %Y" if full else "%a %-d %b")


def money(cur, v):
    return f"{cur}{v:,.0f}"


def mins(a, b):
    return (b - a).total_seconds() / 60


class Opt:
    """Derived facts for one option: times, journey, layovers, total price."""

    def __init__(self, o, n):
        self.o, self.n = o, n
        self.segs = o["segments"]
        self.dep, self.arr = t(self.segs[0]["dep"]), t(self.segs[-1]["arr"])
        self.journey = mins(self.dep, self.arr)
        self.lays = [(s["to"], mins(t(s["arr"]), t(nx["dep"])), s.get("to_name", ""))
                     for s, nx in zip(self.segs, self.segs[1:])]
        self.extras = o.get("extras") or []
        self.total = None if o.get("price") is None else o["price"] + sum(x["price"] for x in self.extras)
        airlines = list(dict.fromkeys(s["airline"] for s in self.segs))
        self.title = o.get("title") or " + ".join(airlines)
        self.flights = " + ".join(s["flight"] for s in self.segs)
        self.logos = list(dict.fromkeys(s["logo"] for s in self.segs if s.get("logo")))
        self.stops = len(self.segs) - 1
        # Door to door: the same as the flights unless apply_ground() adds the journeys either side.
        self.start, self.end, self.door = self.dep, self.arr, self.journey
        self.before = self.after = None


def apply_ground(ops, d):
    """Add the ground journey to and from the airports, but only on a side where the options use
    different airports: there it can change the ranking, elsewhere it is the same for every option.

    report.json: "ground": {"from": "home", "to": "city centre", "check_in_minutes": 120,
    "exit_minutes": 60}; per option "ground_before" / "ground_after": {"minutes": 161, "by": "coach + train"}.
    Returns the sides in use, e.g. {"after"}."""
    g = d.get("ground") or {}
    sides = set()
    if len({op.segs[0]["from"] for op in ops}) > 1 and all(op.o.get("ground_before") for op in ops):
        sides.add("before")
    if len({op.segs[-1]["to"] for op in ops}) > 1 and all(op.o.get("ground_after") for op in ops):
        sides.add("after")
    for op in ops:
        if "before" in sides:
            op.before = op.o["ground_before"]
            op.start = op.dep - timedelta(minutes=op.before["minutes"] + g.get("check_in_minutes", 0))
        if "after" in sides:
            op.after = op.o["ground_after"]
            op.end = op.arr + timedelta(minutes=g.get("exit_minutes", 0) + op.after["minutes"])
        op.door = mins(op.start, op.end)
    return sides


def logos_html(urls, cls="logo"):
    return "".join(f'<img class="{cls}" src="{e(u)}" alt="" loading="lazy">' for u in urls)


def plus_days(a, b):
    d = (b.date() - a.date()).days
    return f"+{d}" if d > 0 else ""


def stops_text(op):
    if not op.stops:
        return "Nonstop"
    return f"{op.stops} stop{'s' if op.stops > 1 else ''}: " + ", ".join(f"{a} {dur(m)}" for a, m, _ in op.lays)


def fact(label, ic, cls, value, sub=""):
    """One labelled cell in the facts grid; the value carries the status colour."""
    sub = f'<span class="fs">{sub}</span>' if sub else ""
    return f'<div class="f {cls}"><dt>{label}</dt><dd><span>{value}{sub}</span></dd></div>'


def facts(op, d):
    """The same six facts in the same places on every card, so cards compare at a glance;
    exceptions (upgrades, early starts, late-running flights, a missed arrival need) follow as flags."""
    o, cur = op.o, d.get("currency", "£")
    terms = o.get("terms") or {}
    note = e(terms.get("change_note") or "")
    cells = [{"free": fact("Changes", "change", "ok", "Free", note or "plus fare difference"),
              "fee": fact("Changes", "change", "mid", "For a fee", note),
              "none": fact("Changes", "nochange", "bad", "Not allowed")}.get(terms.get("change"), fact("Changes", "change", "unk", "Not checked")),
             {"full": fact("Refund", "refund", "ok", "Refundable"), "partial": fact("Refund", "refund", "mid", "Partly refundable"),
              # Non-refundable is the traveller's default, so it isn't flagged as a problem.
              "none": fact("Refund", "refund", "", "Non-refundable")}.get(terms.get("refund"), fact("Refund", "refund", "unk", "Not checked"))]
    fare = o.get("fare")
    fare_note = e(o.get("fare_note") or "")
    cells.append(fact("Fare", "fare", "", e(fare), fare_note) if fare else fact("Fare", "fare", "unk", "Not shown", fare_note))
    seat = o.get("seat") or {}
    cells.append({"available": fact("Seat", "seat", "ok", "Aisle available"),
                  "free": fact("Seat", "seat", "ok", "Free choice"),
                  "fee": fact("Seat", "seat", "mid", "Paid choice", e(seat.get("note") or "")),
                  "none": fact("Seat", "seat", "bad", "No aisles left")}.get(seat.get("choice"), fact("Seat", "seat", "unk", "Not checked")))
    bags = o.get("bags") or {}
    checked = bags.get("checked")
    cabin = e(bags.get("cabin", "Cabin bag"))
    if checked is None:
        cells.append(fact("Bags", "bag", "unk", cabin, "checked bag not checked"))
    elif isinstance(checked, (int, float)):
        cells.append(fact("Bags", "bag", "mid", f"Checked bag {money(cur, checked)}", f"{cabin.lower()} included"))
    elif checked == "none":
        cells.append(fact("Bags", "bag", "bad", "No checked bag", f"{cabin.lower()} only"))
    else:
        cells.append(fact("Bags", "bag", "ok", f"{e(checked).capitalize()} checked", f"plus {cabin.lower()}"))
    door = ""
    if not op.stops:
        cells.append(fact("Journey", "stops", "ok", "Nonstop", dur(op.journey) + door))
    else:
        worst = "bad" if any(m < 60 for _, m, _ in op.lays) else "mid" if any(m > 240 for _, m, _ in op.lays) else ""
        conn = ", ".join(f"{dur(m)} at {e(a)}" for a, m, _ in op.lays)
        cells.append(fact("Journey", "stops", worst, f"{op.stops} stop{'s' if op.stops > 1 else ''} · {dur(op.journey)}", conn + door))

    flags = []
    prefs = d.get("prefs") or {}
    dep_hm = hm(op.dep)
    if prefs.get("depart_earliest") and dep_hm < prefs["depart_earliest"]:
        flags.append(chip("bad", "depart", f"Very early start: {dep_hm}"))
    elif prefs.get("depart_after") and dep_hm < prefs["depart_after"]:
        flags.append(chip("mid", "depart", f"Early start: {dep_hm}"))
    need = d.get("need")
    if need and need.get("by"):  # the card's first line already gives the landing time
        if op.arr > t(need["by"]):
            flags.append(chip("bad", "land", f"Misses {e(need['label'])}"))
        elif d.get("_need_varies"):  # when every option makes it, the flag wouldn't help choose
            flags.append(chip("ok", "land", f"In time: {e(need['label'])}"))
    up = o.get("upgrade")
    if up:
        delta = up["to_price"] - up["from_price"]
        tail = f"+{money(cur, delta)} (+{round(100 * delta / up['from_price'])}%)"
        flags.append({"taken": chip("ok", "upgrade", f"Cheap upgrade taken: {e(up['to'])} {tail} over {e(up['from'])}"),
                      "chosen": chip("", "upgrade", f"{e(up['to'])}: {tail} over {e(up['from'])}"),
                      "take": chip("ok", "upgrade", f"Cheap upgrade: {e(up['to'])} {tail}")}
                     .get(up.get("verdict"), chip("mid", "upgrade", f"{e(up['to'])} available: {tail}")))
    delayed = [s["flight"] for s in op.segs if s.get("often_delayed")]
    if delayed:
        flags.append(chip("mid", "alert", f"{', '.join(map(e, delayed))} often 30+ min late"))
    flags += [chip("mid", "alert", e(f)) for f in o.get("flags") or []]
    flags_html = f'<ul class="chips" aria-label="Also note">{"".join(flags)}</ul>' if flags else ""
    return f'<div class="factbox"><dl class="facts">{"".join(cells)}</dl>{flags_html}</div>'


def legs_html(op):
    rows = []
    for i, s in enumerate(op.segs):
        a, b = t(s["dep"]), t(s["arr"])
        meta = " · ".join(seg_meta(s))
        to = e(s.get("to_name") or s["to"]) if i < len(op.segs) - 1 else e(s["to"])
        rows.append(f'<li><span class="fn">{logos_html([s["logo"]] if s.get("logo") else [])}{e(s["flight"])}</span>'
                    f'<span>{hm(a)} {e(s["from"])} → {hm(b)}{plus_days(a, b)} {to} · {dur(mins(a, b))}'
                    f'{"<br>" + meta if meta else ""}</span></li>')
    return f'<ul class="legs">{"".join(rows)}</ul>'


def delta_line(op, pick, d):
    if pick is None or op is pick or op.total is None or pick.total is None:
        return ""
    cur, vph = d.get("currency", "£"), d.get("value_per_hour")
    dp = op.total - pick.total
    dt = op.door - pick.door
    d2d = " door to door" if d.get("_ground") else ""
    price = f"{money(cur, abs(dp))} {'cheaper' if dp < 0 else 'dearer'}" if dp else "same price"
    time_ = f"{dur(abs(dt))} {'longer' if dt > 0 else 'shorter'}{d2d}" if abs(dt) >= 1 else f"same journey time{d2d}"
    worth = ""
    if vph and abs(dt) >= 1:
        worth = f" (worth {money(cur, abs(dt) / 60 * vph)})"
    return f'<p class="delta">Against #{pick.n}: {price}, {time_}{worth}.</p>'


def price_block(op, d):
    cur = d.get("currency", "£")
    o = op.o
    if op.total is None:
        pn = f'<p class="pn">{e(o["price_note"])}</p>' if o.get("price_note") else ""
        return f'<div class="priceblock"><p class="p none">Price not checked</p>{pn}</div>'
    parts = [f"{money(cur, o['price'])} fare"] + [f"{money(cur, x['price'])} {e(x['label'])}" for x in op.extras]
    note = " + ".join(parts) if op.extras else ""
    extra = o.get("price_note")
    pn = " · ".join(x for x in [note, e(extra) if extra else ""] if x)
    return f'<div class="priceblock"><p class="p">{money(cur, op.total)}</p>{f"<p class=pn>{pn}</p>" if pn else ""}</div>'


def book_button(op, d):
    b = op.o.get("book")
    if not b or op.total is None:
        return ""
    data = {"option": f"{op.title} {op.flights}", "date": day(op.dep, True), "fare": op.o.get("fare", ""),
            "price": money(d.get("currency", "£"), op.total), **b}
    return f'<button type="button" class="bookbtn" data-book="{e(json.dumps(data, ensure_ascii=False))}">Book this flight</button>'


def card(op, pick, d):
    o = op.o
    links = "".join(f'<a href="{e(l["url"])}" target="_blank" rel="noopener">{e(l["label"])}</a>' for l in o.get("links") or [])
    when = (f'{day(op.dep)} · {hm(op.dep)} {e(op.segs[0]["from"])} → {hm(op.arr)} {e(op.segs[-1]["to"])}'
            f'{", " + day(op.arr) if op.arr.date() != op.dep.date() else ""}')
    if not op.stops:  # a nonstop needs no leg list: its aircraft goes on this line
        when += "".join(f" · {x}" for x in seg_meta(op.segs[0], cabin=False))
    g = d.get("ground") or {}
    door = []
    if op.before:
        door.append(f"Leave {e(g.get('from', 'home'))} {hm(op.start)} ({e(op.before.get('by', ''))})".replace(" ()", ""))
    if op.after:
        later = f", {day(op.end)}" if op.end.date() != op.arr.date() else ""
        door.append(f"{e(g.get('to', 'destination'))} {hm(op.end)}{later} ({e(op.after.get('by', ''))})".replace(" ()", ""))
    if door:
        when += "<br>" + cap(" · ".join(door + [f"{dur(op.door)} door to door"]))
    return f"""<section class="card opt{' pickcard' if o.get('pick') else ''}" id="option-{op.n}">
<div class="opt-head"><div class="ttl"><h2><span class="num{' pick' if o.get('pick') else ''}">{op.n}</span>{logos_html(op.logos)}<span class="nm">{e(op.title)} {e(op.flights)}</span></h2>
<p class="when">{when}</p></div>{price_block(op, d)}{facts(op, d)}</div>
{legs_html(op) if op.stops else ''}
{f'<p class="verdict">{e(o["verdict"])}</p>' if o.get('verdict') else ''}{delta_line(op, pick, d)}
<div class="actions">{book_button(op, d)}{links}</div></section>"""


def seg_meta(s, cabin=True):
    """Cabin, aircraft and legroom, with legroom in centimetres ("31 in" → "79 cm")."""
    leg = s.get("legroom")
    if leg and str(leg).strip().endswith(" in"):
        try:
            leg = f"{round(float(str(leg).split()[0]) * 2.54)} cm"
        except ValueError:
            pass
    return [e(x) for x in [cabin and s.get("cabin"), s.get("aircraft"), leg and f"{leg} legroom"] if x]


def table(ops, d):
    cur = d.get("currency", "£")
    sides, to = d.get("_ground"), (d.get("ground") or {}).get("to", "")
    rows = []
    for op in ops:
        o = op.o
        fare = e(o.get("fare") or "Not shown")
        bags = (o.get("bags") or {}).get("checked")
        bagtxt = ("bag " + money(cur, bags)) if isinstance(bags, (int, float)) else ("" if bags is None else "no checked bag" if bags == "none" else f"{e(bags)} bag{'' if str(bags).startswith('1 ') else 's'}")
        total = money(cur, op.total) if op.total is not None else "Price not checked"
        # With ground journeys in play, door-to-door time replaces flight time (which stays on the card).
        time_cell = (f'<td data-l="Door to door" class="nowrap">{dur(op.door)}'
                     f'{"<br>" + cap(e(to)) + " " + hm(op.end) + plus_days(op.dep, op.end) if op.after else ""}</td>') if sides \
            else f'<td data-l="Journey" class="nowrap">{dur(op.journey)}</td>'
        rows.append(f'<tr{" class=pick" if o.get("pick") else ""}><td><a href="#option-{op.n}"><span class="num sm{" pick" if o.get("pick") else ""}">{op.n}</span>{e(op.title)} {e(op.flights)}</a></td>'
                    f'<td data-l="Leaves → lands" class="nowrap">{day(op.dep)} {hm(op.dep)} → {hm(op.arr)}{plus_days(op.dep, op.arr)}</td>'
                    f'{time_cell}<td data-l="Stops">{stops_text(op)}</td>'
                    f'<td data-l="Fare">{fare}{", " + bagtxt if bagtxt else ""}</td><td data-l="Total" class="r nowrap">{total}</td></tr>')
    return ('<table class="card opts"><thead><tr><th>Flight</th><th>Leaves → lands</th>'
            f'<th>{"Door to door" if sides else "Journey"}</th><th>Stops</th>'
            f'<th>Fare</th><th class="r">Total</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')


def timeline(ops, d):
    """One row per option on a shared clock. Options on other dates are shifted by whole days onto the
    target date's clock so time of day lines up; the row label carries the real date."""
    target = d.get("date") or ops[0].dep.date().isoformat()
    tdate = datetime.fromisoformat(target).date()
    z1 = ops[0].dep.utcoffset()
    z2 = ops[0].arr.utcoffset()
    rows = []
    for op in ops:
        shift = timedelta(days=(op.dep.date() - tdate).days)
        rows.append((op, shift))
    lo = min((op.start - s).astimezone(timezone.utc) for op, s in rows)
    hi = max((op.end - s).astimezone(timezone.utc) for op, s in rows)
    diff_h = abs((z2 - z1).total_seconds()) / 3600
    step = next((s for s in (4, 3, 6, 2) if diff_h % s == 0), 3)
    # Align ticks to whole `step` hours in the origin's zone.
    lo_local = lo.astimezone(timezone(z1))
    start = lo_local.replace(minute=0, second=0, microsecond=0)
    start -= timedelta(hours=start.hour % step)
    end = start + timedelta(hours=step * math.ceil((hi - start).total_seconds() / 3600 / step))
    span = (end - start).total_seconds()

    def x(dt):
        return 100 * (dt - start).total_seconds() / span

    ticks, stamps = [], []
    cur = start
    while cur <= end:
        stamps.append(cur)
        a, b = cur.astimezone(timezone(z1)), cur.astimezone(timezone(z2))
        ticks.append(f'<i class="{"day" if a.hour == 0 or b.hour == 0 else ""}" style="left:{x(cur):.3f}%"></i>')
        cur += timedelta(hours=step)

    def scale(z):
        """Tick labels for one zone. At phone width only alternate labels show, plus the day
        change; the labels next to a day change hide so they don't collide with it."""
        local = [s.astimezone(timezone(z)) for s in stamps]
        days = {i for i, v in enumerate(local) if v.hour == 0}
        out = []
        for i, (s, v) in enumerate(zip(stamps, local)):
            cls = ["day"] if i in days else []
            cls += ["odd"] if i % 2 or (i - 1 in days or i + 1 in days) else []
            cls += ["first"] if i == 0 else ["last"] if i == len(stamps) - 1 else []
            out.append(f'<span class="{" ".join(cls)}" style="left:{x(s):.3f}%">{v.strftime("%a %-d") if i in days else hm(v)}</span>')
        return out

    top, bottom = scale(z1), scale(z2)
    # Shade the night hours at the destination (preferences: arrive by a set hour) if given.
    shade = ""
    need = d.get("need")
    if need and need.get("by"):
        by = t(need["by"])
        if start <= by <= end:
            shade = f'<b style="left:0;width:{x(by):.3f}%"></b>'
    html_rows = []
    for op, s in rows:
        o = op.o
        segs = []
        g = d.get("ground") or {}

        def bar(a, b, cls, title=""):
            return f'<span class="{cls}" style="left:{x(a):.3f}%;width:{x(b) - x(a):.3f}%" title="{e(title)}"></span>'
        if op.before:  # ground journey, then the wait at the airport
            a = op.start - s
            b = a + timedelta(minutes=op.before["minutes"])
            segs.append(bar(a, b, "seg gnd", f"{g.get('from', '')} → {op.segs[0]['from']}: {op.before.get('by', '')}"))
            segs.append(bar(b, op.dep - s, "lay"))
        if op.after:  # time to leave the airport, then the ground journey
            a = op.arr - s + timedelta(minutes=g.get("exit_minutes", 0))
            segs.append(bar(op.arr - s, a, "lay"))
            segs.append(bar(a, op.end - s, "seg gnd", f"{op.segs[-1]['to']} → {g.get('to', '')}: {op.after.get('by', '')}"))
        for i, sg in enumerate(op.segs):
            a, b = t(sg["dep"]) - s, t(sg["arr"]) - s
            segs.append(f'<span class="seg" style="left:{x(a):.3f}%;width:{x(b) - x(a):.3f}%" title="{e(sg["flight"])} {e(sg["from"])} → {e(sg["to"])}"></span>')
            if i < len(op.segs) - 1:
                c = t(op.segs[i + 1]["dep"]) - s
                segs.append(f'<span class="lay" style="left:{x(b):.3f}%;width:{x(c) - x(b):.3f}%"><span>{e(sg["to"])}</span></span>')
        label = (f'<span class="num sm{" pick" if o.get("pick") else ""}">{op.n}</span><span>{e(op.flights)}'
                 f'{"<em class=alt>" + day(op.dep) + "</em>" if s else ""}<small>{day(op.dep)} · {hm(op.dep)} → {hm(op.arr)}{plus_days(op.dep, op.arr)}</small></span>')
        html_rows.append(f'<a class="tl-row{" pick" if o.get("pick") else ""}" href="#option-{op.n}"><span class="tl-lab">{label}</span><span class="tl-track">{"".join(segs)}</span></a>')
    zl1 = e((d.get("zones") or {}).get("from", ops[0].segs[0]["from"]))
    zl2 = e((d.get("zones") or {}).get("to", ops[0].segs[-1]["to"]))
    key_need = f'<span><i class="n"></i>Lands in time: {e(need["label"])}</span>' if shade else ""
    g = d.get("ground") or {}
    if "before" in (d.get("_ground") or ()):
        key_need += f'<span><i class="g"></i>From {e(g.get("from", "home"))}, arriving {span_words(g.get("check_in_minutes", 0))} before take-off</span>'
    if "after" in (d.get("_ground") or ()):
        key_need += f'<span><i class="g"></i>On to {e(g.get("to", "destination"))}, after {span_words(g.get("exit_minutes", 0))} to leave the airport</span>'
    return f"""<section class="card tl" aria-label="Timeline of options"><h2>Each option across the day</h2>
<div class="tl-axis"><span class="z">{zl1} time</span><span class="tl-scale">{"".join(top)}</span></div>
<div class="tl-body"><div class="tl-grid">{shade}{"".join(ticks)}</div>{"".join(html_rows)}</div>
<div class="tl-axis"><span class="z">{zl2} time</span><span class="tl-scale">{"".join(bottom)}</span></div>
<div class="tl-key"><span><i></i>Flight</span><span><i class="l"></i>Connection</span>{key_need}</div></section>"""


def main(src, out):
    d = json.load(open(src))
    f = {**DEFAULT_FONTS, **d.get("fonts", {})}
    ops = [Opt(o, i + 1) for i, o in enumerate(d["options"])]
    d["_ground"] = apply_ground(ops, d)
    by =(d.get("need") or {}).get("by")
    d["_need_varies"] = bool(by) and len({op.arr <= t(by) for op in ops}) > 1
    pick = next((op for op in ops if op.o.get("pick")), None)
    rec = d["recommendation"]
    tok_file = pathlib.Path(out).parent / ".book-token"
    if not tok_file.exists():
        tok_file.write_text(secrets.token_urlsafe(24))
    token = tok_file.read_text().strip()
    port = d.get("book_port", 8768)
    also = "".join(f"<li>{e(x)}</li>" for x in d.get("also") or [])
    page = f"""<!doctype html><html lang="en-GB"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(d['title'])}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{e(f['href'])}" rel="stylesheet">
<style>:root{{--font-display:"{f['display']}";--font-text:"{f['text']}"}}{CSS}</style></head>
<body><main><h1>{e(d['title'])}</h1><p class="sub">{e(d['subtitle'])}</p>
<div class="rec"><p class="k">Recommended</p><h2>{e(rec['headline'])}</h2><p class="total">{e(rec['total'])}</p><p>{e(rec['body'])}</p></div>
{table(ops, d)}
{timeline(ops, d)}
{''.join(card(op, pick, d) for op in ops)}
{f'<section class="card also"><h2>Also checked</h2><ul>{also}</ul></section>' if also else ''}
</main>
<script>const BOOK={{token:{json.dumps(token)},port:{port}}};{BOOK_JS}</script></body></html>"""
    open(out, "w").write(page)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
