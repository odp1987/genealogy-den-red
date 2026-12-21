"""build_residents.py — «Жители по документам»: все люди каждого населённого пункта из всех проиндексированных документов.

Правило исследования (06.12.2026): по каждому НП на сайте выводятся все персоны из документов (РС, МК, переписи,
списки), строка на человека, со ссылкой на документ и кадр; каждый НП из документов получает свою страницу,
есть там родственники или нет.

Источники строк — те же индексы, что и у /places/<село>/index/<код>/ (build_indexes.registry(): Краснополье,
Краснянка и всё из tools/data/indexes/manifest.json), плюс список Краснопольской сотни 1762 года.
Если у документа есть колонка места (place_col), строка попадает в НП по places.json; иначе — в НП документа.
Из метрических книг берутся главные лица записи: родившийся (родители — в «сведениях»), жених и невеста, умерший.

Страницы: /places/<НП>/people/ (таблица + данные в data.js) и, для НП без своей страницы (page: auto в places.json),
сама /places/<НП>/. Новые TSV подхватываются при пересборке: tools/sync_indexes.py, затем render_genealogy.py."""
import html, json, re
import essays
from urllib.parse import quote
from pathlib import Path
import build_indexes as BI
import build_documents

E = html.escape
HERE = Path(__file__).resolve().parent
PLACE_INFO = {p["key"]: p for p in BI.PLACE_LIST}
SOT_SCAN = "https://disk.yandex.ru/d/eqdD-JMGducwhQ/110303759_"


def num(n):
    return f"{n:,}".replace(",", " ")
def _nd(docs):
    """Число разных документов: части одного индекса (рождения, браки…) — один документ."""
    return len({d["u"].split("?")[0].split("#")[0] for d in docs})
def plural(n, one, few, many):
    n = abs(int(n)) % 100
    if 11 <= n <= 14: return many
    return one if n % 10 == 1 else few if 2 <= n % 10 <= 4 else many


def col(H, *names, starts=None, skip=()):
    for n in names:
        if n in H:
            return H[n]
    if starts:
        for h, i in H.items():
            if h.startswith(starts) and not any(s in h for s in skip):
                return i
    return None


def age_col(H, year):
    for h, i in H.items():
        if h.startswith("возраст") and str(year) in h:
            return i
    for n in ("возраст_ныне", "возраст", "возраст (лет)", "лета"):
        if n in H:
            return H[n]
    for h, i in H.items():
        if h.startswith("возраст") and not any(s in h for s in ("прошл", "по_ревизии", "1782", "1795", "1811", "1816", "1834")):
            return i
    return None


def g(r, i):
    return r[i].strip() if i is not None and i < len(r) else ""


