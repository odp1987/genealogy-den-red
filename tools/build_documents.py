"""build_documents.py — перечень метрических книг (МК), ревизских сказок (РС) и других документов по населённым пунктам.

Данные: tools/data/documents.json (ведётся вручную по описям в закрытом репозитории genealogy-research:
research/revizii/ОПИСЬ_РС_Краснополья.md, research/krasnyanka/ОПИСЬ_Краснянка.md, research/saltovo/ОПИСЬ_Салтово.md,
research/places/*.md). Страница: /places/documents/. Короткая сводка вставляется на страницу каждого НП (teaser).
Сведения о людях на странице не выводятся: только документ, шифр и состояние работы."""
import json, html
from pathlib import Path
import build_indexes

E = html.escape
DATA = Path(__file__).resolve().parent / "data" / "documents.json"

# код состояния -> (подпись, цвет фона, цвет текста); порядок = от лучшего к худшему
STATUS = {
    "full":   ("Проиндексирован", "#2f5d50", "#fff"),
    "part":   ("Разобран частично", "#8fb3a3", "#16302a"),
    "scan":   ("Скан есть, не разобран", "#d9a441", "#23201b"),
    "online": ("Скан в открытом доступе", "#efd9a0", "#5a4410"),
    "cipher": ("Известен шифр, скана нет", "#e4c9bf", "#6b2c1f"),
    "none":   ("Не найден", "#ece6da", "#8a8172"),
}
ORDER = list(STATUS)
KIND = {"РС": "Ревизская сказка", "МК": "Метрическая книга", "ИВ": "Исповедная ведомость",
        "Перепись": "Перепись", "Список": "Список жителей", "ЗАГС": "Книга ЗАГС", "Инвентарь": "Инвентарь имения",
        "Сказки": "Сказки о вольных черкасах", "Беглые": "Ведомости о беглых"}
REVISIONS = [(1, (1719,)), (2, (1744,)), (3, (1763,)), (4, (1782,)), (5, (1795,)), (6, (1811,)),
             (7, (1816,)), (8, (1834, 1835)), (9, (1850,)), (10, (1858,))]
FOUNDED = {"krasnyanka": 1837, "saltovo": 1823}

CSS = """
.dst{display:inline-block;font-size:12.5px;line-height:1.3;padding:3px 10px;border-radius:99px;white-space:nowrap;font-weight:600}
.dlegend{display:flex;flex-wrap:wrap;gap:8px 10px;margin:6px 0 4px}
.dlegend label{cursor:pointer;display:inline-flex;align-items:center;gap:6px;font-size:14px}
.dlegend input{accent-color:var(--acc)}
.ygrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(46px,1fr));gap:3px;margin:10px 0 6px}
.ygrid span{font-size:11.5px;text-align:center;padding:5px 0;border-radius:5px;font-variant-numeric:tabular-nums}
.rstrip{display:grid;grid-template-columns:repeat(10,minmax(0,1fr));gap:6px;margin:10px 0 6px}
.rstrip div{border-radius:9px;padding:8px 6px;text-align:center;font-size:12px;line-height:1.25;overflow-wrap:anywhere;hyphens:auto}
.rstrip b{display:block;font-size:15px}
@media(max-width:720px){.rstrip{grid-template-columns:repeat(5,minmax(0,1fr))}}@media(max-width:460px){.rstrip{grid-template-columns:repeat(3,minmax(0,1fr))}}
.dplace{scroll-margin-top:16px}
.dplace h2 a{color:inherit;text-decoration:none}
.dlinks a{font-size:13.5px;margin-right:10px;white-space:nowrap}
.dmini{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 16px}
.t td.k{white-space:nowrap;color:var(--dim);font-size:14px}
"""


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def pill(st):
    t, bg, fg = STATUS[st]
    return f'<span class="dst" style="background:{bg};color:{fg}">{E(t)}</span>'


def best(sts):
    return min(sts, key=ORDER.index) if sts else "none"


