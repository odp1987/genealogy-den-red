"""build_indexes.py — поимённые индексы ревизских сказок (РС), метрических книг (МК) и исповедных ведомостей на сайте.

Правило исследования (06.12.2026): каждый проиндексированный документ РС и МК публикуется таблицей
«строка = человек (запись)» со ссылкой на электронную версию (кадр FamilySearch, скан, сайт архива).

Данные: tools/data/indexes/<село>/<код>.tsv — копии индексов из закрытого репозитория genealogy-research
(research/revizii/<год>/, research/krasnyanka/<год>/). Обновлять копированием оттуда и пересборкой сайта.
НЕ публикуются (только закрытый репозиторий): МК 1916, МК 1918 и книга ЗАГС Краснянской волости 1916–1918.

Страницы: /places/<село>/index/<код>/ (таблица с поиском, ссылками на кадры и выгрузкой TSV) и
/places/indexes/ (список всех индексов). Ссылки на них ставит перечень документов (build_documents.py)."""
import collections, csv, json, html, re
from pathlib import Path
from urllib.parse import quote

E = html.escape
DIR = Path(__file__).resolve().parent / "data" / "indexes"

YA_KP = "https://disk.yandex.ru/d/gnkr9j3OLwPW_A/"
FS_FILM = "https://www.familysearch.org/search/film/{film}?i={i}"   # i — номер изображения с нуля

# Колонки, которые не выводятся в таблицу: общие для документа (даны в шапке) или служебные.
DROP = {"ревизия", "плёнка", "документ", "скан", "индексатор", "расшифровал", "ссылка_на_скан", "ссылка", "ссылка_на_скан_имена",
        "ссылка_на_скан_замечания", "шифр", "дело"}
LINK_COLS = ("ссылка_на_скан", "ссылка_на_скан_имена", "ссылка")
FRAME_COLS = ("кадр", "кадр_имена", "кадр_жених")
PART = {"r": "Рождения", "b": "Браки", "u": "Смерти"}

KP_RS = [
    ("rs1782", 1782, "4-я ревизия, сказка слободы Краснополье", "FS 005681995, кадры 228–292 («Опись города Мирополья и округи»)", "005681995"),
    ("rs1795", 1795, "5-я ревизия", "FS 103551275, кадры 1–136", "103551275"),
    ("rs1811", 1811, "6-я ревизия, сказка № 118 и помещичьи сказки № 119–126 (только мужской пол)", "FS 103552821, кадры 295–365", "103552821"),
    ("rs1816", 1816, "7-я ревизия, сказка № 21", "FS 103762444, кадры 95–392", "103762444"),
    ("rs1835", 1835, "8-я ревизия, сказка от 14.04.1835 (плёнка неполная)", "FS 005681981, кадры 11–426", "005681981"),
    ("rs1850", 1850, "9-я ревизия, слобода, хутора и отставные нижние чины", "FS 103500928", "103500928"),
    ("rs1858", 1858, "10-я ревизия, слобода и хутора", "ГАХО, ф. 31, оп. 141, д. 412; FS 102225740, кадры 11–269", "102225740"),
]

