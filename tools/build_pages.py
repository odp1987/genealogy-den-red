"""build_pages.py — страницы сайта исследователя: главная, род, населённые пункты, фамилии, источники, об исследовании.
Вызывается из render_genealogy.py (отдельно не запускается). Без CDN: общий стиль лежит в site/assets/site.css,
данные таблиц вшиты в страницы. Сводные данные по дворам РС 1850 — tools/data/krasnopolye_1850.json
(выгружаются из рабочей базы скриптом export_site_data.py)."""
import json, re, html, datetime, urllib.parse
import build_persons
import build_documents, build_indexes, build_residents
import build_byt
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "krasnopolye_1850.json"
SCAN_BASE = "https://disk.yandex.ru/d/gnkr9j3OLwPW_A/Ахтырка и Сумская Волость/Краснополье/Краснополье_РС/"
SCAN_1850 = SCAN_BASE + "103500928 - 9 РС Краснополье/"
SCAN_FOLDER = "https://disk.yandex.ru/d/gnkr9j3OLwPW_A"
E = html.escape
# Название сайта (В48, 06.12.2026): сайт про все сёла и их жителей, род Осышных — один из разделов.
SITE_NAME = "Родословная сёл"
SITE_BRAND = "Родословная <i>сёл</i>"
HOME_H1 = "Краснополье, Старый Салтов, Краснянка, Салтово и соседи: все жители"

CONTACT_EMAIL = "odp1987@mail.ru"
# Правовая оговорка (решение пользователя 06.12.2026): контакт для обращений — Денис Осышный.
LEGAL = ("Если какие-либо сведения на сайте, по вашему мнению, нарушают законодательство Российской Федерации "
         "(в том числе о персональных данных) или ваши права, сообщите об этом через "
         '<a href="/contact/">форму обращения</a> или напишите Денису Осышному: '
         f'<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>. Каждое обращение регистрируется и рассматривается, '
         "сведения при необходимости скрываются или удаляются.")

MENU = [("rod/", "rod", "Род"), ("chronicle/", "chronicle", "Хроника"), ("tree/", "tree", "Древо"), ("people/", "people", "Справочник"), ("photos/", "photos", "Фото"),
        ("places/", "places", "Населённые пункты"), ("persons/", "persons", "Жители"), ("families/", "families", "Семьи"), ("surnames/", "surnames", "Фамилии"),
        ("sources/", "sources", "Источники"), ("about/", "about", "Об исследовании")]

NAV_CSS = """.nav{background:#23201b;color:#f3ead9}
.nav .in{max-width:1180px;margin:0 auto;padding:0 24px;display:flex;align-items:center;gap:20px;min-height:58px}
.nav .brand{font:600 20px/1 Georgia,"PT Serif","Times New Roman",serif;color:#fff;text-decoration:none;white-space:nowrap;letter-spacing:.01em}
.nav .brand i{font-style:normal;color:#d9a441}
.nav nav{display:flex;gap:2px;overflow-x:auto;scrollbar-width:none;margin-left:auto}
.nav nav::-webkit-scrollbar{display:none}
.nav nav a{color:#d8cfbd;text-decoration:none;font-size:14px;padding:8px 8px;border-radius:7px;white-space:nowrap}
.nav nav a:hover{color:#fff;background:rgba(255,255,255,.08)}
.nav nav a.on{color:#23201b;background:#d9a441;font-weight:600}
@media(max-width:820px){.nav .in{flex-direction:column;align-items:flex-start;gap:6px;padding:12px 16px 8px}.nav nav{margin-left:-8px;max-width:calc(100% + 8px);padding-right:28px;-webkit-mask-image:linear-gradient(90deg,#000 84%,transparent);mask-image:linear-gradient(90deg,#000 84%,transparent)}}
.skip{position:absolute;left:-9999px;top:8px;z-index:100;background:#d9a441;color:#23201b;padding:8px 14px;border-radius:7px;font-weight:600}.skip:focus{left:12px}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,summary:focus-visible{outline:3px solid #d9a441;outline-offset:2px}"""


CONTACT_BODY = f"""<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / Обращение</div>
<h1>Обращение к исследователю</h1><p>Сообщите об ошибке, о сведениях, которые нужно скрыть или удалить, или о своих документах.</p></div></div>
<section><div class="wrap"><div class="prose">
<p>{LEGAL}</p>
<div id="cres" hidden></div>
<form class="cform" id="cform" method="post" action="send.php">
<label>Тема
<select name="topic" required>
<option value="removal">Просьба скрыть или удалить сведения</option>
<option value="law">Нарушение законодательства РФ</option>
<option value="error">Ошибка на сайте</option>
<option value="relative">Родственник, документы, фотографии</option>
<option value="other">Другое</option>
</select></label>
<label>Ваше имя<input name="name" maxlength="200" required autocomplete="name"></label>
<label>Электронная почта для ответа<input name="email" type="email" maxlength="200" required autocomplete="email"></label>
<label>Страница сайта, о которой идёт речь (если есть)<input name="page" maxlength="500" placeholder="https://genealogy.den-red.ru/..."></label>
<label>Сообщение<textarea name="message" maxlength="5000" required></textarea></label>
<div class="hp" aria-hidden="true"><label>Не заполняйте<input name="website" tabindex="-1" autocomplete="off"></label></div>
<label class="chk"><input type="checkbox" name="consent" value="1" required><span>Согласен(на) на обработку указанных мной данных (имя, почта, текст обращения) исследователем Денисом Осышным только для рассмотрения обращения и ответа на него.</span></label>
<button type="submit">Отправить</button>
</form>
<p style="font-size:14px;color:var(--dim);margin-top:18px">Обращение сохраняется в журнале на сервере сайта с датой, временем и адресом отправки. Если форма не работает, напишите на <a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>.</p>
</div></div></section>"""

CONTACT_JS = """<script>
(function(){var f=document.getElementById("cform"),r=document.getElementById("cres");
function show(ok,t){r.hidden=false;r.className="cmsg "+(ok?"ok":"err");r.textContent=t;r.scrollIntoView({block:"center"})}
var q=new URLSearchParams(location.search);if(q.get("ok"))show(true,"Обращение принято, номер "+q.get("ok")+". Спасибо!");if(q.get("err"))show(false,"Не удалось отправить обращение. Напишите на odp1987@mail.ru.");
var pg=document.referrer;if(pg&&pg.indexOf(location.host)>=0&&pg.indexOf("/contact/")<0)f.page.value=pg;
f.addEventListener("submit",function(e){e.preventDefault();var b=f.querySelector("button");b.disabled=true;
fetch("send.php",{method:"POST",body:new FormData(f),headers:{"Accept":"application/json"}}).then(function(x){return x.json()}).then(function(j){
if(j.ok){f.reset();show(true,"Обращение принято, номер "+j.id+". Спасибо! Ответ придёт на указанную почту.")}else show(false,j.error||"Ошибка отправки.")
}).catch(function(){show(false,"Не удалось отправить обращение. Напишите на odp1987@mail.ru.")}).finally(function(){b.disabled=false})});
})();
</script>"""

def nav(root, active):
    links = "".join(f'<a href="{root}{href}"{" class=on aria-current=page" if key == active else ""}>{E(t)}</a>' for href, key, t in MENU)
    # на телефоне меню прокручивается вбок: активный пункт сразу показываем целиком
    return (f'<a class="skip" href="#main">К содержанию</a><div class="nav"><div class="in"><a class="brand" href="{root}">{SITE_BRAND}</a>'
            f'<nav aria-label="Разделы сайта">{links}</nav></div></div>'
            '<script>(function(){var a=document.querySelector(".nav nav a.on"),n=a&&a.parentNode;if(n&&n.scrollWidth>n.clientWidth)'
            'n.scrollLeft+=a.getBoundingClientRect().left-n.getBoundingClientRect().left-n.clientWidth/2+a.offsetWidth/2})()</script>')

