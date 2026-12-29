'use strict';
const $ = (q, r = document) => r.querySelector(q),
  $$ = (q, r = document) => [...r.querySelectorAll(q)];
const esc = (s) =>
  String(s ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const fmt = (n) => Number(n || 0).toLocaleString('en-US');
const paths = {
  filters:
    '<path d="M3 6h6m4 0h8M3 18h9m4 0h5"/><circle cx="11" cy="6" r="2.25"/><circle cx="14" cy="18" r="2.25"/>',
  search: '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
  cal: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18m-13 4h1m3 0h1m3 0h1m-9 3h1m3 0h1"/>',
  star: '<path d="m12 2.7 3 6 6.7 1-4.85 4.7 1.15 6.7L12 18l-6 3.1 1.15-6.7L2.3 9.7l6.7-1z"/>',
  right: '<path d="m9 6 6 6-6 6"/>',
  left: '<path d="m15 6-6 6 6 6"/>',
  up: '<path d="M5 19 18 6M6 6h12v12"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  link: '<path d="m9 15 6-6m-4-3 2-2a5 5 0 0 1 7 7l-3 3m-4 4-2 2a5 5 0 0 1-7-7l3-3"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
  article: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 12h8m-8 4h6"/>',
  listed: '<path d="M2 21h20M4 21V6l10-3v18m0-13 6 2v11M8 9h2m-2 4h2m-2 4h2m7-4h.2m-.2 4h.2"/>',
  sec: '<path d="M3 20V4m0 16h18M6 15l5-6 4 3 6-8m-6 0h6v6"/>',
  pe: '<path d="M10 3a9 9 0 1 0 11 11H10zM14 2v8h8a9 9 0 0 0-8-8z"/>',
  state: '<path d="M2 9 12 3l10 6H2zm1 9h18M2 21h20M6 9v9m4-9v9m4-9v9m4-9v9"/>',
  ipo: '<path d="M3 21V11h5v10m3 0V7h4v14m3 0V3h4v18"/>',
  bars: '<path d="M4 20V10m5 10V4m6 16v-6m5 6V7" stroke-width="3"/>',
  db: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
  circle: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  plus: '<path d="M4 12h16M12 4v16"/>',
  grid: '<path d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z"/>',
};
const icon = (n) =>
  '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round">' +
  (paths[n] || paths.article) +
  '</svg>';
$$('[data-icon]').forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
const channels = {
  all: '全部',
  listed: '上市公司',
  sec: '证券私募',
  pe: '股权私募',
  state: '国企动态',
  ipo: 'IPO 与融资',
  deal: '并购交易',
  tender: '证券招标',
  risk: '司法与监管',
};
const pools = {
  listed: '上市公司',
  sec: '证券私募',
  pe: '股权私募',
  state: '国企平台',
  ipo: '拟上市及融资企业',
};
const sections = {
  feed: '动态总览',
  orgs: '机构名录',
  custody: '私募托管',
  tracks: '业务时间线',
  docs: '公告原文',
  history: '历史回看',
  sources: '数据来源',
};
const old = 'https://refrain97.github.io/shaanxi-capital-market-daily/';
const repo = 'https://github.com/refrain97/shaanxi-institutions';
const storage = 'sx-institutions:favs:1';
let info,
  orgs,
  recent,
  marks = [],
  state,
  serial = 0,
  modalSerial = 0,
  lastContent = [],
  viewType = '',
  debounce,
  toastTimer;
let savedFocus = null;
const cache = new Map();
try {
  const v = JSON.parse(localStorage.getItem(storage));
  if (Array.isArray(v)) marks = v.filter((x) => typeof x === 'string');
} catch {}
const external = (url, body, cls = 'link') =>
  /^https?:\/\//i.test(url)
    ? `<a class="${cls}" target="_blank" rel="noopener noreferrer" href="${esc(url)}">${body}</a>`
    : '';
const say = (t) => {
  clearTimeout(toastTimer);
  $('#toast').textContent = t;
  toastTimer = setTimeout(() => ($('#toast').textContent = ''), 2200);
};
const plusDays = (date, offset) =>
  new Date(Date.parse(date + 'T00:00Z') + 86400000 * offset).toISOString().slice(0, 10);
const weekday = (d) => '星期' + '日一二三四五六'[new Date(d + 'T00:00Z').getUTCDay()];
const cnDate = (d, year = false) =>
  (year ? d.slice(0, 4) + '年' : '') + Number(d.slice(5, 7)) + '月' + Number(d.slice(8, 10)) + '日';
const clock = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date());
const compact = (s) =>
  String(s ?? '')
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[\s·．、.，,()]/g, '');
const has = (str, q) => {
  if (!q) return true;
  const targetText = compact(str);
  return q
    .trim()
    .split(/\s+/)
    .every((piece) => targetText.includes(compact(piece)));
};
const orgText = (o) => [o.name, o.alias, o.full, o.code, o.scope, o.mid].filter(Boolean).join(' ');
const custody = (e) =>
  ['产品备案', '陕西关联备案'].includes(e.kind)
    ? e.custodian || e.body?.match(/公示托管人：([^。]+)/)?.[1] || '公示未列明'
    : '';
const fundsOf = (e) => e.participants || (e.product ? [e.product] : []);
const actors = (e) => [
  ...new Set(
    [e.org, ...fundsOf(e).map((f) => f.manager), ...(e.related || [])].filter((k) => k && orgs[k]),
  ),
];
const searchable = (e) =>
  [
    e.id,
    actors(e)
      .map((k) => orgText(orgs[k]))
      .join(' '),
    e.target,
    ...Object.values(e.funding || {}),
    ...fundsOf(e).flatMap((f) => [f.number, f.name, f.manager, f.role, f.applicationShares]),
    e.kind,
    e.service,
    e.brief,
    e.headline,
    e.title,
    e.body,
    e.productRole,
    e.number,
    e.stage,
    e.source,
    e.method,
    e.ticker,
    e.story,
    e.alsoCovers,
    e.date,
    e.recordDate,
    (e.dates || []).flat().join(' '),
  ]
    .filter(Boolean)
    .join(' ');
const namedStory = (e) => (e.story && !/^[a-f0-9]{16}$/.test(e.story) ? e.story : '');
const matchesEvent = (e, q) => !q || has(searchable(e), q);
const titleOf = (e) => namedStory(e) || orgs[e.org].name + ' · ' + e.kind;
const selectedYear = () =>
  state.view === 'history' &&
  state.level === 'year' &&
  /^\d{4}$/.test(state.month) &&
  Object.keys(info.months).some((m) => m.startsWith(state.month))
    ? state.month
    : info.today.slice(0, 4);
const yearMonths = () =>
  Object.keys(info.months)
    .filter((m) => m.startsWith(selectedYear()))
    .sort();
const volume = (m, k) => info.volumes?.[m]?.[k] || 0;
const totalFor = (k) => yearMonths().reduce((a, m) => a + volume(m, k), 0);
const countFor = (m, k) =>
  k === 'docs' ? info.months[m][1] : k === 'events' ? info.months[m][0] : volume(m, k);
function monthBounds(m) {
  const first = m + '-01',
    last = new Date(Date.UTC(+m.slice(0, 4), +m.slice(5), 0)).toISOString().slice(0, 10);
  return { range: 'custom', from: first, to: last > info.today ? info.today : last };
}
function annualPeriod(year = selectedYear()) {
  return year === '2026' && info.today.startsWith('2026')
    ? { range: 'all' }
    : {
        range: 'custom',
        from: year + '-01-01',
        to: info.today.startsWith(year) ? info.today : year + '-12-31',
      };
}
const annualLink = (ch, kind) => target({ view: 'feed', ch, kind, ...annualPeriod() }, true);
const positionTypes = {
  holding: '持股披露',
  allocation: '定增获配',
  offline: '新股网下获配',
  managed: '资管计划持股',
};
const positionKey = (kind) => Object.keys(positionTypes).find((k) => positionTypes[k] === kind);
const metricLabel = (k) => positionTypes[k.split('_')[1]];
function jumpTo(k, m) {
  const period = m ? monthBounds(m) : annualPeriod();
  if (k === 'localProduct') return goto({ view: 'feed', ch: 'pe', kind: '陕西关联备案', ...period }, true);
  if (metricLabel(k)) {
    const [ch, type] = k.split('_');
    return goto({ view: 'feed', ch, kind: positionTypes[type], ...period }, true);
  }
  if (k === 'docs') return goto({ view: 'docs', ...period }, true);
  const ch = k === 'invest' ? 'pe' : k === 'events' ? 'all' : k;
  const kind = k === 'invest' ? '基金下投' : ['sec', 'pe'].includes(ch) ? '产品备案' : '';
  return goto({ view: 'feed', ch, kind, ...period }, true);
}
function monthlyBox(k) {
  const title =
    metricLabel(k) ||
    (k === 'localProduct'
      ? '陕西关联备案'
      : k === 'listed'
        ? '上市公司动态'
        : k === 'invest'
          ? '下投披露'
          : '产品备案');
  const units = ['sec', 'pe', 'localProduct'].includes(k) ? '只' : '条',
    ms = yearMonths(),
    max = Math.max(1, ...ms.map((m) => volume(m, k)));
  return `<section class="card sidecard monthbox"><div class="panel-title"><h2>${info.today.slice(0, 4)} 年${title}</h2>${sublink('对照表', 'history?level=year')}</div>
 <div class="monthgrid">${ms.map((m) => `<button data-metric="${k}" data-month="${m}" aria-label="${m} ${title} ${volume(m, k)}${units}" class="${m === state.from.slice(0, 7) && state.range === 'custom' ? 'current' : ''}"><span>${+m.slice(5)}月</span><b>${volume(m, k) || '—'}</b><i style="width:${Math.ceil((100 * volume(m, k)) / max)}%"></i></button>`).join('')}</div>
 <div class="quiet">${volumeNote(k)}</div></section>`;
}
function volumeNote(k) {
  if (metricLabel(k)) return '按公告披露日归档。仅计入已单独核读的股东表或发行结果。';
  if (k === 'localProduct') return '名称含陕西地名或有陕西机构出资披露的股权、创投产品，单独计数。';
  if (k === 'invest') return '只列明示投资动作的公开披露。横线表示该月暂无收录。';
  if (k === 'listed') return '按各月收录动态计数，含往期核读稿。完整标题可查公告原文。';
  const a = totalFor(k + 'History');
  return '基金编号去重，按备案日归档。' + (a ? '含历史名单产品 ' + a + ' 只。' : '');
}
function quickLinks() {
  const ch = state.ch,
    year = info.today.slice(0, 4);
  const href = (url, t) => `<a href="${url}" class="chip-link">${t}${icon('right')}</a>`;
  let links = '';
  if (ch === 'deal') {
    links =
      href('#tracks?scope=deal', '按项目查看') +
      href('#tracks?scope=shares', '涉及股份支付') +
      href('#tracks?scope=closed', '终止项目');
  } else if (ch === 'tender') {
    links =
      href('#feed?ch=tender&range=all&phase=招标公告', '招标公告') +
      href('#feed?ch=tender&range=all&phase=中标公示', '中标结果') +
      href('#tracks?scope=bid', '按项目查') +
      href('#feed?ch=tender&range=all', '全部招采');
  } else if (ch === 'risk') {
    links =
      href('#tracks?scope=legal', '司法与重整') +
      href('#tracks?scope=oversight', '监管进展') +
      href(annualLink(ch, '重整与清算招募'), '投资人招募') +
      href(annualLink(ch, '司法处置与冻结'), '处置与冻结') +
      href(annualLink(ch, '行政处罚决定'), '处罚决定') +
      href('#tracks?scope=calendar&month=future', '待办日程');
  }
  return links
    ? `<div class="quick">${['deal', 'tender'].includes(ch) ? '' : '<span>' + year + ' 年</span>'}${links}</div>`
    : '';
}
function yearly() {
  const ms = yearMonths(),
    cols = { sec: '证券备案', pe: '股权备案', invest: '下投披露', listed: '上市动态', docs: '公告原文' };
  const keys = Object.keys(cols);
  const cells = (m) =>
    keys
      .map(
        (k) =>
          `<td><button data-metric="${k}" data-month="${m}" aria-label="${m} ${cols[k]}">${countFor(m, k) ? fmt(countFor(m, k)) : '—'}</button></td>`,
      )
      .join('');
  return `<div class="yearwrap"><h2>${ms[0]?.slice(0, 4) || ''} 年月度统计</h2><p class="muted">点数字查看当月明细。备案按基金编号去重，公告为完整标题索引。</p>
  <table class="year"><thead><tr><th>月份</th>${Object.values(cols)
    .map((v) => '<th>' + esc(v) + '</th>')
    .join('')}</tr></thead>
  <tbody>${ms.map((m) => `<tr><th>${+m.slice(5)} 月</th>${cells(m)}</tr>`).join('')}</tbody>
  <tfoot><tr><th>合计</th>${keys.map((k) => `<td>${fmt(ms.reduce((a, m) => a + countFor(m, k), 0))}</td>`).join('')}</tr></tfoot></table>
  <div class="quick"><span>私募产品</span>${sublink('证券私募托管', 'custody?year=' + selectedYear())}${sublink('持股披露 ' + totalFor('holding'), annualLink('all', '持股披露').slice(1))}${sublink('定增获配 ' + totalFor('allocation'), annualLink('all', '定增获配').slice(1))}${sublink('新股网下获配 ' + totalFor('offline'), annualLink('all', '新股网下获配').slice(1))}${sublink('按产品与公司回看', 'tracks?scope=portfolio')}</div>
  <p class="quiet">证券备案指证券私募管理人产品，股权备案指股权、创投管理人产品，含在陕券商私募子公司产品 ${totalFor('broker')} 只。<a href="${annualLink('pe', '陕西关联备案')}">其他陕西关联备案 ${totalFor('localProduct')} 只</a>单列。历史口径分别含 ${totalFor('secHistory')} 只和 ${totalFor('peHistory')} 只。横线表示未收录该月披露，不能推断当月没有交易。</p>
  <p class="quiet">下投按所列资料的公开发布日期计，覆盖范围见<a href="#sources">数据来源</a>。已投企业再融资与投后走访分开收录。各列口径不同，不可加总。10 月合入较多旧版核读稿，跨月比较披露量宜看公告原文列。</p></div>`;
}
const label = (t, c = 'plain') => `<span class="tag ${esc(c)}">${esc(t)}</span>`;
const sublink = (txt, go) => `<a class="smalllink" href="#${go}">${txt}${icon('right')}</a>`;
function load(file) {
  if (cache.has(file)) return cache.get(file);
  const revision = info?.revisions?.[file] || info?.at;
  const url = 'data/' + file + '.json' + (file === 'index' ? '' : '?v=' + encodeURIComponent(revision));
  const read = async (retry = false) => {
    const r = await fetch(url, { cache: retry || file === 'index' ? 'no-cache' : 'default' });
    if (!r.ok) throw Error('未读到 ' + file);
    const rows = await r.json();
    // Retry incomplete catalogues before any reader can cache them.
    if (file.startsWith('docs-') && info?.version >= 20) {
      const month = file.slice(5);
      if (
        !Array.isArray(rows) ||
        rows.length !== info.months[month][1] ||
        !rows.every(
          (d) =>
            Array.isArray(d) &&
            d.length === 5 &&
            typeof d[2] === 'string' &&
            d[2].startsWith(month + '-') &&
            orgs[d[1]] &&
            typeof d[3] === 'string' &&
            typeof d[0] === 'string' &&
            typeof d[4] === 'string',
        )
      ) {
        throw new Error('公告目录不完整');
      }
    }
    return rows;
  };
  const p = read()
    .catch(async () => {
      await new Promise((resolve) => setTimeout(resolve, 450));
      return read(true);
    })
    .catch((e) => {
      cache.delete(file);
      throw e;
    });
  cache.set(file, p);
  return p;
}
function monthly(kind = 'events', months = Object.keys(info.months)) {
  return Promise.all(months.map((m) => load(kind + '-' + m))).then((lists) => lists.flat());
}
const bidView = (s) =>
  (s.view === 'feed' && s.ch === 'tender') || (s.view === 'tracks' && s.scope === 'bid');
async function bidList() {
  // Older and partially cached releases still have the complete monthly archive.
  if (info.revisions?.bids) {
    try {
      const rows = await load('bids');
      if (
        rows.length === (info.stats.topics.tender || 0) &&
        rows.every((e) => e.service && e.tags.includes('tender'))
      )
        return rows;
    } catch {
      // The monthly files are also checked against this list at publication.
    }
  }
  return (await monthly()).filter((e) => e.tags.includes('tender'));
}
function route() {
  const [view, params = ''] = location.hash.slice(1).split('?');
  const q = new URLSearchParams(params);
  return {
    ...Boards.routeFields(view, q),
    view: [...Object.keys(sections), 'saved', 'alerts'].includes(view) ? view :
      info?.version >= 21 ? (view === 'opportunities' ? view : 'morning') : 'feed',
    ch: Object.hasOwn(channels, q.get('ch')) ? q.get('ch') : 'all',
    range: q.get('range') || (view === 'feed' && q.get('ch') === 'tender' ? 'all' : '7'),
    bidDefault: view === 'feed' && q.get('ch') === 'tender' && !q.has('range'),
    text: q.get('q') || '',
    from: q.get('from') || '',
    to: q.get('to') || '',
    kind: q.get('kind') || '',
    service: q.get('ch') === 'tender' ? q.get('service') || '' : '',
    phase: q.get('ch') === 'tender' ? q.get('phase') || '' : '',
    business: Object.hasOwn(desks, q.get('business')) ? q.get('business') : '',
    level: q.get('level') || '',
    month: q.get('month') || '',
    scope: q.get('scope') || '',
    page: Math.max(1, Number.parseInt(q.get('p')) || 1),
    detail: q.get('item') || '',
    org: q.get('org') || '',
    year: q.get('year') || '',
    manager: q.get('manager') || '',
    broker: q.get('broker') || '',
  };
}
function target(change, reset = false) {
  const v = { ...(reset ? {} : state), page: 1, detail: '', org: '', ...change };
  const defaultRange =
    (v.range === '7' && v.ch !== 'tender') ||
    (v.bidDefault && v.ch === 'tender' && !Object.hasOwn(change, 'range'));
  const params = new URLSearchParams();
  for (const [a, b] of Object.entries({
    ch: v.ch === 'all' ? '' : v.ch,
    panel: v.view === 'feed' ? v.panel : '',
    lane: v.panel === 'cases' ? v.lane : '',
    company: ['cases','agents'].includes(v.panel) ? v.company : '',
    node: v.panel === 'cases' ? v.node : '',
    find: v.panel && v.panel !== 'daily' ? v.find : '',
    range: defaultRange ? '' : v.range,
    q: v.text,
    from: v.from,
    to: v.to,
    kind: v.kind,
    service: v.view === 'feed' && v.ch === 'tender' ? v.service : '',
    phase: v.view === 'feed' && v.ch === 'tender' ? v.phase : '',
    business: ['feed','alerts'].includes(v.view) ? v.business : '',
    level: v.level,
    scope: v.scope,
    month: v.month,
    p: v.page > 1 ? v.page : '',
    item: v.detail,
    org: v.org,
    year: v.year,
    manager: v.manager,
    broker: v.broker,
  }))
    if (b) params.set(a, b);
  return '#' + (v.view || 'feed') + (params.size ? '?' + params : '');
}
function goto(change, reset = false, replace = false, scroll = true) {
  clearTimeout(debounce);
  const url = target(change, reset);
  if (replace) {
    history.replaceState(null, '', url);
    render(scroll);
  } else if (url !== location.hash) {
    history.pushState(null, '', url);
    render(scroll);
  } else if (scroll) window.scrollTo(0, 0);
}
function busy() {
  return '<div class="waiting" role="status">正在读取公开资料…</div>';
}
function fail() {
  return '<div class="card empty"><h3>本次没有读到完整数据</h3><p>请检查网络，已保存的关注不受影响。</p><button class="btn" data-action="retry">重新加载</button></div>';
}
function empty(title, note, reset = 'reset') {
  return `<div class="empty">${icon('search')}<h3>${esc(title)}</h3><p>${esc(note)}</p>${reset ? '<button type="button" class="btn" data-action="' + reset + '">' + (reset === 'all' ? '查看全部日期' : reset === 'feed' ? '查看最新动态' : '清除筛选') + '</button>' : ''}</div>`;
}
function selection(key, options, title, value = '') {
  const opts = Array.isArray(options)
    ? options.map((o) => (Array.isArray(o) ? o : [o, o]))
    : Object.entries(options);
  return `<label class="select"><select data-filter="${key}" aria-label="${esc(title)}"><option value="">${esc(title)}</option>${opts
    .filter((x) => x[0])
    .map(([v, t]) => `<option value="${esc(v)}"${value === v ? ' selected' : ''}>${esc(t)}</option>`)
    .join('')}</select>${icon('down')}</label>`;
}
const heading = (title, note, action = '') =>
  `<div class="page-heading"><div><h1>${esc(title)}</h1><p>${esc(note)}${action}</p></div></div>`;
const tablist = (map, active, attr = 'ch') =>
  `<div class="tabs" role="group" aria-label="栏目">${Object.entries(map)
    .map(([k, v]) => `<button data-${attr}="${k}" aria-pressed="${active === k}">${v}</button>`)
    .join('')}</div>`;
const star = (key, text = false) =>
  `<button class="${text ? 'btn' : 'ico'} star ${marks.includes(key) ? 'saved' : ''}" data-star="${esc(key)}" aria-label="${marks.includes(key) ? '取消关注' : '添加关注'}" aria-pressed="${marks.includes(key)}" title="${marks.includes(key) ? '取消关注' : '添加关注'}">${icon('star')}${text ? (marks.includes(key) ? '已关注' : '关注机构') : ''}</button>`;