# Краснянка: сканы — архивные копии ГАСО у исследователя; открытая электронная версия указана, где известна.
GASO_1250 = ("Дело на сайте ГАСО", "https://archivesaratov.ru/unit/i10000004176")
KR = [
    ("rs1858", "РС", 1858, "10-я ревизия, деревня Краснянская (сл. Красная)", "плёнка FamilySearch, л. 367 и далее; номер плёнки и шифр дела на кадрах не указаны", [("rs1858", "")], []),
    ("isp1859", "ИВ", 1859, "Исповедная ведомость Троицкой церкви сл. Красной", "ГАСО, ф. 637, оп. 1, д. 1250, с. 226–258", [("isp1859", "Ведомость"), ("isp1859_reestr", "Реестр неговевших")], [GASO_1250]),
]
for y, t, c in [
    (1841, "МК молитвенного дома сл. Красной", "ГАСО, дело не указано на скане"),
    (1844, "МК сл. Красной", "ГАСО, дело не указано на скане, с л. 85"),
    (1853, "МК сл. Красной", "ГАСО, дело не указано на скане, лл. 153–182"),
    (1858, "МК причта села Краснинькаго", "ГАСО, дело не указано на скане, лл. 1643–1687"),
    (1860, "МК Троицкой церкви сл. Красной", "ГАСО, ф. 637, оп. 1, д. 1251, л. 398 и далее"),
    (1863, "МК сл. Красной", "ГАСО, ф. 637, оп. 1, д. 1265, л. 1188 и далее"),
    (1864, "МК сл. Красной", "ГАСО, ф. 637, оп. 1, д. 1268, л. 1356 и далее"),
    (1868, "МК причта Красной слободы", "ГАСО, дело не указано на скане, лл. 1230–1272"),
    (1905, "МК Троицкой церкви сл. Красной с хуторами", "ГАСО, ф. 637, оп. 15, д. 40"),
    (1906, "МК Троицкой церкви сл. Красной с хуторами", "ГАСО, ф. 637, оп. 15, д. 40"),
]:
    KR.append((f"mk{y}", "МК", y, t, c, [(f"mk{y}_{p}", PART[p]) for p in "rbu"], []))

KR_OPEN = {"mk1905", "mk1906"}   # у этих книг в TSV стоят ссылки на открытую папку Яндекс.Диска

PLACE_LIST = json.loads((DIR / "places.json").read_text(encoding="utf-8"))["places"]
PLACES = {p["key"]: p["name"] for p in PLACE_LIST}
MANIFEST = json.loads((DIR / "manifest.json").read_text(encoding="utf-8"))
KIND = {"РС": "Ревизская сказка", "МК": "Метрическая книга", "ИВ": "Исповедная ведомость", "Список": "Поимённый список", "Перепись": "Перепись", "Инвентарь": "Инвентарь имения",
        "Сказки": "Сказки о вольных черкасах", "Беглые": "Ведомости о беглых", "ПМВ": "Картотека потерь Первой мировой войны", "Репрессии": "Список репрессированных"}
YA = "https://disk.yandex.ru/d/"


PLACE_COLS = ("НП", "нп", "селение", "место", "населённый_пункт", "место_и_сословие")



def dup_tail(t):
    """Отличительная часть названия, когда у села два индекса одного вида и года."""
    church = re.search(r"([А-ЯЁ][\w-]*(?:ая|ой) церк\w*)", t)
    if church:
        return church.group(1)
    m = re.search(r"\(| — ", t)
    tail = t[m.start():] if m else t.rsplit(", ", 1)[-1]
    return re.sub(r"\s+", " ", tail.replace(" — ", "; ").replace("(", "").replace(")", "")).strip(" ;,")

def place_col(head, ix):
    """Колонка места строки: заданная в manifest (place_col) или первая из PLACE_COLS; только для документов с place_col."""
    if not ix.get("place_col"):
        return None
    for c in (ix["place_col"],) + PLACE_COLS:
        if c in head:
            return head.index(c)
    return None


def place_of(text, default, skip=()):
    """Ключ НП по строке места из документа (places.json, match); иначе — НП документа.
    skip (manifest place_skip) — НП, которые для этого документа не подходят (одноимённые сёла других губерний)."""
    for p in PLACE_LIST:
        if p["key"] in skip:
            continue
        if any(re.search(m, text or "") for m in p.get("match", [])):
            return p["key"]
    return default


def gen_scan(row, H, film, ya_root=""):
    """Общий случай: [ссылка Яндекс.Диска (или другая открытая ссылка на кадр), номер изображения FamilySearch (с нуля), имя файла копии].
    ya_root (manifest) — открытая папка Яндекс.Диска, от которой отсчитан относительный путь в колонке «скан»."""
    url = next((row[H[c]] for c in LINK_COLS if c in H and row[H[c]]), "")
    if not url and ya_root and "скан" in H and row[H["скан"]] and not row[H["скан"]].startswith("http"):
        url = ya_root + row[H["скан"]]
    fr = next((row[H[c]] for c in FRAME_COLS if c in H and row[H[c]]), "")
    ya = YA + quote(url[len(YA):], safe="/%") if url.startswith(YA) else ""
    if not ya and url.startswith("https://") and "familysearch.org/ark:" not in url:
        ya = url                                   # открытая копия вне Яндекс.Диска (Commons и т. п.)
    m = re.match(r"\d+$", fr.strip())
    fs = str(int(fr) - 1) if (film and m) else ""
    f = ""
    if not ya:
        f = re.sub(r"\s+\([^/]*\)$", "", url).rsplit("/", 1)[-1] if url else ""
        if not f and "файл" in H:
            f = row[H["файл"]]
    return [ya, fs, f]