CSS = NAV_CSS + """
:root{--bg:#f6f1e6;--card:#fffdf8;--line:#ddd2bd;--tx:#23201b;--dim:#6f685b;--acc:#8c3b2a;--green:#2f5d50;--gold:#d9a441;--soft:#efe6d3}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--acc)}a:hover{color:#5e2418}
input[type=checkbox],input[type=radio]{width:20px;height:20px;accent-color:var(--acc);vertical-align:-4px}
@media(max-width:720px){.crumbs a{display:inline-block;padding:4px 0}}
h1,h2,h3{font-family:Georgia,"PT Serif","Times New Roman",serif;font-weight:600;line-height:1.2;margin:0}
.wrap{max-width:1180px;margin:0 auto;padding:0 24px}
.hero{background:linear-gradient(180deg,#2b2721 0%,#3a3128 100%);color:#f3ead9;padding:64px 0 56px;position:relative;overflow:hidden}
.hero::after{content:"";position:absolute;right:-120px;top:-120px;width:520px;height:520px;border-radius:50%;border:1px solid rgba(217,164,65,.25);box-shadow:0 0 0 60px rgba(217,164,65,.05),0 0 0 140px rgba(217,164,65,.03)}
.hero .wrap{position:relative;z-index:1}
.crumbs+.kicker{margin-top:10px}
.kicker{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--gold);font-weight:600}
.hero h1{font-size:clamp(34px,5.2vw,58px);color:#fff;margin:14px 0 18px;max-width:820px}
.hero p.lead{font-size:19px;max-width:720px;color:#e3d9c6;margin:0 0 28px}
.btns{display:flex;gap:12px;flex-wrap:wrap}
.btn{display:inline-block;padding:12px 20px;border-radius:9px;text-decoration:none;font-weight:600;font-size:15px;border:1px solid transparent}
.btn.p{background:var(--gold);color:#23201b}.btn.p:hover{background:#e7b658;color:#23201b}
.btn.s{border-color:rgba(255,255,255,.35);color:#fff}.btn.s:hover{background:rgba(255,255,255,.08);color:#fff}
.btn.l{border-color:var(--line);color:var(--tx);background:var(--card)}.btn.l:hover{border-color:var(--acc);color:var(--acc)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:0;margin-top:44px;border-top:1px solid rgba(255,255,255,.14)}
.stats div{padding:18px 18px 0 0}.stats b{display:block;font:600 34px/1.1 Georgia,serif;color:#fff}.stats span{font-size:13px;color:#cfc4ae}
.phead{background:#2b2721;color:#f3ead9;padding:40px 0 34px}
.phead h1{font-size:clamp(28px,4vw,42px);color:#fff;margin:10px 0 10px}.phead p{max-width:780px;margin:0;color:#e3d9c6;font-size:17px}
.crumbs{font-size:13px;color:#cfc4ae}.crumbs a{color:#cfc4ae}
section{padding:56px 0}section.alt{background:#efe8d8;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
section h2{font-size:30px;margin-bottom:8px}.sec-sub{color:var(--dim);max-width:760px;margin:0 0 28px}
.grid{display:grid;gap:18px}.g2{grid-template-columns:repeat(auto-fit,minmax(320px,1fr))}.g3{grid-template-columns:repeat(auto-fit,minmax(250px,1fr))}.g4{grid-template-columns:repeat(auto-fit,minmax(210px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px;display:block;color:inherit;text-decoration:none}
a.card{transition:.15s}a.card:hover{border-color:var(--acc);box-shadow:0 6px 20px rgba(60,40,20,.08);color:inherit;transform:translateY(-2px)}
.card h3{font-size:21px;margin-bottom:6px}.card p{margin:6px 0 0;color:var(--dim);font-size:15px}
.card .meta{font-size:13px;color:var(--dim);margin-bottom:8px;letter-spacing:.03em;text-transform:uppercase}
.card .big{font:600 30px/1.1 Georgia,serif;color:var(--acc)}
.card.todo{background:transparent;border-style:dashed}
.pill{display:inline-block;font-size:12px;padding:2px 9px;border-radius:99px;background:var(--soft);color:var(--dim);margin:3px 4px 0 0;text-decoration:none}
.pill.g{background:#dfeae4;color:var(--green)}.pill.r{background:#f1ddd6;color:var(--acc)}a.pill:hover{text-decoration:underline}
.route{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:0;counter-reset:st}
.route .st{position:relative;padding:26px 22px 0 0;border-top:3px solid var(--acc)}
.route .st::before{content:"";position:absolute;top:-9px;left:0;width:15px;height:15px;border-radius:50%;background:var(--bg);border:3px solid var(--acc)}
section.alt .route .st::before{background:#efe8d8}
.route .yr{font:600 22px Georgia,serif;color:var(--acc)}.route h3{font-size:19px;margin:4px 0}.route p{margin:4px 0 0;font-size:14.5px;color:var(--dim)}
.line{position:relative;margin:0;padding:0;list-style:none}
.line::before{content:"";position:absolute;left:19px;top:8px;bottom:8px;width:2px;background:var(--line)}
.line li{position:relative;padding:0 0 22px 58px}
.line .n{position:absolute;left:0;top:0;width:40px;height:40px;border-radius:50%;background:var(--card);border:2px solid var(--acc);color:var(--acc);font:600 16px/36px Georgia,serif;text-align:center}
.line .nm{font:600 20px/1.3 Georgia,serif}.line .yr{color:var(--dim);font-size:14px;margin-left:8px;white-space:nowrap}
.line .pl{font-size:14px;color:var(--green);margin-top:2px}.line .nt{font-size:15px;color:#4a453c;margin:6px 0 4px;max-width:820px}
.line li.hyp .n{border-style:dashed;color:var(--dim);border-color:var(--dim)}.line li.hyp .nm{color:#4a453c}
.line li.gap{padding-bottom:14px}.line li.gap .n{border:none;background:none;color:var(--dim);font-size:22px}.line li.gap .nt{font-style:italic;color:var(--dim);margin-top:8px}
.line.compact li{padding-bottom:14px}.line.compact .nm{font-size:18px}
table.t{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;font-size:15px}
table.t th{text-align:left;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--dim);background:#f1e9d8;padding:10px 12px;border-bottom:1px solid var(--line);white-space:nowrap}
table.t th[data-k]{cursor:pointer}table.t th[data-k]:hover{color:var(--acc)}
table.t td{padding:9px 12px;border-bottom:1px solid #ece3d0;vertical-align:top}table.t tr:last-child td{border-bottom:none}
table.t td.num,table.t th.num{text-align:right;font-variant-numeric:tabular-nums}
table.t tbody tr:hover td{background:#faf5ea}
.tw{overflow-x:auto;border-radius:12px}
.tools{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 14px;align-items:center}
.tools input,.tools select{background:var(--card);color:var(--tx);border:1px solid var(--line);border-radius:9px;padding:10px 13px;font-size:15px;max-width:100%;min-width:0}
.tools input{flex:1;min-width:220px}.tools .cnt{color:var(--dim);font-size:14px}
.bar{display:grid;grid-template-columns:150px 1fr 48px;gap:10px;align-items:center;font-size:14.5px;margin:5px 0}
.bar i{display:block;height:12px;border-radius:3px;background:var(--acc);opacity:.85}.bar span:last-child{text-align:right;color:var(--dim);font-variant-numeric:tabular-nums}
.note{background:#fbf3dc;border:1px solid #ecd9a4;border-radius:12px;padding:14px 18px;font-size:15px;margin:0 0 22px}
.q{color:#a8791c;cursor:help}
.prose{max-width:800px}.prose p{margin:0 0 14px}.prose h2{margin:34px 0 10px;font-size:26px}.prose ul{padding-left:22px;margin:0 0 14px}.prose li{margin:5px 0}
footer{background:#23201b;color:#bfb49f;padding:34px 0;font-size:14px}footer a{color:#e3d9c6}
footer .fg{display:flex;gap:30px;flex-wrap:wrap;justify-content:space-between}
footer .legal{margin-top:18px;padding-top:14px;border-top:1px solid #3a352d;font-size:13px;color:#a99f8b}
.cform{display:grid;gap:14px;max-width:640px}.cform label{display:grid;gap:5px;font-weight:600;font-size:15px}
.cform input,.cform select,.cform textarea{font:inherit;padding:9px 11px;border:1px solid var(--line);border-radius:7px;background:#fff;color:var(--tx)}
.cform textarea{min-height:170px;resize:vertical}.cform .chk{display:flex;gap:9px;align-items:flex-start;font-weight:400}.cform .chk input{margin-top:5px}
.cform .hp{position:absolute;left:-5000px;width:1px;height:1px;overflow:hidden}.cmsg{padding:12px 14px;border-radius:8px;margin:0 0 16px}.cmsg.ok{background:#e3efe9;color:#1f4a3d}.cmsg.err{background:#f6e1dc;color:#6e2618}
.cform button{justify-self:start;font:600 15px/1 inherit;padding:11px 20px;border:0;border-radius:8px;background:var(--acc);color:#fff;cursor:pointer}
.layout{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:40px}
@media(max-width:900px){.layout{grid-template-columns:1fr;gap:20px}}
.box{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:16px}
.box h3{font:600 12px system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:var(--dim);margin-bottom:8px}
.box ul{list-style:none;margin:0;padding:0}.box li{padding:5px 0;border-bottom:1px dotted var(--line);font-size:15px}.box li:last-child{border:0}
.yr{color:var(--dim);font-size:13.5px;white-space:nowrap}
table.facts td.d{white-space:nowrap;width:1%;font-family:Georgia,serif}.facts .ev{font-weight:600}.facts .pl{color:var(--dim);font-size:14px}
.cite{margin-top:6px;font-size:14px;color:#4a453c;background:#f3ecdc;border-left:3px solid var(--acc);padding:6px 10px;border-radius:0 6px 6px 0}
.cite q{font-style:italic;quotes:"«" "»"}.cite a{white-space:nowrap;font-weight:600}
.phead .aka{font-size:14.5px;color:#cfc4ae;margin-top:6px}
ul.hist{list-style:none;padding:0;margin:0 0 18px;border-left:2px solid var(--line)}
ul.hist li{position:relative;padding:0 0 12px 22px;margin:0;overflow-wrap:anywhere}
ul.hist li::before{content:"";position:absolute;left:-6px;top:9px;width:10px;height:10px;border-radius:50%;background:var(--acc)}
.essay p{text-align:justify;hyphens:auto}.essay h3{font-size:21px;margin:26px 0 10px}sup.fn{font-size:.72em;line-height:0;margin-left:1px}sup.fn a{text-decoration:none}.essay-src{font-size:14.5px;color:var(--dim);padding-left:24px}.essay-src li{margin:4px 0;overflow-wrap:anywhere}.essay-src li:target{background:#fbf3dc}
.hist-wrap{max-width:900px}.hist-wrap h3{font-size:21px;margin:26px 0 12px}.hist-wrap a{overflow-wrap:anywhere}
@media(max-width:640px){body{font-size:15.5px}.wrap{padding:0 16px}.hero{padding:40px 0 36px}section{padding:38px 0}.bar{grid-template-columns:110px 1fr 40px}.hide-s{display:none}}
"""

def yr(s):
    m = re.search(r"\d{4}", s or "")
    return m.group(0) if m else ""
def years(p):
    if p.get("researcher"): return "исследователь"
    a, b = yr(p["birt"]), yr(p["deat"])
    return f"{a}–{b}" if a and b else f"р. {a}" if a else f"ум. {b}" if b else ""
def full_name(p):
    if p.get("living"): return p["name"]
    if p.get("givn") and p["givn"].split()[-1] == p["last"]: return p["givn"]
    return (p["givn"] + " " + p["last"]).strip() if p.get("givn") else p["name"]
def num(n):
    return f"{n:,}".replace(",", " ")
def plural(n, one, few, many):
    """Согласование с числом: 1 фамилия, 2 фамилии, 5 фамилий."""
    n = abs(int(n)) % 100
    if 11 <= n <= 14: return many
    return one if n % 10 == 1 else few if 2 <= n % 10 <= 4 else many
def src_tags(p, limit=99):
    out = []
    for s, u in list(zip(p["srcs"], p["srcu"]))[:limit]:
        out.append(f'<a class="pill r" href="{E(u)}" target="_blank" rel="noopener" title="Открыть скан">{E(s)} ↗</a>' if u
                   else f'<span class="pill">{E(s)}</span>')
    return "".join(out)
def first_sentences(t, n=2, cap=330):
    parts = re.split(r"(?<=[.!?»])\s+(?=[А-ЯЁA-Z«])", (t or "").strip())
    out = " ".join(parts[:n])
    return out if len(out) <= cap else out[:cap].rsplit(" ", 1)[0] + "…"

def page(root, active, title, body, script=""):
    upd = datetime.date.today().strftime("%d.%m.%Y")
    return f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="Генеалогическое исследование Дениса Осышного: род Осышных и населённые пункты, где жили его предки. Ревизские сказки, метрические книги, ссылки на источники.">
