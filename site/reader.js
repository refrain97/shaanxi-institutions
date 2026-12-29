'use strict';

// The headline and progress chart are independent of fetched data. They keep no
// reference to a page once it has been replaced.
const Reader = (() => {
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const pref = 'sx-institutions:headline:1';
  let timer = 0,
    manualPause = null,
    gesture = null,
    suppressLeadClick = 0;
  try {
    manualPause = localStorage.getItem(pref);
  } catch {}
  const paused = () => (manualPause === null ? motion.matches : manualPause === 'pause');
  const playIcon = () =>
    paused()
      ? '<svg viewBox="0 0 24 24"><path d="M7 5v14l12-7z" fill="currentColor"/></svg>'
      : '<svg viewBox="0 0 24 24"><path d="M7 5v14M17 5v14" stroke="currentColor" stroke-width="3" /></svg>';
  function paintPause(box) {
    const btn = $('[data-rotation]', box);
    if (!btn) return;
    btn.innerHTML = playIcon();
    btn.title = paused() ? '自动播放看点' : '暂停自动轮播';
    btn.setAttribute('aria-label', btn.title);
  }
  function schedule() {
    clearTimeout(timer);
    const box = $('#lead');
    if (!box || !box.querySelector('[data-rotation]') || paused() || document.hidden || gesture) return;
    // A busy reader always gets the whole interval again after looking away.
    timer = setTimeout(() => {
      if (!box.isConnected) return;
      const rect = box.getBoundingClientRect();
      if (
        rect.bottom <= 0 ||
        rect.top >= innerHeight ||
        $('dialog[open]') ||
        (box.matches(':hover') && matchMedia('(hover:hover)').matches) ||
        box.matches(':focus-within')
      )
        return schedule();
      showFeature(1, true);
    }, 6200);
  }
  function headline(box, date, title, id, dir, auto, href = '') {
    const keep =
      box.contains(document.activeElement) && document.activeElement.matches(':focus-visible')
        ? document.activeElement.dataset.step
        : '';
    const old = $('.lead-headline', box)?.textContent;
    const controls =
      highlights.length > 1
        ? `<div class="turns">
      <button type="button" aria-label="上一条看点" data-step="-1">${icon('left')}</button>
      <span>${spotlight + 1} / ${highlights.length}</span>
      <button type="button" aria-label="下一条看点" data-step="1">${icon('right')}</button>
      <button type="button" data-rotation></button></div>`
        : '';
    const story = href
      ? `<a class="lead-headline" href="${esc(href)}" title="${esc(title)}">${esc(title)}</a>`
      : `<button data-item="${esc(id)}" class="lead-headline" title="${esc(title)}">${esc(title)}</button>`;
    box.innerHTML = `<div class="lead-label"><b>本期看点</b><span>${esc(date)}</span>${controls}</div>
       <div class="lead-slides" aria-live="${auto ? 'off' : 'polite'}">${story}</div>`;
    paintPause(box);
    const label = $('.lead-headline', box);
    if (dir && old && !motion.matches && label.animate) {
      const ghost = document.createElement('span');
      ghost.setAttribute('aria-hidden', 'true');
      ghost.className = 'lead-headline slide-exit';
      ghost.textContent = old;
      label.after(ghost);
      const opt = { duration: 490, easing: 'cubic-bezier(.25,.65,.22,1)' };
      ghost.animate(
        [
          { transform: 'translateX(0)', opacity: 1 },
          { transform: `translateX(${-dir * 100}%)`, opacity: 0 },
        ],
        opt,
      ).onfinish = () => ghost.remove();
      label.animate(
        [
          { transform: `translateX(${dir * 100}%)`, opacity: 0.2 },
          { transform: 'translateX(0)', opacity: 1 },
        ],
        opt,
      );
    }
    if (keep && !auto && !matchMedia('(pointer:coarse)').matches)
      box.querySelector('[data-step="' + keep + '"]')?.focus({ preventScroll: true });
    box.onpointerenter = () => clearTimeout(timer);
    box.onpointerleave = schedule;
    box.onfocusout = schedule;
    box.onpointerdown = (ev) => {
      if (ev.target.closest('.turns') || highlights.length < 2 || !ev.isPrimary) return;
      gesture = { x: ev.clientX, y: ev.clientY, id: ev.pointerId };
      clearTimeout(timer);
    };
    schedule();
  }
  window.addEventListener('pointerup', (e) => {
    if (!gesture || e.pointerId !== gesture.id) return;
    const dx = e.clientX - gesture.x,
      dy = e.clientY - gesture.y;
    gesture = null;
    if (Math.abs(dx) > 34 && Math.abs(dx) > 1.4 * Math.abs(dy) && $('#lead')) {
      suppressLeadClick = performance.now() + 420;
      showFeature(dx < 0 ? 1 : -1);
    } else schedule();
  });
  window.addEventListener('pointercancel', () => {
    if (gesture) {
      gesture = null;
      schedule();
    }
  });
  document.addEventListener(
    'click',
    (e) => {
      if (!e.target.closest('#lead')) return;
      if (performance.now() < suppressLeadClick && !e.target.closest('.turns')) {
        e.preventDefault();
        e.stopPropagation();
        return;
      }
      const btn = e.target.closest('[data-rotation]');
      if (btn) {
        manualPause = paused() ? 'play' : 'pause';
        try {
          localStorage.setItem(pref, manualPause);
        } catch {}
        paintPause($('#lead'));
        if (!paused() && e.detail) btn.blur();
        schedule();
      }
    },
    true,
  );
  motion.addEventListener('change', () => {
    if ($('#lead')) paintPause($('#lead'));
    schedule();
  });
  document.addEventListener('visibilitychange', schedule);

  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  // Like a series of trading sessions, each disclosure has its own horizontal
  // slot. In particular, three notices on the same date are three distinct keys.
  function trace(group, index, shortStep) {
    const n = group.length,
      first = group[0],
      last = group.at(-1);
    if (n < 2) return '';
    const sameYear = first.date.slice(0, 4) === last.date.slice(0, 4);
    const label = (r) => r.date.slice(sameYear ? 5 : 2).replaceAll('-', '/');
    const dates = `<span class="trace-period"><button data-point="0" title="首份披露">${esc(first.date.replaceAll('-', '/'))}</button>
      <span>—</span><button data-point="${n - 1}" title="末份披露">${sameYear ? label(last) : last.date.replaceAll('-', '/')}</button></span>`;
    const controls =
      n < 3
        ? ''
        : `<div class="trace-controls">${dates}
      <div class="trace-tools">
      <button data-scale="less" aria-label="缩小时间轴" title="缩小">−</button><button data-scale="more" aria-label="放大时间轴" title="放大">＋</button>
      <button data-scale="all" aria-label="重置时间轴，显示全程" title="显示首尾及全部节点">全程</button>
      <button data-stops aria-expanded="false">节点表${icon('down')}</button></div></div>`;
    return `<section class="trace" data-count="${n}" aria-label="公告进度">${controls}
     <div class="trace-row">
       <button data-shift="-1" aria-label="上一节点">${icon('left')}</button>
       <div class="trace-plot" role="group" aria-label="按公告先后排列。拖动浏览，双指缩放，使用左右方向键选择节点。">
         <div class="trace-line"></div>
         ${group
           .map(
             (r, i) => `<button class="trace-point" data-point="${i}" aria-pressed="${i === index}"
           aria-label="${esc(r.date + ' ' + shortStep(r) + ' ' + (r.metric || r.title))}" title="${esc(r.date + ' · ' + shortStep(r) + ' · ' + (r.metric || r.title))}">
           <time>${label(r)}</time><i></i><b>${esc(shortStep(r))}</b>${r.metric ? `<span>${esc(r.metric)}</span>` : ''}</button>`,
           )
           .join('')}
       </div>
       <button data-shift="1" aria-label="下一节点">${icon('right')}</button>
       <span class="trace-tip" aria-hidden="true" hidden></span>
     </div>
     <div class="trace-navigator" hidden>
       <div class="trace-map" title="拖动选区平移，拖动两端缩放">${group.map((_, i) => `<i style="left:${(100 * i) / (n - 1)}%"></i>`).join('')}
       <div class="trace-selection"><button data-edge="left" aria-label="平移或调整左边界" role="slider" aria-orientation="horizontal"></button>
       <button data-edge="right" aria-label="平移或调整右边界" role="slider" aria-orientation="horizontal"></button></div></div>
       <output></output>
     </div>
     <div class="trace-current"><time></time><span></span></div>
     <div class="trace-list" hidden>${group.map((r, i) => `<button data-point="${i}"><time>${label(r)}</time><span>${esc(shortStep(r))}</span>${r.metric ? `<b>${esc(r.metric)}</b>` : ''}</button>`).join('')}</div>
    </section>`;
  }

  const charts = new WeakMap();
  let observer, redraw = 0;
  const pendingCharts = new Set();
  function stopCharts() {
    observer?.disconnect();
    cancelAnimationFrame(redraw);
    pendingCharts.clear();
    redraw = 0;
  }
  function mount(root, choose) {
    stopCharts();
    if (!root.querySelector('.trace')) return;
    observer = new ResizeObserver((entries) => {
      // Reflow may change the height of the labels. Don't write layout during resize delivery.
      for (const e of entries) pendingCharts.add(e.target);
      if (redraw) return;
      redraw = requestAnimationFrame(() => {
        redraw = 0;
        for (const el of pendingCharts) if (el.isConnected) charts.get(el)?.draw();
        pendingCharts.clear();
      });
    });
    for (const el of $$('.trace', root)) {
      const chart = createChart(el, choose);
      charts.set(el, chart);
      chart.draw();
      observer.observe(el);
    }
  }
  function update(card, idx) {
    charts.get($('.trace', card))?.select(idx);
  }
  function createChart(el, choose) {
    const card = el.closest('[data-track-key]'),
      plot = $('.trace-plot', el),
      points = $$('.trace-point', el);
    const n = points.length,
      end = n - 1,
      dates = points.map((b) => $('time', b).textContent);
    const labelGap = dates[0].length > 5 ? 59 : 41;
    const tip = $('.trace-tip', el);
    for (const p of points) p.removeAttribute('title');
    const list = $('.trace-list', el),
      all = $$('button', list),
      mini = $('.trace-navigator', el),
      map = $('.trace-map', mini);
    let current = Number(card.dataset.index),
      left = 0,
      span = end;
    let step = 0,
      pad = 0,
      px = 0;
    let drag = null,
      pinch = null,
      stopClick = 0;
    const fingers = new Map();
    function setRange(start, width) {
      span = clamp(width, 1, end);
      if (end - span < 0.08) span = end;
      left = clamp(span === 1 ? Math.round(start) : start, 0, end - span);
      // Never leave the detail pane showing a date outside the visible range.
      if (current < left || current > left + span) {
        choose(card, clamp(Math.round(left + span / 2), Math.ceil(left), Math.floor(left + span)));
        return;
      }
      draw();
    }
    function select(idx) {
      current = idx;
      if (current < left || current > left + span) left = clamp(current - span / 2, 0, end - span);
      draw();
    }
    function zoom(ratio, focal) {
      const target = clamp(span * ratio, 1, end);
      const fraction = focal === undefined ? 0.5 : clamp((focal - left) / span, 0, 1);
      setRange(left + fraction * (span - target), target);
    }
    function draw() {
      tip.hidden = true;
      px = plot.clientWidth;
      if (!px) return;
      const first = Math.ceil(left - 1e-6),
        last = Math.floor(left + span + 1e-6),
        full = span === end;
      pad = clamp(px / (span + 1) / 2, labelGap / 2 + 1.5, 95);
      step = (px - 2 * pad) / span;
      const sparse = step >= 95 || span <= 2;
      const tight = !sparse && step < labelGap + 3;
      const metric = points.some((p, i) => i >= first && i <= last && $('span', p));
      el.classList.toggle('is-wide', sparse);
      el.classList.toggle('is-dense', tight);
      el.classList.toggle('is-zoomed', !full);
      el.classList.toggle('has-values', metric && sparse);
      const position = (i) => pad + (i - left) * step;
      const baseline = $('.trace-line', plot);
      baseline.style.left = (first === 0 ? position(0) : 0) + 'px';
      baseline.style.right = (last === end ? px - position(end) : 0) + 'px';
      // Place each date once, letting two rows share small screens. Keep the
      // selected node, both ends and every filing dot even when space is tight.
      const slots = [[], []],
        seen = new Set(),
        captions = [];
      const priority = [...new Set([current, first, last, ...points.keys()])].filter(
        (i) => i >= first && i <= last,
      );
      for (const i of priority) {
        const x = position(i),
          p = points[i];
        const row = sparse
          ? 0
          : slots.findIndex((a, j) => (tight || !j) && a.every((pos) => Math.abs(x - pos) >= labelGap));
        const display = row >= 0 && (!seen.has(dates[i]) || sparse);
        p.classList.toggle('hide-day', !display);
        p.classList.toggle('under', display && row === 1);
        if (display) {
          slots[row].push(x);
          seen.add(dates[i]);
        }
        const width = Math.min(px, Math.max(85, Math.min(155, step * 0.9)));
        const center = clamp(x, width / 2, px - width / 2);
        const caption = sparse || (!tight && captions.every((pos) => Math.abs(center - pos) >= width + 6));
        p.classList.toggle('show-step', caption);
        if (caption) captions.push(center);
        p.style.setProperty('--anchor', (sparse ? 0 : center - x) + 'px');
        p.style.setProperty('--title-w', (sparse ? Math.min(step - 4, pad * 2 - 2) : width) + 'px');
        p.style.left = x + 'px';
        p.style.width = Math.max(10, Math.min(step - 1, pad * 2)) + 'px';
      }
      let activeVisible = current >= first && current <= last;
      points.forEach((p, i) => {
        p.hidden = i < first || i > last;
        p.tabIndex = (activeVisible ? current : first) === i ? 0 : -1;
        p.setAttribute('aria-pressed', i === current);
        all[i].setAttribute('aria-pressed', i === current);
      });
      $('[data-shift="-1"]', el).disabled = current === 0;
      $('[data-shift="1"]', el).disabled = current === end;
      if (n > 2) {
        $('[data-scale="less"]', el).disabled = full;
        $('[data-scale="more"]', el).disabled = span <= 1.001;
        $('[data-scale="all"]', el).setAttribute('aria-pressed', full);
      }
      mini.hidden = full;
      const win = $('.trace-selection', map);
      win.style.left = (100 * left) / end + '%';
      win.style.width = (100 * span) / end + '%';
      for (const edge of $$('[data-edge]', map)) {
        const at = edge.dataset.edge === 'left' ? first : last;
        edge.setAttribute('aria-valuemin', 1);
        edge.setAttribute('aria-valuemax', n);
        edge.setAttribute('aria-valuenow', at + 1);
        edge.setAttribute('aria-valuetext', dates[at] + ' 第 ' + (at + 1) + ' 条');
      }
      $('output', mini).textContent = dates[first] + ' – ' + dates[last];
      const summary = $('.trace-current', el);
      const caption = $('b', points[current]);
      const fits = (part) => !part || (part.clientWidth > 0 && part.scrollWidth <= part.clientWidth);
      summary.hidden = n < 3 || (activeVisible && fits(caption) && fits($('span', points[current])));
      $('time', summary).textContent = dates[current];
      $('span', summary).textContent =
        $('b', points[current]).textContent +
        ($('span', points[current]) ? ' · ' + $('span', points[current]).textContent : '');
    }
    function jump(i, focus = false) {
      const target = clamp(Math.round(i), 0, end);
      if (target !== current) choose(card, target);
      else select(target);
      if (focus) points[target].focus({ preventScroll: true });
    }
    function slot(x) {
      return left + (x - plot.getBoundingClientRect().left - pad) / step;
    }
    function factorAt(x) {
      return clamp(slot(x), left, left + span);
    }
    function scale(dir) {
      const center = current >= left && current <= left + span ? current : left + span / 2;
      zoom(dir === 'all' ? end : dir === 'less' ? 1.7 : 1 / 1.7, center);
    }
    el.addEventListener(
      'click',
      (e) => {
        const btn = e.target.closest('button');
        if (performance.now() < stopClick && e.detail && e.target.closest('.trace-plot,.trace-map')) {
          e.preventDefault();
          e.stopPropagation();
          return;
        }
        if (btn?.dataset.scale) scale(btn.dataset.scale);
        else if (btn?.hasAttribute('data-stops')) {
          list.hidden = !list.hidden;
          btn.setAttribute('aria-expanded', !list.hidden);
        } else if (!btn && e.target.closest('.trace-plot')) jump(slot(e.clientX));
      },
      true,
    );
    el.addEventListener('keydown', (e) => {
      const edge = e.target.dataset.edge,
        delta = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0;
      if (edge && delta) {
        e.preventDefault();
        if (edge === 'left') {
          const change = clamp(delta, -left, span - 1);
          setRange(left + change, span - change);
        } else setRange(left, Math.min(end - left, span + delta));
        return;
      }
      if (!e.target.closest('.trace-plot')) return;
      if (delta) jump(current + delta, true);
      else if (e.key === 'Home' || e.key === 'End') jump(e.key === 'Home' ? 0 : end, true);
      else if (['+', '=', '-', '0'].includes(e.key))
        scale(e.key === '0' ? 'all' : e.key === '-' ? 'less' : 'more');
      else return;
      e.preventDefault();
    });
    plot.addEventListener(
      'wheel',
      (e) => {
        if (!step || n <= 2) return;
        if (!e.ctrlKey && !e.metaKey && (Math.abs(e.deltaX) > Math.abs(e.deltaY) || e.shiftKey)) {
          if (span < end) {
            e.preventDefault();
            setRange(left + (e.deltaX || e.deltaY) / step, span);
          }
        } else if (e.ctrlKey || e.metaKey || plot.matches(':focus-within')) {
          e.preventDefault();
          zoom(Math.exp(clamp(e.deltaY * (e.deltaMode ? 16 : 1) * 0.006, -0.65, 0.65)), factorAt(e.clientX));
        }
      },
      { passive: false },
    );
    plot.addEventListener('dblclick', (e) => {
      if (n > 2) {
        if (span < end) setRange(0, end);
        else zoom(0.4, factorAt(e.clientX));
      }
    });
    plot.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      tip.hidden = true;
      stopClick = 0;
      fingers.set(e.pointerId, e.clientX);
      if (fingers.size === 1) drag = { x: e.clientX, y: e.clientY, left, step, mode: null };
      else if (fingers.size === 2) {
        const [a, b] = fingers.values();
        pinch = { distance: Math.max(8, Math.abs(a - b)), center: factorAt((a + b) / 2), span };
        drag = null;
        for (const id of fingers.keys()) plot.setPointerCapture(id);
      }
    });
    plot.addEventListener('pointermove', (e) => {
      if (e.pointerType === 'mouse' && !fingers.size && step > 0) {
        const i = clamp(Math.round(slot(e.clientX)), Math.ceil(left - 1e-6), Math.floor(left + span + 1e-6));
        const p = points[i];
        tip.hidden = false;
        tip.textContent =
          dates[i] + '  ·  ' + $('b', p).textContent + ($('span', p) ? '  ' + $('span', p).textContent : '');
        const center = plot.offsetLeft + pad + (i - left) * step;
        const half = tip.offsetWidth / 2;
        tip.style.left = clamp(center, half, plot.parentElement.clientWidth - half) + 'px';
        return;
      }
      if (!fingers.has(e.pointerId)) return;
      fingers.set(e.pointerId, e.clientX);
      if (pinch && fingers.size === 2) {
        const [a, b] = fingers.values();
        const range = clamp((pinch.span * pinch.distance) / Math.max(6, Math.abs(a - b)), 1, end);
        const ratio = clamp(((a + b) / 2 - plot.getBoundingClientRect().left - pad) / (px - 2 * pad), 0, 1);
        setRange(pinch.center - ratio * range, range);
        return;
      }
      if (!drag) return;
      const dx = e.clientX - drag.x;
      if (!drag.mode) {
        if (Math.abs(dx) < 5 || Math.abs(dx) < Math.abs(e.clientY - drag.y)) return;
        drag.mode = span === end ? 'scrub' : 'pan';
        plot.setPointerCapture(e.pointerId);
        plot.classList.add('dragging');
      }
      if (drag.mode === 'scrub') jump(slot(e.clientX));
      else setRange(drag.left - dx / drag.step, span);
    });
    function endDrag(e) {
      // Touch starts with implicit capture on the individual dot. Its loss
      // bubbles here when capture is transferred to the plot mid-gesture.
      if (e.type === 'lostpointercapture' && e.target !== plot && plot.hasPointerCapture(e.pointerId)) return;
      if (!fingers.has(e.pointerId)) return;
      if (pinch || drag?.mode) stopClick = performance.now() + 380;
      fingers.delete(e.pointerId);
      if (fingers.size < 2) pinch = null;
      if (!fingers.size) {
        drag = null;
        plot.classList.remove('dragging');
      }
    }
    plot.addEventListener('pointerleave', (e) => {
      tip.hidden = true;
      if (!plot.hasPointerCapture(e.pointerId) && !pinch) endDrag(e);
    });
    for (const k of ['pointerup', 'pointercancel', 'lostpointercapture']) plot.addEventListener(k, endDrag);

    let handle = null;
    map.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      const edge = e.target.dataset.edge;
      const value = ((e.clientX - map.getBoundingClientRect().left) * end) / map.clientWidth;
      if (!edge && !e.target.closest('.trace-selection')) setRange(value - span / 2, span);
      handle = { edge, x: e.clientX, left, span };
      map.setPointerCapture(e.pointerId);
    });
    map.addEventListener('pointermove', (e) => {
      if (!handle || !map.hasPointerCapture(e.pointerId)) return;
      const d = ((e.clientX - handle.x) * end) / map.clientWidth;
      const a = handle.left,
        b = a + handle.span;
      if (handle.edge === 'left') {
        const x = clamp(a + d, 0, b - 1);
        setRange(x, b - x);
      } else if (handle.edge === 'right') setRange(a, clamp(b + d, 1, end - a));
      else setRange(a + d, handle.span);
    });
    map.addEventListener('lostpointercapture', (e) => {
      if (e.target === map) handle = null;
    });
    return { draw, select };
  }
  function clear() {
    clearTimeout(timer);
    stopCharts();
    gesture = null;
  }
  return { headline, trace, mount, update, clear };
})();