def num(n):
    return f"{n:,}".replace(",", "\u00a0")


def read_tsv(p):
    with open(p, encoding="utf-8", newline="") as f:
        rows = [[c.replace("\r", "").strip() for c in r] for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)]
    rows = [r for r in rows if any(r)]
    head, body = rows[0], rows[1:]
    n = len(head)
    return head, [(r + [""] * n)[:n] for r in body]


def kp_scan(row, H, film):
    """Ссылки на кадр РС Краснополья: Яндекс.Диск исследователя и плёнка FamilySearch."""
    url = row[H["ссылка_на_скан"]] if "ссылка_на_скан" in H else ""
    fr = row[H["кадр"]] if "кадр" in H else ""
    out = []
    if url.startswith(YA_KP):
        out.append(YA_KP + quote(url[len(YA_KP):], safe="/"))
    else:
        out.append("")
    m = re.match(r"\d+", fr)
    out.append(FS_FILM.format(film=film, i=int(m.group()) - 1) if m else "")
    return out


def kr_file(row, H):
    """Краснянка: имя файла скана в архиве исследователя (без пути на его компьютере)."""
    u = row[H["ссылка_на_скан"]] if "ссылка_на_скан" in H else ""
    u = re.sub(r"\s+\([^/]*\)$", "", u)   # приписка вида « (с. 241)»
    return u.rsplit("/", 1)[-1] if u else ""


def compact(rows, n):
    """Для страницы: общий префикс папки Яндекс.Диска выносится из строк (страница легче в разы)."""
    pre = ""
    ya = [r[n] for r in rows if r[n]]
    if ya:
        pre = ya[0].rsplit("/", 1)[0] + "/"
        if not all(u.startswith(pre) for u in ya):
            return rows, ""
    return [r[:n] + [r[n][len(pre):] if pre else r[n], (r[n + 1].rsplit("?i=", 1)[-1] if r[n + 1] else "")] for r in rows], pre


def compact_gen(rows, n):
    """Общий случай: общий префикс ссылок Яндекс.Диска выносится из строк."""
    ya = [r[n] for r in rows if r[n]]
    if not ya:
        return rows, ""
    pre = ya[0].rsplit("/", 1)[0] + "/"
    if not all(u.startswith(pre) for u in ya):
        return rows, ""
    return [r[:n] + [r[n][len(pre):] if r[n] else ""] + r[n + 1:] for r in rows], pre


def part_data(path, mode, film=None, ya_root=""):
    head, body = read_tsv(path)
    H = {h: i for i, h in enumerate(head)}
    keep = [i for i, h in enumerate(head) if h not in DROP]
    cols = [head[i].replace("_", " ") for i in keep]
    doc = next((r[H["документ"]] for r in body if "документ" in H and r[H["документ"]]), "")
    rows = []
    for r in body:
        cells = [r[i] for i in keep]
        if mode == "kp":
            cells += kp_scan(r, H, film)
        elif mode == "gen":
            cells += gen_scan(r, H, film, ya_root)
        else:
            cells += [kr_file(r, H)]
        rows.append(cells)
    if mode == "gen":
        fsu = f"https://www.familysearch.org/search/film/{film}?i=" if film else ""
        tsv_rows = [x[:-3] + [x[-3], (fsu + x[-2]) if x[-2] else "", x[-1]] for x in rows]
        extra = ["скан (Яндекс.Диск)", "кадр FamilySearch", "файл копии"]
    else:
        tsv_rows, extra = rows, (["скан (Яндекс.Диск)", "кадр FamilySearch"] if mode == "kp" else ["файл скана"])
    clean_tsv = "\t".join(cols + extra) + "\n" + "\n".join("\t".join(c.replace("\t", " ") for c in x) for x in tsv_rows) + "\n"
    return {"cols": cols, "rows": rows, "doc": doc}, clean_tsv


