#!/usr/bin/env python3
"""Раздел «Семьи»: древо каждой семьи из базы жителей (tools/data/krasnopolye_base.ged).

Семья здесь — группа людей, связанных в базе родством или браком (обычно двор ревизской сказки).
Страница семьи: families/<код>.html, где код — наименьший код персоны в группе.
Указатель: families/index.html + families/index.js."""
import json, re, collections as C
from html import escape as E
from pathlib import Path
import build_persons as bp
import topola_data


def groups(indi, fam):
    """Связные группы персон по записям FAM. Возвращает {pid: код семьи} и {код: [pid]} (только группы от 2 человек)."""
    par = {i: i for i in indi}
    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]; x = par[x]
        return x
    for r in fam.values():
        m = [bp.ptr(c.val) for c in r.ch if c.tag in ("HUSB", "WIFE", "CHIL")]
        m = [x for x in m if x in indi]
        for x in m[1:]: par[find(x)] = find(m[0])
    comp = C.defaultdict(list)
    for i in indi: comp[find(i)].append(i)
    fams, of = {}, {}
    for members in comp.values():
        if len(members) < 2: continue
        members.sort(); fid = members[0]; fams[fid] = members
        for m in members: of[m] = fid
    return of, fams


def stem(s): return re.sub(r"(ая|ый|ий|ой|а)$", "", s)


def family_map():
    roots = bp.parse(bp.GED)
    indi = {r.xref: r for r in roots if r.tag == "INDI"}
    fam = {r.xref: r for r in roots if r.tag == "FAM"}
    return groups(indi, fam)[0]


CSS = """<style>
.ftree,.ftree ul{list-style:none;margin:0;padding:0}
.ftree{overflow-x:auto;padding-bottom:6px}
.ftree ul{margin-left:13px;padding-left:20px;border-left:2px solid var(--line)}
.ftree li{position:relative;padding:5px 0}
.ftree ul>li:before{content:"";position:absolute;left:-20px;top:20px;width:15px;border-top:2px solid var(--line)}
.ftree .pn{display:inline-block;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:6px 12px;font-size:15px}
.ftree .pn.m{border-left:4px solid #5b7a99}.ftree .pn.f{border-left:4px solid #b5654a}
.ftree .yr{color:var(--dim);font-size:13px;margin-left:6px}.ftree .sp{color:var(--dim);font-size:14px;margin-left:8px}
.ftree .q{color:var(--acc)}
.layout>div{min-width:0}
.flist{margin:26px 0 8px;font:600 17px Georgia,serif}
.fbr{display:inline-block;margin:0 0 8px;font-size:15px}.fbr select{font:inherit;font-size:16px;padding:6px 8px;border:1px solid var(--line);border-radius:8px;background:#fff;max-width:100%}
</style>"""