<link rel="stylesheet" href="{root}assets/site.css">
</head><body>
{nav(root, active)}
<main id="main">
{body}
</main>
<footer><div class="wrap fg">
<div><b style="color:#fff;font-family:Georgia,serif;font-size:17px">{SITE_NAME}</b><br>Генеалогическое исследование Дениса Осышного.<br>Обновлено {upd}.</div>
<div><a href="{root}sources/">Источники</a> · <a href="{root}about/">Об исследовании</a> · <a href="{root}osyshnye-v7.ged" download>GEDCOM 7.0</a><br>
Каждый факт на сайте опирается на документ. Нашли ошибку или родственника — <a href="{root}contact/">напишите исследователю</a>.</div>
</div>
<div class="wrap legal">{LEGAL}</div></footer>
{script}
</body></html>"""

def direct_line(people):
    P = {p["id"]: p for p in people}
    start = next((p for p in people if p.get("researcher")), None)
    chain, cur = [], start
    while cur:
        chain.append(cur)
        cur = P.get(cur["parents"][0]) if cur["parents"] else None
    return chain[::-1]

# (заголовок, регион, фамилии, ключ страницы, ветви древа)
BACKLOG = [
    ("с. Салтово", "Старополтавский район Волгоградской области", "Зюба, Шпак", "saltovo", ["Зюба", "Шпак"]),
    ("с. Красный Яр", "Старополтавский район Волгоградской области", "Пономаревы, Новиковы", "krasny-yar", ["Пономаревы", "Новиковы"]),
    ("д. Щегловка", "Навлинский район Брянской области", "Толчановы, Бочаровы", "shcheglovka", ["Толчановы"]),
    ("ст. Гиагинская", "Республика Адыгея", "Маложиленко", "giaginskaya", ["Маложиленко"]),
    ("с. Константиновское", "Александровский уезд Екатеринославской губернии", "Осычные, ушедшие из Краснополья в 1841 году", "konstantinovskoe", []),
    ("с. Рясное и д. Закобылье", "Сумской слободской полк, ныне Сумская область", "ранняя история края, до 1720 года", "ryasnoe-zakobylye", []),
]
# Исследованные места в блоке «Связанные места» на /places/ (страницы у них свои, не из BACKLOG)
RELATED_MAIN = [
    ("Слобода Краснополье", "Ахтырский уезд Харьковской губернии, ныне Сумская область", "родина рода: Осычные в ревизиях 1782–1850 годов, присяга сотни 1762 года", "krasnopolye"),
    ("Краснянка (Слобода Красная)", "Новоузенский уезд Самарской губернии, ныне Ершовский район Саратовской области", "Осычные после переселения 1837 года, ревизия 1858 года, метрические книги 1841–1918", "krasnyanka"),
]
import essays
PLACES_MD = Path(__file__).resolve().parent / "data" / "places"

def md_inline(s):
    s = E(s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)            # ссылки на внутренние файлы — просто текст
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\"=>])(https?://[^\s<)]+)", r'<a href="\1" target="_blank" rel="noopener">\1</a>', s)
    return s.replace("[проект", "[документы исследования")

def history_html(key):
    """Историческая справка из tools/data/places/<key>.md -> (заголовок, подзаголовок, html)."""
    f = PLACES_MD / f"{key}.md"
    if not f.exists(): return "", "", ""
    lines = f.read_text(encoding="utf-8").split("\n")
    title, sub = lines[0].lstrip("# ").strip(), ""
    m = re.match(r"(.+?)\s*\((.+)\)\s*$", title)
    if m and " — " not in title: title, sub = m.group(1), m.group(2)
    title = re.sub(r"\s+—\s+краткая справка$", "", title)
    out, skip, in_ul = [], False, False
    def close():
        nonlocal in_ul
        if in_ul: out.append("</ul>"); in_ul = False
    for ln in lines[1:]:
        if ln.startswith("## "):
            close(); skip = "не для публикации" in ln
            if not skip: out.append(f"<h3>{md_inline(ln[3:])}</h3>")
            continue
        if skip or not ln.strip(): 
            if not ln.strip(): close()
            continue
        ln = re.sub(r"^(Краткая историческая справка\.\s*)?Подготовлено \d\d\.\d\d\.\d{4}[^.]*\.\s*(У каждого факта указан источник;[^.]*\.\s*)?", "", ln).strip()
        if not ln or "Claude" in ln: continue
        if ln.startswith("- "):
            if not in_ul: out.append('<ul class="hist">'); in_ul = True
            out.append(f"<li>{md_inline(ln[2:])}</li>")
        else:
            close(); out.append(f"<p>{md_inline(ln)}</p>")
    close()
    return title, sub, "\n".join(out)

def history_section(key, alt=False):
    _, _, h = history_html(key)
    if not h: return ""
    return f"""<section{' class="alt"' if alt else ''} id="history"><div class="wrap"><h2>История</h2>
<p class="sec-sub">Краткая справка. У каждого факта указан источник; пометка «документы исследования» означает ревизии, справки ЗАГС и семейные записи проекта.</p>
<div class="prose hist-wrap">{h}</div></div></section>"""
IDX_DATA = Path(__file__).parent / "data" / "indexes"
# Источник из выгрузки базы → опубликованный поимённый индекс (папка, коды файлов).
SRC_INDEX = {"S-1782": ("krasnopolye", "rs1782"), "S-1795": ("krasnopolye", "rs1795"), "S-1811": ("krasnopolye", "rs1811"),
             "S-1816": ("krasnopolye", "rs1816"), "S-1835": ("krasnopolye", "rs1835"), "S-1850": ("krasnopolye", "rs1850"),
             "S-1744": ("krasnopolye", "rs1744"), "S-1858К": ("krasnyanka", "rs1858"), "S-1844МК": ("krasnyanka", "mk1844"), "S-1853МК": ("krasnyanka", "mk1853")}

def _idx_rows(folder, code):
    n = 0
    for f in sorted((IDX_DATA / folder).glob(f"{code}*.tsv")):
        if f.stem == code or (f.stem.startswith(code + "_") and len(f.stem) == len(code) + 2):
            n += max(0, sum(1 for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip()) - 1)
    return n

def link_sources_to_indexes(sources):
    """Состояние разбора в выгрузке базы отстаёт от сайта: если документ уже опубликован поимённым индексом,
    пишем это в «Состояние» и даём ссылку на индекс, чтобы таблицы источников не спорили со страницей индексов."""
    have = {s["id"] for s in sources}
    if "S-1858" not in have and (IDX_DATA / "krasnopolye" / "rs1858.tsv").exists():
        sources.insert(next((i for i, s in enumerate(sources) if s["id"] == "S-1858К"), len(sources)),
                       {"id": "S-1858", "type": "РС, 10-я ревизия", "year": 1858, "place": "сл. Краснополье",
                        "cipher": "ГАХО, ф. 31, оп. 141, д. 412; FS 102225740", "desc": "Слобода и хутора", "status": "", "n": 0})
        SRC_INDEX["S-1858"] = ("krasnopolye", "rs1858")
    # Документы, разобранные после последней выгрузки базы (12.12.2026): перепись 1732, РС 1744, МК 1776–1799.
    for s in sources:
        if s["id"] == "S-1744":
            s["place"] = "Сумской слободской полк, Краснопольская сотня"
            s["desc"] = ("Краснопольская сотня — фото 448–487: г. Краснополье, сёла Вышняя Сыроватка, Самотоевка, Осоевка, Тимофеевка. "
                         "Во дворе 8 города — Трофим Федоров сын Осычъный, 80 лет, с сыновьями Павлом и Никифором")
    extra = []
    if "S-1732" not in have and (IDX_DATA / "krasnopolye" / "perepis1732.tsv").exists():
        extra.append((0, {"id": "S-1732", "type": "Подворная перепись Сумского полка (майор М. Хрущов)", "year": 1732, "place": "г. Краснополье",
                          "cipher": "ЦДИАК Украины, ф. 380, оп. 2, д. 7, лл. 1000–1036 (Wikimedia Commons)",
                          "desc": "Разобран весь город (1050 строк), в том числе двор Трофима Федорова с сыновьями Лазарем, Данилой, Никифором и Павлом (л. 1019 об.)", "status": "", "n": 0}))
        SRC_INDEX["S-1732"] = ("krasnopolye", "perepis1732")
    if "S-МК1776" not in have and (IDX_DATA / "krasnopolye" / "mk1776.tsv").exists():
        i = next((i for i, s in enumerate(sources) if s["id"] == "S-1782"), len(sources))
        extra.append((i, {"id": "S-МК1776", "type": "Метрические книги Успенской церкви", "year": "1776–1799", "place": "сл. Краснополье",
                          "cipher": "ГАСО, ф. 78, оп. 1, д. 1; FS 007804449, кадры 250–461", "desc": "Рождения, браки, смерти; 1781 и 1790 годов на плёнке нет",
                          "status": "", "n": 0}))
        SRC_INDEX["S-МК1776"] = ("krasnopolye", "mk1776")
    for i, x in sorted(extra, key=lambda t: -t[0]):
        sources.insert(i, x)
    for s in sources:
        if "research/" in (s["status"] or ""):   # путь в закрытом репозитории на сайте ничего не даёт
            s["status"] = re.sub(r";?\s*индекс\s*[—-]\s*research/\S*", "", s["status"]).strip()
            if s["id"] == "S-1762": s["idx"] = "places/krasnopolye/sotnya-1762/"
        s["status"] = re.sub(r"(\d+) имён", lambda m: f"{num(int(m.group(1)))} {plural(int(m.group(1)), 'имя', 'имени', 'имён')}", s["status"] or "")
        if s["id"] not in SRC_INDEX: continue
        folder, code = SRC_INDEX[s["id"]]
        n = _idx_rows(folder, code)
        if not n: continue
        s["idx"] = f"places/{folder}/index/{code}/"
        part = s["id"] == "S-1732"
        s["status"] = (f"{'разобран один лист' if part else 'проиндексирована полностью'}: поимённый индекс, {num(n)} {plural(n, 'запись', 'записи', 'записей')}"
                       + (" (Краснополье; сёла сотни — на их страницах)" if s["id"] == "S-1744" else ""))
        if s["desc"].startswith("Индексирована ранее"): s["desc"] = "Поимённый индекс опубликован на сайте"

FAMILY_SURNAMES = ["Осычный", "Осичной", "Тарасенко", "Дзюбан", "Голиченко"]

def build(trees, SITE, TREES_DIR):
    SITE = Path(SITE)
    tname = "Осышные" if "Осышные" in trees else list(trees)[0]
    T = trees[tname]; people = T["people"]
    D = json.loads(DATA.read_text(encoding="utf-8"))
    import build_families
    FM = build_families.family_map()
    for h_ in D["households"]: h_.append(FM.get(h_[10], ""))   # h[11] — код семьи для ссылки на древо
    for s_ in D["sources"]:   # служебные пометки о том, кто индексировал, на сайт не выводим
        for f_ in ("status", "desc"): s_[f_] = re.sub(r"\s*\([^)]*Claude[^)]*\)|\s*\(Денис \+ Claude\)", "", s_[f_] or "")
    tot = D["totals"]; PL = D["places"]
    link_sources_to_indexes(D["sources"])
    chain = direct_line(people)
    kp = PL["сл. Краснополье"]
    hh_sar = sum(1 for h in D["households"] if h[8].startswith("Сарат"))
    hh_ek = sum(1 for h in D["households"] if h[8].startswith("Екат"))
    n_sar = sum(p["sar"] for p in PL.values()); n_ek = sum(p["ekat"] for p in PL.values())
    kr_people = [p for p in people if "Краснянка" in (p["place"] or "")]
    branches = {}
    for p in people: branches.setdefault(p["branch"], []).append(p)

    def write(rel, text):
        f = SITE / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text, encoding="utf-8")
        print(f"OK: {f} ({f.stat().st_size} bytes)")
    write("assets/site.css", CSS)
    RES = build_residents.build(write, page, D)   # «Жители по документам» по каждому НП: {ключ НП: число записей}

    def line_html(root, compact):
        li = []
        for i, p in enumerate(chain, 1):
            nt = "" if compact else f'<div class="nt">{E(first_sentences(p["note"]))}</div>'
            pl = f'<div class="pl">{E(p["place"].replace(" / ", " · "))}</div>' if p["place"] else ""
            li.append(f'<li><span class="n">{i}</span><span class="nm">{E(full_name(p))}</span><span class="yr">{E(years(p))}</span>'
                      f'{pl}{nt}<div>{src_tags(p, 2 if compact else 99)}</div></li>')
        # Вероятные ранние поколения (не доказаны): Федор → Трофим Федорович; связь Трофима с Никифором, отцом Гаврилы, не установлена.
        tro = next((p for p in people if (p.get("givn") or "") == "Трофим Федорович"), None)
        pre = []
        if tro and chain:
            fed = next((p for p in people if p["id"] in tro["parents"]), None)
            for p, why in ((fed, "известен по отчеству сына"), (tro, "ревизия 1744 г., вероятно и перепись 1732 г.")):
                if not p: continue
                nt = "" if compact else f'<div class="nt">{E(first_sentences(p["note"], 1))}</div>'
                pre.append(f'<li class="hyp"><span class="n">?</span><span class="nm">{E(full_name(p))}</span><span class="yr">{E(years(p))}</span>'
                           f'<div class="pl">Краснополье · {why}</div>{nt}<div>{src_tags(p, 2 if compact else 99)}</div></li>')
            pre.append('<li class="gap"><span class="n">⋮</span><div class="nt">Не доказано: тот ли Никифор, отец Гаврилы, — Никифор Трофимович (ок. 1722), сын Трофима. '
                       'Другого Никифора Осичного подходящего возраста в документах нет, но прямой записи о родстве тоже нет.</div></li>')
        return f'<ol class="line{" compact" if compact else ""}">' + "".join(pre) + "".join(li) + "</ol>"

    # ---------- Главная
    place_cards = f"""