def people_of(head, body, ix, part_name):
    """Строки TSV -> список (НП, [имя, пол, возраст, дата, роль, семья, сведения], ключ строки для скана)."""
    H = {h: i for i, h in enumerate(head)}
    y = ix["y"]
    pc = BI.place_col(head, ix)
    out = []

    def add(r, name, sex="", age="", date="", role="", fam="", det=""):
        if not name.strip():
            return
        pl = BI.place_of(g(r, pc), ix["place"], ix.get("place_skip", ())) if pc is not None else ix["place"]
        out.append((pl, [name.strip(), sex, age, date, role, fam, det], r))

    sur, giv, pat = col(H, "фамилия"), col(H, "имя"), col(H, "отчество")
    sex = col(H, "пол")
    fam = col(H, starts="семья_") if any(h.startswith("семья_") for h in H) else col(H, "№_семьи", "семья_1864", "двор", "двор_в_ведомости")
    role = col(H, "родство", "родство_дословно", "роль", "категория")
    for r in body:
        if "жених" in H:                                   # МК, браки
            d = g(r, col(H, "дата"))
            pr = g(r, col(H, "поручители"))
            add(r, g(r, H["жених"]), "м", g(r, col(H, "лета_жениха", "лет_жениху")), d, "жених",
                det=("невеста: " + g(r, H["невеста"]) if "невеста" in H else ""))
            add(r, g(r, H["невеста"]), "ж", g(r, col(H, "лета_невесты", "лет_невесте")), d, "невеста",
                det=("жених: " + g(r, H["жених"])))
            continue
        if "умерший" in H:                                 # МК, смерти
            add(r, g(r, H["умерший"]), g(r, sex), g(r, col(H, "лета")), g(r, col(H, "дата_смерти")), "умер(ла)",
                det=("причина: " + g(r, H["причина"])) if "причина" in H and g(r, H["причина"]) else "")
            continue
        if "родители" in H:                                # МК, рождения
            sx = g(r, sex)
            add(r, g(r, giv), sx, "", g(r, col(H, "дата_рождения", "дата_рожд")), "родилась" if sx == "ж" else "родился",
                det="родители: " + g(r, H["родители"]))
            continue
        if "тип" in H and "родители_или_супруг" in H:      # МК одной таблицей: рождение / брак / смерть
            t = g(r, H["тип"]); sx = g(r, sex)
            rl = {"рождение": "родилась" if sx == "ж" else "родился", "смерть": "умер(ла)"}.get(t, "жених" if sx == "м" else "невеста" if t == "брак" else t)
            ps = g(r, H["родители_или_супруг"])
            det = (("родители: " if t == "рождение" else "супруг(а): " if t == "брак" else "родные: ") + ps) if ps else ""
            add(r, " ".join(x for x in (g(r, sur), g(r, giv), g(r, pat)) if x), sx, g(r, col(H, "возраст")), g(r, col(H, "дата")), rl, g(r, col(H, "семья_РС")), det)
            continue
        hh = col(H, "глава двора", "глава семьи")
        if hh is not None:                                 # перепись по дворам
            add(r, g(r, hh), "м", g(r, age_col(H, y)), "", "глава двора", g(r, col(H, "№")),
                det=g(r, col(H, "члены двора", "семья")))
            continue
        if sur is not None:                                # РС, списки, присяга: человек на строку
            nm = " ".join(x for x in (g(r, sur), g(r, giv), g(r, pat)) if x)
        else:
            nm = g(r, giv)
        rl = g(r, role)
        for extra in ("чин", "разряд"):
            if extra in H and g(r, H[extra]) and g(r, H[extra]) not in rl:
                rl = (rl + ", " if rl else "") + g(r, H[extra])
        det = g(r, col(H, "выбыл_когда_и_куда"))
        for extra, lab in (("фамилия_по_реестру_неговевших", "фамилия по реестру: "), ("сколько_лет_не_был", "не был у исповеди лет: "),
                           ("статус_1864", ""), ("откуда_переселены", "откуда: "),
                           ("год_рождения", "г. р. "), ("часть", ""), ("событие", ""), ("дата", ""),   # ПМВ (gwar.mil.ru)
                           ("занятие", ""), ("приговор", ""), ("судьба", ""),                         # репрессированные (roots.in.ua)
                           ("год_побега", "бежал в "), ("куда_бежал", ""), ("убыль", "")):
            if extra in H and g(r, H[extra]):
                det = (det + "; " if det else "") + lab + g(r, H[extra])
        add(r, nm, g(r, sex), g(r, age_col(H, y)), "", rl, g(r, fam), det)
    return out


def scan_of(ix, H, r):
    """[ссылка Яндекс.Диска, номер изображения FamilySearch, файл копии] — как на странице индекса."""
    if ix["mode"] == "kp":
        ya, fs = BI.kp_scan(r, H, ix["film"])
        return [ya, fs.rsplit("?i=", 1)[-1] if fs else "", ""]
    if ix["mode"] == "gen":
        return BI.gen_scan(r, H, ix["film"], ix.get("ya_root", ""))
    return ["", "", BI.kr_file(r, H)]


