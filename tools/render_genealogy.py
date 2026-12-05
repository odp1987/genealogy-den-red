#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_genealogy.py — GEDCOM → JSON → статичная интерактивная страница.
Без CDN, работает офлайн. Запуск из корня репозитория: python3 tools/render_genealogy.py [путь/index.html]"""
import urllib.parse
import json, html, re, sys
from pathlib import Path

from gedcom.parser import Parser
from gedcom.element.individual import IndividualElement
from gedcom.element.family import FamilyElement

REPO = Path(__file__).resolve().parent.parent
# Аргумент — корень сайта (или путь к его index.html, как раньше). Справочник пишется в people/, древо — в tree/,
# остальные страницы (главная, род, населённые пункты, фамилии, источники) собирает build_pages.py.
_arg = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO / "site"
SITE = _arg.parent if _arg.suffix == ".html" else _arg
OUT = SITE / "people" / "index.html"
OUT.parent.mkdir(parents=True, exist_ok=True)
TREES_DIR = Path(__file__).resolve().parent / "trees"

PLACE_RES = [
    ("Краснянка", "Краснянк"), ("Салтово", "Салтов"), ("Краснополье", "Краснополь"),
    ("Новоузенск", "Новоузенск"), ("Чёрная Падина", "Ч[её]рн\w? Падин"),
    ("Мунино", "Мунино"), ("Саратов", "Саратов"), ("Новорепное", "Новорепно"),
    ("Орлов-Гай", "Орлов-?Гай"), ("Антоновка", "Антоновк"), ("Казахстан", "Казахстан"),
]
# Сканы ревизских сказок на Яндекс.Диске семьи: плёнка FamilySearch -> папка.
SCAN_BASE = "https://disk.yandex.ru/d/gnkr9j3OLwPW_A/Ахтырка и Сумская Волость/Краснополье/Краснополье_РС/"
SCAN_DIRS = {
    "005681995": "005681995 - 4 РС Краснополье", "103551275": "103551275 - 5 РС Краснополье",
    "103552821": "103552821 - 6 РС Краснополье", "103762444": "103762444 - 7 РС Краснополье",
    "005681981": "005681981 - 8 РС Краснополье 1835", "103500928": "103500928 - 9 РС Краснополье",
}
SCAN_ALT = {"110303759": "https://disk.yandex.ru/d/eqdD-JMGducwhQ/"}   # плёнки в других общих папках
def src_url(src):
    """Ссылка на скан, если источник назван как «... FS <плёнка>, ... кадр <NNNNN>)»."""
    m = re.search(r"FS (\d{9})\b.*?кадр (\d{5})", src or "")
    if m and m.group(1) in SCAN_ALT: return SCAN_ALT[m.group(1)] + m.group(1) + "_" + m.group(2) + ".jpg"
    if not m or m.group(1) not in SCAN_DIRS: return ""
    path = SCAN_BASE + SCAN_DIRS[m.group(1)] + "/" + m.group(1) + "_" + m.group(2) + ".jpg"
    return urllib.parse.quote(path, safe=":/")

def place_of(note):
    hits=[n for n,rx in PLACE_RES if re.search(rx,note or "")]
    return hits[0] if len(hits)==1 else (" / ".join(hits) if hits else "")

LIVING_AFTER = 1926      # родился позже и нет сведений о смерти -> считаем живущим
RESEARCHER = ("Денис", "Осышный")
LIVING_NAMES = {}       # ptr -> настоящее имя; только для чистки открытой выгрузки, в данные страниц не попадает

def _year(s):
    m = re.search(r"\d{4}", s or "")
    return int(m.group(0)) if m else None

def hide_living(data, people):
    """Правило сайта (05.12.2026): живущих людей в явном виде не показываем.
    У живущего остаются только связи в древе и ветвь; имя, даты, заметки, источники и фото убираются.
    Исключение — исследователь: имя без дат."""
    by = {d["id"]: d for d in data}
    est = {d["id"]: _year(d["birt"]) for d in data}
    kids = {}
    for d in data:
        for par in d["parents"]: kids.setdefault(par, []).append(d["id"])
    for _ in range(6):
        for d in data:
            if est[d["id"]]: continue
            up = [est[x] for x in d["parents"] if est.get(x)]
            down = [est[x] for x in kids.get(d["id"], []) if est.get(x)]
            sp = [est[x] for x in d["spouses"] if est.get(x)]
            if up: est[d["id"]] = max(up) + 25
            elif down: est[d["id"]] = min(down) - 25
            elif sp: est[d["id"]] = sp[0]
    for d, pp in zip(data, people):
        y = est[d["id"]]
        txt = " ".join(d["srcs"]) + " " + d["note"]
        hint = [int(x) for x in re.findall(r"(?<![\d.])(1[6-9]\d\d)(?!\d)", d["note"])]
        old_doc = bool(re.search(r"РС 1[78]|\bРС\b|Присяга|пропал без вести|погиб|умер|похорон", txt, re.I)) or (hint and min(hint) <= LIVING_AFTER)
        d["living"] = (not pp["dead"]) and not old_doc and (y is None or y > LIVING_AFTER)
        if not d["living"]: continue
        is_res = d["name"].startswith(RESEARCHER[0]) and d["last"] == RESEARCHER[1] and "оставитель древа" in d["note"]
        fem = d["last"].endswith(("ая", "ва", "на")) or d["name"].split()[0].endswith(("а", "я"))
        LIVING_NAMES[d["ptr"]] = d["name"]
        if is_res:
            d.update(birt="", deat="", note="Исследователь, составитель древа.", srcs=[], srcu=[], place="", researcher=True)
        else:
            d.update(name="Живущая родственница" if fem else "Живущий родственник", last="", givn="",
                     birt="", deat="", note="Сведения о живущих людях на сайте не публикуются.", srcs=[], srcu=[], place="")

def public_ged(ged_path, tree):
    """GEDCOM для скачивания: записи живущих сведены к заглушке, у их семей убраны даты и заметки."""
    liv = {d["ptr"]: d for d in tree["people"] if d["living"]}
    out, rec = [], []
    def flush():
        if not rec: return
        m = re.match(r"0 @([^@]+)@ (\w+)", rec[0])
        if m and m.group(2) == "INDI" and m.group(1) in liv:
            d = liv[m.group(1)]
            out.append(rec[0])
            if d.get("researcher"):
                out.extend(["1 NAME " + d["name"].rsplit(" ", 1)[0] + " /" + d["last"] + "/", "1 NOTE " + d["note"]])
            else:
                out.append("1 NAME " + d["name"].rsplit(" ", 1)[0] + " /" + d["name"].rsplit(" ", 1)[1] + "/")
            out.extend(x for x in rec if x.startswith("1 DSCR"))
        elif m and m.group(2) == "FAM" and any(re.match(r"1 (HUSB|WIFE|CHIL) @([^@]+)@", x) and re.match(r"1 (HUSB|WIFE|CHIL) @([^@]+)@", x).group(2) in liv for x in rec):
            out.append(rec[0]); out.extend(x for x in rec if re.match(r"1 (HUSB|WIFE|CHIL) ", x))
        else:
            out.extend(rec)
    for line in ged_path.read_text(encoding="utf-8").split("\n"):
        if line.startswith("0 "):
            flush(); rec = []
        rec.append(line)
    flush()
    text = "\n".join(out)
    for d in liv.values():           # имена живущих в заголовке и чужих заметках
        full = LIVING_NAMES.get(d["ptr"], "")
        if full and not d.get("researcher"): text = text.replace(full + ", ", "").replace(full, "родственник")
    return text

def parse_ged(ged_path):
    p = Parser()
    p.parse_file(str(ged_path))
    root = p.get_root_child_elements()

    people = []
    fams = []  # (husb_ptr, wife_ptr, [child_ptrs], note)

    for el in root:
        tag = el.get_tag()
        if tag == "INDI":
            name = ""
            birt = deat = ""
            notes, srcs, branch = [], [], ""
            givn = ""
            dead = False
            for c in el.get_child_elements():
                t = c.get_tag()
                v = (c.get_value() or "").strip()
                if t == "NAME":
                    name = v.replace("/", "").strip()
                    for d in c.get_child_elements():
                        if d.get_tag() == "GIVN": givn = (d.get_value() or "").strip()
                elif t == "BIRT":
                    for d in c.get_child_elements():
                        if d.get_tag() == "DATE": birt = d.get_value() or ""
                elif t == "DEAT":
                    dead = True
                    for d in c.get_child_elements():
                        if d.get_tag() == "DATE": deat = d.get_value() or ""
                elif t == "NOTE": notes.append(v)
                elif t == "SOUR": srcs.append(v)
                elif t == "DSCR": branch = v.replace("_ВЕТВЬ", "").strip()
            ptr = el.get_pointer()
            m = re.match(r"(.+?)\s+(\S+)$", name)
            last = m.group(2).strip("()") if m else ""
            first = m.group(1) if m else name
            people.append(dict(ptr=ptr, first=first, last=last, name=name, givn=givn,
                               birt=birt, deat=deat, note=" ".join(notes),
                               srcs=srcs, branch=branch, dead=dead))
        elif tag == "FAM":
            husb = wife = None; kids = []; note = ""
            for c in el.get_child_elements():
                t = c.get_tag(); v = (c.get_value() or "").strip()
                if t == "HUSB": husb = v
                elif t == "WIFE": wife = v
                elif t == "CHIL": kids.append(v)
                elif t == "NOTE": note = v
            fams.append(dict(husb=husb, wife=wife, kids=kids, note=note))

    ptr2idx = {pp["ptr"]: i for i, pp in enumerate(people)}
    for f in fams:
        f["husb_i"] = ptr2idx.get(f["husb"])
        f["wife_i"] = ptr2idx.get(f["wife"])
        f["kids_i"] = [ptr2idx.get(k) for k in f["kids"] if k in ptr2idx]

    parents_of = {}
    spouses = {}
    for f in fams:
        pair = [x for x in (f["husb_i"], f["wife_i"]) if x is not None]
        for k in f["kids_i"]:
            parents_of[k] = pair
        if len(pair) == 2:
            spouses.setdefault(pair[0], set()).add(pair[1])
            spouses.setdefault(pair[1], set()).add(pair[0])

    data = []
    for i, pp in enumerate(people):
        data.append(dict(
            id=i + 1, name=pp["name"], last=pp["last"], givn=pp["givn"], ptr=pp["ptr"].strip("@"),
            birt=pp["birt"], deat=pp["deat"], note=pp["note"],
            srcs=pp["srcs"], srcu=[src_url(x) for x in pp["srcs"]], branch=pp["branch"] or "прочее",
        place=place_of(pp["note"]),
            parents=[x + 1 for x in parents_of.get(i, []) if x is not None],
            spouses=sorted(x + 1 for x in spouses.get(i, [])),
        ))
    hide_living(data, people)
    branches = sorted({d["branch"] for d in data})
    places = sorted({d["place"] for d in data if d["place"]})
    phdir = TREES_DIR/"photos"/ged_path.stem
    ph = {}
    if phdir.is_dir():
        for f in sorted(phdir.iterdir()):
            m = re.match(r"^(\d+)(?:_|\.)", f.name)
            if m and f.suffix.lower() in (".jpg",".jpeg",".png",".webp",".gif"):
                ph.setdefault(int(m.group(1)), []).append("../photos/"+ged_path.stem+"/"+f.name)
    for d in data:
        if d["living"]: ph.pop(d["id"], None)
    return dict(people=data, branches=branches, places=places, ph=ph)

trees = {}
for f in sorted(TREES_DIR.glob("*.ged")):
    trees[f.stem] = parse_ged(f)
if not trees:
    raise SystemExit("no GED files in trees/")
payload = json.dumps(trees, ensure_ascii=False)

TPL = """<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=yes">
<title>Справочник рода — Род Осышных</title>
<style>
:root{--bg:#f6f1e6;--card:#fffdf8;--line:#ddd2bd;--tx:#23201b;--dim:#6f685b;--acc:#8c3b2a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.5 system-ui,Segoe UI,Roboto,sans-serif}
__NAVCSS__
header.ph{padding:22px 24px 14px}
h1{margin:0 0 4px;font:600 28px/1.2 Georgia,"PT Serif","Times New Roman",serif}.sub{color:var(--dim);font-size:13px}
#bar{display:flex;gap:10px;flex-wrap:wrap;padding:12px 24px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--bg);z-index:5}
select{max-width:100%}
input,select{background:var(--card);color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size:14px}
input{flex:1;min-width:220px}
#grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px;padding:20px 24px}
.pc{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;cursor:pointer;transition:.15s}
.pc:hover{border-color:var(--acc)}
.pc .nm{font-weight:600}
.pc .yr{color:var(--dim);font-size:13px}
.pc .br{display:inline-block;margin-top:6px;font-size:11px;padding:2px 8px;border-radius:99px;background:#efe6d3;color:var(--acc)}
#modal{position:fixed;inset:0;background:rgba(0,0,0,.6);display:none;align-items:center;justify-content:center;z-index:10;padding:12px}
#mbox{background:var(--card);border:1px solid var(--line);border-radius:14px;max-width:560px;width:100%;max-height:88vh;overflow:auto;padding:22px;padding-top:14px;position:relative;-webkit-overflow-scrolling:touch}
#mbox{position:relative}
#mbox h2{margin-top:0}
#mbox .x{position:absolute;top:10px;right:12px;cursor:pointer;color:var(--tx);font-size:26px;line-height:1;padding:10px 14px;min-width:44px;min-height:44px;display:flex;align-items:center;justify-content:center;background:#efe6d3;border-radius:10px;z-index:2}
.rellist{margin:6px 0}.rellist a{color:var(--acc);cursor:pointer;text-decoration:none;margin-right:10px}
a.tag{text-decoration:none;color:var(--acc)}a.tag:hover{text-decoration:underline}
.tag{display:inline-block;background:#efe6d3;border-radius:6px;padding:1px 7px;font-size:12px;margin:2px 4px 2px 0;color:var(--dim)}
#stats{color:var(--dim);font-size:13px;padding:0 24px}
.pc{position:relative}
.pthumb{position:absolute;top:10px;right:10px;width:52px;height:52px;object-fit:cover;border-radius:10px;border:1px solid var(--line)}
.phrow{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0}
.phrow img{width:130px;height:130px;object-fit:cover;border-radius:10px;border:1px solid var(--line);cursor:zoom-in}
.phrow img:hover{border-color:var(--acc)}
.tbtn{cursor:pointer;background:var(--card);color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size:14px}
.tbtn.on{border-color:var(--acc);color:var(--acc)}
#tree{padding:20px 10px 40px 10px;overflow-x:auto}
#graph{padding:10px 0 60px 0;overflow:auto;display:none}
#graph svg{display:block}
.gn rect{fill:var(--card);stroke:var(--line);rx:9}
.gn text.nm{fill:var(--tx);font-weight:600;font-size:13px}
.gn text.yr{fill:var(--dim);font-size:11px}
.gn text.sp{fill:var(--acc);font-size:11px}
.gn{cursor:pointer}
.gn:hover rect{stroke:var(--acc)}
.gl{stroke:var(--line);fill:none;stroke-width:1.2;stroke-dasharray:none}
.gl.sp{stroke:var(--acc);stroke-dasharray:4 3}
.glabel{fill:var(--dim);font-size:12px}

#tree ul{list-style:none;margin:0;padding-left:22px;border-left:1px dashed var(--line)}
#tree>ul{padding-left:6px;border-left:none}
#tree li{margin:3px 0;position:relative}
#tree li::before{content:"";position:absolute;left:-14px;top:14px;width:12px;height:0;border-top:1px dashed var(--line)}
#tree>ul>li::before{display:none}
.tnode{display:inline-flex;align-items:center;gap:8px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:6px 12px;cursor:pointer;white-space:nowrap}
.tnode:hover{border-color:var(--acc)}
.tnode .nm{font-weight:600}.tnode .yr{color:var(--dim);font-size:12px}
.tnode .sp{color:var(--acc);font-size:12px}
.tg{cursor:pointer;color:var(--dim);border:none;background:none;font-size:13px;width:16px;text-align:left;padding:0}
.tnode.root{border-color:var(--acc)}
/* ===== Панорамное древо (MyHeritage-style) ===== */
#pan{display:none;position:relative;height:calc(100vh - 160px);min-height:420px;overflow:hidden;touch-action:none;cursor:grab;background:radial-gradient(1200px 600px at 50% 40%,#fffdf8 0%,var(--bg) 70%)}

.pancard{position:absolute;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:0;cursor:pointer;user-select:none;box-shadow:0 2px 8px rgba(0,0,0,.3);transition:.2s}
.pancard:hover{border-color:var(--acc);box-shadow:0 3px 12px rgba(140,59,42,.18)}
.pancard.focus{border-color:var(--acc);box-shadow:0 0 0 2px var(--acc)}
.pc-hd{display:flex;gap:10px;align-items:center;padding:10px 12px}
.pc-ph{width:48px;height:48px;border-radius:50%;object-fit:cover;border:1px solid var(--line);flex:none}
.pc-noph{width:48px;height:48px;border-radius:50%;background:var(--line);flex:none}
.pc-txt{flex:1;min-width:0}
.pc-nm{font-weight:600;font-size:14px;color:var(--acc);cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pc-nm:hover{text-decoration:underline}
.pc-yr{color:var(--dim);font-size:12px;margin-top:2px}
.pc-plus{fill:var(--card);stroke:var(--acc);stroke-width:1.5}
.pc-plus-txt{fill:var(--acc);font-size:12px;font-weight:600;pointer-events:none}
.pc-line.pc-sp{stroke:var(--acc);stroke-dasharray:3,3}

#pan.dragging{cursor:grabbing}
#panWrap{position:absolute;top:0;left:0;transform-origin:0 0;will-change:transform}
#panSvg{position:absolute;top:0;left:0;overflow:visible}
#panSvg path.pc-line{stroke:var(--line);fill:none;stroke-width:1.6}
#panSvg path.pc-sp{stroke:var(--acc);fill:none;stroke-width:1.4;stroke-dasharray:5 4}
.pancard{position:absolute;width:170px;height:64px;background:var(--card);border:1px solid var(--line);border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.25);cursor:pointer;user-select:none;-webkit-user-select:none;display:flex;align-items:center;padding:0}
.pancard:hover{border-color:var(--acc);box-shadow:0 3px 12px rgba(0,0,0,.35)}
.pancard.focus{border-color:var(--acc);box-shadow:0 0 0 2px var(--acc),0 3px 12px rgba(0,0,0,.4)}
.pancard .hd{display:flex;gap:8px;align-items:center;padding:0 10px;width:100%}
.pancard img{width:40px;height:40px;border-radius:50%;object-fit:cover;border:1px solid var(--line);flex:none}
.pancard .nm{font-weight:600;font-size:13px;line-height:1.2;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis}
.pancard .nm span{color:var(--acc);cursor:pointer;text-decoration:underline dotted}
.pancard .yr{color:var(--dim);font-size:11px;line-height:1.2}
.pancard.sp{border-style:dashed;opacity:.95}
.pancard .plus{color:var(--acc);font-size:16px;font-weight:700;margin-right:4px}
#panbar{position:absolute;top:10px;left:10px;right:10px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;z-index:3;pointer-events:none}
#panbar>*{pointer-events:auto}
#panSearch{min-width:160px;flex:none;width:200px;flex:0 0 auto}
#side{position:fixed;top:0;right:-440px;width:410px;max-width:94vw;height:100%;background:var(--card);border-left:1px solid var(--line);z-index:30;transition:right .3s ease;overflow:auto;padding:18px;box-sizing:border-box;-webkit-overflow-scrolling:touch}
#side.open{right:0}
#side .x{position:sticky;top:0;float:right;cursor:pointer;color:var(--tx);font-size:24px;padding:8px 14px;background:#efe6d3;border-radius:10px;z-index:2}
#side h2{margin-top:0}
#sideMask{position:fixed;inset:0;background:rgba(0,0,0,.35);display:none;z-index:25}
#sideMask.open{display:block}
</style></head><body>
__NAV__
<header class="ph"><h1>Справочник рода</h1>
<div class="sub">Все персоны древа: карточки с источниками, фильтры по ветвям и населённым пунктам. РС 1782–1858 — документальная основа, Родословная 2006 — даты предварительные.</div></header>
<div id="bar">
<input id="q" placeholder="Поиск: фамилия, имя, годы…">
<select id="br"><option value="">Все ветви</option></select>
<select id="pl"><option value="">Все НП</option></select>
<select id="treeSel" title="Параллельные деревья"></select>
<button class="tbtn" id="tabPan" title="Панорамное древо: фокус-персона, предки слева, потомки справа">🗺 Панорама</button><button class="tbtn" id="tabGraph" title="Графическое древо с линиями">🖼 Граф</button><button class="tbtn" id="tabTree" title="Показать древо">🌳 Древо</button><button class="tbtn" id="tabList">☰ Список</button>
<span id="stats"></span><a href="../tree/" title="Классическое древо в стиле MyHeritage: панорама, зум, фокус на персоне" style="margin-left:auto;color:#fff;background:var(--acc);font-size:13px;text-decoration:none;border-radius:8px;padding:8px 14px;font-weight:600">🌳 Классическое древо</a><a id="dl" title="Файл стандарта GEDCOM 7.0 для Gramps/MyHeritage" style="color:var(--acc);font-size:13px;text-decoration:none;border:1px solid var(--line);border-radius:8px;padding:8px 12px">⬇ GEDCOM (7.0)</a></div>
<div id="graph"></div>
<div id="pan"><div id="panbar"><input id="panSearch" placeholder="Поиск и прыжок…" list="panList"><datalist id="panList"></datalist><button class="tbtn" id="panFit" title="Показать всё древо">⤢ Всё древо</button><button class="tbtn" id="panHome" title="Начальная персона">🏠 Начальная</button><span class="glabel">тяни мышью/пальцем · колесо/щипок — зум · клик по карточке — центр · имя — детали</span></div><div id="panWrap"><svg id="panSvg"></svg><div id="panCards"></div></div></div>
<div id="sideMask" onclick="sideClose()"></div><div id="side"></div>
<div id="tree" style="display:none"></div>
<div id="grid"></div>
<div id="modal" onclick="if(event.target===this)modalClose()"><div id="mbox"></div></div>
<script>
const TREES = __DATA__;
const $=s=>document.querySelector(s);
let D=TREES[Object.keys(TREES)[0]];
let F={q:"",br:"",pl:""};
function yrs(p){const a=(p.birt.match(/\\d{4}/)||[])[0]||"",b=(p.deat.match(/\\d{4}/)||[])[0]||"";
 return a? b? a+"–"+b : "р. "+a : b? "†"+b.replace(/^\\d{4}/,"")+" "+b : "";}
function cards(){
 const g=$("#grid");g.innerHTML="";let n=0;
 for(const p of D.people){
  if(p.living&&!p.researcher)continue;
  const hay=(p.name+" "+p.last+" "+p.birt+" "+p.deat+" "+p.note).toLowerCase();
  if(F.q && !hay.includes(F.q))continue;
  if(F.br && p.branch!==F.br)continue;
  if(F.pl && !(p.place||"").split(" / ").includes(F.pl))continue;
  n++;
  const d=document.createElement("div");d.className="pc";
  const ph=(D.ph||{})[p.id]||[];
  const thumb=ph.length?`<img class="pthumb" src="${esc(ph[0])}" alt="" loading="lazy">`:"";
  d.innerHTML=`${thumb}<div class="nm">${esc(p.name)}</div><div class="yr">${yrs(p)}</div><span class="br">${esc(p.branch)}</span>${p.place?` <span class="br" style="color:#2f5d50">📍 ${esc(p.place)}</span>`:""}${ph.length>1?` <span class="br" style="color:#2f5d50">📷 ${ph.length}</span>`:""}`;
  d.onclick=()=>show(p.id-1);g.appendChild(d);}
 $("#stats").textContent=n+" чел.";}
function srcTag(s,u){return u?`<a class="tag" href="${esc(u)}" target="_blank" rel="noopener" title="Открыть скан">📚 ${esc(s)} ↗</a>`:`<span class="tag">📚 ${esc(s)}</span>`;}
function esc(s){return (s||"").replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
function show(i){
 const p=D.people[i];
 const link=(ids,label)=>ids.length?`<div class="rellist"><b>${label}:</b> `+ids.map(j=>`<a onclick="show(${j})">${esc(D.people[j].name)}</a>`).join("")+"</div>":"";
 $("#mbox").innerHTML=`<span class="x" onclick="modalClose()">✕</span>
 <div class="x" onclick="modalClose()" title="Закрыть">✕</div>
 <h2>${esc(p.name)}</h2>
 <div class="yr">${p.birt?("род. "+esc(p.birt)):""}${p.deat?(" · умер "+esc(p.deat)):""}</div>
 <div style="margin:8px 0">${link(p.parents,"Родители")}${link(p.spouses,"Супруг(а)")}${link(children(i),"Дети")}</div>
 ${(D.ph||{})[p.id]?`<div class="phrow">${(D.ph||{})[p.id].map(u=>`<a href="${esc(u)}" target="_blank" rel="noopener"><img src="${esc(u)}" alt="фото" loading="lazy"></a>`).join("")}</div>`:""}
 ${p.note?`<p style="overflow-wrap:anywhere">${esc(p.note)}</p>`:""}
 <div>${p.srcs.map((s,k)=>srcTag(s,(p.srcu||[])[k])).join("")}
 <span class="tag">Ветвь: ${esc(p.branch)}</span>${p.place?`<span class="tag">📍 ${esc(p.place)}</span>`:""}</div>`;
 $("#modal").style.display="flex";}
function children(i){return D.people.filter(p=>p.parents.includes(i+1)).map(p=>p.id-1);}
function modalClose(){$("#modal").style.display="none";}
window.modalClose=modalClose;
document.getElementById("modal").addEventListener("click",e=>{if(e.target.id==="modal")modalClose();});
$("#q").oninput=e=>{F.q=e.target.value.toLowerCase().trim();cards();};
const sel=$("#br");D.branches.forEach(b=>{const o=document.createElement("option");o.textContent=b;sel.appendChild(o);});
sel.onchange=e=>{F.br=e.target.value;cards();};
{const b0=new URLSearchParams(location.search).get("br");if(b0&&D.branches.includes(b0)){sel.value=b0;F.br=b0;}}
const plSel=$("#pl");
function fillPlaces(){plSel.innerHTML='<option value="">Все НП</option>';D.places.forEach(x=>{const o=document.createElement("option");o.textContent=x;plSel.appendChild(o);});}
fillPlaces();
plSel.onchange=e=>{F.pl=e.target.value;cards();};
const treeSel=$("#treeSel");
Object.keys(TREES).forEach(n=>{const o=document.createElement("option");o.value=n;o.textContent="🌳 "+n;treeSel.appendChild(o);});
treeSel.onchange=e=>{
 const n=e.target.value;D=TREES[n];
 F={q:"",br:"",pl:""};$("#q").value="";sel.value="";fillPlaces();
 $("#tree").innerHTML="";$("#graph").innerHTML="";
 document.getElementById("dl").download=n+".ged";
 cards();document.getElementById("stats").textContent="";
};
function buildTree(){
 const kidsOf={};D.people.forEach(p=>{if(p.parents.length){const k=p.parents.join(",");(kidsOf[k]=kidsOf[k]||[]).push(p.id);}});
 const shown=new Set();
 const rootIds=D.people.filter(p=>!p.parents.length).map(p=>p.id);
 function node(id){
  const p=D.people[id-1];shown.add(id);
  const sp=p.spouses.filter(s=>!shown.has(s));
  sp.forEach(s=>shown.add(s));
  const kidKeys=Object.keys(kidsOf).filter(k=>k.split(",").map(Number).some(x=>x===id||sp.includes(x)));
  const kids=[...new Set(kidKeys.flatMap(k=>kidsOf[k]))].filter(x=>!shown.has(x));
  let h=`<li><span class="tnode${p.parents.length?"":" root"}" onclick="show(${id})"><span class="nm">${esc(p.name)}</span><span class="yr">${yrs(p)}</span>`+
   sp.map(s=>{const q=D.people[s-1];return `<span class="sp"> ♥ ${esc(q.name)}${q.birt?" "+yrs(q):""}</span>`;}).join("")+`</span>`;
  if(kids.length){h+=` <button class="tg" onclick="tg(this)">−</button><ul>`+kids.map(node).join("")+`</ul>`;}
  return h+`</li>`;
 }
 $("#tree").innerHTML="<ul>"+rootIds.map(node).join("")+"</ul>";
}
function tg(b){const ul=b.nextElementSibling;const hid=ul.style.display==="none";
 ul.style.display=hid?"":"none";b.textContent=hid?"−":"+";event.stopPropagation();}
function buildGraph(){
 const kidsOf={};D.people.forEach(p=>{if(p.parents.length){const k=p.parents.join(",");(kidsOf[k]=kidsOf[k]||[]).push(p.id);}});
 // couple = primary node + spouses drawn inside same box (same generation window)
 const unit={},primOf={};
 const seen=new Set();
 D.people.forEach(p=>{if(seen.has(p.id))return;const ids=[p.id,...p.spouses.filter(s=>!seen.has(s))];ids.forEach(i=>{seen.add(i);primOf[i]=p.id;});unit[p.id]=ids;});
 // generation window of a couple: below the deepest set of parents (spouse always joins the same window)
 const udepth={},udepthGuard=new Set();
 function udep(u){
  if(udepth[u]!==undefined)return udepth[u];
  if(udepthGuard.has(u))return 0;
  udepthGuard.add(u);
  let d=0;
  const pus=[...new Set(unit[u].flatMap(i=>D.people[i-1].parents).map(x=>primOf[x]).filter(x=>x!==undefined&&x!==u))];
  if(pus.length)d=1+Math.max(...pus.map(udep));
  udepthGuard.delete(u);
  udepth[u]=d;return d;}
 Object.keys(unit).forEach(u=>udep(u));
 const depth=udepth; // depth indexed by primary id (used by place)
 // layout: compute subtree widths
 W=170,H=52,GX=18,GY=70,SW=14; // box w/h, gaps, spouse subwidth
 const pos={},uW={};
 function widthOf(id){if(uW[id])return uW[id];
  let w=unit[id].length*(W+SW)-SW+GX;
  const p=D.people[id-1];
  const keys=Object.keys(kidsOf).filter(k=>k.split(",").map(Number).some(x=>unit[id].includes(x)));
  const kids=[...new Set(keys.flatMap(k=>kidsOf[k]).map(c=>primOf[c]))];
  if(kids.length){w=Math.max(w,kids.reduce((a,c)=>a+widthOf(c),0)+GX*(kids.length-1));}
  uW[id]=w;return w;}
 const nodes=[];let cur=0;
 let lyOff=0;
 function place(id,left){
  const w=widthOf(id);
  const cx=left+w/2;
  const p=D.people[id-1];
  const d=depth[id];
  unit[id].forEach((pid,idx)=>{pos[pid]={x:cx+(idx-(unit[id].length-1)/2)*(W+SW),y:d*GY+26+lyOff,d};});
  const keys=Object.keys(kidsOf).filter(k=>k.split(",").map(Number).some(x=>unit[id].includes(x)));
  const kids=[...new Set(keys.flatMap(k=>kidsOf[k]).map(c=>primOf[c]))];
  let cl=left;
  kids.forEach(c=>{place(c,cl);cl+=widthOf(c)+GX;});
 }
 let maxD=0;
 // forest: roots = couples without parents
 const roots=[...new Set(D.people.filter(p=>!p.parents.length).map(p=>primOf[p.id]))];
 function subDepth(id){let m=depth[id];
  const p=D.people[id-1];
  const keys=Object.keys(kidsOf).filter(k=>k.split(",").map(Number).some(x=>unit[id].includes(x)));
  const kids=[...new Set(keys.flatMap(k=>kidsOf[k]).map(c=>primOf[c]))];
  kids.forEach(c=>m=Math.max(m,subDepth(c)));return m;}
 const MAXW=1650;let lx=GX,ly=0,rowH=0;
 roots.forEach(r=>{const w=widthOf(r);
  if(lx>GX&&lx+w>MAXW){lx=GX;ly+=rowH*GY+40;rowH=0;}
  lyOff=ly;place(r,lx);lx+=w+GX;rowH=Math.max(rowH,subDepth(r)+1);});
 let maxX=0,maxY=0;Object.values(pos).forEach(q=>{maxX=Math.max(maxX,q.x);maxY=Math.max(maxY,q.y/GY);});
 let svg=`<svg width="${maxX+W+GX}" height="${(maxY+1)*GY+40}" xmlns="http://www.w3.org/2000/svg">`;
 // lines first
 const line=(x1,y1,x2,y2,cls)=>`<path class="gl ${cls||""}" d="M${x1},${y1} C${x1},${(y1+y2)/2} ${x2},${(y1+y2)/2} ${x2},${y2}"/>`;
 for(const pid in pos){const q=pos[pid];const p=D.people[pid-1];if(!p.parents.length)continue;
  const pa=p.parents[0];const pq=pos[pa];
  if(pq)svg+=line(pq.x,pq.y+H/2,q.x,q.y-H/2);}
 for(const a in unit){const ids=unit[a];for(let i=0;i<ids.length-1;i++){const q1=pos[ids[i]],q2=pos[ids[i+1]];if(q1&&q2)svg+=line(q1.x+ (W-SW)/2,q1.y,q2.x-(W-SW)/2,q2.y,"sp");}}
 // time windows: label each generation row with birth-year range of people in it
 const rowYears={};
 for(const pid in pos){const p=D.people[pid-1];const y=parseInt((p.birt.match(/\d{4}/)||[])[0]);
  const row=Math.round((pos[pid].y-26)/GY);
  if(y){rowYears[row]=rowYears[row]||[];if(!rowYears[row].includes(y))rowYears[row].push(y);}}
 for(const row in rowYears){const ys=rowYears[row].sort((a,b)=>a-b);
  const yy=row*GY+26;
  svg+=`<text class="glabel" x="4" y="${yy}" font-size="11">ок. ${ys[0]}${ys.length>1?"–"+ys[ys.length-1]:""}</text>`;}
 let userPos={};try{userPos=JSON.parse(localStorage.getItem("gedTreePos")||"{}");}catch(e){}
 for(const pid in pos){const q=pos[pid];const p=D.people[pid-1];
  const u=userPos[pid]||{};
  const dx=u.x!==undefined?u.x:q.x, dy=u.y!==undefined?u.y:q.y;
  const nm=p.name.length>16?p.name.slice(0,15)+"…":p.name;
  svg+=`<g class="gn" data-pid="${pid}" transform="translate(${dx-W/2},${dy-H/2})" onclick="show(${pid-1})"><rect width="${W}" height="${H}"/><text class="nm" x="${W/2}" y="19" text-anchor="middle">${esc(nm)}</text><text class="yr" x="${W/2}" y="35" text-anchor="middle">${yrs(p)||" "}</text></g>`;}
 svg+="</svg>";
 $("#graph").innerHTML=`<div style="padding:4px 24px;display:flex;align-items:center;gap:10px;flex-wrap:wrap" class="glabel">
  <span>Рамки можно перетаскивать мышью. Клик по рамке — карточка.</span>
  <button class="tbtn" id="resetPos" style="padding:4px 10px;font-size:12px">↺ Сбросить</button>
  <span style="margin-left:14px">Расстановка:</span>
  <select id="layoutSel" class="tbtn" style="padding:4px 8px;font-size:12px"><option value="">— общие расстановки —</option></select>
  <button class="tbtn" id="layoutLoad" style="padding:4px 10px;font-size:12px">Загрузить</button>
  <input id="layoutName" class="tbtn" style="padding:4px 8px;font-size:12px;width:130px" placeholder="имя (напр. Мой вариант)">
  <button class="tbtn" id="layoutSave" style="padding:4px 10px;font-size:12px">💾 Сохранить на сервер</button>
  <span id="layoutMsg" style="color:var(--acc)"></span>
 </div>`+svg;
 svgDrag(); layoutsUI(); graphZoomUI();
}
function graphZoomUI(){
 const wrap=document.createElement("div");
 wrap.style.cssText="display:flex;gap:8px;align-items:center;padding:2px 24px;flex-wrap:wrap";
 wrap.innerHTML=`<span style="font-size:12px;color:var(--dim)">Масштаб:</span>
  <button class="tbtn" id="gzOut" style="padding:6px 12px;font-size:15px">−</button>
  <button class="tbtn" id="gzIn" style="padding:6px 12px;font-size:15px">+</button>
  <button class="tbtn" id="gzFit" style="padding:6px 10px;font-size:12px">По ширине</button>
  <button class="tbtn" id="gz100" style="padding:6px 10px;font-size:12px">1:1</button>
  <span id="gzVal" style="font-size:12px;color:var(--dim)"></span>`;
 const g=$("#graph");
 g.insertBefore(wrap,g.firstChild);
 const svg=()=>g.querySelector("svg");
 let z=1;
 const apply=()=>{const s=svg();if(s){s.style.transformOrigin="top left";s.style.transform=`scale(${z})`;s.style.marginBottom=((z-1)*s.getBoundingClientRect().height)+"px";}
  document.getElementById("gzVal").textContent=Math.round(z*100)+"%";};
 document.getElementById("gzIn").onclick=e=>{e.stopPropagation();z=Math.min(3,z*1.25);apply();};
 document.getElementById("gzOut").onclick=e=>{e.stopPropagation();z=Math.max(0.25,z/1.25);apply();};
 document.getElementById("gzFit").onclick=e=>{e.stopPropagation();const s=svg();if(!s)return;
  z=(window.innerWidth-20)/parseFloat(s.getAttribute("width"));apply();};
 document.getElementById("gz100").onclick=e=>{e.stopPropagation();z=1;apply();};
 // initial: fit to screen on narrow devices
 if(window.innerWidth<800){const s=svg();if(s){z=(window.innerWidth-20)/parseFloat(s.getAttribute("width"));}}
 apply();
}
function layoutsUI(){
 const sel=document.getElementById("layoutSel");
 fetch("/api/layouts").then(r=>r.json()).then(d=>{d.layouts.forEach(n=>{const o=document.createElement("option");o.value=n;o.textContent=n;sel.appendChild(o);});}).catch(()=>{});
 document.getElementById("layoutLoad").onclick=(e)=>{e.stopPropagation();
  const n=sel.value;if(!n)return;
  fetch("/api/layouts/"+encodeURIComponent(n)).then(r=>r.json()).then(d=>{
   localStorage.setItem("gedTreePos",JSON.stringify(d.pos));
   document.getElementById("layoutMsg").textContent="загружено: "+n;
   buildGraph();});
 };
 document.getElementById("layoutSave").onclick=(e)=>{e.stopPropagation();
  let pos={};try{pos=JSON.parse(localStorage.getItem("gedTreePos")||"{}");}catch(err){}
  const inp=document.getElementById("layoutName");
  const n=(inp.value||sel.value||"").trim();
  const msg=document.getElementById("layoutMsg");
  if(!n){msg.textContent="укажи имя расстановки";return;}
  fetch("/api/layouts/"+encodeURIComponent(n),{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({pos})})
   .then(r=>r.json()).then(()=>{msg.textContent="сохранено: "+n;
    if(![...sel.options].some(o=>o.value===n)){const o=document.createElement("option");o.value=n;o.textContent=n;sel.appendChild(o);}
    sel.value=n;}).catch(()=>{msg.textContent="ошибка сохранения";});
 };
}
function svgDrag(){
 const svgEl=$("#graph svg");if(!svgEl)return;
 let drag=null;
 svgEl.addEventListener("pointerdown",e=>{
  const g=e.target.closest(".gn");if(!g)return;
  const m=g.transform.baseVal.getItem(0).matrix;
  drag={g,x0:e.clientX,y0:e.clientY,mx:m.e,my:m.f,pid:g.dataset.pid,moved:false};
  g.setPointerCapture(e.pointerId);
  e.preventDefault();
 });
 svgEl.addEventListener("pointermove",e=>{
  if(!drag)return;
  const dx=e.clientX-drag.x0,dy=e.clientY-drag.y0;
  if(Math.abs(dx)+Math.abs(dy)>3)drag.moved=true;
  drag.g.setAttribute("transform",`translate(${drag.mx+dx},${drag.my+dy})`);
  e.preventDefault();
 });
 svgEl.addEventListener("pointerup",e=>{
  if(!drag)return;
  if(drag.moved){
   const m=drag.g.transform.baseVal.getItem(0).matrix;
   let pos={};try{pos=JSON.parse(localStorage.getItem("gedTreePos")||"{}");}catch(err){}
   pos[drag.pid]={x:m.e+W/2,y:m.f+H/2};
   localStorage.setItem("gedTreePos",JSON.stringify(pos));
  }
  drag=null;
 });
 document.getElementById("resetPos").onclick=(e)=>{e.stopPropagation();localStorage.removeItem("gedTreePos");buildGraph();};
}
const TREE_W=170,TREE_H=52;
function sideClose(){$("#side").classList.remove("open");$("#sideMask").classList.remove("open");}
window.sideClose=sideClose;
function sideShow(i){
 const p=D.people[i];
 const link=(ids,label)=>ids.length?`<div class="rellist"><b>${label}:</b> `+ids.map(j=>`<a onclick="sideShow(${j})">${esc(D.people[j].name)}</a>`).join("")+"</div>":"";
 $("#side").innerHTML=`<span class="x" onclick="sideClose()">✕</span>
 <h2>${esc(p.name)}</h2>
 <div class="yr">${p.birt?("род. "+esc(p.birt)):""}${p.deat?(" · умер "+esc(p.deat)):""}</div>
 ${(D.ph||{})[p.id]?`<div class="phrow">${(D.ph||{})[p.id].map(u=>`<a href="${esc(u)}" target="_blank" rel="noopener"><img src="${esc(u)}" alt="фото" loading="lazy"></a>`).join("")}</div>`:""}
 <div style="margin:8px 0">${link(p.parents,"Родители")}${link(p.spouses,"Супруг(а)")}${link(children(i),"Дети")}</div>
 ${p.note?`<p style="overflow-wrap:anywhere">${esc(p.note)}</p>`:""}
 <div>${p.srcs.map((s,k)=>srcTag(s,(p.srcu||[])[k])).join("")}
 <span class="tag">Ветвь: ${esc(p.branch)}</span>${p.place?`<span class="tag">📍 ${esc(p.place)}</span>`:""}</div>`;
 $("#side").classList.add("open");$("#sideMask").classList.add("open");
}
window.sideShow=sideShow;
/* ===== Панорамное древо: раскладка и управление ===== */
const PAN={focus:null,z:1,tx:0,ty:0,built:false,moved:false};
function panBuildUnits(){
 PAN.unitOf={};PAN.primOf={};const seen=new Set();
 for(const p of D.people){if(seen.has(p.id))continue;
  const ids=[p.id,...p.spouses.filter(s=>!seen.has(s))];
  ids.forEach(i=>{seen.add(i);PAN.primOf[i]=p.id;});PAN.unitOf[p.id]=ids;}}
function panAncestors(id,depth,out){
 if(depth>6)return;
 for(const par of D.people[id-1].parents){
  if(!out.has(par)){out.set(par,depth);panAncestors(par,depth+1,out);}}}
function panDescendants(id,depth,out){
 if(depth>6)return;
 for(const c of D.people.filter(x=>x.parents.includes(id)).map(x=>x.id)){
  if(!out.has(c)){out.set(c,depth);panDescendants(c,depth+1,out);}}}
function panLayout(focus){
 panBuildUnits();
 const anc=new Map(),desc=new Map();
 panAncestors(focus,1,anc);panDescendants(focus,1,desc);
 const nodes=new Set([focus,...anc.keys(),...desc.keys()]);
 for(const id of [...nodes]){for(const s of D.people[id-1].spouses)nodes.add(s);}
 const col={};
 for(const [id,d] of anc)col[id]=-d;
 for(const [id,d] of desc)col[id]=d;
 col[focus]=0;
 for(const id of nodes){const prim=PAN.primOf[id];if(col[id]===undefined&&col[prim]!==undefined)col[id]=col[prim];}
 for(const id of nodes)if(col[id]===undefined)col[id]=0;
 const CARDW=170,CARDH=70,COLSTEP=280,UNIT=75,GAP=14;
 const colMem={};for(const id of nodes){const u=PAN.primOf[id];(colMem[col[id]]=colMem[col[id]]||[]);if(!colMem[col[id]].includes(u))colMem[col[id]].push(u);}
 const kidsOf={};
 for(const id of nodes){
  const pu=PAN.primOf[id];
  for(const par of D.people[id-1].parents){
   const gu=PAN.primOf[par];
   if(!nodes.has(gu)||gu===pu)continue;
   kidsOf[gu]=kidsOf[gu]||[];
   if(!kidsOf[gu].includes(pu))kidsOf[gu].push(pu);}}
 const yOf={},nextY={};
 const cols=Object.keys(colMem).map(Number).sort((a,b)=>b-a);
 for(const c of cols){
  const arr=colMem[c];
  const key=u=>{const ks=(kidsOf[u]||[]).filter(k=>yOf[k]!==undefined);
   if(ks.length)return ks.reduce((s,k)=>s+yOf[k],0)/ks.length;
   const b=parseInt(D.people[u-1].birt)||9999;return b*10000+u;};
  arr.sort((a,b)=>key(a)-key(b));
  nextY[c]=nextY[c]||0;
  for(const u of arr){
   let y=nextY[c];
   const ks=(kidsOf[u]||[]).filter(k=>yOf[k]!==undefined);
   if(ks.length){const ys=ks.map(k=>yOf[k]);
    const mid=(Math.min(...ys)+Math.max(...ys))/2;
    if(mid>y)y=mid;}
   yOf[u]=y;
   nextY[c]=y+UNIT*((PAN.unitOf[u]||[u]).length-1)+CARDH+GAP;}}
 const pos={};
 for(const id of nodes){
  const u=PAN.unitOf[id]||[id];
  const baseX=col[id]*COLSTEP,baseY=yOf[PAN.primOf[id]]||0;
  u.forEach((pid,si)=>{pos[pid]={x:baseX,y:baseY+si*UNIT};});}
 let minX=0,maxX=0,minY=0,maxY=0;
 for(const q of Object.values(pos)){
  minX=Math.min(minX,q.x);maxX=Math.max(maxX,q.x+CARDW);
  minY=Math.min(minY,q.y);maxY=Math.max(maxY,q.y+CARDH);}
 const offsetX=-minX+50,offsetY=-minY+50;
 for(const id in pos){pos[id].x+=offsetX;pos[id].y+=offsetY;}
 return {pos,maxX:maxX-minX+100,maxY:maxY-minY+100,CARDW,CARDH,focus};
}
function panRender(){
 if(PAN.focus==null){
  let den=D.people.find(p=>/Денис/i.test(p.name));
  PAN.focus=den?den.id:(D.people.map(p=>p.id).find(id=>D.people.some(x=>x.parents.includes(id)))||D.people[0].id);}
 const L=panLayout(PAN.focus);PAN.L=L;
 let svg="";
 const line=(x1,y1,x2,y2,cls)=>`<path class="pc-line ${cls||""}" d="M${x1},${y1} L${(x1+x2)/2},${y1} L${(x1+x2)/2},${y2} L${x2},${y2}"/>`;
 for(const pid in L.pos){const q=L.pos[pid];const p=D.people[pid-1];
  for(const par of p.parents){const pq=L.pos[par];if(pq)svg+=line(pq.x+L.CARDW,pq.y+L.CARDH/2,q.x,q.y+L.CARDH/2);}
  for(const s of p.spouses){const sq=L.pos[s];if(sq&&s>p.id)svg+=line(q.x+L.CARDW/2,q.y+L.CARDH,sq.x+L.CARDW/2,sq.y,"pc-sp");}}
 const svgEl=$("#panSvg");
 svgEl.innerHTML=svg;
 svgEl.setAttribute("width",L.maxX+80);svgEl.setAttribute("height",L.maxY+40);
 let h="";
 for(const pid in L.pos){const q=L.pos[pid];const p=D.people[pid-1];
  const ph=(D.ph||{})[p.id]||[];
  const isSp=PAN.primOf[p.id]!==p.id;
  const plus=isSp?'<span class="plus">+</span>':"";
  h+=`<div class="pancard${p.id===PAN.focus?" focus":""}${isSp?" sp":""}" data-pid="${p.id}" style="left:${q.x}px;top:${q.y}px;width:${L.CARDW}px">
   <div class="hd">${plus}${ph.length?`<img src="${esc(ph[0])}" alt="">`:""}
   <div><div class="nm"><span onclick="sideShow(${p.id});event.stopPropagation()">${esc(p.name)}</span></div>
   <div class="yr">${yrs(p)||"&nbsp;"}</div></div></div></div>`;}
 $("#panCards").innerHTML=h;
 document.querySelectorAll("#panCards .pancard").forEach(el=>{
  el.addEventListener("click",e=>{if(PAN.moved)return;panFocus(+el.dataset.pid);});});
 PAN.built=true;
}
function panApply(){
 const w=$("#panWrap");
 w.style.transition=PAN.anim?"transform .45s ease":"none";
 w.style.transform=`translate(${PAN.tx}px,${PAN.ty}px) scale(${PAN.z})`;}
function panCenterOn(x,y){
 const r=$("#pan").getBoundingClientRect();
 PAN.tx=r.width/2-x*PAN.z;PAN.ty=r.height/2-y*PAN.z;panApply();}
function panFocus(id){
 const was=PAN.focus;
 if(PAN.focus!==id){PAN.focus=id;panRender();}
 const q=PAN.L&&PAN.L.pos[PAN.focus];
 if(!q){panFitAll();return;}
 if(was===id)PAN.anim=true;
 panCenterOn(q.x+PAN.L.CARDW/2,q.y+PAN.L.CARDH/2);}
function panOpen(){
 const r=$("#pan").getBoundingClientRect();
 const q=PAN.L&&PAN.L.pos[PAN.focus];
 if(!q){panFitAll();return;}
 PAN.anim=false;
 PAN.z=r.width<700?0.62:0.88;
 panCenterOn(q.x+PAN.L.CARDW/2,q.y+PAN.L.CARDH/2);
 requestAnimationFrame(()=>{PAN.anim=true;});}
function panFitAll(){
 const r=$("#pan").getBoundingClientRect();
 const L=PAN.L;
 PAN.z=Math.min(2,Math.max(0.3,Math.min(r.width/(L.maxX+40),r.height/(L.maxY+40))));
 PAN.tx=(r.width-L.maxX*PAN.z)/2;PAN.ty=16;PAN.anim=false;panApply();
 requestAnimationFrame(()=>{PAN.anim=true;});}
function panInit(){
 if(PAN.inited)return;PAN.inited=true;
 const dl=document.getElementById("panList");
 D.people.forEach(p=>{const o=document.createElement("option");o.value=p.name;dl.appendChild(o);});
 const inp=document.getElementById("panSearch");
 inp.onchange=()=>{const v=inp.value.toLowerCase().trim();if(!v)return;
  const hit=D.people.find(p=>(p.name+" "+p.last).toLowerCase().includes(v));
  if(hit){panFocus(hit.id);inp.blur();}};
 document.getElementById("panFit").onclick=e=>{e.stopPropagation();panFitAll();};
 document.getElementById("panHome").onclick=e=>{e.stopPropagation();
  let den=D.people.find(p=>/Денис/i.test(p.name));
  panFocus(den?den.id:D.people[0].id);};
 const pan=document.getElementById("pan");
 const ptrs=new Map();let lastDist=0,startTx=0,startTy=0,sx=0,sy=0;
 pan.addEventListener("pointerdown",e=>{if(e.target.closest("input,select,button,a,.pancard"))return;
  pan.setPointerCapture(e.pointerId);
  ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});
  if(ptrs.size===1){startTx=PAN.tx;startTy=PAN.ty;sx=e.clientX;sy=e.clientY;}
  PAN.moved=false;pan.classList.add("dragging");PAN.anim=false;panApply();e.preventDefault();});
 pan.addEventListener("pointermove",e=>{if(!ptrs.has(e.pointerId))return;
  ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});
  if(ptrs.size===1){
   if(Math.abs(e.clientX-sx)+Math.abs(e.clientY-sy)>4)PAN.moved=true;
   PAN.tx=startTx+(e.clientX-sx);PAN.ty=startTy+(e.clientY-sy);panApply();}
  else if(ptrs.size===2){const [a,b]=[...ptrs.values()];
   const d=Math.hypot(a.x-b.x,a.y-b.y);
   if(lastDist){const k=d/lastDist;
    const r=pan.getBoundingClientRect();const cx=(a.x+b.x)/2-r.left,cy=(a.y+b.y)/2-r.top;
    const nz=Math.min(2,Math.max(0.3,PAN.z*k));const kk=nz/PAN.z;
    PAN.tx=cx-(cx-PAN.tx)*kk;PAN.ty=cy-(cy-PAN.ty)*kk;PAN.z=nz;PAN.moved=true;panApply();}
   lastDist=d;}});
 const endPtr=e=>{ptrs.delete(e.pointerId);lastDist=0;
  if(!ptrs.size){pan.classList.remove("dragging");setTimeout(()=>{PAN.moved=false;},80);}};
 pan.addEventListener("pointerup",endPtr);pan.addEventListener("pointercancel",endPtr);
 pan.addEventListener("wheel",e=>{e.preventDefault();
  const r=pan.getBoundingClientRect();const cx=e.clientX-r.left,cy=e.clientY-r.top;
  const k=e.deltaY<0?1.12:1/1.12;
  const nz=Math.min(2,Math.max(0.3,PAN.z*k));const kk=nz/PAN.z;
  PAN.tx=cx-(cx-PAN.tx)*kk;PAN.ty=cy-(cy-PAN.ty)*kk;PAN.z=nz;panApply();},{passive:false});
}
$("#tabPan").onclick=()=>{sideClose();$("#pan").style.display="block";$("#graph").style.display="none";$("#tree").style.display="none";$("#grid").style.display="none";$("#tabPan").classList.add("on");$("#tabGraph").classList.remove("on");$("#tabTree").classList.remove("on");$("#tabList").classList.remove("on");requestAnimationFrame(()=>{panInit();panRender();panOpen();});};
$("#tabGraph").onclick=()=>{sideClose();if(!$("#graph").innerHTML||!$("#graph svg"))buildGraph();$("#graph").style.display="block";$("#pan").style.display="none";$("#tree").style.display="none";$("#grid").style.display="none";$("#tabGraph").classList.add("on");$("#tabPan").classList.remove("on");$("#tabTree").classList.remove("on");$("#tabList").classList.remove("on");};
$("#tabTree").onclick=()=>{sideClose();if(!$("#tree").innerHTML)buildTree();$("#tree").style.display="";$("#pan").style.display="none";$("#grid").style.display="none";$("#tabTree").classList.add("on");$("#tabPan").classList.remove("on");$("#tabGraph").classList.remove("on");$("#tabList").classList.remove("on");};
$("#tabList").onclick=()=>{sideClose();$("#graph").style.display="none";$("#pan").style.display="none";$("#tree").style.display="none";$("#grid").style.display="";$("#tabList").classList.add("on");$("#tabPan").classList.remove("on");$("#tabTree").classList.remove("on");$("#tabGraph").classList.remove("on");};

