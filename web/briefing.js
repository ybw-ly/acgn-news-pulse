/* Dimension Pulse · 次元简报 */
(function () {
  'use strict';
  const D = window.DP;
  const $ = D.$, esc = D.esc;
  const WIN_TEXT = { '24h': '24 小时', '48h': '48 小时', '72h': '3 天' };

  const state = { window: '24h', data: null, aiBusy: false };
  const qp = new URLSearchParams(location.search);
  if (qp.get('window') && WIN_TEXT[qp.get('window')]) state.window = qp.get('window');

  function renderStats(b) {
    const catList = (b.stats.categories || []).filter(function (c) { return c.id !== 'other'; }).sort(function (a, c) { return c.count - a.count; });
    const top = catList[0] || { label: '—', count: 0 };
    const n = Number(b.delta_pct || 0);
    const deltaCls = n > 0 ? 'up' : (n < 0 ? 'down' : 'flat');
    const deltaTxt = '较上一窗口 ' + (n > 0 ? '+' : '') + n.toFixed(1) + '%';
    const cats = b.stats.categories || [];
    const cov = b.stats.coverage || {};
    const health = b.stats.health || {};
    const html = '' +
      '<div class="stat-card"><div class="stat-label">收录情报</div><div class="stat-value">' + b.total + '<small>条</small></div>' +
      '<div class="stat-sub"><span class="delta ' + deltaCls + '" style="margin-top:0">' + (n > 0 ? '▲' : (n < 0 ? '▼' : '•')) + ' ' + esc(deltaTxt) + '</span></div></div>' +
      '<div class="stat-card"><div class="stat-label">最活跃领域</div><div class="stat-value" style="font-family:var(--font);font-size:22px;color:' + top.color + '">' + esc(top.label) + '<small>' + top.count + ' 条</small></div>' +
      '<div class="stat-sub">' + cats.filter(function (c) { return c.count > 0; }).map(function (c) { return esc(c.label.split('·')[0]) + ' ' + c.count; }).join(' · ') + '</div></div>' +
      '<div class="stat-card"><div class="stat-label">中文覆盖</div><div class="stat-value">' + (cov.pct != null ? cov.pct : '—') + '<small>%</small></div>' +
      '<div class="stat-sub">外文标题已译 ' + (cov.zh_done || 0) + ' / ' + (cov.non_zh || 0) + ' 条</div></div>' +
      '<div class="stat-card"><div class="stat-label">信源在线</div><div class="stat-value">' + (health.sources_ok || 0) + '<small>/ ' + (health.sources_total || 0) + '</small></div>' +
      '<div class="stat-sub">' + (health.sources_err ? ('异常 ' + health.sources_err + ' 源，见信源矩阵') : '全部正常') + '</div></div>';
    $('#briefStats').innerHTML = html;
  }

  function renderAI(b) {
    const ai = b.ai;
    const body = $('#aiBody');
    const btn = $('#aiBtn');
    const meta = $('#aiMeta');
    if (state.aiBusy) {
      body.innerHTML = '<div class="ai-empty"><span class="spin" style="width:15px;height:15px;border:2px solid rgba(34,211,238,.25);border-top-color:var(--cyan);border-radius:50%;display:inline-block;animation:spin .8s linear infinite"></span>正在根据头条标题生成今日总览…</div>';
      btn.disabled = true;
      btn.textContent = '生成中…';
      meta.textContent = '';
      return;
    }
    btn.disabled = false;
    const t = ai && ai.text;
    if (!t || (!t.lead && !(t.bullets || []).length)) {
      meta.textContent = '';
      btn.textContent = '生成 AI 总览';
      body.innerHTML = '<div class="ai-empty">让 AI 只根据已收录的头条标题与统计，生成一段 4–6 条要点的今日 ACGN 总览；不编造未提供的事实。</div>';
      return;
    }
    meta.textContent = (ai.model || 'deepseek-chat') + ' · ' + (ai.created_at ? D.fmtDateTime(ai.created_at) : '');
    btn.textContent = '重新生成';
    let html = '';
    if (t.lead) html += '<p class="ai-lead">' + esc(t.lead) + '</p>';
    const hasDetails = (t.bullets || []).length || (t.watch || []).length;
    if (hasDetails) html += '<details class="jw-ai-more"><summary>展开要点与关注事项</summary>';
    if ((t.bullets || []).length) {
      html += '<ul class="ai-bullets">' + t.bullets.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>';
    }
    if ((t.watch || []).length) {
      html += '<div class="ai-watch"><b>接下来关注</b>' + t.watch.map(function (x) { return '<span style="margin-right:14px">' + esc(x) + '</span>'; }).join('') + '</div>';
    }
    if (hasDetails) html += '</details>';
    html += '<div class="ai-meta" style="margin-top:10px">仅基于当前窗口标题与统计生成，未做事实核查。</div>';
    body.innerHTML = html;
    const more = body.querySelector(".jw-ai-more");
    if (more) more.addEventListener("toggle",()=>{more.querySelector("summary").textContent=more.open?"收起要点与关注事项":"展开要点与关注事项";});
  }

  function briefItemHTML(it, showTag) {
    const isZh = it.lang === 'zh' || it.lang === 'zh-Hant';
    const zh = it.title_zh || '';
    const title = isZh ? it.title : (zh || it.title);
    const orig = (!isZh && zh && zh !== it.title) ? it.title : '';
    const tags = showTag ? (it.tags || []).slice(0, 3).map(function (t) { return '<span class="tag">' + esc(D.tagLabel(t)) + '</span>'; }).join('') : '';
    return '<div class="brief-item">' +
      '<div class="t">' + esc(D.fmtHM(it.published_at)) + '</div>' +
      '<div>' +
      '<a class="ttl" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer">' + esc(title) + '</a>' +
      (orig ? '<div class="o">' + esc(orig) + '</div>' : '') +
      '<div class="m"><span>' + esc(it.source_name) + '</span>' + tags +
      (it.entities || []).slice(0, 3).map(function (e) { return '<span class="ent">' + esc(e) + '</span>'; }).join('') + '</div>' +
      '</div></div>';
  }

  function renderLead(b) {
    const items = (b.top_items || []).slice(0, 4);
    $('#leadCount').textContent = items.length ? ('按重要度 · ' + items.length + ' 条') : '';
    if (!items.length) {
      $('#leadList').innerHTML = '<div class="empty-state"><b>当前窗口暂无情报</b>试试切换更长的统计窗口，或稍后再来。</div>';
      return;
    }
    $('#leadList').innerHTML = '<div class="lead-list">' + items.map(function (it, i) {
      const isZh = it.lang === 'zh' || it.lang === 'zh-Hant';
      const zh = it.title_zh || '';
      const title = isZh ? it.title : (zh || it.title);
      const orig = (!isZh && zh && zh !== it.title) ? it.title : '';
      const meta = D.catMeta(it.category);
      return '<div class="lead-item" style="border-left:3px solid ' + meta.color + '">' +
        '<div class="lead-no">' + String(i + 1).padStart(2, '0') + '</div>' +
        '<div style="min-width:0">' +
        '<a class="lead-title" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer">' + esc(title) + '</a>' +
        (orig ? '<div class="lead-orig">' + esc(orig) + '</div>' : '') +
        '<div class="lead-meta"><span class="pill pill-cat" style="--cat:' + meta.color + '">' + esc(meta.label) + '</span>' +
        '<span>' + esc(it.source_name) + '</span><span>' + esc(D.fmtDateTime(it.published_at)) + '</span>' +
        (it.entities || []).slice(0, 4).map(function (e) { return '<span class="ent">' + esc(e) + '</span>'; }).join('') +
        '</div></div></div>';
    }).join('') + '</div>';
  }

  function renderSections(b) {
    const secs = (b.sections || []).filter(function (s) { return s.id !== 'other'; });
    let html = '';
    secs.forEach(function (s) {
      if (!s.items || !s.items.length) return;
      html += '<section class="brief-section">' +
        '<div class="brief-section-head">' +
        '<h2><span class="dot" style="--c:' + s.color + '"></span>' + esc(s.label) + ' <span class="n">' + s.count + ' 条 · 选摘 ' + s.items.length + '</span></h2>' +
        '<a class="more" href="/?category=' + encodeURIComponent(s.id) + '&window=' + encodeURIComponent(b.window) + '">查看全部 →</a>' +
        '</div>' +
        s.items.map(function (it) { return briefItemHTML(it, true); }).join('') +
        '</section>';
    });
    const other = secs.find(function (s) { return s.id === 'other'; });
    if (other && other.items && other.items.length) {
      html += '<section class="brief-section"><div class="brief-section-head"><h2><span class="dot" style="--c:#94a3b8"></span>综合短讯 <span class="n">' + other.count + ' 条</span></h2>' +
        '<a class="more" href="/?category=other&window=' + encodeURIComponent(b.window) + '">查看全部 →</a></div>' +
        other.items.slice(0, 5).map(function (it) { return briefItemHTML(it, false); }).join('') + '</section>';
    }
    $('#briefSections').innerHTML = html || '<div class="empty-state"><b>暂无分版内容</b></div>';
  }

  function renderSide(b) {
    const air = (b.airing_today && b.airing_today.items) || [];
    $('#briefAiring').innerHTML = air.length ? air.slice(0, 8).map(function (it) {
      const img = D.safeImg(it.image);
      return '<a class="mini-item" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer" title="' + esc(it.name) + '">' +
        '<span class="mini-cover">' + (img ? '<img src="' + esc(img) + '" alt="" loading="lazy" referrerpolicy="no-referrer">' : '') + '</span>' +
        '<span class="mini-name">' + esc(it.name) + '</span>' +
        (it.score ? '<span class="mini-score">' + Number(it.score).toFixed(1) + '</span>' : '') + '</a>';
    }).join('') : '<div class="brief-empty">暂无放送数据</div>';

    const st = b.steam_top || [];
    $('#briefSteam').innerHTML = st.length ? st.map(function (it, i) {
      return '<a class="rank-row" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer">' +
        '<span class="rank-no">' + String(i + 1).padStart(2, '0') + '</span>' +
        '<span class="rank-name">' + esc(it.name) + '</span>' +
        '<span class="rank-val">' + esc(it.discounted && it.discount_percent ? ('-' + it.discount_percent + '%') : (D.price(it.final_price) || '')) + '</span></a>';
    }).join('') : '<div class="brief-empty">暂无 Steam 数据</div>';

    const rising = b.stats.rising || [];
    $('#briefRising').innerHTML = rising.length ? rising.map(function (e) {
      return '<a class="echip k-' + esc(e.kind || 'ip') + '" href="/?q=' + encodeURIComponent(e.name) + '" title="当前 ' + e.count + ' 条 · 上一窗口 ' + e.prev + ' 条">' +
        esc(e.name) + '<span class="d">+' + e.delta + '</span></a>';
    }).join('') : '<span class="brief-empty">当前窗口暂无升温实体</span>';
  }

  function renderAll() {
    const b = state.data;
    if (!b) return;
    $('#briefDate').textContent = b.date_cn + ' · 星期' + b.weekday_cn;
    $('#briefWindowText').textContent = WIN_TEXT[b.window] || b.window;
    $('#briefWindowMeta').textContent = '过去 ' + b.hours + ' 小时';
    $('#briefGenerated').textContent = D.fmtDateTime(b.generated_at) + '（UTC+8）';
    renderStats(b);
    renderAI(b);
    renderLead(b);
    renderSections(b);
    renderSide(b);
    document.title = '次元简报 · ' + b.date + ' — 次元脉冲';
  }

  async function load() {
    try {
      state.data = await D.fetchJSON('/api/briefing?window=' + encodeURIComponent(state.window));
      renderAll();
    } catch (e) {
      D.toast('简报加载失败：' + e.message, 'err');
      $('#briefSections').innerHTML = '<div class="empty-state"><b>加载失败</b>' + esc(e.message) + '</div>';
    }
  }

  async function generateAI() {
    if (state.aiBusy) return;
    state.aiBusy = true;
    renderAI(state.data || {});
    try {
      const has = state.data && state.data.ai;
      const res = await D.fetchJSON('/api/briefing/ai?window=' + encodeURIComponent(state.window) + (has ? '&force=1' : ''), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}'
      });
      if (!res || !res.ok) throw new Error((res && res.error) || '生成失败');
      if (state.data) state.data.ai = { text: res.text, model: res.model, created_at: res.created_at };
      state.aiBusy = false;
      renderAI(state.data);
      D.toast('AI 总览已生成');
    } catch (e) {
      state.aiBusy = false;
      renderAI(state.data || {});
      D.toast('AI 总览生成失败：' + e.message, 'err');
    }
  }

  function syncWinButtons() {
    D.$$('#briefWinSeg button').forEach(function (b) { b.classList.toggle('active', b.dataset.win === state.window); });
  }

  function boot() {
    D.startClock();
    D.markNav();
    syncWinButtons();
    $('#briefWinSeg').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-win]'); if (!b) return;
      if (state.window === b.dataset.win) return;
      state.window = b.dataset.win;
      syncWinButtons();
      $('#aiBtn').textContent = '生成 AI 总览';
      load();
    });
    $('#printBtn').addEventListener('click', function () { window.print(); });
    $('#aiBtn').addEventListener('click', generateAI);
    load();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
