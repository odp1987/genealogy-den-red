#!/usr/bin/env python3
"""Ночной аудит собранного сайта site/: ссылки, скрытые лица, закрытые документы,
счётчики, базовая доступность и вёрстка HTML. Без сети, только по файлам.

    python3 tools/audit_site.py [site_dir] [--json out.json]

Печатает отчёт (markdown) и возвращает 1, если есть ошибки уровня «error».
"""
import json, os, re, sys, html
from collections import Counter, defaultdict
from urllib.parse import unquote, urlparse

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else
                       os.path.join(os.path.dirname(__file__), '..', 'site'))
OUT_JSON = sys.argv[sys.argv.index('--json') + 1] if '--json' in sys.argv else None

issues = []  # (level, category, page, message)
def add(level, cat, page, msg):
    issues.append((level, cat, page, msg))

HREF = re.compile(r'''(?:href|src)\s*=\s*["']([^"'#?][^"']*?)(?:[?#][^"']*)?["']''', re.I)
ID_RE = re.compile(r'''\sid\s*=\s*["']([^"']+)["']''', re.I)
IMG_RE = re.compile(r'<img\b[^>]*>', re.I)
TITLE_RE = re.compile(r'<title>(.*?)</title>', re.I | re.S)
H1_RE = re.compile(r'<h1[\s>]', re.I)
EXT_HOSTS = Counter()

pages = []
for dp, dn, fn in os.walk(ROOT):
    for f in fn:
        if f.endswith('.html'):
            pages.append(os.path.join(dp, f))
pages.sort()

def resolve(page, url):
    """Абсолютный путь файла для внутренней ссылки или None для внешней."""
    u = urlparse(url)
    if u.scheme or url.startswith('//'):
        if u.scheme in ('http', 'https'):
            EXT_HOSTS[u.netloc] += 1
            if u.netloc in ('genealogy.den-red.ru',) and not u.path.startswith('/base'):
                return os.path.join(ROOT, unquote(u.path).lstrip('/'))
        return None
    path = unquote(u.path)
    if path.startswith('/'):
        if path.startswith('/base'):  # webtrees на сервере, вне репозитория
            return None
        p = os.path.join(ROOT, path.lstrip('/'))
    else:
        p = os.path.join(os.path.dirname(page), path)
    p = os.path.normpath(p)
    if p == os.path.join(ROOT, 'base') or p.startswith(os.path.join(ROOT, 'base') + os.sep):
        return None  # webtrees на сервере, вне репозитория
    return p

def exists(p):
    if os.path.isdir(p):
        return os.path.exists(os.path.join(p, 'index.html'))
    return os.path.exists(p)

titles = defaultdict(list)
broken = defaultdict(list)
checked_links = 0
for page in pages:
    rel = os.path.relpath(page, ROOT)
    with open(page, encoding='utf-8', errors='replace') as fh:
        txt = fh.read()
    # тяжёлые встроенные данные (base64) не сканируем на ссылки
    scan = re.sub(r'data:[^"\')\s]{200,}', '', txt)
    for url in HREF.findall(scan):
        if url.startswith(('mailto:', 'tel:', 'javascript:', 'data:')) or '${' in url or '"+' in url or "'+" in url:
            continue
        p = resolve(page, url)
        if p is None:
            continue
        checked_links += 1
        if not exists(p):
            broken[url].append(rel)
    # HTML-гигиена
    head = txt[:4000]
    if '<html lang=' not in head:
        add('warn', 'a11y', rel, 'нет атрибута lang у <html>')
    if 'name="viewport"' not in head:
        add('error', 'mobile', rel, 'нет meta viewport — на телефоне страница будет мелкой')
    m = TITLE_RE.search(head)
    if not m or not m.group(1).strip():
        add('warn', 'seo', rel, 'нет <title>')
    else:
        titles[html.unescape(m.group(1).strip())].append(rel)
    n_h1 = len(H1_RE.findall(txt))
    if n_h1 != 1 and not rel.startswith('persons/') and not rel.startswith('families/'):
        add('warn', 'a11y', rel, f'заголовков h1: {n_h1} (нужен один)')
    ids = Counter(ID_RE.findall(scan))
    dup = [i for i, c in ids.items() if c > 1]
    if dup:
        add('warn', 'html', rel, 'повторяющиеся id: ' + ', '.join(dup[:5]))
    for img in IMG_RE.findall(scan):
        if not re.search(r'\salt\s*=', img):
            add('warn', 'a11y', rel, 'картинка без alt: ' + img[:80])
    if not re.search(r'<main[\s>]', txt) and not rel.startswith(('persons/', 'families/')):
        add('info', 'a11y', rel, 'нет ориентира <main> — экранному диктору труднее перейти к содержанию')

