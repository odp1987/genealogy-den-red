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
    ("Гиагинская", "Гиагинск"),
]
# Сканы ревизских сказок на Яндекс.Диске семьи: плёнка FamilySearch -> папка.
SCAN_BASE = "https://disk.yandex.ru/d/gnkr9j3OLwPW_A/Ахтырка и Сумская Волость/Краснополье/Краснополье_РС/"
SCAN_DIRS = {
    "005681995": "005681995 - 4 РС Краснополье", "103551275": "103551275 - 5 РС Краснополье",
    "103552821": "103552821 - 6 РС Краснополье", "103762444": "103762444 - 7 РС Краснополье",
    "005681981": "005681981 - 8 РС Краснополье 1835", "103500928": "103500928 - 9 РС Краснополье",
}
SCAN_ALT = {"110303759": "https://disk.yandex.ru/d/eqdD-JMGducwhQ/",
            "007804449": SCAN_BASE.replace("Краснополье_РС/", "") + urllib.parse.quote("Краснополье МК/1776-1780, 1782-1789, 1791-1799 Краснополье/")}   # плёнки в других общих папках
URL_RE = re.compile(r"\s*(https?://\S+)")
def src_text(src):
    """Подпись источника без адреса (адрес уходит в ссылку)."""
    return URL_RE.sub("", src or "").strip()

def src_url(src):
    """Ссылка на скан: адрес из самой строки источника (напр. «Яндекс Архив»)
    или, если источник назван как «... FS <плёнка>, ... кадр <NNNNN>)», путь на Яндекс.Диске."""
    u = URL_RE.search(src or "")
    if u: return u.group(1)
    m = re.search(r"FS (\d{9})\b.*?кадр (\d{5})", src or "")
    if m and m.group(1) in SCAN_ALT: return urllib.parse.quote(SCAN_ALT[m.group(1)], safe=":/%") + m.group(1) + "_" + m.group(2) + ".jpg"
    if not m or m.group(1) not in SCAN_DIRS: return ""
    path = SCAN_BASE + SCAN_DIRS[m.group(1)] + "/" + m.group(1) + "_" + m.group(2) + ".jpg"
    return urllib.parse.quote(path, safe=":/")

def place_of(note):
    hits=[n for n,rx in PLACE_RES if re.search(rx,note or "")]
    return hits[0] if len(hits)==1 else (" / ".join(hits) if hits else "")

LIVING_AFTER = 1926      # родился позже и нет сведений о смерти -> считаем живущим
RESEARCHER = ("Денис", "Осышный")
LIVING_NAMES = {}       # ptr -> настоящее имя; только для чистки открытой выгрузки, в данные страниц не попадает
# Решение пользователя 06.12.2026 (вопрос В27): ныне живущих показываем на сайте с именами, годами и местами.
# Скрываются только люди из этого списка (их сведения не публикуются до отдельного решения).
# Полностью удалены с сайта по решению пользователя 06.12.2026 (запись убрана из tools/trees/Осышные.ged).
# Проверка в конце сборки: ни одна из строк ниже не должна попасть в site/.
REMOVED_PEOPLE_MARKERS = ["Наталья Александровна", "Наталья /Маложиленко/", "Наталья Маложиленко", "Наталья Осышная",
                          "1963-02-16", "16 FEB 1963", "Наталией", "по Наталии"]