<a class="card" href="places/krasnopolye/"><div class="meta">Харьковская губерния · Ахтырский уезд</div><h3>Слобода Краснополье</h3>
<div class="big">{num(kp['n'])}</div><p>{plural(kp['n'], 'житель', 'жителя', 'жителей')} и {kp['hh']} {plural(kp['hh'], 'двор', 'двора', 'дворов')} по 9-й ревизии 1850 года. Здесь Осычные прослежены по восьми ревизиям, с 1744 года.</p></a>
<a class="card" href="places/krasnopolye/#okruga"><div class="meta">Округа Краснополья</div><h3>Самотоевка, Чернетчина, Злодеевка, хутора</h3>
<div class="big">{num(tot['rs1850'] - kp['n'])}</div><p>{plural(tot['rs1850'] - kp['n'], 'житель', 'жителя', 'жителей')} в той же ревизской сказке 1850 года: соседние слободы, деревни и хутора.</p></a>
<a class="card" href="places/krasnyanka/"><div class="meta">Самарская губерния · Новоузенский уезд</div><h3>Краснянка (Слобода Красная)</h3>
<div class="big">с 1837</div><p>Сюда семья переселилась из Краснополья. Ревизия 1858 года, метрические книги 1841–1918.</p></a>
<a class="card" href="places/munino/"><div class="meta">Саратовская область · Фёдоровский район</div><h3>Село Мунино</h3>
<div class="big">с 1982</div><p>Здесь жила семья Петра Ефимовича Осышного. У села есть свой сайт munino.ru, его тоже ведёт Денис.</p></a>"""
    home = f"""
<div class="hero"><div class="wrap">
<div class="kicker">Генеалогическое исследование Дениса Осышного</div>
<h1>{HOME_H1}</h1>
<p class="lead">Жители сёл Слобожанщины и Заволжья по ревизиям, переписям и метрическим книгам, по строке на человека, со ссылкой на скан. Среди них род Осышных: {len(chain)} поколений от Краснополья до саратовского Заволжья.</p>
<div class="btns"><a class="btn p" href="places/#residents">Жители по сёлам</a><a class="btn s" href="tree/">Древо рода</a><a class="btn s" href="places/">Населённые пункты</a><a class="btn s" href="persons/">Найти человека</a></div>
<div class="stats">
<div><b>{len(chain)}</b><span>поколений прямой линии</span></div>
<div><b>{len(people)}</b><span>{plural(len(people), 'человек', 'человека', 'человек')} в древе рода</span></div>
<div><b>{num(tot['persons'])}</b><span>жителей в базе</span></div>
<div><b>{tot['households']}</b><span>дворов ревизии 1850 г.</span></div>
<div><b>{tot['surnames']}</b><span>{plural(tot['surnames'], 'фамилия', 'фамилии', 'фамилий')}</span></div>
</div></div></div>

<section><div class="wrap"><h2>Путь рода</h2>
<p class="sec-sub">Фамилия в документах менялась: Осичной, Осичный, Осычный, Осишный и, наконец, Осышный.</p>
<div class="route">
<div class="st"><div class="yr">1732–1837</div><h3>Слобода Краснополье</h3><p>Краснопольская сотня Сумского полка, позже Ахтырский уезд Харьковской губернии. Самый ранний Осычный в документах — Трофим Федоров сын Осычъный, 80 лет, с сыновьями Павлом и Никифором (<a href="places/krasnopolye/index/rs1744/?q=Трофим">ревизия 1744 года</a>); вероятно, его же двор записан в <a href="places/krasnopolye/index/perepis1732/?q=Трофим">переписи 1732 года</a>. Гаврило Никифорович — глава двора в ревизиях 1782–1835 годов; его отец Никифор известен по отчеству. Сын ли это Трофима, пока не доказано.</p></div>
<div class="st"><div class="yr">1837</div><h3>Переселение</h3><p>Семья Филиппа Ивановича «вышла на переселение в Саратовскую губернию». Такая помета в ревизии 1850 года стоит у {hh_sar} дворов Краснополья.</p></div>
<div class="st"><div class="yr">1837–1920-е</div><h3>Краснянка</h3><p>Новоузенский уезд, с 1851 года Самарской губернии. В ревизии 1858 года семья записана под фамилией Осишный.</p></div>
<div class="st"><div class="yr">XX–XXI век</div><h3>Заволжье и Саратов</h3><p>Чёрная Падина, <a href="places/munino/">Мунино</a>, Саратов. Родословная 2006 года, справки ЗАГС и семейная переписка.</p></div>
</div>
<div class="btns" style="margin-top:18px"><a class="btn l" href="chronicle/">Хроника: годы рода и события эпохи</a></div></div></section>

<section class="alt"><div class="wrap"><h2>Прямая линия</h2>
<p class="sec-sub">От Трофима Федоровича (вероятно) и Никифора до составителя древа. Знаком «?» отмечены поколения, связь которых с линией ещё не доказана. Ссылки ведут на сканы.</p>
{line_html("", True)}
<div class="btns" style="margin-top:8px"><a class="btn l" href="rod/">Подробно о роде и ветвях</a><a class="btn l" href="people/">Справочник всех персон</a></div>
</div></section>

<section><div class="wrap"><h2>Населённые пункты</h2>
<p class="sec-sub">Исследуем не одну семью, а село целиком: кто жил рядом, какие были дворы, куда уходили переселенцы.</p>
<div class="grid g4">{place_cards}</div>
<h3 style="margin:34px 0 14px;font-size:21px">Связанные места и следующие на очереди</h3>
<div class="grid g4">{"".join(f'<a class="card todo" href="places/{k}/"><h3 style="font-size:18px">{E(a)}</h3><p>{E(b)}</p><p>{E(c)}</p></a>' for a, b, c, k, _ in BACKLOG)}</div>
</div></section>

