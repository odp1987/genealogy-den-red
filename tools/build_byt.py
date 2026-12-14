"""build_byt.py — статья «Как жили предки: быт Слобожанщины» (/byt/).

Текст: tools/data/articles/byt.md в формате очерков (см. essays.py): абзацы со сносками [n],
подзаголовки «### », после «## Источники» — нумерованный список. Абзац вида
«![подпись](/assets/byt/файл.jpg)» — иллюстрация с подписью.
Источники статьи: Багалей «Історія Слободської України» (1918) и Головинский «Слободские казачьи полки» (1864);
перевод Багалея и сканы — в закрытом genealogy-research, research/slobozhanshchina/.
Правило исследования: только факты из найденных источников, у каждого факта сноска."""
import html, re
from pathlib import Path
import essays

E = lambda s: html.escape(str(s), quote=True)
SRC = Path(__file__).resolve().parent / "data" / "articles" / "byt.md"
KEY = "byt"
CSS = """.byt figure{margin:22px 0;text-align:center}.byt figure img{max-width:100%;height:auto;border:1px solid var(--line);border-radius:6px;background:#fff}
.byt figcaption{font-size:14.5px;color:var(--dim);margin-top:6px;font-style:italic}"""


def render(root):
    text, _, src = SRC.read_text(encoding="utf-8").partition("## Источники")
    out = []
    for p in [p.strip().replace("\n", " ") for p in text.strip().split("\n\n") if p.strip()]:
        m = re.fullmatch(r"!\[([^\]]+)\]\((/[^)\s]+)\)", p)
        if m:
            out.append(f'<figure><img src="{E(root + m.group(2).lstrip("/"))}" alt="{E(m.group(1))}" loading="lazy">'
                       f'<figcaption>{E(m.group(1))}</figcaption></figure>')
        elif p.startswith("### "):
            out.append(f"<h3>{essays._inline(p[4:].strip(), root, KEY)}</h3>")
        else:
            out.append(f"<p>{essays._inline(p, root, KEY)}</p>")
    lis = []
    for ln in src.strip().split("\n"):
        m = re.match(r"(\d+)\.\s+(.*)", ln.strip())
        if m:
            lis.append(f'<li id="es-{KEY}-{m.group(1)}" value="{m.group(1)}">{essays._inline(m.group(2), root, KEY)}</li>')
    return "\n".join(out), "\n".join(lis)


def build(write, page):
    root = "../"
    body, lis = render(root)
    html_ = f"""<style>{CSS}</style>
<div class="phead"><div class="wrap"><div class="crumbs"><a href="../">Главная</a> / <a href="../places/krasnopolye/">Краснополье</a> / Быт предков</div>
<h1>Как жили предки: быт Слобожанщины</h1><p>Хата, одежда, еда, поле, служба, церковь, школа и праздники слободских казаков и подпомощников XVII–XVIII веков — по книгам Д. И. Багалея (1918) и П. Головинского (1864), с примерами из переписи Краснополья 1732 года.</p></div></div>
<section><div class="wrap"><div class="prose essay byt">
{body}
<h3>Источники</h3><ol class="essay-src">{lis}</ol></div>
<p style="margin-top:26px"><a class="btn l" href="../places/krasnopolye/">Слобода Краснополье</a> <a class="btn l" href="../chronicle/">Хроника: род и эпоха</a> <a class="btn l" href="../sources/">Источники</a></p>
</div></section>"""
    write("byt/index.html", page(root, "places", "Как жили предки: быт Слобожанщины — Родословная сёл", html_))


def teaser(root):
    return (f'<section><div class="wrap"><h2>Как жили предки</h2><p class="sec-sub">Хата, одежда, еда, поле, служба, школа и праздники '
            f'слободских казаков и подпомощников — по книгам Багалея и Головинского.</p>'
            f'<a class="card" href="{root}byt/" style="display:block;text-decoration:none;color:inherit"><h3 style="font-size:19px">Быт Слобожанщины XVII–XVIII веков →</h3>'
            f'<p>С примерами из переписи Краснополья 1732 года: дворы, хаты, подпомощники.</p></a></div></section>')
