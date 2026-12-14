"""Исторические очерки населённых пунктов: tools/data/places/essays/<ключ>.md -> секция страницы НП.

Формат файла: абзацы текста со сносками [1], [2]…; после строки «## Источники» — нумерованный
список «1. текст». В тексте источников ссылки вида [подпись](https://…) или [подпись](/places/…)
(путь от корня сайта) и голые https-адреса. Абзац, который начинается с «### », — подзаголовок раздела очерка. Правило (пользователь, 06.12.2026): в очерке только
факты из найденных источников и документов исследования, у каждого факта — сноска.
"""
import html, re
from pathlib import Path

DIR = Path(__file__).resolve().parent / "data" / "places" / "essays"
E = lambda s: html.escape(str(s), quote=True)


def _inline(s, root, key):
    s = E(s)
    def link(m):
        text, url = m.group(1), html.unescape(m.group(2))
        if url.startswith("/"):
            return f'<a href="{E(root + url.lstrip("/"))}">{text}</a>'
        return f'<a href="{E(url)}" target="_blank" rel="noopener">{text} ↗</a>'
    s = re.sub(r"\[([^\]]+)\]\(((?:https?://|/)[^)\s]+)\)", link, s)
    s = re.sub(r"(?<![\"=>])(https?://[^\s<)]+)", lambda m: f'<a href="{m.group(1)}" target="_blank" rel="noopener">{m.group(1)}</a>', s)
    s = re.sub(r"(?:\[\d+\])+", lambda m: '<sup class="fn">' + ",".join(
        f'<a href="#es-{key}-{n}">{n}</a>' for n in re.findall(r"\d+", m.group(0))) + "</sup>", s)
    return s


def section(key, root, alt=False):
    f = DIR / f"{key}.md"
    if not f.exists():
        return ""
    text, _, src = f.read_text(encoding="utf-8").partition("## Источники")
    paras = [p.strip().replace("\n", " ") for p in text.strip().split("\n\n") if p.strip()]
    items = []
    for ln in src.strip().split("\n"):
        m = re.match(r"(\d+)\.\s+(.*)", ln.strip())
        if m:
            items.append((m.group(1), m.group(2)))
    body = "\n".join(
        f"<h3>{_inline(p[4:].strip(), root, key)}</h3>" if p.startswith("### ") else f"<p>{_inline(p, root, key)}</p>"
        for p in paras)
    lis = "\n".join(f'<li id="es-{key}-{n}" value="{n}">{_inline(t, root, key)}</li>' for n, t in items)
    return f"""<section{' class="alt"' if alt else ''} id="essay"><div class="wrap"><h2>Исторический очерк</h2>
<p class="sec-sub">Очерк составлен только по найденным источникам и документам исследования. Цифра у факта ведёт к источнику.</p>
<div class="prose essay">{body}
<h3>Источники</h3><ol class="essay-src">{lis}</ol></div></div></section>"""
