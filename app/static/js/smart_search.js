/* Smart item search - used wherever items are picked (allocations, estimates, inventory).
 *
 *  - Upper / lower case does not matter.
 *  - Symbols, dashes, spaces, '=' etc. are ignored: "c9300 48p" finds "C9300-48P=".
 *  - Several words can be in any order and in any field: "cisco 48p" finds it.
 *  - Typed with the keyboard in Hebrew by mistake ("ב9300") still finds "C9300".
 *  - One typo in a longer word is forgiven when nothing matches exactly.
 *  - Best matches first (exact part number, then starts-with, then the rest).
 *
 *  SmartSearch.score(query, [field1, field2, ...]) -> 0 (no match) or a positive score.
 *  The first field is treated as the main one (the part number).
 */
(function () {
  'use strict';

  var HE_FINALS = { 'ך': 'כ', 'ם': 'מ', 'ן': 'נ', 'ף': 'פ', 'ץ': 'צ' };
  // Israeli keyboard: Hebrew letter -> English key on the same button
  var HE2EN = { '/': 'q', "'": 'w', 'ק': 'e', 'ר': 'r', 'א': 't', 'ט': 'y', 'ו': 'u', 'ן': 'i', 'ם': 'o', 'פ': 'p',
                'ש': 'a', 'ד': 's', 'ג': 'd', 'כ': 'f', 'ע': 'g', 'י': 'h', 'ח': 'j', 'ל': 'k', 'ך': 'l', 'ף': ';',
                'ז': 'z', 'ס': 'x', 'ב': 'c', 'ה': 'v', 'נ': 'b', 'מ': 'n', 'צ': 'm', 'ת': ',', 'ץ': '.' };
  var EN2HE = {};
  Object.keys(HE2EN).forEach(function (k) { EN2HE[HE2EN[k]] = k; });

  function norm(s) {
    s = String(s == null ? '' : s).toLowerCase();
    try { s = s.normalize('NFKD').replace(/[̀-֑ͯ-ׇ]/g, ''); } catch (e) {}
    s = s.replace(/[ךםןףץ]/g, function (c) { return HE_FINALS[c]; });
    return s.replace(/[^0-9a-zא-ת]+/g, '');      // keep only letters and digits
  }

  function words(q) {
    return String(q || '').split(/[\s,;|+]+/).map(norm).filter(Boolean);
  }

  function swapLayout(q, map) {
    var out = '', changed = false;
    String(q || '').toLowerCase().split('').forEach(function (c) {
      if (map[c] !== undefined) { out += map[c]; changed = true; } else out += c;
    });
    return changed ? out : null;
  }

  // does `hay` contain `w` with at most one wrong / missing / extra character?
  function nearIn(w, hay) {
    var n = w.length;
    if (n < 4) return false;
    for (var i = 0; i + n - 1 <= hay.length; i++) {
      for (var len = n - 1; len <= n + 1; len++) {
        if (i + len > hay.length) break;
        if (dist1(w, hay.substr(i, len))) return true;
      }
    }
    return false;
  }
  function dist1(a, b) {                       // edit distance <= 1
    if (Math.abs(a.length - b.length) > 1) return false;
    var i = 0, j = 0, diff = 0;
    while (i < a.length && j < b.length) {
      if (a[i] === b[j]) { i++; j++; continue; }
      if (++diff > 1) return false;
      if (a.length > b.length) i++; else if (b.length > a.length) j++; else { i++; j++; }
    }
    return diff + (a.length - i) + (b.length - j) <= 1;
  }

  function scoreWords(ws, fields, fuzzy) {
    var normed = fields.map(norm);
    var all = normed.join(' ');
    var main = normed[0] || '';
    var whole = ws.join('');
    var total = 0;
    for (var k = 0; k < ws.length; k++) {
      var w = ws[k];
      if (all.indexOf(w) !== -1) { total += 10; continue; }
      if (fuzzy && nearIn(w, all.replace(/ /g, ''))) { total += 2; continue; }
      // words typed apart but written together in the item ("c9300 48p" vs "c930048p")
      if (all.replace(/ /g, '').indexOf(whole) !== -1) { total += 8; continue; }
      return 0;
    }
    if (main === whole) total += 100;
    else if (main.indexOf(whole) === 0) total += 60;
    else if (main.indexOf(whole) !== -1) total += 30;
    else if (normed.some(function (f) { return f && f.indexOf(whole) === 0; })) total += 15;
    return total;
  }

  function score(q, fields) {
    var ws = words(q);
    if (!ws.length) return 1;
    var best = scoreWords(ws, fields, false);
    var alt1 = swapLayout(q, HE2EN), alt2 = swapLayout(q, EN2HE);
    if (alt1) best = Math.max(best, scoreWords(words(alt1), fields, false) - 1);
    if (alt2) best = Math.max(best, scoreWords(words(alt2), fields, false) - 1);
    return best;
  }

  function fuzzyScore(q, fields) {               // second pass, only when nothing matched
    var ws = words(q);
    if (!ws.length) return 1;
    return scoreWords(ws, fields, true);
  }

  /* Filter + sort a list. getFields(item) -> [main, other, ...]. Returns the matching items, best first. */
  function filter(q, items, getFields) {
    if (!words(q).length) return items.slice();
    var hits = [];
    items.forEach(function (it, i) { var s = score(q, getFields(it)); if (s > 0) hits.push([s, i, it]); });
    if (!hits.length) {
      items.forEach(function (it, i) { var s = fuzzyScore(q, getFields(it)); if (s > 0) hits.push([s, i, it]); });
    }
    hits.sort(function (a, b) { return b[0] - a[0] || a[1] - b[1]; });
    return hits.map(function (h) { return h[2]; });
  }

  window.SmartSearch = { score: score, filter: filter, norm: norm };
})();