<section class="alt"><div class="wrap"><h2>Как ведётся исследование</h2>
<p class="sec-sub">Правила, которые не нарушаются.</p>
<div class="grid g4">
<div class="card"><h3>Источник у каждого факта</h3><p>Человек или дата без документа в древо не попадают. У записи указаны архив, шифр, номер семьи и кадр.</p></div>
<div class="card"><h3>Только оригиналы</h3><p>Работа идёт по сканам полного разрешения. Индексы и чужие росписи служат только подсказкой.</p></div>
<div class="card"><h3>Спорное помечено</h3><p>Неуверенное чтение отмечено знаком вопроса и сверяется по соседним ревизиям. Недоказанные тождества не объединяются.</p></div>
<div class="card"><h3>Всё село, а не одна линия</h3><p>Ревизия 1850 года по Краснополью и округе внесена в базу полностью: {num(tot['rs1850'])} записей.</p></div>
</div>
<div class="btns" style="margin-top:24px"><a class="btn l" href="sources/">Список источников</a><a class="btn l" href="about/">Об исследовании</a></div>
</div></section>"""
    write("index.html", page("", "home", f"{SITE_NAME} — генеалогическое исследование Дениса Осышного", home))

    # ---------- Род
    bcards = []
    for b, ps in sorted(branches.items(), key=lambda x: -len(x[1])):
        ys = sorted(int(yr(p["birt"])) for p in ps if yr(p["birt"]))
        pls = sorted({x for p in ps for x in (p["place"] or "").split(" / ") if x})
        if b == 'прочее' and all(p.get('living') for p in ps): continue
        bcards.append(f'<a class="card" href="../people/?br={urllib.parse.quote(b)}"><div class="meta">{len(ps)} чел.{f" · {ys[0]}–{ys[-1]}" if ys else ""}</div>'
                      f'<h3>{E(b)}</h3><p>{E(", ".join(pls)) if pls else "места уточняются"}</p></a>')
    rod = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / Род</div>
<h1>Род Осышных</h1><p>Прямая мужская линия из {len(chain)} поколений и примыкающие ветви. В древе {len(people)} {plural(len(people), 'персона', 'персоны', 'персон')}, у каждой указаны источники.</p></div></div>
<section><div class="wrap"><h2>Прямая линия</h2><p class="sec-sub">Годы рождения до 1860 года рассчитаны по возрасту в ревизских сказках.</p>
{line_html("../", False)}
<div class="btns"><a class="btn l" href="../tree/">Смотреть на древе</a><a class="btn l" href="../people/">Все персоны</a><a class="btn l" href="../chronicle/">Хроника рода и эпохи</a></div></div></section>
<section class="alt"><div class="wrap"><h2>Ветви</h2><p class="sec-sub">Семьи, породнившиеся с Осышными. Карточка открывает справочник с отбором по ветви.</p>
<div class="grid g4">{"".join(bcards)}</div></div></section>
<section><div class="wrap"><h2>Открытые вопросы</h2><p class="sec-sub">Что ещё не доказано документом. Здесь нужна помощь архивов и родственников.</p>
<div class="grid g2">
<div class="card"><h3>Константин и Ефим</h3><p>Константин Кондратович (около 1857) записан в ревизии 1858 года в Краснянке. Прямого документа, который называет его отцом Ефима (1889), пока нет: нужна метрическая запись о рождении Ефима.</p></div>
<div class="card"><h3>Жена Кондрата</h3><p>В ревизии 1858 года имя жены Кондрата Филипповича читается неуверенно: Ксения или Домна. Проверяется по метрическим книгам Краснянки.</p></div>
<div class="card"><h3>Двор Трофима Федорова, 1732 и 1744</h3><p>В ревизии 1744 года в городе Краснополье записан «Трофим Федоров сын Осычъный», 80 лет, с сыновьями Павлом (30) и Никифором (20) (РГАДА, ф. 350, оп. 2, д. 3459а, фото 465, двор 8; <a href="../places/krasnopolye/index/rs1744/?q=Осыч">индекс РС 1744</a>). Прежнее чтение фамилии «Осѣченко» было ошибкой; «Осычъный» подтвердили генеалоги. В переписи 1732 года среди казацких подпомощников города записан «Трафим Федоров», 50 лет, с детьми Лазарем 20, Данилой 18, Никифором 18 и Павлом 10, фамилия не указана (ЦДИАК Украины, ф. 380, оп. 2, д. 7, л. 1019 об.; <a href="../places/krasnopolye/index/perepis1732/?q=Трофим">индекс переписи</a>, <a href="https://commons.wikimedia.org/w/index.php?title=File:Cdiak_380_2_7_2.pdf&amp;page=992" target="_blank" rel="noopener">скан ↗</a>). Это, вероятно, тот же двор: совпадают место, имя и отчество главы и сыновья Павел и Никифор, а Лазарь Осичной есть в списке сотни 1762 года. Но возрасты не сходятся (Трофиму 50 лет в 1732 году и 80 в 1744-м), поэтому тождество не доказано. Годы рождения сыновей (около 1714 и 1722) совпадают во всех трёх документах — 1732, 1744 и 1782 годов, если в 1732 году писарь переставил Павла и Никифора. А возраст стариков в ревизии 1744 года по городу завышен: 80 лет и старше там 3,3 % жителей, в переписи 1732 года — 0,4 %. Поэтому год рождения Трофима принят около 1682-го, хотя точно он неизвестен (между 1664 и 1682).</p></div>
<div class="card"><h3>Присяга 1762 года и Никифор Трофимов</h3><p>В именном списке Краснопольской сотни записан казак «Никифоръ Осичной» (ЦДИАК, ф. 51, оп. 1, д. 2302, л. 121). В ревизии 1782 года в слободе живёт Никифор Трофимов Осичной, 60 лет, тот самый сын Трофима из ревизии 1744 года (сем. 107), с сыновьями Осипом и Ефимом; рядом дворы Василия, Михайла, Трофима и Михайла меньшого Никифоровых (<a href="../places/krasnopolye/index/rs1782/?q=Осич">индекс РС 1782</a>). Гаврило Никифоров живёт отдельным двором (сем. 291) в другой части сказки. Отец ли Гаврилы Никифор Трофимов, не установлено: другого Никифора Осичного подходящего возраста в известных документах нет, но прямой записи тоже нет. Проверить можно по ревизии 1763 года, если она найдётся. В сотне названо 1542 человека, среди них ещё трое Осичных, двое Тарасенко и двое Голиченко. <a href="https://disk.yandex.ru/d/eqdD-JMGducwhQ/110303759_00126.jpg" target="_blank" rel="noopener">Скан листа ↗</a> · <a href="../places/krasnopolye/sotnya-1762/">Весь список сотни</a></p></div>
<div class="card"><h3>Ветвь Павла Трофимова</h3><p>Павел Трофимов Осичной, 67 лет, в ревизии 1782 года живёт с сыном Иваном (сем. 244) и умер 1 марта 1783 года (метрическая книга Успенской церкви, <a href="../places/krasnopolye/index/mk1776/?q=Павел Трофимов">индекс МК 1776–1799</a>). 26 октября 1790 года у Ивана Павлова сына Осичного родился сын Дмитрий: запись № 73, кадр 7, левая страница метрической книги Успенской церкви 1790 года (<a href="https://www.familysearch.org/ark:/61903/3:1:3QHV-7Q1C-W329-P" target="_blank" rel="noopener">FamilySearch ↗</a>; имя «Иван» вписано над строкой). Это сходится с ревизией 1811 года: у Ивана Павлова, 49 лет, сын Дмитрий, 21 год, и внук Петр (сем. 197). Для 1790 года это одна найденная запись, а не разбор всей книги.</p></div>
<div class="card"><h3>Другие Осычные Краснополья</h3><p>В ревизии 1782 года есть ещё двор Данила Осычного, 52 лет, записанного без отчества (сем. 252); к Трофиму эта ветвь пока не привязана. В ревизии 1850 года в слободе семь дворов с этой фамилией. Их родство с линией Гаврилы Никифоровича устанавливается по <a href="../places/indexes/#krasnopolye">поимённым индексам</a> ревизий 1782–1858 годов и метрических книг 1776–1799 годов.</p></div>
<div class="card"><h3>Осычные в метрических книгах 1876–1901 годов</h3><p>В метрических книгах Краснополья 1876–1901 годов одна и та же семья пишется то Осычный или Осичный, то Осыка: Прокопий Николаев, Федор Прокопиев, Василий и Семен Иосифовы встречаются в обоих написаниях. Прокопий Николаев (около 1844 года рождения, в ревизии 1858 года сын Николая) овдовел в октябре 1876 года и 10 ноября того же года женился вторично на Ирине Ивановой (<a href="../places/krasnopolye/index/mk1876/?q=Осы">МК 1876</a>); у них в 1878 году родился сын Марк (<a href="../places/krasnopolye/index/mk1878/?q=Осы">МК 1878</a>). Его сын Федор Прокопиев женился в 1889 году на Пелагии Емельяновой (<a href="../places/krasnopolye/index/mk1889/?q=Осы">МК 1889</a>); их дети родились в 1891–1900 годах, дочь Александра умерла в феврале 1901 года (<a href="../places/krasnopolye/index/mk1901/?q=Осы">МК 1901</a>). Федор Димитриев женился в 1888 году на Елене Ивановой Супруновой (<a href="../places/krasnopolye/index/mk1888/?q=Осы">МК 1888</a>); Нестор Димитриев, вероятно его брат, крестил детей в 1892–1900 годах. Ещё одна ветвь — братья Василий, Семен и Павел Иосифовы, их дети родились в 1887–1900 годах. Родство между этими семьями выведено только по отчествам и пока не доказано. Книги 1883–1886 и 1893–1894 годов, а также браки и смерти 1896–1900 годов не найдены, поэтому сведения неполные. Все упоминания собраны в <a href="../places/indexes/#krasnopolye">поимённых индексах метрических книг</a>.</p></div>
</div></div></section>"""
    write("rod/index.html", page("../", "rod", "Род Осышных — прямая линия и ветви", rod))

    # ---------- Населённые пункты
    rows = "".join(f'<tr><td>{E(k)}</td><td class="num">{num(v["n"])}</td><td class="num">{num(v["m"])}</td><td class="num">{num(v["f"])}</td><td class="num">{v["hh"]}</td></tr>' for k, v in PL.items())
    places = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / Населённые пункты</div>
