/* 经纬 • 共享阅读界面。只读取本站的公开信源列表，保留各站原生业务逻辑。 */
(() => {
  'use strict';
  const root = document.documentElement;
  if (!root.dataset.suite) return;
  const key = 'jingwei.reading.theme';
  const query = new URL(location.href);
  const valid = s => s === 'dark' || s === 'light';
  let theme = 'light';
  try {
    const given = query.searchParams.get('jw-mode');
    if (valid(given)) {
      theme = given;
      query.searchParams.delete('jw-mode');
      history.replaceState(history.state, '', query);
      localStorage.setItem(key, theme);
    } else if (valid(localStorage.getItem(key))) theme = localStorage.getItem(key);
  } catch (_) { /* Private windows and standalone receivers can disable storage. */ }
  root.dataset.theme = theme;
  const $ = (selector, parent = document) => parent.querySelector(selector);
  const all = (selector, parent = document) => [...parent.querySelectorAll(selector)];
  const platform = root.dataset.suite;
  const insert = (parent, tag, css, text) => {
    const element = document.createElement(tag);
    if (css) element.className = css;
    if (text != null) element.textContent = String(text);
    parent.append(element);
    return element;
  };
  const fmt = n => Number(n).toLocaleString('zh-CN');
  const local = ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname);
  const offline = location.protocol === 'file:';
  const gatewayDomains = new Set(['news','event','books','oss','trpg','acg'].map(k => k+'.example.com'));
  const clock = new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'long',day:'numeric',weekday:'long'});
  const short = new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
  function applyTheme(mode) {
    theme = mode;
    root.dataset.theme = theme;
    const dark = mode === 'dark', btn = $('#jw-theme');
    if (!btn) return;
    btn.setAttribute('aria-pressed', String(dark));
    btn.title = btn.ariaLabel = dark ? '切换到浅色' : '切换到深色';
    $('span',btn).textContent = dark ? '浅色' : '深色';
    const meta = $('meta[name="theme-color"]');
    if (meta) meta.content = dark ? '#191d20' : '#faf9f6';
    all('.suite-sites a').forEach(a => {
      const url = new URL(a.dataset.public);
      if (local) {
        url.protocol = 'http:';
        url.hostname = location.hostname;
        url.port = a.dataset.port;
      }
      url.searchParams.set('jw-mode',mode);
      a.href = url.href;
    });
    window.dispatchEvent(new CustomEvent('jw-theme', {detail:mode}));
  }
  function installGateway() {
    const host = $('#wr-site-tabs'), apps = $('#jw-apps');
    if (!host || !apps) return;
    /* Reuse gateway-provided nodes and permission checks, never reconstruct restricted links. */
    all('a[href]',host).forEach(a => {
      try {
        if (gatewayDomains.has(new URL(a.href).hostname)) a.classList.add('jw-duplicate');
      } catch (_) {}
    });
    all('details',host).forEach(d => {
      const links = all('a,button',d);
      if (links.length) {
        links.forEach(a => d.before(a));
        d.hidden = true;
      }
    });
    $('.jw-pop',apps).append(host);
    apps.hidden = false;
  }
  function wireNavigation() {
    const line = $('.suite-header');
    if (!line) return;
    installGateway();
    const today = () => { const e = $('#jw-date'); e.textContent = clock.format(new Date()).replace('星期',' 星期'); };
    today();
    document.addEventListener('visibilitychange', () => { if (!document.hidden) today(); });
    const menus = all('details.jw-drop');
    const close = except => menus.forEach(d=>{if(d !== except) d.open=false;});
    for (const d of menus) {
      d.addEventListener('toggle',()=>{if(d.open) close(d);});
      d.addEventListener('focusout',e=>{if(e.relatedTarget && !d.contains(e.relatedTarget))d.open=false;});
    }
    document.addEventListener('click',e=>{if(!e.target.closest('.jw-drop') || e.target.closest('a,button'))close();});
    document.addEventListener('keydown',e=>{
      if(e.key==='Escape') {
        const opened=menus.find(d=>d.open);
        if (opened) { close(); $('summary',opened).focus(); }
      }
    });
    $('#jw-theme').addEventListener('click',()=>{
      applyTheme(theme === 'dark'?'light':'dark');
      try { localStorage.setItem(key,theme); } catch (_) {}
    });
    window.addEventListener('storage',e=>{if(e.key===key && valid(e.newValue))applyTheme(e.newValue);});
    applyTheme(theme);
    const views = $('.suite-nav #viewTabs');
    if (views) {
      const update=()=>all('button[data-view]',views).forEach(e=>{
        if(e.classList.contains('active'))e.setAttribute('aria-current','page');
        else e.removeAttribute('aria-current');
      });
      new MutationObserver(update).observe(views,{subtree:true,attributes:true,attributeFilter:['class']});
      update();
    }
    const translate = $('.jw-actions .jw-translate');
    if(translate) {
      const reflect = () => {
        const pressed = translate.getAttribute('aria-pressed');
        const on = pressed == null ? translate.matches('.active,.is-on,.on,.toggle-on') || /[开啟]$/.test(translate.textContent.trim()) : pressed === 'true';
        translate.dataset.on = String(on);
        translate.setAttribute('aria-label','自动翻译，当前'+(on?'已开':'已关'));
      };
      new MutationObserver(reflect).observe(translate,{attributes:true,childList:true,attributeFilter:['aria-pressed','class']});
      reflect();
    }
    const search = $('.jw-search input');
    if(search && !search.getAttribute('aria-label'))search.setAttribute('aria-label',search.placeholder || '搜索本站');
    if(offline) {
      for (const e of all('.suite-nav a[href^="/"]')) e.href='https://news.example.com'+e.getAttribute('href');
      const brand = $('.jw-home');
      if(brand)brand.href='https://news.example.com/';
    }
  }
  function wireDialog(dialog, button, open) {
    if (!dialog || !button) return;
    const closer = $('.jw-close',dialog);
    button.addEventListener('click',()=>{
      open();
      if (!dialog.open) {
        dialog.showModal();
        root.classList.add('jw-locked');
        button.setAttribute('aria-expanded','true');
      }
    });
    closer.addEventListener('click',()=>dialog.close());
    dialog.addEventListener('close',()=>{
      root.classList.remove('jw-locked');
      button.setAttribute('aria-expanded','false');
      if (button.isConnected)button.focus({preventScroll:true});
    });
    dialog.addEventListener('click', e => {
      if (e.target!==dialog) return;
      const b=dialog.getBoundingClientRect();
      if (e.clientX < b.left || e.clientX>b.right || e.clientY<b.top || e.clientY>b.bottom) dialog.close();
    });
    dialog.addEventListener('keydown',e=>{ if(e.key==='Escape'||e.key==='/')e.stopPropagation(); });
  }
  function wireFilters() {
    const pane = $('.jw-filters'), popup = $('#jw-filters');
    if (!pane || !popup) return;
    const marker = document.createComment('filters');
    pane.before(marker);
    const restore=()=>{ if (popup.contains(pane)) marker.after(pane); };
    popup.addEventListener('close',restore);
    const wide = matchMedia('(min-width: 981px)');
    wide.addEventListener('change',()=>{if(wide.matches && popup.open){popup.close();restore();}});
    wireDialog(popup,$('#jw-filter-open'),()=>{$('.jw-filter-body',popup).append(pane);});
    $('.jw-filter-done',popup).addEventListener('click',()=>popup.close());
  }
  const feeds={
    news:['/api/feeds','feeds','last_count','最近返回'],
    event:['/api/sources','items','signal_count','关联线索'],
    acg:['/api/sources','sources','total_articles','已收录'],
    oss:['/api/sources','sources','total_items','累计收录'],
    books:['/api/sources','sources','total_count','已收录'],
    trpg:['/api/intel/sources','sources','total_seen','累计发现']
  };
  function statusOf(s) {
    const enabled=![false,0,'0'].includes(s.enabled);
    const raw=String(s.last_status??'').toLowerCase();
    const at=s.last_fetch_at||s.last_sync_at||s.fetched_at;
    if(!enabled)return ['off','停用'];
    if(/^(fetching|running|pending)$/.test(raw))return ['wait','采集中'];
    if(/^(304|not_modified|unchanged)$/.test(raw))return ['ok','无变更'];
    if(/^(empty|no_items)$/.test(raw))return ['alert','无返回'];
    if(/^(ok|success|200|2\d\d)$/.test(raw) || (platform==='trpg' && Boolean(s.ok)))return ['ok','正常'];
    if(/^(429|rate_limited)$/.test(raw)|| /\b429\b/.test(s.last_error||''))return ['alert','限流'];
    if (!at && !s.last_error) return ['wait','待采集'];
    return ['alert','需复查'];
  }
  function sourceDialog() {
    const popup=$('#jw-health'), trigger=$('#jw-health-open');
    if (!popup || !trigger || !feeds[platform]) return;
    const input=$('#jw-find'), options=$('#jw-select'), list=$('#jw-results'), note=$('#jw-summary');
    const [path, prop, count, label]=feeds[platform];
    const changes=JSON.parse(popup.dataset.changes);
    let rows=[], request=null;
    const queryResults=()=>{
      const q=input.value.trim().toLocaleLowerCase();
      const show=rows.filter(s=>{
        switch(options.value) {
          case 'alert':if(s.state!=='alert')return false;break;
          case 'added':if(s.change!=='新增')return false;break;
          case 'other':if(!s.change || s.change==='新增')return false;break;
          case 'off':if(s.state!=='off')return false;break;
          case 'wait':if(s.state!=='wait')return false;break;
        }
        return s.key.includes(q);
      });
      list.replaceChildren();
      $('#jw-count').textContent=fmt(show.length)+' 个结果';
      if (!show.length) {
        insert(list,'p','jw-blank','没有匹配的信源。试试其他名称，或选择全部。');
        return;
      }
      const part=document.createDocumentFragment();
      for (const s of show) {
        const li=insert(part,'li','jw-source'), body=insert(li,'div','jw-info'), head=insert(body,'div','jw-name');
        let url;
        try { url=new URL(s.homepage||s.home); } catch (_) {}
        if(url && ['https:','http:'].includes(url.protocol) && !url.username && !url.password) {
          const link=insert(head,'a','',s.name||s.id);
          link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';link.title='打开信源主页';
        } else insert(head,'b','',s.name||s.id);
        if(s.change)insert(head,'span','jw-change',s.change);
        const at=new Date(s.last_fetch_at||s.last_sync_at||s.fetched_at||'');
        const info=insert(body,'small','',[
          s.country_label||s.region||s.country||s.zone,
          s.language_label||s.lang||s.language,
          s.kind==='telegram'?'Telegram':s.group_label||s.desk_label,
          Number.isFinite(+at)?'采集 '+short.format(at):'尚未采集',
          s[count]!=null?label+' '+fmt(s[count]):''
        ].filter(Boolean).join(' · '));
        if(Number.isFinite(+at))info.title=at.toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})+'（北京时间）';
        if (s.state==='alert') {
          let why=String(s.last_error||'').match(/\b(40[01349]|410|429|50[0-4])\b/);
          const hint=why?'HTTP '+why[0]:/timeout|timed out|超时/i.test(s.last_error||'')?'连接超时':/SSL|TLS|certificate/i.test(s.last_error||'')?'加密连接失败':'';
          if(hint)insert(body,'small','jw-warn',hint);
        }
        insert(li,'strong','jw-state jw-'+s.state,s.caption);
      }
      list.append(part);
    };
    const refresh=async()=>{
      if(request)request.abort();
      const controller=new AbortController();
      request=controller;
      const timer=setTimeout(()=>controller.abort(),45000);
      note.textContent='正在读取本站最近一次采集状态…';
      list.replaceChildren();
      $('#jw-count').textContent='';
      options.disabled=input.disabled=true;
      try{
        const res=await fetch(path,{signal:controller.signal,cache:'no-store',credentials:'same-origin'});
        if(!res.ok)throw new Error();
        const data=await res.json();
        if(!Array.isArray(data[prop]))throw new Error();
        if(request!==controller)return;
        const order={alert:0,wait:1,ok:2,off:3};
        rows=data[prop].filter(s=>s.kind!=='discord'||s.enabled).map(s=>{
          const [state,caption]=statusOf(s), change=changes[String(s.id).toLowerCase()]||'';
          return {...s,state,caption,change,key:[s.name,s.publisher,s.id,s.country_label,s.country,s.group_label,s.desk_label,s.kind,s.language_label,s.lang,s.language,s.home,s.homepage].filter(Boolean).join(' ').toLocaleLowerCase()};
        }).sort((a,b)=>order[a.state]-order[b.state]||Number(b.change==='新增')-Number(a.change==='新增')||String(a.name).localeCompare(String(b.name),'zh-CN'));
        const n=status=>rows.filter(r=>r.state===status).length;
        note.textContent='共 '+fmt(rows.length)+' 个 · 启用 '+fmt(rows.length-n('off'))+' · 异常 '+n('alert')+' · 待采集或进行中 '+n('wait');
        for(const o of options.options){
          if(o.value==='added')o.textContent='本次新增（'+rows.filter(r=>r.change==='新增').length+'）';
        }
        options.disabled=input.disabled=false;
        queryResults();
      } catch (_) {
        if (request!==controller)return;
        note.textContent='暂时无法读取信源。请检查本站连接或登录状态，再点「重读」。';
      } finally {
        clearTimeout(timer);
        if (request===controller)request=null;
      }
    };
    input.addEventListener('input',queryResults);
    options.addEventListener('change',queryResults);
    $('#jw-reload').addEventListener('click',refresh);
    popup.addEventListener('close',()=>{ if(request)request.abort();request=null; });
    wireDialog(popup,trigger,()=>{input.value='';options.value='';refresh();});
  }
  function setupTables() {
    for (const table of all('table.jw-status-table')) {
      const columns = all('thead th',table).map(th=>th.textContent.trim());
      const query = table.classList.contains('jw-sources-table') ? $('#jw-table-q') : null;
      const apply = () => {
        const needle = (query?.value||'').trim().toLocaleLowerCase();
        let matches=0, total=0;
        for (const row of table.tBodies[0].rows) {
          const cells=[...row.cells];
          if(cells.length<2)continue;
          ++total;
          cells.forEach((cell,i)=>{
            cell.dataset.label=columns[i] || '';
            cell.classList.toggle('jw-no-value', !cell.textContent.trim() && !cell.querySelector('svg,button,i'));
          });
          const keep=!needle || row.textContent.toLocaleLowerCase().includes(needle);
          row.hidden=!keep;
          if(keep)++matches;
        }
        if(query)$('#jw-matched').textContent=total ? (needle?'匹配 '+matches+' / '+total:'共 '+total+' 个信源'):'';
      };
      if (query)query.addEventListener('input', apply);
      if(table.tBodies[0]) {
        new MutationObserver(apply).observe(table.tBodies[0],{childList:true,subtree:true});
        apply();
      }
    }
  }
  function ready() {
    setupTables();
    wireNavigation();
    wireFilters();
    sourceDialog();
  }
  if (document.readyState==='loading')document.addEventListener('DOMContentLoaded',ready,{once:true});
  else ready();
})();