for url, where in sorted(broken.items()):
    add('error', 'links', where[0], f'битая ссылка {url} (страниц: {len(where)})')

for t, where in titles.items():
    if len(where) > 1 and not all(w.startswith(('persons/', 'families/')) for w in where):
        add('info', 'seo', where[0], f'одинаковый <title> «{t[:60]}» у {len(where)} страниц')

# --- скрытые лица и закрытые документы -----------------------------------
FORBIDDEN = [
    (r'Наталь[яи]\s+Александровн[аы]', 'Наталья Александровна (скрыта целиком)'),
    (r'Маложиленко\s+Наталь', 'Маложиленко Наталья (скрыта целиком)'),
    (r'Милин[аой]\s+М', 'Милина М. М. (скрыта)'),
    (r'МК\s*191[68]|МК191[68]', 'МК 1916/1918 (не публикуются)'),
    (r'ЗАГС\s*1916|ЗАГС1916', 'ЗАГС 1916–18 (не публикуется)'),
]
allfiles = []
for dp, dn, fn in os.walk(ROOT):
    for f in fn:
        if f.endswith(('.html', '.js', '.json', '.tsv', '.ged', '.txt', '.csv')):
            allfiles.append(os.path.join(dp, f))
hits = defaultdict(list)
for f in allfiles:
    try:
        with open(f, encoding='utf-8', errors='replace') as fh:
            t = fh.read()
    except Exception:
        continue
    for rx, name in FORBIDDEN:
        for m in re.finditer(rx, t):
            ctx = t[max(0, m.start() - 60): m.end() + 60].replace('\n', ' ')
            wide = t[max(0, m.start() - 600): m.end() + 600]
            hits[name].append((os.path.relpath(f, ROOT), ctx, wide))
for name, lst in hits.items():
    # МК 1916/1918 и ЗАГС разрешено упоминать как документ в перечне (без людей)
    if name.startswith(('МК 1916', 'ЗАГС')):
        # Запрет касается книг Краснянки 1916–1918 и ЗАГС волости (ГАСО 637-15-42). МК 1916 других сёл
        # (напр. Гиагинской, НАРА 77-2-97) пользователь опубликовал сам (PR 31, В80) — их не считаем.
        lst = [x for x in lst if not x[0].startswith(('places/documents/', 'sources/'))
               and not re.search(r'не публику|закрыт|только в закрытом', x[1])
               and not re.search(r'Гиагинск|Вознесенск|НАРА|Маложиленко', x[2])]
        level = 'warn'
    else:
        level = 'error'
    for f, ctx, *_ in lst[:5]:
        add(level, 'privacy', f, f'{name}: …{ctx}…')
    if len(lst) > 5:
        add(level, 'privacy', lst[5][0], f'{name}: ещё {len(lst) - 5} совпадений')

# --- счётчики --------------------------------------------------------------
n_persons = len([p for p in os.listdir(os.path.join(ROOT, 'persons')) if p.endswith('.html') and p != 'index.html'])
n_fam = len([p for p in os.listdir(os.path.join(ROOT, 'families')) if p.endswith('.html') and p != 'index.html'])
def fmt(n):
    return f'{n:,}'.replace(',', '[   ]?')