<h1>Населённые пункты</h1><p>Сёла, слободы и хутора, где жили предки рода и их соседи. По каждому собираем источники, дворы и фамилии.</p></div></div>
<section><div class="wrap"><div class="note"><b>Метрические книги и ревизии по сёлам.</b> Перечень всех известных нам документов по каждому населённому пункту: что разобрано, что есть сканом, где известен только шифр и чего нет. <a href="documents/">Открыть перечень</a></div>
<h2>Исследованные</h2><p class="sec-sub">Данные внесены в базу, у дворов есть ссылки на сканы.</p>
<div class="grid g4">{place_cards.replace('href="places/', 'href="')}</div>
<h2 style="margin-top:46px">Ревизия 1850 года по населённым пунктам</h2><p class="sec-sub">9-я ревизия, плёнка FamilySearch 103500928. Женщин в сказке меньше, потому что часть листов учитывает только мужской пол.</p>
<div class="tw"><table class="t"><thead><tr><th>Населённый пункт</th><th class="num">Жителей</th><th class="num">Мужчин</th><th class="num">Женщин</th><th class="num">Дворов</th></tr></thead><tbody>{rows}</tbody></table></div>
</div></section>
<section class="alt"><div class="wrap"><h2>Связанные места</h2><p class="sec-sub">Места рода, примыкающих ветвей и ранней истории края. По каждому есть краткая историческая справка. Краснополье и Краснянка исследованы подробно, по остальным исследование впереди.</p>
<div class="grid g4">{"".join(f'<a class="card todo" href="{k}/"><h3 style="font-size:18px">{E(a)}</h3><p>{E(b)}</p><p>{E(c)}</p></a>' for a, b, c, k in RELATED_MAIN + [x[:4] for x in BACKLOG])}</div></div></section>
<section id="residents"><div class="wrap"><h2>Жители по документам</h2><p class="sec-sub">Каждый населённый пункт, который встречается в разобранных документах, есть ли там наши родственники или нет: все записанные люди, по строке на человека, со ссылкой на документ и кадр.</p>
<div class="tw"><table class="t"><thead><tr><th>Населённый пункт</th><th>Где</th><th class="num">Записей о жителях</th><th>Список</th></tr></thead><tbody>{"".join(f'<tr><td><a href="{pl["key"]}/"><b>{E(pl["name"])}</b></a></td><td>{E(pl["reg"])}</td><td class="num">{num(RES[pl["key"]])}</td><td><a href="{pl["key"]}/people/">все жители</a></td></tr>' for pl in build_indexes.PLACE_LIST if RES.get(pl["key"]))}</tbody></table></div>
<p style="margin-top:14px"><a class="btn l" href="indexes/">Индексы документов</a></p></div></section>"""
    write("places/index.html", page("../", "places", f"Населённые пункты — {SITE_NAME}", places))

    # ---------- Краснопольская сотня 1762
    SOT = D.get("sotnya1762", [])
    if SOT:
        SC62 = "https://disk.yandex.ru/d/eqdD-JMGducwhQ/110303759_"
        nq = sum(1 for x in SOT if x[5]); razr = {}
        for x in SOT: razr[x[6]] = razr.get(x[6], 0) + 1
        sot = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../../../">Главная</a> / <a href="../../">Населённые пункты</a> / <a href="../">Краснополье</a> / Сотня 1762 года</div>
<h1>Краснопольская сотня, 1762 год</h1><p>Именной список сотни Сумского слободского полка: старшина, казаки, казачьи свойственники и подпомощники. {num(len(SOT))} человек, у каждого ссылка на лист и скан.</p></div></div>
<section><div class="wrap">
<div class="note"><b>Источник.</b> ЦДИАК Украины, ф. 51, оп. 1, д. 2302, лл. 121–134 об. (плёнка FamilySearch 110303759, кадры 126–140). Дело сборное: первая его часть содержит реестры Острогожского полка, присягавшего Петру III в апреле 1762 года. На листах Краснопольской сотни нет ни даты, ни имени государя, заглавный лист этой части в копии отсутствует. Поэтому список отнесён к 1762 году по делу, а кому присягала сотня, пока не установлено.<br><b>Чтение.</b> Это первое чтение скорописи. Знак <span class="q">?</span> стоит у {num(nq)} фамилий, прочитанных неуверенно; остальные читаются вероятно или уверенно. Родство в списке не указано: однофамильцы не обязательно родственники.</div>
<div class="tools" style="margin-top:18px"><input id="q" type="search" placeholder="Фамилия или имя">
<select id="rz"><option value="">Все разряды</option>{"".join(f"<option>{E(k)}</option>" for k in sorted(razr, key=lambda k: -razr[k]) if razr[k] > 5)}</select>
<select id="cf"><option value="">Любое чтение</option><option value="уверенно">уверенно</option><option value="вероятно">вероятно</option><option value="спорно">спорно</option></select><span class="cnt" id="cnt"></span></div>
<div class="tw"><table class="t" id="st"><thead><tr><th>Лист</th><th>Имя и фамилия</th><th class="hide-s">Разряд</th><th class="hide-s">В документе</th><th>Чтение</th><th>Скан</th></tr></thead><tbody></tbody></table></div>
<p id="more" style="text-align:center;margin-top:16px"></p></div></section>"""
        sscript = """<script>
const S=__S__,SC="__SC__";const $=s=>document.querySelector(s);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const norm=s=>s.toLowerCase().replace(/ё/g,"е");let lim=100;
function draw(){const q=norm($("#q").value.trim()),rz=$("#rz").value,cf=$("#cf").value;
 const r=S.filter(x=>(!rz||x[6]===rz)&&(!cf||x[9].startsWith(cf))&&(!q||norm(x[3]+" "+x[4]+" "+x[8]).includes(q)));
 $("#cnt").textContent="Найдено: "+r.length;
 $("#st tbody").innerHTML=r.slice(0,lim).map(x=>`<tr><td>${esc(x[1])}<span style="color:var(--dim);font-size:13px"> · ${esc(x[2])}</span></td><td><a href="../../../persons/${x[0]}.html">${esc(x[3])} <b>${esc(x[4])}</b></a>${x[5]?'<span class="q" title="Чтение неуверенное"> ?</span>':''}</td><td class="hide-s">${esc(x[6])}</td><td class="hide-s"><q>${esc(x[8])}</q></td><td>${esc(x[9])}</td><td style="white-space:nowrap">${x[7]?`<a href="${SC+x[7]}.jpg" target="_blank" rel="noopener">кадр ${+x[7]} ↗</a>`:''}</td></tr>`).join("");
 $("#more").innerHTML=r.length>lim?`<a class="btn l" href="#" id="mb">Показать ещё (${r.length-lim})</a>`:"";
 const mb=$("#mb");if(mb)mb.onclick=e=>{e.preventDefault();lim+=300;draw()};}
["q","rz","cf"].forEach(i=>$("#"+i).addEventListener("input",()=>{lim=100;draw()}));
const u=new URLSearchParams(location.search);if(u.get("q"))$("#q").value=u.get("q");draw();
</script>""".replace("__S__", json.dumps(SOT, ensure_ascii=False, separators=(",", ":"))).replace("__SC__", SC62)
        write("places/krasnopolye/sotnya-1762/index.html", page("../../../", "places", "Краснопольская сотня, 1762 год — именной список", sot, sscript))

    # ---------- Краснополье
    top = sorted(D["surnames"], key=lambda x: -x[4].get("сл. Краснополье", 0))[:15]
    mx = top[0][4]["сл. Краснополье"]
    bars = "".join(f'<div class="bar"><span>{E(s[0])}{"<span class=q title=\'Чтение фамилии уточняется\'> ?</span>" if s[3] else ""}</span><i style="width:{s[4]["сл. Краснополье"] / mx * 100:.0f}%"></i><span>{s[4]["сл. Краснополье"]}</span></div>' for s in top)
    n_kp_sn = sum(1 for s in D['surnames'] if 'сл. Краснополье' in s[4])
    kp_src = [s for s in D["sources"] if "раснопол" in (s["place"] or "") or s["id"] == "S-1744"]
    src_rows = "".join(f'<tr><td class="num">{s["year"] or ""}</td><td>{E(s["type"])}</td><td>{E(s["cipher"] or "")}</td><td>{(f'<a href="../../{s["idx"]}">{E(s["status"])}</a>' if s.get("idx") else E(s["status"]))}</td></tr>' for s in kp_src)
    sar_sn = sorted({h[3] for h in D["households"] if h[8].startswith("Сарат")})
    okr = "".join(f'<div class="card"><h3 style="font-size:19px">{E(k)}</h3><div class="big">{num(v["n"])}</div><p>{v["hh"]} {plural(v["hh"], "двор", "двора", "дворов")}</p></div>' for k, v in PL.items() if k != "сл. Краснополье")
    kras = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../../">Главная</a> / <a href="../">Населённые пункты</a> / Краснополье</div>
<div class="kicker">Ахтырский уезд Харьковской губернии</div>
<h1>Слобода Краснополье</h1><p>Родина рода. Осычные записаны здесь в ревизских сказках с 1744 по 1858 год, а двор Трофима Федорова, вероятно, ещё в переписи 1732 года. Сейчас это посёлок Краснополье Сумской области.</p>
<div class="stats"><div><b>{num(kp['n'])}</b><span>{plural(kp['n'], 'житель', 'жителя', 'жителей')} в ревизии 1850 г.</span></div><div><b>{kp['hh']}</b><span>{plural(kp['hh'], 'двор', 'двора', 'дворов')}</span></div>
<div><b>{n_kp_sn}</b><span>{plural(n_kp_sn, 'фамилия', 'фамилии', 'фамилий')}</span></div><div><b>8</b><span>ревизий с семьёй Осычных</span></div></div></div></div>
<section><div class="wrap"><div class="grid g2">
<div><h2>Самые частые фамилии</h2><p class="sec-sub">Число жителей слободы по ревизии 1850 года.</p>{bars}
<p style="margin-top:14px"><a href="../../surnames/">Все фамилии с поиском</a></p></div>
<div><h2>Переселения</h2><p class="sec-sub">Пометы «вышел на переселение» в ревизии 1850 года.</p>
<div class="grid" style="grid-template-columns:1fr 1fr">
<div class="card"><div class="meta">Саратовская губерния, 1837</div><div class="big">{hh_sar}</div><p>{plural(hh_sar, 'двор', 'двора', 'дворов')}, {n_sar} {plural(n_sar, 'человек', 'человека', 'человек')}. Среди них семья Филиппа Осычного.</p></div>
<div class="card"><div class="meta">Екатеринославская губерния, 1841</div><div class="big">{hh_ek}</div><p>{plural(hh_ek, 'двор', 'двора', 'дворов')}, {n_ek} {plural(n_ek, 'человек', 'человека', 'человек')}.</p></div></div>
<p style="font-size:15px;color:var(--dim);margin-top:16px">Фамилии дворов, ушедших в Саратовскую губернию: {E(", ".join(sar_sn))}.</p></div>
</div></div></section>
<section class="alt"><div class="wrap"><h2>Источники по Краснополью</h2><p class="sec-sub">Что найдено и насколько разобрано.</p>
<div class="tw"><table class="t"><thead><tr><th class="num">Год</th><th>Документ</th><th>Архив, шифр</th><th>Состояние</th></tr></thead><tbody>{src_rows}</tbody></table></div></div></section>
{essays.section("krasnopolye", "../../", True)}
{build_byt.teaser("../../")}
{history_section("krasnopolye")}
{build_documents.teaser("krasnopolye", "../../", True)}
{build_residents.block("krasnopolye", "../../", RES)}
<section id="dvory"><div class="wrap"><h2>Дворы по ревизии 1850 года</h2>
<p class="sec-sub">Все {tot['households']} дворов Краснополья и округи. Номер семьи взят из сказки, ссылка открывает скан листа.</p>
<div class="note">Знак <span class="q">?</span> у фамилии значит, что чтение фамилии остаётся неуверенным и после сверки с ревизиями 1835 и 1858 годов: таких фамилий {sum(1 for x in D['surnames'] if x[3])}. Отчества даны так, как в документе.</div>
<div class="tools"><input id="q" placeholder="Поиск: фамилия или имя главы двора"><select id="pl"><option value="">Все населённые пункты</option></select>
<select id="mv"><option value="">Все дворы</option><option value="Сарат">Ушли в Саратовскую губ.</option><option value="Екат">Ушли в Екатеринославскую губ.</option></select><span class="cnt" id="cnt"></span></div>
<div class="tw"><table class="t" id="hh"><thead><tr><th>№ семьи</th><th>Глава двора</th><th class="hide-s">Населённый пункт</th><th class="num">М</th><th class="num">Ж</th><th class="hide-s">Помета</th><th>Скан</th></tr></thead><tbody></tbody></table></div>
<p id="more" style="text-align:center;margin-top:16px"></p>
</div></section>
<section id="sotnya"><div class="wrap"><h2>Краснопольская сотня, 1762 год</h2><p class="sec-sub">За двадцать лет до первой сохранившейся ревизии: именной список сотни Сумского слободского полка, {num(len(D.get("sotnya1762", [])))} человек. Среди казаков записан Никифоръ Осичной; тот ли это Никифор, что отец Гаврилы, пока не установлено.</p><p><a class="btn" href="sotnya-1762/">Открыть список сотни</a></p></div></section>
<section class="alt" id="okruga"><div class="wrap"><h2>Округа</h2><p class="sec-sub">Населённые пункты той же ревизской сказки. Их дворы есть в таблице выше.</p><div class="grid g4">{okr}</div></div></section>"""
    kscript = """<script>
const H=__HH__,SC=__SC__;const $=s=>document.querySelector(s);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const pls=[...new Set(H.map(h=>h[0]))];pls.forEach(p=>{const o=document.createElement("option");o.textContent=p;$("#pl").appendChild(o)});
let lim=60;
function draw(){const q=$("#q").value.trim().toLowerCase(),pl=$("#pl").value,mv=$("#mv").value;
 const r=H.filter(h=>(!pl||h[0]===pl)&&(!mv||h[8].startsWith(mv))&&(!q||(h[3]+" "+h[5]).toLowerCase().includes(q)));
 $("#cnt").textContent="Найдено дворов: "+r.length;
 $("#hh tbody").innerHTML=r.slice(0,lim).map(h=>`<tr><td>${esc(h[2])}</td><td><a href="../../persons/${h[10]}.html"><b>${esc(h[3])}</b></a>${h[4]?'<span class="q" title="Чтение фамилии уточняется"> ?</span>':''} ${esc(h[5])}${h[1]?`<br><span class="pill">${esc(h[1])}</span>`:''}${h[11]?` · <a href="../../families/${h[11]}.html">древо семьи</a>`:''}</td><td class="hide-s">${esc(h[0])}</td><td class="num">${h[6]}</td><td class="num">${h[7]}</td><td class="hide-s">${h[8]?`<span class="pill g">${esc(h[8])}</span>`:''}</td><td>${h[9]?`<a href="${SC+encodeURIComponent(h[9])}.jpg" target="_blank" rel="noopener">кадр ${h[9].slice(-5)} ↗</a>`:''}</td></tr>`).join("");
 $("#more").innerHTML=r.length>lim?`<a class="btn l" href="#" id="mb">Показать ещё (${r.length-lim})</a>`:"";
 const mb=$("#mb");if(mb)mb.onclick=e=>{e.preventDefault();lim+=200;draw()};}