def year_grid(pl):
    a, b = pl["mk"]
    cells = []
    for y in range(a, b + 1):
        cov = [d for d in pl["docs"] if d["k"] == "МК" and d["y1"] and d["y1"] <= y <= d["y2"]]
        st = best([d["st"] for d in cov])
        t, bg, fg = STATUS[st]
        tip = f"{y}: {t}" + ("; " + "; ".join(d["c"] for d in cov if d["c"] != "—") if cov else "")
        cells.append(f'<span style="background:{bg};color:{fg}" title="{E(tip)}">{y}</span>')
    return f'<h3 style="font-size:17px;margin-top:22px">Метрические книги по годам, {a}–{b}</h3><div class="ygrid">{"".join(cells)}</div>'


def rev_strip(pl):
    f = FOUNDED.get(pl["key"])
    boxes = []
    for n, ys in REVISIONS:
        docs = [d for d in pl["docs"] if d["k"] == "РС" and d["y1"] in ys]
        y = docs[0]["y"] if docs else str(ys[-1])
        if f and ys[-1] < f:
            boxes.append(f'<div style="background:transparent;border:1px dashed var(--line);color:var(--dim)"><b>{n}-я</b>{y}<br>села ещё нет</div>')
            continue
        st = best([d["st"] for d in docs])
        t, bg, fg = STATUS[st]
        boxes.append(f'<div style="background:{bg};color:{fg}" title="{E(t)}"><b>{n}-я</b>{E(y)}<br>{E(t)}</div>')
    return f'<h3 style="font-size:17px;margin-top:22px">Ревизии</h3><div class="rstrip">{"".join(boxes)}</div>'


def links(d, root, key=None):
    out = []
    ix = build_indexes.index_map().get((key, d["k"], d["y1"])) if key and d["st"] in ("full", "part") and not d.get("noix") else None
    if ix:
        out.append(f'<a href="{E(root + ix)}"><b>Поимённый индекс</b></a>')
    for t, u in d["l"]:
        ext = u.startswith("http")
        href = u if ext else root + "places/documents/" + u   # внутренние ссылки заданы от /places/documents/
        out.append(f'<a href="{E(href)}"' + (' target="_blank" rel="noopener"' if ext else "") + f'>{E(t)}{" ↗" if ext else ""}</a>')
    return '<div class="dlinks">' + "".join(out) + "</div>" if out else ""


def sort_key(d):
    return (d["y1"] or 9999, d["k"] != "РС")


