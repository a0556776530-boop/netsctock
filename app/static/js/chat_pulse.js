/* NetStock chat, on every page except the chat itself: the unread count in the side menu and in
   the tab title, and a desktop notification + soft sound for a new message. Asks this server only. */
(function () {
  'use strict';
  var me = document.currentScript;
  var URL_ = me.dataset.url, CHAT = me.dataset.chat, AV = me.dataset.avatar, ICON = me.dataset.icon;
  var HE = me.dataset.lang === 'he';
  var badge = document.getElementById('navChatBadge');
  var baseTitle = document.title.replace(/^\(\d+\+?\)\s*/, '');
  var rev = 0, timer = null, fails = 0, stopped = false;

  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }

  try {
    var saved = JSON.parse(store('chat.pulse') || 'null');
    if (saved && Date.now() - saved.t < 120000) rev = saved.rev;   // pick up where the last page stopped
  } catch (e) {}

  function paint(d) {
    var n = d.unread || 0;
    if (badge) {
      badge.hidden = !n;
      badge.textContent = n > 99 ? '99+' : String(n);
      badge.classList.toggle('is-mention', !!d.mentions);
    }
    document.title = (n ? '(' + (n > 99 ? '99+' : n) + ') ' : '') + baseTitle;
  }

  var audio = null;
  function ding(strong) {
    if (store('chat.sound') === '0') return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      if (audio.state === 'suspended') return;            // the page has not been clicked yet
      var t = audio.currentTime;
      [[880, 0], [1320, 0.09]].concat(strong ? [[1760, 0.18]] : []).forEach(function (p) {
        var o = audio.createOscillator(), g = audio.createGain();
        o.type = 'sine'; o.frequency.value = p[0];
        g.gain.setValueAtTime(0, t + p[1]);
        g.gain.linearRampToValueAtTime(0.12, t + p[1] + 0.015);
        g.gain.exponentialRampToValueAtTime(0.0001, t + p[1] + 0.32);
        o.connect(g); g.connect(audio.destination); o.start(t + p[1]); o.stop(t + p[1] + 0.35);
      });
    } catch (e) {}
  }
  document.addEventListener('pointerdown', function () {
    try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); if (audio.state === 'suspended') audio.resume(); } catch (e) {}
  }, { once: true, capture: true });

  function seen(id) {
    var list = [];
    try { list = JSON.parse(store('chat.notified') || '[]'); } catch (e) {}
    if (list.indexOf(id) >= 0) return true;
    list.push(id); store('chat.notified', JSON.stringify(list.slice(-60)));
    return false;
  }

  function announce(items) {
    var loud = false, any = false;
    items.forEach(function (n) {
      if (seen(n.id)) return;            // another open tab already announced it
      any = true; loud = loud || n.mention;
      if (!('Notification' in window) || Notification.permission !== 'granted' || store('chat.desktop') === '0') return;
      try {
        var title = n.group ? n.title + ' · ' + n.sender : n.sender;
        var body = (n.mention ? (HE ? 'תייג/ה אותך: ' : 'Tagged you: ') : '') + n.text;
        var note = new Notification(title, { body: body, tag: 'chat-' + n.id, icon: n.pv ? AV.replace('X', n.sid) + '?v=' + n.pv : ICON, lang: HE ? 'he' : 'en', dir: HE ? 'rtl' : 'ltr' });
        note.onclick = function () { window.focus(); location.href = CHAT + '?c=' + n.conv + '&m=' + n.id; note.close(); };
      } catch (e) {}
    });
    if (any) ding(loud);
  }

  function tick() {
    clearTimeout(timer);
    fetch(URL_ + '?since=' + rev, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      .then(function (r) {
        if (r.status === 404) { stopped = true; if (badge) badge.hidden = true; }   // chat turned off
        if (!r.ok || r.redirected) throw new Error(r.status); return r.json(); })
      .then(function (d) {
        fails = 0;
        if (rev && d.notify && d.notify.length) announce(d.notify);
        rev = d.rev || rev;
        store('chat.pulse', JSON.stringify({ rev: rev, t: Date.now() }));
        paint(d);
      })
      .catch(function () { fails++; })
      .then(function () { if (stopped) return; timer = setTimeout(tick, document.hidden ? 15000 : Math.min(4000 * (1 + fails), 30000)); });
  }
  document.addEventListener('visibilitychange', function () { if (!document.hidden && !stopped) tick(); });
  tick();
})();