["q","pl","mv"].forEach(i=>$("#"+i).addEventListener("input",()=>{lim=60;draw()}));
const u=new URLSearchParams(location.search);if(u.get("q")){$("#q").value=u.get("q");}
draw();if(u.get("q"))document.getElementById("dvory").scrollIntoView();
</script>""".replace("__HH__", json.dumps(D["households"], ensure_ascii=False, separators=(",", ":"))).replace("__SC__", json.dumps(urllib.parse.quote(SCAN_1850, safe=":/")))
    write("places/krasnopolye/index.html", page("../../", "places", "Слобода Краснополье — дворы, фамилии, источники", kras, kscript))

    # ---------- Краснянка
    krl = "".join(f'<tr><td><b>{E(full_name(p))}</b></td><td>{E(years(p))}</td><td>{E(p["branch"])}</td><td>{src_tags(p, 3)}</td></tr>'
                  for p in sorted(kr_people, key=lambda p: yr(p["birt"]) or "9999"))
    krn_src = [s for s in D["sources"] if "Красн" in (s["place"] or "") and "раснопол" not in (s["place"] or "")]
    krn_rows = "".join(f'<tr><td class="num">{s["year"] or ""}</td><td>{E(s["type"])}</td><td>{E(s["cipher"] or "")}</td><td>{(f'<a href="../../{s["idx"]}">{E(s["status"])}</a>' if s.get("idx") else E(s["desc"]))}</td></tr>' for s in krn_src)
    krn = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../../">Главная</a> / <a href="../">Населённые пункты</a> / Краснянка</div>
<div class="kicker">Новоузенский уезд Самарской губернии</div>
<h1>Краснянка (Слобода Красная)</h1><p>Село в Заволжье, куда в 1837 году переселились семьи из Краснополья. В ревизии 1858 года записана как деревня Краснянская. Здесь Осычные стали Осишными, а потом Осышными.</p></div></div>
<section><div class="wrap"><div class="grid g2">
<div class="prose"><h2 style="margin-top:0">Семья в ревизии 1858 года</h2>
<p>10-я ревизия, семья № 73 (по прошлой, 9-й ревизии № 81). Глава двора Федот Филиппович, тот самый Феодосий, сын Филиппа Иванова Осычного из Краснополья. С ним братья Кондрат, Аврам (отдан в рекруты в 1853 году) и Аким.</p>
<p>У Кондрата записаны сыновья Филипп, Павел, Иван и девятимесячный Константин. От Константина идёт линия к нынешним Осышным.</p>
<p>Тождество семьи доказано совпадением имён, возрастов и состава двора с ревизиями Краснополья 1835 и 1850 годов.</p></div>
<div><h2>Что дальше</h2><p class="sec-sub">План работ по селу.</p>
<div class="card" style="margin-bottom:12px"><h3 style="font-size:18px">Внести ревизию 1858 года в базу</h3><p>Сказка проиндексирована, осталось связать жителей с дворами Краснополья.</p></div>
<div class="card" style="margin-bottom:12px"><h3 style="font-size:18px">Метрические книги 1841–1918</h3><p>Рождения, браки и смерти: подтвердить звено Константин — Ефим и имена жён.</p></div>
<div class="card"><h3 style="font-size:18px">Соседи-переселенцы</h3><p>Сверить {hh_sar} краснопольских дворов, ушедших в 1837 году, со списком жителей Краснянки.</p></div></div>
</div></div></section>
<section class="alt"><div class="wrap"><h2>Источники по Краснянке</h2><p class="sec-sub">Архивные копии из Государственного архива Саратовской области.</p>
<div class="tw"><table class="t"><thead><tr><th class="num">Год</th><th>Документ</th><th>Архив</th><th>Примечание</th></tr></thead><tbody>{krn_rows}</tbody></table></div></div></section>
{essays.section("krasnyanka", "../../", True)}
{history_section("krasnyanka")}
{build_documents.teaser("krasnyanka", "../../")}
{build_residents.block("krasnyanka", "../../", RES)}
<section class="alt"><div class="wrap"><h2>Жители Краснянки в древе</h2><p class="sec-sub">Персоны древа, связанные с селом: {len(kr_people)} {plural(len(kr_people), 'человек', 'человека', 'человек')}.</p>
<div class="tw"><table class="t"><thead><tr><th>Имя</th><th>Годы</th><th>Ветвь</th><th>Источники</th></tr></thead><tbody>{krl}</tbody></table></div></div></section>"""
    write("places/krasnyanka/index.html", page("../../", "places", f"Краснянка (Слобода Красная) — {SITE_NAME}", krn))

    # ---------- Мунино
    mun_people = [p for p in people if "Мунино" in (p["place"] or "") and not p.get("living")]
    mrows = "".join(f'<tr><td><b>{E(full_name(p))}</b></td><td>{E(years(p))}</td><td>{E(first_sentences(p["note"], 1, 200))}</td></tr>'
                    for p in sorted(mun_people, key=lambda p: yr(p["birt"]) or "9999"))
    mun = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../../">Главная</a> / <a href="../">Населённые пункты</a> / Мунино</div>
<div class="kicker">Фёдоровский район Саратовской области</div>
<h1>Село Мунино</h1><p>Село в саратовском Заволжье, где с 1982 года жила семья Петра Ефимовича Осышного: место жизни нескольких поколений рода в конце XX и начале XXI века.</p></div></div>
<section><div class="wrap"><div class="grid g2">
<div class="prose"><h2 style="margin-top:0">Осышные в Мунино</h2>
<p>Пётр Ефимович Осышный после службы на Балтийском флоте и работы в Новокуйбышевске вернулся в Заволжье: с 1974 года парторг совхоза «Краснянский», с 1982 года жил в Мунино и работал экономистом.</p>
<p>В Мунино жили и следующие поколения семьи: дети и внуки Петра Ефимовича. Сведения о живущих людях на сайте не публикуются.</p>
<p>На сельском кладбище похоронены Пётр Ефимович Осышный, его жена Валентина Николаевна Осышная (урождённая Зюба) и её мать Александра Ефимовна Зюба (урождённая Шпак). Сведения записаны со слов семьи.</p></div>
<div><h2>Сайт села</h2><p class="sec-sub">История Мунино подробно рассказана на отдельном сайте, который ведёт Денис Осышный.</p>
<a class="card" href="https://munino.ru/" target="_blank" rel="noopener" style="margin-bottom:12px"><h3 style="font-size:19px">munino.ru ↗</h3><p>«Мунино — село, которое мы помним и любим».</p></a>
<a class="card" href="https://munino.ru/history/" target="_blank" rel="noopener" style="margin-bottom:12px"><h3 style="font-size:19px">История села ↗</h3><p>Хронология с 1824 года со ссылками на архивные дела.</p></a>
<a class="card" href="https://munino.ru/people/" target="_blank" rel="noopener"><h3 style="font-size:19px">Люди села ↗</h3><p>Среди них Пётр Ефимович Осышный.</p></a></div>
</div></div></section>
{essays.section("munino", "../../")}
{history_section("munino", True)}
{build_documents.teaser("munino", "../../")}
{build_residents.block("munino", "../../", RES)}
<section><div class="wrap"><h2>Жители Мунино в древе</h2><p class="sec-sub">Персоны древа, связанные с селом: {len(mun_people)}.</p>
<div class="tw"><table class="t"><thead><tr><th>Имя</th><th>Годы</th><th>Заметка</th></tr></thead><tbody>{mrows}</tbody></table></div>
<div class="btns" style="margin-top:18px"><a class="btn l" href="../../tree/">Смотреть на древе</a></div></div></section>"""
    write("places/munino/index.html", page("../../", "places", f"Село Мунино — {SITE_NAME}", mun))

    # ---------- Связанные места: страница на каждое
    for a, breg, c, k, brs in BACKLOG:
        title, sub, h = history_html(k)
        ppl = [p for p in people if p["branch"] in brs and not p.get("living")]
        rows_ = "".join(f'<tr><td><b>{E(full_name(p))}</b></td><td>{E(years(p))}</td><td>{E(p["branch"])}</td><td>{src_tags(p, 2)}</td></tr>'
                        for p in sorted(ppl, key=lambda p: yr(p["birt"]) or "9999"))
        ptab = f"""<section class="alt"><div class="wrap"><h2>Люди из древа</h2><p class="sec-sub">Персоны древа из ветвей, связанных с этим местом: {len(ppl)}.</p>
<div class="tw"><table class="t"><thead><tr><th>Имя</th><th>Годы</th><th>Ветвь</th><th>Источники</th></tr></thead><tbody>{rows_}</tbody></table></div></div></section>""" if ppl else ""
        body_ = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../../">Главная</a> / <a href="../">Населённые пункты</a> / {E(title or a)}</div>
<div class="kicker">{E(breg)}</div><h1>{E(title or a)}</h1><p>{E(sub)}</p><p style="margin-top:8px">Связь с родом: {E(c)}.</p></div></div>
{essays.section(k, "../../", True)}
{history_section(k)}
{build_documents.teaser(k, "../../", True)}
{build_residents.block(k, "../../", RES)}
{ptab}"""
        write(f"places/{k}/index.html", page("../../", "places", f"{title or a} — {SITE_NAME}", body_))

    # ---------- Фамилии
    sn = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / Фамилии</div>
<h1>Фамилии</h1><p>{tot['surnames']} {plural(tot['surnames'], 'фамилия', 'фамилии', 'фамилий')} Краснополья и округи по ревизии 1850 года. Фамилия открывает всех её носителей, число дворов открывает список дворов.</p></div></div>
<section><div class="wrap">
<div class="note">Фамилии рода и породнившихся семей выделены. Знак <span class="q">?</span> значит, что чтение фамилии ещё проверяется по соседним ревизиям.</div>
<div class="tools"><input id="q" placeholder="Поиск фамилии"><select id="pl"><option value="">Все населённые пункты</option></select><span class="cnt" id="cnt"></span></div>
<div class="tw"><table class="t" id="sn"><thead><tr><th data-k="0">Фамилия</th><th class="num" data-k="1">Жителей</th><th class="num" data-k="2">Дворов</th><th>Где записана</th></tr></thead><tbody></tbody></table></div>
</div></section>"""
    sscript = """<script>
const S=__S__,FAM=__FAM__;const $=s=>document.querySelector(s);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
[...new Set(S.flatMap(s=>Object.keys(s[4])))].forEach(p=>{const o=document.createElement("option");o.textContent=p;$("#pl").appendChild(o)});
let k=0,dir=1;
function draw(){const q=$("#q").value.trim().toLowerCase(),pl=$("#pl").value;
 let r=S.filter(s=>(!q||s[0].toLowerCase().includes(q))&&(!pl||s[4][pl]));
 r.sort((a,b)=>k===0?dir*a[0].localeCompare(b[0],"ru"):dir*(b[k]-a[k]));
 $("#cnt").textContent="Фамилий: "+r.length;
 $("#sn tbody").innerHTML=r.map(s=>`<tr><td><a href="../persons/?q=${encodeURIComponent(s[0])}"${FAM.includes(s[0])?' style="font-weight:700"':''}>${esc(s[0])}</a>${s[3]?'<span class="q" title="Чтение фамилии уточняется"> ?</span>':''}${FAM.includes(s[0])?' <span class="pill r">род</span>':''}</td><td class="num">${s[1]}</td><td class="num"><a href="../places/krasnopolye/?q=${encodeURIComponent(s[0])}">${s[2]}</a></td><td>${Object.entries(s[4]).map(([p,n])=>`<span class="pill">${esc(p)} · ${n}</span>`).join("")}</td></tr>`).join("");}