HIDE_LIVING = {"I030"}   # Милина М. М. — не публиковать до ответа пользователя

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
        if d["living"] and d["ptr"] not in HIDE_LIVING:
            d["living"] = False; d["alive"] = True   # живущий, но показывается полностью (В27)
            if d["name"].startswith(RESEARCHER[0]) and d["last"] == RESEARCHER[1] and "оставитель древа" in d["note"]:
                d["researcher"] = True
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
            srcs=[src_text(x) for x in pp["srcs"]], srcu=[src_url(x) for x in pp["srcs"]], branch=pp["branch"] or "прочее",
        place=place_of(pp["note"]),
            parents=[x + 1 for x in parents_of.get(i, []) if x is not None],
            spouses=sorted(x + 1 for x in spouses.get(i, [])),
        ))
    hide_living(data, people)
    branches = sorted({d["branch"] for d in data})
    places = sorted({d["place"] for d in data if d["place"]})
    phdir = TREES_DIR/"photos"/ged_path.stem
    ph = {}
    # photos.json: подписи и привязка фото к людям по коду GEDCOM (I012), а не по порядковому номеру —
    # номер меняется, когда в древо добавляют людей. Фото, где есть хоть один живущий, не показываются.
    ph_meta = json.loads((phdir/"photos.json").read_text(encoding="utf-8")) if (phdir/"photos.json").is_file() else []
    by_ptr = {d["ptr"]: d for d in data}
    caps, photos = {}, []
    for e in ph_meta:
        who = [by_ptr[x] for x in e["who"] if x in by_ptr]
        if len(who) != len(e["who"]) or any(d["living"] for d in who) or not (phdir/e["file"]).is_file():
            continue
        u = "../photos/"+ged_path.stem+"/"+e["file"]
        caps[u] = e["caption"] + (f" ({e['date']})" if e.get("date") else "")
        photos.append(dict(e, url=u, people=[(d["id"], d["name"]) for d in who]))
        for d in who:
            ph.setdefault(d["id"], []).append(u)
    listed = {e["file"] for e in ph_meta}
    if phdir.is_dir():
        for f in sorted(phdir.iterdir()):
            if f.name in listed:
                continue
            m = re.match(r"^(\d+)(?:_|\.)", f.name)
            if m and f.suffix.lower() in (".jpg",".jpeg",".png",".webp",".gif"):
                ph.setdefault(int(m.group(1)), []).append("../photos/"+ged_path.stem+"/"+f.name)
    for d in data:
        if d["living"]: ph.pop(d["id"], None)
    return dict(people=data, branches=branches, places=places, ph=ph, phcap=caps, photos=photos)

trees = {}
for f in sorted(TREES_DIR.glob("*.ged")):
    trees[f.stem] = parse_ged(f)
if not trees:
    raise SystemExit("no GED files in trees/")
payload = json.dumps(trees, ensure_ascii=False)

