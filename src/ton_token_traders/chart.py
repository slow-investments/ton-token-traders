"""Self-contained HTML page with an interactive chart of how the top holders moved.

The page embeds the data produced by :func:`holders_report.history_to_dict` and draws
everything in the browser with plain SVG: no network access, no dependencies.
"""

import html
import json

_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root {
  color-scheme: light;
  --page: #f4f3ef; --surface: #fcfcfb; --ink: #0b0b0b; --ink2: #52514e; --muted: #898781;
  --grid: #e9e8e2; --axis: #c3c2b7; --border: rgba(11, 11, 11, .10);
  --up: #2a78d6; --down: #e34948; --flat: #a9a79e;
  --warn-bg: #faeeda; --warn-ink: #633806;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --page: #111110; --surface: #1a1a19; --ink: #f0efec; --ink2: #c3c2b7; --muted: #898781;
    --grid: #262624; --axis: #383835; --border: rgba(255, 255, 255, .10);
    --up: #3987e5; --down: #e66767; --flat: #62615c;
    --warn-bg: #412402; --warn-ink: #fac775;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink);
  font: 14px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main { max-width: 1180px; margin: 0 auto; padding: 28px 16px 56px; }
h1 { font-size: 22px; font-weight: 600; margin: 0; }
h2 { font-size: 16px; font-weight: 600; margin: 32px 0 10px; }
.sub { color: var(--ink2); margin: 4px 0 0; }
.sub a { color: inherit; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
.warn { background: var(--warn-bg); color: var(--warn-ink); border-radius: 8px; padding: 8px 12px; margin: 14px 0 0; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; margin-top: 18px; }
.chart { position: relative; overflow-x: auto; padding: 8px 4px 4px; }
svg { display: block; width: 100%; height: auto; font-variant-numeric: tabular-nums; }
svg text { font-size: 13px; fill: var(--ink); }
svg .muted { fill: var(--muted); }
svg .ink2 { fill: var(--ink2); }
svg .small { font-size: 11px; }
.grid { stroke: var(--grid); stroke-width: 1; }
.outline { stroke: var(--axis); stroke-width: 1; stroke-dasharray: 3 4; }
.cross { stroke: var(--axis); stroke-width: 1; visibility: hidden; }
.seg { fill: none; stroke-linecap: round; stroke-linejoin: round; stroke-width: 2.5; }
.seg.up { stroke: var(--up); }
.seg.down { stroke: var(--down); }
.seg.flat { stroke: var(--flat); stroke-width: 1.5; }
.dot { fill: var(--ink2); stroke: var(--surface); stroke-width: 2; }
.dot.out { fill: var(--surface); stroke: var(--muted); stroke-width: 1.5; }
.track, .lab { transition: opacity .12s; }
.has-active .track:not(.active), .has-active .lab:not(.active) { opacity: .16; }
.track.active .seg { stroke-width: 4; }
.track.active .seg.flat { stroke-width: 2.5; }
.lab { cursor: pointer; }
.lab:focus { outline: none; }
.lab:focus-visible text { text-decoration: underline; }
.hit { fill: transparent; cursor: pointer; }
.tip { position: absolute; z-index: 2; pointer-events: none; visibility: hidden; max-width: 340px;
  background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  box-shadow: 0 6px 24px rgba(0, 0, 0, .14); padding: 10px 12px; font-size: 13px; }
.tip .name { font-weight: 600; }
.tip .tag { color: var(--ink2); font-weight: 400; margin-left: 6px; }
.tip .addr { color: var(--muted); word-break: break-all; }
.tip .row { margin-top: 6px; }
.tip .val { font-weight: 600; font-variant-numeric: tabular-nums; }
.tip .hint { color: var(--muted); margin-top: 6px; font-size: 12px; }
.legend { display: flex; flex-wrap: wrap; gap: 6px 20px; padding: 6px 16px 14px; color: var(--ink2); font-size: 13px; }
.legend span { display: inline-flex; align-items: center; gap: 7px; }
.key { display: inline-block; width: 22px; height: 0; border-top: 2.5px solid var(--flat); border-radius: 2px; }
.key.up { border-color: var(--up); }
.key.down { border-color: var(--down); }
.key.flat { border-top-width: 1.5px; }
.key.dash { border-top: 1px dashed var(--axis); }
.events { padding: 4px 16px 12px; }
.interval { padding: 10px 0; border-top: 1px solid var(--border); }
.interval:first-child { border-top: 0; }
.interval h3 { font-size: 13px; font-weight: 600; margin: 0 0 4px; }
.interval .none { color: var(--muted); font-weight: 400; margin-left: 8px; }
.ev { display: grid; grid-template-columns: 18px 190px minmax(120px, 220px) 130px 1fr; gap: 0 12px;
  padding: 2px 0; font-variant-numeric: tabular-nums; }
.ev .mark { color: var(--ink2); }
.ev .delta { text-align: right; }
.ev .cause { color: var(--ink2); }
.shift { color: var(--muted); padding: 2px 0 0 30px; }
.ev a, .shift a, td a { color: inherit; text-decoration: none; }
.ev a:hover, .shift a:hover, td a:hover { text-decoration: underline; }
details { padding: 0 16px; }
summary { cursor: pointer; padding: 12px 0; font-weight: 600; }
.scroll { overflow-x: auto; padding-bottom: 14px; }
table { border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; white-space: nowrap; }
th, td { padding: 4px 10px; text-align: right; border-top: 1px solid var(--border); }
th { color: var(--ink2); font-weight: 600; border-top: 0; }
th:first-child, td:first-child { text-align: left; }
td .rk { color: var(--muted); margin-right: 6px; }
@media (max-width: 760px) { .ev { grid-template-columns: 18px 1fr 110px; } .ev .move, .ev .cause { grid-column: 2 / -1; } }
</style>
</head>
<body>
<main>
  <h1 id="title"></h1>
  <p class="sub" id="subtitle"></p>
  <div id="warnings"></div>
  <div class="card">
    <div class="chart" id="chart"><div class="tip" id="tip"></div></div>
    <div class="legend">
      <span><i class="key up"></i>balance grew</span>
      <span><i class="key down"></i>balance fell</span>
      <span><i class="key flat"></i>balance unchanged</span>
      <span><i class="key dash"></i>below the line: outside the top</span>
    </div>
  </div>
  <h2>Changes between snapshots</h2>
  <div class="card"><div class="events" id="events"></div></div>
  <div class="card">
    <details>
      <summary>Place and balance of every tracked holder at each snapshot</summary>
      <div class="scroll"><table id="table"></table></div>
    </details>
  </div>
</main>
<script type="application/json" id="data">__DATA__</script>
<script>
(function () {
  'use strict';
  var D = JSON.parse(document.getElementById('data').textContent);
  var NS = 'http://www.w3.org/2000/svg';
  var top = D.top, snaps = D.snapshots, n = snaps.length, sym = D.token.symbol;
  var holders = Object.keys(D.tracks);
  var MARKS = { up: '↑', down: '↓', entered: '+', left: '−', same: '=' };
  var KIND_TAGS = { dex: 'DEX contract', contract: 'contract' };

  var full = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  var compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 });
  function signed(value, format) {
    var text = format.format(Math.abs(value));
    return (value > 0 ? '+' : value < 0 ? '−' : '') + text;
  }
  var withTime = D.period.step % 86400 !== 0;
  var dayFormat = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
  var timeFormat = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' });
  function day(t) { return dayFormat.format(new Date(t * 1000)); }
  function clock(t) { return timeFormat.format(new Date(t * 1000)); }
  function moment(t) { return day(t) + ', ' + clock(t) + ' UTC'; }
  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    for (var key in attrs || {}) node.setAttribute(key, attrs[key]);
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function svg(tag, attrs, text) {
    var node = document.createElementNS(NS, tag);
    for (var key in attrs || {}) node.setAttribute(key, attrs[key]);
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function clip(text, max) { return text.length > max ? text.slice(0, max - 1) + '…' : text; }
  function name(h) { return D.holders[h] ? D.holders[h].name : h; }
  function url(h) { return 'https://tonviewer.com/' + encodeURIComponent(h); }
  function inTop(point) { return point.rank !== null && point.rank <= top; }
  function place(rank) { return rank === null ? 'none' : '#' + rank; }

  // ---- header ----
  document.getElementById('title').textContent = sym + ' · top ' + top + ' holders';
  var subtitle = document.getElementById('subtitle');
  subtitle.append(moment(D.period.from) + ' → ' + moment(D.period.to) + ' · ' + n + ' snapshots · ');
  subtitle.append(el('a', { href: url(D.token.address), target: '_blank', rel: 'noopener', 'class': 'mono' }, D.token.address));
  D.warnings.forEach(function (warning) {
    document.getElementById('warnings').append(el('p', { 'class': 'warn' }, 'Warning: ' + warning));
  });

  // ---- geometry ----
  var rowH = top <= 12 ? 34 : top <= 20 ? 28 : 22;
  var padL = 250, padR = 262, padT = 46;
  var colW = Math.max(64, Math.min(120, 760 / (n - 1)));
  var plotW = colW * (n - 1);
  var W = padL + plotW + padR;
  var lineY = padT + top * rowH + 4;
  var outY = lineY + 20;
  var H = outY + 26;
  function X(i) { return padL + i * colW; }
  function Y(point) { return inTop(point) ? padT + (point.rank - 0.5) * rowH : outY; }

  var chart = document.getElementById('chart');
  var tip = document.getElementById('tip');
  var root = svg('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img',
    'aria-label': 'Rank of each top holder at every snapshot; details are in the tables below.' });
  root.style.minWidth = Math.round(W * 0.72) + 'px';
  chart.append(root);

  for (var r = 1; r <= top; r++) {
    var gy = padT + (r - 0.5) * rowH;
    root.append(svg('line', { 'class': 'grid', x1: padL, x2: padL + plotW, y1: gy, y2: gy }));
    root.append(svg('text', { 'class': 'muted small', x: padL - 14, y: gy + 4, 'text-anchor': 'end' }, String(r)));
  }
  root.append(svg('line', { 'class': 'outline', x1: padL - 8, x2: padL + plotW + 8, y1: lineY, y2: lineY }));
  root.append(svg('text', { 'class': 'muted small', x: padL - 14, y: outY + 4, 'text-anchor': 'end' }, 'outside top ' + top));
  snaps.forEach(function (snapshot, i) {
    root.append(svg('text', { 'class': 'ink2 small', x: X(i), y: withTime ? 14 : 22, 'text-anchor': 'middle' }, day(snapshot.time)));
    if (withTime) root.append(svg('text', { 'class': 'muted small', x: X(i), y: 28, 'text-anchor': 'middle' }, clock(snapshot.time)));
  });
  var cross = svg('line', { 'class': 'cross', y1: padT - 8, y2: outY + 8 });
  root.append(cross);

  // ---- tracks ----
  var trackOf = {}, labelsOf = {};
  var tracksLayer = svg('g'), labelsLayer = svg('g');
  root.append(tracksLayer, labelsLayer);
  holders.forEach(function (h) {
    var points = D.tracks[h];
    var group = svg('g', { 'class': 'track' });
    for (var i = 0; i < n - 1; i++) {
      var a = points[i], b = points[i + 1];
      if (!inTop(a) && !inTop(b)) continue;
      var change = b.balance - a.balance;
      var half = colW / 2;
      group.append(svg('path', {
        'class': 'seg ' + (change > 0 ? 'up' : change < 0 ? 'down' : 'flat'),
        d: 'M' + X(i) + ' ' + Y(a) + 'C' + (X(i) + half) + ' ' + Y(a) + ',' + (X(i + 1) - half) + ' ' + Y(b) + ',' + X(i + 1) + ' ' + Y(b)
      }));
    }
    points.forEach(function (point, i) {
      var touches = (i > 0 && inTop(points[i - 1])) || (i < n - 1 && inTop(points[i + 1]));
      if (inTop(point)) group.append(svg('circle', { 'class': 'dot', cx: X(i), cy: Y(point), r: 4.5 }));
      else if (touches) group.append(svg('circle', { 'class': 'dot out', cx: X(i), cy: outY, r: 3.5 }));
    });
    tracksLayer.append(group);
    trackOf[h] = group;
    labelsOf[h] = [];
  });

  function addLabel(h, index, build) {
    var link = svg('a', { 'class': 'lab', href: url(h), target: '_blank', rel: 'noopener', tabindex: '0' });
    build(link);
    link.addEventListener('pointerenter', function (event) { activate(h, index, event); });
    link.addEventListener('pointermove', function (event) { activate(h, index, event); });
    link.addEventListener('pointerleave', deactivate);
    link.addEventListener('focus', function () { activate(h, index, null); });
    link.addEventListener('blur', deactivate);
    labelsLayer.append(link);
    labelsOf[h].push(link);
  }
  holders.forEach(function (h) {
    var points = D.tracks[h], first = points[0], last = points[n - 1];
    if (inTop(first)) addLabel(h, 0, function (link) {
      var text = svg('text', { x: padL - 38, y: Y(first) + 4, 'text-anchor': 'end' });
      text.append(svg('tspan', { 'class': 'muted' }, compact.format(first.balance) + '  '));
      text.append(svg('tspan', {}, clip(name(h), 19)));
      link.append(text);
    });
    if (inTop(last)) addLabel(h, n - 1, function (link) {
      var x0 = padL + plotW + 16, y0 = Y(last) + 4, total = last.balance - first.balance;
      link.append(svg('text', { x: x0, y: y0 }, clip(name(h), 19)));
      link.append(svg('text', { 'class': 'muted', x: x0 + 190, y: y0, 'text-anchor': 'end' }, compact.format(last.balance)));
      link.append(svg('text', { 'class': 'ink2', x: x0 + 244, y: y0, 'text-anchor': 'end' }, total ? signed(total, compact) : '0'));
    });
    if (!inTop(first) && !inTop(last)) {
      var at = points.findIndex(inTop);
      if (at >= 0) addLabel(h, at, function (link) {
        link.append(svg('text', { 'class': 'ink2 small', x: X(at), y: Y(points[at]) - 9, 'text-anchor': 'middle' }, clip(name(h), 16)));
      });
    }
  });
  root.append(svg('text', { 'class': 'muted small', x: padL + plotW + 16 + 190, y: 22, 'text-anchor': 'end' }, 'now'));
  root.append(svg('text', { 'class': 'muted small', x: padL + plotW + 16 + 244, y: 22, 'text-anchor': 'end' }, 'change'));

  // ---- hover ----
  var active = null;
  function changeOf(h, i) {
    if (i === 0) return null;
    return D.intervals[i - 1].changes.find(function (change) { return change.holder === h; }) || null;
  }
  function fillTip(h, i) {
    var point = D.tracks[h][i], info = D.holders[h] || {};
    tip.replaceChildren();
    var head = el('div', { 'class': 'name' }, name(h));
    if (KIND_TAGS[info.kind]) head.append(el('span', { 'class': 'tag' }, KIND_TAGS[info.kind]));
    tip.append(head, el('div', { 'class': 'addr mono' }, h));
    var row = el('div', { 'class': 'row' });
    row.append(el('span', { 'class': 'val' }, full.format(point.balance) + ' ' + sym));
    row.append(' · ' + (inTop(point) ? 'place #' + point.rank : point.rank === null ? 'holds nothing' : 'place #' + point.rank + ', outside the top'));
    tip.append(row, el('div', { 'class': 'hint' }, moment(snaps[i].time)));
    if (i > 0) {
      var change = changeOf(h, i), delta = point.balance - D.tracks[h][i - 1].balance;
      var since = el('div', { 'class': 'row' });
      since.append('Since ' + day(snaps[i - 1].time) + (withTime ? ', ' + clock(snaps[i - 1].time) : '') + ': ');
      since.append(el('span', { 'class': 'val' }, delta ? signed(delta, full) : 'no change'));
      tip.append(since);
      if (change && change.cause) tip.append(el('div', {}, change.cause));
    }
    tip.append(el('div', { 'class': 'hint' }, 'Click to open in Tonviewer'));
  }
  function placeTip(event, i, h) {
    var box = chart.getBoundingClientRect(), rect = root.getBoundingClientRect(), scale = rect.width / W;
    var px, py;
    if (event) { px = event.clientX - box.left; py = event.clientY - box.top; }
    else { px = rect.left - box.left + X(i) * scale; py = rect.top - box.top + Y(D.tracks[h][i]) * scale; }
    px += chart.scrollLeft; py += chart.scrollTop;
    var width = tip.offsetWidth, height = tip.offsetHeight;
    var left = px + 16, topPx = py + 16;
    var maxLeft = chart.scrollLeft + chart.clientWidth - width - 8;
    if (left > maxLeft) left = Math.max(chart.scrollLeft + 8, px - width - 16);
    if (topPx + height > chart.clientHeight - 8) topPx = Math.max(8, py - height - 16);
    tip.style.left = left + 'px';
    tip.style.top = topPx + 'px';
  }
  function activate(h, i, event) {
    if (!active || active.h !== h || active.i !== i) {
      if (active) setActive(active.h, false);
      active = { h: h, i: i };
      setActive(h, true);
      root.classList.add('has-active');
      cross.setAttribute('x1', X(i)); cross.setAttribute('x2', X(i));
      cross.style.visibility = 'visible';
      fillTip(h, i);
    }
    tip.style.visibility = 'visible';
    placeTip(event, i, h);
  }
  function setActive(h, on) {
    trackOf[h].classList.toggle('active', on);
    labelsOf[h].forEach(function (label) { label.classList.toggle('active', on); });
  }
  function deactivate() {
    if (active) setActive(active.h, false);
    active = null;
    root.classList.remove('has-active');
    cross.style.visibility = 'hidden';
    tip.style.visibility = 'hidden';
  }
  var hit = svg('rect', { 'class': 'hit', x: padL - colW / 2, y: padT, width: plotW + colW, height: outY + 12 - padT });
  root.insertBefore(hit, labelsLayer);
  function holderAt(event) {
    var rect = root.getBoundingClientRect(), scale = W / rect.width;
    var mx = (event.clientX - rect.left) * scale, my = (event.clientY - rect.top) * scale;
    var i = Math.max(0, Math.min(n - 1, Math.round((mx - padL) / colW)));
    var rank = Math.floor((my - padT) / rowH) + 1;
    if (rank >= 1 && rank <= top) {
      var entry = snaps[i].top[rank - 1];
      return entry ? { h: entry.holder, i: i } : null;
    }
    // Below the line: the holder that has just left the top or is about to enter it.
    var near = holders.filter(function (h) {
      var points = D.tracks[h];
      return !inTop(points[i]) && ((i > 0 && inTop(points[i - 1])) || (i < n - 1 && inTop(points[i + 1])));
    });
    return near.length ? { h: near[0], i: i } : null;
  }
  hit.addEventListener('pointermove', function (event) {
    var found = holderAt(event);
    if (found) activate(found.h, found.i, event); else deactivate();
  });
  hit.addEventListener('pointerleave', deactivate);
  hit.addEventListener('click', function (event) {
    var found = holderAt(event);
    if (found) window.open(url(found.h), '_blank', 'noopener');
  });

  // ---- changes list ----
  var events = document.getElementById('events');
  function moveText(change) {
    if (change.kind === 'entered') return 'entered at ' + place(change.rank_to) + ' (was ' + place(change.rank_from) + ')';
    if (change.kind === 'left') return 'left, now ' + place(change.rank_to) + ' (was ' + place(change.rank_from) + ')';
    if (change.kind === 'same') return 'stays ' + place(change.rank_to);
    return place(change.rank_from) + ' → ' + place(change.rank_to);
  }
  D.intervals.forEach(function (interval) {
    var block = el('div', { 'class': 'interval' });
    var title = el('h3', {}, day(interval.from) + (withTime ? ', ' + clock(interval.from) : '') + ' → ' + day(interval.to) + (withTime ? ', ' + clock(interval.to) : ''));
    block.append(title);
    if (!interval.changes.length) title.append(el('span', { 'class': 'none' }, 'no changes'));
    var shifted = interval.changes.filter(function (change) { return !change.delta; });
    interval.changes.filter(function (change) { return change.delta; }).forEach(function (change) {
      var row = el('div', { 'class': 'ev' });
      var who = el('span');
      who.append(el('a', { href: url(change.holder), target: '_blank', rel: 'noopener', title: change.holder }, name(change.holder)));
      row.append(
        el('span', { 'class': 'mark' }, MARKS[change.kind]),
        el('span', { 'class': 'move' }, moveText(change)),
        who,
        el('span', { 'class': 'delta' }, change.delta ? signed(change.delta, full) : '0'),
        el('span', { 'class': 'cause' }, change.cause || '')
      );
      block.append(row);
    });
    if (shifted.length) {
      var line = el('div', { 'class': 'shift' }, 'Shifted by others, balance unchanged: ');
      shifted.forEach(function (change, index) {
        if (index) line.append(', ');
        line.append(el('a', { href: url(change.holder), target: '_blank', rel: 'noopener', title: change.holder }, name(change.holder)));
        line.append(' ' + place(change.rank_from) + ' \u2192 ' + place(change.rank_to));
      });
      block.append(line);
    }
    events.append(block);
  });

  // ---- data table ----
  var table = document.getElementById('table');
  var headRow = el('tr');
  headRow.append(el('th', {}, 'Holder'));
  snaps.forEach(function (snapshot) { headRow.append(el('th', {}, day(snapshot.time) + (withTime ? ' ' + clock(snapshot.time) : ''))); });
  table.append(headRow);
  var finalOrder = snaps[n - 1].top.map(function (entry) { return entry.holder; });
  finalOrder.concat(holders.filter(function (h) { return finalOrder.indexOf(h) < 0; })).forEach(function (h) {
    var row = el('tr'), first = el('td');
    first.append(el('a', { href: url(h), target: '_blank', rel: 'noopener', title: h }, name(h)));
    row.append(first);
    D.tracks[h].forEach(function (point) {
      var cell = el('td');
      if (point.rank === null) cell.textContent = '—';
      else {
        cell.append(el('span', { 'class': 'rk' }, inTop(point) ? '#' + point.rank : '(#' + point.rank + ')'));
        cell.append(full.format(point.balance));
      }
      row.append(cell);
    });
    table.append(row);
  });
})();
</script>
</body>
</html>
"""


def render_chart(data: dict) -> str:
    """Return a standalone HTML document visualising the holders history."""
    title = f"{data['token']['symbol']} · top {data['top']} holders"
    # "</" and "<!--" must not appear inside the inline JSON, or the browser could end the script early.
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")
    return _TEMPLATE.replace("__TITLE__", html.escape(title)).replace("__DATA__", payload)