const exportButton = () =>
  '<button class="export" data-action="csv" aria-label="导出筛选结果 CSV" title="导出筛选结果 CSV">' +
  icon('download') +
  '</button>';
const resultCount = (n) => `<span class="total">共 ${fmt(n)} 条</span>${exportButton()}`;
const plate = (main, side = '') =>
  `<div class="columns"><section class="card">${main}</section><aside class="sidebar">${side || sidebar()}</aside></div>`;
// The cover and the reader share the exact filtered rows. No extra requests
// are needed to open the front page or to switch its highlighted item.
// Desks group the original labels. A focus flag indicates a business type,
// not news severity or an estimate of the likelihood of a transaction.
const desks = {
  ...Boards.lanes,
  capital: '资本运作',
  finance: '资金与财务',
  governance: '治理关系',
  risk: '风险沟通',
  earnings: '业绩与分红',
  operation: '经营与产业',
  custody: '备案托管',
  holdings: '持股披露',
  placing: '认购获配',
  people: '人员变化',
  ownership: '主体变更',
  private: '基金投资',
  tender: '证券招标',
  focus: '业务重点',
};
function deskOf(e) {
  const k = e.kind,
    o = orgs[e.org],
    t = k + ' ' + e.title;
  if (e.service || e.tags.includes('tender')) return 'tender';
  if (e.biz && Object.hasOwn(Boards.lanes, e.biz)) return e.biz;
  if (/产品备案|陕西关联备案|托管人|基金备案/.test(k)) return 'custody';
  if (/持股披露|资管计划持股|股东名册核对/.test(k)) return 'holdings';
  if (/定增获配|新股网下获配|认购方案/.test(k)) return 'placing';
  if (['sec', 'pe'].includes(o.kind) && /变更申请|变更办理状态|人员|申请公示|主体变更|管理人登记/.test(k))
    return /主体|实控人|出资人|股东|法律意见书/.test(t) ? 'ownership' : 'people';
  if (
    /股权激励|员工持股|股权激励计划|股票期权|限制性股票|授予归属|行权条件|行权融资/.test(t) &&
    !/转债|分红方案|权益分派/.test(k)
  )
    return 'employees';
  if (
    /质押|解押|一致行动|冻结|司法处置|司法拍卖|减持|增持|持股变动|持股变化|权益变动|大宗交易|股份转让|协议转让|询价转让|控制权|实控人|股东变化|股东变动|限售|解禁|股东增减持/.test(
      k,
    )
  )
    return 'shareholders';
  if (
    e.tags.includes('risk') ||
    /诉讼|仲裁|行政处罚|立案|逾期|监管|破产|重整|警示函|问询|风险警示|异常波动|债务违约/.test(k)
  )
    return 'risk';
  if (
    /基金下投|被投企业|投后|基金实缴|基金投资|投资基金|基金设立|基金认购|基金增资|创投基金|基金出资|基金进展/.test(
      k,
    ) &&
    o.kind !== 'listed'
  )
    return 'private';
  if (
    /现金管理|理财|资产证券化|套期|外汇|委托投资|衍生品|结构性存款|融资租赁|借款|保理|担保|贷款|授信|关联资金|应收核销|关联借贷|债务融资|债券融资|债务工具/.test(
      k,
    ) &&
    !/可转债|可转换公司债券/.test(t)
  )
    return 'finance';
  if (
    /资产减值|业绩|利润分配|权益分派|分红|派息|定期报告|财务报告|年报|半年度报告|季度报告|盈利预|说明会/.test(
      k,
    )
  )
    return 'earnings';
  if (/回购注销/.test(t)) return 'buyback';
  if (/对外投资|项目投资|基金投资|投资基金|基金实缴|上市公司持有基金|基金份额披露/.test(k))
    return 'operation';
  if (
    /人事|人员|换届|聘任|董监高|离职|章程|治理|辞职|高管|监事|董事|证券事务|董秘|内控|审计机构|组织机构|组织架构|管理制度|股东会召开|投资者关系/.test(
      k,
    )
  )
    return 'governance';
  if (
    e.tags.includes('deal') ||
    /募集资金|募投|并购|股权收购|重组|产权交易|收购|换股|股份回购|回购|再融资|定增|股权融资|配股|IPO|全流通|上市进展|发行|转债|可换股|分拆|境外上市/.test(
      k,
    )
  )
    return 'capital';

  if (/债券|金融|关联交易|资金拆|募集|融资|债权|应收账款|债务|存款/.test(k)) return 'finance';
  if (/增资|股权/.test(k)) return 'capital';
  return 'operation';
}
function focused(e) {
  if (e.biz) return e.biz !== 'orders';
  if (info.version >= 19 && orgs[e.org].kind === 'listed' && !e.service) return false;
  const key = deskOf(e);
  if (['capital', 'shareholders', 'employees'].includes(key))
    return (
      key !== 'capital' ||
      /定增|再融资|股权融资|可转债|可转换公司债券|并购|重组|分拆|回购|收购|股权转让|资产出售|向特定对象发行|发行股份购买|增发/.test(
        e.kind + ' ' + e.title,
      )
    );
  if (key === 'governance')
    return /董监高|人事|董秘|董事|监事|高级管理人员|证券事务代表|财务负责人|总经理|证代/.test(
      e.kind + ' ' + e.title,
    );
  if (key === 'finance') return /理财|现金管理/.test(e.kind + ' ' + e.title);
  if (key === 'operation') return /对外投资|基金投资|投资基金/.test(e.kind);
  if (key === 'custody') return true;
  if (key === 'private') return /基金下投|基金实缴/.test(e.kind);
  if (key === 'people' || key === 'ownership')
    return /人员变更|人员公示变化|人员变化/.test(e.kind) && !/实际.*未确认|仍待/.test(e.stage || '');
  if (key === 'placing') return e.kind === '定增获配';
  return false;
}
function fitsDesk(e, k) {
  return k === 'focus' ? focused(e) : !k || deskOf(e) === k;
}

const readKey = 'sx-institutions:digest';
let skim = false;
try {
  skim = localStorage.getItem(readKey) === 'titles';
} catch {}
const keepValue =
  /((?:(?:不超过|不低于|约|上限|不超|至少|至多|拟发行|最多|预计|拟出资|累计)[ ]*)?[+-]?\d[\d,]*(?:\.\d+)?(?:[ ]*至[ ]*\d[\d,]*(?:\.\d+)?)?[ ]*(?:亿|万)?(?:美元|港元|欧元|日元|人民币|元(?:\/股)?|股(?!东|权|份公司)|%|％|‰|份(?!公)|只|家(?!庭|族)|亿元|万元)|尚未到账|待股东会审议|退回补正|已终止|已过截止日|未披露(?:是否)?到账|未确认到账)/g;
function important(text, highlight = '') {
  let used = 0;
  const parts = highlight && text.includes(highlight) ? text.split(highlight) : [text];
  const amount = (s) =>
    String(s)
      .split(keepValue)
      .map((x, i, parts) => {
        if (!(i % 2) || used++ >= 3) return esc(x);
        const value = '<strong>' + esc(x) + '</strong>';
        const mark = parts[i + 1]?.match(/^[，。、）！]/)?.[0];
        if (!mark) return value;
        parts[i + 1] = parts[i + 1].slice(1);
        return '<span class="with-mark">' + value + mark + '</span>';
      })
      .join('');
  return parts.map(amount).join('<strong>' + esc(highlight) + '</strong>');
}
function orgLabel(o) {
  if (o.kind === 'listed') return o.name;
  if (o.alias && o.alias.length <= 12 && o.kind === 'state') return o.alias;
  const short = o.name
    .replace(/(?:（有限合伙）|有限责任公司|股份有限公司|有限公司)$/, '')
    .replace(
      /(?:私募证券投资基金管理|私募证券基金管理|私募股权投资基金管理|私募投资基金管理|私募基金管理|证券投资基金管理|投资基金管理|基金管理)$/,
      '',
    );
  const manager = o.kind === 'sec' ? short.replace(/投资管理$/, '') : short;
  return manager.length > 3 ? manager : o.name.replace(/(?:有限责任公司|股份有限公司|有限公司)$/, '');
}
function headline(e) {
  if (e.headline) return e.headline;
  if (e.kind==='变更申请' && e.title.length>34) {
    const pieces=e.title.split(' · ');
    return '管理人信息变更申请'+(pieces[1]?' · '+pieces[1]:'');
  }
  const raw = e.title.replace(/,([^\d\s])/g, '，$1');
  const issuer = orgs[e.org];
  if (issuer.kind === 'sec' && raw.includes('私募证券投资基金')) {
    if (e.kind === '产品备案' && e.number && filingStats(e))
      return raw.replace(/私募证券投资基金$/, '') + ' · ' + e.number;
    if (['定增获配', '新股网下获配', '持股披露'].includes(e.kind))
      return raw
        .replace(/网下发行，|披露定增结果，|披露股东名册，列有/, ' · ')
        .replace(/私募证券投资基金(?=获配|$)/, '');
  }
  if (issuer.kind !== 'listed') return raw || e.title;
  const name = [issuer.full, issuer.name].find((n) => n && raw.startsWith(n));
  let text = name && raw.length - name.length >= 6 ? raw.slice(name.length).replace(/^[：:·\s]+/, '') : raw;
  if (/^关于.+的公告$/.test(text)) text = text.slice(2, -3);
  return text || e.title;
}
const coverTitle = {
  all: '资本市场速览',
  listed: '上市公司日报',
  sec: '证券私募',
  pe: '股权私募',
  state: '国企动态',
  ipo: 'IPO 与融资',
  deal: '并购交易',
  tender: '证券业务招标',
  risk: '司法与监管',
};
function hero() {
  const d = info.today;
  const caption = '<span class="province">陕西</span>';
  const headline = Workbench.title(state);
  return `<section class="hero dispatch"><div class="hero-inner">
    <div class="cover-name"><div class="date-stamp">${cnDate(d, true)}　${weekday(d)}<span class="update">${esc(info.at.slice(11, 16))} 更新</span></div>
    <h1>${caption}${esc(headline || (state.panel === 'cases' ? '上市公司业务进度' : state.panel === 'agents' ? '上市公司合作券商' : coverTitle[state.ch]))}</h1></div>
    <div class="lead-story" aria-label="本期看点" id="lead"></div>
    </div></section>`;
}
let highlights = [],
  spotlight = 0;
function featureRows(rows) {
  // Keep the latest disclosure per story. Prefer different issuers and directions in the current selection.
  const pool = [],
    stories = new Set();
  for (const e of rows) {
    if (e.story && stories.has(e.story)) continue;
    if (e.story) stories.add(e.story);
    pool.push(e);
    if (pool.length === 60) break;
  }
  const selected = [],
    firms = new Set(),
    directions = new Set();
  const business = (e) => focused(e) && !orgs[e.org].stale && !/目录|公告标题/.test(e.level);
  const otherFirm = (e) => e.service || !firms.has(e.org);
  const distinct = (e) => otherFirm(e) && !directions.has(deskOf(e));
  const channelsSeen = new Set();
  const differentChannel = (e) => state.ch === 'all' && !channelsSeen.has(orgs[e.org].kind) && distinct(e);
  while (pool.length && selected.length < 3) {
    const e =
      pool.find((x) => business(x) && differentChannel(x)) ||
      pool.find((x) => business(x) && distinct(x)) ||
      pool.find((x) => business(x) && otherFirm(x)) ||
      pool.find(distinct) ||
      pool.find(otherFirm) ||
      pool[0];
    selected.push(e);
    directions.add(deskOf(e));
    channelsSeen.add(orgs[e.org].kind);
    firms.add(e.org);
    pool.splice(pool.indexOf(e), 1);
  }
  return selected;
}
function showFeature(change = 0, auto = false) {
  const box = $('#lead');
  if (!box) return;
  if (!highlights.length) {
    box.innerHTML = `<a href="#history?level=year" class="cover-empty">按月份查历史披露 ${icon('right')}</a>`;
    return;
  }
  spotlight = (spotlight + change + highlights.length) % highlights.length;
  const e = highlights[spotlight],
    o = orgs[e.org];
  if (e.summaryLead) return Reader.headline(box, e.summaryLead, e.title, e.id, change, auto, e.href);
  const company =
    e.service || /^(?:tender|rights)$/.test(e.org) || headline(e).includes(orgLabel(o))
      ? ''
      : orgLabel(o) + '　';
  const stats = filingStats(e);
  const title =
    stats && custody(e)
      ? orgLabel(o) +
        '年内备案 ' +
        stats[1] +
        ' 只，' +
        stats[2] +
        ' 只由' +
        shortBroker(custody(e)) +
        '托管'
      : e.kind === '产品备案' && custody(e) && !/未列明|待核/.test(custody(e))
        ? orgLabel(o) + '新备案产品，由' + shortBroker(custody(e)) + '托管'
        : e.kind === '基金下投' && e.headline ? e.headline
          : o.kind === 'sec' && e.kind === '新股网下获配' && e.target && e.shares
          ? orgLabel(o) + '旗下产品获配' + e.target + ' ' + fmt(e.shares) + ' 股'
          : company + headline(e) + (e.service ? ' · ' + bidStatus(e) : '');
  Reader.headline(box, cnDate(e.date, e.date.slice(0,4) !== info.today.slice(0,4)) + ' · ' + (e.service || e.kind),
    title,e.id,change,auto);
}
function distributionBox(counts, focusCount) {
  const groups = Object.keys(desks)
    .filter((k) => k !== 'focus' && (counts[k] || state.business === k))
    .sort((a, b) => (counts[b] || 0) - (counts[a] || 0));
  if (groups.length < 2 && !state.business && !focusCount) return '';
  const focusButton =
    focusCount || state.business === 'focus'
      ? `<button class="focus-only tone-focus" data-desk="focus" title="筛选股东变动、激励、回购、并购、股权投融资、金融投资、理财、套保和私募重点" aria-pressed="${state.business === 'focus'}">只看重点 ${focusCount}</button>`
      : '';
  return `<section class="card sidecard directions">
  <div class="panel-title"><h2>按业务看</h2>${focusButton}<button class="smalllink" data-desk="" aria-pressed="${!state.business}">全部 ${fmt(Object.values(counts).reduce((a, b) => a + b, 0))}</button></div>
   <div class="desk-items">${groups.map((k) => `<button class="tone-${k}" data-desk="${k}" aria-pressed="${state.business === k}"><i></i>${desks[k]}<b>${counts[k] || 0}</b></button>`).join('')}</div></section>`;
}

