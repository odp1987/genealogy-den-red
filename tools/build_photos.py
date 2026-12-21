"""Страница /photos/ — семейные фотографии из древа рода с подписями и источниками.

Данные: tools/trees/photos/<древо>/photos.json (file, who — коды GEDCOM, caption, date, src).
render_genealogy.parse_ged уже отбросил снимки, где есть живущий или человек не найден в древе."""
from html import escape as E
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent


def build(write, page, trees, SITE=None):
    rows = []
    for name, T in trees.items():
        for e in T.get("photos", []):
            rows.append(e)
    cards = []
    site = None
    for e in rows:
        url = e["url"].replace("../photos/", "")
        who = ", ".join(f'<a href="../people/#p{i}">{E(n)}</a>' for i, n in e["people"])
        cards.append(
            f'<figure class="pf"><a href="{E(url)}" target="_blank" rel="noopener"><img src="{E(url)}" alt="{E(e["caption"])}" loading="lazy"></a>'
            f'<figcaption><b>{E(e["caption"])}</b>'
            + (f'<div class="pd">{E(e["date"])}</div>' if e.get("date") else "")
            + f'<div class="pw">В древе: {who}</div><div class="ps">Источник: {E(e["src"])}</div></figcaption></figure>')
    if SITE:   # фото лежат в tools/trees/photos/ и при сборке копируются в site/photos/
        for e in rows:
            rel = e["url"].replace("../photos/", "")
            dst = Path(SITE) / "photos" / rel; dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(HERE / "trees" / "photos" / rel, dst)
    css = """<style>
.pg{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:22px;margin:22px 0 40px}
.pf{margin:0;background:#fffdf8;border:1px solid var(--line);border-radius:12px;overflow:hidden;display:flex;flex-direction:column}
.pf img{width:100%;height:260px;object-fit:cover;object-position:top;display:block;background:#eee6d6}
.pf figcaption{padding:12px 14px 14px;font-size:14.5px;line-height:1.45}
.pf .pd{color:var(--dim);margin-top:2px}.pf .pw{margin-top:6px}.pf .ps{margin-top:6px;font-size:13px;color:var(--dim)}
</style>"""
    body = f"""{css}<section class="hero"><div class="wrap"><h1>Фотографии</h1>
<p class="lead">Снимки из семейного архива. Кто изображён, указано по подписям на фотографиях и в семейном архиве: по лицам мы людей не опознаём.
Снимки живущих родственников на сайте не публикуются. Фотографии есть и в карточках людей в <a href="../people/">справочнике</a>.</p></div></section>
<section><div class="wrap"><div class="pg">{''.join(cards)}</div>
<p style="color:var(--dim);font-size:14px">Всего снимков: {len(cards)}. Есть фото предков или вы узнали человека на снимке — <a href="../contact/">напишите исследователю</a>.</p></div></section>"""
    write("photos/index.html", page("../", "photos", "Фотографии — семейный архив", body))
