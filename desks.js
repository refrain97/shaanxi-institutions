'use strict';

// These are reading views of the existing archive. Every point opens its source
// record, and every filter needed to reproduce a view lives in the URL.
const Boards = (() => {
  const panels = {
    listed: { daily: '每日公告', cases: '业务进度' },
    sec: { managers: '管理人', brokers: '托管机构', products: '新备案产品', daily: '全部动态' },
    pe: { projects: '企业融资', investments: '基金下投', filings: '产品备案', daily: '全部动态' },
  };
  const mainLinks = { all: '首页', listed: '上市公司', sec: '证券私募', pe: '股权私募' };
  const lanes = {
    shareholders: '股东股份变动',
    employees: '股权激励与员工持股',
    buyback: '股份回购及用途',
    deals: '并购重组',
    equity: '股权投融资',
    investing: '金融投资',
    cash: '理财与现金管理',
    hedging: '套期保值',
    orders: '订单与中标',
  };
  const examples = [
    ['920599.BJ', 'buyback', '同力股份', '回购'],
    ['688498.SH', 'employees', '源杰科技', '股权激励'],
    ['688498.SH', 'orders', '源杰科技', '订单'],
    ['600248.SH', 'orders', '陕建股份', '中标'],
    ['600984.SH', 'deals', '建设机械', '并购'],
    ['000721.SZ', 'deals', '西安饮食', '股权转让'],
  ];

  function routeFields(view, q) {
    if (view !== 'feed') return {};
    const ch = q.get('ch'),
      requested = q.get('panel'),
      opts = panels[ch];
    if (!opts || typeof opts !== 'object') return {};
    const oldLink = ['range', 'kind', 'business', 'level', 'from', 'to', 'q', 'scope'].some((k) => q.has(k));
    const panel = Object.hasOwn(opts, requested) ? requested : oldLink ? 'daily' : Object.keys(opts)[0];
    const lane = Object.hasOwn(lanes, q.get('lane')) ? q.get('lane') : '';
    return {
      panel,
      lane: panel === 'cases' ? lane : '',
      company: panel === 'cases' ? q.get('company') || '' : '',
      node: panel === 'cases' ? q.get('node') || '' : '',
      find: panel !== 'daily' ? (q.get('find') || '').slice(0, 90) : '',
    };
  }
  function url(panel, opts = {}, ch = state.ch) {
    return esc(target({ view: 'feed', ch, panel, ...opts }, true));
  }
  const caseURL = (company = '', lane = '', options = {}) =>
    url('cases', { company, lane, ...options }, 'listed');
  const feedURL = (ch, options = {}) => esc(target({ view: 'feed', ch, ...options }, true));
  const shortDay = (d) => d.slice(5).replace('-', '/');
  const yearOpts = () =>
    [...new Set([info.today.slice(0, 4), ...Object.keys(info.months).map((d) => d.slice(0, 4))])]
      .sort()
      .reverse();
  const year = () => (yearOpts().includes(state.year) ? state.year : info.today.slice(0, 4));
  const yearSelect = () =>
    yearOpts().length === 1
      ? `<span class="board-year">${year()} 年</span>`
      : `<label class="select"><select data-filter="year" aria-label="统计年份">${yearOpts()
          .map((y) => `<option value="${y}" ${y === year() ? 'selected' : ''}>${y}</option>`)
          .join('')}</select>${icon('down')}</label>`;
  const currentMonthCount = () => (year() === info.today.slice(0, 4) ? Number(info.today.slice(5, 7)) : 12);
  const readMonth = () =>
    /^(0[1-9]|1[0-2])$/.test(state.month) && Number(state.month) <= currentMonthCount() ? state.month : '';
  const isBoard = () => state.view === 'feed' && state.panel && state.panel !== 'daily';
  const isPrimary = () => state.view === 'feed' && Object.hasOwn(panels, state.ch);
  const quickLabel = (k) =>
    ({
      shareholders: '股份变动',
      employees: '股权激励',
      buyback: '回购',
      deals: '并购重组',
      equity: '股权投融资',
      investing: '金融投资',
      cash: '现金管理',
      hedging: '套保',
      orders: '订单与中标',
    })[k] || '';
  function menu(label, links, current) {
    const active = links.find(([url, name, k]) => k === current);
    return `<details class="nav-list" ${active ? 'data-current' : ''}><summary data-short="${label === '更多动态' ? '更多' : '资料'}">${active ? active[1] : label}${icon('down')}</summary><div>${links.map(([url, name, k]) => `<a href="${url}" ${k === current ? 'aria-current="page"' : ''}>${name}</a>`).join('')}</div></details>`;
  }
  function nav() {
    const current = state.view === 'feed' ? state.ch : state.view;
    const link = (k) =>
      feedURL(k, {
        range:
          k !== 'tender' &&
          k !== 'all' &&
          !Object.hasOwn(panels, k) &&
          !recent.some((e) => e.tags.includes(k))
            ? 'all'
            : '',
      });
    const others = Object.entries(channels)
      .filter(([k]) => !Object.hasOwn(mainLinks, k))
      .map(([k, name]) => [link(k), name, k]);
    const tools = Object.entries(sections)
      .filter(([k]) => k !== 'feed')
      .map(([k, name]) => ['#' + k, name, k]);
    return (
      Object.entries(mainLinks)
        .map(
          ([k, name]) =>
            `<a class="nav-main" href="${link(k)}" ${current === k ? 'aria-current="page"' : ''}>${name}</a>`,
        )
        .join('') +
      menu('更多动态', others, current) +
      menu('资料库', tools, current)
    );
  }
  function tabs() {
    if (!isPrimary()) return '';
    return `<div class="board-tabs" aria-label="${channels[state.ch]}栏目">${Object.entries(panels[state.ch])
      .map(
        ([key, label]) =>
          `<a href="${url(key, key !== 'daily' ? { year: state.year } : {})}" ${state.panel === key ? 'aria-current="page"' : ''}>${label}</a>`,
      )
      .join('')}</div>`;
  }
  function search(label) {
    return `<form class="board-search" role="search"><span>${icon('search')}</span><input type="search" value="${esc(state.find)}" maxlength="90" aria-label="${label}" placeholder="${label}"><button type="submit" aria-label="执行查询">${icon('right')}</button></form>`;
  }
  function filters(content) {
    const reset =
      state.company ||
      state.lane ||
      state.month ||
      state.find ||
      state.scope ||
      state.manager ||
      state.broker;
    const monthly =
      state.ch === 'sec' || state.ch === 'pe'
        ? `<button class="month-toggle" data-month-toggle aria-controls="month-slot" aria-expanded="false">${icon('bars')}月度图</button>`
        : '';
    return `<div class="board-filters">${content}${monthly}${reset ? `<a class="board-clear" href="${url(state.panel, { year: state.year })}">清除${icon('close')}</a>` : ''}</div>`;
  }
  function noMatch(title = '没有匹配的记录') {
    return `<div class="board-empty"><p>${esc(title)}</p><a href="${url(state.panel, { year: state.year })}">显示全部${icon('right')}</a></div>`;
  }
  function years(rows) {
    return rows.filter((r) => r.date.startsWith(year()));
  }
  const dailyList = () => state.ch === 'all' || isPrimary();
  // Only collapse routine, same-day notices in the reading list. The complete
  // source rows remain in the counts, downloads, detail view and company page.
  function groupDaily(rows) {
    if (!dailyList() || state.kind || state.business || state.text || state.level)
      return rows.map((e) => [e]);
    const groups = [],
      ordinary = new Map();
    for (const e of rows) {
      const key = e.date + '|' + e.org,
        listed = orgs[e.org].kind === 'listed' && !e.service;
      const cluster = listed && (!e.biz || (e.story && e.biz === 'deals'));
      const id = key + (e.biz ? '|' + e.story : '|routine');
      if (cluster && ordinary.has(id)) {
        ordinary.get(id).push(e);
        continue;
      }
      const group = [e];
      groups.push(group);
      if (cluster) ordinary.set(id, group);
    }
    return groups;
  }
  function sideHome() {
    const pool = recent.filter(focused);
    const links = [
      ['listed', '上市公司', '每日公告与业务进度'],
      ['sec', '证券私募', '管理人、备案与托管'],
      ['pe', '股权私募', '企业融资与基金下投'],
    ];
    return `<section class="card board-side overview-links"><div class="board-cap"><h2>机构概览</h2><span>近 7 日</span></div>
    ${links.map(([ch, label, note]) => `<a href="${feedURL(ch)}"><span class="home-icon ${ch}">${icon(ch)}</span><span><b>${label}</b><small>${note}</small></span><strong>${recent.filter((r) => r.tags.includes(ch)).length}<small> 条</small></strong>${icon('right')}</a>`).join('')}</section>
    <section class="card board-side home-agenda"><div class="board-cap"><h2>接下来</h2><a href="#tracks?scope=calendar">业务日程${icon('right')}</a></div>
    ${agenda(recent) || `<a href="#feed?business=focus">本周收录 ${pool.length} 条重点动态${icon('right')}</a>`}</section>`;
  }
  function agenda(events) {
    const items = events
      .flatMap((e) =>
        (e.dates || []).filter(([d]) => d > info.today).map(([date, label]) => ({ date, label, e })),
      )
      .sort((a, b) => a.date.localeCompare(b.date));
    const seen = new Set();
    return items
      .filter((x) => {
        const k = [x.e.org, x.date, x.label].join('|');
        if (seen.has(k)) return false;
        seen.add(k);
        return true;
      })
      .slice(0, 4)
      .map(
        ({ e, date, label }) =>
          `<button class="change-line" data-item="${esc(e.id)}"><time>${date.slice(0, 4) === info.today.slice(0, 4) ? shortDay(date) : date.replaceAll('-', '/')}</time><span><b>${esc(orgLabel(orgs[e.org]))}</b><small>${esc(label)}</small></span></button>`,
      )
      .join('');
  }
  function laneList(rows) {
    const counts = Object.entries(lanes).map(([key, label]) => {
      const hits = rows.filter((r) => r.lane === key);
      return { key, label, num: unique(hits, (r) => r.org), total: hits.length };
    });
    const max = Math.max(...counts.map((x) => x.num), 1);
    return `<section class="card board-side lane-summary">
      <div class="board-cap"><h2>重点业务</h2><span>${year()} 年 · 公司数</span></div>
      ${counts.map(({ key, label, num, total }) => `<a class="lane-meter tone-${key}" href="${caseURL('', key, { year: year() })}" title="${label}涉及 ${num} 家公司，${total} 条记录" ${state.lane === key ? 'aria-current="true"' : ''}><span>${label}</span><i><em style="width:${(100 * num) / max}%"></em></i><b>${num}</b></a>`).join('')}
      <a class="lane-all" href="${caseURL('', '', { year: year() })}">查看全部业务进度${icon('right')}</a></section>`;
  }
  function sortPoints(rows) {
    return [...rows].sort(
      (a, b) => a.date.localeCompare(b.date) || (a.order || 0) - (b.order || 0) || a.id.localeCompare(b.id),
    );
  }
  function grouped(rows) {
    const map = new Map();
    for (const r of rows) {
      const key = JSON.stringify([r.org, r.lane, r.story || r.id]);
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(r);
    }
    const groups = [...map.values()].map(sortPoints);
    return groups.sort((a, b) => b.at(-1).date.localeCompare(a.at(-1).date) || b.length - a.length);
  }
  function exampleLinks(yearRows) {
    return examples
      .filter(([org, lane]) => yearRows.some((r) => r.org === org && r.lane === lane))
      .map(
        ([org, lane, name, label]) =>
          `<a href="${caseURL(org, lane, { year: year() })}" ${state.lane === lane && state.company === org ? 'aria-current="true"' : ''}><b>${name}</b><span>${label}</span></a>`,
      )
      .join('');
  }
  function samplePanel(rows) {
    const samples = exampleLinks(rows);
    if (!samples) return '';
    return `<section class="card board-side sample-list"><div class="board-cap"><h2>公司追踪</h2><span>按事项查看</span></div><div>${samples}</div></section>`;
  }
  // Compact preview. The complete series is never squeezed onto a year-long axis.
  function preview(rows) {
    const groupedRows = grouped(rows);
    const example = examples
      .map(([org, lane]) => groupedRows.find((g) => g[0].org === org && g[0].lane === lane && g.length > 1))
      .filter(Boolean);
    const items = example.length ? example : groupedRows.filter((g) => g.length > 1).slice(0, 4);
    if (!items.length) return '';
    return `<section class="card board-side teaser" data-preview="0"><div class="board-cap"><h2>事项追踪</h2>${items.length > 1 ? `<div class="mini-turn"><button data-tease="-1" aria-label="上一项">${icon('left')}</button><span>1 / ${items.length}</span><button data-tease="1" aria-label="下一项">${icon('right')}</button></div>` : ''}</div>
    ${items
      .map((g, i) => {
        const e = g.at(-1),
          picks = g.length > 3 ? [g[0], g.at(-2), e] : g;
        return `<div class="preview-slide tone-${e.lane}" ${i ? 'hidden' : ''}>
      <a class="teaser-heading" href="${caseURL(e.org, e.lane, { year: year() })}">${esc(orgs[e.org].name)}<span>${esc(storyTitle(e))}</span>${icon('right')}</a>
      <div class="mini-rail">${picks.map((r) => `<button data-item="${esc(r.id)}" title="${esc(r.title)}"><time>${shortDay(r.date)}</time><i></i><span>${esc(shortStep(r))}</span></button>`).join('')}</div>
      <button class="mini-note" data-item="${esc(e.id)}">${important(e.note || e.title)}</button></div>`;
      })
      .join('')}</section>`;
  }
  function storyTitle(e) {
    const label = namedStory(e);
    return label ? label.replace(/^.+? · /, (m) => (m.includes(orgs[e.org].name) ? '' : m)) : e.title;
  }
  const shortStep = (e) => e.step || e.kind;
  async function dailySide(s) {
    if (s.ch === 'all') return sideHome();
    if (!isPrimary()) return '';
    if (s.ch === 'listed') {
      const idx = await load('board-listed');
      if (s !== state) return '';
      const rows = years(idx.rows);
      return preview(rows) + laneList(rows);
    }
    const idx = await load('board-funds');
    const products = s.ch === 'sec' ? await load('custody') : [];
    if (s !== state) return '';
    return fundSide(idx, products);
  }

  // Only the visible page is retained for interactive step navigation.
  const visibleCases = new Map();
  function trackBody(group, index) {
    const point = group[index],
      n = group.length;
    const limit = matchMedia('(max-width: 620px)').matches ? 3 : 4;
    // Monthly updates sometimes repeat the same step for several months.
    // Collapse adjacent identical stages only, keeping each filing selectable.
    const stages = [];
    group.forEach((r, j) => {
      const prev = stages.at(-1),
        last = prev && group[prev.at(-1)];
      if (
        last &&
        r.step &&
        r.step === last.step &&
        !r.metric &&
        !last.metric &&
        r.date !== last.date &&
        r.step !== r.kind &&
        r.step !== last.kind
      )
        prev.push(j);
      else stages.push([j]);
    });
    const pos = stages.findIndex((step) => step.includes(index)),
      repeats = stages[pos];
    const start = Math.max(0, Math.min(stages.length - limit, pos - Math.floor(limit / 2)));
    const controls = stages.length > limit;
    const rail =
      n < 2
        ? ''
        : `<div class="rail-wrap">
      ${controls ? `<button data-shift="-1" aria-label="上一节点" ${index === 0 ? 'disabled' : ''}>${icon('left')}</button>` : ''}
      <div class="case-rail" role="group" aria-label="按披露日期选择进度">${stages
        .slice(start, start + limit)
        .map((stage, j) => {
          const active = pos === start + j,
            ref = active ? index : stage.at(-1),
            r = group[ref];
          const metric = r.metric || (stage.length > 1 ? stage.length + ' 次披露' : '');
          return `<button data-point="${ref}" aria-pressed="${active}" aria-label="${esc(r.date + ' ' + shortStep(r) + ' ' + (metric || r.title))}" title="${esc(r.title)}"><time>${shortDay(r.date)}</time><i></i><b>${esc(shortStep(r))}</b>${metric ? `<span>${esc(metric)}</span>` : ''}</button>`;
        })
        .join('')}</div>
      ${controls ? `<button data-shift="1" aria-label="下一节点" ${index === n - 1 ? 'disabled' : ''}>${icon('right')}</button>` : ''}
      </div>${repeats.length > 1 ? `<div class="same-step" role="group" aria-label="同阶段公告"><span>同阶段</span>${repeats.map((j) => `<button data-point="${j}" aria-pressed="${index === j}">${shortDay(group[j].date)}</button>`).join('')}</div>` : ''}`;
    const title = storyTitle(point);
    const showHeadline = !point.metric && point.title !== title;
    const note = point.note || '';
    const more = `<button class="source-button" data-item="${esc(point.id)}">看公告${icon('right')}</button>`;
    let series = '';
    if (point.series) {
      const amounts = new Map();
      group.forEach((r, j) => {
        const m = r.date.slice(5, 7);
        const v = amounts.get(m) || { amount: 0, at: j };
        v.amount += r.amount;
        v.at = j;
        amounts.set(m, v);
      });
      const max = Math.max(...Array.from(amounts.values(), (v) => v.amount), 1);
      const current = point.date.slice(5, 7);
      const coins = (x) => (x / 100).toFixed(2);
      series = `<div class="series"><div><b>${Number(current)} 月披露约 ${coins(amounts.get(current).amount)} 亿元</b><span>${esc(point.series)}</span></div>
        <div class="value-chart">${Array.from({ length: 12 }, (_, i) => {
          const month = String(i + 1).padStart(2, '0'),
            v = amounts.get(month);
          return v
            ? `<button data-point="${v.at}" aria-label="${i + 1} 月披露约 ${coins(v.amount)} 亿元" aria-pressed="${month === current}" title="${coins(v.amount)} 亿元"><em>${coins(v.amount)}</em><i style="height:${Math.max(3, (34 * v.amount) / max)}px"></i><small>${i + 1}月</small></button>`
            : `<span title="该月未收录同口径金额"><em>—</em><i></i><small>${i + 1}月</small></span>`;
        }).join('')}</div></div>`;
    }
    return `${series}${rail}<div class="point-info" aria-live="polite"><div>${n === 1 ? `<time>${shortDay(point.date)}</time>` : ''}${showHeadline ? `<b>${esc(point.title)}</b>` : ''}${note ? `<p>${important(note)}</p>` : !showHeadline && n > 1 ? `<b>${esc(point.title)}</b>` : ''}${!note && n === 1 && !showHeadline ? esc(shortStep(point)) : ''}</div>${more}</div>`;
  }
  function caseCard(group) {
    const row = group.at(-1),
      n = group.length,
      o = orgs[row.org];
    const found = group.findIndex((r) => r.id === state.node);
    const current = found < 0 ? n - 1 : found;
    visibleCases.set(row.id, group);
    return `<article class="case-card tone-${row.lane}" data-track-key="${esc(row.id)}" data-index="${current}">
    <div class="case-heading"><button data-org="${esc(row.org)}">${esc(o.name)}</button>
      <span class="tag business-tag">${esc(quickLabel(row.lane))}</span>
      <h3>${esc(storyTitle(row))}</h3>
      <small>${n > 1 ? `<span class="point-index">${current + 1}</span> / ${n}` : row.date.slice(0, 4)}</small>
    </div>
    <div class="case-body">${trackBody(group, current)}</div></article>`;
  }
  function caseHighlight(e) {
    return { ...e, title: e.metric ? storyTitle(e) + ' · ' + shortStep(e) + ' ' + e.metric : e.title };
  }
  function movePoint(card, idx) {
    const rows = visibleCases.get(card.dataset.trackKey);
    if (!rows || !rows[idx]) return;
    card.dataset.index = String(idx);
    if (state.page === 1) {
      state.node = rows[idx].id;
      history.replaceState(null, '', target({ node: state.node }));
    }
    const sameCase = new Set(rows.map((r) => r.id));
    highlights = [caseHighlight(rows[idx]), ...highlights.filter((e) => !sameCase.has(e.id))].slice(0, 3);
    spotlight = 0;
    showFeature();
    $('.case-body', card).innerHTML = trackBody(rows, idx);
    const count = $('.point-index', card);
    if (count) count.textContent = idx + 1;
    $('.case-rail [aria-pressed=true]', card)?.focus({ preventScroll: true });
  }
  function listedView(data) {
    const all = years(data.rows),
      name = state.company,
      lane = state.lane;
    const pool = Object.entries(orgs)
      .filter(([k, o]) => o.kind === 'listed')
      .sort((a, b) => a[1].name.localeCompare(b[1].name, 'zh-CN'));
    const choices = pool.map(([id, o]) => [id, o.name + ' · ' + id]);
    const rows = all.filter((r) => (!name || r.org === name) && (!lane || r.lane === lane));
    // Search complete matters, so a match on "第二期" keeps its earlier steps.
    const groups = grouped(rows).filter(
      (g) =>
        !state.find ||
        g.some((r) =>
          has(
            [
              orgText(orgs[r.org]),
              r.kind,
              r.title,
              r.note,
              namedStory(r),
              r.metric,
              r.step,
              lanes[r.lane],
            ].join(' '),
            state.find,
          ),
        ),
    );
    const order = groups.filter((g) => g.at(-1).series);
    const featured = groups.filter((g) => g.at(-1).metric && !g.at(-1).series);
    const plain = groups.filter((g) => !g.at(-1).metric);
    const list = name || lane === 'orders' ? [...order, ...featured, ...plain] : groups;
    const selected = state.node ? list.findIndex((g) => g.some((e) => e.id === state.node)) : -1;
    if (selected > 0) list.unshift(...list.splice(selected, 1));
    highlights = list.slice(0, 3).map((g) => caseHighlight(g.find((e) => e.id === state.node) || g.at(-1)));
    spotlight = 0;
    showFeature();
    const nav = filters(
      selection('company', choices, '全部公司', name) +
        selection('lane', lanes, '全部业务', lane) +
        search('查公司、项目或期次') +
        yearSelect(),
    );
    let supplement = '';
    if (
      name === '920599.BJ' &&
      year() === '2026' &&
      (!lane || lane === 'orders') &&
      !all.some((r) => r.org === name && r.lane === 'orders')
    ) {
      supplement = `<div class="scope-help">未查到同力股份按月披露的订单额。10 月 30 日披露的是前三季度出货量，未计入订单。<button data-item="o52b1401939ab2c92">查看经营公告${icon('right')}</button></div>`;
    }
    const alt = pool.find(([k]) => k === name);
    const label = alt ? alt[1].name : '全部公司';
    const samples = exampleLinks(all);
    const count = groups.reduce((sum, g) => sum + g.length, 0);
    const overview = `<div class="board-overview"><span>${esc(label)} · ${lane ? lanes[lane] : '业务进度'}</span><small>${fmt(count)} 条披露　按公告日期</small></div>`;
    return `<div class="columns daily boards cases">
    <section class="card read-board"><div class="board-bar">${tabs()}<a class="muted-link" href="#docs?range=all">公告原文${icon('right')}</a></div>
    ${nav}${samples ? `<details class="sample-drawer"><summary>公司追踪${icon('down')}</summary><div class="sample-list"><div>${samples}</div></div></details>` : ''}
    ${overview}${supplement}${list.length ? chunks(list, 8, (page) => page.map(caseCard).join('')) : noMatch('该条件下暂未收录业务进度')}
    <p class="board-footer">同一事项按已核对的披露串联。未能确认关联的公告分开列示。金额图中“—”代表未收录相同口径的金额。</p></section>
    <aside class="sidebar">${samplePanel(all)}${laneList(all)}</aside></div>`;
  }
  function monthBars(records, panel, title, unit, options = {}) {
    const bins = Array.from(
      { length: 12 },
      (_, i) => records.filter((x) => Number(x.date.slice(5, 7)) === i + 1).length,
    );
    const max = Math.max(1, ...bins);
    const route = state.ch;
    const month = readMonth();
    return `<div class="month-set"><div class="board-cap"><h2>${title}</h2><a href="${url(panel, { year: year(), ...options }, route)}">${records.length} ${unit}${icon('right')}</a></div>
      <div class="month-bars">${bins
        .map((v, i) => {
          const mm = String(i + 1).padStart(2, '0'),
            label = `${i + 1} 月 · ${v} ${unit}`,
            future = year() + '-' + mm > info.today.slice(0, 7);
          const body = `<em>${future ? '' : v}</em><i style="height:${v ? Math.max(4, (62 * v) / max) : 2}px"></i><small>${i + 1}</small>`;
          return v
            ? `<a href="${url(panel, { year: year(), month: mm, ...options }, route)}" title="${label}" aria-label="${title} ${label}" ${state.panel === panel && month === mm ? 'aria-current="true"' : ''}>${body}</a>`
            : `<span title="${future ? '' : label}">${body}</span>`;
        })
        .join('')}</div></div>`;
  }
  function fundSide(dataset, { charts, note }) {
    const changes = dataset.changes[state.ch].slice(0, 4);
    return `<section class="card board-side month-panel">${charts}<p class="board-note">${year()} 年 · ${note}</p></section>
    <section class="card board-side changes"><div class="board-cap"><h2>管理人变更</h2><a href="${url('daily', { kind: '变更申请', range: 'all' })}">变更申请${icon('right')}</a></div>
    ${changes.map((r) => `<button class="change-line" data-item="${esc(r.id)}" title="${esc(r.title)}"><time>${r.date.slice(0, 4) === info.today.slice(0, 4) ? shortDay(r.date) : r.date.replaceAll('-', '/')}</time><span><b>${esc(orgLabel(orgs[r.org]))}</b><small>${esc(r.title)}</small></span></button>`).join('') || '<p class="board-note">暂无变更记录</p>'}</section>`;
  }
  function monthSelect() {
    return selection(
      'month',
      Array.from({ length: currentMonthCount() }, (_, i) => [String(i + 1).padStart(2, '0'), i + 1 + ' 月']),
      '全年',
      readMonth(),
    );
  }
  function numbers(arr) {
    return `<div class="board-stats">${arr.map(([name, n, unit, href]) => `<a href="${href}"><small>${name}</small><span><b>${fmt(n)}</b> ${unit}</span></a>`).join('')}</div>`;
  }
  const custURL = (opts) => esc(target({ view: 'custody', year: year(), ...opts }, true));
  const filterMonth = (rows) => rows.filter((r) => !readMonth() || r.date.slice(5, 7) === readMonth());
  function subHeader(labels) {
    return `<div class="roster-row roster-head">${labels.map((label) => `<span>${label}</span>`).join('')}</div>`;
  }
  const matchesRoster = (key, broker) =>
    has(broker ? key + ' ' + shortBroker(key) : orgText(orgs[key]), state.find);
  function roster(rows, pool, broker) {
    const groups = broker ? distribution(rows, custName) : distribution(rows, byManager, pool);
    const result = groups.filter((g) => matchesRoster(g.key, broker));
    const top = Math.max(1, result[0]?.items.length || 0);
    const header = broker
      ? ['托管机构', '托管产品', '管理人', '最近备案']
      : ['管理人', '新备案', '托管机构 · 产品数', '最近备案'];
    const status = unique(rows, byManager);
    const lead = `<div class="roster-info">${state.find ? `匹配 ${result.length} 家` : broker ? `${fmt(rows.length)} 只产品 · ${status} 家管理人` : `${pool.length} 家${state.scope ? '' : '（含历史 ' + pool.filter((k) => orgs[k].stale).length + ' 家）'} · ${status} 家有备案`}<a href="${custURL({ level: 'matrix', scope: state.scope, month: readMonth() })}">管理人 × 托管人${icon('right')}</a></div>`;
    if (!result.length) return lead + noMatch();
    return (
      lead +
      subHeader(header) +
      chunks(result, 14, (items) =>
        items
          .map(({ key, items, name }) => {
            const count = items.length,
              mostRecent = items[0]?.date;
            const opts = broker ? { broker: key } : { manager: key };
            const jump = url('products', { year: year(), month: readMonth(), scope: state.scope, ...opts });
            const label = broker ? shortBroker(name) : orgLabel(orgs[key]);
            const badge = broker ? '' : orgs[key].stale ? '历史名单' : orgs[key].scope;
            const custodians = broker ? [] : distribution(items, custName);
            const cells = broker
              ? `<a class="broker-count" href="${custURL({ level: 'managers', ...opts, scope: state.scope, month: readMonth() })}">${unique(items, byManager)} 家${icon('right')}</a>`
              : custodians
                  .slice(0, 2)
                  .map(
                    (c) =>
                      `<a class="cust-link" href="${url('products', { year: year(), month: readMonth(), scope: state.scope, manager: key, broker: c.key })}" title="${esc(c.key)}">${esc(shortBroker(c.key))} <b>${c.items.length}</b></a>`,
                  )
                  .join('') +
                (custodians.length > 2
                  ? `<a class="cust-more" href="${jump}">+${custodians.length - 2} 家</a>`
                  : '');
            const head = broker
              ? `<a href="${jump}" title="${esc(name)}">${esc(label)}</a>`
              : `<button data-org="${esc(key)}" title="${esc(name)}">${esc(label)}</button>`;
            const meter = `<b>${count}</b><i><em style="width:${(100 * count) / top}%"></em></i>`;
            return `<div class="roster-row"><div class="roster-name">${head}${badge ? `<small>${esc(key)} · ${esc(badge)}</small>` : ''}</div>
        ${count ? `<a class="roster-meter" href="${jump}" aria-label="${esc(label)} ${count} 只产品">${meter}</a>` : `<span class="roster-meter">${meter}</span>`}
        <div class="cust-group">${cells || '—'}</div>${mostRecent ? `<button class="newest" data-item="${esc(items[0].id)}" title="${esc(items[0].title)}">${shortDay(mostRecent)}${icon('right')}</button>` : '<span class="newest">—</span>'}</div>`;
          })
          .join(''),
      )
    );
  }

  function secView(allProducts) {
    const panel = state.panel;
    const all = years(allProducts);
    const managers = Object.keys(orgs).filter((k) => orgs[k].kind === 'sec');
    const fresh = managers.filter((k) => !orgs[k].stale);
    const old = all.filter((r) => orgs[r.org].stale).length;
    const stats = numbers([
      ['当前管理人', fresh.length, '家', url('managers', { year: year(), scope: 'live' })],
      ['年内有备案', unique(all, byManager), '家', url('managers', { year: year() })],
      ['年内新备案', all.length, '只', url('products', { year: year() })],
      ['托管机构', unique(all, custName), '家', url('brokers', { year: year() })],
    ]);
    const pool = managers.filter((k) => scopeMatches(orgs[k], state.scope));
    const basis = all.filter((r) => pool.includes(r.org));
    const scope = selection(
      'scope',
      {
        live: '当前名单',
        historic: '历史名单',
        registered: '陕西注册',
        local: '陕西注册或办公',
        related: '陕西关联',
      },
      '含历史名单',
      state.scope,
    );
    const products = panel === 'products';
    const broker = panel === 'brokers';
    let controls =
      scope +
      monthSelect() +
      search(products ? '查产品、管理人或托管人' : broker ? '查托管机构' : '查管理人或登记编号');
    let content = '';
    let series;
    const query = { scope: state.scope, find: state.find };
    if (products) {
      const man = state.manager,
        provider = state.broker;
      Object.assign(query, { manager: man, broker: provider });
      if (man && Object.hasOwn(orgs, man))
        controls += `<span class="filter-badge">${esc(orgLabel(orgs[man]))}</span>`;
      if (provider) controls += `<span class="filter-badge">${esc(shortBroker(provider))}</span>`;
      series = basis.filter(
        (r) =>
          (!man || man === r.org) &&
          (!provider || provider === custName(r)) &&
          has(
            [r.number, r.title, orgText(orgs[r.org]), custName(r), shortBroker(custName(r))].join(' '),
            state.find,
          ),
      );
      const hits = filterMonth(series);
      const detail = custURL({
        level: 'products',
        manager: man,
        broker: provider,
        scope: state.scope,
        month: readMonth(),
        text: state.find,
      });
      content = `<div class="roster-info">${hits.length} 只产品 · ${unique(hits, byManager)} 家管理人<a href="${detail}">托管明细与导出${icon('right')}</a></div>`;
      content += hits.length
        ? chunks(hits, 16, (part) => part.map((r) => filingRow(r, true)).join(''))
        : noMatch();
    } else {
      series = basis.filter((r) => matchesRoster(broker ? custName(r) : r.org, broker));
      content = roster(filterMonth(basis), pool, broker);
    }
    const html =
      stats +
      filters(controls) +
      '<div id="month-slot"></div>' +
      content +
      `<p class="board-footer">年内统计含历史名单 ${managers.length - fresh.length} 家的 ${old} 只备案产品。备案来自基金业协会，托管人按公示列示，无法由此推断证券开户或交易席位。</p>`;
    const charts = monthBars(series, state.find ? panel : 'products', '按月新备案', '只', query);
    const note = Object.values(query).some(Boolean)
      ? '按当前筛选范围统计全年各月的备案。'
      : '按中基协备案日期，含历史名单产品。';
    return { html, charts, note, visible: filterMonth(series) };
  }
  function filingRow(r, sec = false) {
    const o = orgs[r.org],
      unit = sec ? shortBroker(custName(r)) : r.kind;
    return `<article class="project-row filing-row">
    <time>${shortDay(r.date)}</time><div class="project-copy"><button data-item="${esc(r.id)}" title="${esc(r.title)}">${esc(r.title)}</button>
    <p>${esc(r.number || '')}<button data-org="${esc(r.org)}">${esc(orgLabel(o))}${o.stale ? '（历史）' : ''}</button></p></div>
    <button class="project-badge" data-item="${esc(r.id)}">${esc(unit)}${icon('right')}</button></article>`;
  }
  function projectRow(r) {
    const f = r.funding,
      past = r.kind === '被投企业融资';
    const old = f && f.reported && f.reported.slice(0, 4) < r.date.slice(0, 4);
    const label = past
      ? '被投企业再融资'
      : r.kind === '机构领投'
        ? '机构领投'
        : r.matched
          ? '已关联产品'
          : '下投披露';
    const name = r.target || r.title;
    const round = f?.round || r.stage || '';
    const detail = f ? [f.investor, f.role].filter(Boolean).join(' · ') : r.title;
    const amount = f?.amount || '';
    const copy = [
      detail,
      f?.contribution ? '出资 ' + f.contribution : '',
      old ? f.reported + ' 往年已报' : '',
    ]
      .filter(Boolean)
      .join('　');
    return `<article class="project-row ${past ? 'prior' : ''}"><time>${shortDay(r.date)}</time>
      <div class="project-copy"><button data-item="${esc(r.id)}" title="${esc(r.title)}">${esc(name)}${round ? `<span>${esc(round)}</span>` : ''}</button>
      <p title="${esc(copy)}">${important(copy)}</p></div>
      <button class="project-badge" data-item="${esc(r.id)}">${amount ? `<b>${esc(amount)}</b>` : ''}<span>${label}${icon('right')}</span></button></article>`;
  }
  function peView(dataset) {
    const panel = state.panel,
      scope = state.scope;
    const filings = panel === 'filings',
      projects = panel === 'projects';
    const entries = years(dataset.rows),
      deals = entries.filter((r) => r.kind === '基金下投');
    const prior = entries.filter((r) => r.kind === '被投企业融资'),
      lead = entries.filter((r) => r.kind === '机构领投');
    const issued = entries.filter((r) => r.kind === '产品备案'),
      linked = entries.filter((r) => r.kind === '陕西关联备案');
    const old = (r) => r.funding?.reported && r.funding.reported.slice(0, 4) < r.date.slice(0, 4);
    const stats = numbers([
      ['下投披露', deals.length, '条', url('investments', { year: year() })],
      ['被投企业再融资', prior.length, '条', url('projects', { scope: 'prior', year: year() })],
      ['产品备案', issued.length, '只', url('filings', { scope: 'local', year: year() })],
      ['另有陕西关联', linked.length, '只', url('filings', { scope: 'linked', year: year() })],
    ]);
    const opts = filings
      ? { local: '本地管理人', linked: '陕西关联' }
      : projects
        ? { invested: '基金下投', prior: '被投企业再融资', lead: '机构领投' }
        : { matched: '已关联具体产品', current: '排除往年已报', old: '仅往年已报' };
    const choices = {
      prior,
      lead,
      local: issued,
      linked,
      invested: deals,
      matched: deals.filter((r) => r.matched),
      current: deals.filter((r) => !old(r)),
      old: deals.filter(old),
    };
    const basis = Object.hasOwn(opts, scope)
      ? choices[scope]
      : filings
        ? [...issued, ...linked]
        : projects
          ? [...deals, ...prior, ...lead]
          : deals;
    const series = basis.filter((r) =>
      has(
        [
          r.title,
          r.target,
          r.stage,
          r.note,
          r.number,
          orgText(orgs[r.org]),
          ...Object.values(r.funding || {}),
        ].join(' '),
        state.find,
      ),
    );
    const hits = filterMonth(series).sort((a, b) => b.date.localeCompare(a.date));
    const help = filings
      ? '陕西关联产品单列，不计入本地管理人备案。'
      : projects
        ? '原投资机构是否参与新一轮，以该轮披露为准。'
        : `${hits.filter((r) => r.matched).length} 条已关联具体产品，${hits.filter(old).length} 条往年已报。`;
    const nav = filters(
      selection('scope', opts, filings ? '全部备案' : projects ? '全部融资' : '全部下投', scope) +
        monthSelect() +
        search(filings ? '查产品、编号或管理人' : '查企业、投资方或轮次'),
    );
    const period = readMonth() ? monthBounds(year() + '-' + readMonth()) : annualPeriod(year());
    const filingLink = (kind, label) =>
      `<a href="${url('daily', { kind, ...period, text: state.find })}">${label}${icon('right')}</a>`;
    const details = filings
      ? `<span class="filing-links">${scope === 'linked' ? '' : filingLink('产品备案', '本地明细')}${scope === 'local' ? '' : filingLink('陕西关联备案', '关联明细')}</span>`
      : '<a href="#tracks?scope=projects">项目进度与出资明细' + icon('right') + '</a>';
    const caption = `<div class="roster-info"><span>${hits.length} ${filings ? '只' : '条'}<span class="scope-caution"> · ${help}</span></span>${details}</div>`;
    const list = hits.length
      ? chunks(hits, 14, (part) => part.map((r) => (filings ? filingRow(r) : projectRow(r))).join(''))
      : noMatch();
    const html =
      stats +
      nav +
      '<div id="month-slot"></div>' +
      caption +
      list +
      `<p class="board-footer">${filings ? '产品按备案日期收录，陕西关联备案按产品名称或设立披露核对。' : '按披露日收录，融资额与单家机构出资分列。多轮披露不等于新增项目数，签约或在册股东信息也不表示已实缴。'} <a href="${url('daily', { kind: '融资线索', range: 'all' })}">待核融资线索</a></p>`;
    const selected = panel === 'investments';
    const query = { scope, find: state.find };
    const shown = selected ? series : deals;
    const carried = shown.filter(old).length;
    const charts =
      monthBars(shown, 'investments', '按月下投披露', '条', selected ? query : {}) +
      monthBars(
        filings ? series : issued,
        'filings',
        filings && scope === 'linked' ? '按月关联备案' : '按月产品备案',
        '只',
        filings ? query : { scope: 'local' },
      );
    const note = `下投按披露月，同轮合计一条。${carried ? '其中 ' + carried + ' 条往年已报。' : ''}${!filings || scope === 'local' ? '备案只计本地管理人。' : scope === 'linked' ? '仅计陕西关联备案。' : '备案含陕西关联产品。'}`;
    return { html, charts, note, visible: hits };
  }
  async function renderBoard(s) {
    lastContent = [];
    viewType = '';
    visibleCases.clear();
    const data = await load(s.ch === 'listed' ? 'board-listed' : 'board-funds');
    const products = s.ch === 'sec' ? await load('custody') : [];
    if (s !== state) return '';
    if (s.ch === 'listed') return listedView(data);
    const sec = s.ch === 'sec';
    const view = sec ? secView(products) : peView(data);
    // Keep the banner in the same reporting period and selection as the list.
    const details = new Map(recent.map((r) => [r.id, r]));
    highlights = featureRows(
      view.visible.slice(0, 60).map(
        (r) =>
          details.get(r.id) || {
            ...r,
            tags: [s.ch],
            kind: sec ? '产品备案' : r.kind,
            headline: r.kind === '基金下投' ? r.title : undefined,
          },
      ),
    );
    spotlight = 0;
    showFeature();
    const tool = sec
      ? `<a class="muted-link" href="${custURL({ level: 'matrix' })}">托管矩阵${icon('right')}</a>`
      : `<a class="muted-link" href="#tracks?scope=projects">项目档案${icon('right')}</a>`;
    return `<div class="columns daily boards ${s.ch}-board">
      <section class="card read-board"><div class="board-bar">${tabs()}<div>${yearSelect()}${tool}</div></div>
      ${view.html}</section>
      <aside class="sidebar">${fundSide(data, view)}</aside></div>`;
  }
  function clear() {
    visibleCases.clear();
  }
  matchMedia('(max-width: 1079px)').addEventListener('change', (ev) => {
    const chart = $('#month-slot .month-panel');
    if (chart && !ev.matches) {
      $('.boards .sidebar').prepend(chart);
      $('[data-month-toggle]').setAttribute('aria-expanded', 'false');
    }
  });
  document.addEventListener('submit', (ev) => {
    if (!ev.target.matches('.board-search')) return;
    ev.preventDefault();
    goto({ find: $('input', ev.target).value.trim(), node: '' }, false, false, false);
  });
  document.addEventListener(
    'search',
    (ev) => {
      if (ev.target.closest('.board-search') && !ev.target.value) goto({ find: '' }, false, false, false);
    },
    true,
  );
  document.addEventListener('click', (ev) => {
    for (const menu of $$('#nav details[open]'))
      if (!menu.contains(ev.target) || ev.target.closest('a')) menu.open = false;
    if (
      ev.target.closest('.board-clear') &&
      !ev.metaKey &&
      !ev.ctrlKey &&
      !ev.shiftKey &&
      !ev.altKey &&
      ev.button === 0
    ) {
      ev.preventDefault();
      goto({ view: 'feed', ch: state.ch, panel: state.panel, year: state.year }, true, false, false);
      return;
    }
    const btn = ev.target.closest('button');
    if (!btn) return;
    if (btn.hasAttribute('data-month-toggle')) {
      const slot = $('#month-slot'),
        chart = $('.month-panel'),
        open = !slot.contains(chart);
      (open ? slot : $('.boards .sidebar')).prepend(chart);
      btn.setAttribute('aria-expanded', String(open));
    }
    if (btn.hasAttribute('data-tease')) {
      const box = btn.closest('.teaser'),
        items = $$('.preview-slide', box);
      const idx = (Number(box.dataset.preview) + Number(btn.dataset.tease) + items.length) % items.length;
      box.dataset.preview = String(idx);
      items.forEach((el, i) => (el.hidden = i !== idx));
      $('.mini-turn span', box).textContent = `${idx + 1} / ${items.length}`;
    }
    const card = btn.closest('[data-track-key]');
    if (card && (btn.hasAttribute('data-point') || btn.hasAttribute('data-shift'))) {
      const index = btn.hasAttribute('data-point')
        ? Number(btn.dataset.point)
        : Number(card.dataset.index) + Number(btn.dataset.shift);
      movePoint(card, index);
    }
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape')
      for (const d of $$('#nav details[open]')) {
        d.open = false;
        $('summary', d).focus();
      }
  });
  return {
    lanes,
    nav,
    tabs,
    routeFields,
    renderBoard,
    isBoard,
    isPrimary,
    groupDaily,
    dailySide,
    clear,
    caseURL,
    quickLabel,
  };
})();