document.querySelectorAll("th[data-k]").forEach(th=>th.onclick=()=>{const n=+th.dataset.k;if(n===k)dir=-dir;else{k=n;dir=1}draw()});
["q","pl"].forEach(i=>$("#"+i).addEventListener("input",draw));draw();
</script>""".replace("__S__", json.dumps(D["surnames"], ensure_ascii=False, separators=(",", ":"))).replace("__FAM__", json.dumps(FAMILY_SURNAMES, ensure_ascii=False))
    write("surnames/index.html", page("../", "surnames", f"Фамилии Краснополья и округи — {SITE_NAME}", sn, sscript))

    # ---------- Источники
    def st_pill(s):
        t = s["status"]; cls = "g" if "полностью" in t else ""
        if s.get("idx"): return f'<a class="pill {cls}" href="../{s["idx"]}">{E(t)}</a>'
        return f'<span class="pill {cls}">{E(t)}</span>' if t and t != "—" else ""
    arch = [s for s in D["sources"] if not s["id"].startswith("S-FS")]
    fs = [s for s in D["sources"] if s["id"].startswith("S-FS")]
    arows = "".join(f'<tr><td class="num">{s["year"] or ""}</td><td><b>{E(s["type"])}</b><br><span style="color:var(--dim);font-size:14px">{E(s["place"] or "")}</span></td><td>{E(s["cipher"] or "")}</td><td class="hide-s">{E(s["desc"])}</td><td class="num">{num(s["n"]) if s["n"] else ""}</td><td>{st_pill(s)}</td></tr>' for s in arch)
    frows = "".join(f'<tr><td><b>{E(s["type"].replace("FamilySearch: ", "").replace(" (индекс)", ""))}</b></td><td>{E(s["place"] or "")}</td><td>{E(s["cipher"] or "")}</td><td class="num">{num(s["n"]) if s["n"] else ""}</td></tr>' for s in fs)
    tree_src = {}
    for p in people:
        for s in p["srcs"]:
            key = re.sub(r"\s*\(.*$", "", s).strip()
            tree_src[key] = tree_src.get(key, 0) + 1
    trows = "".join(f'<tr><td>{E(k)}</td><td class="num">{v}</td></tr>' for k, v in sorted(tree_src.items(), key=lambda x: -x[1]))
    srcp = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / Источники</div>
<h1>Источники</h1><p>Документы, на которых стоит исследование: ревизские сказки, метрические книги, присяги, семейные записи. У каждого указаны архив и шифр.</p></div></div>
<section><div class="wrap"><h2>Архивные документы</h2><p class="sec-sub">Номер после «FS» означает плёнку FamilySearch. Колонка «В базе» показывает, сколько упоминаний уже связано с людьми в базе жителей; «Состояние» — разобран ли документ и есть ли его поимённый индекс на сайте.</p>
<div class="tw"><table class="t"><thead><tr><th class="num">Год</th><th>Документ</th><th>Архив, шифр</th><th class="hide-s">Описание</th><th class="num" title="Сколько упоминаний внесено в базу жителей">В базе</th><th>Состояние</th></tr></thead><tbody>{arows}</tbody></table></div>
<p style="margin-top:16px"><a class="btn l" href="../places/documents/">Метрические книги и ревизии по сёлам</a> <a class="btn l" href="{SCAN_FOLDER}" target="_blank" rel="noopener">Сканы ревизских сказок на Яндекс.Диске ↗</a></p></div></section>
<section class="alt"><div class="wrap"><h2>Индексы FamilySearch</h2><p class="sec-sub">Записи с фамилией Осычный и её вариантами из готовых индексов. Это подсказки: каждая запись сверяется с изображением.</p>
<div class="tw"><table class="t"><thead><tr><th>Коллекция</th><th>Места</th><th>Архив</th><th class="num">Записей</th></tr></thead><tbody>{frows}</tbody></table></div></div></section>
<section><div class="wrap"><h2>Источники древа рода</h2><p class="sec-sub">Сколько персон древа опирается на каждый источник. Даты из Родословной 2006 года считаются предварительными, пока не подтверждены документом.</p>
<div class="tw"><table class="t"><thead><tr><th>Источник</th><th class="num">Ссылок</th></tr></thead><tbody>{trows}</tbody></table></div></div></section>
<section class="alt"><div class="wrap"><h2>Опубликованные источники</h2><p class="sec-sub">Печатные публикации документов. Это вторичные источники: по ним ищем след, а факт подтверждаем подлинником.</p>
<div class="card"><h3>Реєстри Сумського полку. 1660–1664</h3>
<p>Упорядники О. Алфьоров, О. Різніченко. Київ: Інститут історії України НАН України, 2016. 534 с. ISBN 978-966-02-7886-8. Подлинник: РГАДА, ф. 210 (Разрядный приказ), Белгородский стол, д. 51.</p>
<p>Краснополья, Рясного и Закобылья в реестрах 1660–1664 годов нет: полк тогда состоял из Сум, Сироватки и Ворожбы, Краснопольской сотни ещё не было. Фамилий Осичный (Осика), Тарасенко и Голиченко в реестрах нет.</p>
<p>Совпадения с фамилиями исследования: Мирон Шпаков, мещанин, реестр 1660 года, л. 525 об. (с. 37 издания); Ивашко Дзюбаний, козак, реестр 1664 года, «список А», л. 129 (с. 216). Тождество с краснопольскими семьями XVIII века не доказано. Козак Мартын Краснополец (1660–1664, л. 495 об., 383 об., 270 об., 125, 23 об.) носит прозвище выходца из какого-то Краснополя, к нашему Краснополью оно не относится.</p></div>
<div class="card" style="margin-top:14px"><h3>Д. И. Багалей. Історія Слободської України. Харків: Союз, 1918</h3>
<p>Обзор истории края: заселение, полки, сословия по переписям 1732 и 1767 годов, повинности, хозяйство, быт, церковь, школы. Книга на украинском языке; для исследования она полностью переведена на русский. По ней написана страница <a href="../byt/">«Как жили предки»</a>. Краснополье в книге упомянуто среди городов, построенных сумскими казаками; описаны его стена с 14 башнями и полюбовный раздел земель 1781 года.</p></div>
<div class="card" style="margin-top:14px"><h3>П. Головинский. Слободские казачьи полки. СПб., 1864</h3>
<p>История слободских полков от первых поселений до упразднения в 1765 году: устройство полков, должности старшины, разряды населения, служба и походы. Краснополье в книге отдельно не описано.</p></div></div></section>"""
    write("sources/index.html", page("../", "sources", f"Источники — {SITE_NAME}", srcp))
    build_documents.build(write, page)
    import build_chronicle
    build_chronicle.build(write, page)
    build_byt.build(write, page)
    import build_photos
    build_photos.build(write, page, trees, SITE)
    build_indexes.build(write, page)

    # ---------- Об исследовании
    about = f"""
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / Об исследовании</div>
<h1>Об исследовании</h1><p>Кто и как собирает историю рода Осышных и его сёл.</p></div></div>
<section><div class="wrap"><div class="prose">
<h2 style="margin-top:0">Исследователь</h2>
<p>Древо составляет Денис Осышный. Основой стала «Родословная» 2006 года, собранная в семье, затем к ней добавились справки ЗАГС, семейная переписка и архивные документы XVIII–XIX веков.</p>
<p>Сегодня прямая линия прослежена на {len(chain)} поколений, до Никифора Осычного из слободы Краснополье, отца Гаврилы, известного по отчеству сына в ревизии 1782 года.</p>
<h2>Что здесь есть</h2>
<ul>
<li><a href="../rod/">Род</a>: прямая линия, ветви и нерешённые вопросы.</li>
<li><a href="../tree/">Древо</a> и <a href="../people/">справочник</a>: {len(people)} {plural(len(people), 'персона', 'персоны', 'персон')} с источниками.</li>
<li><a href="../places/">Населённые пункты</a>: {tot['households']} {plural(tot['households'], 'двор', 'двора', 'дворов')} ревизии 1850 года со ссылками на сканы.</li>
<li><a href="../persons/">Жители</a>: страница каждого человека из базы с фактами и документами.</li>
<li><a href="../surnames/">Фамилии</a>: {tot['surnames']} {plural(tot['surnames'], 'фамилия', 'фамилии', 'фамилий')} Краснополья и округи.</li>
<li><a href="../sources/">Источники</a>: архивы, шифры и состояние разбора.</li>
</ul>
<h2>Метод</h2>
<p>Работа идёт от документа. Ревизская сказка читается по скану полного разрешения, каждая запись получает номер семьи и кадр. Возраст сверяется между ревизиями: человек, которому в 1835 году 6 лет, в 1850 году должен быть записан 21 года.</p>
<p>Если фамилия читается неуверенно, она помечается знаком вопроса и сверяется по соседним ревизиям. Два человека с похожими именами считаются разными, пока документ не докажет обратное.</p>
<p>Кроме прямых предков в базу вносятся все жители села. Соседи, сваты и крёстные помогают различать однофамильцев и находить семью после переселения.</p>
<h2>Материалы</h2>
<p><a class="btn l" href="../osyshnye-v7.ged" download>Скачать древо, GEDCOM 7.0</a></p>
<p>Рабочая база жителей ведётся в программе webtrees: <a href="../base/">genealogy.den-red.ru/base</a>, она открыта для просмотра. На этом сайте те же люди ({num(tot['persons'])} {plural(tot['persons'], 'человек', 'человека', 'человек')}) собраны в разделе <a href="../persons/">«Жители»</a>.</p>
<h2>Как помочь</h2>
<p>Сведения о ныне живущих родственниках публикуются только с согласия семьи; часть людей скрыта полностью.</p>
<p>Если вы узнали свою фамилию или село, у вас есть документы, фотографии или вы заметили ошибку, <a href="../contact/">напишите исследователю</a>. Особенно нужны метрические записи Краснянки 1880–1890-х годов.</p>
<h2 id="legal">Правовая оговорка</h2>
<p>{LEGAL}</p>
<p><a class="btn l" href="../contact/">Написать обращение</a></p>
</div></div></section>"""
    write("about/index.html", page("../", "about", f"Об исследовании — {SITE_NAME}", about))
    write("contact/index.html", page("../", "contact", f"Обращение — {SITE_NAME}", CONTACT_BODY, CONTACT_JS))
    write("contact/send.php", (Path(__file__).resolve().parent / "contact" / "send.php").read_text(encoding="utf-8"))
    build_persons.build(SITE, page, num)
