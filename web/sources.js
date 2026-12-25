/* Dimension Pulse · 信源矩阵 */
(function () {
  'use strict';
  const D = window.DP;
  const $ = D.$, esc = D.esc;
  const KIND = { media: '媒体', official: '官方', industry: '产业', database: '资料库' };
  const state = { sources: [], summary: null, zone: '', lastRun: null, busy: false };

  function statusPill(s) {
    if (s === 'ok') return '<span class="status-pill ok">OK</span>';
    if (s === '304') return '<span class="status-pill ok">304 未变</span>';
    if (s === 'error') return '<span class="status-pill err">ERROR</span>';
    return '<span class="status-pill idle">待抓取</span>';
  }

  function renderSummary() {
    const sm = state.summary || {};
    const html = '' +
      '<div class="stat-card"><div class="stat-label">已配置信源</div><div class="stat-value">' + (sm.enabled || 0) + '<small>/ ' + (sm.total || 0) + ' 启用</small></div><div class="stat-sub">覆盖 日 / 英 / 中 / 韩 四语区</div></div>' +
      '<div class="stat-card"><div class="stat-label">在线</div><div class="stat-value" style="color:var(--green)">' + (sm.ok || 0) + '</div><div class="stat-sub">最近一次抓取成功或 304</div></div>' +
      '<div class="stat-card"><div class="stat-label">异常</div><div class="stat-value" style="color:' + ((sm.error || 0) ? 'var(--red)' : 'var(--muted)') + '">' + (sm.error || 0) + '</div><div class="stat-sub">' + ((sm.error || 0) ? '下轮自动重试' : '暂无异常') + '</div></div>' +
      '<div class="stat-card"><div class="stat-label">待抓取</div><div class="stat-value">' + (sm.pending || 0) + '</div><div class="stat-sub">尚未完成首次抓取</div></div>';
    $('#sumCards').innerHTML = html;
  }

  function renderTable() {
    const rows = state.sources.filter(function (s) { return !state.zone || s.zone === state.zone; });
    if (!rows.length) {
      $('#srcBody').innerHTML = '<tr><td colspan="10" class="mono">该语区暂无信源</td></tr>';
      return;
    }
    $('#srcBody').innerHTML = rows.map(function (s) {
      const lang = D.langLabel(s.lang);
      const zoneColor = { jp: '#ff6b9d', en: '#60a5fa', cn: '#f87171', kr: '#34d399' }[s.zone] || '#94a3b8';
      const last = s.last_fetch_at ? (D.fmtDateTime(s.last_fetch_at) + ' · ' + D.ago(s.last_fetch_at)) : '—';
      return '<tr>' +
        '<td><div class="src-name">' + (s.homepage ? '<a href="' + esc(D.safeHref(s.homepage)) + '" target="_blank" rel="noopener noreferrer">' + esc(s.name) + ' ↗</a>' : esc(s.name)) + '</div>' +
        '<div class="src-url" title="' + esc(s.url) + '">' + esc(s.url) + '</div></td>' +
        '<td><span class="pill" style="--cat:' + zoneColor + ';color:' + zoneColor + ';background:rgba(148,163,184,.07);border:1px solid var(--line)">' + esc(D.zoneLabel(s.zone)) + '</span></td>' +
        '<td class="mono">' + esc(lang) + '</td>' +
        '<td>' + esc(KIND[s.kind] || s.kind || '媒体') + '</td>' +
        '<td class="mono">' + s.refresh_minutes + ' min</td>' +
        '<td>' + statusPill(s.last_status) + '</td>' +
        '<td class="mono">' + esc(last) + '</td>' +
        '<td class="mono" style="color:var(--cyan)">' + (s.recent_articles || 0) + '</td>' +
        '<td class="mono">' + (s.total_articles || 0) + '</td>' +
        '<td class="err" title="' + esc(s.last_error || '') + '">' + (s.last_error ? esc(s.last_error) : '<span style="color:var(--faint)">—</span>') + '</td>' +
        '</tr>';
    }).join('');
  }

  function renderLog() {
    const lr = state.lastRun;
    const el = $('#ingestLog');
    if (!lr) { el.textContent = ''; return; }
    el.textContent = '最近一轮抓取：' + (lr.finished ? D.fmtDateTime(lr.finished) : '—') +
      ' · 成功 ' + (lr.sources_ok || 0) + ' 源 / 304 ' + (lr.sources_304 || 0) + ' 源 / 失败 ' + (lr.sources_failed || 0) +
      ' 源 · 新增 ' + (lr.new_items || 0) + ' 条 · 耗时 ' + ((lr.duration_ms || 0) / 1000).toFixed(1) + 's' +
      (state.busy ? ' · 正在抓取中…' : '');
    $('#srcStamp').textContent = state.busy ? '抓取进行中…' : ('状态更新于 ' + D.fmtClock());
  }

  async function load() {
    try {
      const [src, st] = await Promise.all([
        D.fetchJSON('/api/sources'),
        D.fetchJSON('/api/ingest/status')
      ]);
      state.sources = src.sources || [];
      state.summary = src.summary || null;
      state.lastRun = st.last_run || null;
      state.busy = !!st.busy;
      renderSummary();
      renderTable();
      renderLog();
    } catch (e) {
      D.toast('信源状态加载失败：' + e.message, 'err');
    }
  }

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  async function refreshAll() {
    const btn = $('#refreshAllBtn');
    if (btn.disabled) return;
    const old = btn.textContent;
    btn.disabled = true;
    btn.innerHTML = '<span class="spin"></span> 抓取中…';
    state.busy = true;
    renderLog();
    try {
      await D.fetchJSON('/api/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      D.toast('已开始抓取全部信源…');
      const t0 = Date.now();
      let done = false;
      while (Date.now() - t0 < 150000) {
        await sleep(2500);
        try {
          const st = await D.fetchJSON('/api/ingest/status');
          const fin = st.last_run && st.last_run.finished ? Date.parse(st.last_run.finished) : 0;
          if (!st.busy && fin && fin >= t0 - 4000) {
            state.lastRun = st.last_run;
            state.busy = false;
            done = true;
            D.toast('抓取完成：成功 ' + (st.last_run.sources_ok || 0) + ' 源，新增 ' + (st.last_run.new_items || 0) + ' 条');
            break;
          }
        } catch (e) { /* retry */ }
      }
      if (!done) { state.busy = false; D.toast('抓取仍在后台进行，稍后自动刷新', 'err'); }
      await load();
    } catch (e) {
      state.busy = false;
      D.toast('抓取失败：' + e.message, 'err');
    } finally {
      btn.disabled = false;
      btn.textContent = old;
    }
  }

  function boot() {
    D.startClock();
    D.markNav();
    $('#zoneTabs').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-zone]'); if (!b) return;
      state.zone = b.dataset.zone;
      D.$$('#zoneTabs button').forEach(function (x) { x.classList.toggle('active', x === b); });
      renderTable();
    });
    $('#refreshAllBtn').addEventListener('click', refreshAll);
    load();
    setInterval(function () { if (!document.hidden && !state.busy) load(); }, 30000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
