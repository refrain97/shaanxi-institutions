'use strict';

// Public facts, their business interpretation and the reader's private follow-up are independent.
const Workbench = (() => {
  const stages = { potential: '潜在', live: '进行中', closed: '已结束' };
  const sectors = {
    tender: '证券招采',
    debt: '债券融资',
    listed: '上市公司',
    pe: '股权私募',
    sec: '证券私募',
    state: '国资与产权',
    court: '重整招募',
    ipo: '上市与融资',
  };
  const memory = 'sx-institutions:contacts:1';
  const openingDate = '2026-01-01';
  const title = (s) =>
    s.view === 'morning'
      ? s.scope === 'week'
        ? '业务周报'
        : s.from && s.from !== info.today
          ? '单日晨报'
          : '今日晨报'
      : s.view === 'opportunities'
        ? '业务机会'
        : '';
  const beijing = () => new Date(Date.now() + 28800000).toISOString().slice(0, 16).replace('T', ' ');
  const validDay = (s) =>
    /^\d{4}-\d{2}-\d{2}$/.test(s) && Number.isFinite(Date.parse(s)) && plusDays(s, 0) === s;
  const diff = (a, b) => Math.round((Date.parse(a) - Date.parse(b)) / 86400000);
  const short = (d, today = clock()) =>
    (d.slice(0, 4) === today.slice(0, 4) ? '' : d.slice(0, 4) + '/') + d.slice(5, 10).replace('-', '/');
  const link = (changes) => esc(target(changes));
  const work = (opts = {}) => esc(target({ view: 'opportunities', ...opts }, true));
  const active = (current) => (current ? ' aria-current="page"' : '');
  const byDay = (a, b) =>
    b.date.localeCompare(a.date) || (b.order || 0) - (a.order || 0) || b.id.localeCompare(a.id);
  let catalog = new Map(),
    timer = 0,
    lastCheck = '',
    display = [];
  const groupBy = (rows, key) => {
    const map = new Map();
    for (const row of rows) {
      const k = key(row);
      if (!map.has(k)) map.set(k, []);
      map.get(k).push(row);
    }
    return [...map.values()];
  };
  function months(day, count) {
    const d = new Date(day + 'T00:00Z'),
      n = d.getUTCDate();
    d.setUTCDate(1);
    d.setUTCMonth(d.getUTCMonth() + count + 1);
    d.setUTCDate(0);
    d.setUTCDate(Math.min(n, d.getUTCDate()));
    return d.toISOString().slice(0, 10);
  }
  function contacts() {
    try {
      const data = JSON.parse(localStorage.getItem(memory));
      if (!data || typeof data !== 'object') return new Map();
      const records = new Map(
        Object.entries(data).filter(
          ([k, v]) =>
            k.length <= 190 &&
            v &&
            typeof v.name === 'string' &&
            typeof v.what === 'string' &&
            (!v.next || validDay(v.next)) &&
            validDay(v.since),
        ),
      );
      if (!records.size) return records;
      // A disclosure can gain a project name after review. Keep separate appointments when
      // there were two entries for the same deal, and only persist on an explicit save.
      const origins = new Map([...records].filter(([, v]) => v.anchor).map(([k, v]) => [v.anchor, k]));
      for (const p of catalog.values()) {
        if (records.has(p.key)) continue;
        for (const r of p.points || []) {
          const old = origins.get(r.id) || r.unlinkedKey;
          if (!old || !records.has(old) || catalog.has(old)) continue;
          records.set(p.key, { ...records.get(old), anchor: r.id, name: p.name, what: p.story || p.title });
          records.delete(old);
          break;
        }
      }
      return records;
    } catch {
      return new Map();
    }
  }
  function dayTime([date, text]) {
    const time = text.match(/(?:^|\s)([01]?\d|2[0-3])(?:[:：时]([0-5]\d)|\s*时)/);
    return time ? date + ' ' + time[1].padStart(2, '0') + ':' + (time[2] || '00') : date;
  }
  const past = (stamp, now) => (stamp.length === 10 ? stamp < now.slice(0, 10) : stamp <= now);
  const weak = (r) => /目录|转载|公开报道|公告标题/.test(r.level);
  function sourceName(r) {
    if (r.level === '公开报道') return '转载待核';
    if (r.level === '公告标题') return '仅标题';
    if (/目录/.test(r.level)) return '目录线索';
    return r.source;
  }
  const dateRow = (pair) => dayTime(pair).replace(/-/g, '/');
  function entry(row, now) {
    const day = now.slice(0, 10),
      label = row.step,
      dates = row.dates || [];
    const order = (status, access, hint, next = '', can = false) => ({ status, access, hint, next, can });
    if (row.lane === 'tender') {
      if (row.status === 'closed')
        return order(
          'closed',
          label === '中标公示' ? '本轮已定标' : label,
          label === '中标公示' ? '查看中标机构，留意下一轮选聘。' : '留意重招或新的采购计划。',
        );
      if (label === '候选人公示') return order('live', '候选人公示', '本轮已过报名阶段，留意最终结果。');
      if (label === '暂停') return order('live', '项目暂停', '等恢复采购公告，再确认时间。');
      if (label === '更正' && !dates.length)
        return order('live', '时间待核', '已发布更正，按最新文件重核报名和递交时间。');
      if (row.status === 'potential')
        return order('potential', label || '选聘线索', '先核实采购范围、采购方式及资格条件。');
      const take = dates.find((d) => /获取文件截止|领标截止|报名截止/.test(d[1]));
      const bid = dates.find((d) => /投标截止|递交截止|响应截止/.test(d[1]));
      const close = bid ? dayTime(bid) : '',
        get = take ? dayTime(take) : '';
      if (close && past(close, now)) return order('closed', '递交期已过', '本轮递交已截止，结果待核。');
      if (get && past(get, now))
        return order(
          'live',
          '领标已截止',
          close ? '已领标的团队可核对递交要求，其他团队留意后续轮次。' : '已领标的团队请查原件核对递交时间。',
          close,
        );
      if (get)
        return order(
          'live',
          weak(row) ? '领标时间待核' : '核对领标资格',
          weak(row) ? '先向发布方核对领标条件和时间。' : '先确认资质和联合体要求，再按公告领标。',
          get,
          !weak(row),
        );
      return order(
        'live',
        '报名条件待核',
        close ? '只有递交时间，先查报名和领标条件。' : '请查采购方原件，确认能否报名。',
        close,
      );
    }
    if (row.lane === 'court') {
      const take = dates.find((d) => /报名(?:的)?截止|招募截止|报名及(?:缴纳保证金|提交方案)|提交报名材料/.test(d[1]));
      if (take) {
        const due = dayTime(take);
        if (past(due, now)) return order('closed', '本轮报名已截止', '留意延期、补充招募或下一轮。');
        return order('live', '核对报名资格', '向管理人确认产业要求、保证金和参与方式。', due, !weak(row));
      }
      return order('live', '报名时间待核', '先向管理人核对最新招募安排。');
    }
    if (row.status === 'closed')
      return order(
        'closed',
        row.lane === 'product'
          ? '本次备案完成'
          : row.lane === 'funding'
            ? '本轮已落地'
            : row.step || '本轮已结束',
        '',
      );
    return order(row.status, diff(day, row.date) > 60 ? '较早披露，待更新' : row.step || '', '');
  }
  function actions(r) {
    if (r.issue) return '';
    if (r.stale) return '先核对最近进展，再决定是否联系。';
    if (r.hint) return r.hint;
    if (r.lane === 'product') return '核对现有托管安排，下次发产品前了解托管和交易需求。';
    if (r.lane === 'funding')
      return r.status === 'closed'
        ? '了解下一轮融资时间和现有投资方。'
        : '向企业或管理人核对融资轮次和资金用途。';
    if (r.status === 'closed') return '';
    if (r.lane === 'deals' && /签署补充协议/.test(r.step || '') && /通函/.test(r.note || ''))
      return '跟进股东通函、交易条件和交割进度。';
    if (r.lane === 'deals' && r.firms?.length) return '已有披露的顾问，留意后续实施与配套融资。';
    const assigned = (role) => r.firms?.some(([name]) => name === role);
    if (r.lane === 'employees') {
      if (/回购注销|减资|通知债权人/.test(r.title)) return '查看注销登记和股本变动，核对剩余激励批次。';
      if (assigned('自主行权主办券商')) return '主办券商已明确，跟进行权进度和新增股份上市安排。';
      if (assigned('员工持股开户券商')) return '开户券商已明确，跟进持股计划的买入或过户进度。';
    }
    if (r.lane === 'buyback' && assigned('回购开户券商'))
      return '回购开户券商已明确，跟进实际成交和剩余额度。';
    if (r.lane === 'buyback' && /授权.{0,25}聘请证券中介/.test(r.note || ''))
      return '先向董办核实专户是否已开、证券中介是否已选定。';
    if (r.lane === 'shareholders' && r.kind === '限售解禁')
      return '核对解禁股东的持股承诺，了解是否有后续交易需求。';
    if (r.lane === 'plans') {
      if (r.kind === '募投项目进展') return '核对后续用款进度，了解是否有资金管理需求。';
      if (/收购/.test(r.title + (r.note || ''))) return '逐项核实收购标的、决策时间和财务顾问需求。';
      if (/股权/.test(r.title + (r.note || ''))) return '了解拟投企业、投资进度及项目对接需求。';
      return '了解投资分项和资金来源，确认哪些项目需要外部服务。';
    }
    if (r.lane === 'debt' && r.proposed) return '方案已列明拟任管理人，核实最终委任与发行进度。';
    if (r.lane === 'debt' && r.firms?.some(([role]) => /承销/.test(role)))
      return '已披露承销分工，关注分期发行与销售安排。';
    if (r.lane === 'debt' && /转股|下修|赎回/.test(r.title)) return '核对转股窗口和后续公告。';
    if (r.lane === 'debt' && /已注册|同意注册|获批|获准注册/.test(r.title + (r.step || '')))
      return '核实主承销安排和分期发行计划。';
    if (r.lane === 'debt' && /付息|兑付/.test(r.kind)) return '核对本金到期日，了解是否有新融资安排。';
    if (r.lane === 'deals' && /审计|评估/.test(r.note || ''))
      return '了解审计评估进度，确认财务顾问是否已选定。';
    return (
      {
        deals: '了解交易审批进展和财务顾问安排。',
        employees: '核对授予或行权批次，确认合作券商。',
        buyback: '核实回购专户开户券商及实施进度。',
        equity: '确认融资方案进度和中介聘任情况。',
        debt: '向融资部门了解发行节奏和主承销选聘安排。',
        cash: '了解闲置资金期限和下一笔到期安排。',
        investing: '核实投资期限和后续资金安排。',
        orders: '了解项目回款节奏及配套资金需求。',
        shareholders: '核对股东、股份规模及后续交易安排。',
        hedging: '核对套保品种、额度和剩余授权期限。',
        refi: '了解融资时间表、审批和承销安排。',
        fund: '核实基金设立进度、托管和首期出资。',
        rights: '核对正式挂牌期限及受让资格。',
        placing: '核对认购进度及获配结果。',
        restruct: '确认交易对手、处置条件及顾问安排。',
      }[r.lane] || '核实最近进展和参与条件。'
    );
  }
  function group(rows, now) {
    const points = rows.slice().sort(byDay);
    const first = points[0],
      status = entry(first, now);
    const stale = diff(now.slice(0, 10), first.date) > 60 && status.status !== 'closed' && !status.next;
    return { ...first, ...status, points, stale };
  }
  function dueGroups(book, day, limit = 6, all = false) {
    const end = months(day, limit);
    const rows = book.rows.filter((r) => all || (r.due >= day && r.due <= end));
    return groupBy(rows, (r) => r.issuer).map((rows) => {
      const unpaid = rows.filter((r) => r.due >= day),
        first = unpaid[0] || rows[rows.length - 1];
      const key = 'due-' + first.issuer,
        d = first.due;
      return {
        key,
        id: key,
        name: first.issuer,
        lane: 'maturity',
        date: first.asof,
        next: unpaid.length ? d : '',
        status: unpaid.length ? 'potential' : 'closed',
        bonds: rows,
        title: unpaid.length ? `${first.name} 将于 ${cnDate(d, true)}到期` : `${first.name} 约定到期日已过`,
        hint: unpaid.length ? '先了解资金接续计划，确认是否会选聘承销商。' : '实际兑付情况请向发行人核实。',
        access: '到期线索',
        level: '发行资料',
        source: first.market === 'SHC' ? '上海清算所' : '上交所',
        url: first.url,
        note: `发行额 ${first.value} 亿元`,
        points: [],
        tags: [],
      };
    });
  }
  const dueSort = (a, b) => (a.next || '9999').localeCompare(b.next || '9999') || byDay(a, b);
  const issueRole = (issue) => (issue.type === 'ABS' ? '计划管理人' : '承销商/管理人');
  const issueType = (issue) => (issue.type === '私募' ? '私募债' : issue.type);
  function issueProjects(book, year, allYears) {
    const listed = new Map(
      Object.entries(orgs)
        .filter(([, o]) => o.kind === 'listed' && o.full)
        .map(([id, o]) => [o.full, id]),
    );
    return book.rows
      .filter((r) => allYears || r.updated.startsWith(year))
      .map((r) => {
        const issuers = r.issuer.split(/[,，]/);
        const key = 'sse-' + r.id;
        return {
          id: key,
          key,
          issue: r,
          org: listed.get(r.issuer),
          lane: 'underwriting',
          points: [],
          tags: [],
          date: r.updated,
          name: issuers.length > 1 ? issuers[0] + '等 ' + issuers.length + ' 家' : r.issuer,
          title: r.name,
          status: ['终止', '通过', '未通过', '注册生效'].includes(r.stage) ? 'closed' : 'live',
          access: r.stage,
          source: '上交所',
          level: '交易所项目页',
          url: 'https://bond.sse.com.cn/bridge2/information/index_detail.shtml?bound_id=' + r.id,
        };
      });
  }
  function score(p, day) {
    if (p.can && p.next && (p.lane === 'tender' || diff(p.next.slice(0, 10), day) <= 7)) return 0;
    if (p.stale) return 9;
    if (p.status === 'closed') return 8;
    if (p.lane === 'tender' && p.next) return 3;
    if (p.lane === 'maturity') return diff(p.next, day) <= 31 ? 2 : 5;
    if (p.lane === 'court') return 3;
    if (/仅标题|公告标题|历史目录/.test(p.level)) return 7;
    if (diff(day, p.date) > 30) return 6;
    if (diff(day, p.date) <= 7 && p.status === 'potential') return 1;
    if (p.lane === 'employees' && (/回购注销|减资|通知债权人/.test(p.title) || p.firms?.length)) return 3;
    if (p.lane === 'debt' && /付息|兑付/.test(p.kind)) return 3;
    if (diff(day, p.date) <= 7 && /deals|buyback|refi|debt|employees|funding|equity/.test(p.lane)) return 2;
    if (p.status === 'potential' || /deals|debt|refi/.test(p.lane)) return 3;
    return 4;
  }
  function priority(day) {
    return (a, b) => score(a, day) - score(b, day) || dueSort(a, b);
  }
  // Rank the daily edition before grouping by company. The first project also
  // becomes the card headline. An early plan is a lead, not an open invitation.
  function dailyTier(p) {
    if (p.status === 'closed' || p.stale) return 5;
    if (p.can) return 0;
    if (p.lane === 'tender' && /已截止|候选人|暂停|时间待核/.test(p.access)) return 4;
    if (weak(p) || p.points.some((r) => r.proposed || r.firms?.length)) return 4;
    if (p.lane === 'tender' || p.lane === 'court') return p.status === 'potential' ? 1 : 2;
    if (p.lane === 'debt') return financingProposal(p) ? 1 : 4;
    const text = p.title + ' ' + (p.step || '');
    if (p.lane === 'buyback' && !/注销|已实施|成交|累计|进展/.test(text)) {
      if (/授权.{0,25}聘请证券中介/.test(p.note || '')) return 1;
      if (/方案|提议|拟回购|回购报告书/.test(text)) return 2;
    }
    if (/终止|注销|作废|减资|付息|兑付|转股|行权结果|登记完成/.test(text)) return 4;
    if (p.status === 'potential') return 2;
    if (/拟融资|引入投资|拟增资|筹划|草案|预案|审计评估|尽职调查|选聘/.test(text)) return 2;
    return 3;
  }
  function dailyPriority(day) {
    const rank = priority(day);
    return (a, b) => {
      if (a.can && b.can) return dueSort(a, b);
      return dailyTier(a) - dailyTier(b) || rank(a, b);
    };
  }
  function isMarked(r) {
    return marks.includes('o:' + r.org) || marks.includes('e:' + r.id);
  }
  function projectMatch(p, q) {
    return (
      !q ||
      has(
        [
          p.name,
          p.story,
          p.org,
          orgs[p.org]?.name,
          orgs[p.org]?.full,
          p.title,
          p.lane,
          p.kind,
          p.number,
          p.issue?.issuer,
          p.issue?.stage,
          p.issue?.type,
          p.issue?.firms.join(' '),
          ...p.points.flatMap((r) => [
            r.title,
            r.note,
            r.number,
            r.proposed?.[1],
            ...(r.firms || []).flatMap((f) => f.slice(0, 2)),
          ]),
          ...(p.bonds || []).flatMap((r) => [r.code, r.name]),
        ].join(' '),
        q,
      )
    );
  }
  const getYears = () =>
    Object.keys(info.revisions)
      .filter((k) => /^work-20\d\d$/.test(k))
      .map((k) => k.slice(5))
      .sort()
      .reverse();
  async function readYears(years) {
    const selected = getYears().filter((k) => years.includes(k));
    const seen = new Map();
    for (const year of selected) for (const p of await load('work-' + year)) seen.set(p.id, p);
    for (const key of cache.keys())
      if (key.startsWith('work-') && !selected.includes(key.slice(5))) cache.delete(key);
    return [...seen.values()];
  }
  function titles(rows, s) {
    const unique = new Set(),
      lead = [];
    for (const r of rows) {
      if (lead.length === 4) break;
      if (unique.has(r.name) || !r.id || weak(r)) continue;
      unique.add(r.name);
      if (r.issue) {
        lead.push({
          summaryLead:
            cnDate(r.date, r.date.slice(0, 4) !== info.today.slice(0, 4)) + '更新 · ' + r.issue.stage,
          title: shortBroker(r.name) + '　' + issueType(r.issue) + '拟发行 ' + r.issue.amount + ' 亿元',
          href: target(
            { view: 'opportunities', kind: 'debt', level: 'underwriting', year: s.year, text: r.issue.name },
            true,
          ),
        });
        continue;
      }
      if (r.bonds) {
        lead.push({
          summaryLead: '债券到期 · ' + (r.next ? '融资线索' : '历史回看'),
          title: shortBroker(r.name) + '　' + r.title,
          href: target(
            { view: 'opportunities', kind: 'debt', level: 'maturity', month: s.month, text: r.name },
            true,
          ),
        });
        continue;
      }
      const name = r.name.length > 17 ? orgs[r.org]?.name || r.name : r.name;
      lead.push({
        id: r.id,
        org: r.org,
        summaryLead:
          cnDate(r.date, r.date.slice(0, 4) !== info.today.slice(0, 4)) +
          ' · ' +
          (r.lane === 'tender' ? r.step : r.kind),
        title: (r.title.includes(name) || r.title.length >= 37 ? '' : name + '　') + r.title,
      });
    }
    if (state !== s) return;
    highlights = lead.length
      ? lead
      : s.from || s.scope || s.kind || s.text || s.level
        ? []
        : featureRows(recent);
    spotlight = 0;
    showFeature();
  }

  function contactLabel(saved, day) {
    if (!saved) return '跟进';
    return (saved.touched ? '已联系' : '待联系') + (saved.next ? ' · ' + short(saved.next, day) : '');
  }
  function follow(p, plans, day) {
    const saved = plans.get(p.key);
    return `<button class="work-contact ${saved ? 'recorded' : ''}" data-contact="${esc(p.key)}" title="设置联系提醒" aria-label="${esc(p.name)} · ${contactLabel(saved, day)}">${icon(saved ? 'cal' : 'plus')}${contactLabel(saved, day)}</button>`;
  }
  function status(p) {
    return `<span class="work-state status-${esc(p.status)}">${stages[p.status]}</span>`;
  }
  const source = (r, full = false) =>
    external(
      r.url,
      esc(full ? r.source + ' · ' + r.level : sourceName(r)) + icon('up'),
      'work-original' + (weak(r) ? ' uncertain' : ''),
    );
  function broker(r) {
    if (r.issue) {
      const { firms } = r.issue;
      const names = firms.slice(0, 3).map(shortBroker).join('、') || '待核实';
      return `<div class="work-broker"><span class="work-proof">${issueRole(r.issue)}　<b>${esc(names)}</b>${firms.length > 3 ? ' 等 ' + firms.length + ' 家' : ''}</span></div>`;
    }
    if (r.proposed && !r.firms?.length) {
      const [role, name, url] = r.proposed;
      return `<div class="work-broker">${external(url, esc(role) + '　<b>' + esc(shortBroker(name)) + '</b> 方案第 1 页' + icon('up'), 'work-proof')}</div>`;
    }
    if (!r.firms?.length) return '';
    return `<div class="work-broker">${r.firms.map(([role, firm, date, page, url]) => external(url + (page ? '#page=' + page : ''), esc(role) + '　<b>' + esc(shortBroker(firm)) + '</b> ' + (page ? '第 ' + esc(page) + ' 页' : '原文') + icon('up'), 'work-proof')).join('')}</div>`;
  }
  function scheduleLine(pair) {
    const label = pair[1]
      .replace(/^(?:原公告|公告列示)/, '')
      .replace(/\s*(?:\d{1,2}[:：]\d{2}|\d{1,2}\s*时(?:前)?)$/, '');
    return `<span>${esc(label)} <time>${esc(dateRow(pair))}</time></span>`;
  }
  function trail(p) {
    if (p.issue) {
      const r = p.issue;
      return `<div class="work-proof-list">
        <div class="work-story">${esc(r.name)}</div>
        <p class="work-fact">${r.type === 'ABS' ? '原始权益人' : '发行人'}　${esc(r.issuer.replace(/[,，]/g, '、'))}</p>
        <p class="work-fact">${issueRole(r)}　${esc(r.firms.join('、') || '待核实')}</p>
        <div class="work-dates"><span>受理日期 <time>${r.accepted || '待核'}</time></span><span>更新日期 <time>${r.updated}</time></span>${source(p, true)}</div>
        <p class="quiet">按交易所列名展示，先后顺序不代表牵头或联席。实际发行情况另查发行文件。</p>
        ${p.org ? `<div class="work-jump"><a href="${Partners.url({ company: p.org, year: p.date.slice(0, 4) })}">${esc(orgs[p.org].name)}的合作券商与分工${icon('right')}</a></div>` : ''}</div>`;
    }
    if (p.bonds) {
      return `<div class="work-proof-list bond-list">${p.bonds.map((b) => `<div><time>${b.due}</time><b>${esc(b.name)}</b><span>${esc(b.code)}</span><span>发行额 ${esc(b.value)} 亿元</span>${external(b.url, (b.market === 'SHC' ? '上海清算所' : '上交所') + icon('up'), 'work-original')}</div>`).join('')}<p class="quiet">按原发行资料的约定到期日排列。回售、赎回和提前偿还可能改变实际金额及日期。</p></div>`;
    }
    const context = p.opening
      ? `<div class="work-point"><time>${p.opening[0]}</time><div><b>跨年起点 · 招标公告</b><div class="work-dates"><span>获取文件截止 <time>${p.opening[2]}</time></span><span>投标截止 <time>${p.opening[3]}</time></span></div></div>${external(p.opening[1], '西咸新区' + icon('up'), 'work-original')}</div>`
      : '';
    const cases = Object.hasOwn(Boards.lanes, p.lane);
    return `<div class="work-proof-list">
    ${p.story ? `<div class="work-story">${esc(p.story)}</div>` : ''}${context}
    ${p.points
      .slice()
      .reverse()
      .map(
        (r) => `<div class="work-point"><time>${r.date}</time><div>
      <button class="work-rowtitle" data-item="${esc(r.id)}">${r.step && r.step.length <= 16 ? `<b>${esc(r.step)}</b>` : ''}${esc(r.title)}</button>
      ${r.note ? `<p>${important(r.note)}</p>` : ''}
      ${r.dates?.length ? `<div class="work-dates">${r.dates.map(scheduleLine).join('')}</div>` : ''}
      ${broker(r)}</div>${source(r, true)}</div>`,
      )
      .join('')}
    ${cases ? `<div class="work-jump"><a href="${Boards.caseURL(p.org, p.lane, { node: p.id, year: p.date.slice(0, 4) })}">展开业务时间线${icon('right')}</a><a href="${Partners.url({ company: p.org })}">合作券商与依据${icon('right')}</a></div>` : ''}</div>`;
  }
  function nextDates(p) {
    if (p.lane === 'tender' && p.dates?.length && /招标|预审|更正/.test(p.step))
      return `<div class="work-dates">${p.dates.map(scheduleLine).join('')}</div>`;
    if (p.lane === 'court' && p.next)
      return `<div class="work-dates"><span>报名截止 <time>${esc(p.next)}</time></span></div>`;
    if (p.sortDay && !p.bonds)
      return `<div class="work-dates">${daysAhead(p, clock(), 7).map(scheduleLine).join('')}</div>`;
    return '';
  }
  function evidence(p) {
    if (p.issue)
      return `<details class="work-trail"><summary>承办明细与出处 ${icon('down')}</summary>${trail(p)}</details>`;
    const count = p.points.length + (p.opening ? 1 : 0);
    return `<details class="work-trail"><summary>${p.bonds ? `查看 ${p.bonds.length} 只债券` : count > 1 ? `${count} 份披露 · 看进展` : '详情与出处'} ${icon('down')}</summary>${trail(p)}</details>`;
  }
  function leadName(p) {
    if (
      p.issue ||
      p.bonds ||
      p.lane === 'tender' ||
      p.lane === 'rights' ||
      orgs[p.org]?.kind === 'source' ||
      (p.lane === 'funding' && p.name !== orgs[p.org]?.name)
    )
      return `<b class="work-name">${esc(p.name)}</b>`;
    return `<button class="work-name" data-org="${esc(p.org)}">${esc(p.name)}</button>`;
  }
  function titleStrip(p) {
    if (p.issue)
      return external(
        p.url,
        esc(
          p.title.startsWith(p.name) && p.title.length > p.name.length + 5
            ? p.title.slice(p.name.length)
            : p.title,
        ),
        'work-title',
      );
    const prefix =
      p.name.length < 15 && p.title.startsWith(p.name) && p.title.length - p.name.length > 5 ? p.name : '';
    const name = p.title.slice(prefix.length).replace(/^\s*(?:·|：)?\s*/, '') || p.title;
    return p.bonds
      ? `<span class="work-title">${esc(p.title)}</span>`
      : `<button class="work-title" data-item="${esc(p.id)}">${esc(name)}</button>`;
  }
  function hintText(p) {
    const todo = actions(p);
    return todo ? `<p class="work-tip"><span>跟进</span>${esc(todo)}</p>` : '';
  }
  function note(p) {
    if (p.issue)
      return `<p class="work-fact">${esc(issueType(p.issue))} · <strong>拟发行 ${esc(p.issue.amount)} 亿元</strong> · ${p.issue.accepted ? `受理于 <time>${p.issue.accepted}</time>` : '受理日待核'}</p>`;
    const body = shortNotes[p.id] || p.note;
    if (!body || body === p.title || (p.lane === 'tender' && p.dates?.length)) return '';
    return `<p class="work-fact">${important(body)}</p>`;
  }
  function workCard(p, ctx) {
    const { lanes, plans, day } = ctx;
    const subtitle = p.bonds ? '约定到期' : p.stale ? '进展待更新' : p.access;
    const exp = plans.get(p.key);
    return `<article class="work-card" data-project="${esc(p.key)}">
      <div class="work-head">
        ${leadName(p)}<span class="work-category cat-${esc(p.lane)}">${esc(lanes[p.lane])}</span>${status(p)}
        ${subtitle && subtitle.length <= 16 && subtitle !== p.title ? `<small class="work-access${p.can ? ' new' : ''}">${esc(subtitle)}</small>` : ''}
        <div class="work-when">${p.bonds ? '' : `<time>${p.issue ? '更新 ' : ''}${p.date}</time>`}${source(p)}</div>
      </div>
      <div class="work-main"><div>${titleStrip(p)}${note(p)}${nextDates(p)}${broker(p)}${hintText(p)}</div>
      <aside>${follow(p, plans, day)}${exp?.next && exp.next <= day ? `<span class="plan-late">${exp.next === day ? '今日联系' : '已到联系日'}</span>` : ''}</aside></div>
      ${evidence(p)}
    </article>`;
  }

  function reportCard(firm, ctx) {
    const p = firm[0],
      { plans, lanes, day } = ctx;
    const total = firm.reduce((s, g) => s + g.points.length, 0);
    const extra = firm.slice(1);
    const other = extra[0];
    const caption = !other
      ? total > 1
        ? `${total} 份披露`
        : '详情与出处'
      : extra.length === 1 && other.kind.length <= 8
        ? `另有${other.kind} · ${stages[other.status]}`
        : `${total} 份披露 · ${firm.length} 个项目`;
    const starKey =
      p.lane === 'tender' || p.lane === 'rights' || p.lane === 'funding' || orgs[p.org]?.kind === 'source'
        ? 'e:' + p.id
        : 'o:' + p.org;
    return `<article class="morning-card" data-project="${esc(p.key)}">
      <div class="work-head">${leadName(p)}${star(starKey)}
        <span class="work-category cat-${esc(p.lane)}">${esc(lanes[p.lane])}</span>${status(p)}
        <div class="work-when"><time>${short(p.date, day)}</time>${source(p)}</div></div>
      ${titleStrip(p)}${note(p)}${nextDates(p)}${broker(p)}${hintText(p)}
      <div class="report-bottom">${follow(p, plans, day)}
      <details class="work-trail"><summary aria-label="查看 ${firm.length} 个项目的 ${total} 份披露及出处">${esc(caption)}${icon('down')}</summary>${trail(p)}
      ${extra.map((g) => `<div class="extra-point"><div class="work-head"><span class="work-category">${esc(lanes[g.lane])}</span>${status(g)}${follow(g, plans, day)}</div>${hintText(g)}${trail(g)}</div>`).join('')}
      </details></div>
    </article>`;
  }
  function relevant(p, kind) {
    if (!kind) return true;
    if (kind === 'debt') return ['debt', 'maturity', 'underwriting'].includes(p.lane);
    if (kind === 'court') return p.lane === 'court';
    if (kind === 'state') return p.tags.includes('state') || p.lane === 'rights';
    return p.tags.includes(kind);
  }
  function opportunities(rows, now) {
    return groupBy(rows, (r) => r.key).map((list) => group(list, now));
  }
  function batch(rows, plans, day, lanes) {
    return rows.length
      ? chunks(rows, 10, (slice) => slice.map((p) => workCard(p, { plans, day, lanes })).join(''))
      : `<div class="work-blank">当前筛选下没有收录的项目。<a href="#opportunities">查看全部机会${icon('right')}</a></div>`;
  }
  const bands = { 1: '未来 1 个月', 3: '未来 3 个月', 6: '未来 6 个月', 12: '未来 12 个月', all: '全部期限' };
  function financingProposal(r) {
    const text = r.title + (r.step || '');
    return (
      /拟注册|(?:董事会|股东会).*通过|拟申报|发行预案|申请注册|拟发行|拟申请/.test(text) &&
      !/同意注册|获准注册|获批|注册生效|已注册|已受理|已确定|主承销|发行完成|付息|转股|赎回|兑付|中标|挂牌|停止交易|审核通过/.test(text)
    );
  }
  function beforeBid(rows, bonds, day) {
    // A financing proposal or a maturity does not imply that a selection has been announced.
    const issuers = groupBy(
      rows
        .filter(
          (r) =>
            r.lane === 'debt' &&
            r.status !== 'closed' &&
            diff(day, r.date) <= 60 &&
            !weak(r) &&
            !r.points.some((point) => point.proposed || point.firms?.length) &&
            financingProposal(r),
        )
        .sort(byDay),
      (r) => r.org,
    ).map((a) => a[0]);
    const list = [...issuers.slice(0, 2), ...bonds.slice(0, 2)];
    if (!list.length) return '';
    return `<aside class="pre-bid"><div class="work-side-title"><h2>提前了解融资需求</h2><a href="${work({ kind: 'debt' })}">融资计划与到期日${icon('right')}</a></div>
      <p class="work-muted">融资方案和约定到期日仅作线索，先核实是否已有承销安排。${external('https://zct.xacin.com.cn/bidding', '到西安招采通查「招标计划」' + icon('up'), 'work-original')}</p>
      <div class="pre-bid-list">${list.map((p) => `<a href="${work({ kind: 'debt', level: p.lane, text: p.name })}"><b>${esc(shortBroker(p.name))}</b><span>${p.bonds ? short(p.next, day) + ' · ' + esc(p.bonds[0].name) + ' 到期' : esc(p.title)}</span></a>`).join('')}</div>
    </aside>`;
  }
  const bandSelect = (val) =>
    `<label class="select"><select data-filter="month" aria-label="到期范围">${Object.entries(bands)
      .map(([code, name]) => `<option value="${code}" ${code === val ? 'selected' : ''}>${name}</option>`)
      .join('')}</select>${icon('down')}</label>`;
  const chips = (map, pick, url) =>
    Object.entries(map)
      .map(([key, name]) => `<a href="${url(key)}" ${active(key === pick)}>${esc(name)}</a>`)
      .join('');
  function noPlan(plans, seen, day) {
    // Never discard a personal follow-up just because the project has left a rolling window.
    const outside = [...plans].filter(([key]) => !seen.has(key));
    return outside.length
      ? `<div class="outside-plans">${outside.map(([key, p]) => `<article><b>${esc(p.name)}</b><span>${esc(p.what)}</span>${follow({ key, name: p.name }, plans, day)}</article>`).join('')}</div>`
      : '';
  }

  async function page() {
    const s = state,
      now = beijing(),
      day = now.slice(0, 10),
      years = getYears(),
      year = years.includes(s.year) ? s.year : info.today.slice(0, 4);
    const saved = s.scope === 'mine',
      allYears = saved || s.year === 'all';
    const kind = Object.hasOwn(sectors, s.kind) ? s.kind : '';
    const withIssues = Boolean(info.revisions.underwriting);
    const [data, book, rows, register] = await Promise.all([
      load('morning'),
      load('maturities'),
      readYears(allYears ? years : [year]),
      withIssues && (s.level === 'underwriting' || saved || (s.text && (!kind || kind === 'debt')))
        ? load('underwriting')
        : null,
    ]);
    if (s !== state) return '';
    const lanes = { ...data.lanes, maturity: '债券到期', underwriting: '上交所债券承办' };
    const band = Object.hasOwn(bands, s.month) ? s.month : '6';
    const isArchive = !allYears && year !== info.today.slice(0, 4);
    const deadline = band === 'all' || saved;
    const window = dueGroups(book, day, deadline ? 6 : Number(band), deadline);
    const projects = opportunities(rows, now);
    if (!isArchive) projects.push(...window);
    const directory = register ? issueProjects(register, year, allYears) : [];
    projects.push(...directory);
    const seen = new Map(projects.map((p) => [p.key, p]));
    catalog = seen;
    const plans = contacts();
    const subset = projects.filter((p) => relevant(p, kind));
    const options = Object.fromEntries(
      Object.entries(lanes).filter(([k]) => subset.some((p) => p.lane === k)),
    );
    if (withIssues && (!kind || kind === 'debt')) options.underwriting = lanes.underwriting;
    const level = Object.hasOwn(options, s.level) ? s.level : '';
    const scoped = subset.filter((p) => (!level || p.lane === level) && projectMatch(p, s.text));
    const scope = saved ? 'mine' : Object.hasOwn(stages, s.scope) ? s.scope : '';
    const filtered = scoped.filter((p) => !scope || (saved ? plans.has(p.key) : p.status === scope));
    const justBonds = level === 'maturity';
    const justIssues = level === 'underwriting';
    const recentOnly = s.from === '7' && !justIssues;
    const kept = recentOnly ? filtered.filter((p) => daysAhead(p, day, 7).length) : filtered;
    for (const p of kept) if (recentOnly) p.sortDay = daysAhead(p, day, 7)[0][0];
    const sorted = kept.sort(
      saved
        ? (a, b) =>
            (plans.get(a.key).next || '9999').localeCompare(plans.get(b.key).next || '9999') || byDay(a, b)
        : recentOnly
          ? (a, b) => a.sortDay.localeCompare(b.sortDay) || byDay(a, b)
          : justBonds
            ? dueSort
            : scope === 'closed' || isArchive || justIssues
              ? byDay
              : priority(day),
    );
    display = sorted;
    const debtLeads =
      kind === 'tender' && !scope && !s.text && !isArchive && !recentOnly ? window.slice(0, 2) : [];
    titles([...sorted.filter((p) => p.can), ...debtLeads, ...sorted], s);
    const dates =
      years.length > 1
        ? selection('year', [['all', '历年'], ...years.map((y) => [y, y + ' 年'])], '本年含延续项目', s.year)
        : '';
    const intro = saved
      ? '联系计划保存在当前浏览器。项目进度按公开披露更新。'
      : justIssues
        ? `陕西 · 截至 ${register.asof}，${allYears ? '历年收录' : year + ' 年有更新的项目'} ${directory.length} 个${allYears ? '' : '，其中当年受理 ' + directory.filter((p) => p.issue.accepted.startsWith(year)).length + ' 个'}。阶段按审核进度划分，通过或注册生效不代表已发行。`
        : isArchive
          ? '按披露年份回看，最新进展请查本年或历年。'
          : justBonds
            ? '按发行资料的约定到期日归集。金额为发行额，是否接续融资、是否选聘均需确认。'
            : kind === 'tender'
              ? '先看采购意向和领标时间。已领标的项目单独提示递交截止，转载请先核实。'
              : kind === 'sec' || kind === 'pe'
                ? '已结束指本次备案、获配或本轮交易完成，后续联系可单独安排。'
                : kind === 'listed'
                  ? '按企业和具体事项归并。合作券商按公告列明的职责展示。'
                  : '优先显示近期能跟进的事项。阶段按最近披露归类，已结束指本轮业务或参与期结束。';
    const directoryLink = withIssues
      ? '<a href="#opportunities?kind=debt&level=underwriting">债券承办</a>'
      : '';
    const shortcuts =
      kind === 'tender'
        ? directoryLink +
          '<a href="#opportunities?kind=debt&scope=potential&level=maturity">提前看债券到期</a><a href="#feed?ch=tender">全部招采</a>'
        : kind === 'listed'
          ? '<a href="#feed?ch=listed&panel=cases">业务时间线</a><a href="#feed?ch=listed&panel=agents">合作券商</a>'
          : kind === 'debt'
            ? (justIssues ? '<a href="#opportunities?kind=debt">融资计划</a>' : directoryLink) +
              '<a href="#opportunities?kind=tender">证券招采</a><a href="#opportunities?kind=debt&level=maturity">只看到期</a>'
            : '<a href="#opportunities?kind=tender">证券招采</a><a href="#opportunities?kind=debt&level=maturity">债券到期</a><a href="#feed">全部动态</a>';
    const forecast =
      kind === 'tender' &&
      !isArchive &&
      !recentOnly &&
      !s.text &&
      s.page === 1 &&
      (!scope || scope === 'potential')
        ? beforeBid(projects, window, day)
        : '';
    const missing = saved && !s.text && !kind && !level ? noPlan(plans, seen, day) : '';
    return `<section class="work-board">
      <div class="work-filter">
      <nav class="work-stages" aria-label="业务阶段">${chips({ '': '全部项目', ...stages, mine: '我的跟进' }, scope, (key) => (key === 'mine' ? work({ scope: 'mine' }) : link({ scope: key, year: saved ? '' : s.year })))}</nav>
      <div class="work-options">${selection('kind', sectors, '全部板块', kind)}
      ${Object.keys(options).length > 1 || level ? selection('level', options, '全部业务', level) : ''}
      ${!isArchive && (justBonds || (kind === 'debt' && !level)) && !saved ? bandSelect(band) : ''}${saved ? '' : dates}
      ${justIssues ? '' : `<a class="work-week" href="${link({ from: recentOnly ? '' : '7' })}" ${active(recentOnly)}>${icon('cal')}未来 7 天</a>`}
      ${kind || s.text || s.year || level || recentOnly || s.month ? `<a class="work-reset" href="${work({ scope })}">清空筛选</a>` : ''}
      </div>
      </div>
      <div class="work-note"><span>${intro}</span><div>${shortcuts}</div></div>
      ${s.text ? `<div class="work-query">“${esc(s.text)}” 的业务项目 <a href="${esc(target({ view: 'feed', text: s.text, range: 'all' }, true))}">搜索全部动态${icon('right')}</a></div>` : ''}
      ${forecast}
      ${forecast && !sorted.length ? '<p class="work-blank">当前未收录其他符合条件的采购意向。可先核实上方企业的融资安排。</p>' : sorted.length || !saved ? batch(sorted, plans, day, lanes) : missing ? '' : `<div class="work-blank">${plans.size ? '筛选范围内没有预约。' : '点项目右侧的「跟进」，就能在这里安排下次联系。'} <a href="#opportunities">查看项目${icon('right')}</a></div>`}
      ${missing}
    </section>`;
  }
  function daysAhead(p, day, len) {
    const end = plusDays(day, len - 1),
      inside = (d) => d >= day && d <= end;
    if (p.bonds) return p.bonds.filter((b) => inside(b.due)).map((b) => [b.due, b.name + ' 约定到期', p]);
    if (['court', 'tender'].includes(p.lane)) {
      if (!p.next || !inside(p.next.slice(0, 10))) return [];
      const label =
        p.lane === 'court'
          ? '报名截止'
          : p.access.includes('领标已')
            ? '递交截止 · 限已领标'
            : p.access === '报名条件待核'
              ? '递交截止 · 领标待核'
              : '获取文件截止';
      return [[p.next.slice(0, 10), label + p.next.slice(10), p]];
    }
    if (p.status === 'closed' && !['debt', 'cash'].includes(p.lane)) return [];
    const result = new Map();
    for (const row of p.points)
      for (const [d, label] of row.dates || []) {
        if (inside(d) && !result.has(d + label)) result.set(d + label, [d, label, row]);
      }
    return [...result.values()].sort((a, b) => a[0].localeCompare(b[0]));
  }
  const otherDays = (p, day) =>
    daysAhead(p, day, 7).map(([d, h, r]) => ({ date: d, hint: h, record: r, project: p }));
  function calendar(projects, day) {
    const items = projects.flatMap((p) => otherDays(p, day)).sort((a, b) => a.date.localeCompare(b.date));
    return `<section class="agenda-card"><div class="work-side-title"><h2>未来 7 天</h2><a href="${work({ from: '7' })}">${items.length > 4 ? `查看全部 ${items.length} 项` : '查看日程'}${icon('right')}</a></div>
      ${
        items
          .slice(0, 4)
          .map(({ date, hint, record: r, project: p }) => {
            const val = `<time class="${date.slice(0, 4) === day.slice(0, 4) ? '' : 'year-stamp'}">${short(date, day)}</time><span><b>${esc(p.name)}</b><small>${esc(hint)}${weak(p) ? ' · 待核' : ''}</small></span>${icon('right')}`;
            return p.bonds
              ? `<a class="agenda-entry" href="${work({ text: p.name, level: 'maturity' })}">${val}</a>`
              : `<button class="agenda-entry" data-item="${esc(r.id)}">${val}</button>`;
          })
          .join('') || '<p class="work-muted">本周暂无已收录的关键日期。</p>'
      }
    </section>`;
  }
  function contactList(plans, day) {
    const list = [...plans]
      .filter(([, p]) => p.next && p.next <= plusDays(day, 6))
      .sort((a, b) => a[1].next.localeCompare(b[1].next));
    return `<section class="contact-card">
      <div class="work-side-title"><h2>联系提醒</h2><a href="#opportunities?scope=mine">我的跟进${icon('right')}</a></div>
      ${
        list
          .slice(0, 4)
          .map(
            ([key, p]) => `<button class="agenda-entry" data-contact="${esc(key)}">
        <time class="${p.next <= day ? 'plan-late' : ''}">${p.next === day ? '今天' : short(p.next, day)}</time><span><b>${esc(p.name)}</b>
        <small>${p.next < day ? '已到联系日 · ' : ''}${esc(p.what)}</small></span>${icon('right')}</button>`,
          )
          .join('') ||
        `<p class="work-muted">${plans.size ? '未来 7 天没有预约。' : '在项目旁点「跟进」，到联系日会在这里提醒。'}</p>`
      }
    </section>`;
  }
  function bondSide(opps, plans, day) {
    return `<section class="advance-card"><div class="work-side-title"><h2>提前看发债</h2><a href="${work({ kind: 'debt', level: 'maturity' })}">未来半年${icon('right')}</a></div>
      <p class="work-muted">按约定到期日排，是否续发待确认。</p>
      ${
        opps
          .slice(0, 3)
          .map(
            (
              p,
            ) => `<div class="advance-item"><a href="${work({ level: 'maturity', text: p.name })}"><b>${esc(shortBroker(p.name))}</b>
        <small><time>${short(p.next, day)}</time> · ${esc(p.bonds[0].name)}${p.bonds.length > 1 ? ' 等 ' + p.bonds.length + ' 只到期' : ' 到期'}</small></a>
        ${follow(p, plans, day)}</div>`,
          )
          .join('') || '<p class="work-muted">半年内暂无已收录的到期日。</p>'
      }
      <a class="all-bids" href="#opportunities?kind=tender">看选聘公告和报名截止${icon('right')}</a>
    </section>`;
  }
  function dateTools(s, anchor, week) {
    const back = plusDays(anchor, week ? -7 : -1),
      next = plusDays(anchor, week ? 7 : 1),
      first = plusDays(anchor, -6) < openingDate ? openingDate : plusDays(anchor, -6);
    return `<div class="morning-tools">
      <nav class="edition-switch" aria-label="晨报与周报"><a href="${link({ scope: '', from: '' })}" ${active(!week)}>${week || anchor === info.today ? '今日晨报' : '单日晨报'}</a><a href="${link({ scope: 'week' })}" ${active(week)}>近 7 日周报</a></nav>
      <div class="edition-tools">
        <a class="edition-star" aria-label="只看关注" href="${link({ level: s.level === 'starred' ? '' : 'starred' })}" ${active(s.level === 'starred')}>${icon('star')}只看关注</a>
        <div class="edition-date">${back >= openingDate ? `<a aria-label="上一${week ? '周' : '天'}" href="${link({ from: back })}">${icon('left')}</a>` : icon('left')}
        <label title="${week ? first + ' 至 ' + anchor : anchor}">${icon('cal')}<span>${week ? short(first, first) + ' – ' + short(anchor, anchor) : cnDate(anchor, anchor.slice(0, 4) !== info.today.slice(0, 4))}</span>
          <input aria-label="选择报告截止日期" type="date" min="${openingDate}" max="${info.today}" value="${esc(anchor)}" data-report-day>
        </label>
        ${anchor < info.today ? `<a aria-label="下一${week ? '周' : '天'}" href="${link({ from: next < info.today ? next : '' })}">${icon('right')}</a>` : icon('right')}</div>
      </div>
    </div>`;
  }

  async function morning() {
    const s = state,
      week = s.scope === 'week',
      now = beijing(),
      day = now.slice(0, 10);
    const anchor = validDay(s.from) && s.from >= openingDate && s.from <= info.today ? s.from : info.today;
    const start =
      week && plusDays(anchor, -6) > openingDate ? plusDays(anchor, -6) : week ? openingDate : anchor;
    const [data, book] = await Promise.all([load('morning'), load('maturities')]);
    const lanes = { ...data.lanes, maturity: '债券到期' },
      starred = s.level === 'starred';
    const latest = anchor === info.today && !week && !starred;
    const fallback = latest && data.latest < anchor;
    const cutoff = fallback ? data.latest : start;
    const archive =
      cutoff < data.start ? await readYears([cutoff.slice(0, 4), anchor.slice(0, 4)]) : data.rows;
    if (s !== state) return '';
    const period = archive.filter((r) => r.date >= cutoff && r.date <= anchor);
    const at = anchor === info.today ? now : anchor + ' 23:59';
    const selected = opportunities(period, at).filter(
      (r) => (!starred || r.points.some(isMarked)) && projectMatch(r, s.text),
    );
    const rank = week ? priority(anchor) : dailyPriority(anchor);
    const companies = groupBy(selected.sort(rank), (r) =>
      r.lane === 'funding' || r.lane === 'tender' || r.lane === 'rights' || orgs[r.org]?.kind === 'source'
        ? r.name
        : r.org,
    );
    const pageSize = 7;
    const edition = week ? companies : companies.slice(0, 2 * pageSize);
    const remaining = companies.length - edition.length;
    const current = opportunities(data.rows, now),
      bonds = dueGroups(book, day);
    const reminders = [...current, ...bonds];
    catalog = new Map([...reminders, ...selected].map((p) => [p.key, p]));
    const plans = contacts();
    display = reminders;
    titles(
      edition.map((g) => g[0]),
      s,
    );
    const allEvents = esc(target({ view: 'feed', range: 'custom', from: cutoff, to: anchor }, true));
    const extra =
      anchor !== info.today
        ? `<a href="#morning">返回今天${icon('right')}</a>`
        : `<a href="${allEvents}">全部动态${icon('right')}</a>`;
    const phrase = fallback
      ? `${cnDate(anchor)}暂未收录重点新进展，以下回看 ${cnDate(cutoff, cutoff.slice(0, 4) !== anchor.slice(0, 4))}。`
      : starred
        ? '仅显示已关注的企业或事项。'
        : week
          ? '同一企业合并展示，展开可看本周各次披露。'
          : remaining
            ? `共 ${companies.length} 家，优先展示 ${edition.length} 家。`
            : '优先看可跟进的业务，展开可查原文。';
    const titleText = week ? '一周进展' : fallback ? '最近披露' : '企业要闻';
    const emptyText = starred ? '这段时间暂无已关注的重点披露。' : '本期暂无收录的重点业务。';
    const draw = (groups) => groups.map((g) => reportCard(g, { plans, lanes, day })).join('');
    const cards = edition.length
      ? week
        ? chunks(edition, pageSize, draw)
        : draw(edition)
      : `<div class="work-blank">${emptyText}<a href="${link({ scope: 'week', level: '', text: '' })}">看近 7 日周报${icon('right')}</a> <a href="${work()}">浏览业务机会${icon('right')}</a></div>`;
    const more = remaining
      ? `<div class="edition-bottom"><a href="${allEvents}">还有 ${remaining} 家，查看当日全部动态${icon('right')}</a></div>`
      : '';
    const contact = contactList(plans, day);
    const due = [...plans.values()].filter((p) => p.next && p.next <= day).length;
    return `<div class="morning-layout">
        <section class="morning-brief">
        ${dateTools(s, anchor, week)}
        <div class="mobile-agenda"><a href="#opportunities?scope=mine">${due ? `${due} 项联系到期` : '我的跟进'}${icon('right')}</a><a href="#opportunities?from=7">本周日程${icon('right')}</a><a href="#opportunities?level=maturity&kind=debt">债券到期${icon('right')}</a></div>
        <div class="report-head"><div><h2>${titleText}</h2><span>${phrase}</span></div>${extra}</div>
        ${cards}${more}
        <div class="edition-bottom"><a href="#feed?ch=listed">上市公司全部公告${icon('right')}</a><a href="#alerts">未处理提醒${icon('right')}</a><a href="#docs?range=all">公告原文库${icon('right')}</a></div>
        </section>
        <aside class="morning-side" aria-label="接下来要办的事">${anchor !== info.today ? '<p class="today-only">以下日程按今天计算</p>' : ''}
        ${plans.size ? contact : ''}
        ${calendar(reminders, day)}
        ${bondSide(bonds, plans, day)}
        ${plans.size ? '' : contact}
        </aside>
      </div>`;
  }
  function edit(key) {
    const plans = contacts(),
      record = plans.get(key),
      project = catalog.get(key);
    if (!record && !project) return;
    const today = clock(),
      name = project?.name || record?.name;
    const what = project?.story || project?.title || record.what;
    const box = $('#contact-plan');
    box.dataset.contactId = key;
    box.innerHTML = `<form>
      <header><h2 id="contact-title">联系安排</h2><button type="button" aria-label="取消" data-contact-cancel>${icon('close')}</button></header>
      <strong>${esc(name)}</strong><p>${esc(what)}</p>
      <label class="contact-check"><input type="checkbox" name="touched" ${record?.touched ? 'checked' : ''}>已联系</label>
      <label class="date-label">下次联系<input name="next" type="date" min="${today}" max="2099-12-31" value="${record?.next && record.next >= today ? record.next : record?.next ? today : ''}"></label>
      <div class="contact-picks">${[
        [0, '今天'],
        [1, '明天'],
        [7, '一周后'],
        [30, '30 天后'],
        ['', '暂不定期'],
      ]
        .map(([n, label]) => `<button type="button" data-plan-day="${n}">${label}</button>`)
        .join('')}</div>
      <p class="contact-scope">只保存在这个浏览器。到期后在晨报中提醒，不改变公开项目阶段。</p>
      <div class="contact-warning" role="alert"></div>
      <div class="contact-actions">${record ? '<button type="button" data-forget>移出跟进</button>' : ''}<button type="submit" class="contact-save">保存安排</button></div></form>`;
    const form = $('form', box);
    const warning = $('.contact-warning', box);
    const save = (remove) => {
      const map = contacts();
      if (remove) map.delete(key);
      else {
        const next = form.elements.next.value;
        if (next && (!validDay(next) || next < today)) {
          warning.textContent = '请选择今天或以后的日期。';
          return;
        }
        map.set(key, {
          name,
          what,
          anchor: record?.anchor || project?.id,
          next,
          touched: form.elements.touched.checked,
          since: record?.since || today,
        });
      }
      try {
        localStorage.setItem(memory, JSON.stringify(Object.fromEntries(map)));
      } catch {
        warning.textContent = '无法写入本机存储，联系安排还没有保存。';
        return;
      }
      box.close();
      say(remove ? '已移出跟进' : form.elements.next.value ? '已保存，到期会在晨报提醒' : '已加入我的跟进');
      repaint();
    };
    form.onsubmit = (ev) => {
      ev.preventDefault();
      save(false);
    };
    form.onclick = (ev) => {
      const b = ev.target.closest('button')?.dataset;
      if (!b) return;
      if ('contactCancel' in b) box.close();
      if ('planDay' in b)
        form.elements.next.value = b.planDay === '' ? '' : plusDays(today, Number(b.planDay));
      if ('forget' in b) save(true);
    };
    box.showModal();
  }
  async function repaint() {
    if (!state || !title(state)) return;
    const opened = $$('.work-trail[open]').map((d) => d.closest('[data-project]')?.dataset.project);
    const top = window.scrollY;
    const active = document.activeElement?.dataset.contact;
    const url = location.hash;
    await render(false);
    if (url !== location.hash) return;
    for (const d of $$('.work-trail'))
      if (opened.includes(d.closest('[data-project]')?.dataset.project)) d.open = true;
    if (active)
      $$('[data-contact]')
        .find((b) => b.dataset.contact === active)
        ?.focus({ preventScroll: true });
    window.scrollTo(0, top);
  }
  function clear(s) {
    clearTimeout(timer);
    display = [];
    catalog = new Map();
    if ($('#contact-plan').open) $('#contact-plan').close();
    if (!title(s)) lastCheck = '';
  }
  function checkClock() {
    if (!state || !title(state) || document.hidden || $('#contact-plan').open || $('#drawer').open) return;
    const now = beijing();
    if (
      lastCheck &&
      (now.slice(0, 10) !== lastCheck.slice(0, 10) ||
        display.some((p) => p.next?.length > 10 && p.next <= now && p.next > lastCheck))
    )
      repaint();
    else resume();
  }
  function resume() {
    clearTimeout(timer);
    const now = beijing(),
      end = plusDays(now.slice(0, 10), 1) + ' 00:00';
    const stamps = display.map((p) => p.next).filter((t) => t && t.length > 10 && t > now);
    const next = [...stamps, end].sort()[0];
    timer = setTimeout(
      checkClock,
      Math.max(1000, Date.parse(next.replace(' ', 'T') + ':00+08:00') - Date.now() + 200),
    );
  }
  function mount(screen) {
    lastCheck = beijing();
    screen.onclick = (ev) => {
      const btn = ev.target.closest('[data-contact]');
      if (btn) edit(btn.dataset.contact);
    };
    screen.onchange = (ev) => {
      if (ev.target.hasAttribute('data-report-day') && validDay(ev.target.value)) {
        goto({ from: ev.target.value === info.today ? '' : ev.target.value });
      }
    };
    resume();
  }
  document.addEventListener('visibilitychange', checkClock);
  window.addEventListener('pageshow', checkClock);
  document.addEventListener(
    'close',
    (ev) => {
      if (ev.target.matches('#drawer,#contact-plan')) checkClock();
    },
    true,
  );
  window.addEventListener('storage', (ev) => {
    if (ev.key === memory && state && title(state) && !$('#contact-plan').open) repaint();
  });
  function deadlineLabel(e) {
    const now = beijing();
    const { next, access, can } = entry({ ...e, lane: 'tender', status: 'live', step: e.stage }, now);
    if (next && can) return '领标至 ' + cnDate(next.slice(0, 10));
    return access;
  }
  return { title, clear, mount, page, morning, deadlineLabel };
})();
