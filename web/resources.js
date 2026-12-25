/* Dimension Pulse · 资源聚合 */
(function () {
  'use strict';
  const D = window.DP;
  const $ = D.$, esc = D.esc;
  const state = { items: [], facets: null, total: 0, q: '', source: '', busy: false, lastRun: null, page: 1, pageSize: 20 };

  const TYPE_LABEL = { magnet: '磁力', torrent: '种子', page: '发布页' };

  function badge(text, style) {
    if (!text) return '';
    return '<span class="pill" style="' + (style || '') + '">' + esc(text) + '</span>';
  }

  function coverHtml(cover, title) {
    if (!cover || !/^https:\/\//.test(cover)) return '<div class="res-cover placeholder">' + esc((title || '?').slice(0, 1)) + '</div>';
    return '<img class="res-cover" loading="lazy" alt="' + esc(title || '') + '" src="/api/img?u=' + encodeURIComponent(cover) + '"/>';
  }

  function renderCards() {
    const works = state.facets ? state.facets.works : 0;
    const srcs = state.facets ? (state.facets.sources || []) : [];
    const lr = state.lastRun || {};
    const upd = lr.finished ? (D.fmtDateTime(lr.finished) + ' · ' + D.ago(lr.finished)) : '—';
    const cards = [
      { label: '资源条目', value: state.total, sub: state.q || state.source ? '当前筛选结果' : '按最新发布排序' },
      { label: '作品', value: works, sub: '标题归一后聚合' },
      { label: '来源', value: srcs.length, sub: srcs.map(function (s) { return s.name + ' ' + s.count; }).join(' · ') || '尚无来源' },
      { label: '最近更新', value: upd, sub: lr.duration_ms ? ('上一轮 ' + (lr.duration_ms / 1000).toFixed(1) + 's') : '尚未在服务内刷新', small: true }
    ];
    $('#resCards').innerHTML = cards.map(function (c) {
      return '<div class="stat-card"><div class="stat-label">' + esc(c.label) + '</div>' +
        '<div class="stat-value"' + (c.small ? ' style="font-size:17px"' : '') + '>' + esc(String(c.value)) + '</div>' +
        '<div class="stat-sub">' + esc(c.sub || '') + '</div></div>';
    }).join('');
  }

  function renderTabs() {
    const tabs = [{ id: '', name: '全部来源' }].concat((state.facets && state.facets.sources) || []);
    $('#srcTabs').innerHTML = tabs.map(function (t) {
      const active = t.id === state.source ? ' class="active"' : '';
      return '<button type="button" data-source="' + esc(t.id) + '"' + active + '>' + esc(t.name) + '</button>';
    }).join('');
  }

  function buildGroups() {
    const groups = [];
    const index = {};
    state.items.forEach(function (it) {
      if (!index[it.work_id]) {
        index[it.work_id] = { work: it, items: [] };
        groups.push(index[it.work_id]);
      }
      index[it.work_id].items.push(it);
    });
    return groups;
  }

  function renderGroup(g) {
    const w = g.work;
    const title = w.work_title_zh || w.work_title || w.title;
    const titleHtml = w.bgm_id
      ? '<a href="https://bgm.tv/subject/' + esc(String(w.bgm_id)) + '" target="_blank" rel="noopener noreferrer">' + esc(title) + ' ↗</a>'
      : esc(title);
    const rows = g.items.map(function (it) {
      const tags = [
        badge(it.source_name, 'color:#60a5fa'),
        it.episode ? badge((it.episode.indexOf('-') > 0 ? '合集 ' : '第 ') + it.episode + (it.episode.indexOf('-') > 0 ? '' : ' 集'), 'color:#f59e0b') : '',
        it.group_name ? badge(it.group_name, 'color:#34d399') : '',
        it.quality ? badge(it.quality, 'color:#a78bfa') : '',
        it.lang ? badge(it.lang, 'color:#f472b6') : '',
        it.size ? badge(it.size, 'color:#94a3b8') : ''
      ].join('');
      const links = (it.links || []).map(function (l) {
        const href = D.safeHref(l.url || '');
        if (!href) return '';
        return '<a class="btn" style="padding:3px 10px;font-size:13px" href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + esc(TYPE_LABEL[l.type] || l.label || l.type || '链接') + ' ↗</a>';
      }).join('');
      return '<div class="res-row">' +
        '<div class="res-row-main"><div class="res-title">' + esc(it.raw_title) + '</div>' +
        '<div class="res-tags">' + tags + '</div></div>' +
        '<div class="res-links">' + links + '</div>' +
        '</div>';
    }).join('');
    return '<section class="res-work" id="work-' + esc(w.work_id) + '">' +
      '<div class="res-work-head">' + coverHtml(w.work_cover, title) +
      '<div><h2 class="res-work-title">' + titleHtml + '</h2>' +
      '<div class="res-work-meta">' + esc(g.items.length + ' 条资源' + (w.work_title_zh && w.work_title_zh !== w.work_title ? ' · ' + w.work_title : '')) + '</div></div>' +
      '</div>' + rows + '</section>';
  }

  function renderPager(pages, totalWorks) {
    const pager = $('#resPager');
    if (!pager) return;
    if (pages <= 1) {
      pager.innerHTML = '<span class="res-pager-info">共 ' + totalWorks + ' 个作品</span>';
      return;
    }
    pager.innerHTML =
      '<button class="btn" data-pg="prev" type="button"' + (state.page <= 1 ? ' disabled' : '') + '>← 上一页</button>' +
      '<span class="res-pager-info">第 ' + state.page + ' / ' + pages + ' 页 · 共 ' + totalWorks + ' 个作品（每页 ' + state.pageSize + ' 个）</span>' +
      '<button class="btn" data-pg="next" type="button"' + (state.page >= pages ? ' disabled' : '') + '>下一页 →</button>';
  }

  function renderList() {
    const el = $('#resList');
    if (!state.items.length) {
      el.innerHTML = '<div class="mono" style="padding:24px 0">没有匹配的资源条目</div>';
      renderPager(1, 0);
      return;
    }
    const groups = buildGroups();
    const pages = Math.max(1, Math.ceil(groups.length / state.pageSize));
    if (state.page > pages) state.page = pages;
    if (state.page < 1) state.page = 1;
    const start = (state.page - 1) * state.pageSize;
    el.innerHTML = groups.slice(start, start + state.pageSize).map(renderGroup).join('');
    renderPager(pages, groups.length);
  }

  function renderAll() {
    renderCards();
    renderTabs();
    renderList();
    $('#resMeta').textContent = '共 ' + state.total + ' 条资源' + (state.q ? '（搜索：' + state.q + '）' : '') + ' · ' + (state.source || '全部来源');
    $('#resStamp').textContent = '更新于 ' + D.fmtClock();
  }

  async function load() {
    try {
      const params = new URLSearchParams();
      params.set('limit', '1000');
      if (state.q) params.set('q', state.q);
      if (state.source) params.set('source', state.source);
      const [res, src] = await Promise.all([
        D.fetchJSON('/api/resources?' + params.toString()),
        D.fetchJSON('/api/resource-sources')
      ]);
      state.items = res.items || [];
      state.facets = res.facets || null;
      state.total = res.total || 0;
      state.lastRun = src.last_run || null;
      renderAll();
    } catch (e) {
      D.toast('资源加载失败：' + e.message, 'err');
    }
  }

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  async function refresh() {
    const btn = $('#refreshBtn');
    if (btn.disabled) return;
    btn.disabled = true;
    const old = btn.textContent;
    btn.innerHTML = '<span class="spin"></span> 抓取中…';
    try {
      await D.fetchJSON('/api/resources/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      D.toast('已开始刷新资源…');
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
      await load();
      D.toast(done ? '资源已刷新' : '刷新仍在后台进行，稍后自动刷新', done ? 'ok' : 'err');
    } catch (e) {
      D.toast('刷新失败：' + e.message, 'err');
    } finally {
      btn.disabled = false;
      btn.textContent = old;
    }
  }

  function boot() {
    D.startClock();
    D.markNav();
    const input = $('#q');
    let timer = null;
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(function () { state.q = input.value.trim(); state.page = 1; load(); }, 300);
    });
    $('#srcTabs').addEventListener('click', function (ev) {
      const b = ev.target.closest('button[data-source]');
      if (!b) return;
      state.source = b.dataset.source || '';
      state.page = 1;
      load();
    });
    const pager = $('#resPager');
    if (pager) {
      pager.addEventListener('click', function (ev) {
        const b = ev.target.closest('button[data-pg]');
        if (!b || b.disabled) return;
        if (b.dataset.pg === 'prev') state.page = Math.max(1, state.page - 1);
        else state.page += 1;
        renderList();
        const list = $('#resList');
        if (list) list.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
    $('#refreshBtn').addEventListener('click', refresh);
    load();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
