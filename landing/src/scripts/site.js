// Tuyi Astro landing: live blueprint drawing, single-page zh/en toggle, scroll reveal, copy, terminal, stars.
(() => {
  const CONTENT = window.__TUYI_CONTENT__ || {};
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  const SVG = 'http://www.w3.org/2000/svg';

  let uiLang = 'zh';
  let termVersion = 0;

  const pick = (obj, path) =>
    path.split('.').reduce((acc, part) => (acc == null ? undefined : acc[part]), obj);

  // ---------- single-page zh / en toggle (zero URL suffix) ----------
  function applyLang(lang, persist = true) {
    const dict = CONTENT[lang];
    if (!dict) return;
    uiLang = lang;
    document.documentElement.lang = dict.langAttr;
    document.title = dict.title;
    const desc = document.querySelector('meta[name="description"]');
    if (desc) desc.setAttribute('content', dict.description);
    document.querySelectorAll('[data-t]').forEach((el) => {
      const val = pick(dict, el.dataset.t);
      if (typeof val === 'string') el.textContent = val;
    });
    document.querySelectorAll('[data-h]').forEach((el) => {
      const val = pick(dict, el.dataset.h);
      if (typeof val === 'string') el.innerHTML = val;
    });
    if (persist) {
      try {
        localStorage.setItem('tuyi-lang', lang);
      } catch (_) {}
    }
    termVersion++;
    restartTerminal();
  }

  document.querySelectorAll('[data-toggle-lang]').forEach((btn) => {
    btn.addEventListener('click', () => {
      applyLang(uiLang === 'zh' ? 'en' : 'zh', true);
    });
  });

  // ---------- the live drawing ----------
  const NAMES = {
    zh: '中文',
    en: 'English',
    es: 'Español',
    fr: 'Français',
    de: 'Deutsch',
    ja: '日本語',
    ko: '한국어',
    ru: 'Русский',
  };
  const CYCLE = ['en', 'ja', 'ko', 'es', 'fr', 'de', 'ru', 'zh'];
  const NOISE = {
    latin: 'abcdefghijklmnopqrstuvwxyz',
    ru: 'абвгдежзиклмнопрстуфхцчшщыэюя',
    ja: 'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホ',
    ko: '가나다라마바사아자차카타파하회의실복도',
    zh: '图纸译文字线墙板室门窗柜电地面层框梁柱轴',
  };

  const LABELS = [
    ['room', 270, 252, 'middle', {
      zh: '会议室', en: 'Meeting room', es: 'Sala de reuniones', fr: 'Salle de réunion',
      de: 'Besprechungsraum', ja: '会議室', ko: '회의실', ru: 'Переговорная' }],
    ['room', 530, 258, 'middle', {
      zh: '办公室', en: 'Office', es: 'Oficina', fr: 'Bureau', de: 'Büro', ja: '事務室', ko: '사무실', ru: 'Офис' }],
    ['room', 742, 258, 'middle', {
      zh: '储藏室', en: 'Storage', es: 'Almacén', fr: 'Rangement', de: 'Lager', ja: '倉庫', ko: '창고', ru: 'Кладовая' }],
    ['small', 480, 311, 'middle', {
      zh: '走廊', en: 'Corridor', es: 'Pasillo', fr: 'Couloir', de: 'Flur', ja: '廊下', ko: '복도', ru: 'Коридор' }],
    ['room', 300, 398, 'middle', {
      zh: '机房', en: 'Equipment room', es: 'Sala de equipos', fr: 'Local technique',
      de: 'Technikraum', ja: '機械室', ko: '기계실', ru: 'Техпомещение' }],
    ['', 142, 448, 'start', {
      zh: '剪力墙', en: 'Shear wall', es: 'Muro de cortante', fr: 'Voile de contreventement',
      de: 'Aussteifungswand', ja: '耐震壁', ko: '전단벽', ru: 'Диафрагма жёсткости' }],
    ['', 776, 365, 'end', {
      zh: '配电箱', en: 'Distribution board', es: 'Cuadro eléctrico', fr: 'Tableau électrique',
      de: 'Verteilerkasten', ja: '分電盤', ko: '분전반', ru: 'Электрощит' }],
    ['', 786, 421, 'end', {
      zh: '接地', en: 'Grounding', es: 'Puesta a tierra', fr: 'Mise à la terre', de: 'Erdung',
      ja: '接地', ko: '접지', ru: 'Заземление' }],
    ['title', 538, 520, 'start', {
      zh: '平面布置图', en: 'Floor plan', es: 'Planta de distribución', fr: "Plan d'aménagement",
      de: 'Grundriss', ja: '平面配置図', ko: '평면 배치도', ru: 'План расстановки' }],
    ['small', 120, 520, 'start', {
      zh: '比例 1:100', en: 'Scale 1:100', es: 'Escala 1:100', fr: 'Échelle 1:100',
      de: 'Maßstab 1:100', ja: '縮尺 1:100', ko: '축척 1:100', ru: 'Масштаб 1:100' }],
  ];

  const PLAN = `
<defs>
  <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <line x1="0" y1="0" x2="0" y2="6" stroke="#ffb340" stroke-width="1.2" />
  </pattern>
  <linearGradient id="trail" x1="0" x2="1" y1="0" y2="0">
    <stop offset="0" stop-color="#64d2ff" stop-opacity="0" />
    <stop offset="1" stop-color="#64d2ff" stop-opacity="0.2" />
  </linearGradient>
  <linearGradient id="beam" x1="0" x2="0" y1="0" y2="1">
    <stop offset="0" stop-color="#64d2ff" stop-opacity="0" />
    <stop offset="0.15" stop-color="#b8ecff" />
    <stop offset="0.85" stop-color="#b8ecff" />
    <stop offset="1" stop-color="#64d2ff" stop-opacity="0" />
  </linearGradient>
</defs>
<g class="axis">
  <line x1="120" y1="36" x2="120" y2="474" /><line x1="420" y1="36" x2="420" y2="474" />
  <line x1="640" y1="36" x2="640" y2="474" /><line x1="840" y1="36" x2="840" y2="474" />
  <circle cx="120" cy="22" r="13" /><circle cx="420" cy="22" r="13" />
  <circle cx="640" cy="22" r="13" /><circle cx="840" cy="22" r="13" />
  <text x="120" y="26" text-anchor="middle">1</text><text x="420" y="26" text-anchor="middle">2</text>
  <text x="640" y="26" text-anchor="middle">3</text><text x="840" y="26" text-anchor="middle">4</text>
</g>
<g class="dim">
  <line x1="120" y1="58" x2="840" y2="58" />
  <line x1="120" y1="52" x2="120" y2="64" /><line x1="420" y1="52" x2="420" y2="64" />
  <line x1="640" y1="52" x2="640" y2="64" /><line x1="840" y1="52" x2="840" y2="64" />
  <text x="270" y="50" text-anchor="middle">6000</text><text x="530" y="50" text-anchor="middle">4500</text>
  <text x="740" y="50" text-anchor="middle">4000</text>
</g>
<rect class="shear" x="112" y="330" width="16" height="130" />
<rect class="wall" x="120" y="80" width="720" height="380" />
<path class="wall thin" d="M420 80V280M640 80V280M480 330V460
  M120 280H300M340 280H520M560 280H720M760 280H840
  M120 330H240M280 330H600M640 330H840" />
<path class="door" d="M300 280A40 40 0 0 0 340 240M520 280A40 40 0 0 0 560 240M720 280A40 40 0 0 0 760 240
  M240 330A40 40 0 0 1 280 370M600 330A40 40 0 0 1 640 370" />
<g class="furn">
  <rect x="200" y="140" width="140" height="62" rx="4" />
  <circle cx="225" cy="128" r="7" /><circle cx="270" cy="128" r="7" /><circle cx="315" cy="128" r="7" />
  <circle cx="225" cy="214" r="7" /><circle cx="270" cy="214" r="7" /><circle cx="315" cy="214" r="7" />
  <rect x="448" y="110" width="64" height="32" /><rect x="548" y="110" width="64" height="32" />
  <rect x="448" y="178" width="64" height="32" /><rect x="548" y="178" width="64" height="32" />
  <rect x="664" y="100" width="22" height="120" /><rect x="796" y="100" width="22" height="120" />
  <rect x="160" y="350" width="60" height="26" /><rect x="380" y="350" width="60" height="26" />
</g>
<g class="sym">
  <rect x="790" y="346" width="32" height="24" /><path d="M790 346L822 370" />
  <path d="M806 384V408M792 408H820M797 414H815M802 420H810" />
</g>
<rect class="block" x="520" y="486" width="320" height="56" />
<line class="block" x1="770" y1="486" x2="770" y2="542" />
<text class="code" x="805" y="519" text-anchor="middle">A-101</text>
<g class="labels"></g>
<g class="beam" style="display:none">
  <rect x="-110" y="0" width="110" height="560" fill="url(#trail)" />
  <rect class="scan" x="-1" y="0" width="2" height="560" fill="url(#beam)" />
</g>`;

  const stage = document.querySelector('[data-stage]');
  if (stage) {
    const svg = stage.querySelector('svg');
    svg.innerHTML = PLAN;
    const group = svg.querySelector('.labels');
    const beam = svg.querySelector('.beam');
    const prefix = stage.querySelector('[data-prefix]');
    const fromEl = stage.querySelector('[data-from]');
    const toEl = stage.querySelector('[data-to]');
    const pills = [...document.querySelectorAll('[data-lang]')];

    const nodes = LABELS.map(([cls, x, y, anchor, words]) => {
      const text = document.createElementNS(SVG, 'text');
      text.setAttribute('class', `lbl ${cls}`.trim());
      text.setAttribute('x', x);
      text.setAttribute('y', y);
      text.setAttribute('text-anchor', anchor);
      text.textContent = words.zh;
      group.appendChild(text);
      return { text, words };
    });

    let current = 'zh';
    let running = false;
    let pending = '';
    let touched = 0;
    let holdTimer = 0;
    let visible = false;
    let started = false;

    const noiseFor = (lang) =>
      lang === 'ru' ? NOISE.ru : lang === 'ja' ? NOISE.ja : lang === 'ko' ? NOISE.ko : lang === 'zh' ? NOISE.zh : NOISE.latin;

    function scramble(word, shown, lang) {
      const pool = noiseFor(lang);
      let out = word.slice(0, shown);
      for (let i = shown; i < word.length; i++) {
        out += word[i] === ' ' ? ' ' : pool[Math.floor(Math.random() * pool.length)];
      }
      return out;
    }

    function paintHud(from, to, done) {
      const shown = done ? to : from;
      if (prefix.dataset.lang !== shown) {
        prefix.dataset.lang = shown;
        prefix.textContent = shown === 'zh' ? '' : `${shown}_`;
        prefix.classList.remove('prefix');
        void prefix.offsetWidth;
        prefix.classList.add('prefix');
      }
      fromEl.textContent = NAMES[from];
      if (toEl.dataset.lang !== to) {
        toEl.dataset.lang = to;
        toEl.textContent = NAMES[to];
        toEl.classList.remove('pop');
        void toEl.offsetWidth;
        toEl.classList.add('pop');
      }
      pills.forEach((pill) => {
        pill.setAttribute('aria-pressed', pill.dataset.lang === shown ? 'true' : 'false');
      });
    }

    function scheduleNext() {
      clearTimeout(holdTimer);
      if (reduce.matches) return;
      const wait = Math.max(2600, touched + 9000 - performance.now());
      holdTimer = setTimeout(() => {
        if (!visible) return;
        const index = CYCLE.indexOf(current);
        go(CYCLE[(index + 1) % CYCLE.length]);
      }, wait);
    }

    function go(target) {
      if (target === current) return;
      if (running) {
        pending = target;
        return;
      }
      const from = current;
      paintHud(from, target, false);
      if (reduce.matches) {
        nodes.forEach((n) => (n.text.textContent = n.words[target]));
        current = target;
        paintHud(target, target, true);
        return;
      }
      running = true;
      const SWEEP = 2600;
      const TYPE = 460;
      const FLASH = 700;
      const X0 = -20;
      const X1 = 990;
      const starts = nodes.map((n) => {
        let left = 0;
        try {
          left = n.text.getBBox().x;
        } catch (_) {}
        return ((left - X0) / (X1 - X0)) * SWEEP;
      });
      const begin = performance.now();
      beam.style.display = '';
      const tick = (now) => {
        const t = now - begin;
        const x = X0 + (X1 - X0) * Math.min(1, t / SWEEP);
        beam.setAttribute('transform', `translate(${x} 0)`);
        let finished = 0;
        nodes.forEach((n, i) => {
          const word = n.words[target];
          const local = t - starts[i];
          if (local < 0) return;
          const typed = Math.floor((local / TYPE) * word.length);
          if (typed < word.length) {
            n.text.classList.add('live');
            n.text.textContent = scramble(word, Math.max(0, typed), target);
          } else {
            n.text.classList.remove('live');
            n.text.textContent = word;
            n.text.classList.toggle('flash', local < TYPE + FLASH);
            if (local >= TYPE + FLASH) finished++;
          }
        });
        if (finished === nodes.length && t > SWEEP) {
          beam.style.display = 'none';
          running = false;
          current = target;
          paintHud(from, target, true);
          if (pending && pending !== current) {
            const p = pending;
            pending = '';
            go(p);
          } else {
            pending = '';
            scheduleNext();
          }
          return;
        }
        if (t > SWEEP * 0.4 && starts.every((s, i) => t - s >= TYPE)) paintHud(from, target, true);
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }

    pills.forEach((pill) => {
      pill.addEventListener('click', () => {
        touched = performance.now();
        clearTimeout(holdTimer);
        go(pill.dataset.lang);
      });
    });

    new IntersectionObserver(
      ([entry]) => {
        visible = entry.isIntersecting;
        if (!visible) return;
        if (!started) {
          started = true;
          if (!reduce.matches) holdTimer = setTimeout(() => go('en'), 900);
        } else if (!running) {
          scheduleNext();
        }
      },
      { threshold: 0.3 },
    ).observe(stage);

    paintHud('zh', 'en', false);
  }

  // ---------- nav, reveal, spotlight ----------
  const nav = document.querySelector('.nav');
  const onScroll = () => nav?.classList.toggle('scrolled', window.scrollY > 8);
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  const reveal = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('in');
          reveal.unobserve(entry.target);
        }
      });
    },
    { rootMargin: '0px 0px -8% 0px', threshold: 0.12 },
  );
  document.querySelectorAll('[data-reveal]').forEach((el) => reveal.observe(el));

  document.querySelectorAll('.feature').forEach((card) => {
    card.addEventListener('pointermove', (event) => {
      const box = card.getBoundingClientRect();
      card.style.setProperty('--x', `${event.clientX - box.left}px`);
      card.style.setProperty('--y', `${event.clientY - box.top}px`);
    });
  });

  // ---------- install box tabs ----------
  const installBox = document.querySelector('[data-install-box]');
  if (installBox) {
    const tabs = [...installBox.querySelectorAll('[data-tab]')];
    const panels = [...installBox.querySelectorAll('[data-panel]')];
    tabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const target = tab.dataset.tab;
        tabs.forEach((t) => t.setAttribute('aria-selected', t === tab ? 'true' : 'false'));
        panels.forEach((p) => {
          p.hidden = p.dataset.panel !== target;
        });
      });
    });
  }

  // ---------- copy ----------
  document.querySelectorAll('[data-copy]').forEach((button) => {
    button.addEventListener('click', async () => {
      const source = document.getElementById(button.dataset.copy);
      const dict = CONTENT[uiLang] || {};
      const labelKey = button.dataset.copyLabel || 'copy';
      try {
        await navigator.clipboard.writeText((source?.textContent || '').trim());
        button.dataset.copied = 'true';
        button.textContent = dict.copied || 'Copied';
        setTimeout(() => {
          button.dataset.copied = 'false';
          button.textContent = (CONTENT[uiLang] || {})[labelKey] || 'Copy';
        }, 1600);
      } catch (_) {}
    });
  });

  // ---------- terminal ----------
  const term = document.querySelector('[data-term]');
  let termVisible = false;

  const esc = (s) => s.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]);

  function renderTerm(out, done, typing) {
    out.innerHTML =
      done
        .map(([kind, text]) =>
          kind === 'cmd'
            ? `<span class="p">$</span> <span class="k">${esc(text)}</span>`
            : `<span class="${kind}">${esc(text)}</span>`,
        )
        .join('\n') +
      (typing !== undefined
        ? `${done.length ? '\n' : ''}<span class="p">$</span> <span class="k">${esc(typing)}</span><span class="caret"></span>`
        : '');
  }

  async function playTerm(version) {
    if (!term) return;
    const out = term.querySelector('pre');
    const lines = (CONTENT[uiLang] && CONTENT[uiLang].termLines) || [];
    if (reduce.matches) {
      renderTerm(out, lines);
      return;
    }
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    while (version === termVersion) {
      const done = [];
      for (const [kind, text] of lines) {
        if (version !== termVersion) return;
        if (kind === 'cmd') {
          for (let i = 0; i <= text.length; i += 2) {
            if (version !== termVersion) return;
            renderTerm(out, done, text.slice(0, i));
            await sleep(18);
          }
          await sleep(380);
        } else {
          await sleep(kind === 'c' ? 120 : 260);
        }
        done.push([kind, text]);
        renderTerm(out, done);
      }
      renderTerm(out, done, '');
      await sleep(7000);
    }
  }

  function restartTerminal() {
    if (termVisible) playTerm(termVersion);
  }

  if (term) {
    new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting && !termVisible) {
          termVisible = true;
          playTerm(termVersion);
        }
      },
      { threshold: 0.4 },
    ).observe(term);
  }

  // Restore saved preference (or ?lang=en)
  try {
    const param = new URLSearchParams(window.location.search).get('lang');
    const saved = localStorage.getItem('tuyi-lang');
    const initial = param === 'en' || param === 'zh' ? param : saved === 'en' ? 'en' : 'zh';
    if (initial !== 'zh') applyLang(initial, false);
  } catch (_) {}

  // ---------- release version & stars ----------
  (async () => {
    try {
      const res = await fetch('https://api.github.com/repos/erict16/tuyi/releases/latest');
      if (res.ok) {
        const data = await res.json();
        if (data.tag_name) {
          document.querySelectorAll('[data-ver]').forEach((el) => {
            el.textContent = data.tag_name;
          });
        }
      }
    } catch (_) {}
    try {
      const res = await fetch('https://api.github.com/repos/erict16/tuyi');
      if (res.ok) {
        const repo = await res.json();
        document.querySelectorAll('[data-stars]').forEach((el) => {
          if (repo.stargazers_count > 0) {
            el.textContent = repo.stargazers_count;
            el.classList.add('on');
          }
        });
      }
    } catch (_) {}
  })();
})();
