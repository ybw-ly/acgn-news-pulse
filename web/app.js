/* Dimension Pulse · 情报脉冲 page */
(function () {
  'use strict';
  const D = window.DP;
  const $ = D.$, $$ = D.$$, esc = D.esc;

  const WIN_LABEL = { '6h': '过去 6 小时', '24h': '过去 24 小时', '72h': '过去 3 天', '7d': '过去 7 天' };
  const WIN_SHORT = { '6h': '6H', '24h': '24H', '72h': '3D', '7d': '7D' };
  const HOT_TAGS = { official: 1, pv: 1, date: 1, sales: 1, business: 1, award: 1, adapt: 1 };

  const state = {
    window: '24h', category: '', tag: '', zone: '', source: '', q: '', sort: 'latest',
    limit: 40, items: [], total: 0, facets: null, pulse: null, radar: null, health: null,
    seq: 0, lastLoaded: null, loading: false,
    autoTranslate: (function () { try { return localStorage.getItem('acg:autoTranslate') !== '0'; } catch (e) { return true; } })()
  };

  const params = new URLSearchParams(location.search);
  if (params.get('q')) state.q = params.get('q');
  if (params.get('window') && WIN_LABEL[params.get('window')]) state.window = params.get('window');
  if (params.get('category')) state.category = params.get('category');
  if (params.get('tag')) state.tag = params.get('tag');
  if (params.get('zone')) state.zone = params.get('zone');
  if (params.get('source')) state.source = params.get('source');
  if (params.get('sort') === 'hot') state.sort = 'hot';

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  function articleParams(offset) {
    const p = new URLSearchParams();
    p.set('window', state.window);
    p.set('sort', state.sort);
    p.set('limit', String(state.limit));
    p.set('offset', String(offset || 0));
    if (state.category) p.set('category', state.category);
    if (state.tag) p.set('tag', state.tag);
    if (state.zone) p.set('zone', state.zone);
    if (state.source) p.set('source', state.source);
    if (state.q) p.set('q', state.q);
    return p.toString();
  }

  function syncUrl() {
    const p = new URLSearchParams();
    if (state.q) p.set('q', state.q);
    if (state.window !== '24h') p.set('window', state.window);
    if (state.category) p.set('category', state.category);
    if (state.tag) p.set('tag', state.tag);
    if (state.zone) p.set('zone', state.zone);
    if (state.source) p.set('source', state.source);
    if (state.sort !== 'latest') p.set('sort', state.sort);
    const qs = p.toString();
    history.replaceState(null, '', qs ? ('/?' + qs) : '/');
  }

  // ------------------------------------------------------------------ load
  async function loadAll(opts) {
    opts = opts || {};
    const mySeq = ++state.seq;
    if (!opts.silent) renderSkeleton();
    state.loading = true;
    const [art, pulse, radar, health] = await Promise.allSettled([
      D.fetchJSON('/api/articles?' + articleParams(0)),
      D.fetchJSON('/api/pulse?window=' + encodeURIComponent(state.window)),
      D.fetchJSON('/api/radar'),
      D.fetchJSON('/api/health')
    ]);
    if (mySeq !== state.seq) return;
    state.loading = false;
    if (art.status === 'fulfilled') {
      const data = art.value;
      state.items = data.items || [];
      state.total = data.total || 0;
      state.facets = data.facets || null;
      state.lastLoaded = new Date();
      renderFacets();
      renderActiveChips();
      renderToolbar();
      renderTimeline();
    } else {
      renderEmpty('情报流加载失败', art.reason && art.reason.message ? art.reason.message : '请稍后重试');
    }
    if (pulse.status === 'fulfilled') { state.pulse = pulse.value; renderPulse(); }
    if (radar.status === 'fulfilled') { state.radar = radar.value; renderToday(); }
    if (health.status === 'fulfilled') { state.health = health.value; }
    updateHeroMeta();
    updateAutoNote();
  }

  async function loadMore() {
    if (state.loading || state.items.length >= state.total) return;
    const btn = $('#moreBtn');
    state.loading = true;
    btn.disabled = true;
    btn.textContent = '加载中…';
    try {
      const data = await D.fetchJSON('/api/articles?' + articleParams(state.items.length));
      const have = new Set(state.items.map(function (x) { return x.id; }));
      (data.items || []).forEach(function (it) { if (!have.has(it.id)) state.items.push(it); });
      state.total = data.total || state.total;
      renderToolbar();
      renderTimeline();
    } catch (e) {
      D.toast('加载失败：' + e.message, 'err');
    } finally {
      state.loading = false;
      btn.disabled = false;
      btn.textContent = '加载更多';
    }
  }

  // ------------------------------------------------------------------ facets
  function fItem(attr, value, label, count, color, active) {
    return '<button type="button" class="f-item' + (active ? ' active' : '') + '" ' + attr + '="' + esc(value) + '">' +
      (color ? '<span class="f-dot" style="background:' + color + ';color:' + color + '"></span>' : '') +
      '<span class="name">' + esc(label) + '</span><span class="n">' + count + '</span></button>';
  }

  function renderFacets() {
    const f = state.facets;
    if (!f) return;
    const catCount = {};
    (f.categories || []).forEach(function (c) { catCount[c.id] = c.count; });
    const totalBase = f.base_total || 0;
    let html = fItem('data-cat', '', '全部领域', totalBase, '#94a3b8', !state.category);
    (f.categories || []).forEach(function (c) {
      html += fItem('data-cat', c.id, c.label, c.count, c.color, state.category === c.id);
    });
    $('#catList').innerHTML = html;

    const tags = f.tags || [];
    $('#tagCloud').innerHTML = tags.length
      ? tags.slice(0, 16).map(function (t) {
        return '<button type="button" data-tag="' + esc(t.id) + '" class="' + (state.tag === t.id ? 'active' : '') + '">' +
          esc(t.label) + '<span class="n">' + t.count + '</span></button>';
      }).join('')
      : '<span class="panel-more">当前窗口暂无标签</span>';

    const zc = {};
    (f.zones || []).forEach(function (z) { zc[z.id] = z.count; });
    let zh = fItem('data-zone', '', '不限语区', totalBase, '#94a3b8', !state.zone);
    [['jp', '#ff6b9d'], ['en', '#60a5fa'], ['cn', '#f87171'], ['kr', '#34d399']].forEach(function (z) {
      zh += fItem('data-zone', z[0], D.zoneLabel(z[0]), zc[z[0]] || 0, z[1], state.zone === z[0]);
    });
    $('#zoneList').innerHTML = zh;

    let sh = fItem('data-source', '', '全部信源', totalBase, '#94a3b8', !state.source);
    const srcs = (f.sources || []).slice(0, 40);
    if (state.source && !srcs.some(function (s) { return s.id === state.source; })) {
      srcs.unshift({ id: state.source, name: state.source, count: 0 });
    }
    srcs.forEach(function (s) {
      sh += fItem('data-source', s.id, s.name, s.count, '', state.source === s.id);
    });
    $('#sourceList').innerHTML = sh;

    $$('#winGrid button').forEach(function (b) { b.classList.toggle('active', b.dataset.win === state.window); });
    $$('#sortSeg button').forEach(function (b) { b.classList.toggle('active', b.dataset.sort === state.sort); });
    const wc = $('#winCount');
    if (wc && state.pulse) wc.textContent = WIN_SHORT[state.window];
  }

  function renderActiveChips() {
    const chips = [];
    chips.push({ key: 'window', label: WIN_LABEL[state.window] });
    if (state.category) chips.push({ key: 'category', label: D.catMeta(state.category).label });
    if (state.tag) chips.push({ key: 'tag', label: D.tagLabel(state.tag) });
    if (state.zone) chips.push({ key: 'zone', label: '语区 · ' + D.zoneLabel(state.zone) });
    if (state.source) {
      let sname = state.source;
      if (state.facets) {
        const hit = (state.facets.sources || []).find(function (s) { return s.id === state.source; });
        if (hit) sname = hit.name;
      }
      chips.push({ key: 'source', label: sname });
    }
    if (state.q) chips.push({ key: 'q', label: '搜索 · ' + state.q });
    $('#activeChips').innerHTML = chips.map(function (c) {
      return '<span class="achip">' + esc(c.label) +
        '<button type="button" data-clear="' + c.key + '" title="移除筛选" aria-label="移除筛选">×</button></span>';
    }).join('');
  }

  function renderToolbar() {
    $('#resTotal').textContent = state.total;
    const scope = [];
    if (state.q) scope.push('「' + state.q + '」');
    $('#resScope').textContent = scope.length ? '匹配 ' + scope.join(' ') : '· ' + WIN_LABEL[state.window];
    const more = $('#moreBtn');
    const remaining = state.total - state.items.length;
    if (remaining > 0) {
      more.classList.remove('hidden');
      more.disabled = false;
      more.textContent = '加载更多（还有 ' + remaining + ' 条）';
    } else {
      more.classList.add('hidden');
    }
  }

  // ------------------------------------------------------------------ timeline
  function cardHTML(it) {
    const meta = D.catMeta(it.category);
    const isZh = it.lang === 'zh' || it.lang === 'zh-Hant';
    const zh = it.title_zh || '';
    let titleHtml;
    const showTr = state.autoTranslate;
    if (!isZh && showTr && zh && zh !== it.title) {
      titleHtml = '<h3 class="card-title"><a href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer">' + esc(zh) + '</a></h3>' +
        '<div class="card-title-orig"><span class="trans-badge">原</span>' + esc(it.title) + '</div>';
    } else if (!isZh && showTr && !zh) {
      titleHtml = '<h3 class="card-title"><a href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer">' + esc(it.title) + '</a></h3>' +
        '<div class="card-title-orig"><span class="trans-badge">待译</span>正在自动翻译为中文…</div>';
    } else {
      titleHtml = '<h3 class="card-title"><a href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer">' + esc(it.title) + '</a></h3>';
    }
    let sumHtml = '';
    if (!isZh) {
      if (showTr && it.summary_zh) {
        sumHtml = '<p class="card-summary js-summary"><span class="tr-mark">译</span>' + esc(it.summary_zh) + '</p>';
      } else if (it.summary) {
        sumHtml = '<p class="card-summary orig js-summary">' + esc(it.summary) + '</p>';
      }
    } else if (it.summary) {
      sumHtml = '<p class="card-summary">' + esc(it.summary) + '</p>';
    }
    const tags = (it.tags || []).slice(0, 4).map(function (t) {
      return '<span class="tag' + (HOT_TAGS[t] ? ' hot' : '') + '">' + esc(D.tagLabel(t)) + '</span>';
    }).join('');
    const ents = (it.entities || []).slice(0, 5).map(function (e) {
      return '<button type="button" class="ent" data-entity="' + esc(e) + '" title="搜索「' + esc(e) + '」">' + esc(e) + '</button>';
    }).join('');
    const img = D.safeImg(it.image);
    const thumb = img ? '<a class="thumb" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer" tabindex="-1"><img src="' + esc(img) + '" alt="" loading="lazy" referrerpolicy="no-referrer"></a>' : '';
    const needSum = (showTr && !isZh && !it.summary_zh && it.summary) ? '1' : '0';
    const langBadge = isZh ? '' : '<span class="lang-badge">' + esc(D.langLabel(it.lang)) + '</span>';
    const foot = '<div class="card-foot">' +
      '<span class="src">' + esc(it.source_name) + '</span>' +
      (it.publisher && it.publisher !== it.source_name ? '<span>' + esc(it.publisher) + '</span>' : '') +
      '<span>' + esc(D.zoneLabel(it.zone)) + '</span>' +
      '<span>' + esc(D.fmtDateTime(it.published_at)) + '</span>' +
      '<span>' + esc(D.ago(it.published_at)) + '</span>' +
      '<button type="button" class="orig-link share-btn" data-share="' + esc(it.id) + '" title="生成分享卡片">分享卡片</button>' +
      '<button type="button" class="orig-link bg-btn" data-bg="' + esc(it.id) + '" title="用本机 Ollama 生成这条情报的背景介绍">背景介绍</button>' +
      '<a class="orig-link" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer">阅读原文 ↗</a>' +
      '</div>' +
      '<div class="card-bg" data-bg-panel="' + esc(it.id) + '" hidden></div>';
    return '<article class="card" data-id="' + esc(it.id) + '" data-need-sum="' + needSum + '" style="--cat:' + meta.color + '">' +
      '<div class="card-main">' +
      '<div class="card-meta">' +
      '<span class="meta-time" title="' + esc(D.fmtDateTime(it.published_at)) + '">' + esc(D.fmtHM(it.published_at)) + '</span>' +
      '<span class="pill pill-cat" style="--cat:' + meta.color + '">' + esc(meta.label) + '</span>' +
      tags +
      '<span class="meta-dot"></span>' +
      '<span class="meta-src">' + esc(it.source_name) + '</span>' +
      langBadge +
      '</div>' +
      titleHtml + sumHtml +
      (ents ? '<div class="card-entities">' + ents + '</div>' : '') +
      foot +
      '</div>' + thumb + '</article>';
  }

  function renderTimeline() {
    const tl = $('#timeline');
    if (!state.items.length) {
      renderEmpty('没有匹配的情报', '试试放宽时间窗口、清除标签/语区筛选，或换一个关键词。');
      return;
    }
    const counts = {};
    state.items.forEach(function (it) { const k = D.cstDayKey(it.published_at); counts[k] = (counts[k] || 0) + 1; });
    let html = '';
    let lastDay = null;
    state.items.forEach(function (it) {
      const k = D.cstDayKey(it.published_at);
      if (k !== lastDay) {
        html += '<div class="day-sep">' + esc(D.dayLabel(it.published_at)) + '<span class="n">' + (counts[k] || 0) + ' 条</span></div>';
        lastDay = k;
      }
      html += cardHTML(it);
    });
    tl.innerHTML = html;
    observeVisibleSums();
  }

  function renderSkeleton() {
    let s = '';
    for (let i = 0; i < 5; i++) s += '<div class="skeleton"></div>';
    $('#timeline').innerHTML = s;
    $('#moreBtn').classList.add('hidden');
  }

  function renderEmpty(title, hint) {
    $('#timeline').innerHTML = '<div class="empty-state"><b>' + esc(title) + '</b>' + esc(hint || '') + '</div>';
    $('#moreBtn').classList.add('hidden');
  }

  // ------------------------------------------------------------------ lazy summary translation
  const sumQueue = [];
  const sumTried = new Set();
  let sumActive = 0;
  const sumObserver = ('IntersectionObserver' in window)
    ? new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) {
          sumObserver.unobserve(en.target);
          enqueueSum(en.target.dataset.id);
        }
      });
    }, { rootMargin: '260px 0px' })
    : null;

  function observeVisibleSums() {
    if (!state.autoTranslate) return;
    const cards = $$('.card[data-need-sum="1"]');
    if (sumObserver) cards.forEach(function (c) { sumObserver.observe(c); });
    else cards.slice(0, 12).forEach(function (c) { enqueueSum(c.dataset.id); });
  }
  function enqueueSum(id) {
    if (!state.autoTranslate || !id || sumTried.has(id)) return;
    const it = state.items.find(function (x) { return x.id === id; });
    if (!it || it.summary_zh || !it.summary) return;
    sumTried.add(id);
    sumQueue.push(id);
    pumpSum();
  }
  async function pumpSum() {
    if (sumActive >= 3) return;
    while (sumQueue.length && sumActive < 3) {
      const id = sumQueue.shift();
      sumActive++;
      (async function (aid) {
        let ok = false;
        for (let attempt = 0; attempt < 2 && !ok; attempt++) {
          try {
            const res = await D.fetchJSON('/api/translate-summary?id=' + encodeURIComponent(aid));
            if (res && res.ok && res.summary_zh) {
              ok = true;
              const it = state.items.find(function (x) { return x.id === aid; });
              if (it) it.summary_zh = res.summary_zh;
              updateSumDom(aid, res.summary_zh);
            }
          } catch (e) {
            if (e.status === 429) await sleep(1800);
            else break;
          }
        }
        if (!ok) sumTried.delete(aid);
        sumActive--;
        pumpSum();
      })(id);
    }
  }
  function updateSumDom(id, zh) {
    const cards = $$('.card[data-id="' + id + '"]');
    cards.forEach(function (card) {
      card.removeAttribute('data-need-sum');
      const el = card.querySelector('.js-summary');
      if (el) {
        el.classList.remove('orig');
        el.innerHTML = '<span class="tr-mark">译</span>' + esc(zh);
      }
    });
  }

  // ------------------------------------------------------------------ rail / pulse
  function deltaHTML(pct) {
    const n = Number(pct || 0);
    const cls = n > 0 ? 'up' : (n < 0 ? 'down' : 'flat');
    const arrow = n > 0 ? '▲' : (n < 0 ? '▼' : '•');
    return '<span class="delta ' + cls + '">' + arrow + ' ' + (n > 0 ? '+' : '') + n.toFixed(1) + '%</span>';
  }

  function renderPulse() {
    const p = state.pulse;
    if (!p) return;
    $('#pNum').textContent = D.fmtNum(p.total);
    $('#pLabel').textContent = WIN_LABEL[p.window] + '收录';
    const d = $('#pDelta');
    const n = Number(p.delta_pct || 0);
    d.className = 'delta ' + (n > 0 ? 'up' : (n < 0 ? 'down' : 'flat'));
    d.textContent = '较前一窗口 ' + (n > 0 ? '+' : '') + n.toFixed(1) + '%';
    $('#sparkWrap').innerHTML = D.sparklineSVG(p.hourly);
    $('#pCov').textContent = p.coverage.pct + '%';
    $('#pHealth').textContent = p.health.sources_ok + ' / ' + p.health.sources_total;
    $('#pPrev').textContent = p.prev_total + ' 条';
    const c = p.categories || [];
    const max = Math.max.apply(null, c.map(function (x) { return x.count; }).concat([1]));
    $('#catScope').textContent = WIN_SHORT[p.window];
    $('#catBars').innerHTML = c.slice().sort(function (a, b) { return b.count - a.count; }).map(function (x) {
      const w = x.count ? Math.max(4, Math.round(x.count / max * 100)) : 0;
      return '<div class="bar-row" data-cat="' + esc(x.id) + '" title="' + esc(x.label) + ' · ' + x.count + ' 条（' +
        (x.delta_pct > 0 ? '+' : '') + x.delta_pct + '%）">' +
        '<span class="bar-label">' + esc(x.label) + '</span>' +
        '<span class="bar-track"><span class="bar-fill" style="width:' + w + '%;--c:' + x.color + '"></span></span>' +
        '<span class="bar-val">' + x.count + '</span></div>';
    }).join('');

    const rising = (p.rising && p.rising.length) ? p.rising.slice(0, 10) : (p.entities || []).slice(0, 8).map(function (e) {
      return { name: e.name, kind: e.kind, count: e.count, delta: 0, flat: true };
    });
    $('#risingChips').innerHTML = rising.length ? rising.map(function (e) {
      const cls = 'echip k-' + esc(e.kind || 'ip') + (e.flat ? ' flat' : '');
      return '<button type="button" class="' + cls + '" data-entity="' + esc(e.name) + '" title="当前 ' + e.count + ' 条 · 上一窗口 ' + e.prev + ' 条">' +
        esc(e.name) + (e.flat ? '<span class="c">' + e.count + '</span>' : '<span class="d">+' + e.delta + '</span>') + '</button>';
    }).join('') : '<span class="panel-more">暂无足够数据，等待更多抓取</span>';
    $('#risingHint').textContent = (p.rising && p.rising.length) ? '点击实体可把关键词带入情报流搜索' : '展示当前窗口高频实体（点击可搜索）';

    const srcs = (p.sources || []).slice(0, 8);
    $('#srcRank').innerHTML = srcs.length ? srcs.map(function (s, i) {
      return '<button type="button" class="rank-row" data-source="' + esc(s.id) + '">' +
        '<span class="rank-no">' + String(i + 1).padStart(2, '0') + '</span>' +
        '<span class="rank-name">' + esc(s.name) + '</span><span class="rank-val">' + s.count + '</span></button>';
    }).join('') : '<span class="panel-more">暂无数据</span>';
  }

  function updateHeroMeta() {
    const p = state.pulse, h = state.health;
    if (h) {
      $('#mTotal').textContent = D.fmtNum(h.articles);
      $('#mLast').textContent = h.last_ingest_at ? D.ago(h.last_ingest_at) : '—';
    }
    if (p) {
      $('#mWinLabel').innerHTML = (state.window === '24h' ? '过去 24h' : esc(WIN_LABEL[state.window].replace('过去 ', ''))) + ' <b id="mWinTotal">' + p.total + '</b>';
      $('#mSrc').textContent = p.health.sources_ok + ' / ' + p.health.sources_total;
      $('#mCov').textContent = p.coverage.pct + '%';
    }
  }

  function renderToday() {
    const radar = state.radar;
    const box = $('#todayList');
    if (!radar || !radar.bangumi || !radar.bangumi.days || !radar.bangumi.days.length) {
      box.innerHTML = '<div class="brief-empty">放送表尚未就绪，稍后自动刷新。</div>';
      return;
    }
    const now = new Date(Date.now() + 8 * 3600 * 1000);
    const isoWd = now.getUTCDay() === 0 ? 7 : now.getUTCDay();
    const day = radar.bangumi.days.find(function (d) { return d.weekday && d.weekday.id === isoWd; }) || radar.bangumi.days[0];
    const items = (day.items || []).slice(0, 6);
    if (!items.length) { box.innerHTML = '<div class="brief-empty">今日暂无放送数据。</div>'; return; }
    box.innerHTML = items.map(function (it) {
      const img = D.safeImg(it.image);
      return '<a class="mini-item" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer" title="' + esc(it.name) + '">' +
        '<span class="mini-cover">' + (img ? '<img src="' + esc(img) + '" alt="" loading="lazy" referrerpolicy="no-referrer">' : '') + '</span>' +
        '<span class="mini-name">' + esc(it.name) + '</span>' +
        (it.score ? '<span class="mini-score">' + Number(it.score).toFixed(1) + '</span>' : '') + '</a>';
    }).join('');
  }

  function updateAutoNote() {
    const el = $('#autoNote');
    if (el && state.lastLoaded) el.textContent = '更新于 ' + D.fmtClock();
  }

  // ------------------------------------------------------------------ events
  function setFilter(key, value) {
    state[key] = value;
    state.limit = 40;
    syncUrl();
    loadAll();
  }

  function bindEvents() {
    $('#catList').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-cat]'); if (!b) return;
      setFilter('category', b.dataset.cat);
    });
    $('#tagCloud').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-tag]'); if (!b) return;
      setFilter('tag', state.tag === b.dataset.tag ? '' : b.dataset.tag);
    });
    $('#zoneList').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-zone]'); if (!b) return;
      setFilter('zone', b.dataset.zone);
    });
    $('#sourceList').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-source]'); if (!b) return;
      setFilter('source', b.dataset.source);
    });
    $('#winGrid').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-win]'); if (!b) return;
      setFilter('window', b.dataset.win);
    });
    $('#sortSeg').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-sort]'); if (!b) return;
      if (state.sort === b.dataset.sort) return;
      state.sort = b.dataset.sort;
      syncUrl();
      loadAll();
    });
    $('#activeChips').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-clear]'); if (!b) return;
      const key = b.dataset.clear;
      if (key === 'window') { state.window = '24h'; }
      else if (key === 'q') { state.q = ''; $('#q').value = ''; }
      else { state[key] = ''; }
      state.limit = 40;
      syncUrl();
      loadAll();
    });
    $('#catBars').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-cat]'); if (!b) return;
      setFilter('category', state.category === b.dataset.cat ? '' : b.dataset.cat);
    });
    $('#srcRank').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-source]'); if (!b) return;
      setFilter('source', state.source === b.dataset.source ? '' : b.dataset.source);
    });
    $('#risingChips').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-entity]'); if (!b) return;
      const name = b.dataset.entity;
      state.q = name;
      $('#q').value = name;
      state.limit = 40;
      syncUrl();
      loadAll();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
    $('#timeline').addEventListener('click', function (ev) {
      const shareBtn = ev.target.closest('[data-share]');
      if (shareBtn) {
        const it = state.items.find(function (x) { return x.id === shareBtn.dataset.share; });
        if (it) openShareCard(it);
        return;
      }
      const bgBtn = ev.target.closest('[data-bg]');
      if (bgBtn) { toggleBackground(bgBtn); return; }
      const b = ev.target.closest('[data-entity]'); if (!b) return;
      state.q = b.dataset.entity;
      $('#q').value = state.q;
      state.limit = 40;
      syncUrl();
      loadAll();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
    $('#sideToggle').addEventListener('click', function () {
      const side = document.querySelector('.side');
      const open = side.classList.toggle('open');
      this.textContent = open ? '收起筛选 ▴' : '展开筛选 ▾';
    });
    $('#resetBtn').addEventListener('click', function () {
      state.window = '24h'; state.category = ''; state.tag = ''; state.zone = ''; state.source = ''; state.q = '';
      state.sort = 'latest'; state.limit = 40;
      $('#q').value = '';
      syncUrl();
      loadAll();
    });
    $('#moreBtn').addEventListener('click', loadMore);
    $('#refreshBtn').addEventListener('click', manualRefresh);

    let qTimer = null;
    $('#q').addEventListener('input', function (ev) {
      const v = ev.target.value.trim();
      clearTimeout(qTimer);
      qTimer = setTimeout(function () {
        if (v === state.q) return;
        state.q = v;
        state.limit = 40;
        syncUrl();
        loadAll();
      }, 420);
    });
    $('#searchForm').addEventListener('submit', function (ev) {
      ev.preventDefault();
      const v = $('#q').value.trim();
      clearTimeout(qTimer);
      if (v !== state.q) { state.q = v; state.limit = 40; syncUrl(); loadAll(); }
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === '/' && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) {
        ev.preventDefault();
        $('#q').focus();
      } else if (ev.key === 'Escape' && document.activeElement === $('#q')) {
        $('#q').blur();
      }
    });
  }

  async function manualRefresh() {
    const btn = $('#refreshBtn');
    if (btn.disabled) return;
    const old = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<span class="spin"></span>';
    try {
      await D.fetchJSON('/api/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      D.toast('已开始抓取全部信源，通常需要 15–40 秒…');
      const t0 = Date.now();
      let done = false;
      while (Date.now() - t0 < 150000) {
        await sleep(2500);
        try {
          const st = await D.fetchJSON('/api/ingest/status');
          const fin = st.last_run && st.last_run.finished ? Date.parse(st.last_run.finished) : 0;
          if (!st.busy && fin && fin >= t0 - 4000) {
            done = true;
            const lr = st.last_run;
            D.toast('抓取完成：成功 ' + lr.sources_ok + ' 源，新增 ' + lr.new_items + ' 条' +
              (lr.sources_failed ? '，失败 ' + lr.sources_failed + ' 源' : ''), lr.sources_failed ? 'err' : '');
            break;
          }
        } catch (e) { /* keep polling */ }
      }
      if (!done) D.toast('抓取仍在后台进行，稍后将自动刷新结果');
      await loadAll({ silent: true });
    } catch (e) {
      D.toast('抓取失败：' + e.message, 'err');
    } finally {
      btn.disabled = false;
      btn.innerHTML = old;
    }
  }

  // ------------------------------------------------------------------ share card
  function openShareCard(it) {
    if (!window.ShareCard) { D.toast('分享卡片脚本未加载', 'err'); return; }
    const meta = D.catMeta(it.category);
    const showTr = state.autoTranslate;
    const title = (showTr && it.title_zh) ? it.title_zh : it.title;
    const original = (showTr && it.title_zh && it.title_zh !== it.title) ? it.title : '';
    const summary = showTr ? (it.summary_zh || it.summary || '') : (it.summary || '');
    window.ShareCard.open({
      site: '次元脉冲 · DIMENSION PULSE', stamp: 'ACGN INTELLIGENCE · SHARE',
      accent: meta.color || '#22d3ee', badge: (showTr ? meta.label : meta.label) + (it.lang ? ' · ' + D.langLabel(it.lang) : ''),
      title: title, original: original, summary: summary,
      source: it.source_name || '', time: it.published_at || '',
      tags: (it.tags || []).slice(0, 5).map(function (t) { return D.tagLabel(t); }),
      url: it.url || '',
      note: '机器译文 / 摘要仅供参考，请以原文为准',
    });
  }

  // ------------------------------------------------------------------ background intro (local Ollama, cached)
  function toggleBackground(btn) {
    const id = btn.dataset.bg;
    const card = btn.closest('.card');
    const panel = card && card.querySelector('.card-bg');
    if (!panel || !id) return;
    if (panel.dataset.loaded === '1') {
      panel.hidden = !panel.hidden;
      btn.textContent = panel.hidden ? '背景介绍' : '收起背景';
      return;
    }
    if (btn.dataset.loading === '1') return;
    btn.dataset.loading = '1';
    btn.textContent = '生成中…';
    panel.hidden = false;
    panel.innerHTML = '<span class="bg-loading">正在用本机 Ollama 生成背景介绍…</span>';
    D.fetchJSON('/api/background?id=' + encodeURIComponent(id)).then(function (res) {
      if (res && res.ok && res.background) {
        panel.dataset.loaded = '1';
        panel.innerHTML = '<span class="bg-label">背景介绍</span>' + esc(res.background) + (res.cached ? '' : '');
        btn.textContent = '收起背景';
      } else {
        panel.innerHTML = '<span class="bg-error">背景介绍生成失败：' + esc((res && res.error) || '未知错误') + '</span>';
        btn.textContent = '重试背景';
      }
    }).catch(function (e) {
      panel.innerHTML = '<span class="bg-error">背景介绍生成失败：' + esc((e && e.message) || '网络错误') + '</span>';
      btn.textContent = '重试背景';
    }).finally(function () { btn.dataset.loading = '0'; });
  }

  // ------------------------------------------------------------------ auto translate toggle
  function applyAutoTranslateUI() {
    const b = $('#autoTrBtn');
    if (!b) return;
    const on = state.autoTranslate;
    b.classList.toggle('active', on);
    b.setAttribute('aria-pressed', String(on));
    b.textContent = on ? '自动中译 · 开' : '自动中译 · 关';
  }

  function toggleAutoTranslate() {
    state.autoTranslate = !state.autoTranslate;
    try { localStorage.setItem('acg:autoTranslate', state.autoTranslate ? '1' : '0'); } catch (e) {}
    applyAutoTranslateUI();
    renderTimeline();
    if (state.autoTranslate) observeVisibleSums();
  }

  // ------------------------------------------------------------------ boot
  function boot() {
    D.startClock();
    D.markNav();
    $('#q').value = state.q;
    bindEvents();
    const trBtn = $('#autoTrBtn');
    if (trBtn) trBtn.addEventListener('click', toggleAutoTranslate);
    applyAutoTranslateUI();
    loadAll();
    setInterval(function () {
      if (document.hidden || document.activeElement === $('#q')) return;
      if (state.loading) return;
      state.limit = Math.min(300, Math.max(40, state.items.length));
      loadAll({ silent: true });
    }, 90000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