/* Dimension Pulse · shared frontend helpers */
(function () {
  'use strict';
  const CATS = {
    anime: { label: '动画', color: '#ff6b9d' },
    manga: { label: '漫画·轻小说', color: '#a78bfa' },
    game: { label: '游戏', color: '#22d3ee' },
    screen: { label: '影视', color: '#fbbf24' },
    industry: { label: '产业·活动', color: '#34d399' },
    other: { label: '综合', color: '#94a3b8' }
  };
  const ZONES = { jp: '日系', en: '欧美', cn: '中文', kr: '韩系' };
  const LANGS = { zh: '中文', 'zh-Hant': '繁体中文', ja: '日语', en: '英语', ko: '韩语' };
  const TAGS = {
    pv: '预告·影像', date: '定档·上映', official: '官方公告', cast: '卡司·声优',
    production: '制作·主创', review: '评测·口碑', sales: '销量·票房', interview: '访谈',
    event: '活动·联动', delay: '延期·变动', sequel: '新作·续作', adapt: '改编·动画化',
    platform: '平台·硬件', esports: '电竞', business: '商业·资本', award: '奖项'
  };
  const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日'];

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.from((root || document).querySelectorAll(sel)); }

  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function safeHref(u) {
    const s = String(u || '').trim();
    return /^https?:\/\//i.test(s) ? s : '#';
  }
  const IMG_PROXY_HOSTS = ['lain.bgm.tv', 'anilist.co', 'steamstatic.com', 'akamaihd.net', 'steampowered.com'];
  function safeImg(u) {
    let s = String(u || '').trim();
    if (!s) return '';
    if (s.startsWith('//')) s = 'https:' + s;
    if (!/^https?:\/\//i.test(s)) return '';
    try {
      const host = new URL(s).hostname.toLowerCase();
      if (IMG_PROXY_HOSTS.some(function (h) { return host === h || host.endsWith('.' + h); })) {
        return '/api/img?u=' + encodeURIComponent(s);
      }
    } catch (e) { return ''; }
    return s;
  }

  async function fetchJSON(url, opts) {
    const res = await fetch(url, Object.assign({ headers: { 'Accept': 'application/json' } }, opts || {}));
    const ct = res.headers.get('content-type') || '';
    let data = null;
    if (ct.includes('json')) {
      try { data = await res.json(); } catch (e) { data = null; }
    }
    if (!res.ok) {
      const msg = data && (data.error || data.message) ? (data.error || data.message) : ('HTTP ' + res.status);
      const err = new Error(msg);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  // ---- China Standard Time (UTC+8) fixed helpers -------------------------
  function cstDate(iso) {
    const d = new Date(iso);
    if (isNaN(d.getTime())) return null;
    return new Date(d.getTime() + 8 * 3600 * 1000);
  }
  function pad2(n) { return n < 10 ? '0' + n : '' + n; }
  function fmtClock() {
    const d = cstDate(new Date().toISOString());
    return pad2(d.getUTCHours()) + ':' + pad2(d.getUTCMinutes()) + ':' + pad2(d.getUTCSeconds());
  }
  function fmtHM(iso) {
    const d = cstDate(iso); if (!d) return '';
    return pad2(d.getUTCHours()) + ':' + pad2(d.getUTCMinutes());
  }
  function fmtDateTime(iso) {
    const d = cstDate(iso); if (!d) return '';
    return pad2(d.getUTCMonth() + 1) + '-' + pad2(d.getUTCDate()) + ' ' + pad2(d.getUTCHours()) + ':' + pad2(d.getUTCMinutes());
  }
  function cstDayKey(iso) {
    const d = cstDate(iso); if (!d) return '';
    return d.getUTCFullYear() + '-' + pad2(d.getUTCMonth() + 1) + '-' + pad2(d.getUTCDate());
  }
  function dayLabel(iso) {
    const d = cstDate(iso); if (!d) return '';
    const now = new Date();
    const todayKey = cstDayKey(now.toISOString());
    const key = cstDayKey(iso);
    const wd = WEEKDAYS[(d.getUTCDay() + 6) % 7];
    if (key === todayKey) return '今天 · ' + (d.getUTCMonth() + 1) + '月' + d.getUTCDate() + '日 周' + wd;
    const y = new Date(now.getTime() - 86400000).toISOString();
    if (key === cstDayKey(y)) return '昨天 · ' + (d.getUTCMonth() + 1) + '月' + d.getUTCDate() + '日 周' + wd;
    return (d.getUTCMonth() + 1) + '月' + d.getUTCDate() + '日 周' + wd + ' · ' + d.getUTCFullYear();
  }
  function ago(iso) {
    const d = new Date(iso); if (isNaN(d.getTime())) return '';
    const sec = Math.max(0, (Date.now() - d.getTime()) / 1000);
    if (sec < 60) return '刚刚';
    if (sec < 3600) return Math.floor(sec / 60) + ' 分钟前';
    if (sec < 86400) return Math.floor(sec / 3600) + ' 小时前';
    if (sec < 86400 * 30) return Math.floor(sec / 86400) + ' 天前';
    return fmtDateTime(iso);
  }
  function fmtNum(n) {
    const v = Number(n || 0);
    if (v >= 10000) return (v / 10000).toFixed(1).replace(/\.0$/, '') + ' 万';
    return String(v);
  }
  function price(v) {
    if (v == null) return '';
    const n = Number(v);
    if (!isFinite(n)) return '';
    return n === 0 ? '免费' : '¥' + (n / 100).toFixed(2).replace(/\.00$/, '');
  }

  function catMeta(id) { return CATS[id] || CATS.other; }
  function tagLabel(id) { return TAGS[id] || id; }
  function zoneLabel(id) { return ZONES[id] || id; }
  function langLabel(id) { return LANGS[id] || id; }

  let toastTimer = null;
  function toast(msg, kind) {
    let el = $('#dp-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'dp-toast';
      el.className = 'toast';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.className = 'toast show' + (kind ? ' ' + kind : '');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove('show'); }, 3200);
  }

  // hide broken images (capture phase; CSP-safe replacement for inline onerror)
  document.addEventListener('error', function (ev) {
    const t = ev.target;
    if (t && t.tagName === 'IMG') {
      t.classList.add('img-fail');
      const wrap = t.closest('.thumb, .cover, .radar-cover, .mini-cover, .steam-img');
      if (wrap && wrap.classList.contains('thumb')) {
        wrap.remove();           // article thumbnail: just drop the empty box
      } else {
        t.style.display = 'none';
        if (wrap) wrap.classList.add('no-img');
      }
    }
  }, true);

  function startClock() {
    const el = $('#clock');
    if (!el) return;
    const tick = function () { el.textContent = fmtClock(); };
    tick();
    setInterval(tick, 1000);
  }

  function markNav() {
    const path = (location.pathname || '/').replace(/\/+$/, '') || '/';
    $$('.topnav a').forEach(function (a) {
      const href = a.getAttribute('href') || '';
      const target = href === '/' ? '/' : '/' + href.replace(/^\//, '');
      if (path === target.replace(/\.html$/, '') || path === target || (path === '/' && target === '/')) {
        a.classList.add('active');
      }
    });
  }

  // Sparkline path builder from pulse hourly buckets
  function sparklineSVG(hourly, opts) {
    const w = (opts && opts.width) || 280, h = (opts && opts.height) || 64, pad = 4;
    const vals = (hourly || []).map(function (b) { return b.total || 0; });
    if (!vals.length) return '';
    const max = Math.max.apply(null, vals.concat([1]));
    const step = (w - pad * 2) / Math.max(1, vals.length - 1);
    const pts = vals.map(function (v, i) {
      const x = pad + i * step;
      const y = h - pad - (v / max) * (h - pad * 2);
      return [x, y];
    });
    // smooth curve via Catmull-Rom → cubic bezier
    let d = 'M' + pts[0][0].toFixed(1) + ',' + pts[0][1].toFixed(1);
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
      const c1x = p1[0] + (p2[0] - p0[0]) / 6, c1y = p1[1] + (p2[1] - p0[1]) / 6;
      const c2x = p2[0] - (p3[0] - p1[0]) / 6, c2y = p2[1] - (p3[1] - p1[1]) / 6;
      d += ' C' + c1x.toFixed(1) + ',' + c1y.toFixed(1) + ' ' + c2x.toFixed(1) + ',' + c2y.toFixed(1) + ' ' + p2[0].toFixed(1) + ',' + p2[1].toFixed(1);
    }
    const area = d + ' L' + pts[pts.length - 1][0].toFixed(1) + ',' + (h - pad) + ' L' + pts[0][0].toFixed(1) + ',' + (h - pad) + ' Z';
    const gid = 'sg' + Math.random().toString(36).slice(2, 8);
    const dots = pts.map(function (p, i) {
      if (vals[i] === max && max > 0) return '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="2.6" fill="#22d3ee" stroke="#06080f" stroke-width="1.4"/>';
      return '';
    }).join('');
    return '<svg class="spark" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none" aria-hidden="true">' +
      '<defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0%" stop-color="#22d3ee" stop-opacity=".34"/><stop offset="100%" stop-color="#22d3ee" stop-opacity="0"/>' +
      '</linearGradient></defs>' +
      '<path d="' + area + '" fill="url(#' + gid + ')"/>' +
      '<path d="' + d + '" fill="none" stroke="#22d3ee" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>' +
      dots + '</svg>';
  }

  // On non-index pages the top search box redirects to the pulse stream page.
  document.addEventListener('DOMContentLoaded', function () {
    const path = (location.pathname || '/').replace(/\/+$/, '') || '/';
    const isIndex = path === '/' || path === '/index.html';
    if (isIndex) return;
    const form = document.getElementById('searchForm');
    if (!form) return;
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      const input = document.getElementById('q');
      const v = input ? input.value.trim() : '';
      location.href = v ? ('/?q=' + encodeURIComponent(v)) : '/';
    });
  });

  window.DP = {
    CATS: CATS, ZONES: ZONES, LANGS: LANGS, TAGS: TAGS, WEEKDAYS: WEEKDAYS,
    $: $, $$: $$, esc: esc, safeHref: safeHref, safeImg: safeImg, fetchJSON: fetchJSON,
    fmtClock: fmtClock, fmtHM: fmtHM, fmtDateTime: fmtDateTime, dayLabel: dayLabel,
    cstDayKey: cstDayKey, ago: ago, fmtNum: fmtNum, price: price, catMeta: catMeta,
    tagLabel: tagLabel, zoneLabel: zoneLabel, langLabel: langLabel, toast: toast,
    startClock: startClock, markNav: markNav, sparklineSVG: sparklineSVG
  };
})();