cards();
const GEDS=__GEDS__;
const dla=document.getElementById("dl");
dla.href="data:text/plain;charset=utf-8;base64,"+GEDS[Object.keys(TREES)[0]];
dla.download=Object.keys(TREES)[0]+".ged";
treeSel.addEventListener("change",()=>{dla.href="data:text/plain;charset=utf-8;base64,"+GEDS[treeSel.value];});
document.addEventListener("keydown",e=>{if(e.key==="Escape"){modalClose();sideClose();}});
</script></body></html>"""

import base64
pub = {name: public_ged(TREES_DIR/(name+".ged"), trees[name]) for name in trees}
geds = {name: base64.b64encode(t.encode("utf-8")).decode() for name, t in pub.items()}
# открытая выгрузка древа: без сведений о живущих
(SITE / "osyshnye-v7.ged").write_text(pub["Осышные" if "Осышные" in pub else list(pub)[0]], encoding="utf-8")
import build_pages
OUT.write_text(TPL.replace("__NAVCSS__", build_pages.NAV_CSS).replace("__NAV__", build_pages.nav("../", "people")).replace("__DATA__", payload).replace("__GEDS__", json.dumps(geds)), encoding="utf-8")
print(f"OK: {OUT} ({OUT.stat().st_size} bytes), trees={list(trees)}")

# ===== Страница интерактивного древа в стиле MyHeritage (светлая тема) =====
TREE_OUT = SITE / "tree" / "index.html"
TREE_OUT.parent.mkdir(parents=True, exist_ok=True)
tname = "osyshnye-v7" if "osyshnye-v7" in trees else list(trees)[0]
tdata = trees[tname]
TREE_TPL = r'''<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=yes">
<title>Род Осышных — классическое древо</title>
<style>
:root{--bg:#f6f1e6;--card:#fffdf8;--line:#ddd2bd;--tx:#23201b;--dim:#6f685b;--acc:#8c3b2a;--accSoft:#efe6d3}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.45 system-ui,Segoe UI,Roboto,sans-serif;overflow:hidden}
#top{position:absolute;top:0;left:0;right:0;z-index:5;display:flex;gap:10px;align-items:center;padding:10px 16px;background:rgba(255,255,255,.92);border-bottom:1px solid var(--line);backdrop-filter:blur(4px)}
h1{margin:0;font:600 19px Georgia,"PT Serif",serif}
a.home{color:var(--acc);text-decoration:none;font-size:14px;border:1px solid var(--line);border-radius:8px;padding:6px 10px;background:#fff}
#q{background:#fff;color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size:14px;width:220px}
.btn{cursor:pointer;background:#fff;color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:7px 12px;font-size:14px}
.btn:hover{border-color:var(--acc);color:var(--acc)}
#hint{color:var(--dim);font-size:12px;margin-left:auto}
#stage{position:absolute;inset:0;overflow:hidden;touch-action:none;cursor:grab;background:radial-gradient(1400px 700px at 50% 30%,#ffffff 0%,var(--bg) 70%)}
#stage.drag{cursor:grabbing}
#wrap{position:absolute;top:0;left:0;transform-origin:0 0;will-change:transform}
#lines,#hits{position:absolute;top:0;left:0;overflow:visible}
#lines path{fill:none;stroke:#c9bca2;stroke-width:1.6}
#lines path.sp{stroke:var(--acc);stroke-dasharray:5 4;stroke-width:1.4}
.tcard{position:absolute;width:170px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:9px 10px;cursor:pointer;user-select:none;-webkit-user-select:none;box-shadow:0 1px 3px rgba(20,30,50,.08);transition:box-shadow .15s,border-color .15s}
.tcard:hover{border-color:var(--acc);box-shadow:0 3px 10px rgba(140,59,42,.18)}
.tcard.focus{border-color:var(--acc);box-shadow:0 0 0 2px var(--acc)}
.tcard.dim{opacity:.85}
.tcard .hd{display:flex;gap:9px;align-items:center}
.tcard img{width:44px;height:44px;border-radius:50%;object-fit:cover;border:1px solid var(--line);flex:none;background:#eef1f5}
.tcard .ph0{width:44px;height:44px;border-radius:50%;flex:none;background:var(--accSoft) center/26px no-repeat url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='%23bfae8f'%3Epath d='M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm0 2c-4 0-7 2-7 4.5V20h14v-1.5c0-2.5-3-4.5-7-4.5z'/%3E/svg%3E")}
.tcard .nm{font-weight:600;font-size:13px;line-height:1.25}
.tcard .yr{color:var(--dim);font-size:11px}
.tg{position:absolute;top:-8px;right:-8px;width:22px;height:22px;border-radius:50%;border:1px solid var(--line);background:#fff;color:var(--acc);font-size:14px;line-height:1;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0}
.tg:hover{border-color:var(--acc)}
.tcard.folded .hd{opacity:.55}
#side{position:fixed;top:0;right:-420px;width:400px;max-width:94vw;height:100%;background:#fff;border-left:1px solid var(--line);z-index:30;transition:right .3s ease;overflow:auto;padding:18px}
#side.open{right:0}
#side .x{position:sticky;top:0;float:right;cursor:pointer;font-size:22px;padding:6px 12px;background:#fff;border:1px solid var(--line);border-radius:10px}
#side h2{margin:4px 0 2px;font-size:20px}
#side .yr{color:var(--dim)}
#side img.big{width:110px;height:110px;border-radius:12px;object-fit:cover;border:1px solid var(--line);margin:8px 0}
.rellist{margin:8px 0}.rellist b{display:block;font-size:12px;color:var(--dim);text-transform:uppercase;letter-spacing:.04em}
.rellist a{color:var(--acc);cursor:pointer;text-decoration:none;display:inline-block;margin:2px 10px 2px 0}
.rellist a:hover{text-decoration:underline}
#mask{position:fixed;inset:0;background:rgba(30,40,60,.25);display:none;z-index:25}
#mask.open{display:block}
#zoom{position:absolute;right:16px;bottom:20px;z-index:6;display:flex;flex-direction:column;gap:8px}
#zoom .btn{width:40px;height:40px;font-size:18px;display:flex;align-items:center;justify-content:center;padding:0}
</style></head><body>
<div id="top">
 <a class="home" href="../">← Род Осышных</a>
 <h1>Древо</h1>
 <input id="q" placeholder="Поиск: имя, годы…" list="ql"><datalist id="ql"></datalist>
 <button class="btn" id="fit">⤢ Всё древо</button>
 <span id="cnt"></span>
 <span id="hint">тяни мышью · колесо/щипок — зум · клик — фокус · ⟲ сворачивает ветку</span>
</div>
<div id="stage"><div id="wrap"><svg id="lines"></svg><div id="cards"></div></div></div>
<div id="zoom"><button class="btn" id="zin">＋</button><button class="btn" id="zout">−</button><button class="btn" id="z100">1:1</button></div>
<div id="mask"></div><div id="side"></div>
<script>
const D=__DATA__;
const $=s=>document.querySelector(s);
const esc=s=>(s||"").replace(/[&<>"&]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const ph=id=>(D.ph||{})[id]||[];
const PH=""; // фото лежат в корне сайта (/photos/...), абсолютный путь от /tree/
function yrs(p){const a=(p.birt.match(/\d{4}/)||[])[0]||"",b=(p.deat.match(/\d{4}/)||[])[0]||"";
 return a? b? a+"–"+b : "р. "+a : b? "† "+b : "";}
const kidsOf=id=>D.people.filter(p=>p.parents.includes(id)).map(p=>p.id);
// --- юниты (пара+супруги) ---
const unitOf={},primOf={},seen=new Set();
D.people.forEach(p=>{if(seen.has(p.id))return;const ids=[p.id,...p.spouses.filter(s=>!seen.has(s))];
 ids.forEach(i=>{seen.add(i);primOf[i]=p.id;});unitOf[p.id]=ids;});
const folded=new Set();
const W=170,GX=22,GY=110,CARDH=66;
let pos={};
function kidsOfUnit(u){
 const keys=new Set();
 u.forEach(i=>kidsOf(i).forEach(k=>keys.add(primOf[k])));
 return [...keys].filter(k=>k!==u[0]);}
function widthOf(u){let w=u.length*(W+8)-8+GX;
 if(!folded.has(u[0])){const ks=kidsOfUnit(u);if(ks.length)w=Math.max(w,ks.reduce((a,k)=>a+widthOf(unitOf[k]),0)+GX*(ks.length-1));}
 return w;}
function place(u,left,depth){
 const cx=left+widthOf(u)/2;
 u.forEach((pid,si)=>{pos[pid]={x:cx+(si-(u.length-1)/2)*(W+8),y:depth*GY+20};});
 if(folded.has(u[0]))return;
 let cl=left;kidsOfUnit(u).forEach(k=>{place(unitOf[k],cl,depth+1);cl+=widthOf(unitOf[k])+GX;});}
function layout(){pos={};
 const roots=[...new Set(D.people.filter(p=>!p.parents.length).map(p=>primOf[p.id]))];
 let lx=GX;const depths={};
 function subD(u){let m=0;if(!folded.has(u[0]))kidsOfUnit(u).forEach(k=>{m=Math.max(m,1+subD(unitOf[k]));});return m;}
 roots.forEach(r=>{place(unitOf[r],lx,0);lx+=widthOf(unitOf[r])+GX;});
 let mx=0,my=0;Object.values(pos).forEach(q=>{mx=Math.max(mx,q.x+W);my=Math.max(my,q.y+CARDH);});
 return {mx:mx+40,my:my+60};}
function draw(){
 const L=layout();
 let svg="";
 const path=(x1,y1,x2,y2,cls)=>`<path class="${cls||""}" d="M${x1},${y1} C${x1},${(y1+y2)/2} ${x2},${(y1+y2)/2} ${x2},${y2}"/>`;
 for(const pid in pos){const q=pos[pid];const p=D.people[pid-1];
  // линия ребёнок ← брак родителей (от midpoint супружеской пары)
  if(p.parents.length&&!folded.has(primOf[p.parents[0]]||p.parents[0])){
   const pq=p.parents.map(x=>pos[x]).filter(Boolean);
   if(pq.length){const px=pq.reduce((a,c)=>a+c.x,0)/pq.length+ (pq.length===2? (W+8)/2*0:0);
    const midx=(pos[p.parents[0]].x+ (pos[p.parents[1]]?pos[p.parents[1]].x:pos[p.parents[0]].x+W+8))/2+W/2- (pos[p.parents[1]]?W/2:0);
    svg+=path(pos[p.parents[0]].x+W/2,pos[p.parents[0]].y+CARDH,q.x+W/2,q.y);}
  }
  for(const s of p.spouses)if(pos[s]&&s>p.id)svg+=path(q.x+W,q.y+CARDH/2,pos[s].x,pos[s].y+CARDH/2,"sp");
 }
 const lines=$("#lines");lines.innerHTML=svg;
 lines.setAttribute("width",L.mx);lines.setAttribute("height",L.my);
 let h="";
 for(const pid in pos){const q=pos[pid];const p=D.people[pid-1];
  const photos=ph(p.id);
  const img=photos.length?`<img src="${PH+esc(photos[0])}" alt="" loading="lazy" onerror="this.outerHTML='<div class=ph0></div>'">`:'<div class="ph0"></div>';
  const kk=p.spouses.length?kidsOfUnit(unitOf[primOf[p.id]]).length:0;
  const canFold=primOf[p.id]===p.id&&kk>0;
  const hasUnit=p.spouses.length>0&&primOf[p.id]!==p.id;
  h+=`<div class="tcard${+pid===FOCUS?" focus":""}${folded.has(primOf[p.id])?" folded":""}" data-pid="${pid}" style="left:${q.x}px;top:${q.y}px">`+
     `<div class="hd">${img}<div><div class="nm">${esc(p.name)}</div><div class="yr">${yrs(p)||"&nbsp;"}</div></div></div>`+
     (canFold?`<button class="tg" title="${folded.has(primOf[p.id])?"развернуть":"свернуть"} ветку">${folded.has(primOf[p.id])?"+":"−"}</button>`:"")+
     `</div>`;}
 $("#cards").innerHTML=h;
 document.querySelectorAll(".tcard").forEach(el=>{
  el.addEventListener("click",e=>{
   if(DRAGMOVED)return;
   focus(+el.dataset.pid,true);});
  const tg=el.querySelector(".tg");
  if(tg)tg.onclick=e=>{e.stopPropagation();const pid=+el.dataset.pid;
   if(folded.has(pid))folded.delete(pid);else folded.add(pid);draw();};});
 $("#cnt").textContent=D.people.length+" чел.";
 return L;}
let FOCUS=null;
// --- зум/пан ---
const ST={z:1,tx:0,ty:0,anim:false};let DRAGMOVED=false;
function apply(){const w=$("#wrap");w.style.transition=ST.anim?"transform .4s ease":"none";
 w.style.transform=`translate(${ST.tx}px,${ST.ty}px) scale(${ST.z})`;}
function centerOn(x,y,anim){const r=$("#stage").getBoundingClientRect();
 ST.tx=r.width/2-x*ST.z;ST.ty=Math.max(60,r.height*0.45-y*ST.z);ST.anim=!!anim;apply();}
function fit(anim){const L=layout();const r=$("#stage").getBoundingClientRect();
 ST.z=Math.min(1.2,Math.max(0.25,Math.min((r.width-40)/L.mx,(r.height-120)/L.my)));
 ST.tx=(r.width-L.mx*ST.z)/2;ST.ty=70;ST.anim=!!anim;apply();}
function focus(id,center){FOCUS=id;
 document.querySelectorAll(".tcard").forEach(el=>el.classList.toggle("focus",+el.dataset.pid===id));
 const q=pos[id];if(q&&center)centerOn(q.x+W/2,q.y+CARDH/2,true);
 sideShow(id);}
(function initPan(){const st=$("#stage");const ptrs=new Map();let lastDist=0,sx=0,sy=0,tx0=0,ty0=0;
 st.addEventListener("pointerdown",e=>{if(e.target.closest("#side,#top,#zoom"))return;
  st.setPointerCapture(e.pointerId);ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});
  if(ptrs.size===1){tx0=ST.tx;ty0=ST.ty;sx=e.clientX;sy=e.clientY;}
  DRAGMOVED=false;st.classList.add("drag");ST.anim=false;apply();e.preventDefault();});
 st.addEventListener("pointermove",e=>{if(!ptrs.has(e.pointerId))return;
  ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});
  if(ptrs.size===1){if(Math.abs(e.clientX-sx)+Math.abs(e.clientY-sy)>4)DRAGMOVED=true;
   ST.tx=tx0+e.clientX-sx;ST.ty=ty0+e.clientY-sy;apply();}
  else if(ptrs.size===2){const[a,b]=[...ptrs.values()];const d=Math.hypot(a.x-b.x,a.y-b.y);
   if(lastDist){const r=st.getBoundingClientRect();const cx=(a.x+b.x)/2-r.left,cy=(a.y+b.y)/2-r.top;
    const nz=Math.min(2,Math.max(0.2,ST.z*d/lastDist)),k=nz/ST.z;
    ST.tx=cx-(cx-ST.tx)*k;ST.ty=cy-(cy-ST.ty)*k;ST.z=nz;DRAGMOVED=true;apply();}lastDist=d;}});
 const end=e=>{ptrs.delete(e.pointerId);lastDist=0;if(!ptrs.size){st.classList.remove("drag");setTimeout(()=>DRAGMOVED=false,60);}};
 st.addEventListener("pointerup",end);st.addEventListener("pointercancel",end);
 st.addEventListener("wheel",e=>{e.preventDefault();
  const r=st.getBoundingClientRect(),cx=e.clientX-r.left,cy=e.clientY-r.top;
  const k=e.deltaY<0?1.12:1/1.12;const nz=Math.min(2,Math.max(0.2,ST.z*k)),kk=nz/ST.z;
  ST.tx=cx-(cx-ST.tx)*kk;ST.ty=cy-(cy-ST.ty)*kk;ST.z=nz;apply();},{passive:false});
})();
$("#zin").onclick=()=>{const r=$("#stage").getBoundingClientRect();const cx=r.width/2,cy=r.height/2;
 const nz=Math.min(2,ST.z*1.25),k=nz/ST.z;ST.tx=cx-(cx-ST.tx)*k;ST.ty=cy-(cy-ST.ty)*k;ST.z=nz;apply();};
$("#zout").onclick=()=>{const r=$("#stage").getBoundingClientRect();const cx=r.width/2,cy=r.height/2;
 const nz=Math.max(0.2,ST.z/1.25),k=nz/ST.z;ST.tx=cx-(cx-ST.tx)*k;ST.ty=cy-(cy-ST.ty)*k;ST.z=nz;apply();};
$("#z100").onclick=()=>{const q=FOCUS&&pos[FOCUS];if(q){ST.z=1;centerOn(q.x+W/2,q.y+CARDH/2,true);}else fit(true);};
$("#fit").onclick=()=>fit(true);
// --- профиль ---
function sideClose(){$("#side").classList.remove("open");$("#mask").classList.remove("open");}
window.sideClose=sideClose;
function sideShow(i){const p=D.people[i-1];
 const nav=(ids,label)=>ids.length?`<div class="rellist"><b>${label}</b>`+ids.map(j=>`<a onclick="navTo(${j})">${esc(D.people[j-1].name)}</a>`).join("")+"</div>":"";
 const photos=ph(p.id);
 $("#side").innerHTML=`<span class="x" onclick="sideClose()">✕</span>
  <h2>${esc(p.name)}</h2><div class="yr">${p.birt?("род. "+esc(p.birt)):""}${p.deat?(" · умер "+esc(p.deat)):""}</div>
  ${photos.length?`<img class="big" src="${PH+esc(photos[0])}" alt="">`:""}
  <div style="margin:10px 0;display:flex;gap:8px;flex-wrap:wrap">
   <button class="btn" onclick="navParents(${p.id})">↑ Родители</button>
   <button class="btn" onclick="navKids(${p.id})">↓ Дети</button>
   <button class="btn" onclick="navSp(${p.id})">♥ Супруг(и)</button>
  </div>
  ${nav(p.parents,"Родители")}${nav(p.spouses,"Супруг(и)")}${nav(kidsOf(p.id),"Дети")}
  ${p.note?`<p style="color:var(--dim);font-size:13px;overflow-wrap:anywhere">${esc(p.note)}</p>`:""}
  ${(p.srcs||[]).length?`<div style="margin:8px 0;font-size:12px"><b style="color:var(--dim)">Источники</b>`+p.srcs.map((x,k)=>{const u=(p.srcu||[])[k];return `<div style="margin:3px 0;overflow-wrap:anywhere">📚 `+(u?`<a href="${esc(u)}" target="_blank" rel="noopener" title="Открыть скан">${esc(x)} ↗</a>`:esc(x))+`</div>`;}).join("")+`</div>`:""}
  <div style="color:var(--dim);font-size:12px">Ветвь: ${esc(p.branch)}${p.place?" · 📍 "+esc(p.place):""}</div>`;
 $("#side").classList.add("open");$("#mask").classList.add("open");}
window.navTo=j=>{focus(j,true);};
window.navParents=id=>{const pa=D.people[id-1].parents[0];if(pa)focus(pa,true);};
window.navKids=id=>{const k=kidsOf(id)[0];if(k)focus(k,true);};
window.navSp=id=>{const s=D.people[id-1].spouses[0];if(s)focus(s,true);};
$("#mask").onclick=sideClose;
document.addEventListener("keydown",e=>{if(e.key==="Escape")sideClose();});
// --- поиск ---
(function(){const dl=$("#ql");D.people.forEach(p=>{const o=document.createElement("option");o.value=p.name;dl.appendChild(o);});
 $("#q").onchange=()=>{const v=$("#q").value.toLowerCase().trim();if(!v)return;
  const hit=D.people.find(p=>(p.name+" "+p.last+" "+p.birt).toLowerCase().includes(v));
  if(hit)focus(hit.id,true);};})();
// --- старт: фокус на Денисе или первом с родителями ---
let start=D.people.find(p=>/Денис/i.test(p.name));
if(!start)start=D.people.find(p=>p.parents.length)||D.people[0];
FOCUS=start.id;draw();sideShow(start.id);
requestAnimationFrame(()=>{const r=$("#stage").getBoundingClientRect();
 if(r.width<700)fit(false);else{const q=pos[start.id];if(q){ST.z=1;centerOn(q.x+W/2,q.y+CARDH/2,false);}}});
</script></body></html>'''
TREE_OUT.write_text(TREE_TPL.replace("__DATA__", json.dumps(tdata, ensure_ascii=False)), encoding="utf-8")
print(f"OK: {TREE_OUT} ({TREE_OUT.stat().st_size} bytes)")

build_pages.build(trees, SITE, TREES_DIR)