def registry():
    """Все публикуемые индексы: список словарей (для страниц, перечня документов и страниц сёл)."""
    out = []
    for slug, y, t, c, film in KP_RS:
        out.append(dict(place="krasnopolye", slug=slug, k="РС", y=y, t=t, c=c, mode="kp", film=film,
                        parts=[(slug, "")], links=[("Плёнка на FamilySearch", f"https://www.familysearch.org/search/film/{film}")]))
    for slug, k, y, t, c, parts, links in KR:
        out.append(dict(place="krasnyanka", slug=slug, k=k, y=y, t=t, c=c, mode="gen" if slug in KR_OPEN else "kr", film=None, parts=parts, links=links))
    for d in MANIFEST["docs"]:
        if not all((DIR / d["place"] / f"{p['code']}.tsv").exists() for p in d["parts"]):
            continue
        film = d.get("film") or None
        out.append(dict(place=d["place"], slug=d["slug"], k=d["k"], y=d["y"], t=d["t"], c=d["c"], mode="gen", film=film,
                        place_col=d.get("place_col"), place_skip=d.get("place_skip", ()), ya_root=d.get("ya_root", ""), parts=[(p["code"], p["name"]) for p in d["parts"]],
                        links=([("Плёнка на FamilySearch", f"https://www.familysearch.org/search/film/{film}")] if film else [])
                        + [tuple(x) for x in d.get("links", [])], note=d.get("note"), ev=d.get("ev")))
    return out


def url(ix):
    """Путь страницы индекса от корня сайта."""
    return f"places/{ix['place']}/index/{ix['slug']}/"


CSS = """
.ixt td{font-size:14px;vertical-align:top}
.ixt td.w{min-width:220px}
.ixt td.s{white-space:nowrap}
.ixt th{white-space:nowrap}
.ixtabs{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0 6px}
.ixtabs a{padding:6px 14px;border-radius:99px;border:1px solid var(--line);text-decoration:none;color:inherit;font-size:14.5px}
.ixtabs a.on{background:var(--acc);border-color:var(--acc);color:#fff}
.ixlist td{font-size:15px}
"""

SCRIPT = """<script>
const P=__P__,MODE="__M__";const $=s=>document.querySelector(s);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const norm=s=>s.toLowerCase().replace(/ё/g,"е");let lim=200,cur=0;
const W=new Set(["чтение дословно","примечание","варианты","родители","восприемники","поручители","жених","невеста","умерший","та же семья в РС1811","та же семья в РС1816","та же семья в РС1858","та же семья в других ревизиях","выбыл когда и куда","дословно","родители или супруг","восприемники поручители"]);
function tabs(){const t=$("#tabs");if(P.length<2){t.style.display="none";return;}
 t.innerHTML=P.map((p,i)=>`<a href="#${i}" data-i="${i}" class="${i===cur?'on':''}">${esc(p.name)} <span style="opacity:.7">${p.rows.length}</span></a>`).join("");
 t.querySelectorAll("a").forEach(a=>a.onclick=e=>{e.preventDefault();cur=+a.dataset.i;lim=200;tabs();head();draw();});}
function head(){const p=P[cur];$("#ix thead").innerHTML="<tr><th>Скан</th>"+p.cols.map(c=>`<th>${esc(c)}</th>`).join("")+"</tr>";}
function scan(x,n){if(MODE==="gen"){const p=P[cur],ya=x[n]?p.ya+x[n]:"",fs=x[n+1]!==""&&p.fs?p.fs+x[n+1]:"";
 const a=(ya?`<a href="${esc(ya)}" target="_blank" rel="noopener">${/gwar\\.mil\\.ru|roots\\.in\\.ua/.test(ya)?"карточка":"скан"} ↗</a>`:"")+(fs?(ya?" · ":"")+`<a href="${esc(fs)}" target="_blank" rel="noopener">FS ↗</a>`:"");
 return a||(x[n+2]?`<span style="color:var(--dim)">файл ${esc(x[n+2])}</span>`:"");}
 if(MODE==="kp"){const p=P[cur],ya=x[n]?p.ya+x[n]:"",fs=x[n+1]!==""?p.fs+x[n+1]:"";return (ya?`<a href="${esc(ya)}" target="_blank" rel="noopener">скан ↗</a>`:"")+(fs?` · <a href="${esc(fs)}" target="_blank" rel="noopener">FS ↗</a>`:"");}
 return x[n]?`<span style="color:var(--dim)">файл ${esc(x[n])}</span>`:"";}
function draw(){const p=P[cur],n=p.cols.length,q=norm($("#q").value.trim());
 const ws=q?q.split(/\\s+/):[];
 const r=ws.length?p.rows.filter(x=>{const s=norm(x.slice(0,n).join(" "));return ws.every(w=>s.includes(w));}):p.rows;
 $("#cnt").textContent="Записей: "+r.length+(ws.length?" из "+p.rows.length:"");
 $("#ix tbody").innerHTML=r.slice(0,lim).map(x=>`<tr><td class="s">${scan(x,n)}</td>`+x.slice(0,n).map((c,i)=>`<td class="${W.has(p.cols[i])?'w':''}">${esc(c)}</td>`).join("")+"</tr>").join("");
 $("#more").innerHTML=r.length>lim?`<a class="btn l" href="#" id="mb">Показать ещё (${r.length-lim})</a>`:"";
 const mb=$("#mb");if(mb)mb.onclick=e=>{e.preventDefault();lim+=500;draw()};}
$("#q").addEventListener("input",()=>{lim=200;draw()});
const u=new URLSearchParams(location.search);if(u.get("q"))$("#q").value=u.get("q");
const h=+location.hash.slice(1);if(h>0&&h<P.length)cur=h;tabs();head();draw();
</script>"""


