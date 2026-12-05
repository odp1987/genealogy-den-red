# tools/ — сборка сайта из GEDCOM

Сайт целиком генерируется из древа. Руками правятся шаблоны рендерера здесь, а не готовые HTML на сайте.

| Файл | Что это |
|---|---|
| `trees/Осышные.ged` | Источник древа, GEDCOM 7.0: 84 персоны, 21 семья. Байт-в-байт совпадает с `site/osyshnye-v7.ged` — той копией, что отдаётся кнопкой «⬇ GEDCOM». |
| `trees/photos/Осышные/25.jpg` | Фото по папкам древ. |
| `render_genealogy.py` | GEDCOM → `site/people/index.html` (справочник рода) + `site/tree/index.html` (классическое древо); в конце вызывает `build_pages.py`. Данные и GEDCOM вшиваются в HTML (base64), внешних CDN нет, сайт работает офлайн. |
| `build_pages.py` | Страницы сайта: главная, `rod/`, `places/` (+ `krasnopolye/`, `krasnyanka/`), `surnames/`, `sources/`, `about/` и общий стиль `assets/site.css`. Тексты и вёрстка правятся здесь. |
| `data/krasnopolye_1850.json` | Сводные данные РС 1850: дворы, фамилии, источники. Выгружаются из рабочей базы (xlsx) скриптом `export_site_data.py` из закрытого репозитория исследования. |
| `build_persons.py` | Страницы жителей `persons/<ID>.html` и поиск `persons/` из GEDCOM рабочей базы `data/krasnopolye_base.ged` (в нём нет живущих людей). |
| `requirements.txt` | Единственная зависимость: `python-gedcom==1.1.0`. |

## Сборка
```
python3 -m venv venv && venv/bin/pip install -r tools/requirements.txt
venv/bin/python tools/render_genealogy.py
```
Выход: все страницы в `site/` (скрипт печатает `OK:` для каждой). Файл `site/osyshnye-v7.ged` скрипт не пишет: после правки древа скопируйте `tools/trees/Осышные.ged` → `site/osyshnye-v7.ged` руками.

