'use strict';

// This is a per-browser work list. Only stable bulletin IDs, versions and
// settings are stored locally. No account or server-side recipient is needed.
const Inbox = (() => {
  const key = 'sx-institutions:worklist:1';
  const names = { pending: '待查看', follow: '跟进中', done: '已处理', all: '全部业务' };
  let feed,
    ready,
    record,
    ephemeral = false,
    pageIds = [],
    undo;
  const sinceDefault = () =>
    plusDays(info.today, -13) < '2026-01-01' ? '2026-01-01' : plusDays(info.today, -13);
  const allowed = () => Object.keys(Boards.lanes);
  const active = () => info?.version >= 20;
  function read() {
    try {
      const saved = JSON.parse(localStorage.getItem(key));
      if (
        saved &&
        typeof saved === 'object' &&
        typeof saved.since === 'string' &&
        Array.isArray(saved.types) &&
        saved.actions &&
        typeof saved.actions === 'object'
      ) {
        const words = Array.isArray(saved.words)
          ? saved.words
              .filter((w) => typeof w === 'string' && compact(w).length >= 2 && w.length <= 32)
              .slice(0, 12)
          : [];
        const types = saved.types.filter((k) => Object.hasOwn(Boards.lanes, k));
        return {
          since: /^\d{4}-\d\d-\d\d$/.test(saved.since) ? saved.since : sinceDefault(),
          types: types.length || words.length ? types : allowed(),
          words,
          stars: !!saved.stars,
          actions: { ...saved.actions },
        };
      }
    } catch {
      ephemeral = true;
    }
    return record || { since: sinceDefault(), types: allowed(), words: [], stars: false, actions: {} };
  }
  function save() {
    try {
      localStorage.setItem(key, JSON.stringify(record));
      ephemeral = false;
    } catch {
      ephemeral = true;
    }
    badge();
  }
  const terms = (raw) => [
    ...new Set(
      String(raw || '')
        .split(/[\s,，、;；]+/)
        .map((w) => w.trim())
        .filter(Boolean),
    ),
  ];
  let incomplete = '';
  async function supplement(items, preferences) {
    const { words, since, actions } = preferences;
    const kept = Object.keys(actions).filter((k) => k.startsWith('doc|'));
    if (!words.length && !kept.length) return '';
    const { also, late } = await load('signal-docs');
    const wanted = new Set(kept.map((id) => id.split('|')[1]));
    if (words.length) {
      for (const month of Object.keys(info.months)) if (month >= since.slice(0, 7)) wanted.add(month);
      for (const [month, day] of Object.values(late)) if (day >= since) wanted.add(month);
    }
    const normalized = words.map(compact);
    const months = [...wanted]
      .filter((m) => Object.hasOwn(info.months, m))
      .sort()
      .reverse();
    async function readMonth(month) {
      const file = 'docs-' + month;
      const rows = await load(file);
      if (state?.view !== 'docs') cache.delete(file);
      for (const [sid, org, date, title, url] of rows) {
        const key = 'doc|' + month + '|' + sid;
        const source = compact(title);
        const match = normalized.findIndex((w) => source.includes(w));
        const arrival = late[sid]?.[1] || date;
        const keep = Object.hasOwn(actions, key);
        const hit = match >= 0 && arrival >= since;
        if (!hit && !keep) continue;
        const entry = items.get(sid) || items.get(also[sid]);
        if (entry) {
          if (hit) {
            entry.word = words[match];
            if (arrival > entry.arrival) {
              entry.arrival = arrival;
              entry.version = late[sid]?.[2] || entry.version;
            }
          }
          if (actions[key] === 'follow' && !actions[entry.id]) actions[entry.id] = 'follow';
          continue;
        }
        items.set(key, {
          id: key,
          org,
          date,
          arrival,
          title,
          url,
          raw: sid,
          lane: 'raw',
          version: late[sid]?.[2] || 'original',
          word: hit ? words[match] : '',
        });
      }
    }
    // A failed month must not stop the rest of a year-long keyword search.
    // Retain only hits. Limit the number of live monthly catalogues.
    const missing = [];
    for (let i = 0; i < months.length; i += 3) {
      const batch = months.slice(i, i + 3);
      const responses = await Promise.allSettled(batch.map(readMonth));
      responses.forEach((result, index) => {
        if (result.status === 'rejected') missing.push(batch[index]);
      });
    }
    return missing.join('、');
  }
  function refresh() {
    const prefs = record;
    const view = $('.notice-center');
    if (view && prefs.words.length && state?.view === 'alerts' && !$('dialog[open]')) {
      view.innerHTML = '<div class="waiting" role="status">正在核对所选月份的公告标题…</div>';
    }
    const job = load('signals')
      .then(async (rows) => {
        const items = new Map(
          rows.map(([id, org, date, lane, arrival, version]) => [
            id,
            { id, org, date, lane, arrival, version },
          ]),
        );
        let failed;
        try {
          failed = await supplement(items, prefs);
        } catch {
          failed = '公告索引';
        }
        if (ready !== job) return;
        incomplete = failed;
        feed = items;
        badge();
        const focus = $('#drawer [data-control-id]');
        if (focus) focus.outerHTML = controls({ id: focus.dataset.controlId });
      })
      .catch(() => {
        if (ready !== job) return;
        ready = null;
        const chip = $('#inbox b');
        chip.textContent = '!';
        chip.hidden = false;
        $('#inbox').title = '提醒清单未载入，点击重试';
      });
    ready = job;
    return job;
  }
  async function start() {
    if (!active()) return;
    if (ready) return ready;
    record = read();
    save();
    return refresh();
  }
  const starred = (r) => marks.includes('o:' + r.org) || marks.includes('e:' + (r.raw || r.id));
  const inScope = (r) => (record.types.includes(r.lane) || !!r.word) && (!record.stars || starred(r));
  function stage(r) {
    const a = record.actions[r.id];
    if (a === 'follow') return 'follow';
    if (a === r.version) return 'done';
    // The starting day is fixed when the reader first visits. Never slide a
    // rolling cut-off over unacknowledged items. Backfills have their own date.
    if ((r.arrival >= record.since || a === 'pending') && inScope(r)) return 'pending';
    return 'other';
  }
  function stats() {
    let count = { pending: 0, follow: 0, done: 0, all: feed?.size || 0 };
    if (feed)
      for (const r of feed.values()) {
        const s = stage(r);
        if (s !== 'other') count[s]++;
      }
    return count;
  }
  function badge() {
    if (!active()) return;
    const link = $('#inbox');
    link.hidden = false;
    if (state?.view === 'alerts') link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
    if (!feed) return;
    const counts = stats(),
      n = counts.pending + counts.follow;
    const text = `业务提醒，${counts.pending} 条待查看，${counts.follow} 条跟进中`;
    link.title = text;
    link.setAttribute('aria-label', text);
    link.href = counts.pending || !counts.follow ? '#alerts' : '#alerts?scope=follow';
    const chip = $('b', link);
    chip.textContent = n > 99 ? '99+' : n;
    chip.hidden = !n && !incomplete;
    if (incomplete) {
      chip.textContent = '!';
      link.title = '未读到' + incomplete + '，请进入业务提醒重试';
      link.setAttribute('aria-label', link.title);
    }
    for (const box of $$('[data-inbox-link]')) box.outerHTML = banner();
  }
  function banner() {
    if (!feed) return '<a data-inbox-link hidden></a>';
    const counts = stats(),
      n = counts.pending + counts.follow;
    const previous = plusDays(clock() > info.today ? clock() : info.today, -7);
    const old = [...feed.values()].filter((r) => r.arrival <= previous && stage(r) === 'pending').length;
    return `<a class="card inbox-link" data-inbox-link href="${counts.pending ? '#alerts' : '#alerts?scope=follow'}" ${n ? '' : 'hidden'}><span><b>${counts.pending}</b> 条待查看</span><small>${old ? old + ' 条已满一周' : counts.follow ? counts.follow + ' 条跟进中' : '业务提醒'}</small>${icon('right')}</a>`;
  }
  function actions(r) {
    const s = stage(r);
    const button = (mode, label) =>
      `<button type="button" data-alert-do="${mode}" data-alert-key="${esc(r.id)}">${label}</button>`;
    return `<div class="signal-actions">${s === 'follow' ? button('pending', inScope(r) ? '放回待看' : '移出跟进') : button('follow', '跟进')}${s === 'done' ? button('pending', inScope(r) ? '重新提醒' : '撤销处理') : button('done', '已处理')}</div>`;
  }
  function controls(e) {
    if (!active()) return '';
    if (!feed) return e.biz ? `<div data-control-id="${esc(e.id)}"></div>` : '';
    const r = feed.get(e.id);
    if (!r) return '';
    const s = stage(r);
    return `<div class="drawer-signal" data-control-id="${esc(e.id)}"><a href="#alerts${s === 'done' || s === 'follow' ? '?scope=' + s : ''}">${s === 'other' ? '业务提醒' : names[s]}${icon('right')}</a>${actions(r)}</div>`;
  }
  function change(ids, mode) {
    if (!ephemeral) record = read();
    const before = {};
    for (const id of ids) {
      const r = feed.get(id);
      if (!r) continue;
      before[id] = record.actions[id];
      record.actions[id] = mode === 'done' ? r.version : mode;
    }
    undo = { before, after: Object.fromEntries(ids.map((id) => [id, record.actions[id]])) };
    save();
    const drawer = $('#drawer[open]');
    if (drawer) {
      const ctrl = $('[data-control-id]', drawer);
      if (ctrl) ctrl.outerHTML = controls({ id: ctrl.dataset.controlId });
      say(
        mode === 'done' ? '已处理，可在已处理列表中恢复' : mode === 'follow' ? '已加入跟进中' : '已放回待看',
      );
    } else if (state.view === 'alerts') render(false);
    else if (mode === 'follow') say('已加入跟进中');
    if (mode === 'pending' && !inScope(feed.get(ids[0]))) say('不在当前提醒范围内，可在全部业务查看');
    if (ephemeral) say('本浏览器无法保存，当前页面内有效');
  }
  function revert() {
    if (!undo) return;
    if (!ephemeral) record = read();
    for (const id of Object.keys(undo.before)) {
      if (record.actions[id] !== undo.after[id]) continue;
      if (undo.before[id] === undefined) delete record.actions[id];
      else record.actions[id] = undo.before[id];
    }
    undo = null;
    save();
    render(false);
  }
  function settings() {
    const count = Object.keys(orgs).filter(
      (id) => orgs[id].kind === 'listed' && marks.includes('o:' + id),
    ).length;
    const d = $('#alert-settings');
    d.innerHTML = `<form id="alert-form">
      <div class="notice-head"><h2 id="alert-name">设置提醒范围</h2><button type="button" data-alert-close aria-label="关闭">${icon('close')}</button></div>
      <p>勾选需要的业务。手动加入「跟进中」的事项始终保留。</p>
      <div class="topic-select">${Object.entries(Boards.lanes)
        .map(
          ([lane, label]) =>
            `<label><input type="checkbox" name="lanes" value="${lane}" ${record.types.includes(lane) ? 'checked' : ''}>${label}</label>`,
        )
        .join('')}</div>
      <label class="word-setting">追加公告标题关键词<input name="words" type="text" placeholder="如 质押式回购、可转债、华泰联合" value="${esc(record.words.join('、'))}" autocomplete="off" maxlength="220"></label>
      <p>用顿号分隔，标题含任一词就提醒。可填 12 个词，每个 2 至 32 字。关键词只保存在本浏览器。</p>
      <label class="signal-stars"><input type="checkbox" name="stars" ${record.stars ? 'checked' : ''}>只提醒已关注的公司或公告</label>
      <p>已关注 ${count} 家上市公司。可点公司名，在档案中加星。</p>
      <label class="date-setting">开始收录日<input name="since" type="date" min="2026-01-01" max="${info.today}" required value="${esc(record.since)}"></label>
      <p>收录日不随时间往后移动。晚到的公告按首次收录日提醒。修改范围不会删除已处理的记录。</p>
      <div class="notice-foot"><button type="button" class="btn" data-alert-default>恢复默认</button><button type="submit" class="btn signal-primary">保存范围</button></div></form>`;
    d.showModal();
    $('[data-alert-close]', d).onclick = () => d.close();
    $('[data-alert-default]', d).onclick = () => {
      for (const cb of $$('[name=lanes]', d)) cb.checked = true;
      $('[name=words]', d).value = '';
      $('[name=words]', d).setCustomValidity('');
      $('[name=stars]', d).checked = false;
      $('[name=since]', d).value = sinceDefault();
    };
    $('form', d).onsubmit = (e) => {
      e.preventDefault();
      const form = new FormData(e.currentTarget),
        types = form.getAll('lanes');
      const words = terms(form.get('words')),
        input = $('[name=words]', d);
      const reason =
        !types.length && !words.length
          ? '请选择业务或填写关键词。'
          : words.length > 12 || words.some((w) => compact(w).length < 2 || w.length > 32)
            ? '最多 12 个关键词，每个 2 至 32 字。'
            : '';
      input.setCustomValidity(reason);
      e.currentTarget.oninput = () => input.setCustomValidity('');
      if (reason) {
        input.reportValidity();
        return;
      }
      const stars = form.has('stars');
      if (!ephemeral) record = read();
      record = { ...record, since: String(form.get('since')), types, stars, words };
      d.close();
      save();
      refresh();
      if (location.hash === '#alerts') render(false);
      else goto({ view: 'alerts' }, true);
    };
  }
  async function page() {
    const s = state;
    lastContent = [];
    viewType = '';
    if (!active()) return fail();
    await start();
    if (!feed) return fail();
    const data = await load('board-listed');
    if (s !== state) return '';
    const today = clock() < info.today ? info.today : clock();
    const mode = Object.hasOwn(names, s.scope) ? s.scope : 'pending',
      counts = stats();
    const topic = Object.hasOwn(Boards.lanes, s.business) ? s.business : '';
    const age = (r) => Math.max(0, Math.round((Date.parse(today) - Date.parse(r.arrival)) / 86400000));
    const byId = new Map(data.rows.map((e) => [e.id, e]));
    const rows = [...feed.values()].filter((r) => mode === 'all' || stage(r) === mode);
    const relevant = rows.filter(
      (r) =>
        (!topic || r.lane === topic) &&
        (!s.text ||
          has(
            [
              orgText(orgs[r.org]),
              r.title,
              r.word,
              byId.get(r.id)?.title,
              byId.get(r.id)?.note,
              byId.get(r.id)?.story,
              Boards.lanes[r.lane],
            ].join(' '),
            s.text,
          )),
    );
    const hits = relevant.filter((r) => r.word).length;
    const filtered = relevant.filter(
      (r) => (s.kind !== 'hits' || r.word) && (s.level !== 'older' || age(r) >= 7),
    );
    const aged = relevant.filter((r) => (s.kind !== 'hits' || r.word) && age(r) >= 7).length;
    // Give older missed items a separate, visible way back without hiding today's updates.
    filtered.sort(
      (a, b) =>
        Number(starred(b)) - Number(starred(a)) ||
        b.arrival.localeCompare(a.arrival) ||
        b.date.localeCompare(a.date),
    );
    const controls = `<div class="notice-nav">${Object.entries(names)
      .map(
        ([k, n]) =>
          `<a href="#alerts${k === 'pending' ? '' : '?scope=' + k}" ${mode === k ? 'aria-current="page"' : ''}>${n} <b>${fmt(counts[k])}</b></a>`,
      )
      .join('')}</div>`;
    const opts = `<div class="notice-options">${selection('business', Boards.lanes, '全部业务', topic)}
       ${aged || s.level ? `<a class="notice-old" href="${esc(target({ level: s.level ? '' : 'older' }))}" aria-pressed="${s.level === 'older'}">${s.level ? '返回全部日期' : '已满 7 天 · ' + aged}</a>` : ''}
       ${hits || s.kind === 'hits' ? `<a class="word-hits" aria-pressed="${s.kind === 'hits'}" href="${esc(target({ kind: s.kind === 'hits' ? '' : 'hits', level: '' }))}">${s.kind === 'hits' ? '取消关键词筛选' : '关键词命中 · ' + hits}</a>` : ''}
       ${s.text ? `<a class="board-clear" href="${esc(target({ text: '' }))}">${esc(s.text.slice(0, 22))} ${icon('close')}</a>` : ''}
       <button class="notice-settings" data-alert-settings>${icon('filters')}提醒设置</button></div>`;
    pageIds = [];
    const list = chunks(filtered, 12, (part) => {
      pageIds = part.map((r) => r.id);
      return part
        .map((r) => {
          const e = r.raw ? r : byId.get(r.id),
            o = orgs[r.org],
            days = age(r),
            slot = stage(r);
          const category = r.raw ? '公告原题' : Boards.quickLabel(r.lane);
          const tag = r.word ? `<em class="signal-match">命中 · ${esc(r.word)}</em>` : '';
          const text = e.note && e.note !== e.title ? e.note : '';
          const when =
            r.arrival !== r.date
              ? `<small>${r.arrival.slice(5)} 收录或更新</small>`
              : days >= 7 && slot === 'pending'
                ? `<small>已过 ${days} 天</small>`
                : '';
          return `<article class="signal-row tone-${r.lane}" data-signal="${esc(r.id)}">
        <div class="signal-firm" data-category="${category}"><button data-org="${esc(r.org)}">${esc(o.name)}${starred(r) ? ' ★' : ''}</button>
          <time>${r.date.slice(0, 4) === info.today.slice(0, 4) ? r.date.slice(5) : r.date}</time>${when}</div>
        <div class="signal-copy"><span class="tag business-tag">${category}</span>
         ${r.raw ? external(r.url, esc(e.title) + ' ↗', 'signal-original') : `<button data-item="${esc(e.id)}">${esc(e.title)}</button>`}
         ${text ? `<p>${important(text)}</p>` : ''}
         <div class="signal-links">${r.raw ? '' : `<a href="${Boards.caseURL(r.org, r.lane, { year: r.date.slice(0, 4), node: r.id })}">事项进度${icon('right')}</a>`}${tag}</div></div>
        ${actions(r)}</article>`;
        })
        .join('');
    });
    const emptyText = rows.length
      ? '没有符合该筛选条件的提醒。'
      : mode === 'pending'
        ? '当前提醒范围内没有待查看的公告。'
        : mode === 'follow'
          ? '在公告下点「跟进」，以后可在这里继续。'
          : '暂无已处理的公告。';
    const status = `<div class="notice-summary"><span>${mode === 'pending' ? record.since + ' 起 · ' + (record.stars ? '只看关注 · ' : '') + record.types.length + ' 类业务' + (record.words.length ? ' · ' + record.words.length + ' 个关键词' : '') : names[mode]}　${filtered.length} 条</span>
      ${undo ? `<button data-alert-undo>撤销上次标记</button>` : ''}${mode === 'pending' && pageIds.length ? `<button data-alert-page>标记本页 ${pageIds.length} 条为已处理</button>` : ''}</div>`;
    return `<section class="card notice-center">${controls}${opts}${status}
    ${incomplete ? `<div class="notice" role="status">${esc(incomplete)} 未完整载入，关键词提醒可能不全。 <button type="button" class="btn" data-alert-retry>重试</button></div>` : ''}
    ${ephemeral ? '<div class="notice">浏览器限制了存储，处理状态只在当前页面有效。</div>' : ''}
    ${list || `<div class="board-empty"><p>${emptyText}</p><button data-alert-settings>设置提醒范围</button>　<a href="#alerts?scope=all">查看全部业务</a></div>`}
    <p class="board-footer">重点业务按事项提醒。自选关键词另查公告标题，点击原题可查看原文。打开详情不会清除提醒，点「已处理」后可再恢复。标记和偏好仅保存在本浏览器，清除网站数据会重置。网站关闭时不会发送消息。<a href="#sources">数据截至 ${info.at.slice(0, 16).replace('T', ' ')}</a></p>
    </section>`;
  }
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('button');
    if (!btn || !feed) return;
    const b = btn.dataset;
    if ('alertRetry' in b) {
      refresh();
      render(false);
      return;
    }
    if (b.alertDo) change([b.alertKey], b.alertDo);
    if ('alertUndo' in b) revert();
    if ('alertPage' in b) change(pageIds, 'done');
    if ('alertSettings' in b) settings();
  });
  window.addEventListener('storage', (e) => {
    if (!feed || ![key, storage, null].includes(e.key)) return;
    if (e.key === null || e.key === key) {
      record = null;
      record = read();
      undo = null;
      refresh();
    }
    badge();
    if (state?.view === 'alerts' && !$('dialog[open]')) render(false);
    const box = $('#drawer [data-control-id]');
    if (box) box.outerHTML = controls({ id: box.dataset.controlId });
  });
  return { start, badge, controls, page, banner };
})();