def build(SITE, page, num, P, fam, obje, sour):
    of, fams = groups({pid: p["n"] for pid, p in P.items()}, fam)
    out = Path(SITE) / "families"; out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("P*.html"): old.unlink()

    def sex(pid): return P[pid]["n"].v("SEX")
    def by(pid): return int(P[pid]["by"]) if P[pid]["by"] else 9999
    def spouses_children(pid):
        res = []
        for fid in P[pid]["fams"]:
            f = fam.get(fid)
            if not f: continue
            sp = [bp.ptr(x.val) for x in f.ch if x.tag in ("HUSB", "WIFE") and bp.ptr(x.val) != pid and bp.ptr(x.val) in P]
            ch = [bp.ptr(x.val) for x in f.all("CHIL") if bp.ptr(x.val) in P]
            res.append((sp, sorted(ch, key=by)))
        return res
    def has_parents(pid):
        return any(fam.get(f) is not None and any(x.tag in ("HUSB", "WIFE") for x in fam[f].ch) for f in P[pid]["famc"])
    def card(pid):
        p = P[pid]; cls = {"M": "m", "F": "f"}.get(sex(pid), "")
        q = '<span class="q" title="Чтение неуверенное"> ?</span>' if p["q"] else ""
        return f'<span class="pn {cls}"><a href="../persons/{pid}.html">{E(p["name"])}</a>{q}<span class="yr">{E(p["ys"])}</span></span>'

    def chart_html(members, roots):
        mem = set(members); people = []
        for pid in members:
            n = P[pid]["n"]; b, d = n.first("BIRT"), n.first("DEAT")
            par = []
            for f in P[pid]["famc"]:
                r = fam.get(f)
                if r: par += [bp.ptr(x.val) for x in r.ch if x.tag in ("HUSB", "WIFE") and bp.ptr(x.val) in mem]
            sps = [s for sp, _ in spouses_children(pid) for s in sp if s in mem]
            people.append(dict(id=pid, first=P[pid]["given"], last=P[pid]["sur"], sex=sex(pid) if sex(pid) in ("M", "F") else topola_data.guess_sex(P[pid]["given"], P[pid]["sur"]),
                               b=b.v("DATE") if b else "", d=d.v("DATE") if d else "", dead=bool(d), parents=par[:2], spouses=sps))
        big = [(r, k) for r, k in roots if k >= 2] or roots[:1]
        opts = "".join(f'<option value="{r}">{E(P[r]["name"])} ({k} чел.)</option>' for r, k in big)
        sel = f'<label class="fbr">Ветвь: <select id="fbr">{opts}</select></label>' if len(big) > 1 else ""
        data = json.dumps(topola_data.build(people), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        h = min(130 * max(gens_of(big[0][0]), 1) + 70, 720)
        return (f'{sel}<div id="fchart" style="height:clamp(260px,{h}px,75vh)"></div>'
                f'<script src="../assets/site-tree.js"></script><script>(function(){{var T={data};'
                f'var t=SiteTree.mount(document.getElementById("fchart"),{{json:T,start:"{big[0][0]}",type:"descendants",'
                f'href:function(id){{return "../persons/"+id+".html"}},onPick:function(id){{location.href="../persons/"+id+".html"}}}});'
                f'var s=document.getElementById("fbr");if(s)s.addEventListener("change",function(){{t.show(s.value)}});}})();</script>')
    def gens_of(pid, st=()):
        best = 1
        for _, ch in spouses_children(pid):
            for c in ch:
                if c not in st: best = max(best, 1 + gens_of(c, st + (pid,)))
        return best

    index = []
    for fid, members in fams.items():
        seen = set()
        def node(pid):
            seen.add(pid); html = card(pid); kids = ""
            for sp, ch in spouses_children(pid):
                for s in sp:
                    if s not in seen:
                        seen.add(s); html += f'<span class="sp">{"жена" if sex(s) == "F" else "муж"}:</span> {card(s)}'
                kids += "".join(f"<li>{node(c)}</li>" for c in ch if c not in seen)
            return html + (f"<ul>{kids}</ul>" if kids else "")
        tops = sorted((m for m in members if not has_parents(m)), key=lambda m: (0 if sex(m) == "M" else 1, by(m)))
        # вошедших в семью по браку (у супруга есть родители в базе) показываем рядом с супругом
        items, roots = [], []
        for t in tops:
            if t in seen: continue
            if any(has_parents(x) for sp, _ in spouses_children(t) for x in sp): continue
            n0 = len(seen); items.append(f"<li>{node(t)}</li>"); roots.append((t, len(seen) - n0))
        for t in sorted(members, key=lambda m: (has_parents(m), by(m))):
            if t not in seen:
                n0 = len(seen); items.append(f"<li>{node(t)}</li>"); roots.append((t, len(seen) - n0))
        chart = chart_html(members, roots)

        males = [m for m in members if sex(m) == "M"] or members
        sur = C.Counter(P[m]["sur"] for m in males if P[m]["sur"]).most_common(1)
        sur = sur[0][0] if sur else "без фамилии"
        others = sorted({P[m]["sur"] for m in members if P[m]["sur"] and P[m]["sur"] != sur and "?" not in P[m]["sur"] and stem(P[m]["sur"]) != stem(sur)})
        head = min(males, key=lambda m: (has_parents(m), by(m)))
        place = C.Counter(P[m]["place"] for m in members if P[m]["place"]).most_common(1)
        place = place[0][0] if place else ""
        # двор и скан по записи главы в РС 1850
        hh, scan = "", ""
        for e in P[head]["n"].all("CENS"):
            for s in e.all("SOUR"):
                m = re.search(r"сем\.\s*(?:(СОНЧ|ОНЧ|ЧРО|ХПр|СМ|ЗЛ|ЧР|ХВ|ХП)\s+)?([\w/-]+)", s.v("PAGE"))
                if m and not hh:
                    # СМ, ЗЛ, ЧР, ХВ, ХП, ХПр — разделы сказки по селу/хутору (село видно в соседней колонке);
                    # ОНЧ — отставные нижние чины, у них своя нумерация.
                    pre = "отставные нижние чины, " if m.group(1) in ("ОНЧ", "СОНЧ", "ЧРО") else ""
                    hh = f'{bp.year(e.v("DATE"))}: {pre}семья № {m.group(2)}'
                    o = s.first("OBJE"); scan = obje.get(bp.ptr(o.val), "") if o else ""
        gens = 0
        def depth(pid, d=1, st=()):
            nonlocal gens
            gens = max(gens, d)
            for _, ch in spouses_children(pid):
                for c in ch:
                    if c not in st: depth(c, d + 1, st + (pid,))
        for t in tops: depth(t)
        srcs = C.Counter()
        for m in members:
            for e in P[m]["n"].ch:
                if e.tag in ("CENS", "BIRT", "DEAT", "EVEN"):
                    for s in e.all("SOUR"): srcs[sour.get(bp.ptr(s.val), "")] += 1
        src_html = "".join(f"<li>{E(k)} <span class='yr'>· {v}</span></li>" for k, v in srcs.most_common(6) if k)
        title = f"{sur} {P[head]['given']} и его семья"
        sub = " · ".join(x for x in (place, hh and "ревизская сказка " + hh, f"{len(members)} чел.") if x)
        scan_li = f'<li><a href="{E(scan)}" target="_blank" rel="noopener">Скан записи главы семьи ↗</a></li>' if scan else ""
        oth = f'<p class="aka">Другие фамилии в семье: {E(", ".join(others))}</p>' if others else ""
        body = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / <a href="./">Семьи</a> / <a href="./?q={E(sur)}">{E(sur)}</a></div>
<h1>{E(title)}</h1><p>{E(sub)}</p>{oth}</div></div>
<section><div class="wrap layout"><div>
<h2>Древо семьи</h2><p class="sec-sub">Составлено по записям документов. Схему можно двигать и увеличивать; имя ведёт на страницу человека с цитатами и сканами.</p>
{chart}
<h3 class="flist">Списком</h3>
<ul class="ftree">{"".join(items)}</ul>
<div class="note" style="margin-top:22px">Родство показано так, как оно записано в документе. Связи между дворами с одной фамилией сюда попадают только тогда, когда они подтверждены записью.</div>
</div><aside>
<div class="box"><h3>Семья</h3><ul><li>Человек: {len(members)}</li><li>Поколений: {gens}</li>{f"<li>{E(place)}</li>" if place else ""}{scan_li}</ul></div>
<div class="box"><h3>Источники</h3><ul>{src_html}</ul></div>
<div class="box"><h3>Однофамильцы</h3><ul><li><a href="./?q={E(sur)}">Все семьи с фамилией {E(sur)}</a></li><li><a href="../persons/?q={E(sur)}">Все жители с этой фамилией</a></li></ul></div>
</aside></div></section>"""
        (out / f"{fid}.html").write_text(page("../", "families", f"{title} — семьи Краснополья и округи", body, CSS), encoding="utf-8")
        index.append([fid, sur, P[head]["given"], place, len(members), gens, hh])

    index.sort(key=lambda x: (x[1].lower(), x[2].lower()))
    (out / "index.js").write_text("window.FAMILIES=" + json.dumps(index, ensure_ascii=False, separators=(",", ":")) + ";", encoding="utf-8")
    places = [k for k, _ in C.Counter(x[3] for x in index if x[3]).most_common(12)]
    body = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / Семьи</div>
<h1>Семьи</h1><p>{num(len(index))} семей Краснополья и округи, в них {num(sum(x[4] for x in index))} человек. У каждой семьи своё древо, собранное по ревизским сказкам и церковным записям.</p></div></div>
<section><div class="wrap">
<div class="tools"><input id="q" type="search" placeholder="Фамилия или имя главы семьи" autofocus>
<select id="pl"><option value="">Все населённые пункты</option>{"".join(f"<option>{E(x)}</option>" for x in places)}</select><span class="cnt" id="cnt"></span></div>
<div class="tw"><table class="t" id="r"><thead><tr><th>Семья</th><th class="hide-s">Населённый пункт</th><th class="hide-s">Двор по ревизии</th><th class="num">Человек</th><th class="num">Поколений</th></tr></thead><tbody></tbody></table></div>
</div></section>"""
    script = """<script src="index.js"></script><script>
(function(){var D=window.FAMILIES||[],q=document.getElementById("q"),pl=document.getElementById("pl"),tb=document.querySelector("#r tbody"),cnt=document.getElementById("cnt");
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function norm(s){return s.toLowerCase().replace(/ё/g,"е")}
function draw(){var t=norm(q.value.trim()).split(/\\s+/).filter(Boolean),p=pl.value,out=[],n=0;
 for(var i=0;i<D.length;i++){var d=D[i];if(p&&d[3]!==p)continue;var h=d.h||(d.h=norm(d[1]+" "+d[2]));var ok=true;
  for(var j=0;j<t.length;j++)if(h.indexOf(t[j])<0){ok=false;break}if(!ok)continue;n++;if(out.length<300)out.push(d)}
 cnt.textContent="Найдено семей: "+n+(n>300?" (показаны первые 300)":"");
 tb.innerHTML=out.map(function(d){return '<tr><td><a href="'+d[0]+'.html"><b>'+esc(d[1])+'</b> '+esc(d[2])+'</a></td><td class="hide-s">'+esc(d[3])+'</td><td class="hide-s">'+esc(d[6])+'</td><td class="num">'+d[4]+'</td><td class="num">'+d[5]+'</td></tr>'}).join("")}
var u=new URLSearchParams(location.search);if(u.get("q"))q.value=u.get("q");
q.addEventListener("input",draw);pl.addEventListener("input",draw);draw()})();
</script>"""
    (out / "index.html").write_text(page("../", "families", "Семьи Краснополья и округи — деревья семей", body, script), encoding="utf-8")
    print(f"OK: {out} ({len(index)} семей)")
    return of