READ_NOTE = {
    "": "<b>Чтение.</b> В колонке «уверенность» отмечено, насколько надёжно прочитана строка: уверенно, вероятно или спорно; знак «(?)» стоит у неуверенно прочитанных слов. Дословная запись дана в колонке «чтение дословно», где она есть. Родство однофамильцев, если его нет в самом документе, не установлено.",
    "ПМВ": "<b>Как читать.</b> Сведения взяты с карточек портала как есть, с его написанием фамилий и мест. Колонка «сверка места» показывает, совпал ли в карточке уезд или губерния с нашим селом. Однофамилец — ещё не родственник: родство с семьями наших сёл не установлено, если об этом не сказано отдельно.",
    "Репрессии": "<b>Как читать.</b> Колонки «сверка с документами» и «запись о рождении в МК» — наша проверка по ревизии 1858 года и проиндексированным метрическим книгам Краснополья. Родство однофамильцев не установлено.",
}


def build(write, page):
    reg = registry()
    lst = []
    dup = collections.Counter((i["place"], i["k"], str(i["y"])) for i in reg)
    for ix in reg:
        parts, total = [], 0
        root = "../../../../"
        dl = []
        for code, name in ix["parts"]:
            d, tsv = part_data(DIR / ix["place"] / f"{code}.tsv", ix["mode"], ix["film"], ix.get("ya_root", ""))
            d["name"] = name or "Индекс"
            parts.append(d); total += len(d["rows"])
            write(f"{url(ix)}{code}.tsv", tsv)
            dl.append(f'<a href="{code}.tsv" download>{E(name or "Таблица")} (TSV)</a>')
        ix["n"] = total
        _n = total % 100
        _f = 2 if 11 <= _n <= 14 else 0 if _n % 10 == 1 else 1 if 2 <= _n % 10 <= 4 else 2
        what = ("человек", "человека", "человек")[_f] if ix["k"] in ("РС", "ИВ") else ("запись", "записи", "записей")[_f]
        if ix["mode"] == "kp":
            scan_note = ("<b>Электронная версия.</b> В первой колонке «Скан» у каждой строки две ссылки: «скан» — кадр в открытой папке "
                         "Яндекс.Диска исследователя, «FS» — тот же кадр на плёнке FamilySearch (нужна бесплатная учётная запись; "
                         "номер кадра совпадает с номером изображения на плёнке).")
        elif ix["mode"] == "gen":
            has_ya = any(r[len(p["cols"])] for p in parts for r in p["rows"])
            scan_note = ("<b>Электронная версия.</b> В первой колонке «Скан» у строки стоит ссылка на кадр: "
                         + ("«скан» — в открытой папке Яндекс.Диска исследователя" if has_ya else "")
                         + (", " if has_ya and ix["film"] else "")
                         + ("«FS» — тот же кадр на плёнке FamilySearch (нужна бесплатная учётная запись)" if ix["film"] else "")
                         + ("" if (has_ya or ix["film"]) else "открытой электронной копии этого дела мы пока не нашли, поэтому указан файл копии у исследователя, по нему кадр можно запросить")
                         + ".")
        if ix.get("note"):                       # manifest: своё описание электронной версии
            scan_note = "<b>Электронная версия.</b> " + E(ix["note"])
        elif ix["mode"] not in ("kp", "gen"):
            scan_note = ("<b>Электронная версия.</b> Индекс составлен по архивным копиям ГАСО, которые хранятся у исследователя. "
                         "В колонке «Скан» указан файл копии, по нему кадр можно запросить у исследователя"
                         + (". Это дело открыто и на сайте архива — ссылка выше." if ix["links"] else "; открытую копию этого дела в интернете мы пока не нашли."))
        ext = "".join(f'<a class="pill" href="{E(u)}" target="_blank" rel="noopener">{E(t)} ↗</a> ' for t, u in ix["links"])
        body = f"""<style>{CSS}</style>
<div class="phead"><div class="wrap"><div class="crumbs"><a href="{root}">Главная</a> / <a href="{root}places/">Населённые пункты</a> / <a href="{root}places/{ix['place']}/">{E(PLACES[ix['place']])}</a> / <a href="{root}places/indexes/">Индексы документов</a> / {E(ix['k'])} {ix['y']}</div>
<h1>{E(KIND[ix['k']])} {ix['y']} {"годов" if "–" in str(ix['y']) else "года"} — поимённый индекс</h1><p>{E(PLACES[ix['place']])}. {E(ix['t'])}. {num(total)} {what}, по строке на каждого, со ссылкой на кадр.</p></div></div>
<section><div class="wrap">
<div class="note"><b>Документ.</b> {E(ix['c'])}.<br>{scan_note}<br>{READ_NOTE.get(ix['k'], READ_NOTE[''])}</div>
<p style="margin-top:12px">{ext}<span class="dlinks">{" ".join(dl)}</span> · <a href="{root}places/documents/#{ix['place']}">Все документы села</a></p>
<div class="ixtabs" id="tabs"></div>
<div class="tools" style="margin-top:10px"><input id="q" type="search" placeholder="Фамилия, имя, номер семьи или кадра"><span class="cnt" id="cnt"></span></div>
<div class="tw"><table class="t ixt" id="ix"><thead></thead><tbody></tbody></table></div>
<noscript><p>Таблица показывается с помощью JavaScript. Без него можно скачать индекс в формате TSV по ссылке выше.</p></noscript>
<p id="more" style="text-align:center;margin-top:16px"></p></div></section>"""
        data = []
        for p in parts:
            rows, pre = (compact(p["rows"], len(p["cols"])) if ix["mode"] == "kp" else
                         compact_gen(p["rows"], len(p["cols"])) if ix["mode"] == "gen" else (p["rows"], ""))
            data.append({"name": p["name"], "cols": p["cols"], "rows": rows, "ya": pre,
                         "fs": f"https://www.familysearch.org/search/film/{ix['film']}?i=" if ix["film"] else ""})
        script = SCRIPT.replace("__P__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")).replace("__M__", ix["mode"])
        title = f"{KIND[ix['k']]} {ix['y']}" + (f" ({dup_tail(ix['t'])})" if dup[(ix["place"], ix["k"], str(ix["y"]))] > 1 else "")
        write(f"{url(ix)}index.html", page(root, "places", f"{title}, {PLACES[ix['place']]} — поимённый индекс", body, script))
        lst.append(ix)

    # ---- общий список индексов
    secs = []
    for pk, pname in PLACES.items():
        rows = "".join(
            f'<tr><td class="num">{ix["y"]}</td><td>{E(KIND[ix["k"]])}</td><td><a href="../{pk}/index/{ix["slug"]}/"><b>{E(ix["t"])}</b></a></td>'
            f'<td>{E(ix["c"])}</td><td class="num">{num(ix["n"])}</td><td>{"кадр FamilySearch и скан" if ix["mode"] == "kp" else gen_ev(ix) if ix["mode"] == "gen" else ("сайт ГАСО (дело)" if ix["links"] else "копия у исследователя")}</td></tr>'
            for ix in lst if ix["place"] == pk)
        if not rows:
            continue
        secs.append(f"""<h2 style="margin-top:26px"><a href="../{pk}/">{E(pname)}</a></h2>
<div class="tw"><table class="t ixlist"><thead><tr><th class="num">Год</th><th>Вид</th><th>Документ</th><th>Архив, шифр</th><th class="num">Строк</th><th>Электронная версия</th></tr></thead><tbody>{rows}</tbody></table></div>""")
    body = f"""<style>{CSS}</style>
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../../">Главная</a> / <a href="../">Населённые пункты</a> / Индексы документов</div>
<h1>Поимённые индексы ревизий и метрических книг</h1><p>Каждый разобранный документ — отдельной таблицей: строка на человека или запись, со ссылкой на кадр. Таблицы можно искать и скачивать.</p></div></div>
<section><div class="wrap">
<div class="note">Здесь собраны документы, прочитанные целиком. Что ещё не разобрано и чего у нас нет, показывает <a href="../documents/">перечень метрических книг и ревизий по сёлам</a>. Новые документы добавляются по мере разбора. Все люди одного села из всех его документов собраны на странице «Жители по документам» этого села. Записи метрических книг 1916–1918 годов и книги ЗАГС на сайте не публикуются.</div>
{downloads_html()}
{"".join(secs)}</div></section>"""
    copy_downloads(write)
    write("places/indexes/index.html", page("../../", "places", "Поимённые индексы ревизий и метрических книг — Родословная сёл", body))
    return lst


