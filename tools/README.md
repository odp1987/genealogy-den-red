# tools/ — сборка сайта из GEDCOM

Сайт целиком генерируется из древа. Руками правятся шаблоны рендерера здесь, а не готовые HTML на сайте.

| Файл | Что это |
|---|---|
| `trees/Осышные.ged` | Источник древа, GEDCOM 7.0: 58 персон, 14 семей, 102 ссылки на источники. Байт-в-байт совпадает с `site/osyshnye-v7.ged` — той копией, что отдаётся кнопкой «⬇ GEDCOM». |
| `trees/photos/Осышные/25.jpg` | Фото по папкам древ. |
| `render_genealogy.py` | GEDCOM → `site/index.html` (справочник рода) + `site/tree/index.html` (классическое древо). Данные и GEDCOM вшиваются в HTML (base64), внешних CDN нет, сайт работает офлайн. |
| `requirements.txt` | Единственная зависимость: `python-gedcom==1.1.0`. |

## Сборка
```
python3 -m venv venv && venv/bin/pip install -r tools/requirements.txt
venv/bin/python tools/render_genealogy.py site/index.html
```
Выход: `site/index.html` и `site/tree/index.html`. Файл `site/osyshnye-v7.ged` скрипт не пишет: после правки древа скопируйте `tools/trees/Осышные.ged` → `site/osyshnye-v7.ged` руками.

Проверено 03.12.2026: чистый venv с `python-gedcom 1.1.0` из PyPI собирает `index.html` и `tree/index.html` байт-в-байт с живым сайтом.
