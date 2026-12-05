// Обёртка над Topola (https://github.com/PeWu/topola, Apache-2.0) для сайта «Род Осышных».
// Сборка: см. tools/tree_js/README.md → site/assets/site-tree.js (один файл, без CDN).
import * as topola from 'topola';
import {select} from 'd3-selection';
import {zoom as d3zoom, zoomIdentity} from 'd3-zoom';

const CSS = `
.st-box{position:relative;overflow:hidden;touch-action:none;cursor:grab;background:#fffdf8;border:1px solid #ddd2bd;border-radius:12px}
.st-box:active{cursor:grabbing}
.st-stage{position:absolute;inset:0}
.st-stage svg{position:absolute;left:0;top:0;transform-origin:0 0;overflow:visible}
.st-box .detailed text{font-family:system-ui,"Segoe UI",Roboto,sans-serif;fill:#23201b}
.st-box .detailed .name{font-size:12.5px}
.st-box .detailed rect.border{stroke:#b9aa8c;stroke-width:1.2px}
.st-box .detailed rect.bysex{fill:#f3efe6}
.st-box .detailed rect.bysex.male{fill:#e6edf4}
.st-box .detailed rect.bysex.female{fill:#f6e7e1}
.st-box .detailed rect.family{fill:#fffdf8}
.st-box .link{stroke:#9c8f76;stroke-width:1.3px}
.st-box .detailed a .name{fill:#8c3b2a;text-decoration:underline}
.st-box g.st-focus rect.border{stroke:#8c3b2a;stroke-width:3px}
.st-ctl{position:absolute;right:10px;bottom:10px;display:flex;flex-direction:column;gap:6px;z-index:2}
.st-ctl button{width:40px;height:40px;border-radius:10px;border:1px solid #ddd2bd;background:#fff;color:#8c3b2a;font-size:20px;line-height:1;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.st-ctl button:hover,.st-ctl button:focus-visible{border-color:#8c3b2a;outline:none}
`;
let cssDone = false;

const TYPES = {hourglass: topola.HourglassChart, relatives: topola.RelativesChart, descendants: topola.DescendantChart};

export function mount(box, opt) {
  // box: элемент-окно (position:relative, фиксированная высота). opt: {json, start, type, href(id), onPick(id)}
  if (!cssDone) { const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st); cssDone = true; }
  box.classList.add('st-box');
  const stage = document.createElement('div'); stage.className = 'st-stage';
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.id = 'st' + Math.random().toString(36).slice(2, 8);
  stage.appendChild(svg); box.appendChild(stage);
  const ctl = document.createElement('div'); ctl.className = 'st-ctl';
  ctl.innerHTML = '<button type="button" data-z="in" title="Крупнее" aria-label="Крупнее">+</button><button type="button" data-z="out" title="Мельче" aria-label="Мельче">−</button><button type="button" data-z="fit" title="Показать целиком" aria-label="Показать целиком">⤢</button>';
  box.appendChild(ctl);

  let type = opt.type || 'hourglass', start = opt.start, size = [0, 0], chart = null;
  const z = d3zoom().scaleExtent([0.15, 2.5]).on('zoom', (e) => { svg.style.transform = `translate(${e.transform.x}px,${e.transform.y}px) scale(${e.transform.k})`; });
  const sel = select(box); sel.call(z).on('dblclick.zoom', null);

  function measure() {
    const b = svg.getBBox();
    size = [b.width + 40, b.height + 40];
    svg.setAttribute('width', size[0]); svg.setAttribute('height', size[1]);
    svg.setAttribute('viewBox', `${b.x - 20} ${b.y - 20} ${size[0]} ${size[1]}`);
    return b;
  }
  function nodeBox(id) {
    for (const g of svg.querySelectorAll('g')) {
      const d = g.__data__;
      if (d && d.indi && d.indi.id === id && g.querySelector('rect')) {
        const sb = svg.getBoundingClientRect(), r = g.getBoundingClientRect(), k = currentK();
        return {x: (r.left - sb.left) / k, y: (r.top - sb.top) / k, w: r.width / k, h: r.height / k};
      }
    }
    return null;
  }
  function currentK() { const t = box.__zoom; return t ? t.k : 1; }
  function fitScale() { const W = box.clientWidth, H = box.clientHeight; return Math.min(W / size[0], H / size[1], 1); }
  function fit(anim) {
    const W = box.clientWidth, H = box.clientHeight, k = fitScale();
    (anim ? sel.transition().duration(350) : sel).call(z.transform, zoomIdentity.translate((W - size[0] * k) / 2, Math.max(0, (H - size[1] * k) / 2)).scale(k));
  }
  function centerOn(id, k, anim) {
    const W = box.clientWidth, H = box.clientHeight, n = nodeBox(id);
    if (!n) return fit(anim);
    const y = type === 'descendants' ? 24 - n.y * k : H / 2 - (n.y + n.h / 2) * k;
    const t = zoomIdentity.translate(W / 2 - (n.x + n.w / 2) * k, y).scale(k);
    (anim ? sel.transition().duration(350) : sel).call(z.transform, t);
  }
  // Если целиком древо читается (масштаб ≥ 0,6) — показываем целиком, иначе крупно вокруг выбранного человека.
  function view(anim) {
    const k = fitScale();
    if (k >= 0.6) fit(anim); else centerOn(start, box.clientWidth < 600 ? 0.6 : 0.75, anim);
  }
  function show(id, t) {
    if (t && t !== type) { type = t; chart = null; }
    if (id) start = id;
    render();
    view(true);
  }
  function render() {
    if (!chart) {
      svg.innerHTML = '';
      chart = topola.createChart({
        json: opt.json, chartType: TYPES[type], renderer: topola.DetailedRenderer,
        svgSelector: '#' + svg.id, animate: false, updateSvgSize: false, locale: 'ru',
        colors: topola.ChartColors.COLOR_BY_SEX, expanders: type !== 'hourglass',
        indiHrefFunc: opt.href, indiCallback: (i) => { if (opt.onPick) opt.onPick(i.id); },
      });
    }
    chart.render({startIndi: start});
    for (const g of svg.querySelectorAll('g.st-focus')) g.classList.remove('st-focus');
    for (const g of svg.querySelectorAll('g')) { const d = g.__data__; if (d && d.indi && d.indi.id === start && g.querySelector(':scope > rect.border, :scope > g > rect.border')) { g.classList.add('st-focus'); break; } }
    measure();
  }
  ctl.addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.z === 'fit') fit(true);
    else sel.transition().duration(200).call(z.scaleBy, b.dataset.z === 'in' ? 1.3 : 1 / 1.3);
  });
  render(); view(false);
  return {show, fit: () => fit(true), get start() { return start; }, get type() { return type; }};
}
