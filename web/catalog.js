/* Dimension Pulse · 作品目录（正在连载/上映 + 1970+ 大目录） */
(function () {
  'use strict';
  const D = window.DP;
  const $ = D.$, esc = D.esc;
  const TYPE_LABEL = { magnet: '磁力', torrent: '种子', page: '发布页' };
  const CATS = ['动漫', '动画', '电视剧', '电影', '流媒体'];
  const state = {
    view: 'airing',
    stats: null,
    air: { category: '', items: [], loading: false },
    cat: { q: '', category: '', region: '', status: '', sort: 'rank', year_from: '', year_to: '', offset: 0, limit: 24, total: 0, facets: null },
  };

  function coverHtml(url, title, cls) {
    if (!url || !/^https:\/\//.test(url)) return '<div class="' + cls + ' ph">' + esc((title || '?').slice(0, 1)) + '</div>';
    return '<img class="' + cls + '" loading="lazy" alt="' + esc(title || '') + '" src="/api/img?u=' + encodeURIComponent(url) + '"/>';
  }

  function badge(text, color) {
    if (!text) return '';
    return '<span class="pill" style="color:' + (color || '#64748b') + ';border:1px solid var(--line,#d8dde5);background:rgba(148,163,184,.07)">' + esc(text) + '</span>';
  }

  function fillStats() {
    const s = state.stats || {};
    const cats = (s.categories || []).map(function (c) { return c.name + ' ' + c.count; }).join(' · ');
    const crawl = s.crawl || {};
    const done = Object.keys(crawl).every(function (k) { return crawl[k].offset >= crawl[k].total && crawl[k].total > 0; });
    $('#catStats').textContent = '目录共 ' + (s.total || 0) + ' 部（' + (s.year_min || '—') + '–' + (s.year_max || '—') + '）' +
      (cats ? ' · ' + cats : '') + ' · 抓取' + (done ? '已完成' : '进行中') + ' · 资源 6 源已同步';
  }

  function buildSelectOptions() {
    const reg = (state.stats && state.stats.regions) || [];
    const sel = $('#catRegion');
    const cur = state.cat.region;
    sel.innerHTML = '<option value="">全部地区</option>' + reg.map(function (r) {
      return '<option value="' + esc(r.name) + '"' + (r.name === cur ? ' selected' : '') + '>' + esc(r.name) + ' (' + r.count + ')</option>';
    }).join('');
  }

  function renderChips(container, activeVal, list, onClick) {
    const el = $(container);
    const tabs = [{ name: '', label: '全部类型' }].concat((list || []).map(function (c) { return { name: c.name, label: c.name + ' ' + c.count }; }));
    el.innerHTML = tabs.map(function (t) {
      return '<button type="button" data-val="' + esc(t.name) + '"' + (t.name === activeVal ? ' class="active"' : '') + '>' + esc(t.label) + '</button>';
    }).join('');
    el.onclick = function (ev) {
      const b = ev.target.closest('button[data-val]');
      if (!b) return;
      onClick(b.dataset.val || '');
    };
  }

  function renderAirChips() {
    renderChips('#airCats', state.air.category, (state.stats && state.stats.categories) || [], function (val) {
      state.air.category = val;
      loadAiring();
    });
  }

  function renderCatChips() {
    const f = state.cat.facets && state.cat.facets.categories;
    const list = (f && f.length ? f : ((state.stats && state.stats.categories) || []));
    renderChips('#catCats', state.cat.category, list, function (val) {
      state.cat.category = val;
      state.cat.offset = 0;
      loadCatalog();
    });
  }

  function cardHtml(it, isAiring) {
    const title = it.name_cn || it.name || '未命名';
    const badges = [
      badge(it.category, '#2563eb'), badge(it.region, '#0891b2'), badge(it.status, it.status === '已完结' ? '#64748b' : '#059669'),
      it.year ? badge(String(it.year), '#7c3aed') : '',
      it.score ? badge('★ ' + it.score, '#d97706') : '',
      (isAiring && it.res_count) ? '<span class="pill cat-res-count">本地 ' + it.res_count + ' 条资源</span>' : ''
    ].join('');
    return '<article class="cat-card" data-id="' + it.id + '" tabindex="0" role="button">' +
      coverHtml(it.cover_url, title, 'cat-cover') +
      '<div class="cat-card-body"><h2 class="cat-title">' + esc(title) + '</h2>' +
      (it.name && it.name !== title ? '<div class="cat-sub">' + esc(it.name) + '</div>' : '') +
      '<div class="cat-badges">' + badges + '</div>' +
      '<div class="cat-sum">' + esc(it.summary || '暂无简介') + '</div></div></article>';
  }

  async function loadAiring() {
    state.air.loading = true;
    $('#airMeta').textContent = '加载中…';
    try {
      const params = new URLSearchParams();
      params.set('limit', '120');
      if (state.air.category) params.set('category', state.air.category);
      const res = await D.fetchJSON('/api/catalog/airing?' + params.toString());
      state.air.items = res.items || [];
      renderAirChips();
      $('#airMeta').textContent = '正在连载 / 上映：' + state.air.items.length + ' 部（资源每 60 分钟主动抓取一轮；点卡片查看详情与资源）';
      $('#airList').innerHTML = state.air.items.length
        ? state.air.items.map(function (it) { return cardHtml(it, true); }).join('')
        : '<div class="cd-empty">当前筛选下没有正在连载或上映的作品</div>';
    } catch (e) {
      D.toast('连载列表加载失败：' + e.message, 'err');
    } finally {
      state.air.loading = false;
    }
  }

  async function loadCatalog() {
    const c = state.cat;
    $('#catMeta').textContent = '加载中…';
    try {
      const params = new URLSearchParams();
      params.set('limit', String(c.limit));
      params.set('offset', String(c.offset));
      params.set('sort', c.sort || 'rank');
      if (c.q) params.set('q', c.q);
      if (c.category) params.set('category', c.category);
      if (c.region) params.set('region', c.region);
      if (c.status) params.set('status', c.status);
      if (c.year_from) params.set('year_from', c.year_from);
      if (c.year_to) params.set('year_to', c.year_to);
      const res = await D.fetchJSON('/api/catalog?' + params.toString());
      c.total = res.total || 0;
      c.facets = res.facets || null;
      renderCatChips();
      const items = res.items || [];
      const pages = Math.max(1, Math.ceil(c.total / c.limit));
      const page = Math.floor(c.offset / c.limit) + 1;
      $('#catMeta').textContent = '共 ' + c.total + ' 部作品 · 第 ' + page + ' / ' + pages + ' 页' +
        (c.q ? ' · 搜索：' + c.q : '') + (c.category ? ' · ' + c.category : '') + (c.region ? ' · ' + c.region : '');
      $('#catList').innerHTML = items.length
        ? items.map(function (it) { return cardHtml(it, false); }).join('')
        : '<div class="cd-empty">没有匹配的作品，试试放宽年份或换关键词</div>';
      $('#catPager').innerHTML = '<button class="btn" type="button" data-pg="prev"' + (c.offset <= 0 ? ' disabled' : '') + '>← 上一页</button>' +
        '<span class="res-pager-info">第 ' + page + ' / ' + pages + ' 页 · 每页 ' + c.limit + ' 部</span>' +
        '<button class="btn" type="button" data-pg="next"' + (c.offset + c.limit >= c.total ? ' disabled' : '') + '>下一页 →</button>';
    } catch (e) {
      D.toast('目录加载失败：' + e.message, 'err');
    }
  }

  function resRowHtml(r) {
    const links = (r.links || []).map(function (l) {
      const href = D.safeHref(l.url || '');
      if (!href) return '';
      return '<a class="btn" style="padding:2px 9px;font-size:12px" href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + esc(TYPE_LABEL[l.type] || l.label || l.type || '链接') + ' ↗</a>';
    }).join('');
    const meta = [r.source_name, r.episode ? ('第 ' + r.episode + ' 集') : '', r.group_name, r.quality, r.lang, r.size].filter(Boolean).join(' · ');
    return '<div class="cd-res-row"><div class="cd-res-title">' + esc(r.raw_title) + '</div>' +
      '<div class="cat-sub">' + esc(meta) + '</div>' +
      '<div class="cd-res-links">' + links + '</div></div>';
  }

  function renderDetailSources(data) {
    const box = $('#cdRes');
    if (!box) return;
    const list = data.resources || [];
    if (!list.length) {
      box.innerHTML = '<div class="cd-empty">本地 6 个资源源暂无这部作品的匹配（已收录 625 条最新资源）。可在 <a href="/resources.html" target="_blank" rel="noopener">资源页</a> 点「刷新资源」后再搜，或到 Bangumi 条目查看。</div>';
      return;
    }
    box.innerHTML = '<div class="cd-empty" style="padding-top:2px">匹配到 <b>' + list.length + '</b> 条资源：</div>' + list.map(resRowHtml).join('');
  }

  async function loadDetailSources(id) {
    const box = $('#cdRes');
    if (box) box.innerHTML = '<div class="cd-empty">正在搜索本地 6 个资源源…</div>';
    try {
      const res = await D.fetchJSON('/api/catalog/item/' + encodeURIComponent(id));
      state.detail = res;
      renderDetailSources(res);
    } catch (e) {
      if (box) box.innerHTML = '<div class="cd-empty">资源搜索失败：' + esc(e.message) + '</div>';
    }
  }

  function renderDetail(res) {
    const it = res.item || {};
    const title = it.name_cn || it.name || '未命名';
    const meta = [];
    if (it.date) meta.push('上映/开播：' + it.date);
    if (it.platform) meta.push('平台：' + it.platform);
    if (it.eps) meta.push('集数：' + it.eps);
    if (it.score) meta.push('评分：' + it.score);
    if (it.rank) meta.push('排名：#' + it.rank);
    const tags = (it.tags || []).map(function (t) { return badge(t, '#475569'); }).join('');
    $('#cdBody').innerHTML =
      '<div class="cd-head">' + coverHtml(it.cover_url, title, 'cd-cover') +
      '<div><h2 class="cd-title" id="cdTitle">' + esc(title) + '</h2>' +
      (it.name && it.name !== title ? '<div class="cd-orig">' + esc(it.name) + '</div>' : '') +
      '<div class="cat-badges">' + badge(it.category, '#2563eb') + badge(it.region, '#0891b2') + badge(it.status, '#059669') + '</div>' +
      '<div class="cd-meta">' + esc(meta.join(' · ')) + '</div>' +
      '<div class="cd-meta"><a href="https://bgm.tv/subject/' + esc(String(it.id)) + '" target="_blank" rel="noopener noreferrer">Bangumi 条目 ' + esc(String(it.id)) + ' ↗</a></div>' +
      '</div></div>' +
      '<div class="cd-section"><h3>简介</h3><div class="cd-summary">' + esc(it.summary || '暂无简介') + '</div></div>' +
      (tags ? '<div class="cd-section"><h3>标签</h3><div class="cd-tags">' + tags + '</div></div>' : '') +
      '<div class="cd-res-head"><h3>搜索资源源</h3><button class="btn" id="cdResBtn" type="button">重新搜索</button></div>' +
      '<div id="cdRes"></div>';
    const btn = $('#cdResBtn');
    if (btn) btn.addEventListener('click', function () { loadDetailSources(it.id); });
    renderDetailSources(res);
  }

  async function openDetail(id) {
    const overlay = $('#catOverlay');
    overlay.hidden = false;
    document.body.style.overflow = 'hidden';
    $('#cdBody').innerHTML = '<div class="cd-empty">加载中…</div>';
    try {
      const res = await D.fetchJSON('/api/catalog/item/' + encodeURIComponent(id));
      renderDetail(res);
    } catch (e) {
      $('#cdBody').innerHTML = '<div class="cd-empty">打开失败：' + esc(e.message) + '</div>';
    }
  }

  function closeDetail() {
    $('#catOverlay').hidden = true;
    document.body.style.overflow = '';
  }

  function bindGridClicks(container) {
    const el = $(container);
    el.addEventListener('click', function (ev) {
      const card = ev.target.closest('.cat-card[data-id]');
      if (card) openDetail(card.dataset.id);
    });
    el.addEventListener('keydown', function (ev) {
      if (ev.key !== 'Enter' && ev.key !== ' ') return;
      const card = ev.target.closest('.cat-card[data-id]');
      if (!card) return;
      ev.preventDefault();
      openDetail(card.dataset.id);
    });
  }

  function switchView(view) {
    state.view = view;
    D.$$('#catTabs button').forEach(function (b) { b.classList.toggle('active', b.dataset.view === view); });
    $('#viewAiring').hidden = view !== 'airing';
    $('#viewCatalog').hidden = view !== 'catalog';
    if (view === 'airing') loadAiring(); else loadCatalog();
  }

  function bindCatalogControls() {
    const c = state.cat;
    let timer = null;
    $('#catQ').addEventListener('input', function (ev) {
      clearTimeout(timer);
      timer = setTimeout(function () { c.q = ev.target.value.trim(); c.offset = 0; loadCatalog(); }, 320);
    });
    $('#catRegion').addEventListener('change', function (ev) { c.region = ev.target.value; c.offset = 0; loadCatalog(); });
    $('#catStatus').addEventListener('change', function (ev) { c.status = ev.target.value; c.offset = 0; loadCatalog(); });
    $('#catSort').addEventListener('change', function (ev) { c.sort = ev.target.value; c.offset = 0; loadCatalog(); });
    $('#yearFrom').addEventListener('change', function (ev) { c.year_from = ev.target.value; c.offset = 0; loadCatalog(); });
    $('#yearTo').addEventListener('change', function (ev) { c.year_to = ev.target.value; c.offset = 0; loadCatalog(); });
    $('#catPager').addEventListener('click', function (ev) {
      const b = ev.target.closest('button[data-pg]');
      if (!b || b.disabled) return;
      if (b.dataset.pg === 'prev') c.offset = Math.max(0, c.offset - c.limit);
      else c.offset = c.offset + c.limit;
      loadCatalog();
      const el = $('#catList');
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  }

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  async function refreshResources() {
    const btn = $('#airRefreshBtn');
    if (btn.disabled) return;
    btn.disabled = true;
    const old = btn.textContent;
    btn.innerHTML = '<span class="spin"></span> 抓取中…';
    try {
      await D.fetchJSON('/api/resources/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      const t0 = Date.now();
      let done = false;
      while (Date.now() - t0 < 300000) {
        await sleep(2500);
        try {
          const src = await D.fetchJSON('/api/resource-sources');
          const lr = src.last_run;
          if (lr && lr.finished && Date.parse(lr.finished) >= t0 - 5000) { done = true; break; }
        } catch (e) { /* retry */ }
      }
      D.toast(done ? '资源已刷新' : '刷新仍在后台进行', done ? 'ok' : 'err');
      loadAiring();
    } catch (e) {
      D.toast('刷新失败：' + e.message, 'err');
    } finally {
      btn.disabled = false;
      btn.textContent = old;
    }
  }

  async function boot() {
    D.startClock();
    D.markNav();
    try {
      state.stats = await D.fetchJSON('/api/catalog/stats');
    } catch (e) {
      D.toast('目录统计加载失败：' + e.message, 'err');
    }
    fillStats();
    buildSelectOptions();
    bindCatalogControls();
    bindGridClicks('#airList');
    bindGridClicks('#catList');
    $('#catTabs').addEventListener('click', function (ev) {
      const b = ev.target.closest('button[data-view]');
      if (b) switchView(b.dataset.view);
    });
    $('#catOverlay').addEventListener('click', function (ev) {
      if (ev.target === $('#catOverlay')) closeDetail();
    });
    $('#cdClose').addEventListener('click', closeDetail);
    document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape' && !$('#catOverlay').hidden) closeDetail(); });
    $('#airRefreshBtn').addEventListener('click', refreshResources);
    loadAiring();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