def build(write, page):
    D = load()
    allst = {}
    for pl in D["places"]:
        for d in pl["docs"]:
            allst[d["st"]] = allst.get(d["st"], 0) + 1
    legend = "".join(f'<label><input type="checkbox" value="{k}" checked> {pill(k)} <span style="color:var(--dim)">{allst.get(k, 0)}</span></label>' for k in STATUS)
    chips = "".join(f'<a class="pill" href="#{pl["key"]}">{E(pl["name"])}</a>' for pl in D["places"])
    secs = []
    for i, pl in enumerate(D["places"]):
        rows = "".join(
            f'<tr data-st="{d["st"]}"><td class="num" style="white-space:nowrap">{E(d["y"])}</td><td class="k">{E(KIND.get(d["k"], d["k"]))}</td>'
            f'<td><b>{E(d["t"])}</b></td><td>{E(d["c"])}</td><td>{pill(d["st"])}</td>'
            f'<td style="font-size:14.5px">{E(d["n"])}{links(d, "../../", pl["key"])}</td></tr>'
            for d in sorted(pl["docs"], key=sort_key))
        extra = (rev_strip(pl) + year_grid(pl)) if pl["mk"] else ""
        secs.append(f"""<section class="dplace{' alt' if i % 2 else ''}" id="{pl['key']}"><div class="wrap">
<div class="kicker">{E(pl['reg'])}</div><h2 style="margin-top:4px"><a href="{pl['page']}">{E(pl['name'])}</a></h2>
<p class="sec-sub">{E(pl['intro'])} <a href="{pl['page']}">Страница села</a></p>{extra}
<div class="tw" style="margin-top:14px"><table class="t"><thead><tr><th class="num">Годы</th><th>Вид</th><th>Документ</th><th>Архив, шифр</th><th>Состояние</th><th>Примечание</th></tr></thead><tbody>{rows}</tbody></table></div>
</div></section>""")
    body = f"""<style>{CSS}</style>
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../../">Главная</a> / <a href="../">Населённые пункты</a> / Метрические книги и ревизии</div>
<h1>Метрические книги и ревизии по сёлам</h1>
<p>Все известные нам ревизские сказки, метрические книги, исповедные ведомости и переписи по каждому населённому пункту исследования: что найдено и разобрано, что есть только сканом, где известен лишь шифр и чего пока нет.</p></div></div>
<section><div class="wrap">
<div class="note"><b>Как читать.</b> «Проиндексирован» — книга расписана по записям или по людям со ссылкой на кадр. «Разобран частично» — выписаны отдельные семьи или есть чужие расшифровки, не сверенные со сканом. «Не найден» — документ у нас отсутствует и шифр не известен; это не значит, что его нет в архиве. Сведения о людях из книг 1916–1918 годов и ЗАГС на сайте не публикуются. Перечень составлен {E(D['made'])} по описям исследования и будет пополняться.</div>
<div class="dlegend" id="dleg">{legend}</div>
<div class="dmini">{chips}</div>
<p><a class="btn" href="../indexes/">Поимённые индексы документов</a> <span style="color:var(--dim);font-size:14.5px">таблицы по каждой разобранной ревизии и метрической книге со ссылками на кадры</span></p>
</div></section>
{"".join(secs)}"""
    script = """<script>
const cb=[...document.querySelectorAll('#dleg input')];
function f(){const on=new Set(cb.filter(c=>c.checked).map(c=>c.value));
 document.querySelectorAll('tr[data-st]').forEach(r=>r.style.display=on.has(r.dataset.st)?'':'none');}
cb.forEach(c=>c.addEventListener('change',f));
</script>"""
    write("places/documents/index.html", page("../../", "places", "Метрические книги и ревизии по сёлам — Родословная сёл", body, script))


def teaser(key, root, alt=False):
    """Короткая сводка для страницы НП: число документов по состояниям и ссылка на перечень."""
    D = load()
    pl = next((p for p in D["places"] if p["key"] == key), None)
    if not pl:
        return ""
    cnt = {}
    for d in pl["docs"]:
        cnt[d["st"]] = cnt.get(d["st"], 0) + 1
    ixs = [ix for ix in build_indexes.registry() if ix["place"] == key]
    ix_html = ""
    if ixs:
        ch = "".join(f'<a class="pill" href="{root}{build_indexes.url(ix)}">{E(ix["k"])} {ix["y"]}</a>' for ix in ixs)
        ix_html = (f'<h3 style="font-size:17px;margin-top:22px">Поимённые индексы</h3><p class="sec-sub">Строка на человека или запись, '
                   f'со ссылкой на кадр.</p><div class="dmini">{ch}</div>')
    pills = " ".join(f'{pill(k)} <span style="margin-right:8px">{cnt[k]}</span>' for k in STATUS if k in cnt)
    return f"""<style>{CSS}</style><section{' class="alt"' if alt else ''} id="documents"><div class="wrap"><h2>Метрические книги и ревизии</h2>
<p class="sec-sub">Что найдено по селу, что разобрано и чего пока нет: {len(pl['docs'])} {'строка' if len(pl['docs']) % 10 == 1 and len(pl['docs']) % 100 != 11 else 'строки' if 2 <= len(pl['docs']) % 10 <= 4 and not 12 <= len(pl['docs']) % 100 <= 14 else 'строк'} перечня.</p>
<div class="dmini" style="align-items:center">{pills}</div>
<p><a class="btn" href="{root}places/documents/#{key}">Открыть перечень документов</a></p>{ix_html}</div></section>"""
