"""build_persons.py — страницы жителей: /persons/<ID>.html и поиск /persons/.
Источник — GEDCOM 7.0 рабочей базы (tools/data/krasnopolye_base.ged): жители по ревизским сказкам
и индексам FamilySearch, все умершие до XX века. Вызывается из build_pages.py."""
import re, json, html
from pathlib import Path

GED = Path(__file__).resolve().parent / "data" / "krasnopolye_base.ged"
E = html.escape
MONTHS = dict(JAN="января", FEB="февраля", MAR="марта", APR="апреля", MAY="мая", JUN="июня", JUL="июля",
              AUG="августа", SEP="сентября", OCT="октября", NOV="ноября", DEC="декабря")
QUAL = dict(ABT="ок.", BEF="до", AFT="после", EST="ок.", CAL="ок.")
REV = {"1782": "4-я", "1795": "5-я", "1811": "6-я", "1816": "7-я", "1835": "8-я", "1850": "9-я", "1858": "10-я"}

class N:
    __slots__ = ("tag", "val", "xref", "ch")
    def __init__(s, tag, val, xref): s.tag, s.val, s.xref, s.ch = tag, val, xref, []
    def first(s, t): return next((c for c in s.ch if c.tag == t), None)
    def all(s, t): return [c for c in s.ch if c.tag == t]
    def v(s, t): c = s.first(t); return c.val if c else ""

LINE = re.compile(r"^(\d+)\s+(?:@([^@]+)@\s+)?(\S+)(?:\s(.*))?$")
def parse(path):
    roots, stack = [], []
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        m = LINE.match(raw)
        if not m: continue
        lvl, node = int(m.group(1)), N(m.group(3), m.group(4) or "", m.group(2) or "")
        if node.tag == "CONT" and len(stack) >= lvl and lvl > 0:
            stack[lvl - 1].val += "\n" + node.val; continue
        del stack[lvl:]
        (stack[-1].ch if stack else roots).append(node)
        stack.append(node)
    return roots

def hdate(d):
    return " ".join(QUAL.get(p, MONTHS.get(p, p)) for p in (d or "").split())
def year(d):
    m = re.search(r"\d{4}", d or ""); return m.group(0) if m else ""
def ptr(v): return v.strip().strip("@")
def short_place(p): return (p or "").split(",")[0].strip()
def linkify(t):
    return re.sub(r"(https://\S+)", lambda m: f'<a href="{E(m.group(1))}" target="_blank" rel="noopener">открыть ↗</a>', E(t))

