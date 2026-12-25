/* Dimension Pulse · 前沿雷达 */
(function () {
  'use strict';
  const D = window.DP;
  const $ = D.$, $$ = D.$$, esc = D.esc;

  const FORMAT = { TV: 'TV 动画', TV_SHORT: '短片动画', MOVIE: '剧场版', OVA: 'OVA', ONA: '网络动画', SPECIAL: '特别篇', MUSIC: '音乐', MANGA: '漫画', NOVEL: '轻小说', ONE_SHOT: '短篇' };
  const STATUS = { RELEASING: '连载中', FINISHED: '已完结', NOT_YET_RELEASED: '未开播', HIATUS: '休载', CANCELLED: '已取消' };
  const SEASON = { WINTER: '冬季', SPRING: '春季', SUMMER: '夏季', FALL: '秋季' };
  const WEEK_CN = ['', '周一', '周二', '周三', '周四', '周五', '周六', '周日'];
  const STEAM_TABS = [['top_sellers', '热销榜'], ['new_releases', '新品'], ['coming_soon', '即将推出'], ['specials', '特惠']];

  const state = { radar: null, wd: null, steamTab: 'top_sellers', loading: false };

  function skeletonCards(n, h) {
    let s = '';
    for (let i = 0; i < n; i++) s += '<div class="skeleton" style="height:' + (h || 260) + 'px"></div>';
    return s;
  }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  function anilistCard(it, i) {
    const cover = D.safeImg(it.cover);
    const title = it.title_english || it.title_romaji || it.title_native || '—';
    const sub = it.title_english ? it.title_romaji : (it.title_native || '');
    const tags = [];
    if (it.format) tags.push(FORMAT[it.format] || it.format);
    if (it.year || it.season) tags.push(((it.season ? SEASON[it.season] || it.season : '') + ' ' + (it.year || '')).trim());
    (it.genres || []).slice(0, 2).forEach(function (g) { tags.push(g); });
    const metaBits = [];
    if (it.episodes) metaBits.push(it.episodes + ' 话');
    if (it.chapters) metaBits.push(it.chapters + ' 话');
    if (it.volumes) metaBits.push(it.volumes + ' 卷');
    return '<a class="rank-card" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer">' +
      '<div class="radar-cover">' +
      '<span class="rank-no-big">#' + (i + 1) + '</span>' +
      (it.score ? '<span class="score-badge">★ ' + it.score + '</span>' : '') +
      (cover ? '<img src="' + esc(cover) + '" alt="" loading="lazy" referrerpolicy="no-referrer">' : '') +
      '</div>' +
      '<div class="rank-body">' +
      '<h3 class="rank-title">' + esc(title) + '</h3>' +
      (sub && sub !== title ? '<div class="rank-native">' + esc(sub) + '</div>' : '') +
      '<div class="rank-tags">' + tags.map(function (t) { return '<span class="genre-pill">' + esc(t) + '</span>'; }).join('') + '</div>' +
      '<div class="rank-foot"><span>热度 <b>' + D.fmtNum(it.popularity) + '</b></span>' +
      (metaBits.length ? '<span>' + esc(metaBits.join(' · ')) + '</span>' : '') +
      (it.status ? '<span>' + esc(STATUS[it.status] || it.status) + '</span>' : '') + '</div>' +
      '</div></a>';
  }

  function renderAnilist() {
    const al = (state.radar && state.radar.anilist) || {};
    const anime = al.anime || [], manga = al.manga || [];
    $('#animeGrid').innerHTML = anime.length ? anime.map(anilistCard).join('') :
      '<div class="empty-state"><b>趋势榜暂无数据</b>AniList 接口稍后会自动重试。</div>';
    $('#mangaGrid').innerHTML = manga.length ? manga.map(anilistCard).join('') :
      '<div class="empty-state"><b>趋势榜暂无数据</b>AniList 接口稍后会自动重试。</div>';
    $('#animeSub').textContent = 'AniList · 全球实时趋势 · TOP ' + anime.length;
  }

  function renderWeekdayTabs() {
    const days = ((state.radar && state.radar.bangumi) || {}).days || [];
    if (!days.length) { $('#wdTabs').innerHTML = ''; return; }
    const stamp = (state.radar && state.radar.updated_at) || '';
    const cstWd = stamp ? (new Date(new Date(stamp).getTime() + 8 * 3600 * 1000).getUTCDay() || 7) : ((new Date(Date.now() + 8 * 3600 * 1000).getUTCDay()) || 7);
    if (!state.wd) state.wd = cstWd;
    $('#wdTabs').innerHTML = days.map(function (d) {
      const id = d.weekday.id;
      return '<button type="button" data-wd="' + id + '" class="' + (state.wd === id ? 'active ' : '') + (id === cstWd ? 'today' : '') + '">' +
        esc(WEEK_CN[id] || d.weekday.cn || d.weekday.en) + '<span class="n" style="opacity:.55;margin-left:4px;font-family:var(--mono);font-size:10px">' + (d.items || []).length + '</span>' +
        (id === cstWd ? '<span class="dot"></span>' : '') + '</button>';
    }).join('');
  }

  function renderBgm() {
    const bg = (state.radar && state.radar.bangumi) || {};
    const days = bg.days || [];
    renderWeekdayTabs();
    const day = days.find(function (d) { return d.weekday && d.weekday.id === Number(state.wd); }) || days[0];
    if (!day || !(day.items || []).length) {
      $('#bgmGrid').innerHTML = '<div class="empty-state"><b>这一天暂无放送数据</b>换一个星期看看。</div>';
      return;
    }
    $('#bgmSub').textContent = 'Bangumi · ' + (day.weekday.cn || day.weekday.en || WEEK_CN[state.wd]) + ' · ' + day.items.length + ' 部在播';
    $('#bgmGrid').innerHTML = day.items.map(function (it) {
      const img = D.safeImg(it.image);
      const sub = it.name_cn && it.name_ja && it.name_cn !== it.name_ja ? it.name_ja : '';
      const score = it.score ? Number(it.score).toFixed(1) : '';
      return '<a class="bgm-card" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer" title="' + esc(it.summary || it.name) + '">' +
        '<span class="cover">' + (img ? '<img src="' + esc(img) + '" alt="" loading="lazy" referrerpolicy="no-referrer">' : '') + '</span>' +
        '<span class="bgm-info">' +
        '<span class="bgm-name">' + esc(it.name) + '</span>' +
        (sub ? '<span class="bgm-sub">' + esc(sub) + '</span>' : '') +
        '<span class="bgm-meta">' +
        (score ? '<span class="bgm-score">★ ' + score + '</span>' : '<span>暂无评分</span>') +
        (it.total ? '<span>' + D.fmtNum(it.total) + ' 人评</span>' : '') +
        (it.rank ? '<span>#' + it.rank + '</span>' : '') +
        '</span></span></a>';
    }).join('');
  }

  function renderSteam() {
    const st = (state.radar && state.radar.steam) || {};
    $('#steamTabs').innerHTML = STEAM_TABS.map(function (t) {
      return '<button type="button" data-steam="' + t[0] + '" class="' + (state.steamTab === t[0] ? 'active' : '') + '">' + t[1] + '</button>';
    }).join('');
    const items = st[state.steamTab] || [];
    if (!items.length) {
      $('#steamList').innerHTML = '<div class="empty-state"><b>Steam 榜单暂无数据</b>稍后会自动重试。</div>';
      return;
    }
    $('#steamList').innerHTML = items.map(function (it, i) {
      const img = D.safeImg(it.image);
      const p = D.price(it.final_price);
      const orig = it.discounted && it.original_price ? '<span class="orig">' + esc(D.price(it.original_price)) + '</span>' : '';
      const disc = it.discount_percent ? '<span class="discount">-' + it.discount_percent + '%</span>' : '';
      return '<a class="steam-row" href="' + esc(D.safeHref(it.url)) + '" target="_blank" rel="noopener noreferrer">' +
        '<span class="steam-no">' + String(i + 1).padStart(2, '0') + '</span>' +
        '<span class="steam-img">' + (img ? '<img src="' + esc(img) + '" alt="" loading="lazy" referrerpolicy="no-referrer">' : '') + '</span>' +
        '<span class="steam-name">' + esc(it.name) + '</span>' +
        '<span class="steam-price">' + disc + orig + '<span class="final">' + esc(p || '—') + '</span></span>' +
        '</a>';
    }).join('');
  }

  function renderAll() {
    const r = state.radar || {};
    $('#radarUpdated').textContent = r.updated_at ? (D.fmtDateTime(r.updated_at) + '（' + D.ago(r.updated_at) + '）') : '尚未生成';
    const errs = r.errors || [];
    $('#radarErrors').textContent = errs.length ? ('部分数据源异常：' + errs.length + ' 项') : '';
    renderAnilist();
    renderBgm();
    renderSteam();
  }

  async function load() {
    try {
      state.radar = await D.fetchJSON('/api/radar');
      renderAll();
    } catch (e) {
      D.toast('雷达数据加载失败：' + e.message, 'err');
      $('#animeGrid').innerHTML = '<div class="empty-state"><b>加载失败</b>' + esc(e.message) + '</div>';
    }
  }

  async function refresh() {
    const btn = $('#radarRefreshBtn');
    if (btn.disabled) return;
    const oldText = btn.textContent;
    const oldStamp = (state.radar && state.radar.updated_at) || '';
    btn.disabled = true;
    btn.innerHTML = '<span class="spin"></span> 抓取中…';
    try {
      await D.fetchJSON('/api/radar/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      let done = false;
      const t0 = Date.now();
      while (Date.now() - t0 < 40000) {
        await sleep(2200);
        try {
          const r = await D.fetchJSON('/api/radar');
          if (r.updated_at && r.updated_at !== oldStamp) {
            state.radar = r;
            renderAll();
            done = true;
            break;
          }
        } catch (e) { /* retry */ }
      }
      D.toast(done ? '雷达数据已刷新' : '刷新仍在进行，稍后自动更新', done ? '' : 'err');
    } catch (e) {
      D.toast('刷新失败：' + e.message, 'err');
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  }

  function boot() {
    D.startClock();
    D.markNav();
    D.$('#animeGrid').innerHTML = skeletonCards(5, 280);
    D.$('#mangaGrid').innerHTML = skeletonCards(5, 280);
    D.$('#bgmGrid').innerHTML = skeletonCards(8, 104);
    D.$('#steamList').innerHTML = skeletonCards(6, 72);
    $('#wdTabs').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-wd]'); if (!b) return;
      state.wd = Number(b.dataset.wd);
      renderBgm();
    });
    $('#steamTabs').addEventListener('click', function (ev) {
      const b = ev.target.closest('[data-steam]'); if (!b) return;
      state.steamTab = b.dataset.steam;
      renderSteam();
    });
    $('#radarRefreshBtn').addEventListener('click', refresh);
    load().then(function () {
      if (location.hash === '#airing' || location.hash === '#steam') {
        const el = document.querySelector(location.hash);
        if (el) setTimeout(function () { el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, 120);
      }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