TPL = """<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=yes">
<title>Справочник рода Осышных — Родословная сёл</title>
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
<main id="main">
<header class="ph"><h1>Справочник рода</h1>
<div class="sub">Все персоны древа: карточки с источниками, фильтры по ветвям и населённым пунктам. РС 1782–1858 — документальная основа, Родословная 2006 — даты предварительные.</div></header>
<div id="bar">
<input id="q" placeholder="Поиск: фамилия, имя, годы…">
<select id="br"><option value="">Все ветви</option></select>
<select id="pl"><option value="">Все НП</option></select>
<select id="treeSel" title="Параллельные деревья"></select>
<button class="tbtn" id="tabPan" title="Панорамное древо: фокус-персона, предки слева, потомки справа">🗺 Панорама</button><button class="tbtn" id="tabGraph" title="Графическое древо с линиями">🖼 Граф</button><button class="tbtn" id="tabTree" title="Показать древо">🌳 Древо</button><button class="tbtn" id="tabList">☰ Список</button>
<span id="stats"></span><a href="../tree/" title="Схема древа: предки и потомки выбранного человека" style="margin-left:auto;color:#fff;background:var(--acc);font-size:13px;text-decoration:none;border-radius:8px;padding:8px 14px;font-weight:600">🌳 Схема древа</a><a id="dl" title="Файл стандарта GEDCOM 7.0 для Gramps/MyHeritage" style="color:var(--acc);font-size:13px;text-decoration:none;border:1px solid var(--line);border-radius:8px;padding:8px 12px">⬇ GEDCOM (7.0)</a></div>
<div id="graph"></div>
<div id="pan"><div id="panbar"><input id="panSearch" placeholder="Поиск и прыжок…" list="panList"><datalist id="panList"></datalist><button class="tbtn" id="panFit" title="Показать всё древо">⤢ Всё древо</button><button class="tbtn" id="panHome" title="Начальная персона">🏠 Начальная</button><span class="glabel">тяни мышью/пальцем · колесо/щипок — зум · клик по карточке — центр · имя — детали</span></div><div id="panWrap"><svg id="panSvg"></svg><div id="panCards"></div></div></div>
<div id="sideMask" onclick="sideClose()"></div><div id="side"></div>
<div id="tree" style="display:none"></div>
<div id="grid"></div>
<div id="modal" onclick="if(event.target===this)modalClose()"><div id="mbox"></div></div>
</main>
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
 const link=(ids,label)=>ids.length?`<div class="rellist"><b>${label}:</b> `+ids.map(j=>`<a onclick="show(${j-1})">${esc(D.people[j-1].name)}</a>`).join("")+"</div>":"";
 $("#mbox").innerHTML=`<span class="x" onclick="modalClose()">✕</span>
 <div class="x" onclick="modalClose()" title="Закрыть">✕</div>
 <h2>${esc(p.name)}</h2>
 <div class="yr">${p.birt?("род. "+esc(p.birt)):""}${p.deat?(" · умер "+esc(p.deat)):""}</div>
 <div style="margin:8px 0">${link(p.parents,"Родители")}${link(p.spouses,"Супруг(а)")}${link(children(i),"Дети")}</div>
 ${(D.ph||{})[p.id]?`<div class="phrow">${(D.ph||{})[p.id].map(u=>`<a href="${esc(u)}" target="_blank" rel="noopener" title="${esc((D.phcap||{})[u]||"")}"><img src="${esc(u)}" alt="${esc((D.phcap||{})[u]||"фото")}" loading="lazy"></a>`).join("")}</div>`:""}
 ${p.note?`<p style="overflow-wrap:anywhere">${esc(p.note)}</p>`:""}
 <div>${p.srcs.map((s,k)=>srcTag(s,(p.srcu||[])[k])).join("")}
 <span class="tag">Ветвь: ${esc(p.branch)}</span>${p.place?`<span class="tag">📍 ${esc(p.place)}</span>`:""}</div>`;
 $("#modal").style.display="flex";}
function children(i){return D.people.filter(p=>p.parents.includes(i+1)).map(p=>p.id);} /* ID (с 1), как parents/spouses */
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
  let h=`<li><span class="tnode${p.parents.length?"":" root"}" onclick="show(${id-1})"><span class="nm">${esc(p.name)}</span><span class="yr">${yrs(p)}</span>`+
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
 const link=(ids,label)=>ids.length?`<div class="rellist"><b>${label}:</b> `+ids.map(j=>`<a onclick="sideShow(${j-1})">${esc(D.people[j-1].name)}</a>`).join("")+"</div>":"";
 $("#side").innerHTML=`<span class="x" onclick="sideClose()">✕</span>
 <h2>${esc(p.name)}</h2>
 <div class="yr">${p.birt?("род. "+esc(p.birt)):""}${p.deat?(" · умер "+esc(p.deat)):""}</div>
 ${(D.ph||{})[p.id]?`<div class="phrow">${(D.ph||{})[p.id].map(u=>`<a href="${esc(u)}" target="_blank" rel="noopener" title="${esc((D.phcap||{})[u]||"")}"><img src="${esc(u)}" alt="${esc((D.phcap||{})[u]||"фото")}" loading="lazy"></a>`).join("")}</div>`:""}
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
   <div><div class="nm"><span onclick="sideShow(${p.id-1});event.stopPropagation()">${esc(p.name)}</span></div>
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
_LEGAL_BAR = ('<div style="max-width:1180px;margin:24px auto 0;padding:12px 24px 20px;font-size:13px;color:#6f685b;'
              'border-top:1px solid #ddd2bd">' + build_pages.LEGAL + '</div>')
OUT.write_text(TPL.replace("__NAVCSS__", build_pages.NAV_CSS).replace("__NAV__", build_pages.nav("../", "people")).replace("__DATA__", payload).replace("__GEDS__", json.dumps(geds)).replace("</body>", _LEGAL_BAR + "</body>", 1), encoding="utf-8")
print(f"OK: {OUT} ({OUT.stat().st_size} bytes), trees={list(trees)}")

# ===== Страница древа: схема Topola (предки и потомки выбранного человека) =====
# Схему рисует site/assets/site-tree.js (сборка Topola, см. tools/tree_js/README.md).
import topola_data
TREE_OUT = SITE / "tree" / "index.html"
TREE_OUT.parent.mkdir(parents=True, exist_ok=True)
tname = "osyshnye-v7" if "osyshnye-v7" in trees else ("Осышные" if "Осышные" in trees else list(trees)[0])
tdata = trees[tname]
_tp = []
for d in tdata["people"]:
    first, _, rest = d["name"].partition(" ")
    if d["name"].startswith("Живущ"): first, rest = d["name"], ""
    img = (tdata["ph"].get(d["id"]) or [None])[0]
    _tp.append(dict(id=str(d["id"]), first=first, last=rest, sex="F" if d["name"].startswith("Живущая") else topola_data.guess_sex(d["givn"] or first, d["last"]),
                    b=d["birt"], d=d["deat"], dead=False, img=img,
                    parents=[str(x) for x in d["parents"]], spouses=[str(x) for x in d["spouses"]]))
tjson = topola_data.build(_tp)
_start = next((d for d in tdata["people"] if re.match(r"Денис\b", d["name"])), tdata["people"][0])
TREE_CSS = """
.tbar{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;padding:10px max(2vw,12px);background:#fffdf8;border-bottom:1px solid var(--line)}
.tbar h1{margin:0 8px 0 0;font:700 22px/1.1 Georgia,"PT Serif",serif}
.tbar input,.tbar select{font:inherit;font-size:16px;padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:#fff;min-height:40px}
.tbar input{width:min(260px,100%)}
.tbar .hint{color:var(--dim);font-size:13px;margin-left:auto}
html,body{height:100%}body{display:flex;flex-direction:column}
.tlay{flex:1;min-height:440px;display:grid;grid-template-columns:minmax(0,1fr) 330px}
#chart{height:100%;border-radius:0;border-width:0 1px 0 0}
#info{overflow:auto;padding:16px 18px;background:#fffdf8}
#info h2{margin:0 0 2px;font:700 21px/1.2 Georgia,"PT Serif",serif}
#info .yr{color:var(--dim);margin-bottom:8px}
#info img{width:110px;height:110px;object-fit:cover;border-radius:12px;border:1px solid var(--line)}
#info .rel{margin:10px 0}#info .rel b{display:block;font-size:12px;color:var(--dim);text-transform:uppercase;letter-spacing:.03em}
#info .rel a{display:inline-block;margin:2px 10px 2px 0;cursor:pointer}
#info .note{font-size:14px;color:#4a443a;overflow-wrap:anywhere}
#info .src{font-size:13px;margin:4px 0;overflow-wrap:anywhere}
@media(max-width:800px){body{display:block;height:auto}.tlay{grid-template-columns:1fr}#chart{height:68vh;min-height:380px;border-width:0 0 1px 0}.tbar .hint{display:none}}
"""
TREE_BODY = """<div class="tbar"><h1>Древо рода</h1>
<input id="q" type="search" placeholder="Найти: имя, год…" list="ql" aria-label="Найти человека"><datalist id="ql"></datalist>
<select id="mode" aria-label="Вид схемы"><option value="hourglass">Предки и потомки</option><option value="relatives">Все родственники</option></select>
<span class="hint">Тяните схему мышью или пальцем, колесо и щипок меняют масштаб. Нажмите на человека, чтобы поставить его в центр.</span></div>
<div class="tlay"><div id="chart"></div><aside id="info" aria-live="polite"></aside></div>"""
TREE_JS = r"""<script src="../assets/site-tree.js"></script><script>
(function(){
var D=__DATA__,T=__TJSON__,START="__START__";
var by={};D.people.forEach(function(p){by[p.id]=p});
var kids={};D.people.forEach(function(p){p.parents.forEach(function(x){(kids[x]=kids[x]||[]).push(p.id)})});
function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]})}
var info=document.getElementById("info");
function rel(ids,label){return ids.length?'<div class="rel"><b>'+label+'</b>'+ids.map(function(j){return '<a data-id="'+j+'">'+esc(by[j].name)+'</a>'}).join("")+'</div>':""}
function showInfo(id){var p=by[id];if(!p)return;var ph=(D.ph[p.id]||[])[0];
 info.innerHTML='<h2>'+esc(p.name)+'</h2><div class="yr">'+(p.birt?"род. "+esc(p.birt):"")+(p.deat?" · ум. "+esc(p.deat):"")+'</div>'+
  (ph?'<img src="'+esc(ph)+'" alt="">':"")+rel(p.parents,"Родители")+rel(p.spouses,"Супруги")+rel(kids[p.id]||[],"Дети")+
  (p.note?'<p class="note">'+esc(p.note)+'</p>':"")+
  ((p.srcs||[]).length?'<div class="rel"><b>Источники</b>'+p.srcs.map(function(x,k){var u=(p.srcu||[])[k];return '<div class="src">'+(u?'<a href="'+esc(u)+'" target="_blank" rel="noopener">'+esc(x)+' ↗</a>':esc(x))+'</div>'}).join("")+'</div>':"")+
  '<div class="src" style="color:var(--dim)">Ветвь: '+esc(p.branch)+(p.place?" · "+esc(p.place):"")+'</div>';}
var tree=SiteTree.mount(document.getElementById("chart"),{json:T,start:START,type:"hourglass",onPick:function(id){go(id)}});
function go(id){tree.show(String(id));showInfo(+id);try{history.replaceState(null,"","#p"+id)}catch(e){}}
info.addEventListener("click",function(e){var a=e.target.closest("a[data-id]");if(a){e.preventDefault();go(a.dataset.id)}});
document.getElementById("mode").addEventListener("change",function(e){tree.show(null,e.target.value)});
var dl=document.getElementById("ql");D.people.forEach(function(p){var o=document.createElement("option");o.value=p.name+(p.birt?" ("+p.birt+")":"");dl.appendChild(o)});
document.getElementById("q").addEventListener("change",function(e){var v=e.target.value.toLowerCase().trim();if(!v)return;
 var hit=D.people.find(function(p){return (p.name+(p.birt?" ("+p.birt+")":"")).toLowerCase()===v})||D.people.find(function(p){return (p.name+" "+p.birt).toLowerCase().indexOf(v)>=0});
 if(hit)go(hit.id)});
var m=location.hash.match(/^#p(\d+)$/);if(m&&by[+m[1]])go(m[1]);else showInfo(+START);
})();
</script>"""
_pg = build_pages.page("../", "tree", "Древо рода Осышных", TREE_BODY, "")
_pg = _pg.replace("</head>", "<style>" + TREE_CSS + "</style></head>", 1)
_pg = re.sub(r"<footer>.*?</footer>", "", _pg, flags=re.S).replace("</body>", _LEGAL_BAR + "</body>", 1)
_pg = _pg.replace("</body>", TREE_JS.replace("__DATA__", json.dumps(tdata, ensure_ascii=False).replace("</", "<\\/")).replace("__TJSON__", json.dumps(tjson, ensure_ascii=False).replace("</", "<\\/")).replace("__START__", str(_start["id"])) + "</body>", 1)
TREE_OUT.write_text(_pg, encoding="utf-8")
print(f"OK: {TREE_OUT} ({TREE_OUT.stat().st_size} bytes)")

build_pages.build(trees, SITE, TREES_DIR)

# Проверка скрытых людей: если сведения о них где-то остались, сборка падает.
_bad = []
for _f in SITE.rglob("*"):
    if _f.is_file() and _f.suffix in (".html", ".ged", ".json", ".js", ".tsv", ".txt", ".csv"):
        _tx = _f.read_text(encoding="utf-8", errors="ignore")
        for _b in re.findall(r'"([A-Za-z0-9+/=]{200,})"', _tx):   # встроенные base64-выгрузки GEDCOM
            try: _tx += base64.b64decode(_b).decode("utf-8", "ignore")
            except Exception: pass
        _bad += [f"{_f}: {m}" for m in REMOVED_PEOPLE_MARKERS if m in _tx]
if _bad:
    raise SystemExit("Сведения скрытых людей попали на сайт:\n" + "\n".join(_bad[:20]))
print("OK: проверка скрытых людей пройдена")