function poolBox() {
  return `<section class="card sidecard"><div class="panel-title"><h2>机构观察池</h2>${sublink('全部名录', 'orgs')}</div>${Object.entries(
    pools,
  )
    .map(
      ([k, n]) =>
        `<button class="pool" data-pool="${k}"><span class="tile ${k}">${icon(k)}</span>${n}<b>${fmt(info.stats.orgs[k])}</b><em>家</em>${icon('right')}</button>`,
    )
    .join('')}</section>`;
}
function graph() {
  const days = Array.from({ length: 7 }, (_, i) => plusDays(info.today, i - 6));
  const values = days.map((d) => recent.filter((x) => x.date === d).length),
    mx = Math.max(1, ...values);
  return `<section class="card sidecard"><div class="panel-title"><h2>近 7 日动态</h2><span class="muted">共 ${recent.length} 条</span></div><div class="histogram">${days.map((d, i) => `<button data-day="${d}" class="bar ${state.from === d && state.to === d ? 'active' : ''}" title="${cnDate(d)} · ${values[i]} 条"><b>${values[i]}</b><i style="height:${Math.round((68 * values[i]) / mx)}px"></i><span>${d.slice(5).replace('-', '/')}</span></button>`).join('')}</div></section>`;
}
function coverageBox() {
  const failed = info.reports.filter((x) => x.done < x.total);
  return `<section class="card sidecard cover"><div class="panel-title"><h2>采集状态</h2>${sublink('查看详情', 'sources')}</div><p class="label"><i class="dot ${failed.length ? 'amber' : ''}"></i>${failed.length ? failed.length + ' 项来源需补查' : '本轮各项来源均已返回'}</p><p class="quiet" style="margin-top:8px">最近发布 · ${info.at.slice(0, 16).replace('T', ' ')} 北京时间</p></section>`;
}
function sidebar() {
  return poolBox() + graph() + coverageBox();
}
function ranges() {
  const custom = state.range === 'custom';
  return `<div class="period" role="group" aria-label="日期">${[
    ['7', '近7日'],
    ['30', '近30日'],
    ['all', '全部日期'],
    [
      'custom',
      icon('cal') +
        (custom
          ? `<span>${esc(state.from.slice(5))}</span>` +
            (state.to === state.from ? '' : `<span> 至 ${esc(state.to.slice(5))}</span>`)
          : ''),
    ],
  ]
    .map(
      ([k, t]) =>
        `<button data-range="${k}" aria-label="${k === 'custom' ? '自选日期' : t}" aria-pressed="${state.range === k}">${t}</button>`,
    )
    .join('')}</div>`;
}
function bounds() {
  if (
    state.range === 'custom' &&
    /^\d{4}-\d\d-\d\d$/.test(state.from + '') &&
    /^\d{4}-\d\d-\d\d$/.test(state.to)
  )
    return [state.from, state.to];
  return [
    state.range === 'all' ? '2026-01-01' : plusDays(info.today, state.range === '30' ? -29 : -6),
    info.today,
  ];
}
function chunks(a, size, draw) {
  const pages = Math.ceil(a.length / size),
    page = Math.min(state.page, Math.max(1, pages));
  const list = a.slice((page - 1) * size, page * size);
  return (
    draw(list) +
    (pages > 1
      ? `<div class="pager"><button class="btn" data-page="${page - 1}" ${page === 1 ? 'disabled' : ''}>${icon('left')}上一页</button><span>${page} / ${pages}</span><button class="btn" data-page="${page + 1}" ${page === pages ? 'disabled' : ''}>下一页${icon('right')}</button></div>`
      : '')
  );
}
function synopsis(e) {
  return e.brief || e.body || e.stage || '';
}
function filingStats(e) {
  if (e.kind !== '产品备案' || !e.number || !custody(e) || /待核|未列明/.test(custody(e))) return null;
  return e.brief?.match(/年内备案 (\d+) 只，其中 (\d+) 只/);
}
const shortNotes = {
  c1225746647: '拟发行股份并支付现金，配套募资对象不超 35 名。仍需审议及审批。',
  c1225746509: '西旅实投受让两笔 100% 股权，作价 2,842.10 万元和 2,805.79 万元。',
  c1225747905: '拟收购太华索道 19% 和瑶光阁 49% 股权，尚待国资审计、评估和内部审批。',
  c1225745894: '转增约 3.46 亿股已登记，总股本增至约 5.82 亿股。',
  c1225747899: '资助涉及莱特夸石与西安夸石，含展期额度，可在一年内循环使用。',
  c1225747907: '预计销售及提供劳务 1,983.93 万元，实际金额以合同为准。',
};
const phoneNotes = {
  c1225746647: '拟发股并付现金，配套募资对象不超 35 名。',
  c1225746509: '两笔作价 2,842.10 万元和 2,805.79 万元。',
  c1225747905: '拟收购太华索道 19%、瑶光阁演艺 49%。',
  c1225745894: '已转增约 3.46 亿股，总股本约 5.82 亿股。',
  c1225747899: '含展期额度，可在一年内循环使用。',
  c1225747907: '销售及提供劳务预计 1,983.93 万元。',
};
function rowSynopsis(e) {
  if (shortNotes[e.id]) return `<span class="normal-brief">${important(shortNotes[e.id])}</span><span class="phone-brief">${important(phoneNotes[e.id])}</span><span class="expanded-brief">${important(synopsis(e))}</span>`;
  if (e.kind === '新股网下获配' && e.ipo?.row && e.shares && e.allocation)
    return important(synopsis(e).replace(/。初配表第 \d+ 行可核对。$/, '。'));
  const stats = filingStats(e);
  const full = custody(e);
  if (!stats || orgs[e.org].kind !== 'sec' || e.headline) return important(synopsis(e), full);
  const born = e.brief.match(/。([^。]+)成立，/);
  const broker = shortBroker(full);
  const start = born ? born[1] + '成立，' : '';
  // The date band is the filing day. The drawer and downloads keep both full dates and names.
  return important(
    `${start}由${broker}托管。截至当日，年内备案 ${stats[1]} 只，其中 ${stats[2]} 只由该机构托管。`,
    broker,
  );
}
function evidencePage(e) {
  const [url, , label] = e.links[0];
  if (!/\.pdf(?:$|[?#])/i.test(url)) return 0;
  return e.briefPage || Number(label?.match(/^(?:物理)?第\s*(\d{1,3})(?:\s*页|\s*[-–—])/)?.[1] || 0);
}
function evidenceURL(e) {
  const u = e.links[0][0];
  const page = evidencePage(e);
  if (page) return u.split('#')[0] + '#page=' + page;
  return e.kind === '金融招采'
    ? e.links.find((x) => x[0].includes('www.ggzy.gov.cn/information/deal/html/b/610000/'))?.[0] || u
    : u;
}
function bidStatus(e) {
  if (e.kind !== '金融招采') return '';
  if (e.stage !== '招标公告') return e.stage || '公告';
  if (e.bidNext?.[2] === '更正') return '已有更正';
  if (['终止', '暂停', '废标'].includes(e.bidNext?.[2])) return '后续' + e.bidNext[2];
  if (e.bidNext?.[2] === '中标公示') return '已公示结果';
  if (e.bidNext?.[2] === '候选人公示') return '已公示候选人';
  if (info.version >= 21) return Workbench.deadlineLabel(e);
  const closing = e.dates?.find(([, name]) => name.includes('投标截止'));
  if (!closing) return '招标公告';
  const today = clock();
  if (closing[0] < today) return '已过原截止日';
  const obtain = e.dates.find(([, name]) => name.includes('获取文件截止'));
  if (obtain && obtain[0] < today) return '原领标期已过';
  return '公告截止 ' + cnDate(closing[0]);
}
function laterLink(e, detail = false) {
  const next = e.bidNext || e.storyNext;
  if (!next || (!e.bidNext && !detail && synopsis(e).length > 48)) return '';
  const [id, date, stage] = next;
  const label = e.bidNext && stage === '招标公告' ? '再次招标' : stage;
  return `<button class="bid-later${e.storyNext ? ' story-later' : ''}" data-item="${esc(id)}">后续　${cnDate(date, date.slice(0, 4) !== e.date.slice(0, 4))} · ${esc(label)}${icon('right')}</button>`;
}
function eventRow(e, inlineDate = false, extra = 0) {
  const o = orgs[e.org],
    category = deskOf(e),
    isBid = !!e.service;
  const name = isBid ? bidStatus(e) : orgLabel(o);
  const reprint = isBid && e.level === '公开报道';
  const code = isBid
    ? reprint
      ? '公开转载'
      : e.level.endsWith('目录')
        ? '目录信息'
        : '原文要点'
    : o.code || e.ticker || '';
  const meta = isBid ? name + ' · ' + e.source : o.name + (code ? ' · ' + code : '');
  const title = headline(e);
  const date = inlineDate ? cnDate(e.date, e.date.slice(0, 4) !== info.today.slice(0, 4)) : '';
  const tag = inlineDate
    ? date + ' · ' + ({ 产品备案: '备案', 新股网下获配: '网下获配' }[e.kind] || e.kind)
    : isBid
      ? e.service
      : e.kind;
  const note = synopsis(e);
  const foot = e.steps ? '进展 ' + e.steps : '详情';
  const caseLink = e.biz && o.kind === 'listed' && state.view === 'feed'
    ? `<a href="${Boards.caseURL(e.org,e.biz,{year:e.date.slice(0,4),node:e.id})}" class="entry-link" aria-label="${esc(o.name+' · '+Boards.lanes[e.biz]+'进度')}">看进度${icon('right')}</a>`
    : '';
  const source = e.source + ' · ' + e.level + ' · ' + (e.dateType || '资料日期');
  const action = isBid ? 'data-item="' + esc(e.id) + '"' : 'data-org="' + esc(e.org) + '"';
  return `<article class="event digest-row tone-${category}" data-key="${esc(e.id)}" aria-label="${esc(o.name + ' ' + tag)}">
   <div class="issuer"><button ${action} aria-label="${esc(meta)}" title="${esc(meta)}">${esc(name)}</button>
    <span class="tag business-tag compact-tag" aria-hidden="true">${esc(tag)}</span>
    ${extra ? `<button class="same-day-toggle" data-day-group aria-controls="sibling-${esc(e.id)}" aria-expanded="false">同日另 ${extra} 条${icon('down')}</button>` : code ? `<span class="code">${esc(code)}</span>` : ''}
    ${o.stale ? '<small>历史名单</small>' : ''}</div>
   <div class="eventmain">
    <div class="subject"><button class="headline" data-item="${esc(e.id)}" title="${esc(e.title)}"><span class="tag business-tag" title="${desks[category]}">${esc(tag)}</span>${esc(title)}</button></div>
    ${note ? `<p class="excerpt" title="${esc(note)}">${rowSynopsis(e)}${laterLink(e)}</p>` : ''}
   </div>
   <div class="row-actions">
    ${caseLink || `<button class="entry-link" data-item="${esc(e.id)}" title="${esc(source)}" aria-label="${esc(foot + ' · ' + title)}">${foot}${icon('right')}</button>`}
    ${external(evidenceURL(e), '<span title="' + esc(source) + '">' + (reprint ? '转载' : '原文') + '</span>' + icon('up'), 'entry-source')}
    ${star('e:' + e.id)}</div>
   <button class="peek" data-peek="${esc(e.id)}" aria-label="查看本条要点" aria-expanded="false">${icon('down')}</button>
  </article>`;
}
function modeButtons() {
  return `<div class="reading-mode" role="group" aria-label="阅读方式">
   <button data-mode="brief" aria-pressed="${!skim}">要点</button>
   <button data-mode="titles" aria-pressed="${skim}">标题</button></div>`;
}
function updateReadingMode(titles) {
  skim = titles;
  try {
    localStorage.setItem(readKey, skim ? 'titles' : 'brief');
  } catch {}
  $('.reader')?.classList.toggle('titles-only', skim);
  for (const b of $$('[data-mode]'))
    b.setAttribute('aria-pressed', String((b.dataset.mode === 'titles') === skim));
  for (const b of $$('[data-peek][aria-expanded=true]')) {
    b.closest('.event').classList.remove('peek-open');
    b.setAttribute('aria-expanded', 'false');
    b.setAttribute('aria-label', '查看本条要点');
  }
}
function readingNote(e, filing) {
  const summary = synopsis(e);
  const body = filing?.note ?? e.body;
  const cat = deskOf(e);
  const o = orgs[e.org];
  const allProducts =
    o.kind === 'sec'
      ? sublink(
          filing ? '管理人全年备案' : '查看这家管理人全年的备案与托管',
          'custody?level=products&year=' + e.date.slice(0, 4) + '&manager=' + encodeURIComponent(e.org),
        )
      : '';
  const links = filing ? `<div class="row">${allProducts}${filing.link}</div>` : allProducts;
  const page = evidencePage(e);
  const ref = page ? external(evidenceURL(e), '核对原文第 ' + page + ' 页' + icon('up'), 'smalllink') : '';
  const extra = body?.startsWith(summary + '\n') ? body.slice(summary.length + 1) : body;
  const original =
    extra && extra !== summary
      ? `<div class="expanded-source"><h3>${e.level === '正文摘录' ? '公告摘录' : '披露细节'}</h3><p class="excerpt">${esc(extra)}</p></div>`
      : '';
  return `<div class="key-points tone-${cat}"><h3>业务要点<span>${desks[cat]}</span></h3>
    ${e.headline && e.headline !== e.title ? `<h4>${esc(e.headline)}</h4>` : ''}<p>${important(summary, custody(e))}${laterLink(e, true)}</p>${ref}${links}</div>${original}`;
}

function timeline(rows) {
  const inlineDate =
    state.view === 'feed' &&
    state.ch === 'sec' &&
    ['产品备案', '持股披露', '新股网下获配', '定增获配'].includes(state.kind);
  const groups = Boards.groupDaily(rows);
  return chunks(groups, 18, (part) => {
    let oldDate = '';
    return part
      .map(([e,...others]) => {
        let header = '';
        if (!inlineDate && e.date !== oldDate) {
          header = `<div class="statday"><b>${cnDate(e.date, e.date.slice(0, 4) !== info.today.slice(0, 4))}</b><span>${weekday(e.date)}</span><span class="ml">${rows.filter((x) => x.date === e.date).length} 条动态</span></div>`;
          oldDate = e.date;
        }
        const following = others.length
          ? `<div class="same-day" id="sibling-${esc(e.id)}" hidden>${others.map(r=>eventRow(r,inlineDate)).join('')}</div>`
          : '';
        return header + eventRow(e, inlineDate, others.length) + following;
      })
      .join('');
  });
}
function orgHits() {
  return Object.entries(orgs).filter(
    ([k, o]) =>
      (o.kind !== 'source' || (state.view === 'saved' && marks.includes('o:' + k))) &&
      has(orgText(o), state.text),
  );
}
function orgSuggestions() {
  if (!state.text) return '';
  const entries = orgHits();
  return `<div class="orglinks">${entries
    .slice(0, 4)
    .map(([k, o]) => `<button class="btn" data-org="${esc(k)}">${esc(o.name)}${icon('right')}</button>`)
    .join(
      '',
    )}${entries.length ? '<a class="btn" href="' + target({ view: 'orgs', text: state.text }, true) + '">' + entries.length + ' 家机构</a>' : ''}<a class="btn" href="${target({ view: 'docs', text: state.text, range: 'all' }, true)}">检索公告原文${icon('right')}</a></div>`;
}
function filingTools(rows, scope) {
  const counts = new Map();
  for (const r of rows) {
    const k = custody(r);
    counts.set(k, (counts.get(k) || 0) + 1);
  }
  const items = Object.fromEntries(
    [...counts]
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'zh-CN'))
      .map(([k, n]) => [k, k + ' · ' + n + ' 只']),
  );
  if (scope && !Object.hasOwn(items, scope)) items[scope] = scope + ' · 0 只';
  const count = new Set(rows.filter((e) => !scope || custody(e) === scope).map((e) => e.org)).size;
  return `<div class="filing-tools">${selection('scope', items, '全部托管人', scope)}<span class="quiet">${count} 家管理人 · 按备案日统计</span></div>`;
}
async function feed() {
  if (Boards.isBoard() && info.version >= 19) return Boards.renderBoard(state);
  const [from, to] = bounds(),
    s = state;
  const events =
    s.range === '7'
      ? recent
      : s.ch === 'tender'
        ? await bidList()
        : await monthly(
            'events',
            Object.keys(info.months).filter((m) => m >= from.slice(0, 7) && m <= to.slice(0, 7)),
          );
  const matched = events.filter(
    (e) => e.date >= from && e.date <= to && (s.ch === 'all' || e.tags.includes(s.ch)),
  );
  const options = [...new Set(matched.map((e) => e.kind))].sort((a, b) => a.localeCompare(b, 'zh-CN'));
  if (state !== s) return '';
  const picked = matched.filter(
    (e) =>
      (!s.kind || s.kind === e.kind) &&
      (!s.level || s.level === e.level) &&
      (!s.service || e.service === s.service) &&
      (!s.phase || e.stage === s.phase) &&
      matchesEvent(e, s.text),
  );
  const filings = ['产品备案', '陕西关联备案'].includes(s.kind);
  const scoped = filings && s.scope ? picked.filter((e) => custody(e) === s.scope) : picked;
  const counts = {};
  for (const e of scoped) {
    const k = deskOf(e);
    counts[k] = (counts[k] || 0) + 1;
  }
  const focusCount = scoped.filter(focused).length;
  const rows = s.business ? scoped.filter((e) => fitsDesk(e, s.business)) : scoped;
  highlights = featureRows(rows);
  spotlight = 0;
  showFeature();
  const tools = filings ? filingTools(picked, s.scope) : '';
  if (s.kind && !options.includes(s.kind)) options.unshift(s.kind);
  lastContent = rows;
  viewType = 'events';
  const levels = [...new Set(matched.map((e) => e.level))];
  const tip =
    s.range !== 'all' && !matched.length
      ? '<div class="notice">这段时间没有收录该栏目动态。可查看<a href="#sources">来源覆盖</a>或切换日期。</div>'
      : '';
  const clear = s.text
    ? `<div class="notice">“${esc(s.text)}” 的检索结果　<button data-action="reset">清除</button></div>`
    : '';
  const fallback = !matched.length && s.range !== 'all';
  let list = rows.length
    ? timeline(rows)
    : empty(
        fallback ? '这段时间暂无收录' : '未找到匹配的动态',
        fallback ? '可回看该频道其他日期的内容。' : '试试名称、代码或其他日期。',
        fallback ? 'all' : 'reset',
      );
  const invest =
    s.ch === 'risk'
      ? '<div class="notice">按公开日期归档。招募、立案和事先告知均属过程信息。公司、股东与中介各自的责任以原文为准。无收录不能排除其他事项。</div>'
      : s.kind === '基金下投'
        ? '<div class="notice">按公开披露日归档，多只基金参与同一轮融资只计一条。<a href="#tracks?scope=projects">查投资方与项目进度</a>　<a href="#sources">覆盖说明</a></div>'
        : ['诉讼仲裁', '司法处置与冻结', '股份质押'].includes(s.kind)
          ? '<div class="notice">按公告收录，涉及公司、子公司或股东，含解除、撤回等进展。具体当事人及结果请核对原文。<a href="' +
            annualLink('listed', '司法处置与冻结') +
            '">司法处置与冻结</a>　<a href="' +
            annualLink('listed', '股份质押') +
            '">股份质押</a>　<a href="#tracks?scope=legal">按事项看进展</a></div>'
          : s.kind === '陕西关联备案'
            ? '<div class="notice">根据合伙企业名称中的陕西地名或陕西机构参与设立的披露补查，核对协会公示的产品类型和管理人。单独计数，未并入本地管理人的备案量。不能据此认定实际投资地点。</div>'
            : positionKey(s.kind)
              ? '<div class="bid-note portfolio-note"><span>按披露日收录，含陕西关联管理人<span class="bid-caution">。持股按报告期单列，基准日见明细。</span></span><a href="#tracks?scope=portfolio">按产品与公司查</a></div>'
              : '';
  const quick = quickLinks();
  let side = '';
  if (s.ch === 'all' || Boards.isPrimary()) {
    try {
      side = info.version >= 19 ? await Boards.dailySide(s) : '';
    } catch (err) {
      console.warn('业务索引暂不可用', err);
      side = '<div class="card board-side"><a href="#sources">查看本次发布情况</a></div>';
    }
    if (state !== s) return '';
  }
  const filterGroups = Object.keys(desks)
    .filter((k) => k !== 'focus' && (counts[k] || s.business === k))
    .map((k) => [k, desks[k] + ' ' + (counts[k] || 0)]);
  if (focusCount || s.business === 'focus') filterGroups.unshift(['focus', '只看重点 ' + focusCount]);
  const choices = (field, selected) =>
    [...new Set([...matched.map((e) => e[field]), selected].filter(Boolean))].sort((a, b) =>
      a.localeCompare(b, 'zh-CN'),
    );
  const filters =
    s.ch === 'tender'
      ? selection('service', choices('service', s.service), '服务类别', s.service) +
        selection('phase', choices('stage', s.phase), '招标阶段', s.phase)
      : selection('kind', options, '业务类型', s.kind) + selection('level', levels, '资料类型', s.level);
  const active = s.business
    ? `<button class="picked-desk tone-${s.business}" data-desk="" title="清除业务方向">${desks[s.business]} ${icon('close')}</button>`
    : '';
  const projects = new Set(s.ch === 'tender' ? rows.map((e) => e.story || e.id) : []).size;
  const bidNote =
    s.ch === 'tender'
      ? `<div class="bid-note"><span>${rows.length} 条公告，涉及 ${projects} 个项目<span class="bid-caution">。投标时间以最新公告为准。</span></span>${info.version>=21?sublink('提前看选聘机会','opportunities?kind=tender'):sublink('查看招采进展', 'tracks?scope=bid')}</div>`
      : '';
  const selected = !!(s.business || s.level || s.kind || s.phase || s.service);
  const title = s.ch === 'all' ? '每日动态' : channels[s.ch];
  const panelStart = Boards.isPrimary()
    ? Boards.tabs()
    : `<h2 class="daily-title">${title}</h2>`;
  const focusAction = focusCount && ['listed','all'].includes(s.ch)
    ? `<button class="focus-switch" data-desk="focus" aria-pressed="${s.business==='focus'}">只看重点</button>`
    : '';
  const toolbar = `<div class="filter">
    ${panelStart}${focusAction}
    ${ranges()}${modeButtons()}
    <button class="filter-toggle" data-toggle-filters aria-label="业务筛选与导出" aria-expanded="${selected}" aria-controls="feed-filters">${icon('filters')}<span>筛选</span></button>
    <div class="more-tools" id="feed-filters">
    ${filters}
    ${filterGroups.length > 1 || s.business ? `<div class="mobile-directions">${selection('business', filterGroups, '业务方向', s.business)}</div>` : ''}
    ${quick ? `<div class="extra-queries">${quick}</div>` : ''}
    </div>${resultCount(rows.length)}
  </div>`;
  const links = quick
    ? `<section class="card sidecard jump-box"><div class="panel-title"><h2>快捷查询</h2><span class="quiet">${info.today.slice(0, 4)} 年</span></div>${quick}</section>`
    : '';
  return `<div class="columns daily">
    <section class="card reader ${skim ? 'titles-only' : ''}">${toolbar}${active}${tools}${tip}${bidNote}${invest}${clear}${orgSuggestions()}${list}</section>
    <aside class="sidebar">${side || distributionBox(counts, focusCount)+links+sidebar()}</aside>
    </div>`;
}
function orgRow(k, o, n) {
  return `<div class="org"><span class="tile ${o.kind}">${icon(o.kind)}</span><div class="eventmain"><button class="orgname" data-org="${esc(k)}">${esc(o.name)}</button><div class="quiet">${o.code ? '<span class="code">' + esc(o.code) + '</span>' : ''}${label(o.stale ? '历史档案' : pools[o.kind] || o.scope, o.stale ? 'plain' : o.kind)}<span>${esc(o.scope)}</span></div></div><button class="entries" data-org="${esc(k)}">${n ? fmt(n) + ' 条动态' : '查看档案'}</button>${star('o:' + k)}</div>`;
}
async function directory() {
  const reading = serial;
  const events = await monthly();
  if (reading !== serial) return '';
  const count = {},
    latest = {};
  for (const e of events) {
    for (const key of actors(e)) {
      count[key] = (count[key] || 0) + 1;
      latest[key] ??= e.date;
    }
  }
  const isSaved = state.view === 'saved';
  const map = { all: '全部机构', ...pools };
  const pool = orgHits().filter(([k, o]) => state.ch === 'all' || o.kind === state.ch);
  const scopes = Object.fromEntries([
    ['active', '现行观察池'],
    ['week', '近7日有动态'],
    ...(['all', 'sec', 'pe'].includes(state.ch) ? [['funds', '在册与关联私募']] : []),
    ...[...new Set(pool.map(([k, o]) => o.scope))].sort().map((x) => [x, x]),
  ]);
  const filtered = pool
    .filter(
      ([k, o]) =>
        !state.scope ||
        (state.scope === 'active'
          ? !o.stale
          : state.scope === 'week'
            ? recent.some((x) => actors(x).includes(k))
            : state.scope === 'funds'
              ? ['sec', 'pe'].includes(o.kind) && !o.stale
              : state.scope === o.scope),
    )
    .filter(([k, o]) => !isSaved || marks.includes('o:' + k));
  const keys = filtered.sort(
    ([a, x], [b, y]) =>
      !!x.stale - !!y.stale ||
      (latest[b] || '').localeCompare(latest[a] || '') ||
      (x.code || x.name).localeCompare(y.code || y.name, 'zh-CN'),
  );
  const selected = events
    .filter((e) => marks.includes('e:' + e.id) || actors(e).some((k) => marks.includes('o:' + k)))
    .filter((e) => (state.ch === 'all' || e.tags.includes(state.ch)) && matchesEvent(e, state.text));
  const list = isSaved
    ? keys.map(([k, o]) => orgRow(k, o, count[k])).join('')
    : chunks(keys, 25, (items) => items.map(([k, o]) => orgRow(k, o, count[k])).join(''));
  if (isSaved) {
    lastContent = selected;
    viewType = 'events';
    return plate(
      tablist(channels, state.ch) +
        `<div class="filter"><b>已关注机构 · ${keys.length}</b><span class="ml muted">仅此浏览器保存</span></div>` +
        list +
        `<div class="filter"><b>关注的动态</b>${resultCount(selected.length)}</div>` +
        (selected.length
          ? timeline(selected)
          : empty('还没有匹配的关注动态', '点击星标收藏事项，或关注机构查看其全部动态。', 'feed')),
    );
  }
  lastContent = keys;
  viewType = 'orgs';
  return plate(
    tablist(map, state.ch) +
      `<div class="filter">${selection('scope', scopes, '全部范围', state.scope)}<span class="muted">${keys.length} 家 · 含历史档案 ${keys.filter(([k, o]) => o.stale).length} 家</span><span class="ml">${exportButton()}</span></div>` +
      (list || empty('没有匹配机构', '试试简称、证券代码、登记编号或重置筛选。')),
    graph() +
      coverageBox() +
      `<div class="card sidecard"><h2>名录口径</h2><p class="muted" style="margin-top:12px">股权创投包括私募股权、创业投资基金管理人。陕西注册和陕西办公按登记编号去重，另列陕西关联及历史档案。后备企业名录仅说明入选时点。</p></div>`,
  );
}
const docTabs = () =>
  info.mentions
    ? tablist(
        { titles: '公告目录', mentions: '公告中查基金' },
        state.level === 'mentions' ? 'mentions' : 'titles',
        'document',
      )
    : '';
const mentionURL = (q = '') => target({ view: 'docs', level: 'mentions', range: 'all', text: q }, true);
function mentionLink(q, label) {
  return info.mentions
    ? `<a class="btn" href="${esc(mentionURL(q))}">${esc(label)}${icon('right')}</a>`
    : '';
}
async function mentionedFunds() {
  const id = serial;
  const { rows, funds, summary, evidence = {}, images = [] } = await load('mentions');
  if (id !== serial) return '';
  const [from, to] = bounds();
  const pool = new Map();
  const list = rows
    .map(([key, stock, date, title, url, number, pages, entry]) => {
      const f = funds[number],
        o = orgs[f.manager],
        company = orgs[stock];
      const type = o.kind === 'sec' ? 'sec' : 'pe';
      pool.set(f.manager, o.name);
      const related = evidence[key + '/' + number] || [];
      return {
        key,
        stock,
        date,
        title,
        url,
        f,
        pages,
        entry,
        related,
        type,
        early: date < f.filed,
        scan: images.includes(key),
        o,
        company,
      };
    })
    .filter(
      (r) =>
        r.date >= from &&
        r.date <= to &&
        (!state.scope ||
          (state.scope === 'early'
            ? r.early
            : state.scope === 'linked'
              ? r.related.length > 0
              : state.scope === 'scan'
                ? r.scan
                : r.type === state.scope)) &&
        (!state.manager || r.f.manager === state.manager) &&
        has(
          [
            orgText(r.o),
            orgText(r.company),
            r.stock,
            r.f.name,
            r.f.number,
            r.title,
            r.key,
            ...r.related.map((e) => e.kind + ' ' + e.role),
          ].join(' '),
          state.text,
        ),
    );
  viewType = 'references';
  lastContent = list;
  const distinct = (k) => new Set(list.map(k)).size;
  const filters = `<div class="filter">${ranges()}${selection('scope', { pe: '股权与创投', sec: '证券私募', linked: '有关联记录', early: '披露早于备案', ...(images.length ? { scan: '扫描件核对' } : {}) }, '全部口径', state.scope)}${selection(
    'manager',
    [...pool].sort((a, b) => a[1].localeCompare(b[1], 'zh-CN')),
    '全部管理人',
    state.manager,
  )}${resultCount(list.length)}</div>`;
  const guide = `<div class="notice ref-intro"><b>${distinct((r) => r.key)} 份公告 · ${distinct((r) => r.f.number)} 只基金 · ${list.filter((r) => r.related.length).length} 条有关联记录</b><p>同一份公告每只基金列一次。点页码查原文，点业务记录看详情。仅提及名称不能说明新增投资、实缴或持股。</p></div>`;
  const cards = chunks(list, 16, (items) =>
    items
      .map(
        ({
          stock,
          date,
          title,
          url,
          f,
          pages,
          entry,
          related,
          type,
          early,
          scan,
          company,
          o,
        }) => `<article class="fund-ref">
    <div class="meta"><button class="orgname" data-org="${esc(stock)}">${esc(company.name)}</button><span class="code">${esc(stock)}</span><time>${date}</time>${label(type === 'sec' ? '证券私募' : '股权创投', type)}</div>
    <h3>${external(url + '#page=' + pages[0], esc(title) + icon('up'), 'ref-title')}</h3>
    <div class="ref-product">${external(f.url, esc(f.name) + ' <span class="code">' + esc(f.number) + icon('up') + '</span>', 'ref-name')}</div>
    <div class="ref-meta"><button data-org="${esc(f.manager)}">${esc(o.name)}</button><span>备案 ${esc(f.filed)}</span>${early ? '<b>披露早于备案</b>' : ''}${scan ? '<b>扫描件核对</b>' : ''}</div>
    ${related.map((e) => `<button class="ref-business" data-item="${esc(e.id)}"><b>${esc(e.kind)}</b><span>${e.at !== date ? esc(e.at) + ' · ' : ''}${esc(e.role)}</span>${icon('right')}</button>`).join('')}
    <div class="ref-pages"><span>原文</span>${pages.map((p) => external(url + '#page=' + p, '第 ' + p + ' 页', 'ref-page')).join('')}${entry && !related.some((e) => e.id === entry) ? `<button data-item="${esc(entry)}" class="smalllink">查看公告摘要${icon('right')}</button>` : ''}</div></article>`,
      )
      .join(''),
  );
  const supplement = summary.supplement;
  const scanNote = supplement
    ? `<p class="muted">含 ${supplement.count} 份补读文件，共 ${fmt(supplement.pages)} 页。${fmt(supplement.ocr)} 页尝试图像识别，${supplement.unclear} 页初次识别文字较少，已另查原图。所列命中经逐项核对。${sublink('查扫描件核对记录', 'docs?level=mentions&range=all&scope=scan')}</p>`
    : '';
  const side = `<section class="card sidecard"><h2>本次全文检索</h2><p class="muted">资料复核于 ${summary.checked}。检索范围包括年报、半年报、发行文件和并购材料等。</p>${scanNote}${facts(
    [
      ['检索名称', fmt(summary.names) + ' 个'],
      ['检索公告', fmt(summary.scanned) + ' 份'],
      ['检索页数', fmt(summary.pages) + ' 页'],
      ['命中公告', fmt(summary.documents) + ' 份'],
      ['出现全称', fmt(summary.products) + ' 只'],
    ],
  )}<p class="quiet">检索中基协登记的基金全称。扫描图片、跨页拆行、简称及未公开资料可能漏检。页码按 PDF 文件顺序。</p></section><section class="card sidecard"><h2>查证业务</h2><p>${sublink('财报中的基金与项目', 'tracks?scope=projects&level=reports')}</p><p>${sublink('可对应基金的实际投资', 'tracks?scope=projects&level=matched')}</p><p>${sublink('持股、定增与新股获配', 'tracks?scope=portfolio')}</p></section>`;
  return plate(
    docTabs() +
      filters +
      guide +
      (cards ||
        empty(
          '没有匹配的原文页码',
          '可查基金编号、基金全称、管理人、上市公司或证券代码。请同时检查筛选日期。',
        )),
    side,
  );
}

async function documents() {
  if (state.level === 'mentions' && info.mentions) return mentionedFunds();
  const reading = serial;
  const [from, to] = bounds();
  const docs = await monthly(
    'docs',
    Object.keys(info.months).filter((m) => m >= from.slice(0, 7) && m <= to.slice(0, 7)),
  );
  if (reading !== serial) return '';
  const markets = { SH: '上交所', SZ: '深交所', BJ: '北交所', HK: '港交所' };
  const rows = docs.filter(
    ([i, k, d, t]) =>
      d >= from &&
      d <= to &&
      (!state.scope || k.endsWith('.' + state.scope)) &&
      (!state.text || has([orgText(orgs[k]), t, i].join(' '), state.text)),
  );
  lastContent = rows;
  viewType = 'docs';
  const list = chunks(rows, 25, (items) =>
    items
      .map(
        ([i, k, d, t, url]) =>
          `<article class="doc"><div class="eventmain"><div class="meta"><button data-org="${esc(k)}">${esc(orgs[k].name)}</button><span class="code">${esc(k)}</span><span class="muted ml">${d}</span></div>${external(url, esc(t), 'headline')}</div>${external(url, '原文' + icon('up'), 'btn')}</article>`,
      )
      .join(''),
  );
  return plate(
    docTabs() +
      `<div class="filter">${ranges()}${selection('scope', markets, '全部市场', state.scope)}${resultCount(rows.length)}</div>` +
      (list || empty('没有匹配的公告', '可按公司、公告编号或标题关键词检索。')),
    coverageBox() + poolBox(),
  );
}
function months() {
  return Object.keys(info.months).map((m) => [m, m.slice(0, 4) + '年' + Number(m.slice(5)) + '月']);
}
function archiveBox() {
  const versions = [
    ['observer/', '陕西资本观察', '历次发布'],
    ['v3/site/', 'V3 工作台', '频道与跟踪'],
    ['v2/', 'V2 日报', '六类业务'],
    ['v2-hourly-dashboard/', 'V2 小时看板', '历史时点'],
    ['v1/', 'V1 日报库', '原始日报'],
    ['soe-radar/', '国企雷达', '原站留档'],
  ];
  return (
    '<div class="card sidecard"><div class="panel-title"><h2>旧版站点</h2></div>' +
    versions
      .map(([url, t, subtitle]) =>
        external(old + url, t + '<small>' + subtitle + '</small>' + icon('up'), 'oldversion'),
      )
      .join('') +
    '</div>'
  );
}
// The small register is derived from signed-off filing fields and verified against monthly events.
const custName = (r) => (r.pending ? '托管信息待核对' : r.custodian || '公示未列明');
const shortBroker = (name) =>
  ({ 中国国际金融股份有限公司: '中金公司', 中国银河证券股份有限公司: '中国银河证券' })[name] ||
  name.replace(/(?:股份有限公司|有限责任公司|有限公司)$/, '');
const secLabel = (o) => (o.stale ? '历史名单' : o.scope);
const proofUrl = (r) => 'https://gs.amac.org.cn/amac-infodisc/res/pof/fund/' + r.id.slice(1) + '.html';
const custSort = (a, b) => b.items.length - a.items.length || a.name.localeCompare(b.name, 'zh-CN');
function distribution(items, selector, initial = []) {
  const by = new Map(initial.map((k) => [k, []]));
  for (const item of items) {
    const key = selector(item);
    if (!by.has(key)) by.set(key, []);
    by.get(key).push(item);
  }
  return [...by]
    .map(([key, items]) => ({ key, items, name: selector === custName ? key : orgs[key].name }))
    .sort(custSort);
}
const byManager = (r) => r.org;
const proofState = (r) => (r.pending ? '信息待复核' : r.checked ? '已核对 ' + r.checked : '公示目录');
const unique = (rows, fn) => new Set(rows.map(fn)).size;
function scopeMatches(o, scope) {
  if (scope === 'live') return !o.stale;
  if (scope === 'local') return !o.stale && /注册|办公/.test(o.scope);
  if (scope === 'registered') return !o.stale && /注册/.test(o.scope);
  if (scope === 'historic') return !!o.stale;
  if (scope === 'related') return !o.stale && o.scope === '陕西关联';
  return true;
}
function custodyCsv(mode, records, managers, brokers, period) {
  const cross = (arr, sel) =>
    distribution(arr, sel)
      .map((d) => d.name + ' ' + d.items.length + ' 只')
      .join('、');
  if (mode === 'products')
    return [
      [
        '备案日期',
        '管理人',
        '登记编号',
        '名录口径',
        '产品名称',
        '基金编号',
        '托管人',
        '资料核对',
        '协会公示',
      ],
      ...records.map((r) => [
        r.date,
        orgs[r.org].name,
        r.org,
        secLabel(orgs[r.org]),
        r.title,
        r.number,
        custName(r),
        proofState(r),
        proofUrl(r),
      ]),
    ];
  if (mode === 'matrix')
    return [
      ['期间', '管理人', '登记编号', '名录口径', '新增备案（只）', ...brokers.map((b) => b.key)],
      ...managers.map((m) => [
        period,
        m.name,
        m.key,
        secLabel(orgs[m.key]),
        m.items.length,
        ...brokers.map((b) => m.items.filter((r) => custName(r) === b.key).length),
      ]),
    ];
  if (mode === 'managers')
    return [
      ['期间', '管理人', '登记编号', '名录口径', '新增备案（只）', '托管分布', '最近备案', '管理人公示'],
      ...managers.map((m) => [
        period,
        m.name,
        m.key,
        secLabel(orgs[m.key]),
        m.items.length,
        cross(m.items, custName),
        m.items[0]?.date,
        orgs[m.key].src,
      ]),
    ];
  return [
    ['期间', '托管人', '托管产品（只）', '占筛选结果比例', '涉及管理人（家）', '管理人分布', '最近备案'],
    ...brokers.map((b) => [
      period,
      b.key,
      b.items.length,
      ((100 * b.items.length) / records.length).toFixed(2) + '%',
      unique(b.items, byManager),
      cross(b.items, byManager),
      b.items[0]?.date,
    ]),
  ];
}

async function custodyPage() {
  const s = state,
    reading = serial;
  const dataset =
    info.version >= 5
      ? await load('custody')
      : (await monthly())
          .filter((e) => e.kind === '产品备案' && orgs[e.org].kind === 'sec')
          .map((r) => ({ ...r, custodian: custody(r) }));
  if (reading !== serial) return '';
  const current = info.today.slice(0, 4);
  const years = [...new Set([current, ...dataset.map((r) => r.date.slice(0, 4)), '2026'])].sort().reverse();
  const year = years.includes(s.year) ? s.year : current;
  const month = /^(?:0[1-9]|1[0-2]|Q[1-4])$/.test(s.month) ? s.month : '';
  const view = ['managers', 'products', 'matrix'].includes(s.level) ? s.level : 'brokers';
  const isMan = view === 'managers';
  const allPool = Object.keys(orgs).filter((k) => orgs[k].kind === 'sec' && scopeMatches(orgs[k], s.scope));
  const pool = new Set(allPool);
  const basis = dataset.filter((r) => r.date.startsWith(year) && pool.has(r.org));
  const ordered = [...allPool].sort((a, b) => orgs[a].name.localeCompare(orgs[b].name, 'zh-CN'));
  const choices = Object.fromEntries(
    ordered.map((k) => [k, orgs[k].name + (orgs[k].stale ? '（历史）' : '')]),
  );
  const providers = distribution(basis, custName);
  const brokerOpts = Object.fromEntries(providers.map((b) => [b.key, shortBroker(b.key)]));
  const months = Array.from({ length: 12 }, (_, i) => String(i + 1).padStart(2, '0'));
  const periods = [
    ...[1, 2, 3, 4].map((q) => ['Q' + q, '第 ' + q + ' 季度']),
    ...months.map((m) => [m, Number(m) + ' 月']),
  ];
  const periodLabel = year + ' 年' + (month ? ' ' + Object.fromEntries(periods)[month] : '');
  const matchesMonth = (m) => !month || m === month || 'Q' + Math.ceil(Number(m) / 3) === month;
  const poolNames = {
    live: '当前名单',
    local: '陕西注册或办公',
    registered: '仅陕西注册',
    related: '单列关联',
    historic: '仅历史名单',
  };
  const selected = basis.filter(
    (r) =>
      (!s.manager || s.manager === r.org) &&
      (!s.broker || s.broker === custName(r)) &&
      has(
        [r.title, r.number, orgText(orgs[r.org]), custName(r), shortBroker(custName(r)), r.date].join(' '),
        s.text,
      ),
  );
  const rows = selected.filter((r) => matchesMonth(r.date.slice(5, 7)));
  const includeZero = allPool.filter(
    (k) => (!s.manager || k === s.manager) && !s.broker && has(orgText(orgs[k]), s.text),
  );
  const managers = distribution(rows, byManager, includeZero),
    brokers = distribution(rows, custName);
  const verified = rows.filter((x) => x.checked).length;
  const unassigned = rows.filter((x) => x.pending || !x.custodian).length;
  const historicCount = rows.filter((x) => orgs[x.org].stale).length;
  const nav = (change, txt, cls = '') => `<a class="${cls}" href="${esc(target(change))}">${txt}</a>`;
  const go = (r, txt, cls = '') => nav({ level: 'products', ...r }, txt, cls);
  const counts = months.map((m) => selected.filter((x) => x.date.slice(5, 7) === m).length);
  const max = Math.max(1, ...counts);
  const monthlyBars = `<div class="custody-months">${counts
    .map((n, i) =>
      nav(
        { month: month === months[i] ? '' : months[i] },
        `<b>${n || '·'}</b><span><i style="height:${(100 * n) / max}%"></i></span><small>${i + 1}月</small>`,
        month && matchesMonth(months[i]) ? 'current' : '',
      ),
    )
    .join('')}</div>`;
  const titleCells = [
    ['备案产品', rows.length, '只'],
    ['有备案的管理人', unique(rows, byManager), '家'],
    [
      '托管机构',
      unique(
        rows.filter((x) => x.custodian && !x.pending),
        custName,
      ),
      '家',
    ],
  ];
  const stats = `<div class="custody-overview card"><div class="custody-numbers">
    <p>${esc(periodLabel)}　·　${esc(poolNames[s.scope] || '含历史名单')}</p><div>
    ${titleCells.map(([label, n, unit]) => `<div><small>${label}</small><strong>${n}</strong>${unit}</div>`).join('')}</div></div>
    <div class="custody-hist"><p>${year} 年每月备案 <small>点击月份筛选</small></p>${monthlyBars}</div></div>`;
  const filter = `<div class="custody-controls">${selection('year', Object.fromEntries(years.map((k) => [k, k + ' 年'])), '备案年份', year)}
    ${selection('month', periods, '全年', month)}${selection('scope', poolNames, '全部名单', s.scope)}${selection('manager', choices, '全部管理人', s.manager)}${selection('broker', brokerOpts, '全部托管人', s.broker)}
    <a href="#custody" class="link">重置</a></div>`;
  const active =
    s.text || s.manager || s.broker
      ? `<div class="custody-active">${s.text ? nav({ text: '' }, esc(s.text) + icon('close')) : ''}${s.manager ? nav({ manager: '' }, esc(choices[s.manager] || s.manager) + icon('close')) : ''}${s.broker ? nav({ broker: '' }, esc(s.broker) + icon('close')) : ''}</div>`
      : '';
  lastContent = custodyCsv(view, rows, managers, brokers, periodLabel);
  viewType = 'custody';
  const tabs = tablist(
    { brokers: '按托管机构', managers: '按管理人', products: '产品明细', matrix: '交叉表' },
    view,
    'custody',
  );
  const intro = `<div class="custody-title"><div><b>${{ brokers: '托管分布', managers: '管理人备案', matrix: '管理人 × 托管机构', products: '备案产品' }[view]}</b>
    <span class="quiet">${view === 'products' ? rows.length + ' 只' : view === 'brokers' ? brokers.length + ' 项' : managers.length + ' 家'}</span></div>
    <button class="btn export" data-action="csv" aria-label="导出当前表格">${icon('download')}导出 CSV</button></div>`;
  const openManager = (k) =>
    `<button class="custody-org" data-org="${esc(k)}">${esc(orgs[k].name)}</button>`;
  const detail = (
    r,
  ) => `<div class="custody-product"><div><small>${r.date}　${esc(r.number)}</small><button data-item="${r.id}" class="headline">${esc(r.title)}</button></div>
     <div>${openManager(r.org)}<small>${r.org}　${secLabel(orgs[r.org])}</small></div>
     <div>${nav({ broker: custName(r), level: 'managers' }, esc(custName(r)), 'link')}<small>${esc(proofState(r))}</small></div>${external(proofUrl(r), '公示' + icon('up'), 'smalllink')}</div>`;
  const ranking = () => {
    const groups = isMan ? managers : brokers,
      peak = Math.max(1, groups[0]?.items.length || 0);
    return chunks(groups, 20, (part) =>
      part
        .map((group) => {
          const k = group.key,
            value = group.items.length;
          const peers = distribution(group.items, isMan ? custName : byManager);
          const split = peers
            .map((h) =>
              go(
                isMan ? { manager: k, broker: h.key } : { broker: k, manager: h.key },
                `<span>${esc(isMan ? shortBroker(h.key) : h.name)}</span><b>${h.items.length}</b>`,
                'custody-chip',
              ),
            )
            .join('');
          const query = isMan ? { manager: k } : { broker: k };
          const ratio = rows.length ? ((value / rows.length) * 100).toFixed(1) : '0.0';
          return `<section class="custody-rank"><div class="custody-rank-top">
        <span class="custody-order">${groups.indexOf(group) + 1}</span>
        <div class="custody-name">${isMan ? openManager(k) : nav({ broker: k, level: 'managers' }, esc(group.name), 'custody-org')}
        <small>${isMan ? esc(k + '　' + secLabel(orgs[k])) : peers.length + ' 家管理人'}${value ? '　最近备案 ' + group.items[0].date : '　期内未见备案'}</small></div>
        <div class="custody-meter"><span><i style="width:${(100 * value) / peak}%"></i></span><small>${ratio}%</small></div>
        ${value ? go(query, '<b>' + value + '</b> 只' + icon('right'), 'custody-num') : '<span class="custody-num">0 只</span>'}
      </div>${split ? '<div class="custody-chips">' + split + '</div>' : ''}</section>`;
        })
        .join(''),
    );
  };
  const heat = () => {
    const top = Math.max(
      1,
      ...managers.flatMap((m) => brokers.map((b) => m.items.filter((r) => custName(r) === b.key).length)),
    );
    const header = `<thead><tr><th>管理人</th><th>合计</th>${brokers.map((b) => `<th>${nav({ broker: b.key, level: 'managers' }, esc(shortBroker(b.key)))}</th>`).join('')}</tr>
        <tr><th>本期合计</th><th>${rows.length}</th>${brokers.map((b) => `<th>${go({ broker: b.key }, b.items.length)}</th>`).join('')}</tr></thead>`;
    const pageSize = 32;
    const tip = `<div class="heat-help">横向滑动查看托管人，点击数字查看产品。表头和导出统计全部 ${managers.length} 家管理人${managers.length > pageSize ? '，每页显示 ' + pageSize + ' 家' : ''}。</div>`;
    return (
      tip +
      chunks(
        managers,
        pageSize,
        (part) => `<div class="custody-cross" tabindex="0">
      <table>${header}<tbody>${part
        .map(
          (
            m,
          ) => `<tr><th>${openManager(m.key)}</th><td>${m.items.length ? go({ manager: m.key }, m.items.length) : '0'}</td>
      ${brokers
        .map((b) => {
          const n = m.items.filter((x) => custName(x) === b.key).length;
          return n
            ? `<td style="background:rgba(18,118,91,${0.08 + (0.29 * n) / top})">${go({ manager: m.key, broker: b.key }, n)}</td>`
            : '<td class="quiet">·</td>';
        })
        .join('')}</tr>`,
        )
        .join('')}</tbody></table></div>`,
      )
    );
  };
  const controls = filter + active + stats;
  const listing =
    view === 'products'
      ? chunks(rows, 25, (v) => v.map(detail).join(''))
      : view === 'matrix'
        ? heat()
        : ranking();
  const note = `<div class="custody-note"><b>统计口径</b>　按中基协备案日、基金编号统计。当前筛选含历史名单 ${historicCount} 只，已核对产品详情 ${verified} 只${unassigned ? '，未列托管或待核 ' + unassigned + ' 只' : ''}。百分比为筛选范围内的产品数量占比。托管人按产品公示列示，不能据此推断交易券商、开户关系或托管规模。零值表示未收录。<a href="#sources" class="link">来源状态</a></div>`;
  return `<div class="custody-page">${controls}<section class="card">${tabs}${intro}${listing || empty('没有符合条件的产品', '可调整期间、名单或托管人。')}${note}</section></div>`;
}

async function historyPage() {
  const reading = serial;
  const legacy = state.level === 'v1';
  const tab = tablist(
    { all: '按月回看', year: '月度统计', v1: 'V1 日报原件' },
    legacy ? 'v1' : state.level === 'year' ? 'year' : 'all',
    'hist',
  );
  if (state.level === 'year') {
    viewType = 'year';
    lastContent = [];
    const years = [...new Set(Object.keys(info.months).map((m) => m.slice(0, 4)))];
    const chooser = years.length > 1 ? selection('month', years, '选择年份', state.month) : '';
    return plate(tab + chooser + yearly(), archiveBox() + coverageBox());
  }
  const m = state.month || (!legacy ? Object.keys(info.months)[0] : '');
  let rows, rendered;
  if (legacy) {
    rows = (await load('editions')).filter(([d, t]) => (!m || d.startsWith(m)) && has(t + d, state.text));
    rendered = chunks(rows, 24, (items) =>
      items
        .map(
          ([d, t, u]) =>
            `<div class="edition"><span class="quiet">${d}</span><span class="eventmain">${esc(t)}</span>${external(u, '阅读' + icon('up'), 'smalllink')}</div>`,
        )
        .join(''),
    );
  } else {
    rows = (
      await monthly(
        'events',
        m === 'all' ? Object.keys(info.months) : [m].filter((x) => Object.hasOwn(info.months, x)),
      )
    ).filter((e) => matchesEvent(e, state.text));
    rendered = timeline(rows);
  }
  if (reading !== serial) return '';
  lastContent = rows;
  viewType = legacy ? 'v1' : 'events';
  const opts = Object.fromEntries(months().filter(([v]) => !legacy || v <= '2026-07'));
  const select = selection('month', opts, '全部月份', m);
  return plate(
    tab +
      `<div class="filter">${select}${resultCount(rows.length)}</div>` +
      (rendered || empty('该月没有匹配记录', '请选择其他月份。')),
    archiveBox() + coverageBox(),
  );
}
function calendarDates(e) {
  if (e.service && e.bidNext) {
    const [, next, stage] = e.bidNext;
    if (stage === '更正') return [];
    if (['终止', '废标', '暂停'].includes(stage)) return (e.dates || []).filter(([day]) => day <= next);
  }
  return e.dates || [];
}
function calendarView(all, opts) {
  const events = all.filter((e) => e.dates?.length && matchesEvent(e, state.text));
  const days = events.flatMap((e) => calendarDates(e).map(([d, t]) => ({ d, t, e })));
  const months = [...new Set(days.map((x) => x.d.slice(0, 7)))].sort().reverse();
  const options = Object.fromEntries([
    ['future', '从发布日起'],
    ['past', '已过日期'],
    ...months.map((m) => [m, m.slice(0, 4) + ' 年 ' + Number(m.slice(5)) + ' 月']),
  ]);
  const rows = days
    .filter((x) => {
      if (!state.month || state.month === 'all') return true;
      if (state.month === 'future') return x.d >= info.today;
      if (state.month === 'past') return x.d < info.today;
      return x.d.startsWith(state.month + '-');
    })
    .sort((a, b) => {
      const fa = a.d >= info.today,
        fb = b.d >= info.today;
      if (fa !== fb) return Number(fb) - Number(fa);
      return fa || months.includes(state.month) ? a.d.localeCompare(b.d) : b.d.localeCompare(a.d);
    });
  const merged = new Map();
  for (const row of rows) {
    const k = row.d + ':' + row.e.id;
    if (merged.has(k)) merged.get(k).t += '、' + row.t;
    else merged.set(k, { ...row });
  }
  const list = [...merged.values()];
  lastContent = rows;
  viewType = 'calendar';
  const draw = (items) =>
    items
      .map(
        ({ e, d, t }) => `<article class="calendar-row">
    <time datetime="${d}"><b>${d.slice(5)}</b><small>${d.slice(0, 4)} · ${weekday(d)}</small></time>
    <div class="eventmain"><div class="meta">${e.service ? esc(headline(e)) : `<button data-org="${esc(e.org)}">${esc(orgs[e.org].name)}</button>`}
    ${d >= info.today ? label(d === info.today ? '发布当日' : '后续安排', 'listed') : ''}</div>
    <button class="headline" data-item="${esc(e.id)}">${esc(t)}</button>
    <p class="quiet">${esc(e.title)}</p>
    <div class="action"><span>${e.dateType === '转载日' ? '转载于' : '披露于'} ${e.date}</span>${external(evidenceURL(e), (e.dateType === '转载日' ? '转载' : '原文') + icon('up'))}
    <button data-item="${esc(e.id)}" class="ml smalllink">查看详情${icon('right')}</button></div></div></article>`,
      )
      .join('');
  const side = `<section class="card sidecard"><h2>日程说明</h2><p class="muted" style="margin-top:12px">仅收录公告明确列出的日期。日程可能变动，实际进展以更新公告为准。股权登记、除权除息和现金红利发放分别记录。</p><p class="quiet" style="margin-top:12px">同一公告在同一天的安排合并展示，导出时逐项列出。全部日期优先展示后续安排。</p></section>`;
  return plate(
    tablist(opts, 'calendar', 'track') +
      `<div class="filter">${selection('month', options, '全部日期', state.month)}<span class="total">${list.length} 条日程</span>${exportButton()}</div>` +
      (list.length
        ? chunks(list, 18, draw)
        : empty('本次未收录匹配日程', '试试公司简称或换一个月份。', 'calendar-reset')),
    side + coverageBox(),
  );
}
function schedule(rows) {
  const planned = rows
    .flatMap((e) => calendarDates(e).map(([d, t]) => ({ d, t, e })))
    .filter((x) => x.d >= info.today)
    .sort((a, b) => a.d.localeCompare(b.d));
  if (!planned.length) return '';
  return `<section class="card sidecard"><div class="panel-title"><h2>公告日程</h2>${sublink('全部日程', 'tracks?scope=calendar')}</div>${planned
    .slice(0, 6)
    .map(
      ({ d, t, e }) =>
        `<button data-item="${esc(e.id)}" class="agenda"><time>${d}</time><b>${esc(orgs[e.org].name)}</b>${esc(t)}</button>`,
    )
    .join('')}<p class="quiet">以公告所列安排为准，计划日期不代表已实施。</p></section>`;
}
const earlierRound = (e) => e.funding?.reported?.slice(0, 4) < e.date.slice(0, 4);
const investmentViews = [
  ['invest', '全部披露', (e) => e.kind === '基金下投'],
  ['contribution', '投资方金额', (e) => !!e.funding?.contribution],
  ['rounds', '整轮或项目金额', (e) => !!e.funding?.amount],
  ['prior', '往年已报道', earlierRound],
  ['current', '剔除已知往期', (e) => e.kind === '基金下投' && !earlierRound(e)],
];
function investmentSummary(e, detail = false) {
  const f = e.funding;
  if (!f) return '';
  const prior = earlierRound(e);
  const description = prior ? '往年已报道' : '同轮报道日';
  const values = [
    ['投资方', f.investor],
    [f.round, f.role],
    ['整轮或项目金额', f.amount || '未列明'],
    ['投资方金额', f.contribution || '未列明'],
  ];
  if (detail && f.reported) values.push([description, f.reported]);
  return `<div class="investment-summary${detail ? ' is-detail' : ''}">${values.map(([title, value]) => `<div><small>${esc(title)}</small><strong>${esc(value)}</strong></div>`).join('')}</div>${prior && !detail ? `<p class="earlier">同轮融资在 ${esc(f.reported)} 已有报道，按机构本次发布日期归档。</p>` : ''}`;
}
function trackCard(group) {
  const e = group[0],
    oldest = group.at(-1);
  const stage = e.stage && e.stage.length <= 15 ? e.stage : e.kind;
  const method = group.find((x) => x.method)?.method;
  const where = e.ticker || orgs[e.org].code || '';
  const latestDate = e.date === oldest.date ? e.date : oldest.date + ' 至 ' + e.date;
  return `<article class="track"><div class="meta">${label(stage, /终止|退回/.test(stage) ? 'state' : 'listed')}${method ? label(method, 'deal') : ''}<span class="code">${esc(where)}</span><span class="quiet ml">${latestDate}</span></div>
 <button class="headline" data-item="${esc(e.id)}">${esc(e.service && !namedStory(e) ? headline(e) : titleOf(e))}</button>
 <p>${esc(e.service ? synopsis(e) : e.title)}</p>
 ${investmentViews.some(([key]) => key === state.level) || state.level === 'matched' ? investmentSummary(e) : ''}
 ${state.scope === 'projects' || state.scope === 'portfolio' ? projectLinks(group) : ''}
 <div class="trackfoot"><div class="markers" aria-hidden="true">${group
   .slice(0, 10)
   .map(() => '<i></i>')
   .join(
     '',
   )}</div><button class="smalllink ml" data-item="${esc(e.id)}">${group.length > 1 ? '查看 ' + group.length + ' 条进展' : '查看公开披露'}${icon('right')}</button></div></article>`;
}
const isRegulatory = (e) => /^(?:监管立案|监管措施|监管整改|行政处罚告知|行政处罚决定)$/.test(e.kind);
const isLegal = (e) =>
  !isRegulatory(e) &&
  (/司法处置与冻结|诉讼|仲裁|破产重整|破产清算|重整与清算招募|资产预处置/.test(e.kind) ||
    /重整|司法拍卖/.test(e.story || ''));
const equityOffering = (e) =>
  e.tags.includes('pe') &&
  ['定增获配', '发行前股东', '间接持股结构', '基金出资结构', '基石投资结构', '关联企业股权结构'].includes(
    e.kind,
  );
const projectEvent = (e) =>
  equityOffering(e) ||
  Boolean(e.reportId) ||
  (!e.shares &&
    (e.ticker?.endsWith('.NQ') ||
      fundsOf(e).length > 0 ||
      [
        '基金下投',
        '基金投资汇总',
        '机构领投',
        '指数调整',
        '港股通调整',
        '被投企业融资',
        '融资线索',
        '基金认缴',
        '先投后股',
        '投后动态',
        '基金实缴',
        '基金设立',
        '股权签约',
      ].includes(e.kind)));
function projectLinks(group) {
  const refs = new Map(group.flatMap(fundsOf).map((f) => [f.number, f]));
  if (!refs.size) return '';
  return `<div class="project-links">${[...refs.values()].map((f) => `<button data-org="${esc(f.manager)}" title="${esc(f.name)}">${esc(f.number)}　${esc(orgs[f.manager].name)} ${icon('right')}</button>`).join('')}</div>`;
}
function projectView(all, opts) {
  const projectStories = new Set(
    all
      .filter(projectEvent)
      .map((e) => e.story)
      .filter(Boolean),
  );
  const data = all.filter(
    (e) =>
      projectEvent(e) || (['产品备案', '陕西关联备案'].includes(e.kind) && projectStories.has(e.story)),
  );
  const choices = [
    ['', '全部关联', () => true],
    ['invest', '投资披露', (e) => e.kind === '基金下投'],
    ['matched', '其中关联产品', (e) => e.kind === '基金下投' && fundsOf(e).length],
    ['later', '投后融资', (e) => e.kind === '被投企业融资'],
    ['after', '投后动态', (e) => e.kind === '投后动态'],
    [
      'fund',
      '设立与出资',
      (e) =>
        ['基金设立', '基金认缴', '基金实缴', '产品备案', '陕西关联备案', '基金备案进展'].includes(e.kind),
    ],
    ['flow', '全流通申请', (e) => e.kind === '境外上市全流通'],
    ['swap', '并购换股', (e) => e.participants?.some((f) => f.consideration)],
    ['transfer', '权益转让', (e) => e.product && ['股权转让', '产权交易', '并购重组'].includes(e.kind)],
    ['reports', '报告附注', (e) => e.reportId],
    ['holders', '上市公司持有基金', (e) => e.kind === '上市公司持有基金'],
    ['releases', '解禁与减持', (e) => ['限售解禁', '股东自愿不减持承诺', '减持'].includes(e.kind)],
    ['leads', '融资线索', (e) => e.kind === '融资线索'],
  ];
  const placement = (e) => e.ticker?.endsWith('.NQ') || ['申购报价', '认购意向'].includes(e.kind);
  const classified = [
    ...choices.slice(1),
    ['listed', '发行与持股结构', equityOffering],
    ['placement', '发行认购', placement],
  ];
  choices.push(['other', '其他关联', (e) => !classified.some(([, , test]) => test(e))]);
  choices.push(...classified.slice(-2));
  const s = state;
  const investmentView = investmentViews.find(([key]) => key === s.level);
  const selected = investmentView || choices.find((x) => x[0] === s.level) || choices[0];
  const managers = [
    ...new Set(
      data.flatMap((e) =>
        actors(e).filter(
          (k) =>
            orgs[k].kind === 'pe' ||
            (orgs[k].kind === 'sec' && (placement(e) || fundsOf(e).some((f) => f.manager === k))) ||
            k.startsWith('regional') ||
            k === 'casstar',
        ),
      ),
    ),
  ]
    .map((k) => [k, orgs[k].name])
    .sort((a, b) => a[1].localeCompare(b[1], 'zh-CN'));
  const subset = data.filter(
    (e) =>
      (!s.month || e.date.startsWith(s.month)) &&
      (!s.manager || actors(e).includes(s.manager)) &&
      matchesEvent(e, s.text),
  );
  const rows = subset.filter(selected[2]);
  const groups = new Map();
  for (const e of rows) {
    const key = e.story || e.id;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(e);
  }
  lastContent = rows;
  viewType = 'events';
  const issues = subset.filter(placement);
  const companies = new Set(issues.map((r) => r.ticker));
  const paid = issues.filter((r) => r.kind === '基金下投' && paymentSummary(r));
  const capital = subset.filter(equityOffering);
  const allotments = capital.filter((e) => e.kind === '定增获配');
  const activeTile = investmentView ? 'invest' : selected[0];
  const investments = investmentView
    ? `<div role="group" class="investment-tabs" aria-label="下投金额与年份">${investmentViews.map(([key, name, test]) => `<a href="${esc(target({ level: key }))}" ${s.level === key ? 'aria-current="true"' : ''}>${name} <b>${fmt(subset.filter(test).length)}</b></a>`).join('')}</div><p class="placement-note">按披露日收录，剔除往年报道后仍需核实付款日期。金额可能是概数或多方合计，同一笔融资可同时列出两种金额。</p>`
    : '';
  const card = `<div class="project-filters project-types">${choices
    .slice(0, -2)
    .map(
      ([key, title, test]) =>
        `<a href="${esc(target({ level: key }))}" ${activeTile === key ? 'aria-current="true"' : ''}><span>${title}</span><b>${fmt(subset.filter(test).length)}</b></a>`,
    )
    .join('')}
   <a class="placements" href="${esc(target({ level: 'placement' }))}" ${selected[0] === 'placement' ? 'aria-current="true"' : ''}><strong>发行认购</strong><span>${companies.size} 家企业　${issues.length} 条披露　${paid.length} 轮实投</span>${icon('right')}</a>
   <a class="placements" href="${esc(target({ level: 'listed' }))}" ${selected[0] === 'listed' ? 'aria-current="true"' : ''}><strong>发行与持股结构</strong><span>${allotments.length} 条定增获配　${capital.length - allotments.length} 条股权结构披露</span>${icon('right')}</a></div>`;
  const dates = Object.keys(info.months);
  const controls = `<div class="filter project-select">${selection('month', dates, '所有月份', s.month)}${selection('manager', managers, '机构', s.manager)}${resultCount(rows.length)}</div>`;
  const side = `<section class="card sidecard"><h2>如何看下投</h2><p class="muted">以机构、企业和公开报道的披露日归档。同轮有多家机构共同投资，仍记一条。</p>
    <p class="muted">${sublink('按轮次、金额和往年报道筛选', 'tracks?scope=projects&level=invest')}</p>
    <p class="muted">部分机构只公布阶段合计，金额与逐项明细有重合。${sublink('查看机构投资汇总', 'feed?ch=pe&kind=基金投资汇总&range=all')}</p>
    <p class="muted">“其中关联产品”是能用产品名称对应中基协公示的投资披露，详情中标出全称或简称。点基金编号可查看管理人档案。</p>
    <p class="muted">设立与出资涵盖基金备案、认缴和实缴。并购换股单列原股东取得的股份和现金对价。报告附注按来源筛选，与各业务分类有重合。各项不宜相加，整轮融资额也不能分摊给单个投资人。</p>${sublink('查看月度统计', 'history?level=year')}</section>`;
  const issueNote =
    s.level === 'placement'
      ? `<p class="placement-note">汇总陕西挂牌企业融资、陕西基金异地认购与持股、上市公司申购报价。仅将认购结果确认的出资计入实投，同轮多只基金合并计一次。计划、终止和原有持股单列。</p>`
      : s.level === 'listed'
        ? `<p class="placement-note">股权私募定增获配合计 ${allocationCash(allotments)} 元。发行前持股、合伙人出资比例和间接持股单列。</p>`
        : s.level === 'holders'
          ? '<p class="placement-note">这里列的是上市公司持有的基金份额。按报告披露日期归档，期末账面价值会随估值变化，不计入基金新增下投。<a href="#tracks?scope=portfolio">反向查看基金持有的上市公司股票</a></p>'
          : s.level === 'releases'
            ? '<p class="placement-note">解禁只说明股份可流通。减持数量和成交额取自结果公告，未减持、承诺不减持均单独说明。股东名册所列余额见<a href="#tracks?scope=portfolio">持股与获配</a>。</p>'
            : '';
  const listing = rows.length
    ? chunks([...groups.values()], 12, (items) => items.map(trackCard).join(''))
    : empty('未找到符合条件的项目', '可以按被投企业、管理人或基金编号搜索。', 'projects-reset');
  return plate(
    tablist(opts, 'projects', 'track') + card + controls + investments + issueNote + listing,
    side + coverageBox(),
  );
}
function allocationCash(rows) {
  const cents = rows.reduce((sum, r) => sum + Number(r.allocation.replace('.', '')), 0);
  return (cents / 100).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function portfolioView(all, opts) {
  const data = all.filter((e) => e.shares && positionKey(e.kind));
  const types = { '': '全部记录', ...positionTypes };
  const level = Object.hasOwn(types, state.level) ? state.level : '';
  const managers = [...new Set(data.map((e) => e.org))]
    .map((k) => [k, orgs[k].name])
    .sort((a, b) => a[1].localeCompare(b[1], 'zh-CN'));
  const subset = data.filter(
    (e) =>
      (!state.manager || state.manager === e.org) &&
      (!state.month || e.date.startsWith(state.month)) &&
      matchesEvent(e, state.text),
  );
  const rows = level ? subset.filter((e) => e.kind === types[level]) : subset;
  const groups = new Map();
  for (const e of rows) {
    const key = e.story || e.id;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(e);
  }
  lastContent = rows;
  viewType = 'events';
  const menu = `<div class="project-filters position-tabs">${Object.entries(types)
    .map(
      ([k, title]) =>
        `<a href="${esc(target({ level: k }))}" ${k === level ? 'aria-current="true"' : ''}><span>${title}</span><b>${fmt(k ? subset.filter((r) => r.kind === title).length : subset.length)}</b></a>`,
    )
    .join('')}</div>`;
  const controls = `<div class="filter project-select">${selection('month', Object.keys(info.months), '披露月份', state.month)}${selection('manager', managers, '管理人', state.manager)}${resultCount(rows.length)}</div>`;
  const money = Object.entries(positionTypes)
    .filter(([group]) => ['allocation', 'offline'].includes(group))
    .map(([k, title]) => {
      const detail = rows.filter((e) => e.kind === title);
      if (!detail.length) return '';
      const companyCount = new Set(detail.map((e) => e.ticker)).size;
      const fundCount = new Set(detail.map((e) => e.product.number)).size;
      return `<a href="${esc(target({ level: k }))}" class="position-value"><span>${title} · ${companyCount} 家发行人 · ${fundCount} 只产品</span><b>${allocationCash(detail)} <small>元</small></b></a>`;
    })
    .join('');
  const listing = rows.length
    ? chunks([...groups.values()], 12, (items) => items.map(trackCard).join(''))
    : empty('没有符合条件的持股或获配记录', '可按公司、产品编号或管理人查询。', 'portfolio-reset');
  const side = `<section class="card sidecard"><h2>如何看持股与获配</h2><p class="muted">持股数按期末或名册日列示，多个时点不能相加。管理人、月份和搜索条件同时作用于明细和金额。</p><p class="muted">获配金额仅汇总已核对的发行结果。新股网下获配逐笔核对初配表、发行价格和网下弃购情况。申购报价和原有持股另列。</p><p>${sublink('证券私募备案与托管', 'custody')}</p><p>${sublink('股权私募发行与持股结构', 'tracks?scope=projects&level=listed')}</p></section>`;
  return plate(
    tablist(opts, 'portfolio', 'track') +
      menu +
      controls +
      (money ? `<div class="position-cash">${money}</div>` : '') +
      listing,
    side + coverageBox(),
  );
}
async function tracksPage() {
  const reading = serial;
  const all = bidView(state) ? await bidList() : await monthly();
  if (reading !== serial) return '';
  const map = new Map();
  for (const e of all) {
    if (
      (state.scope === 'bid' && e.tags.includes('tender')) ||
      (state.scope === 'equityTransfer' && e.kind === '产权交易') ||
      (state.scope === 'oversight' && isRegulatory(e)) ||
      (state.scope === 'legal' && isLegal(e)) ||
      (state.scope === 'incentives' && e.kind === '股权激励')
    ) {
      const key = e.story || e.id;
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(e);
      continue;
    }
    if (
      !e.story ||
      !(
        e.steps ||
        e.participants ||
        e.method ||
        e.ticker ||
        e.kind === '基金下投' ||
        ((e.tags.includes('deal') || isLegal(e)) && e.level === '原文核读')
      )
    )
      continue;
    if (!map.has(e.story)) map.set(e.story, []);
    map.get(e.story).push(e);
  }
  const groups = [...map.values()];
  const opts = {
    any: '全部事项',
    calendar: '公告日程',
    deal: '并购重组',
    shares: '股份支付',
    bid: '证券招标',
    equityTransfer: '产权交易',
    pe: '私募动态',
    projects: '基金与项目',
    portfolio: '持股与获配',
    report: '业绩分红',
    incentives: '股权激励',
    legal: '司法与重整',
    oversight: '监管进展',
  };
  if (state.scope === 'calendar') return calendarView(all, opts);
  if (state.scope === 'projects') return projectView(all, opts);
  if (state.scope === 'portfolio') return portfolioView(all, opts);
  const selected = groups.filter((g) => {
    if (state.text && !g.some((e) => matchesEvent(e, state.text))) return false;
    switch (state.scope) {
      case 'deal':
        return g.some((e) => e.tags.includes('deal') && e.kind !== '产权交易');
      case 'shares':
        return g.some((e) => /股份/.test(e.method || ''));
      case 'incentives':
        return g.some((e) => e.kind === '股权激励');
      case 'bid':
        return g.some((e) => e.tags.includes('tender'));
      case 'equityTransfer':
        return g.some((e) => e.kind === '产权交易');
      case 'pe':
        return g.some((e) => e.tags.includes('sec') || e.tags.includes('pe'));
      case 'legal':
        return g.some(isLegal);
      case 'oversight':
        return g.some(isRegulatory);
      case 'report':
        return g.some((e) =>
          ['定期报告', '业绩公告', '业绩预告', '业绩快报', '分红方案', '权益分派'].includes(e.kind),
        );
      case 'closed':
        return /终止/.test(g[0].stage || '');
      default:
        return true;
    }
  });
  lastContent = selected.flat();
  viewType = 'events';
  const list = selected.length
    ? chunks(selected, 12, (items) => items.map(trackCard).join(''))
    : empty('未找到符合条件的事项', '可搜索机构、标的企业或股票代码。');
  return plate(
    tablist(opts, state.scope || 'any', 'track') +
      `<div class="filter trackfilter"><b>${selected.length} 项业务</b><span class="muted">按最近披露排序</span><span class="ml">${exportButton()}</span></div>` +
      (state.scope === 'incentives'
        ? '<div class="notice">按公司和计划归并股票期权、限制性股票及员工持股。草案、实际登记和上市安排分别标注，同一批股份不宜跨阶段相加。<a href="#feed?ch=listed&kind=股权激励&range=all">逐条查看公告</a></div>'
        : state.scope === 'oversight'
          ? '<div class="notice">立案、监管措施、事先告知、正式决定与整改分列。公司公告与同一监管文书合并保留两处来源。<a href="#feed?ch=risk&range=all">全部司法与监管记录</a></div>'
          : state.scope === 'legal'
            ? '<div class="notice">按当事主体、案件和具体标的核对，包含解除、撤回和结案。股东的司法事项与公司自身的案件分列。<a href="#feed?ch=listed&range=all&kind=诉讼仲裁">全部诉讼仲裁公告</a>　<a href="#feed?ch=listed&range=all&kind=司法处置与冻结">司法处置与冻结</a></div>'
            : '') +
      list,
    schedule(all) +
      '<section class="card sidecard"><h2>归并口径</h2><p class="muted" style="margin-top:12px">同一标的、同一笔交易或同一申请按时间串联。业绩和分红按证券代码及报告期分别串联。单次披露的重点项目也在这里保留。阶段只反映所列来源的披露时点。</p></section>' +
      coverageBox(),
  );
}
function runDetails(run, passed, total) {
  const elapsed = Math.round(run.seconds);
  const measured = [
    ['采集与校验', Math.floor(elapsed / 60) + ' 分 ' + (elapsed % 60) + ' 秒'],
    ['云端内存峰值', run.rssMiB + ' MiB'],
    ...(run.siteBytes ? [['网站总大小', (run.siteBytes / 1048576).toFixed(2) + ' MiB']] : []),
    ['完整读到的来源', passed + ' / ' + total],
  ];
  const amount = run.siteBytes
    ? `网站中数据文件占 ${(run.dataBytes / 1048576).toFixed(2)} MiB。各月动态和公告目录文件${run.monthlyDelta ? (run.monthlyDelta > 0 ? '净增' : '净减') + fmt(Math.abs(run.monthlyDelta)) + ' 字节' : '大小未变'}。`
    : '';
  return `<div class="run-metrics">${measured.map(([term, value]) => `<div><span>${term}</span><b>${value}</b></div>`).join('')}</div>
     <p>${run.mode === 'history' ? '历史重查' : '增量更新'} · ${esc(run.at.slice(0, 16).replace('T', ' '))} 北京时间　${run.run ? external(repo + '/actions/runs/' + run.run, '查看部署耗时' + icon('up'), 'smalllink') : ''}</p>
     <p class="quiet">${amount}云端内存按采集进程及其子进程的 RSS 采样。用时不含排队、安装依赖和部署。浏览器按需加载。</p>`;
}
function sourcePage() {
  const all = info.reports,
    failed = all.filter((x) => x.done < x.total);
  const runtime = info.runs?.[0];
  const reading = info.reading?.listed;
  const pending = reading?.['公告标题'] || 0;
  const ledger = reading
    ? `<div class="memo card"><h2>公告正文覆盖</h2>
  <p>原文目录共 ${fmt(info.stats.docs)} 份。上市公司名下收录 ${fmt(Object.values(reading).reduce((x, y) => x + y, 0))} 条业务动态，同一项业务可能引用多份文件。</p>
  <p>${Object.entries(reading)
    .map(([name, n]) => esc(name) + ' ' + fmt(n) + ' 条')
    .join('　')}</p>
  <p>${
    pending
      ? '有 ' +
        fmt(pending) +
        ' 条仅有标题。' +
        Object.entries(info.reading.unresolved)
          .map(([label, n]) => esc(label) + ' ' + fmt(n) + ' 条')
          .join('，') +
        '。<a href="#feed?ch=listed&range=all&level=公告标题">查询待核</a>'
      : '当前已收录的动态没有仅凭公告标题展示的条目。'
  } 全部附件和例行会议文件仍可在<a href="#docs?range=all">公告原文</a>检索。</p>
  <p>正文摘录来自程序对段落、表格、日期栏的提取，详情可点到 PDF 对应页。逐页核读、公开报道和公示字段分别标注。</p></div>`
    : '';
  const log = runtime
    ? `<div class="memo card runlog"><h2>更新与补查</h2>
  <p>${external('https://github.com/refrain97/shaanxi-institutions/actions/workflows/publish.yml', 'GitHub 云端更新' + icon('up'), 'smalllink')} 由维护者发起，尚未定时运行。每次采集会补查失败项，保留上次可用记录。</p>
  ${runDetails(runtime, all.length - failed.length, all.length)}
  <p>新增公告 ${runtime.newDocs} 条，动态净变动 ${runtime.netEvents} 条。补查 ${runtime.retried} 项，补回 ${runtime.recovered} 项，仍有 ${failed.length} 个来源待补查。</p>
  <details><summary>最近 ${info.runs.length} 次采集记录</summary>${info.runs.map((r) => `<p>${esc(r.at.slice(0, 16).replace('T', ' '))}　${r.mode === 'history' ? '历史复查' : '增量更新'}　${r.seconds} 秒　${r.rssMiB} MiB　${r.run ? external('https://github.com/refrain97/shaanxi-institutions/actions/runs/' + r.run, '运行记录' + icon('up'), 'smalllink') : ''}</p>`).join('')}</details></div>`
    : '';
  const intro =
    log +
    ledger +
    `<div class="memo card"><h2>如何阅读这些数据</h2><p>上市公司以交易所或巨潮资讯的披露日为准，未经筛选的标题收录在<a href="#docs" style="color:var(--accent)">公告原文</a>。私募备案、变更申请和公示观察分别按备案日、提交日和观察日归档。页面中的金额、计划、审议和实施阶段以对应资料为准。</p>
 <p>“原文核读”“前哨核读”“往期核读”分别来自本次原文复核、历史公告前哨及此前公开稿。“公示字段”取自来源结构化记录。“公告标题”仅核对题名。“官方目录”和“历史目录”按来源栏目归档，有可核对的原文时补充交易条款和项目进度。数据可能延迟，来源异常时保留上次结果。协会公示不代表对投资能力、合规情况或资产安全的保证。</p>
 <p>机构名录包含陕西证监局辖区和历期核实的关联公司、在陕注册或办公的管理人及单列的关联机构。国企名录和省级上市后备 A 档以历次公开资料为基础，动态覆盖以本页列出的栏目为限。跨栏目事项只在总览计一次。</p>
 <p><a href="#morning">晨报</a>和<a href="#morning?scope=week">周报</a>汇总期内的重点业务。同一企业可展开多个项目。阶段依公开文件判断，跟进建议仅供核实需求。提议、筹划和到期线索列入潜在，已获审议通过或正在实施的项目列入进行中。本轮备案、交割、终止或参与时间已过的事项列入已结束。报名、领标、递交和公示按不同时间点展示。公开转载以原公告及后续更正为准。</p>
 <p><a href="#opportunities?kind=debt&amp;level=maturity">债券到期</a>取自上海清算所部分流通要素公告和上交所部分债券资料。按发行人全称和代码核对，覆盖受公开目录、可读字段和地域识别限制。按原发行额和约定到期日展示，实际偿还须结合回售、赎回和兑付公告。未推断再融资意愿、选聘计划或承销商。</p>
 <p><a href="#opportunities?kind=debt&amp;level=underwriting">债券承办</a>按上交所陕西项目的最新更新日归年，另列受理日。阶段仅指审核进度，金额为拟发行额。承销商和计划管理人按交易所公开名称列出，多家机构的分工以募集说明书等原文为准。</p>
 <p>联系安排仅保存在当前浏览器，清除站点数据后会丢失。到期后在晨报和<a href="#opportunities?scope=mine">我的跟进</a>查看。网站关闭时不发送通知。</p>
 <p>历史从 2026 年 1 月 1 日起收录。基金下投指具体投资或领投披露，按所列来源的发布日期整理，品牌投资不等同于某一只基金出资。被投企业新一轮融资、投后活动另列。股权创投另查在陕券商私募子公司的产品公示。其他含陕西地名或披露陕西机构出资的合伙企业按“陕西关联备案”单列。证券私募不公开披露的仓位和交易不在统计范围内。可在<a href="#history?level=year">月度统计</a>按月核对。</p>
 <p><a href="#docs?level=mentions&range=all">公告中查基金</a>按基金全称检索已复核的重点公告，保留物理页码。检索范围和日期标在页面内。只出现产品全称的记录不计入投资。</p>
 <p><a href="#tracks?scope=portfolio">持股与获配</a>为单独核读的公开样本，含陕西关联管理人对省外上市公司的投资。产品名、管理人及编号核对协会公示。每只产品在同一家公司同一时点只记一次，股东名册不用于推算交易日。新股网下获配、定增获配、资管计划持股单列。仅参与报价或申购的产品不计获配。这部分随原文复核补充。</p>
 <p><a href="#tracks?scope=projects">基金与项目</a>对照协会公示、公司公告和公开报道。按简称匹配时保留原称。融资协议、增资前股东、交割后股权分别标记，股权比例只反映所注明时点。只有数据库或栏目线索、尚无法核实具体投资角色的项目单列为融资线索。</p>
 <p><a href="#custody">证券私募托管</a>按备案日和产品编号汇总，托管关系取自产品公示。数量不代表受托资产规模，也不反映交易席位和开户情况。</p>
 <p>页码指 PDF 文件页。旧文综合多份披露时，标注为“末次引用披露日”的条目按其中较晚的披露日期排列。更新由维护者在 GitHub 发起。</p>
 <div class="row" style="gap:16px;flex-wrap:wrap">${external(repo + '/actions/workflows/publish.yml', '维护者更新入口' + icon('up'), 'smalllink')}${external(repo, '项目说明' + icon('up'), 'smalllink')}</div></div>`;
  return (
    intro +
    '<div class="coverage">' +
    [...all]
      .sort((a, b) => Number(b.done < b.total) - Number(a.done < a.total))
      .map((x) => {
        const partial = x.done < x.total;
        const reason = (x.note || '').replace(
          /(ConnectionError|ProxyError|SSLError|ReadTimeout|ConnectTimeout|HTTPError|ChunkedEncodingError)$/,
          '本次连接未完成。',
        );
        const fallback = {
          陕西公共资源交易平台: ['查看全国平台汇集的陕西项目', 'feed?range=all&ch=tender'],
          市国资委: ['查看西安国资专题记录', 'feed?range=all&q=西安市国资委'],
          省国资委: ['查看陕西国企和集团披露', 'feed?range=all&ch=state'],
          '中科创星 · 机构资讯': ['查看其他来源收录的中科创星项目', 'tracks?scope=projects&q=中科创星'],
        };
        const last =
          partial && x.lastSuccess
            ? '上次完整读取于 ' + esc(x.lastSuccess.slice(0, 16).replace('T', ' ')) + '。'
            : '';
        const status =
          x.total === 1
            ? x.done
              ? '已读取'
              : '待补查'
            : x.done + ' / ' + x.total + (partial ? ' · 需补查' : '');
        return `<section class="report card"><div class="head"><h3>${esc(x.name)}</h3>${label(status, partial ? 'deal' : 'listed')}</div><p>${esc(reason)}</p>${partial && fallback[x.name] ? sublink(...fallback[x.name]) : ''}${x.retried ? `<p class="quiet">本轮补查 ${x.retried} 项，恢复 ${x.recovered} 项。${partial && x.misses ? '连续 ' + x.misses + ' 轮未读全。' : ''}</p>` : ''}${last ? '<p class="quiet">' + last + '</p>' : ''}${x.missing?.length ? '<details><summary>查看待核档案</summary>' + x.missing.map((k) => (orgs[k] ? `<button data-org="${esc(k)}">${esc(orgs[k].name)} · ${esc(k)}</button>` : esc(k))).join('<br>') + '</details>' : ''}<div class="foot"><span class="quiet">${x.time.slice(0, 16).replace('T', ' ')} 北京时间</span>${external(x.url, '来源入口' + icon('up'), 'smalllink')}</div></section>`;
      })
      .join('') +
    '</div>'
  );
}
function facts(rows) {
  return rows.some((x) => x[1])
    ? '<dl class="facts">' +
        rows
          .filter((x) => x[1])
          .map(([k, v]) => '<div><dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd></div>')
          .join('') +
        '</dl>'
    : '';
}
function line(rows, active = '') {
  return (
    '<div class="storyline">' +
    rows
      .map(
        (e) =>
          `<button data-item="${esc(e.id)}" class="${active === e.id ? 'current' : ''}"><small>${e.date}　${esc(e.stage && e.stage.length <= 20 ? e.stage : e.kind)}</small>${esc(e.title)}</button>`,
      )
      .join('') +
    '</div>'
  );
}
function citation(url, title, more) {
  const page = more?.match(/第\s*([1-9]\d*)(?:\s*[–—、,，-]\s*\d+)?\s*页/);
  const anchor = page && /\.pdf$/i.test(url) ? '#page=' + page[1] : '';
  return external(
    url + anchor,
    icon('article') +
      '<div class="eventmain">' +
      esc(title) +
      '<span>' +
      esc(more) +
      '</span></div>' +
      icon('up'),
    'source-link',
  );
}
function modalTop(title, more = '') {
  return `<div class="drawer-top"><div class="row">${savedFocus ? '<button class="ico" data-action="back" aria-label="返回">' + icon('left') + '</button>' : ''}${title}</div><div class="row">${more}<button class="ico" data-action="copy" title="复制链接" aria-label="复制链接">${icon('link')}</button><button class="ico" data-action="close" aria-label="关闭">${icon('close')}</button></div></div>`;
}
function considerationText(t) {
  const amount = (fen) => (fen / 1000000).toLocaleString('zh-CN', { maximumFractionDigits: 6 }) + ' 万元';
  const cash = t.cashFen ? '现金对价 ' + amount(t.cashFen) : '无现金对价';
  return `${cash}，首期股份对价 ${amount(t.stockFen)}。按每股 ${(t.priceFen / 100).toFixed(2)} 元折为 ${fmt(t.firstShares)} 股，见第 ${t.sharePage} 页。`;
}
function fundPeers(e, events, number, compact = false) {
  const other = events.filter(
    (r) =>
      r.id !== e.id && (!e.story || r.story !== e.story) && fundsOf(r).some((f) => f.number === number),
  );
  if (!other.length) return '';
  const label = `同一基金的其他公开记录 · ${other.length} 条`;
  if (!compact && other.length <= 3) return `<p class="quiet">${label}</p>${line(other)}`;
  return `<details class="fund-peers" data-number="${esc(number)}"><summary>${label}</summary>${line(other)}</details>`;
}
function relationship(e, events) {
  if (e.participants) {
    return `<section class="relationship round"><h3>${esc(e.target)} · 关联基金</h3>
   ${e.participants
     .map((f) => {
       const filing = events.find((r) => r.number === f.number);
       return `<div><b>${esc(f.name)}</b>
       <span>${esc(f.role)}　${f.page && !f.pct ? `第 ${f.page} 页` : f.reportPage ? `第 ${f.reportPage} 页` : f.applicationShares ? `申请 <strong>${fmt(f.applicationShares)} 股</strong> · 附件第 ${f.sequence} 项` : f.pct ? `<strong>${esc(f.pct)}</strong> · 第 ${f.page} 页` : f.name === f.citedName ? '原文列出全称' : '原文简称　' + esc(f.citedName)}</span>
       ${f.subscription ? `<span>${esc(paymentText(f.subscription))}</span>` : ''}
       ${f.consideration ? `<span>${esc(considerationText(f.consideration))}</span>` : ''}
       <button class="rel-org" data-org="${esc(f.manager)}">${esc(orgs[f.manager].name)} ${icon('right')}</button>
       ${filing ? `<button class="smalllink to-filing" data-item="${esc(filing.id)}">${esc(f.number)}　${f.filed} 备案 ${icon('right')}</button>` : external(f.url, esc(f.number) + '　' + f.filed + ' 备案 ' + icon('up'), 'smalllink to-filing')}
       ${fundPeers(e, events, f.number, true)}</div>`;
     })
     .join('')}
   <p class="quiet">${e.ticker?.endsWith('.NQ') ? '股数及金额按所引公告逐只列示。方案和后续挂牌不重复计入认购结果。' : e.kind === '境外上市全流通' ? '股数取自备案通知书附件，按股东全称对应产品。不能据此推断投资日期、当前持仓或减持情况。' : e.kind === '限售解禁' ? '比例按本批解禁股份占公司总股本计算。解除限售不表示已卖出。' : e.kind === '关联方披露' ? '关联方名单用于识别关系。仅凭名单无法推断基金与上市公司之间有投资、持股或交易。' : e.participants.some((f) => f.reportPage) ? '合并范围以报告期末披露为准。投资成本按原报告列示，不推算各只基金的投资额。' : e.participants.some((f) => f.consideration) ? '比例为交易前持有标的公司的股份比例。列示的是收购对价，现金到账另需核实。换股数量不计入定增获配或新增投资。' : e.participants.some((f) => f.pct) ? '比例取自所标明的股权表，不代表当前持股或实缴出资。' : e.kind === '被投企业融资' ? '公示用于核对原投资方。未据此认定原投资方追加出资。' : '按报道中的基金名称与协会产品公示对应。简称匹配供查证，协会公示仅证明产品和管理人身份。'}</p></section>`;
  }
  const ref = e.product || (e.number && events.flatMap(fundsOf).find((f) => f.number === e.number));
  if (!ref) return e.number ? mentionLink(e.number, '在公告中查这只基金') : '';
  const filing = !e.number && events.find((r) => r.number === ref.number);
  const role = e.shares
    ? '上市公司'
    : e.kind === '基金认缴'
      ? '新增有限合伙人'
      : e.kind === '基金下投'
        ? '被投企业'
        : '关联企业';
  const holder = e.kind === '上市公司持有基金' && e.related?.[0];
  return `<section class="relationship"><h3>管理人、基金与${holder ? '份额持有人' : e.shares ? '上市公司' : '项目'}</h3>
  <button class="rel-org" data-org="${esc(ref.manager)}">${esc(orgs[ref.manager].name)} ${icon('right')}</button>
  <div><b>${esc(ref.name)}</b>${filing ? `<button class="smalllink to-filing" data-item="${esc(filing.id)}">${esc(ref.number)}　${esc(ref.filed)} 备案 ${icon('right')}</button>` : external(ref.url, esc(ref.number) + '　' + esc(ref.filed) + ' 备案 ' + icon('up'), 'smalllink to-filing')}</div>
  ${holder ? `<button class="rel-org" data-org="${esc(holder)}">${esc(orgs[holder].name)} · 份额持有人 ${icon('right')}</button>` : e.target && e.target !== ref.name ? `<div><b>${esc(e.target)}</b><span>${esc(e.productRole || role)} · ${esc(e.kind)} · ${e.date}</span></div>` : ''}
  ${mentionLink(ref.number, '在公告中查这只基金')}${fundPeers(e, events, ref.number)}</section>`;
}
function holdingTable(e, rows) {
  const entries = rows.filter((r) => r.recordDate).sort((a, b) => b.recordDate.localeCompare(a.recordDate));
  if (entries.length < 2) return '';
  return `<section class="holding-panel"><h3>${e.plan ? '资管计划历次持股披露' : '同一产品历次持股披露'}</h3>
   <div class="holding-line heading"><span>持股基准日</span><span>披露日</span><span>股数</span></div>
   ${entries.map((r) => `<button class="holding-line" data-item="${esc(r.id)}" aria-pressed="${r.id === e.id}"><time>${esc(r.recordDate)}</time><time>${esc(r.date)}</time><b>${fmt(r.shares)}</b></button>`).join('')}
   <p class="quiet">点日期可查原始出处。股东表有总持股和无限售条件持股两种口径，未披露的期间不补零。</p></section>`;
}
function paymentSummary(r) {
  if (r.subscription) return r.subscription;
  const payments = r.participants?.map((f) => f.subscription).filter(Boolean);
  if (!payments?.length) return null;
  return {
    quantity: payments.reduce((n, x) => n + x.quantity, 0),
    cashFen: payments.reduce((n, x) => n + x.cashFen, 0),
    priceFen: payments.every((x) => x.priceFen === payments[0].priceFen) ? payments[0].priceFen : null,
    count: payments.length,
  };
}
function paymentColumns(r) {
  const x = paymentSummary(r);
  if (!x) return ['', '', '', ''];
  return [
    x.count ? '实际缴款（' + x.count + ' 只合计）' : r.kind === '基金下投' ? '实际缴款' : '拟认购上限',
    x.quantity,
    x.priceFen ? (x.priceFen / 100).toFixed(2) : '',
    (x.cashFen / 100).toFixed(2),
  ];
}
function paymentText(x) {
  return `${fmt(x.quantity)} 股 · 每股 ${(x.priceFen / 100).toFixed(2)} 元 · ${(x.cashFen / 100).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} 元`;
}
function subscriptionFacts(e) {
  const x = paymentSummary(e);
  if (!x) return '';
  const paid = e.kind === '基金下投';
  const money = (fen) =>
    (fen / 100).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return facts([
    [paid ? '已缴款股数' : '拟认购股数上限', fmt(x.quantity) + ' 股'],
    [paid ? '每股认购价' : '每股拟认购价', x.priceFen ? money(x.priceFen) + ' 元' : '分产品列示'],
    [
      x.count ? x.count + ' 只合计认购款' : paid ? '实付认购款' : '拟认购金额上限',
      money(x.cashFen) + ' 元',
    ],
  ]);
}
// Compare like filing dates. All filings on that day count, even when the feed was filtered.
function filingHistory(e, events) {
  const totals = filingStats(e);
  if (!totals || orgs[e.org].kind !== 'sec') return null;
  const year = e.date.slice(0, 4);
  const name = custody(e);
  const pool = events.filter(
    (r) =>
      r.kind === '产品备案' &&
      orgs[r.org].kind === 'sec' &&
      r.date.startsWith(year) &&
      r.date <= e.date,
  );
  const manager = pool.filter((r) => r.org === e.org);
  const brokerOf = (r) => (filingStats(r) ? custody(r) : '托管人待核');
  const held = pool.filter((r) => brokerOf(r) === name);
  if (manager.length !== Number(totals[1]) || held.filter((r) => r.org === e.org).length !== Number(totals[2]))
    return null;
  const previous = manager
    .map((r) => r.date)
    .filter((d) => d < e.date)
    .sort()
    .pop();
  const sameDay = manager.filter((r) => r.date === e.date).length;
  const brokers = distribution(manager.map((r) => ({ custodian: brokerOf(r) })), custName)
    .map((r) => `${shortBroker(r.key)} ${r.items.length}\u00a0只`)
    .join('、');
  const broker = shortBroker(name);
  // The standard filing sentence already appears in the brief. Keep name changes and historical scope.
  const note = (e.body || '').replace(
    /^成立于 \d{4}-\d\d-\d\d，\d{4}-\d\d-\d\d 备案。公示托管人：[^。]+。\s*/,
    '',
  );
  const rows = [
    [
      '上次备案',
      previous
        ? `${cnDate(previous)}，距本次 ${(Date.parse(e.date) - Date.parse(previous)) / 86400000}\u00a0天`
        : '本库年内首次记录',
    ],
    ['同日备案', sameDay > 1 && `该管理人当日共备案 ${sameDay}\u00a0只`],
    ['托管分布', brokers],
    ['本库同期', `${broker}共托管 ${unique(held, byManager)}\u00a0家管理人的 ${held.length}\u00a0只新备案产品。`],
  ];
  const href = 'custody?level=products&year=' + year + '&broker=' + encodeURIComponent(name);
  return {
    note,
    link: sublink(esc(broker) + '全年托管', href),
    html: `<div class="label">年内备案与托管 · 截至 ${cnDate(e.date)}</div>` + facts(rows),
  };
}
function itemPage(e, events) {
  const o = orgs[e.org];
  const filing = filingHistory(e, events);
  const same = events.filter((r) => actors(r).includes(e.org) && r.id !== e.id);
  const story = e.story ? events.filter((r) => r.story === e.story) : [];
  const notes = events.filter((r) => r.reportId === e.id);
  const allocations = events.filter(
    (r) => r.ipo && r.ticker === e.org && r.links.some((l) => l[0] === e.links[0][0]),
  );
  const issueSource = e.ipo && events.find((r) => r.org === e.ticker && r.links[0][0] === e.links[0][0]);
  const parentReport = e.reportId && events.find((r) => r.id === e.reportId);
  const mentions = e.story ? same.filter((r) => r.alsoCovers === e.story) : [];
  const separate = e.alsoCovers ? same.find((r) => r.story === e.alsoCovers) : null;
  const related = same.filter(
    (r) =>
      !story.includes(r) &&
      !notes.includes(r) &&
      r !== parentReport &&
      !mentions.includes(r) &&
      r !== separate &&
      (!e.product || r.product?.number !== e.product.number),
  );
  let levels = {
    公告标题: '仅按披露原题筛选，尚未核读正文。',
    公开报道: e.service
      ? '本条按公开转载日期列示。部分链接可能要求验证，投标资格、时间与中标名单请以最新正式公告为准。'
      : '',
    正文摘录: e.briefPage
      ? '业务要点结合公告整理。页码链接指向核对起始页，下方保留原始资料。'
      : '自动提取自公告正文或表格。请对照所附原文页码核实金额、单位和适用期间。',
    历史目录: e.service
      ? '本条依据历史公告目录整理，机构、费率和截止时间以原文为准。'
      : '历史目录收录，详情及后续状态请对照来源。',
    官方目录: '来自机构公开栏目，所列业务进展以对应日期的原文为准。',
  };
  return (
    modalTop('动态详情', star('e:' + e.id)) +
    `<div class="details"><div class="meta">${e.service ? esc(e.source) : `<button class="orgname" data-org="${esc(e.org)}">${esc(o.name)}</button><span class="code">${esc(o.code || '')}</span>`}${label(e.service || e.kind, e.tags.includes('deal') ? 'deal' : o.kind)}</div>
 <h2 id="dialog-title">${esc(e.title)}</h2>
 <div class="row muted">${esc(e.dateType || '资料日期')} · ${e.date}　${esc(e.level)}</div>
 ${readingNote(e, filing)}
 ${Inbox.controls(e)}
 ${Partners.detail(e)}
 ${investmentSummary(e, true)}
 ${subscriptionFacts(e)}
 ${levels[e.level] ? '<p class="muted" style="margin-top:12px">' + levels[e.level] + '</p>' : ''}
 ${filing?.html || facts([['服务类别', e.service], ['关联事项', e.product ? '' : namedStory(e)], ['证券代码', e.ticker], ['披露阶段', e.stage], ['交易方式', e.method], ['产品编号', e.number], ['托管人', custody(e)], ['持股基准日', e.recordDate], [e.allocation ? '获配股数' : e.unrestricted ? '无限售条件股数' : '持股数', e.shares ? fmt(e.shares) + ' 股' : ''], ...(e.dates || []).map(([d, t]) => [d, t])])}
 ${e.related?.length ? '<div class="label">' + (e.shares ? '上市公司档案' : '关联机构') + '</div><div class="orglinks">' + e.related.map((k) => '<button class="btn" data-org="' + esc(k) + '">' + esc(orgs[k].name) + icon('right') + '</button>').join('') + '</div>' : ''}
 ${
   e.ipo
     ? facts([
         ['初配表序号', String(e.ipo.row)],
         ['每股发行价', (e.ipo.priceFen / 100).toFixed(2) + ' 元'],
         ['获配金额', Number(e.allocation).toLocaleString('zh-CN', { minimumFractionDigits: 2 }) + ' 元'],
         ['其中限售', Number.isInteger(e.ipo.restricted) ? fmt(e.ipo.restricted) + ' 股' : ''],
         ['无限售', Number.isInteger(e.ipo.tradable) ? fmt(e.ipo.tradable) + ' 股' : ''],
       ])
     : e.allocation
       ? facts([
           ['每股发行价', e.priceFen ? (e.priceFen / 100).toFixed(2) + ' 元' : ''],
           ['获配金额', allocationCash([e]) + ' 元'],
         ])
       : ''
 }
 ${issueSource ? `<button class="btn" data-item="${esc(issueSource.id)}">查看发行结果与其他产品${icon('right')}</button>` : ''}
 ${allocations.length ? '<div class="label">' + icon('article') + '已核对的网下获配 · ' + allocations.length + ' 只产品 · ' + fmt(allocations.reduce((a, r) => a + r.shares, 0)) + ' 股</div>' + line(allocations) : ''}
 ${e.shares ? holdingTable(e, story) : ''}
 ${notes.length ? '<div class="label">' + icon('article') + (notes.some((n) => fundsOf(n).length) ? '这份报告中的基金与项目' : '这份报告中的交易进展') + '</div>' + line(notes) : ''}
 ${parentReport ? `<button class="btn" data-item="${esc(parentReport.id)}">查看${esc(orgs[parentReport.org].name)}公告摘要${icon('right')}</button>` : ''}
 ${relationship(e, events)}
 ${story.length > 1 && !story.every((r) => r.recordDate) ? '<div class="label">' + icon('circle') + '同一事项进展 · ' + story.length + ' 条</div>' + line(story, e.id) : ''}
 ${mentions.length ? '<div class="label">其他事项中也涉及本案的披露</div>' + line(mentions) : ''}
 ${separate ? '<div class="label">相关事项 · 分开记录</div><button class="btn" data-item="' + esc(separate.id) + '">' + esc(e.alsoCovers) + icon('right') + '</button>' : ''}
 <div class="label">${icon('article')}原始资料</div>
 ${e.links.map(([u, t, p]) => citation(u, t || e.title, [new URL(u).hostname, p].filter(Boolean).join(' · '))).join('')}
 ${related.length ? '<div class="label">' + icon('circle') + '该主体其他动态</div>' + line(related.slice(0, 6)) : ''}
 <button class="btn" data-org="${esc(e.org)}">查看主体档案${icon('right')}</button></div>`
  );
}
function profilePage(key, events) {
  const o = orgs[key];
  const items = events.filter((e) => actors(e).includes(key));
  const products = items.filter((e) => ['产品备案', '陕西关联备案'].includes(e.kind) && e.org === key);
  const deals = items.filter((e) => fundsOf(e).some((f) => f.manager === key));
  const app = o.application;
  const fd = Object.entries(
    products.reduce((x, e) => {
      const k = e.date.slice(0, 7);
      (x[k] ??= []).push(e);
      return x;
    }, {}),
  );
  const code = o.code || o.alias || '';
  const title = key.startsWith('regional') ? '产品管理人' : o.kind === 'source' ? '资料来源' : '机构档案';
  return (
    modalTop(title) +
    `<div class="details"><div class="row">${label(pools[o.kind] || '专题', o.kind)}<span class="code">${esc(code)}</span></div><h2 id="dialog-title">${esc(o.name)}</h2>
 ${o.full ? '<p class="muted">' + esc(o.full) + '</p>' : ''}<div class="row" style="margin-top:16px">${star('o:' + key, true)}${o.kind === 'listed' ? '<button data-find-docs="' + esc(key) + '" class="btn">全部公告' + icon('right') + '</button>' : ''}</div>
 ${facts([
   ['收录口径', o.scope],
   ['名称索引', o.alias],
   ['资料时点', o.asof],
   ['登记时间', o.registered],
   ['说明', key.startsWith('member') || o.kind === 'source' ? o.note : ''],
   ['收录动态', items.length + ' 条'],
   ['产品备案', products.length ? '自 2026 年起收录 ' + products.length + ' 条' : ''],
   ['详情核对', o.detailAsOf],
 ])}
 ${o.stale ? '<p class="muted">历史名录留存，未计入现行机构数。' + esc(o.note || '本轮未确认符合当前区域口径。') + '</p>' : ''}
 ${o.note?.includes('404') ? citation('https://gs.amac.org.cn/amac-infodisc/res/pof/manager/index.html', '协会管理人公示检索', '可按登记编号 ' + o.code + ' 核对') : o.src ? citation(o.src, o.kind === 'sec' || o.kind === 'pe' ? '中基协管理人公示' : o.kind === 'ipo' ? '后备名录或项目资料' : '主体资料入口', new URL(o.src).hostname) : ''}
 ${
   app
     ? '<div class="label">最近一次变更申请</div>' +
       facts([
         ['提交时间', app.submitted],
         ['申请事项', app.what],
         ['公示状态', app.state],
         ['首次查见', app.seen],
       ]) +
       '<p class="quiet">以本次公示为准，不推断生效时间。</p>'
     : ''
 }
 ${o.kind==='listed' && info.version>=20?`<div class="orglinks"><a class="btn" href="${Partners.url({company:key})}">合作券商与出处 ${icon('right')}</a></div>`:''}
 ${o.kind === 'sec' ? `<div class="orglinks"><a class="btn" href="#custody?level=products&manager=${encodeURIComponent(key)}">按托管人查备案 ${icon('right')}</a></div>` : ''}
 ${deals.length ? '<div class="label">所管产品的项目披露</div>' + line(deals) + '<p class="quiet">被投企业的后续融资单列，不代表该产品继续出资。</p>' : ''}
 ${fd.length ? '<div class="label">备案月历</div>' + fd.map(([k, rows]) => '<details><summary style="cursor:pointer;padding:5px 0">' + k + '　' + rows.length + ' 条</summary>' + line(rows) + '</details>').join('') : ''}
 <div class="label">${icon('circle')}全部动态</div>
 ${items.length ? line(items) : '<p class="muted">本次收录范围内还没有可展示的动态。</p>'}</div>`
  );
}
async function details() {
  const drawer = $('#drawer'),
    i = ++modalSerial,
    s = state;
  if (!s.detail && !s.org) {
    if (drawer.open) drawer.close();
    drawer.replaceChildren();
    if (Workbench.title(s) || s.view === 'alerts' || (s.view === 'feed' && (s.range === '7' || Boards.isBoard() || bidView(s))))
      for (const key of cache.keys()) if (key.startsWith('events-')) cache.delete(key);
    return;
  }
  drawer.innerHTML = modalTop('读取档案') + busy();
  if (!drawer.open) drawer.showModal();
  try {
    const bids = bidView(s) || s.org === 'tender' ? await bidList() : null;
    if (i !== modalSerial) return;
    const useBids = bids && (s.detail ? bids.some((e) => e.id === s.detail) : s.org === 'tender');
    const all = useBids ? bids : await monthly();
    if (i !== modalSerial) return;
    const e = s.detail && all.find((x) => x.id === s.detail);
    if (e && orgs[e.org]?.kind === 'listed') await Partners.prepare();
    if (i !== modalSerial) return;
    drawer.innerHTML = e
      ? itemPage(e, all)
      : Object.hasOwn(orgs, s.org)
        ? profilePage(s.org, all)
        : modalTop('资料') + empty('没有找到这条资料', '请在首页重新检索。', 'feed');
    drawer.scrollTo(0, 0);
    $('[data-action=close]', drawer)?.focus({ preventScroll: true });
  } catch {
    if (i !== modalSerial) return;
    drawer.innerHTML = modalTop('资料') + fail();
  }
}
function closeDrawer() {
  savedFocus = null;
  history.replaceState(null, '', target({ page: state.page }));
  state = route();
  details();
}
function openEntry(key, id, back = false) {
  clearTimeout(debounce);
  // Opening a result before the input debounce fires must not close the new drawer.
  if (!back && !$('#drawer').open && $('#search').value.trim() !== state.text) {
    return submitSearch({ [key]: id });
  }
  if ($('#drawer').open && !back) savedFocus = state.detail ? ['detail', state.detail] : ['org', state.org];
  if (back) savedFocus = null;
  history.replaceState(null, '', target({ [key]: id, page: state.page }));
  state = route();
  details();
}
function refreshPlaceholder() {
  if (state?.view === 'opportunities') {
    $('#search').placeholder = '查企业、项目、券商';
    return;
  }
  const small = innerWidth <= 680 || (innerWidth >= 781 && innerWidth < 1100);
  $('#search').placeholder =
    state?.view === 'custody'
      ? small
        ? '查产品、券商'
        : '管理人、券商、产品编号'
      : state?.view === 'docs'
        ? state.level === 'mentions'
          ? small
            ? '查基金、公司'
            : '基金编号、管理人或公司'
          : small
            ? '查公告、代码'
            : '检索标题、代码、公告编号'
        : small
          ? '查机构、代码'
          : '查机构、代码、事项';
}
window.addEventListener('resize', refreshPlaceholder);
async function render(scroll = true) {
  if (!info || !orgs || !recent) return;
  const id = ++serial;
  const before = state;
  state = route();
  const v = state.view;
  Workbench.clear(state);
  // Keep only the active section's parsed history. HTTP caching still works on a return visit.
  const sectionChanged = v !== before?.view || state.ch !== before?.ch || state.scope !== before?.scope || state.panel !== before?.panel;
  if (!Boards.isBoard()) Boards.clear();
  if (before && (sectionChanged || state.range !== before.range || state.level !== before.level)) {
    lastContent = [];
    viewType = '';
    for (const key of cache.keys()) {
      if ((key.startsWith('work-') || key === 'underwriting') && v !== 'opportunities') cache.delete(key);
      if (['morning','maturities'].includes(key) && !Workbench.title(state)) cache.delete(key);
      if (key.startsWith('docs-') && (v !== 'docs' || state.level === 'mentions')) cache.delete(key);
      if (
        key.startsWith('events-') &&
        (Workbench.title(state) || ['docs', 'custody', 'sources'].includes(v) || bidView(state) || (v === 'feed' && state.range === '7'))
      )
        cache.delete(key);
      if (key === 'mentions' && (v !== 'docs' || state.level !== 'mentions')) cache.delete(key);
      if (key === 'editions' && v !== 'history') cache.delete(key);
      if (key === 'board-listed' && v !== 'alerts' && !(v === 'feed' && state.ch === 'listed')) cache.delete(key);
      if (key === 'board-funds' && !(v === 'feed' && ['pe','sec'].includes(state.ch))) cache.delete(key);
      if (key === 'custody' && v !== 'custody' && !(v === 'feed' && state.ch === 'sec')) cache.delete(key);
    }
  }
  const name = v === 'feed' ? (coverTitle[state.ch] + (state.panel==='cases'?' · 业务进度':state.panel==='agents'?' · 合作券商':'')) : v==='alerts'?'业务提醒':sections[v] || '我的关注';
  if (scroll) window.scrollTo(0, 0);
  if (!state.detail && !state.org) savedFocus = null;
  document.title = (Workbench.title(state) || name) + ' · 机构业务动态 · 陕西';
  $('#nav').innerHTML = Boards.nav();
  $('#marks').setAttribute('aria-pressed', v === 'saved');
  Inbox.badge();
  $('#search').value = state.text;
  refreshPlaceholder();
  const count = info.stats;
  const titles = {
    custody: [
      '证券私募 · 备案与托管',
      '按管理人看新备案，按托管人看产品分布。点数量可查基金明细与协会公示。',
    ],
    orgs: ['机构名录', '上市公司、私募管理人、国企平台和后备企业。点击机构可查历史动态及来源。'],
    docs:
      state.level === 'mentions'
        ? ['公告中查基金', '从公告原文查基金全称，按管理人、上市公司或基金编号检索，点页码直达出处。']
        : [
            '公告原文',
            '收录 ' + fmt(count.docs) + ' 份沪、深、北、港披露，保留原始标题。目录收录不代表已核读正文。',
          ],
    tracks:
      state.scope === 'closed'
        ? ['已终止事项', '按最近一条披露的终止状态筛选。', sublink('返回全部事项', 'tracks')]
        : [
            '业务时间线',
            '按事项查看历次披露、关键日期和出处。',
            sublink('已终止事项', 'tracks?scope=closed'),
          ],
    history: ['历史回看', '从 2026 年 1 月 1 日起按月查阅，早期日报原件和旧版站点单独留存。'],
    sources: [
      '数据来源',
      '本次发布于 ' + info.at.slice(0, 16).replace('T', ' ') + '（北京时间）。未成功读取的来源单独列出。',
    ],
    saved: ['我的关注', '在此回看已标星的事项和所关注机构的动态。仅保存在当前浏览器。'],
    alerts: ['业务提醒', '按上市公司和业务方向跟进。未处理的提醒会保留在当前浏览器。'],
  };
  Reader.clear();
  const banner = $('#banner');
  const withCover = v === 'feed' || Workbench.title(state);
  if (withCover) requestCover();
  banner.innerHTML = withCover ? hero() : heading(...titles[v]);
  const age = Math.round((Date.parse(clock()) - Date.parse(info.today)) / 86400000);
  if (age > 1 || info.reports.some((x) => x.done === 0 && /巨潮|披露易|中基协/.test(x.name))) {
    banner.insertAdjacentHTML(
      'beforeend',
      '<div class="notice" style="margin-inline:0">当前展示 ' +
        esc(info.today) +
        ' 的发布快照，部分数据可能滞后。<a href="#sources">查看更新时间与覆盖</a></div>',
    );
  }
  const screen = $('#screen');
  if (v === 'feed' && (sectionChanged || state.range !== before?.range)) {
    // Clear the previous channel before awaiting data, but keep its navigation usable.
    screen.innerHTML = `<div class="columns daily"><section class="card reader">${busy()}</section></div>`;
  } else if (sectionChanged) screen.innerHTML = busy();
  try {
    const html = await {
      morning: Workbench.morning,
      opportunities: Workbench.page,
      feed,
      tracks: tracksPage,
      history: historyPage,
      docs: documents,
      custody: custodyPage,
      orgs: directory,
      saved: directory,
      alerts: Inbox.page,
      sources: sourcePage,
    }[v]();
    if (id !== serial) return;
    const offset = $('.tabs', screen)?.scrollLeft || 0;
    screen.innerHTML = html;
    if (Workbench.title(state)) Workbench.mount(screen);
    Reader.mount(screen,Boards.movePoint);
    const tabs = $('.tabs', screen);
    if (tabs) {
      const active = $('[aria-pressed=true]', tabs);
      if (before?.view === v) tabs.scrollLeft = offset;
      if (active) {
        const a = active.getBoundingClientRect(),
          b = tabs.getBoundingClientRect();
        if (a.left < b.left || a.right > b.right) tabs.scrollLeft += a.left - b.left - 20;
      }
    }
    if (
      scroll &&
      before &&
      before.view === v &&
      (state.page !== before.page || state.ch !== before.ch || state.range !== before.range) &&
      innerWidth < 780
    ) {
    if (state.ch === before.ch && (state.page !== 1 || state.range !== before.range))
        window.scrollBy(0, Math.max(0, screen.getBoundingClientRect().top - $('#mast').offsetHeight - 7));
    }
    details();
  } catch (err) {
    console.error(err);
    if (id === serial) screen.innerHTML = fail();
  }
}
function download() {
  let data;
  if (viewType === 'custody') data = lastContent;
  if (viewType === 'calendar')
    data = [
      ['公告安排日期', '主体', '证券代码', '事项', '公告标题', '公告披露日', '原文', '页码或出处'],
      ...lastContent.map(({ d, t, e }) => [
        d,
        orgs[e.org].name,
        e.ticker || orgs[e.org].code,
        t,
        e.title,
        e.date,
        e.links[0][0],
        e.links[0][2],
      ]),
    ];
  if (viewType === 'events')
    data = [
      [
        '日期',
        '日期口径',
        '主体',
        '代码',
        '类型',
        '标题',
        '摘要',
        '资料类型',
        '原文链接',
        '基金编号',
        '关联事项',
        '交易方式',
        '披露阶段',
        '公告日程',
        '公示托管人',
        '关联管理人',
        '关联产品',
        '被投或关联企业',
        '其他来源',
        '其他关联机构',
        '证券代码',
        '持股基准日',
        '股份口径',
        '股数',
        '获配金额（元）',
        '新股网下初配序号',
        '发行价（元）',
        '其中限售（股）',
        '其中无限售（股）',
        '关联资管计划',
        '披露投资方',
        '融资轮次或投资类型',
        '投资角色',
        '整轮或项目金额（含概数）',
        '投资方金额（含概数或列明的多方合计）',
        '同轮其他报道日期',
        '已确认往年报道',
        '挂牌认购口径',
        '挂牌认购股数',
        '挂牌认购单价（元）',
        '挂牌认购金额（元）',
        '原文页码或出处',
        '关联基金角色、比例、申请股数及出处',
        '业务方向',
        '证券服务',
        '业务要点',
        '要点标题',
        '要点核对页码',
        '业务重点',
        '招采后续日期',
        '招采后续状态',
        '同一业务后续披露日',
        '同一业务后续进展',
        '后续记录链接',
      ],
      ...lastContent.map((r) => [
        r.date,
        r.dateType || '资料日期',
        orgs[r.org].name,
        orgs[r.org].code || r.ticker,
        r.kind,
        r.title,
        r.body,
        r.level,
        r.links[0][0],
        r.number ||
          fundsOf(r)
            .map((f) => f.number)
            .join(' / '),
        namedStory(r),
        r.method,
        r.stage,
        (r.dates || []).map((d) => d.join(' ')).join(' / '),
        custody(r),
        fundsOf(r)
          .map((f) => orgs[f.manager].name)
          .join(' / '),
        fundsOf(r)
          .map((f) => f.name)
          .join(' / '),
        r.target,
        r.links
          .slice(1)
          .map((x) => x[0])
          .join(' / '),
        (r.related || []).map((k) => orgs[k].name).join(' / '),
        r.ticker || (orgs[r.org].kind === 'listed' ? r.org : ''),
        r.recordDate,
        r.ipo
          ? '网下获配'
          : r.plan
            ? '资管计划持股'
            : r.allocation
              ? '定增获配'
              : r.recordDate
                ? r.unrestricted
                  ? '无限售条件股份'
                  : '持股数量'
                : '',
        r.shares,
        r.allocation,
        r.ipo?.row,
        r.ipo || r.priceFen ? ((r.ipo?.priceFen || r.priceFen) / 100).toFixed(2) : '',
        r.ipo?.restricted,
        r.ipo?.tradable,
        r.plan,
        r.funding?.investor,
        r.funding?.round,
        r.funding?.role,
        r.funding?.amount,
        r.funding?.contribution,
        r.funding?.reported,
        earlierRound(r) ? '是' : '',
        ...paymentColumns(r),
        r.links[0][2],
        r.productRole ||
          r.participants
            ?.map(
              (f) =>
                f.number +
                ' ' +
                f.role +
                (f.reportPage
                  ? ' 第 ' + f.reportPage + ' 页'
                  : f.applicationShares
                    ? ` 申请全流通 ${f.applicationShares} 股 附件第 ${f.sequence} 项`
                    : f.pct
                      ? ' ' +
                        f.pct +
                        ' 第 ' +
                        f.page +
                        ' 页' +
                        (f.consideration ? ' ' + considerationText(f.consideration) : '')
                      : f.page
                        ? ' 第 ' +
                          f.page +
                          ' 页' +
                          (f.subscription ? ' ' + paymentText(f.subscription) : '')
                        : ' ' + (f.citedName || '')),
            )
            .join(' / '),
        desks[deskOf(r)],
        r.service,
        synopsis(r),
        headline(r),
        evidencePage(r) || '',
        focused(r) ? '是' : '',
        r.bidNext?.[1],
        r.bidNext?.[2],
        r.storyNext?.[1],
        r.storyNext?.[2],
        r.storyNext || r.bidNext
          ? new URL('#feed?item=' + encodeURIComponent((r.storyNext || r.bidNext)[0]), location.href).href
          : '',
      ]),
    ];
  if (viewType === 'orgs')
    data = [
      ['名称', '代码', '类型', '收录口径', '动态来源'],
      ...lastContent.map(([k, r]) => [r.name, r.code, pools[r.kind], r.scope, r.src]),
    ];
  if (viewType === 'v1') data = [['日期', '标题', '原文链接'], ...lastContent];
  if (viewType === 'references')
    data = [
      [
        '披露日',
        '公司',
        '证券代码',
        '公告标题',
        '基金编号',
        '基金名称',
        '管理人',
        '类别',
        '备案日',
        '披露早于备案',
        '同一公告及基金的关联记录',
        '关联详情链接',
        '原件核对方式',
        'PDF 页码',
        '原文链接',
        '基金公示',
      ],
      ...lastContent.map((r) => [
        r.date,
        r.company.name,
        r.stock,
        r.title,
        r.f.number,
        r.f.name,
        r.o.name,
        r.type === 'sec' ? '证券私募' : '股权创投',
        r.f.filed,
        r.early ? '是' : '否',
        r.related.map((e) => [e.at, e.kind, e.role].filter(Boolean).join(' · ')).join('｜'),
        r.related
          .map(
            (e) =>
              new URL(
                target({ view: 'docs', level: 'mentions', range: 'all', detail: e.id }, true),
                location.href,
              ).href,
          )
          .join('｜'),
        r.scan ? '扫描件核对' : '文字层检索',
        r.pages.join('、'),
        r.url + '#page=' + r.pages[0],
        r.f.url,
      ]),
    ];
  if (viewType === 'docs')
    data = [
      ['日期', '公司', '证券代码', '公告标题', '原文链接'],
      ...lastContent.map(([i, k, d, t, u]) => [d, orgs[k].name, k, t, u]),
    ];
  if (!data || data.length <= 1) {
    say('当前没有导出内容');
    return;
  }
  const quote = (x) =>
    '"' +
    String(x ?? '')
      .replace(/^([\s]*[=+@-])/, "'$1")
      .replaceAll('"', '""') +
    '"';
  const blob = new Blob(['\ufeff', data.map((row) => row.map(quote).join(',')).join('\r\n')], {
    type: 'text/csv;charset=utf-8',
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download =
    (viewType === 'custody'
      ? '证券私募_' +
        ({ managers: '管理人', products: '产品明细', matrix: '交叉表' }[state.level] || '托管分布') +
        '_' +
        (state.year || info.today.slice(0, 4)) +
        state.month +
        '_'
      : '机构业务动态_') +
    (sections[state.view] || '我的关注') +
    '_' +
    info.today +
    '.csv';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
function datePicker() {
  const d = $('#dates'),
    [a, b] = bounds();
  d.innerHTML = `<form><div class="head"><h2 id="date-title">自选日期</h2><button type="button" class="ico" data-action="cancel-dates" aria-label="关闭">${icon('close')}</button></div>${[
    ['起始日期', a],
    ['结束日期', b],
  ]
    .map(
      ([n, val], i) =>
        `<label>${n}<input required type="date" name="d${i}" value="${esc(val)}" min="2026-01-01" max="${info.today}"></label>`,
    )
    .join('')}<button type="submit" class="btn solid">应用日期</button></form>`;
  $('form', d).onsubmit = (e) => {
    e.preventDefault();
    const from = e.target.elements.d0.value,
      to = e.target.elements.d1.value;
    if (from > to) {
      const end = e.target.elements.d1;
      end.setCustomValidity('结束日期不能早于起始日期');
      end.reportValidity();
      end.oninput = () => end.setCustomValidity('');
      return;
    }
    d.close();
    goto({
      range: 'custom',
      from,
      to,
      ...(state.view === 'feed' ? { scope: '', service: '', phase: '' } : {}),
      kind: '',
      level: '',
    });
  };
  d.showModal();
}
function toggle(key) {
  const was = marks.includes(key);
  marks = was ? marks.filter((k) => k !== key) : [...marks, key];
  let msg = was ? '已取消关注' : '已加入我的关注';
  try {
    localStorage.setItem(storage, JSON.stringify(marks));
  } catch {
    msg = '浏览器限制存储，仅本次有效';
  }
  $$('[data-star]')
    .filter((el) => el.dataset.star === key)
    .forEach((el) => {
      el.outerHTML = star(key, el.classList.contains('btn'));
    });
  if ((state.view === 'saved' || (state.view === 'morning' && state.level === 'starred')) && !$('#drawer').open) render(false);
  Inbox.badge();
  say(msg);
}
document.addEventListener('click', async (ev) => {
  const btn = ev.target.closest('button');
  if (ev.target === $('#drawer') && ev.clientX < ev.target.getBoundingClientRect().left) {
    closeDrawer();
    return;
  }
  if (!btn) return;
  if (btn.dataset.action === 'retry') return location.reload();
  if (!state) return;
  const b = btn.dataset;
  if (b.step) return showFeature(Number(b.step));
  if (b.mode) return updateReadingMode(b.mode === 'titles');
  if ('toggleFilters' in b) {
    btn.setAttribute('aria-expanded', String(btn.getAttribute('aria-expanded') !== 'true'));
    return;
  }
  if ('dayGroup' in b) {
    const others = document.getElementById(btn.getAttribute('aria-controls'));
    if (others) {
      others.hidden = !others.hidden;
      btn.setAttribute('aria-expanded',String(!others.hidden));
    }
    return;
  }
  if (b.peek) {
    const open = btn.closest('.event').classList.toggle('peek-open');
    btn.setAttribute('aria-expanded', String(open));
    btn.setAttribute('aria-label', open ? '收起本条要点' : '查看本条要点');
    return;
  }
  if ('desk' in b) return goto({ business: b.desk === state.business ? '' : b.desk }, false, false, false);
  if (b.go) {
    if (b.go === 'week') return goto({ view: 'orgs', scope: 'week' }, true);
    if (b.go === 'funds') return goto({ view: 'orgs', scope: 'funds' }, true);
    return goto({ view: b.go, range: b.go === 'docs' ? 'all' : '7' }, true);
  }
  if (b.pool) return goto({ view: 'orgs', ch: b.pool, scope: 'active' }, true);
  if (b.document)
    return goto(
      {
        view: 'docs',
        level: b.document === 'mentions' ? 'mentions' : '',
        text: state.text,
        range: b.document === 'mentions' || state.text ? 'all' : '7',
      },
      true,
    );
  if (b.custody) return goto({ level: b.custody === 'brokers' ? '' : b.custody }, false, false, false);
  if (b.metric) return jumpTo(b.metric, b.month);
  if (b.track)
    return goto(
      { scope: b.track === 'any' ? '' : b.track, month: '', level: '', manager: '' },
      false,
      false,
      false,
    );
  if (b.ch) {
    // Opening the tender archive by default should not switch other dailies to all dates.
    const range = state.bidDefault ? '7' : state.range;
    const showLatest =
      ['tender', 'ipo', 'state', 'deal', 'risk'].includes(b.ch) &&
      range === '7' &&
      !recent.some((x) => x.tags.includes(b.ch));
    return goto(
      {
        ch: b.ch,
        kind: '',
        business: '',
        service: '',
        phase: '',
        scope: '',
        level: '',
        range: showLatest ? (b.ch === 'tender' ? '' : 'all') : range,
      },
      false,
      false,
      false,
    );
  }
  if (b.hist) return goto({ level: b.hist === 'all' ? '' : b.hist, month: '', text: '' });
  if (b.range) {
    if (b.range === 'custom') return datePicker();
    return goto(
      {
        range: b.range,
        from: '',
        to: '',
        ...(state.view === 'feed' ? { scope: '', service: '', phase: '' } : {}),
        kind: '',
        level: '',
      },
      false,
      false,
      false,
    );
  }
  if (b.day) return goto({ view: 'feed', from: b.day, to: b.day, range: 'custom' }, true);
  if (b.page) return goto({ page: Number(b.page), node: '' });
  if (b.org) return openEntry('org', b.org);
  if (b.item) return openEntry('detail', b.item);
  if (b.findDocs) return goto({ view: 'docs', text: b.findDocs, range: 'all' }, true);
  if (b.star) return toggle(b.star);
  switch (b.action) {
    case 'portfolio-reset':
      return goto({ view: 'tracks', scope: 'portfolio' }, true);
    case 'projects-reset':
      return goto({ view: 'tracks', scope: 'projects' }, true);
    case 'back':
      if (savedFocus) openEntry(...savedFocus, true);
      else closeDrawer();
      break;
    case 'close':
      closeDrawer();
      break;
    case 'copy':
      try {
        await navigator.clipboard.writeText(location.href);
        btn.innerHTML = icon('check');
        setTimeout(() => (btn.innerHTML = icon('link')), 1800);
      } catch {
        window.prompt('复制本条链接', location.href);
      }
      break;
    case 'retry':
      location.reload();
      break;
    case 'csv':
      download();
      break;
    case 'cancel-dates':
      $('#dates').close();
      break;
    case 'calendar-reset':
      goto({ view: 'tracks', scope: 'calendar' }, true);
      break;
    case 'reset':
      goto({ view: state.view, ...(state.view==='feed'?{ch:state.ch,panel:state.panel}:{}) }, true);
      break;
    case 'all':
      goto({ range: 'all', kind: '', business: '', service: '', phase: '', level: '', from: '', to: '' });
      break;
    case 'feed':
      goto({ view: 'feed' }, true);
      break;
  }
});
document.addEventListener('change', (ev) => {
  const el = ev.target;
  if (el.dataset.filter)
    goto(
      {
        ...(state.view === 'opportunities' && el.dataset.filter === 'level' && el.value === 'underwriting' ? {from:'',month:'',scope:state.scope==='potential'?'':state.scope} : {}),
        ...(state.view === 'custody' && ['scope', 'year'].includes(el.dataset.filter)
          ? { manager: '', broker: '', month: el.dataset.filter === 'year' ? '' : state.month }
          : {}),
        ...(el.dataset.filter === 'kind' ? state.view === 'opportunities' ? {level:''} : { scope: '', business: '' } : {}),
        ...(Boards.isBoard() && el.dataset.filter === 'year' ? {month:''} : {}),
        ...(state.panel === 'cases' ? {node:''} : {}),
        ...(state.panel === 'agents' ? {scope:''} : {}),
        [el.dataset.filter]:
          el.dataset.filter === 'month' && !el.value && state.view === 'history' && state.level !== 'v1'
            ? 'all'
            : el.value,
      },
      false,
      false,
      false,
    );
});
$('#drawer').addEventListener('cancel', (e) => {
  e.preventDefault();
  closeDrawer();
});
$('#drawer').addEventListener('close', () => {
  if (state?.view === 'saved' || state?.view === 'alerts') render(false);
});
function submitSearch(entry = {}) {
  if (!state) return;
  const v = state.view === 'sources' ? 'feed' : state.view,
    text = $('#search').value.trim();
  const opts = { view: v, text, ...entry };
  if (v === 'morning' && text) return goto({...opts, view:'opportunities'}, true, true);
  if (v === 'feed' || v === 'docs') {
    opts.range = text ? 'all' : '7';
    opts.ch = 'all';
    Object.assign(opts,{panel:'', company:'',lane:'',find:''});
    opts.kind = '';
    opts.business = '';
    opts.service = '';
    opts.phase = '';
    opts.from = '';
    opts.to = '';
    opts.level = '';
    opts.scope = '';
  }
  if (v === 'docs' && state.level === 'mentions') {
    opts.level = 'mentions';
    opts.scope = state.scope;
    opts.range = 'all';
  }
  if (v === 'orgs' || v === 'saved') {
    opts.ch = 'all';
    opts.scope = '';
  }
  if (v === 'history' && state.level !== 'v1') {
    opts.month = 'all';
    opts.level = '';
  }
  goto(opts, false, true);
}
$('#search').addEventListener('input', (e) => {
  clearTimeout(debounce);
  if (!e.isComposing) debounce = setTimeout(submitSearch, 220);
});
$('#search').addEventListener('compositionend', () => {
  clearTimeout(debounce);
  debounce = setTimeout(submitSearch, 180);
});
document.addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k' && !$('dialog[open]')) {
    e.preventDefault();
    $('#search').select();
  }
  if (e.target === $('#search') && !e.isComposing && e.key === 'Enter') {
    clearTimeout(debounce);
    submitSearch();
    e.target.blur();
  }
});
window.addEventListener('hashchange', () => {
  clearTimeout(debounce);
  render();
});
window.addEventListener('storage', (e) => {
  if (e.key === storage) {
    try {
      marks = JSON.parse(e.newValue) || [];
      render(false);
    } catch {}
  }
});
let coverRequested = false;
function requestCover() {
  if (coverRequested) return;
  coverRequested = true;
  const picture = new Image();
  picture.onerror = () => document.documentElement.classList.add('cover-missing');
  picture.fetchPriority = 'high';
  picture.src = 'cover.webp';
}
// A tab may stay open for days. Check for a newer edition when returning to it.
// Never replace a reader's current position, open dialog or unsaved settings.
let checkedEdition = Date.now();
async function checkEdition() {
  const box = $('#new-edition');
  if (!info || !box.hidden || document.hidden || Date.now()-checkedEdition < 900000) return;
  checkedEdition = Date.now();
  try {
    const r = await fetch('data/index.json',{cache:'no-cache'});
    if(!r.ok)return;
    const latest=await r.json();
    if(latest.at && latest.at>info.at){
      box.innerHTML=`<div class="notice">${esc(latest.at.slice(5,16).replace('T',' '))} 已发布更新，刷新即可查看新增提醒。 <button type="button" class="btn" data-action="retry">载入新版</button></div>`;
      box.hidden=false;
    }
  } catch {
    // Continue showing the complete snapshot already in memory when offline.
  }
}
document.addEventListener('visibilitychange', checkEdition);
window.addEventListener('pageshow', checkEdition);
async function init() {
  try {
    if (route().view === 'feed') requestCover();
    info = await load('index');
    [orgs, recent] = await Promise.all([load('orgs'), load('recent')]);
    Inbox.start();
    await render(false);
  } catch (e) {
    console.error(e);
    $('#screen').innerHTML = fail();
  }
}
init();
