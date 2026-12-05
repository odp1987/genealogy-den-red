# Схема древа (Topola)

`site/assets/site-tree.js` — один файл без CDN: библиотека [Topola](https://github.com/PeWu/topola) (Apache-2.0)
и обёртка `site-tree.js` (масштаб, перетаскивание, кнопки, цвета сайта).

Используется на страницах:
- `/tree/` — «Предки и потомки» (песочные часы) или «Все родственники» вокруг выбранного человека
  (страницу пишет `tools/render_genealogy.py`);
- `/families/<код>.html` — потомки главы семьи, под схемой остаётся список (`tools/build_families.py`).

Данные для схемы готовит `tools/topola_data.py` из тех же данных, что и страницы (живущие уже скрыты).

Пересобрать файл после правки `site-tree.js` или обновления Topola:
```
cd tools/tree_js && npm install && npm run build
```
Собранный `site/assets/site-tree.js` коммитится в репозиторий; сервер ничего не собирает.
