'use strict';

// Only link a role to a specific reviewed transaction or to the source filing
// itself. Seeing the same issuer in two documents does not connect them.
const Partners = (() => {
  const scopes = { mandate: '承办与财顾', review: '核查与署名', advice: '其他顾问', open: '待核实' };
  const unknown = {
    buyback: '回购开户券商',
    employee: '员工持股开户券商',
    exercise: '自主行权主办券商',
    incentive: '激励合作券商',
    ma: '并购财务顾问',
    reorg: '重整财务顾问',
  };
  const notesKey = 'sx-institutions:broker-leads:1';
  const index = new Map();
  let book, pending;
  const url = (opts = {}) => esc(target({ view: 'feed', ch: 'listed', panel: 'agents', ...opts }, true));
  const label = (r) => book?.roles?.[r.role] || unknown[r.role] || '合作机构';
  const stamp = (d) => d.slice(5).replace('-', '/');
  const dateOf = (r) => r.proofs.reduce((d, p) => (d > p[1] ? d : p[1]), r.date || '');
  function unique(rows, key) {
    return [...new Set(rows.map((r) => r[key]).filter(Boolean))];
  }
  async function prepare() {
    if (info?.version < 20 || book) return;
    if (!pending)
      pending = load('partners')
        .then((data) => {
          book = data;
          for (const row of book.rows)
            for (const id of new Set([...row.items, ...row.proofs.map((p) => p[0])])) {
              if (!index.has(id)) index.set(id, []);
              index.get(id).push(row);
            }
        })
        .catch(() => {
          pending = null;
        });
    return pending;
  }
  const matching = (e) => (index.get(e.id) || []).filter((r) => r.org === e.org);
  function link(p, full = false) {
    const [, date, page, title, href] = p;
    const val = page ? '第 ' + page + ' 页' : href.startsWith('https://bond.sse.com.cn/') ? '交易所项目页' : '公告标题';
    const body = full
      ? `<time>${date}</time><span>${esc(title)}</span><small>${val} ↗</small>`
      : `${stamp(date)} · ${val} ↗`;
    return external(href + (page ? '#page=' + page : ''), body, full ? 'role-proof' : 'role-source');
  }
  function openRole(e) {
    const subject = [namedStory(e), e.title].join(' '),
      lane = e.lane || e.biz;
    if (lane === 'buyback' && !/质押|注销限制性股票|限制性股票回购|业绩补偿/.test(subject)) return 'buyback';
    if (lane === 'employees') {
      if (/员工持股/.test(subject)) return 'employee';
      if (/股票期权|自主行权/.test(subject) && !/集中行权/.test(subject)) return 'exercise';
      if (/激励|限制性股票/.test(subject)) return 'incentive';
    }
    if (lane === 'deals') {
      if (/重整/.test(subject)) return 'reorg';
      if (/重大资产|重组|购买资产|收购|资产出售/.test(subject)) return 'ma';
    }
    return '';
  }
  const localId = (e, role) => [e.org, role, e.story || e.id].join('|');
  function getLead(key) {
    try {
      const lead = JSON.parse(localStorage.getItem(notesKey))?.[key];
      if (typeof lead === 'string' && lead.length <= 42) return lead;
    } catch {}
    return '';
  }
  const firmText = (r) => (r.firm ? shortBroker(r.firm) : '待核实');
  function inline(e) {
    if (!book) return '';
    const roles = matching(e);
    const rolesHtml = roles
      .map(
        (r) => `<span class="agent-inline ${r.tier}"><span>${label(r)}</span>
      <a href="${url({ company: e.org, year: r.proofs[0][1].slice(0, 4), scope: r.tier, kind: r.role })}" title="${esc(r.firm || r.summary)}">${esc(firmText(r))}${icon('right')}</a>
      ${link(r.proofs[0])}</span>`,
      )
      .join('');
    if (rolesHtml) return rolesHtml;
    const role = openRole(e);
    if (!role) return '';
    return `<span class="agent-inline open"><a href="${url({ company: e.org, year: e.date.slice(0, 4), scope: 'open' })}">${unknown[role]}待核实${icon('right')}</a></span>`;
  }
  function detail(e) {
    if (!book) return '';
    const roles = matching(e),
      missing = openRole(e);
    if (!roles.length && !missing) return '';
    let body = roles
      .map(
        (
          r,
        ) => `<div class="role-note ${r.tier}"><div><span>${label(r)}</span><strong>${esc(r.firm || '待核实')}</strong></div>
      <p>${esc(r.summary)}</p>${link(r.proofs[0], true)}</div>`,
      )
      .join('');
    if (!roles.some((r) => r.tier === 'mandate' || r.tier === 'open') && missing) {
      const lead = getLead(localId(e, missing));
      body += `<p class="role-gap">${unknown[missing]}尚未核实。${lead ? '本机线索为 ' + esc(lead) + '，未经公告确认。' : ''}</p>`;
    }
    return `<section class="role-details"><div class="role-heading">相关机构<a href="${url({ company: e.org, year: e.date.slice(0, 4) })}">公司合作记录 ${icon('right')}</a></div>${body}</section>`;
  }
  // Build a follow-up list from relevant existing cases. Missing evidence is
  // never counted in a broker's disclosed coverage.
  function gaps(board, rows) {
    const grouped = new Map(),
      explicit = new Set();
    const key = (e) => JSON.stringify([e.org, e.lane, e.story || e.id]);
    const byId = new Map(board.map((e) => [e.id, e]));
    for (const r of rows)
      if (r.tier === 'open' || r.tier === 'mandate')
        for (const id of r.items) {
          const e = byId.get(id);
          if (!e) continue;
          // Exercise periods are independent within a single option plan.
          if (r.role === 'exercise') explicit.add(e.id);
          else explicit.add(key(e));
        }
    for (const e of board) {
      const role = openRole(e);
      if (!role || explicit.has(key(e)) || explicit.has(e.id)) continue;
      const k = key(e);
      if (!grouped.has(k)) grouped.set(k, []);
      grouped.get(k).push(e);
    }
    return [...grouped.values()].map((group) => {
      const e = group[0],
        role = openRole(e);
      const name = namedStory(e).split(' · ').slice(1).join(' · ') || namedStory(e) || e.title;
      return {
        org: e.org,
        tier: 'open',
        firm: '',
        role,
        subject: name,
        proofs: [],
        items: group.map((r) => r.id),
        date: e.date,
        summary:
          role === 'exercise'
            ? '本组其他披露尚未核到对应的行权服务。各授予批次及行权期分开核对。'
            : role === 'buyback'
              ? '尚未核到该次回购的开户券商。贷款银行和登记结算机构只作原文参考。'
              : role === 'employee'
                ? '尚未核到该计划的开户券商。请关注开户、过户或出售进展。'
                : role === 'incentive'
                  ? '尚未核到该期激励的合作券商。需核对授予、归属或行权安排。'
                  : '尚未核到本次交易的财务顾问。可继续核对交易报告书和实施公告。',
      };
    });
  }
  function localForm(r, point) {
    if (!point || r.tier !== 'open') return '';
    const key = localId(point, r.role),
      lead = getLead(key);
    return `<details class="agent-local"><summary>${lead ? '个人线索 · ' + esc(lead) + '（未核实）' : '补充个人线索'}</summary>
      <form data-lead="${esc(key)}" autocomplete="off">
        <input aria-label="券商名称" placeholder="券商名称" value="${esc(lead)}" required maxlength="42" autocomplete="off">
        <button type="submit">保存</button>${lead ? '<button type="button" data-lead-erase>删除</button>' : ''}
        <small>仅存本浏览器，清除网站数据即删除。请勿填写姓名、账号或其他敏感信息。个人线索不参与公开统计。</small>
      </form></details>`;
  }
  function card(r, byId, year) {
    const o = orgs[r.org],
      e = r.items.map((id) => byId.get(id)).find(Boolean);
    const primary = r.proofs[0];
    const date = dateOf(r);
    const trail = e
      ? `<a class="role-route" href="${Boards.caseURL(e.org, e.lane, { year, node: e.id })}">事项进度${icon('right')}</a>`
      : '';
    const citation = primary
      ? link(primary)
      : e
        ? `<button class="role-source" data-item="${esc(e.id)}">看公告${icon('right')}</button>`
        : '';
    const evidence = r.proofs.length
      ? `<details class="agent-files"><summary>${r.proofs.length} 份出处 ${icon('down')}</summary><div>${r.proofs.map((p) => link(p, true)).join('')}</div></details>`
      : '';
    const corp = `<a class="agent-org" href="${url({ company: r.org, year })}">${esc(o.name)}</a>`;
    const institution = r.firm
      ? `<a class="agent-firm" href="${url({ broker: r.firm, year })}" title="${esc(r.firm)}">${esc(firmText(r))}</a>`
      : '<span class="agent-firm">待核实</span>';
    return `<article class="agent-row ${r.tier}" data-issuer="${r.org}" data-mandate="${r.role}">
      <div class="agent-names">${corp}<span class="agent-role">${esc(label(r))}</span>${institution}<time title="最近一份相关披露">${stamp(date)}</time></div>
      <h3>${esc(r.subject)}</h3><p>${esc(r.summary)}</p>
      <div class="agent-tools">${citation}${evidence}${trail}</div>${localForm(r, e)}</article>`;
  }
  function panel(rows, year) {
    const mandates = rows.filter((r) => r.tier === 'mandate');
    const list = unique(mandates, 'firm')
      .map((firm) => [
        firm,
        unique(
          mandates.filter((r) => r.firm === firm),
          'org',
        ).length,
      ])
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'zh'));
    const lead = list.length
      ? `<section class="card board-side agent-side"><div class="board-cap"><h2>券商覆盖</h2><span>上市公司数</span></div>
      ${list
        .map(
          ([
            firm,
            n,
          ]) => `<a href="${url({ year, broker: firm, scope: 'mandate' })}" class="agent-bar"><span>${esc(shortBroker(firm))}</span>
        <i><em style="width:${(100 * n) / list[0][1]}%"></em></i><b>${n}</b></a>`,
        )
        .join('')}
      <p>按本年度已核实的承办、财顾等角色统计，同一家上市公司在同一券商只计一次。</p></section>`
      : '';
    return `<aside class="sidebar">${lead}<section class="card board-side agent-side"><div class="board-cap"><h2>怎样核对</h2></div>
      <p>优先查看原文页码，核对项目、角色与授予期次。署名和核查文件单独列出。</p>
      <p>回购贷款、开户、行权可能由不同机构负责。待核实只表示缺少对应证据。</p>
      ${info.revisions.underwriting ? '<a href="#opportunities?kind=debt&amp;level=underwriting" class="muted-link">查陕西债券承办' + icon('right') + '</a>' : ''}
      <a href="#alerts" class="muted-link">查看业务提醒${icon('right')}</a></section></aside>`;
  }
  function page(data, tools) {
    const { tabs, search, filters, yearSelect, noMatch } = tools,
      year = tools.year();
    if (!book) return `<div class="card read-board"><div class="board-bar">${tabs()}</div>${fail()}</div>`;
    const board = data.rows.filter((e) => e.date.startsWith(year));
    const byId = new Map(board.map((e) => [e.id, e]));
    const records = book.rows
      .map((row) => ({ ...row, proofs: row.proofs.filter((p) => p[1].startsWith(year)) }))
      .filter((r) => r.proofs.length);
    const all = [...records, ...gaps(board, records)];
    const roles = { ...unknown, ...book.roles };
    const options = unique(all, 'role')
      .map((k) => [k, roles[k]])
      .sort((a, b) => a[1].localeCompare(b[1], 'zh'));
    const firms = unique(records, 'firm')
      .map((f) => [f, shortBroker(f)])
      .sort((a, b) => a[1].localeCompare(b[1], 'zh'));
    const companies = Object.entries(orgs)
      .filter(([id, o]) => o.kind === 'listed')
      .map(([id, o]) => [id, o.name + ' · ' + id])
      .sort((a, b) => a[1].localeCompare(b[1], 'zh'));
    const narrowed = all.filter(
      (r) =>
        (!state.company || state.company === r.org) &&
        (!state.broker || state.broker === r.firm) &&
        (!state.kind || state.kind === r.role) &&
        (!state.find ||
          has(
            [
              orgText(orgs[r.org]),
              label(r),
              r.subject,
              r.summary,
              r.firm,
              firmText(r),
              ...r.proofs.map((p) => p[3]),
            ].join(' '),
            state.find,
          )),
    );
    const order = Object.keys(scopes),
      totals = Object.fromEntries(order.map((k) => [k, narrowed.filter((r) => r.tier === k).length]));
    const selected = Object.hasOwn(scopes, state.scope)
      ? state.scope
      : order.find((k) => totals[k]) || 'mandate';
    const list = narrowed
      .filter((r) => r.tier === selected)
      .sort(
        (a, b) =>
          Number(!!b.proofs.length) - Number(!!a.proofs.length) ||
          dateOf(b).localeCompare(dateOf(a)) ||
          a.org.localeCompare(b.org),
      );
    const nav = filters(
      selection('company', companies, '全部公司', state.company) +
        selection('broker', firms, '全部机构', state.broker) +
        selection('kind', options, '全部角色', state.kind) +
        search('公司、券商或项目'),
    );
    const group = `<nav class="agent-choices" aria-label="机构角色分组">${Object.entries(scopes)
      .map(
        ([key, name]) =>
          `<a href="${esc(target({ scope: key }))}" ${key === selected ? 'aria-current="page"' : ''}>${name}<b>${totals[key]}</b></a>`,
      )
      .join('')}</nav>`;
    const notes = {
      mandate: '按文件所列角色归集，可点券商名反查服务项目。',
      review: '核查或署名只代表所列文件，不能据此推断开户或业务承办关系。',
      advice: '单列咨询机构，未计入券商覆盖。',
      open: '已披露开户等事项优先。其余是待跟进的项目，不代表已聘请券商。',
    };
    const hit = new Set();
    highlights = [];
    for (const r of list) {
      const item = r.items.map((id) => byId.get(id)).find(Boolean);
      if (!item || hit.has(r.org)) continue;
      hit.add(r.org);
      highlights.push({
        ...item,
        kind: label(r),
        headline: r.firm ? label(r) + ' · ' + firmText(r) : r.subject,
      });
      if (highlights.length === 3) break;
    }
    spotlight = 0;
    showFeature();
    return `<div class="columns daily boards agent-board"><section class="card read-board">
      <div class="board-bar">${tabs()}${yearSelect()}</div>${nav}${group}
      <div class="agent-context">${notes[selected]}</div>
      ${list.length ? chunks(list, 8, (rows) => rows.map((r) => card(r, byId, year)).join('')) : noMatch('当前分组暂无已匹配的记录')}
      <p class="board-footer">仅覆盖已收录且能核对的公开披露。日期按文件披露日列示，历史记录不代表目前仍在合作。${Object.keys(book.retry).length ? '另有 ' + Object.keys(book.retry).length + ' 份文件待补查。' : ''}</p>
    </section>${panel(records, year)}</div>`;
  }

  function save(form, value) {
    const input = $('input', form);
    if (value && (!/^[\p{Script=Han}A-Za-z ·（）()&.-]+$/u.test(value) || value.length < 2)) {
      input.setCustomValidity('请只填写券商名称，不填数字、账号或联系方式。');
      input.oninput = () => input.setCustomValidity('');
      input.reportValidity();
      return;
    }
    try {
      const data = JSON.parse(localStorage.getItem(notesKey)) || {};
      if (value) data[form.dataset.lead] = value;
      else delete data[form.dataset.lead];
      localStorage.setItem(notesKey, JSON.stringify(data));
    } catch {
      say('本浏览器无法保存线索');
      return;
    }
    say(value ? '个人线索已存在本浏览器' : '已删除本机线索');
    render(false);
  }
  document.addEventListener('submit', (ev) => {
    if (!ev.target.matches('form[data-lead]')) return;
    ev.preventDefault();
    const value = $('input', ev.target).value.trim();
    if (value) save(ev.target, value);
  });
  document.addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-lead-erase]');
    if (btn) save(btn.closest('form'), '');
  });
  return { page, inline, url, prepare, detail };
})();
