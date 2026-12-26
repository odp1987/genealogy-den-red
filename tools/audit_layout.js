// Ночной аудит вёрстки: открывает ключевые страницы собранного site/ в Chromium на ширине
// компьютера и телефона, ищет горизонтальную прокрутку страницы, ошибки JavaScript и
// слишком мелкие для пальца элементы управления. Запуск: node tools/audit_layout.js [site_dir]
// (нужен пакет playwright; в облачной среде Claude он уже установлен глобально: NODE_PATH=$(npm root -g)).
const { chromium } = require('playwright');
const path = require('path');
const SITE = path.resolve(process.argv[2] || path.join(__dirname, '..', 'site')) + '/';
const PAGES = ['index.html', 'rod/index.html', 'tree/index.html', 'people/index.html', 'places/index.html',
  'places/krasnopolye/index.html', 'places/krasnyanka/index.html', 'places/saltovo/index.html', 'places/stary-saltov/index.html',
  'places/documents/index.html', 'places/indexes/index.html', 'places/krasnopolye/index/rs1850/index.html',
  'places/krasnopolye/people/index.html', 'places/krasnopolye/sotnya-1762/index.html', 'persons/index.html', 'persons/P00001.html',
  'families/index.html', 'surnames/index.html', 'sources/index.html', 'about/index.html', 'contact/index.html', 'places/ternovoe/index.html', 'places/iordanovka/index.html', 'places/iordanovka/people/index.html', 'places/saltovo/index/mk1914/index.html', 'places/giaginskaya/index.html', 'places/saltovo/index/rs1835/index.html', 'chronicle/index.html', 'byt/index.html', 'places/orlov-gai/index.html', 'places/nizhnyaya-syrovatka/index.html', 'places/moshurov/index.html', 'places/vasilyevka/index.html', 'photos/index.html', 'places/pokrovskaya/people/index.html', 'places/skazki1795/index.html', 'places/aleksandrovsk/index.html', 'places/novaya-vodolaga/people/index.html', 'places/krasnopolye/index/mk1901/index.html', 'places/kharkovsky-polk/index.html', 'places/krasnaya-shikhova/people/index.html', 'places/karaman/index.html', 'places/krasnopolye/index/repressii/index.html', 'places/saltovo/index/pmv1914/index.html'];
(async () => {
  const b = await chromium.launch();
  const out = [];
  for (const [vp, size] of [['компьютер', { width: 1366, height: 900 }], ['телефон', { width: 390, height: 844 }]]) {
    const queue = [...PAGES], ctx = await b.newContext({ viewport: size });
    await Promise.all([1, 2, 3].map(async () => {
    const pg = await ctx.newPage();
    let errs = [];
    pg.on('pageerror', e => errs.push(e.message));
    pg.on('console', m => { if (m.type() === 'error' && !/favicon|ERR_FILE_NOT_FOUND/.test(m.text())) errs.push(m.text()); });
    while (queue.length) {
      const p = queue.shift();
      errs = [];
      try { await pg.goto('file://' + SITE + p, { waitUntil: 'load', timeout: 60000 }); } catch (e) { out.push({ vp, p, error: 'не открылась: ' + e.message }); continue; }
      await pg.waitForTimeout(500);
      const r = await pg.evaluate(() => {
        const de = document.documentElement, W = de.clientWidth;
        const over = de.scrollWidth - W;
        let culprit = '';
        if (over > 1) {   // какой блок распирает страницу: прячем по очереди детей body
          const walk = (el, depth) => { for (const c of el.children) { const d = c.style.display; c.style.display = 'none';
            const v = de.scrollWidth - de.clientWidth; c.style.display = d;
            if (v < over) { culprit = c.tagName.toLowerCase() + (c.className ? '.' + String(c.className).split(' ')[0] : '') + ' «' + c.textContent.trim().slice(0, 40) + '»'; if (depth < 6) walk(c, depth + 1); return; } } };
          walk(document.body, 0);
        }
        const tiny = [...document.querySelectorAll('main a, main button, main input, main select')].filter(e => {
          const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0 && b.height < 20 && !e.closest('td,p,li,.essay-src,sup'); }).length;
        const nv = document.querySelector('.nav nav'), cut = nv ? nv.scrollWidth - nv.clientWidth : 0;
        return { over, culprit, tiny, cut, h1: document.querySelectorAll('h1').length };
      });
      out.push({ vp, p, ...r, errs });
    }
    }));
  }
  await b.close();
  let bad = 0;
  console.log('# Вёрстка (Chromium, компьютер 1366 и телефон 390 px)');
  for (const r of out) {
    const msg = [];
    if (r.error) msg.push(r.error);
    if (r.over > 1) msg.push(`страница шире экрана на ${r.over} px (${r.culprit})`);
    if (r.errs && r.errs.length) msg.push('ошибки JS: ' + r.errs.slice(0, 2).join(' | '));
    if (r.vp === 'компьютер' && r.cut > 1) msg.push(`пункты меню не помещаются, обрезано ${r.cut} px`);
    if (r.vp === 'телефон' && r.tiny > 0) msg.push(`мелких элементов управления (<20 px): ${r.tiny}`);
    if (msg.length) { bad += (r.error || r.over > 1 || (r.errs && r.errs.length)) ? 1 : 0; console.log(`- ${r.vp}, \`${r.p}\`: ${msg.join('; ')}`); }
  }
  if (!out.some(r => r.error || r.over > 1 || (r.errs && r.errs.length))) console.log('- Горизонтальной прокрутки и ошибок JS нет.');
  process.exit(bad ? 1 : 0);
})();
