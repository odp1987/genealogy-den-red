"""build_chronicle.py — «Хроника»: годы рода рядом с событиями мира, России, Слобожанщины, Сумщины и Краснополья.

Данные: tools/data/chronology.json (строка = событие, у каждой — источник). Страница: /chronicle/.
Правило исследования: только факты из найденных источников и документов исследования."""
import html, json, re
from pathlib import Path

E = lambda s: html.escape(str(s), quote=True)
DATA = Path(__file__).resolve().parent / "data" / "chronology.json"

SCOPES = [  # ключ, подпись, цвет метки
    ("rod", "Семья", "#8c3b2a"),
    ("krasnopolye", "Краснополье", "#2f5d50"),
    ("zavolzhye", "Краснянка и Заволжье", "#3f7f8c"),
    ("sumy", "Сумы и Сумский полк", "#4b6a8a"),
    ("sloboda", "Слобожанщина и казачество", "#9a6b12"),
    ("russia", "Россия", "#6b4c7a"),
    ("world", "Мир", "#5d5a52"),
]
# Порядок строк внутри года: семья, затем места рода, затем эпоха.
CSS = """
.chips{display:flex;gap:8px;flex-wrap:wrap;margin:18px 0 8px}
.chips label{display:inline-flex;align-items:center;gap:8px;padding:7px 14px;border:1px solid var(--line);border-radius:99px;background:var(--card);cursor:pointer;font-size:15px}
.chips i{width:11px;height:11px;border-radius:50%;display:inline-block}
.chron{list-style:none;margin:0;padding:0;border-left:2px solid var(--line);margin-left:6px}
.chron li{position:relative;padding:10px 0 14px 26px}
.chron li::before{content:"";position:absolute;left:-7px;top:17px;width:12px;height:12px;border-radius:50%;background:var(--c);border:2px solid var(--bg)}
.chron .y{font-family:Georgia,serif;font-weight:600;font-size:18px;margin-right:10px}
.chron .sc{display:inline-block;font-size:12.5px;font-weight:600;color:#fff;background:var(--c);border-radius:99px;padding:2px 10px;vertical-align:2px}
.chron p{margin:4px 0 2px}
.chron .src{font-size:14px;color:var(--dim)}
.chron .srcnote{display:block;font-style:italic}
.chron li.rod{background:linear-gradient(90deg,rgba(140,59,42,.07),transparent 70%);border-radius:0 10px 10px 0}
.chron li.rod p{font-weight:600}
.cent{font-family:Georgia,serif;font-size:24px;margin:30px 0 8px}
"""
SCRIPT = """<script>
const boxes=[...document.querySelectorAll('.chips input')];
function upd(){const on=new Set(boxes.filter(b=>b.checked).map(b=>b.value));
 document.querySelectorAll('.chron li').forEach(li=>li.hidden=!on.has(li.dataset.s));
 document.querySelectorAll('.cent').forEach(h=>{const ul=h.nextElementSibling;h.hidden=ul.hidden=![...ul.children].some(li=>!li.hidden)});}
boxes.forEach(b=>b.addEventListener('change',upd));upd();
</script>"""


def first_year(y):
    m = re.search(r"\d{4}", y)
    return int(m.group()) if m else 0


def century(y):
    return {16: "XVII век", 17: "XVIII век", 18: "XIX век", 19: "XX век"}.get((y - 1) // 100, "")


def build(write, page):
    ev = json.loads(DATA.read_text(encoding="utf-8"))["events"]
    order = {k: i for i, (k, _, _) in enumerate(SCOPES)}
    ev = sorted(ev, key=lambda e: (first_year(e["y"]), -1 if e["scope"] == "rod" else order[e["scope"]]))
    col = {k: (t, c) for k, t, c in SCOPES}
    root = "../"
    secs, cur, items = [], None, []

    def flush():
        if cur and items:
            secs.append(f'<h2 class="cent">{cur}</h2><ul class="chron">{"".join(items)}</ul>')

    for e in ev:
        c = century(first_year(e["y"]))
        if c != cur:
            flush(); cur, items = c, []
        lab, color = col[e["scope"]]
        srcs = e["src"] if isinstance(e["src"][0], list) else [e["src"]]
        links = []
        for st, url in srcs:
            href = (root + url.lstrip("/")) if url.startswith("/") else url
            ext = "" if url.startswith("/") else ' target="_blank" rel="noopener"'
            links.append(f'<a href="{E(href)}"{ext}>{E(st)}{"" if url.startswith("/") else " ↗"}</a>')
        note = f' <span class="srcnote">{E(e["note"])}</span>' if e.get("note") else ""
        items.append(f'<li class="{"rod" if e["scope"] == "rod" else ""}" data-s="{e["scope"]}" style="--c:{color}">'
                     f'<span class="y">{E(e["y"])}</span><span class="sc">{E(lab)}</span><p>{E(e["t"])}</p>'
                     f'<div class="src">{"Источники" if len(links) > 1 else "Источник"}: {"; ".join(links)}{note}</div></li>')
    flush()
    chips = "".join(f'<label><input type="checkbox" value="{k}" checked><i style="background:{c}"></i>{E(t)}</label>' for k, t, c in SCOPES)
    body = f"""<style>{CSS}</style>
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / Хроника</div>
<h1>Хроника: род и эпоха</h1><p>Годы из документов рода рядом с тем, что в это время происходило в мире, в России, на Слобожанщине и в Сумском полку, в самом Краснополье, а после переселения — в Краснянке и других сёлах Заволжья. От основания Краснополья около 1640 года до переезда семьи в Мунино в 1982 году.</p></div></div>
<section><div class="wrap">
<div class="note">Строки «Семья» взяты из документов исследования: переписей, ревизий, метрических книг; у каждой ссылка на поимённый индекс или скан. Остальные события — по справочным изданиям, у каждого указан источник. Отметьте, какие линии показывать.</div>
<div class="chips" role="group" aria-label="Что показывать">{chips}</div>
{"".join(secs)}
<p style="margin-top:26px"><a class="btn l" href="../rod/">Род и открытые вопросы</a> <a class="btn l" href="../places/krasnopolye/">Слобода Краснополье</a></p>
</div></section>"""
    write("chronicle/index.html", page(root, "chronicle", "Хроника: род Осычных и эпоха — Родословная сёл", body, SCRIPT))