def build(SITE, page, num):
    roots = parse(GED)
    indi = {r.xref: r for r in roots if r.tag == "INDI"}
    fam = {r.xref: r for r in roots if r.tag == "FAM"}
    sour = {r.xref: r.v("TITL") for r in roots if r.tag == "SOUR"}
    obje = {r.xref: r.v("FILE") for r in roots if r.tag == "OBJE"}

    def cite(s):
        data = s.first("DATA"); o = s.first("OBJE")
        page_ = re.sub(r"\s*\d{9}_0*(\d+)\.jpg(\s*\([^)]*\))?", r" \1", s.v("PAGE")).strip()
        text = (data.v("TEXT") if data else "").replace(" | ", "; ")
        url = obje.get(ptr(o.val), "") if o else ""
        fs = [m.group(0) for n in s.all("NOTE") for m in [re.search(r"https://\S+", n.val)] if m]
        out = f'<div class="cite"><b>{E(sour.get(ptr(s.val), ptr(s.val)))}</b>'
        if page_: out += f", {E(page_)}"
        if text: out += f": <q>{E(text)}</q>"
        if url: out += f' · <a href="{E(url)}" target="_blank" rel="noopener">скан ↗</a>'
        for i, u in enumerate(fs[:2]):
            out += f' · <a href="{E(u)}" target="_blank" rel="noopener">{"запись" if i == 0 else "снимок"} FamilySearch ↗</a>'
        return out + "</div>"

    P = {}
    for pid, n in indi.items():
        names = n.all("NAME")
        raw = names[0].val if names else "?"
        sur = (names[0].v("SURN") if names else "") or (re.search(r"/([^/]*)/", raw) or [0, ""])[1]
        given = re.sub(r"/[^/]*/", "", raw).strip()
        aka = [x.v("SURN") for x in names[1:] if x.v("SURN")]
        b, d = n.first("BIRT"), n.first("DEAT")
        by, dy = year(b.v("DATE")) if b else "", year(d.v("DATE")) if d else ""
        approx = bool(b and b.v("DATE").startswith(("ABT", "EST", "CAL")))
        ys = (f"{'ок. ' if approx else ''}{by} – {dy}" if by and dy else f"р. {'ок. ' if approx else ''}{by}" if by else f"ум. {dy}" if dy else "")
        place = next((short_place(e.v("PLAC")) for e in n.ch if e.tag in ("CENS", "BIRT", "EVEN") and e.v("PLAC")), "")
        P[pid] = dict(id=pid, name=f"{given} {sur}".strip(), sur=sur, given=given, aka=aka, ys=ys, by=by, place=place,
                      q="(?)" in raw, famc=[ptr(x.val) for x in n.all("FAMC")], fams=[ptr(x.val) for x in n.all("FAMS")], n=n)

    import build_families
    FAM_OF = build_families.build(SITE, page, num, P, fam, obje, sour)

    def lab(pid):
        p = P.get(pid)
        return f'<li><a href="{pid}.html">{E(p["name"])}</a> <span class="yr">{E(p["ys"])}</span></li>' if p else ""
    def box(title, ids):
        ids = [i for i in ids if i in P]
        return f'<div class="box"><h3>{title}</h3><ul>{"".join(lab(i) for i in ids)}</ul></div>' if ids else ""

    out = Path(SITE) / "persons"; out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("P*.html"): old.unlink()
    for pid, p in P.items():
        n = p["n"]; rows = []
        evs = [e for e in n.ch if e.tag in ("BIRT", "DEAT", "CENS", "EVEN")]
        evs.sort(key=lambda e: (year(e.v("DATE")) or "9999", 0 if e.tag == "BIRT" else 2 if e.tag == "DEAT" else 1))
        for e in evs:
            y = year(e.v("DATE"))
            title = {"BIRT": "Рождение", "DEAT": "Смерть"}.get(e.tag) or e.v("TYPE") or "Событие"
            if e.tag == "CENS": title = f"Ревизская сказка {y}" + (f" ({REV[y]} ревизия)" if y in REV and "индекс" not in e.v("TYPE") else " (индекс FamilySearch)" if "индекс" in e.v("TYPE") else "")
            notes = "".join(f'<div class="pl">{linkify(x.val)}</div>' for x in e.all("NOTE"))
            pl = f'<div class="pl">{E(e.v("PLAC"))}</div>' if e.v("PLAC") else ""
            rows.append(f'<tr><td class="d">{E(hdate(e.v("DATE"))) or "—"}</td><td><div class="ev">{E(title)}</div>{pl}{notes}{"".join(cite(s) for s in e.all("SOUR"))}</td></tr>')
        seen, extra = set(), []
        for s in n.all("SOUR"):
            c = cite(s)
            if c not in seen: seen.add(c); extra.append(c)
        pnotes = "".join(f'<div class="note">{linkify(x.val)}</div>' for x in n.all("NOTE"))
        par, sib, fb = [], [], ""
        for fid in p["famc"]:
            f = fam.get(fid)
            if f: par += [ptr(x.val) for x in f.ch if x.tag in ("HUSB", "WIFE")]; sib += [ptr(x.val) for x in f.all("CHIL") if ptr(x.val) != pid]
        for fid in p["fams"]:
            f = fam.get(fid)
            if not f: continue
            sp = [ptr(x.val) for x in f.ch if x.tag in ("HUSB", "WIFE") and ptr(x.val) != pid]
            fb += box("Супруг(а)", sp) + box("Дети", [ptr(x.val) for x in f.all("CHIL")])
        aka = f'<p class="aka">В документах также: {E(", ".join(p["aka"]))}</p>' if p["aka"] else ""
        sub = " · ".join(x for x in (p["ys"], p["place"]) if x)
        body = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / <a href="./">Жители</a> / <a href="./?q={E(p['sur'])}">{E(p['sur'])}</a></div>
