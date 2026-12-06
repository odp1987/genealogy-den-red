# tools/ — сборка сайта из GEDCOM

Сайт целиком генерируется из древа. Руками правятся шаблоны рендерера здесь, а не готовые HTML на сайте.

| Файл | Что это |
|---|---|
| `trees/Осышные.ged` | Источник древа, GEDCOM 7.0: 84 персоны, 21 семья. Открытая копия без сведений о живущих — `site/osyshnye-v7.ged`, её отдаёт кнопка «⬇ GEDCOM». |
| `trees/photos/Осышные/25.jpg` | Фото по папкам древ. |
| `render_genealogy.py` | GEDCOM → `site/people/index.html` (справочник рода) + `site/tree/index.html` (схема древа на Topola, см. `tools/tree_js/README.md`); в конце вызывает `build_pages.py`. Данные и GEDCOM вшиваются в HTML (base64), внешних CDN нет, сайт работает офлайн. |
| `build_pages.py` | Страницы сайта: главная, `rod/`, `places/` (+ `krasnopolye/`, `krasnyanka/`), `surnames/`, `sources/`, `about/` и общий стиль `assets/site.css`. Тексты и вёрстка правятся здесь. |
| `data/krasnopolye_1850.json` | Сводные данные РС 1850: дворы, фамилии, источники. Выгружаются из рабочей базы (xlsx) скриптом `export_site_data.py` из закрытого репозитория исследования. |
| `build_persons.py` | Страницы жителей `persons/<ID>.html` и поиск `persons/` из GEDCOM рабочей базы `data/krasnopolye_base.ged` (в нём нет живущих людей). |
| `build_indexes.py` | Поимённые индексы документов `places/<НП>/index/<код>/` и список `places/indexes/`. Краснополье и Краснянка описаны в коде, остальные документы — в `data/indexes/manifest.json`. |
| `build_residents.py` | «Жители по документам»: `places/<НП>/people/` — все люди НП из всех индексов (строка на человека, документ, кадр) + страницы НП без своей страницы (`page: auto` в `data/indexes/places.json`). |
| `data/indexes/places.json` | Реестр НП: имя, регион, регулярные выражения для колонки места в TSV. Новый НП из документов — строка здесь. |
| `sync_indexes.py` | Забирает свежие TSV из закрытого genealogy-research (самая свежая версия среди всех веток) по `manifest.json` и по файлам-спутникам `<имя>.site.json`; печатает неописанные TSV. Пути МК 1916/1918, ЗАГС и research/private не публикуются никогда. |
| `requirements.txt` | Единственная зависимость: `python-gedcom==1.1.0`. |

## Новые индексы
```
python3 tools/sync_indexes.py ../genealogy-research --fetch   # копии TSV + manifest
```
Затем обычная сборка. Новый документ: строка в `data/indexes/manifest.json` (или спутник `.site.json` рядом с TSV в genealogy-research), новый НП — строка в `data/indexes/places.json`.

## Сборка
```
python3 -m venv venv && venv/bin/pip install -r tools/requirements.txt
venv/bin/python tools/render_genealogy.py
```
Выход: все страницы в `site/` (скрипт печатает `OK:` для каждой). Файл `site/osyshnye-v7.ged` скрипт пишет сам: это открытая выгрузка, записи живущих людей в ней заменены заглушкой (см. `docs/CLAUDE.md`).