# Сводные книги Excel (собираются в genealogy-research, research/excel/) — кладутся в tools/data/downloads/
DOWNLOADS = [
    ("РС_Краснянка_Салтово.xlsx", "Все ревизии Салтова и Краснянки одной книгой Excel",
     "Салтово: РС 1835, 1850, 1858 и поимённый список 1864; Краснянка: РС 1858 и исповедные ведомости 1859. "
     "Листы «Семьи» прослеживают каждую семью по всем документам, лист «Все_люди» связывает одного человека между ревизиями "
     "(связи с пометкой «авто» — подсказка по имени, отчеству и возрасту, а не доказательство)."),
]
DL_DIR = Path(__file__).resolve().parent / "data" / "downloads"


def downloads_html():
    items = []
    for fn, title, desc in DOWNLOADS:
        f = DL_DIR / fn
        if f.exists():
            items.append(f'<p><a class="btn" href="{quote(fn)}" download>⬇ {E(title)}</a> <span style="color:#777">({f.stat().st_size / 1e6:.1f} МБ, xlsx)</span><br>{E(desc)}</p>')
    return f'<h2 style="margin-top:22px">Сводные таблицы Excel</h2>{"".join(items)}' if items else ""


def copy_downloads(write):
    site = Path(__file__).resolve().parent.parent / "site" / "places" / "indexes"
    site.mkdir(parents=True, exist_ok=True)
    for fn, _, _ in DOWNLOADS:
        f = DL_DIR / fn
        if f.exists():
            (site / fn).write_bytes(f.read_bytes())
            print(f"OK: {site / fn}")


def gen_ev(ix):
    if ix.get("ev"):
        return ix["ev"]
    parts = [DIR / ix["place"] / f"{c}.tsv" for c, _ in ix["parts"]]
    ya = any(YA in f.read_text(encoding="utf-8") for f in parts)
    return " и ".join(x for x in (("скан на Яндекс.Диске" if ya else ""), ("кадр FamilySearch" if ix["film"] else "")) if x) or "копия у исследователя"


def index_map():
    """(село, вид, год) -> путь страницы индекса от корня сайта; для перечня документов."""
    return {(ix["place"], ix["k"], int(str(ix["y"])[:4])): url(ix) for ix in registry()}