count_claims = {
    'жителей (страниц /persons/)': (n_persons, r'(\d[\d   ]*\d)\s*(?:человек|жител|персон)'),
    'семей (страниц /families/)': (n_fam, r'(\d[\d   ]*\d)\s*сем(?:ей|ьи)'),
}
for name, (real, rx) in count_claims.items():
    for page in ['index.html', 'persons/index.html', 'about/index.html', 'places/index.html', 'sources/index.html']:
        p = os.path.join(ROOT, page)
        if not os.path.exists(p):
            continue
        t = re.sub(r'<[^>]+>', ' ', open(p, encoding='utf-8').read())
        t = re.sub(r'<script.*?</script>', '', t, flags=re.S)
        for m in re.finditer(rx, t):
            v = int(re.sub(r'\D', '', m.group(1)))
            if 1000 <= v and abs(v - real) > 0 and abs(v - real) / real < 0.5:
                add('warn', 'counts', page, f'на странице «{m.group(0).strip()}», а {name}: {real}')

# --- перечень документов против опубликованных индексов -------------------
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_indexes
    DOCS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'documents.json'), encoding='utf-8'))
    bykey = {pl['key']: pl for pl in DOCS['places']}
    for ix in build_indexes.registry():
        if ix['k'] in ('ПМВ', 'Репрессии'):      # выборки из современных баз (gwar.mil.ru, roots.in.ua), не архивные дела
            continue
        pl = bykey.get(ix['place'])
        if not pl:
            add('warn', 'documents', 'places/documents/index.html', f'индекс {ix["place"]} {ix["k"]} {ix["y"]} опубликован, а села нет в перечне документов')
            continue
        ds = [d for d in pl['docs'] if d['k'] == ix['k'] and d['y1'] == int(str(ix['y'])[:4])]
        if not ds:
            add('warn', 'documents', 'places/documents/index.html', f'{pl["name"]}: индекс {ix["k"]} {ix["y"]} опубликован, а в перечне такого документа нет')
        elif not any(d['st'] in ('full', 'part') and not d.get('noix') for d in ds):
            add('warn', 'documents', 'places/documents/index.html', f'{pl["name"]}: индекс {ix["k"]} {ix["y"]} опубликован, а в перечне состояние «{ds[0]["st"]}» и нет ссылки на индекс')
    # страницы индексов, которые лежат в site/, но выпали из manifest.json (так бывает, когда параллельные
    # ветки сливаются со старой копией manifest): страница остаётся, а из списков и «Жителей» документ пропадает
    reg = {(ix['place'], ix['slug']) for ix in build_indexes.registry()}
    for pl in sorted(os.listdir(os.path.join(ROOT, 'places'))):
        d = os.path.join(ROOT, 'places', pl, 'index')
        if os.path.isdir(d):
            for slug in sorted(os.listdir(d)):
                if os.path.isdir(os.path.join(d, slug)) and (pl, slug) not in reg:
                    add('warn', 'documents', f'places/{pl}/index/{slug}/index.html',
                        'страница индекса есть, а в manifest.json/build_indexes.py документа нет — проверь, не потерялась ли запись при слиянии')
except Exception as e:
    add('info', 'documents', 'places/documents/index.html', f'сверка перечня с индексами не выполнена: {e}')

# --- итог ------------------------------------------------------------------
lv = Counter(i[0] for i in issues)
cats = Counter((i[0], i[1]) for i in issues)
print(f'# Аудит сайта: {len(pages)} страниц, {checked_links} внутренних ссылок проверено')
print(f'Ошибок: {lv["error"]}, предупреждений: {lv["warn"]}, заметок: {lv["info"]}\n')
for level in ('error', 'warn', 'info'):
    rows = [i for i in issues if i[0] == level]
    if not rows:
        continue
    print(f'## {level}')
    bycat = defaultdict(list)
    for r in rows:
        bycat[r[1]].append(r)
    for c, rs in bycat.items():
        print(f'### {c} ({len(rs)})')
        for r in rs[:25]:
            print(f'- `{r[2]}` — {r[3]}')
        if len(rs) > 25:
            print(f'- … ещё {len(rs) - 25}')
print('\n## Внешние адреса (хост: ссылок)')
for h, c in EXT_HOSTS.most_common(15):
    print(f'- {h}: {c}')
if OUT_JSON:
    json.dump({'pages': len(pages), 'links': checked_links,
               'issues': [dict(zip(('level', 'cat', 'page', 'msg'), i)) for i in issues],
               'external_hosts': EXT_HOSTS.most_common()}, open(OUT_JSON, 'w'), ensure_ascii=False, indent=1)
sys.exit(1 if lv['error'] else 0)