CSS = """
.rt td{font-size:14px;vertical-align:top}.rt td.n{min-width:200px}.rt td.d{min-width:220px;color:var(--dim)}
.rt td.s{white-space:nowrap}.rt th{white-space:nowrap;cursor:pointer}
.rdocs{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}
"""

SCRIPT = """<script src="data.js"></script><script>
const D=window.RESIDENTS,$=s=>document.querySelector(s);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const norm=s=>s.toLowerCase().replace(/ё/g,"е");let lim=200,sk=-1,dir=1;
D.docs.forEach((d,i)=>{const o=document.createElement("option");o.value=i;o.textContent=d.l+" ("+d.n+")";$("#doc").appendChild(o)});
function scan(x){const d=D.docs[x[7]],ya=x[8]?d.ya+x[8]:"",fs=x[9]!==""&&d.fs?d.fs+x[9]:"";
 const a=(ya?`<a href="${esc(ya)}" target="_blank" rel="noopener">${/gwar\\.mil\\.ru|roots\\.in\\.ua/.test(ya)?"карточка":"скан"} ↗</a>`:"")+(fs?(ya?" · ":"")+`<a href="${esc(fs)}" target="_blank" rel="noopener">FS ↗</a>`:"");
 return a||(x[10]?`<span style="color:var(--dim)">файл ${esc(x[10])}</span>`:"");}
function draw(){const q=norm($("#q").value.trim()),dc=$("#doc").value,ws=q?q.split(/\\s+/):[];
 let r=D.rows.filter(x=>(dc===""||x[7]===+dc)&&(!ws.length||ws.every(w=>norm(x[0]+" "+x[4]+" "+x[5]+" "+x[6]).includes(w))));
 if(sk>=0)r=r.slice().sort((a,b)=>dir*String(a[sk]).localeCompare(String(b[sk]),"ru",{numeric:true}));
 $("#cnt").textContent="Записей: "+r.length+(r.length!==D.rows.length?" из "+D.rows.length:"");
 $("#rt tbody").innerHTML=r.slice(0,lim).map(x=>{const d=D.docs[x[7]];return `<tr><td class="n"><b>${esc(x[0])}</b></td><td>${esc(x[1])}</td><td>${esc(x[2])}</td><td>${esc(x[3])}</td><td>${esc(x[4])}</td><td>${esc(x[5])}</td><td class="d">${esc(x[6])}</td>`+
  `<td class="s"><a href="${esc(d.u)}?q=${encodeURIComponent(x[0].split(/\\s+/).slice(0,2).join(" "))}" title="${esc(d.t)}">${esc(d.l)}</a></td><td class="s">${scan(x)}</td></tr>`}).join("");
 $("#more").innerHTML=r.length>lim?`<a class="btn l" href="#" id="mb">Показать ещё (${r.length-lim})</a>`:"";
 const mb=$("#mb");if(mb)mb.onclick=e=>{e.preventDefault();lim+=500;draw()};}
document.querySelectorAll("#rt th[data-k]").forEach(th=>th.onclick=()=>{const k=+th.dataset.k;if(k===sk)dir=-dir;else{sk=k;dir=1}draw()});
["q","doc"].forEach(i=>$("#"+i).addEventListener("input",()=>{lim=200;draw()}));
const u=new URLSearchParams(location.search);if(u.get("q"))$("#q").value=u.get("q");draw();
</script>"""


SCAN_1850 = "https://disk.yandex.ru/d/gnkr9j3OLwPW_A/" + quote("Ахтырка и Сумская Волость/Краснополье/Краснополье_РС/103500928 - 9 РС Краснополье/")
BASE_GED = HERE / "data" / "krasnopolye_base.ged"