<h1>{E(p['name'])}</h1><p>{E(sub)}</p>{aka}</div></div>
<section><div class="wrap layout"><div>
{'<h2>Факты и документы</h2><div class="tw"><table class="t facts"><tbody>' + "".join(rows) + '</tbody></table></div>' if rows else ''}
{'<h2 style="margin-top:30px">Упоминания в других записях</h2>' + "".join(extra) if extra else ''}
{'<h2 style="margin-top:30px">Заметки</h2>' + pnotes if pnotes else ''}
</div><aside>{box("Родители", par)}{fb}{box("Братья и сёстры", sib)}
<div class="box"><h3>Запись</h3><ul>{f'<li><a href="../families/{FAM_OF[pid]}.html"><b>Древо семьи</b></a></li>' if pid in FAM_OF else ''}<li>Код в базе: {pid}</li><li><a href="../sources/">Об источниках</a></li></ul></div></aside></div></section>"""
        (out / f"{pid}.html").write_text(page("../", "persons", f"{p['name']} — жители Краснополья и округи", body), encoding="utf-8")

    idx = [[p["id"], p["name"], p["ys"], p["place"]] for p in sorted(P.values(), key=lambda p: (p["sur"].lower(), p["given"].lower(), p["by"]))]
    (out / "index.js").write_text("window.PERSONS=" + json.dumps(idx, ensure_ascii=False, separators=(",", ":")) + ";", encoding="utf-8")
    places = sorted({p["place"] for p in P.values() if p["place"]}, key=lambda x: (-sum(1 for q in P.values() if q["place"] == x), x))[:12]
    body = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / Жители</div>
<h1>Жители</h1><p>{num(len(P))} человек из ревизских сказок и церковных записей. У каждого своя страница: факты по датам, цитата из документа и ссылка на скан.</p></div></div>
<section><div class="wrap">
<div class="tools"><input id="q" type="search" placeholder="Например: Осычный Филипп, Тарасенко, 1828" autofocus>
<select id="pl"><option value="">Все населённые пункты</option>{"".join(f"<option>{E(x)}</option>" for x in places)}</select><span class="cnt" id="cnt"></span></div>
<div class="tw"><table class="t" id="r"><thead><tr><th>Имя</th><th>Годы</th><th class="hide-s">Место</th></tr></thead><tbody></tbody></table></div>
</div></section>"""
    script = """<script src="index.js"></script><script>
(function(){var D=window.PERSONS||[],q=document.getElementById("q"),pl=document.getElementById("pl"),tb=document.querySelector("#r tbody"),cnt=document.getElementById("cnt");
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function norm(s){return s.toLowerCase().replace(/ё/g,"е")}
function draw(){var t=norm(q.value.trim()).split(/\\s+/).filter(Boolean),p=pl.value,out=[],n=0;
 for(var i=0;i<D.length;i++){var d=D[i];if(p&&d[3]!==p)continue;var h=d.h||(d.h=norm(d[1]+" "+d[2]));var ok=true;
  for(var j=0;j<t.length;j++)if(h.indexOf(t[j])<0){ok=false;break}if(!ok)continue;n++;if(out.length<300)out.push(d)}
 cnt.textContent="Найдено: "+n+(n>300?" (показаны первые 300)":"");
 tb.innerHTML=out.map(function(d){return '<tr><td><a href="'+d[0]+'.html">'+esc(d[1])+'</a></td><td>'+esc(d[2])+'</td><td class="hide-s">'+esc(d[3])+'</td></tr>'}).join("")}
var u=new URLSearchParams(location.search);if(u.get("q"))q.value=u.get("q");
q.addEventListener("input",draw);pl.addEventListener("input",draw);draw()})();
</script>"""
    (out / "index.html").write_text(page("../", "persons", "Жители Краснополья и округи — поиск", body, script), encoding="utf-8")
    print(f"OK: {out} ({len(P)} страниц жителей)")
    return len(P)