def okruga_1850():
    """Жители сёл округи из базы (GEDCOM build_gedcom_v2): РС 1850, место не Краснополье и не его хутора."""
    out = {}
    if not BASE_GED.exists():
        return out
    cur = None
    def flush():
        if not cur or not cur.get("plac"):
            return
        pl = BI.place_of(cur["plac"], None)
        if pl in (None, "krasnopolye"):
            return
        page = cur.get("page", "")
        m = re.search(r"сем\.\s*([^,]+)", page); fam = m.group(1).strip() if m else ""
        m = re.search(r"(\d{9})_(\d{5})\.jpg", page)
        ya = f"{m.group(1)}_{m.group(2)}.jpg" if m else ""
        fs = str(int(m.group(2)) - 1) if m else ""
        txt = cur.get("text", "").split(" | ")
        role = txt[1] if len(txt) > 1 else ""
        det = txt[2] if len(txt) > 2 else ""
        age = str(1850 - cur["by"]) if cur.get("by") else ""
        nm = cur.get("name", "")
        out.setdefault(pl, []).append([nm, cur.get("sex", ""), age, "", role, fam, det, ya, fs, ""])
    lvl1 = ""
    for line in BASE_GED.read_text(encoding="utf-8").split("\n"):
        if line.startswith("0 "):
            flush(); cur = {} if line.endswith(" INDI") else None; lvl1 = ""
            continue
        if cur is None:
            continue
        if line.startswith("1 "):
            lvl1 = line[2:6]
            if line.startswith("1 NAME ") and "name" not in cur:
                gv, _, rest = line[7:].partition("/")
                sn = rest.split("/")[0]
                cur["name"] = " ".join(x for x in (sn.strip(), gv.strip()) if x)
            elif line.startswith("1 SEX "):
                cur["sex"] = {"M": "м", "F": "ж"}.get(line[6:].strip(), "")
            elif lvl1 == "CENS":
                cur["_c"] = {}
            continue
        if lvl1 == "BIRT" and line.startswith("2 DATE") and "by" not in cur:
            m = re.search(r"\d{4}", line); cur["by"] = int(m.group()) if m else None
        if lvl1 == "CENS":
            c = cur.get("_c", {})
            if line.startswith("2 TYPE"): c["type"] = line[7:]
            elif line.startswith("2 DATE"): c["date"] = line[7:]
            elif line.startswith("2 PLAC"): c["plac"] = line[7:]
            elif line.startswith("3 PAGE"): c["page"] = line[7:]
            elif line.startswith("4 TEXT"): c["text"] = line[7:]
            if c.get("type") == "Ревизская сказка" and c.get("date") == "1850" and c.get("plac") and c.get("text") and "plac" not in cur:
                cur.update(plac=c["plac"], page=c.get("page", ""), text=c["text"])
    flush()
    return out


def collect(root_D):
    """НП -> {"docs": [...], "rows": [...]}."""
    res = {}
    def bucket(pl):
        return res.setdefault(pl, {"docs": [], "rows": [], "dmap": {}})
    for ix in BI.registry():
        for code, name in ix["parts"]:
            path = BI.DIR / ix["place"] / f"{code}.tsv"
            head, body = BI.read_tsv(path)
            H = {h: i for i, h in enumerate(head)}
            for pl, cells, r in people_of(head, body, ix, name):
                b = bucket(pl)
                key = (ix["place"], ix["slug"], code)
                if key not in b["dmap"]:
                    lab = f'{ix["k"]} {ix["y"]}' + (f" · {name}" if name and len(ix["parts"]) > 1 else "")
                    b["dmap"][key] = len(b["docs"])
                    b["docs"].append({"l": lab, "t": f'{BI.KIND.get(ix["k"], ix["k"])} {ix["y"]}: {ix["t"]}. {ix["c"]}',
                                      "u": f'../../../{BI.url(ix)}',
                                      "ya": "", "fs": f"https://www.familysearch.org/search/film/{ix['film']}?i=" if ix["film"] else "",
                                      "n": 0, "_ya": []})
                di = b["dmap"][key]
                ya, fs, f = scan_of(ix, H, r)
                b["docs"][di]["n"] += 1
                b["rows"].append(cells + [di, ya, fs, f])
    # Округа Краснополья по РС 1850 (база жителей: Самотоевка, Чернетчина, Злодеевка) — их нет в индексе rs1850
    for pl, rows in okruga_1850().items():
        b = bucket(pl)
        di = len(b["docs"])
        b["docs"].append({"l": "РС 1850", "t": "9-я ревизия, сказка слободы Краснополье с округой. Плёнка FamilySearch 103500928",
                          "u": "../../krasnopolye/", "ya": SCAN_1850, "fs": "https://www.familysearch.org/search/film/103500928?i=", "n": len(rows)})
        for r in rows:
            b["rows"].append(r[:7] + [di] + r[7:])
    # Краснопольская сотня 1762 (данные страницы /places/krasnopolye/sotnya-1762/)
    SOT = root_D.get("sotnya1762", [])
    if SOT:
        b = bucket("krasnopolye")
        di = len(b["docs"])
        b["docs"].append({"l": "Присяга 1762", "t": "Именной список Краснопольской сотни, 1762 год. ЦДИАК Украины, ф. 51, оп. 1, д. 2302, лл. 121–134 об.",
                          "u": "../sotnya-1762/", "ya": SOT_SCAN, "fs": "", "n": len(SOT)})
        for x in SOT:
            b["rows"].append([f"{x[4]} {x[3]}" + (" (?)" if x[5] else ""), "м", "", "", x[6], "", f"л. {x[1]}; «{x[8]}»", di, f"{x[7]}.jpg" if x[7] else "", "", ""])
    # общий префикс ссылок Яндекс.Диска по документу — меньше вес данных
    for pl, b in res.items():
        for di, d in enumerate(b["docs"]):
            if d.get("ya"):
                continue
            ys = [r[8] for r in b["rows"] if r[7] == di and r[8]]
            if ys:
                pre = ys[0].rsplit("/", 1)[0] + "/"
                if all(u.startswith(pre) for u in ys):
                    d["ya"] = pre
                    for r in b["rows"]:
                        if r[7] == di and r[8]:
                            r[8] = r[8][len(pre):]
                else:
                    d["ya"] = ""
        for d in b["docs"]:
            d.pop("_ya", None)
        b.pop("dmap")
    return res


def place_url(key):
    return f"places/{key}/"


def build(write, page, root_D):
    res = collect(root_D)
    summary = {}
    for key, b in res.items():
        info = PLACE_INFO.get(key, {"name": key, "reg": ""})
        n = len(b["rows"])
        summary[key] = n
        doc_pills = "".join(f'<a class="pill" href="{E(d["u"])}" title="{E(d["t"])}">{E(d["l"])} · {num(d["n"])}</a>' for d in b["docs"])
        body = f"""<style>{CSS}</style>
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../../../">Главная</a> / <a href="../../">Населённые пункты</a> / <a href="../">{E(info["name"])}</a> / Жители по документам</div>
<h1>{E(info["name"])}: жители по документам</h1><p>Все люди, записанные в разобранных документах села: {num(n)} {plural(n, "запись", "записи", "записей")} из {_nd(b["docs"])} {plural(_nd(b["docs"]), "документа", "документов", "документов")}, по строке на человека, со ссылкой на документ и кадр.</p></div></div>
<section><div class="wrap">
<div class="note"><b>Как читать.</b> Один и тот же человек встречается здесь столько раз, сколько документов его записали: в каждой ревизии, в метрической записи о браке и о смерти. Мы не объединяем такие строки, пока тождество не доказано. Из метрических книг взяты главные лица записи (родившийся, жених и невеста, умерший); родители и восприемники видны в колонке «Сведения» и в полном индексе документа. Ссылка в колонке «Документ» открывает полный индекс с поиском по этому имени. Знак «(?)» стоит у неуверенно прочитанных слов.</div>
<div class="rdocs">{doc_pills}</div>
<div class="tools" style="margin-top:10px"><input id="q" type="search" placeholder="Фамилия, имя, роль, номер семьи"><select id="doc"><option value="">Все документы</option></select><span class="cnt" id="cnt"></span></div>
<div class="tw"><table class="t rt" id="rt"><thead><tr><th data-k="0">Имя (как в документе)</th><th data-k="1">Пол</th><th data-k="2">Возраст</th><th data-k="3">Дата</th><th data-k="4">Роль, родство</th><th data-k="5">Семья, двор</th><th>Сведения</th><th data-k="7">Документ</th><th>Скан</th></tr></thead><tbody></tbody></table></div>
<noscript><p>Таблица показывается с помощью JavaScript. Полные индексы каждого документа можно скачать в формате TSV на их страницах.</p></noscript>
<p id="more" style="text-align:center;margin-top:16px"></p></div></section>"""
        data = {"docs": b["docs"], "rows": b["rows"]}
        write(f"places/{key}/people/data.js", "window.RESIDENTS=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n")
        write(f"places/{key}/people/index.html", page("../../../", "places", f"{info['name']} — жители по документам", body, SCRIPT))

    # страницы НП без собственной страницы в build_pages.py
    for p in BI.PLACE_LIST:
        if p.get("page") != "auto" or p["key"] not in res:
            continue
        key = p["key"]
        ixs = [ix for ix in BI.registry() if ix["place"] == key]
        n = summary[key]
        docs = res[key]["docs"]
        drows = "".join(f'<tr><td>{E(d["l"])}</td><td>{E(d["t"])}</td><td class="num">{num(d["n"])}</td><td><a href="{E(d["u"][3:])}">{"индекс" if "/index/" in d["u"] else "дворы"} ↗</a></td></tr>' for d in docs)
        body = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../../">Главная</a> / <a href="../">Населённые пункты</a> / {E(p["name"])}</div>
<div class="kicker">{E(p["reg"])}</div><h1>{E(p["name"])}</h1><p>{E(p.get("intro", ""))}</p></div></div>
{essays.section(key, "../../")}
<section class="alt"><div class="wrap"><h2>Жители по документам</h2><p class="sec-sub">{num(n)} {plural(n, "запись", "записи", "записей")} из {_nd(docs)} {plural(_nd(docs), "документа", "документов", "документов")}, строка на человека, со ссылкой на кадр.</p>
<div class="btns"><a class="btn p" href="people/">Открыть список жителей</a></div>
<div class="tw" style="margin-top:18px"><table class="t"><thead><tr><th>Документ</th><th>Описание и шифр</th><th class="num">Записей о жителях</th><th>Полный индекс</th></tr></thead><tbody>{drows}</tbody></table></div>
<div class="note" style="margin-top:18px">Исследование охватывает всех жителей каждого населённого пункта, который встречается в разобранных документах, есть ли там родственники рода или нет. Однофамильцы не обязательно родственники: тождество устанавливается только по документам. Новые документы добавляются по мере разбора.</div>
</div></section>
{build_documents.teaser(key, "../../") if any(x["key"] == key for x in build_documents.load()["places"]) else ""}"""
        write(f"places/{key}/index.html", page("../../", "places", f"{p['name']} — Родословная сёл", body))
    return summary


def block(key, root, summary):
    """Блок «Жители по документам» для собственной страницы НП (build_pages.py)."""
    n = summary.get(key)
    if not n:
        return ""
    return (f'<section><div class="wrap"><h2>Жители по документам</h2><p class="sec-sub">Все люди села из всех разобранных документов: '
            f'{num(n)} {plural(n, "запись", "записи", "записей")}, по строке на человека, со ссылкой на документ и кадр.</p>'
            f'<div class="btns"><a class="btn p" href="{root}places/{key}/people/">Открыть список жителей</a>'
            f'<a class="btn l" href="{root}places/indexes/">Индексы документов</a></div></div></section>')
