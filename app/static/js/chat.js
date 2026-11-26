/* NetStock chat. Plain JavaScript, no outside libraries; talks only to this server (/chat/api/...). */
(function () {
  'use strict';
  const SC = document.currentScript, D = SC.dataset;
  const BASE = D.base, API = BASE + 'api/', HE = D.lang !== 'en', ICON = D.icon;
  const app = document.getElementById('chatApp');
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));

  /* ── words ─────────────────────────────────────────────────────────── */
  const W = {
    he: {
      search: 'חיפוש שיחה, אדם או הודעה', all: 'הכל', unread: 'לא נקראו', groups: 'קבוצות', tags: 'תיוגים',
      new_chat: 'שיחה חדשה', new_group: 'קבוצה חדשה', more: 'עוד', info: 'פרטים', search_in: 'חיפוש בשיחה', emoji: 'אימוג\'י',
      attach: 'צירוף', type_msg: 'כתיבת הודעה', type_cap: 'הוספת כיתוב...', send: 'שליחה',
      empty_h: 'הצ\'אט של NetStock', empty_p: 'שיחות עם הצוות, קבוצות לפרויקטים, קבצים ותיוגים. בחר/י שיחה מהרשימה או התחל/י שיחה חדשה.',
      safe_line: 'ההודעות והקבצים נשמרים בשרת NetStock בלבד ולא יוצאים מהרשת',
      start_note: 'ההודעות והקבצים בשיחה הזו נשמרים בשרת NetStock בלבד ולא יוצאים מהרשת.',
      drop_here: 'שחרר/י כאן כדי לצרף', today: 'היום', yesterday: 'אתמול', you: 'את/ה', you_c: 'את/ה:',
      online: 'מחובר/ת', typing: 'מקליד/ה…', typing_n: '{n} מקלידים…', seen_at: 'נראה/תה לאחרונה {t}', seen_today: 'היום ב-{t}', seen_yday: 'אתמול ב-{t}',
      unread_n: '{n} הודעות שלא נקראו', unread_1: 'הודעה אחת שלא נקראה', loading_more: 'טוען הודעות קודמות…',
      photo: 'תמונה', photos: '{n} תמונות', file: 'קובץ', files: '{n} קבצים', deleted: 'ההודעה נמחקה', deleted_me: 'מחקת את ההודעה',
      edited: 'נערכה', forwarded: 'הועברה', reply: 'תגובה', reply_to: 'תגובה ל-{n}', editing: 'עריכת הודעה', copy: 'העתקה',
      forward: 'העברה', star: 'סימון בכוכב', unstar: 'הסרת כוכב', pin: 'הצמדה', unpin: 'ביטול הצמדה', edit: 'עריכה', msg_info: 'פרטי הודעה',
      delete: 'מחיקה', del_q: 'למחוק את ההודעה?', del_t: 'ההודעה תימחק אצל כל המשתתפים בשיחה. אי אפשר לבטל.', del_ok: 'מחיקה לכולם',
      cancel: 'ביטול', ok: 'אישור', save: 'שמירה', close: 'סגירה', next: 'המשך', create: 'יצירת קבוצה', back: 'חזרה',
      private_reply: 'הודעה פרטית ל-{n}', copied: 'ההודעה הועתקה', fwd_done: 'ההודעה הועברה', fwd_h: 'העברה אל…', fwd_send: 'העברה',
      pinned: 'הודעה מוצמדת', star_h: 'הודעות מסומנות בכוכב', star_none: 'אין עדיין הודעות מסומנות. בתפריט של הודעה בוחרים "סימון בכוכב".',
      mute: 'השתקת התראות', unmute: 'ביטול השתקה', pin_chat: 'הצמדת השיחה למעלה', unpin_chat: 'ביטול הצמדת השיחה', mark_unread: 'סימון כלא נקראה', mark_read: 'סימון כנקראה',
      mark_all: 'סימון הכל כנקרא', leave: 'יציאה מהקבוצה', leave_q: 'לצאת מהקבוצה?', leave_t: 'לא תקבל/י יותר הודעות מהקבוצה. מנהל/ת יוכל/תוכל להחזיר אותך.',
      hide_chat: 'הסרת השיחה מהרשימה', left_group: 'את/ה כבר לא משתתף/ת בקבוצה הזו.', close_chat: 'סגירת השיחה',
      sound: 'צליל להודעה חדשה', desktop: 'התראות בשולחן העבודה', notif_h: 'רוצה לדעת מתי מגיעה הודעה?', notif_p: 'התראה קופצת בפינת המסך, גם כשעובדים בחלון אחר.',
      notif_on: 'הפעלה', notif_denied: 'ההתראות חסומות בדפדפן. אפשר לאשר אותן בהגדרות האתר (סמל המנעול ליד הכתובת).',
      tagged_you: 'תייג/ה אותך', media: 'מדיה, קבצים וקישורים', media_t: 'מדיה', docs_t: 'קבצים', links_t: 'קישורים', none_yet: 'אין עדיין',
      members: '{n} משתתפים', add_members: 'הוספת משתתפים', admin: 'מנהל/ת קבוצה', make_admin: 'מינוי למנהל/ת', unmake_admin: 'הסרת ניהול',
      remove: 'הסרה מהקבוצה', send_msg: 'שליחת הודעה', group_name: 'שם הקבוצה', group_desc: 'תיאור (לא חובה)', add_desc: 'הוספת תיאור לקבוצה',
      group_photo: 'תמונת הקבוצה', choose_members: 'בחירת משתתפים', search_people: 'חיפוש לפי שם', people: 'אנשים', chats: 'שיחות', messages: 'הודעות',
      no_results: 'לא נמצא דבר', created_by: 'נוצרה על ידי {n}, {d}', created_me: 'יצרת את הקבוצה, {d}', common_groups: 'קבוצות משותפות', role: 'תפקיד',
      r_super_admin: 'מנהל/ת על', r_admin: 'מנהל/ת', r_viewer: 'צפייה', r_technician: 'צפייה', r_warehouse: 'מחסן',
      read_by: 'נקראה על ידי', delivered_to: 'נמסרה ל', pending_to: 'עוד לא נמסרה ל', read_all: 'נקראה', sent: 'נשלחה',
      att_file: 'קובץ מהמחשב', att_img: 'תמונות', att_ref: 'קישור לפריט, הקצאה או הזמנה', ref_h: 'קישור לרשומה ב-NetStock', ref_ph: 'מק"ט, שם פריט, פרויקט או מספר הקצאה',
      ref_assets: 'פריט במלאי', ref_estimates: 'הקצאה', ref_estimate: 'אומדן', ref_purchases: 'רכש', ref_deliverables: 'תוצר', ref_pools: 'פול',
      ref_denied: 'אין לך הרשאה לפתוח את הרשומה', ref_missing: 'הרשומה כבר לא קיימת', open: 'פתיחה', download: 'הורדה', goto_msg: 'מעבר להודעה',
      e_too_long: 'ההודעה ארוכה מדי', e_empty: 'אין מה לשלוח', e_file_missing: 'הקובץ לא נמצא, נסה/י לצרף שוב', e_too_late: 'עבר הזמן שבו אפשר לשנות את ההודעה',
      e_size: 'הקובץ גדול מ-{mb}MB', e_type: 'סוג קובץ שלא מותר בצ\'אט', e_name: 'צריך לתת שם לקבוצה', e_members: 'צריך לבחור לפחות משתתף/ת אחד/ת',
      e_photo: 'התמונה לא מתאימה', e_too_many: 'יותר מדי משתתפים', e_net: 'אין חיבור לשרת. ההודעה תישלח שוב בלחיצה על "שליחה חוזרת".', e_gen: 'משהו השתבש, נסה/י שוב',
      offline: 'אין חיבור לשרת. מנסה להתחבר שוב…', failed: 'לא נשלחה', retry: 'שליחה חוזרת', discard: 'מחיקה',
      types_ok: 'מותר: תמונות, PDF, Word, Excel, PowerPoint, טקסט ו-CSV, עד {mb}MB לקובץ',
      sys_created: '{by} יצר/ה את הקבוצה', sys_created_me: 'יצרת את הקבוצה', sys_added: '{by} הוסיף/ה את {u}', sys_added_me: 'הוספת את {u}',
      sys_removed: '{by} הסיר/ה את {u}', sys_removed_me: 'הסרת את {u}', sys_left: '{by} יצא/ה מהקבוצה', sys_left_me: 'יצאת מהקבוצה',
      sys_renamed: '{by} שינה/תה את שם הקבוצה ל"{n}"', sys_renamed_me: 'שינית את שם הקבוצה ל"{n}"', sys_photo: '{by} החליף/ה את תמונת הקבוצה',
      sys_photo_me: 'החלפת את תמונת הקבוצה', sys_desc: '{by} שינה/תה את תיאור הקבוצה', sys_desc_me: 'שינית את תיאור הקבוצה',
      sys_admin: '{by} מינה/תה את {u} לניהול הקבוצה', sys_admin_me: 'מינית את {u} לניהול הקבוצה', someone: 'מישהו', you_obj: 'אותך',
      e_cat_smile: 'פרצופים', e_cat_hand: 'ידיים', e_cat_heart: 'לבבות וחגיגות', e_cat_work: 'עבודה וציוד', e_cat_food: 'אוכל ושתייה', e_cat_nat: 'טבע', e_cat_sym: 'סימנים', e_recent: 'בשימוש לאחרונה',
      draft: 'טיוטה:', read_more: 'קרא/י עוד', my_photo: 'התמונה שלי', photo_saved: 'התמונה עודכנה', photo_removed: 'התמונה הוסרה', remove_photo: 'הסרת התמונה שלי',
      e_quota: 'הגעת למגבלת הקבצים היומית (300MB). אפשר לשלוח שוב מחר.',
      fmt_tip: '*מודגש*  _נטוי_  ~קו חוצה~  `קוד`', shift_enter: 'Shift+Enter לשורה חדשה', settings_link: 'הגדרות הצ\'אט',
      week: ['יום ראשון', 'יום שני', 'יום שלישי', 'יום רביעי', 'יום חמישי', 'יום שישי', 'שבת'],
    },
    en: {
      search: 'Search chats, people or messages', all: 'All', unread: 'Unread', groups: 'Groups', tags: 'Tags',
      new_chat: 'New chat', new_group: 'New group', more: 'More', info: 'Details', search_in: 'Search in chat', emoji: 'Emoji',
      attach: 'Attach', type_msg: 'Type a message', type_cap: 'Add a caption...', send: 'Send',
      empty_h: 'NetStock chat', empty_p: 'Talk with the team, keep a group per project, share files and tag people. Pick a chat or start a new one.',
      safe_line: 'Messages and files stay on the NetStock server and never leave the network',
      start_note: 'Messages and files in this chat stay on the NetStock server and never leave the network.',
      drop_here: 'Drop here to attach', today: 'Today', yesterday: 'Yesterday', you: 'You', you_c: 'You:',
      online: 'online', typing: 'typing…', typing_n: '{n} people typing…', seen_at: 'last seen {t}', seen_today: 'today at {t}', seen_yday: 'yesterday at {t}',
      unread_n: '{n} unread messages', unread_1: '1 unread message', loading_more: 'Loading earlier messages…',
      photo: 'Photo', photos: '{n} photos', file: 'File', files: '{n} files', deleted: 'This message was deleted', deleted_me: 'You deleted this message',
      edited: 'edited', forwarded: 'Forwarded', reply: 'Reply', reply_to: 'Replying to {n}', editing: 'Editing message', copy: 'Copy',
      forward: 'Forward', star: 'Star', unstar: 'Unstar', pin: 'Pin', unpin: 'Unpin', edit: 'Edit', msg_info: 'Message info',
      delete: 'Delete', del_q: 'Delete this message?', del_t: 'It will be deleted for everyone in the chat. This cannot be undone.', del_ok: 'Delete for everyone',
      cancel: 'Cancel', ok: 'OK', save: 'Save', close: 'Close', next: 'Next', create: 'Create group', back: 'Back',
      private_reply: 'Message {n} privately', copied: 'Message copied', fwd_done: 'Message forwarded', fwd_h: 'Forward to…', fwd_send: 'Forward',
      pinned: 'Pinned message', star_h: 'Starred messages', star_none: 'No starred messages yet. Choose "Star" in a message\'s menu.',
      mute: 'Mute notifications', unmute: 'Unmute', pin_chat: 'Pin chat to top', unpin_chat: 'Unpin chat', mark_unread: 'Mark as unread', mark_read: 'Mark as read',
      mark_all: 'Mark all as read', leave: 'Leave group', leave_q: 'Leave the group?', leave_t: 'You will stop getting its messages. An admin can add you back.',
      hide_chat: 'Remove from list', left_group: 'You are no longer a member of this group.', close_chat: 'Close chat',
      sound: 'Sound for new messages', desktop: 'Desktop notifications', notif_h: 'Want to know when a message arrives?', notif_p: 'A notification pops up in the corner, even while you work in another window.',
      notif_on: 'Turn on', notif_denied: 'Notifications are blocked by the browser. Allow them in the site settings (the lock next to the address).',
      tagged_you: 'tagged you', media: 'Media, files and links', media_t: 'Media', docs_t: 'Files', links_t: 'Links', none_yet: 'Nothing yet',
      members: '{n} members', add_members: 'Add members', admin: 'Group admin', make_admin: 'Make admin', unmake_admin: 'Remove admin',
      remove: 'Remove from group', send_msg: 'Send message', group_name: 'Group name', group_desc: 'Description (optional)', add_desc: 'Add a group description',
      group_photo: 'Group photo', choose_members: 'Choose members', search_people: 'Search by name', people: 'People', chats: 'Chats', messages: 'Messages',
      no_results: 'Nothing found', created_by: 'Created by {n}, {d}', created_me: 'You created this group, {d}', common_groups: 'Groups in common', role: 'Role',
      r_super_admin: 'Super admin', r_admin: 'Admin', r_viewer: 'Viewer', r_technician: 'Viewer', r_warehouse: 'Warehouse',
      read_by: 'Read by', delivered_to: 'Delivered to', pending_to: 'Not delivered yet to', read_all: 'Read', sent: 'Sent',
      att_file: 'File from computer', att_img: 'Photos', att_ref: 'Link to an item, allocation or order', ref_h: 'Link to a NetStock record', ref_ph: 'Part number, item, project or allocation number',
      ref_assets: 'Stock item', ref_estimates: 'Allocation', ref_estimate: 'Estimate', ref_purchases: 'Purchase', ref_deliverables: 'Deliverable', ref_pools: 'Pool',
      ref_denied: 'You do not have access to this record', ref_missing: 'This record no longer exists', open: 'Open', download: 'Download', goto_msg: 'Go to message',
      e_too_long: 'The message is too long', e_empty: 'Nothing to send', e_file_missing: 'The file is missing, attach it again', e_too_late: 'This message can no longer be changed',
      e_size: 'The file is larger than {mb}MB', e_type: 'This file type is not allowed in the chat', e_name: 'Give the group a name', e_members: 'Choose at least one member',
      e_photo: 'This picture cannot be used', e_too_many: 'Too many members', e_net: 'No connection to the server. Press "Retry" to send it again.', e_gen: 'Something went wrong, try again',
      offline: 'No connection to the server. Reconnecting…', failed: 'Not sent', retry: 'Retry', discard: 'Delete',
      types_ok: 'Allowed: pictures, PDF, Word, Excel, PowerPoint, text and CSV, up to {mb}MB each',
      sys_created: '{by} created the group', sys_created_me: 'You created the group', sys_added: '{by} added {u}', sys_added_me: 'You added {u}',
      sys_removed: '{by} removed {u}', sys_removed_me: 'You removed {u}', sys_left: '{by} left', sys_left_me: 'You left',
      sys_renamed: '{by} renamed the group to "{n}"', sys_renamed_me: 'You renamed the group to "{n}"', sys_photo: '{by} changed the group photo',
      sys_photo_me: 'You changed the group photo', sys_desc: '{by} changed the group description', sys_desc_me: 'You changed the group description',
      sys_admin: '{by} made {u} an admin', sys_admin_me: 'You made {u} an admin', someone: 'Someone', you_obj: 'you',
      e_cat_smile: 'Smileys', e_cat_hand: 'Hands', e_cat_heart: 'Hearts and celebration', e_cat_work: 'Work and equipment', e_cat_food: 'Food and drink', e_cat_nat: 'Nature', e_cat_sym: 'Symbols', e_recent: 'Recently used',
      draft: 'Draft:', read_more: 'Read more', my_photo: 'My photo', photo_saved: 'Photo updated', photo_removed: 'Photo removed', remove_photo: 'Remove my photo',
      e_quota: 'You reached the daily file limit (300MB). Try again tomorrow.',
      fmt_tip: '*bold*  _italic_  ~strike~  `code`', shift_enter: 'Shift+Enter for a new line', settings_link: 'Chat settings',
      week: ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
    },
  }[HE ? 'he' : 'en'];
  const t = (k, o) => { let s = W[k] != null ? W[k] : k; if (o) for (const x in o) s = s.split('{' + x + '}').join(o[x]); return s; };
  $$('[data-l]', app).forEach(el => { el.textContent = t(el.dataset.l); });
  $$('[data-tip]', app).forEach(el => { el.title = t(el.dataset.tip); el.setAttribute('aria-label', t(el.dataset.tip)); });
  $('#chSearch').placeholder = t('search');
  $('#chInput').placeholder = t('type_msg');
  $('#chSend').title = t('send');
  if (!HE) $('.ch-back i').className = 'bi bi-arrow-left';

  /* ── small helpers ─────────────────────────────────────────────────── */
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { return null; } };
  const TZ = 'Asia/Jerusalem';
  const fTime = new Intl.DateTimeFormat(HE ? 'he-IL' : 'en-GB', { hour: '2-digit', minute: '2-digit', timeZone: TZ });
  const fDay = new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: TZ });
  const fDate = new Intl.DateTimeFormat(HE ? 'he-IL' : 'en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: TZ });
  const fShort = new Intl.DateTimeFormat(HE ? 'he-IL' : 'en-GB', { day: '2-digit', month: '2-digit', year: '2-digit', timeZone: TZ });
  const fWd = new Intl.DateTimeFormat('en-US', { weekday: 'short', timeZone: TZ });
  const WD = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };
  const dayKey = d => fDay.format(d);
  const daysAgo = d => { const a = new Date(dayKey(new Date()) + 'T00:00:00Z'), b = new Date(dayKey(d) + 'T00:00:00Z'); return Math.round((a - b) / 864e5); };
  const hm = iso => iso ? fTime.format(new Date(iso)) : '';
  function dayLabel(iso) {
    const d = new Date(iso), n = daysAgo(d);
    if (n === 0) return t('today'); if (n === 1) return t('yesterday');
    if (n < 7) return W.week[WD[fWd.format(d)]];
    return fDate.format(d);
  }
  function listTime(iso) {
    if (!iso) return '';
    const d = new Date(iso), n = daysAgo(d);
    if (n === 0) return fTime.format(d); if (n === 1) return t('yesterday');
    if (n < 7) return W.week[WD[fWd.format(d)]];
    return fShort.format(d);
  }
  function seenText(iso) {
    if (!iso) return '';
    const d = new Date(iso), n = daysAgo(d), tm = fTime.format(d);
    return t('seen_at', { t: n === 0 ? t('seen_today', { t: tm }) : n === 1 ? t('seen_yday', { t: tm }) : fShort.format(d) + ' ' + tm });
  }
  // a file name is isolated so the size and type next to it keep their order
  const fname = n => `<bdi>${esc(n)}</bdi>`;
  const size = b => b < 1024 ? b + ' B' : b < 1048576 ? Math.round(b / 1024) + ' KB' : (b / 1048576).toFixed(b < 10485760 ? 1 : 0) + ' MB';
  const PAL = ['#0B6E88', '#4A5B8C', '#2B7A55', '#8A5A14', '#A9552A', '#16536A', '#8C2F5E', '#55687A'];
  const colorOf = name => { let s = 0; for (const ch of String(name || '')) s += ch.codePointAt(0); return PAL[s % PAL.length]; };
  const initials = name => { const p = String(name || '?').trim().split(/\s+/); return ((p[0] || '?')[0] + (p[1] ? p[1][0] : '')).toUpperCase(); };
  const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
  const KIND_LABEL = { pdf: 'PDF', word: 'DOC', excel: 'XLS', ppt: 'PPT', text: 'TXT', image: 'IMG' };
  const extKind = n => { const e = (n.split('.').pop() || '').toLowerCase(); return ({ pdf: 'pdf', docx: 'word', xlsx: 'excel', pptx: 'ppt', txt: 'text', csv: 'text', png: 'image', jpg: 'image', jpeg: 'image', gif: 'image', webp: 'image' })[e] || 'file'; };
  const isOn = u => !!(S.presence[u] && S.presence[u].on);
  const nameOf = u => u === S.me ? t('you') : (S.users[u] ? S.users[u].name : t('someone'));
  const realName = u => S.users[u] ? S.users[u].name : t('someone');

  /* ── state ─────────────────────────────────────────────────────────── */
  const S = {
    me: null, rev: 0, users: {}, presence: {}, convs: {}, members: {}, mine: {}, msgs: {}, pending: {}, typing: {}, refs: {},
    active: null, filter: 'all', limits: {}, reply: null, editing: null, tray: [], compMen: [], compRefs: [], unrFrom: null,
    seen: new Set(), booted: false, expanded: new Set(),
  };

  /* ── talking to the server ─────────────────────────────────────────── */
  let csrf = ($('meta[name=csrf-token]') || {}).content || '';
  async function refreshCsrf() { try { const r = await fetch(API + 'csrf', { credentials: 'same-origin' }); csrf = (await r.json()).token; } catch (e) {} }
  function signedOut() { location.href = D.login + '?next=' + encodeURIComponent(location.pathname + location.search); }
  // auto: asked by the page on its own (not by a click), so it must not extend the idle sign-out
  async function api(path, body, retry, auto) {
    const o = { credentials: 'same-origin', headers: { Accept: 'application/json' } };
    if (auto) o.headers['X-Chat-Auto'] = '1';
    if (body !== undefined) {
      o.method = 'POST'; o.headers['X-CSRFToken'] = csrf;
      if (body instanceof FormData) o.body = body; else { o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(body); }
    }
    let r;
    try { r = await fetch(API + path, o); } catch (e) { const er = new Error('net'); er.code = 'net'; throw er; }
    if (r.redirected || r.status === 401) { signedOut(); throw new Error('auth'); }
    if (r.status === 400 && body !== undefined && !retry) {
      const txt = await r.clone().text();
      if (/csrf/i.test(txt)) { await refreshCsrf(); return api(path, body, true, auto); }
    }
    let d = null; try { d = await r.json(); } catch (e) {}
    if (!r.ok || !d || d.ok === false) { const er = new Error((d && d.error) || 'http_' + r.status); er.code = (d && d.error) || 'gen'; er.status = r.status; if (r.status === 404 && /^(sync|bootstrap)/.test(path)) chatOff(); throw er; }
    return d;
  }
  function uploadFile(item, onprog) {
    return new Promise((res, rej) => {
      const fd = new FormData();
      fd.append('file', item.file, item.name);
      if (item.thumb) fd.append('thumb', item.thumb, 'thumb.jpg');
      if (item.w) { fd.append('w', item.w); fd.append('h', item.h); }
      const x = new XMLHttpRequest();
      x.open('POST', API + 'upload');
      x.setRequestHeader('X-CSRFToken', csrf); x.setRequestHeader('Accept', 'application/json');
      x.upload.onprogress = e => { if (e.lengthComputable) onprog(e.loaded / e.total); };
      x.onload = () => { let d = null; try { d = JSON.parse(x.responseText); } catch (e) {} if (x.status === 200 && d && d.ok) res(d.file); else { const er = new Error('up'); er.code = (d && d.error) || (x.status === 400 && /csrf/i.test(x.responseText) ? 'csrf' : 'gen'); rej(er); } };
      x.onerror = () => { const er = new Error('net'); er.code = 'net'; rej(er); };
      x.send(fd);
    });
  }
  const errText = e => t('e_' + (e && e.code), { mb: S.limits.max_mb }) !== 'e_' + (e && e.code) ? t('e_' + e.code, { mb: S.limits.max_mb }) : t('e_gen');

  /* ── taking in what the server sends ───────────────────────────────── */
  function takeConvs(list) {
    (list || []).forEach(c => { const o = S.convs[c.id]; if (!o || c.rev >= o.rev) S.convs[c.id] = c; });
  }
  function takeMembers(list) {
    (list || []).forEach(m => {
      const box = S.members[m.conv] || (S.members[m.conv] = {});
      const o = box[m.uid];
      if (o && o.rev > m.rev) return;
      box[m.uid] = Object.assign({}, o || {}, m);
      if (m.uid === S.me) S.mine[m.conv] = box[m.uid];
    });
  }
  function storeOf(cid) { return S.msgs[cid] || (S.msgs[cid] = { byId: new Map(), list: [], loaded: false, moreBefore: false, moreAfter: false, loading: false }); }
  function sortList(st) { st.list.sort((a, b) => a.seq - b.seq); }
  function takeMessages(list, fresh) {
    const news = [];
    (list || []).forEach(m => {
      const st = storeOf(m.conv);
      const old = st.byId.get(m.id);
      if (old && old.rev > m.rev) return;
      if (m.cid && S.pending[m.conv]) S.pending[m.conv] = S.pending[m.conv].filter(p => p.cid !== m.cid);
      if (old) { Object.assign(old, m); }
      else if (st.loaded && !(st.moreBefore && st.list.length && m.seq < st.list[0].seq)
               && (!st.moreAfter || (st.list.length && m.seq <= st.list[st.list.length - 1].seq))) { st.byId.set(m.id, m); st.list.push(m); sortList(st); }
      if (fresh && !old && !S.seen.has(m.id)) news.push(m);
      S.seen.add(m.id);
    });
    return news;
  }

  async function bootstrap() {
    const d = await api('bootstrap');
    S.me = d.me; S.rev = d.rev; S.users = d.users; S.presence = d.presence; S.limits = d.limits;
    S.convs = {}; S.members = {}; S.mine = {};
    takeConvs(d.convs); takeMembers(d.members);
    S.booted = true;
  }

  /* ── unread & badges ───────────────────────────────────────────────── */
  const unreadOf = cid => { const c = S.convs[cid], mb = S.mine[cid]; if (!c || !mb || !mb.active) return 0; return Math.max(0, (c.last_seq || 0) - (mb.rd || 0)) || (mb.um && cid !== S.active ? 1 : 0); };
  function totals() {
    let n = 0, men = 0;
    for (const cid in S.convs) {
      const mb = S.mine[cid]; if (!mb || !mb.active) continue;
      const u = unreadOf(cid); men += mb.men || 0;
      if (u && (!mb.muted || mb.men) && !mb.arch) n += u;
    }
    return { n, men };
  }
  const baseTitle = document.title.replace(/^\(\d+\+?\)\s*/, '');
  function paintBadges() {
    const { n, men } = totals();
    document.title = (n ? '(' + (n > 99 ? '99+' : n) + ') ' : '') + baseTitle;
    const b = document.getElementById('navChatBadge');
    if (b) { b.hidden = !n; b.textContent = n > 99 ? '99+' : n; b.classList.toggle('is-mention', !!men); }
  }

  /* ── avatars ───────────────────────────────────────────────────────── */
  function avUser(u, cls, dot) {
    const usr = S.users[u] || { name: '?' };
    const img = usr.pv ? `<img src="${BASE}avatar/${u}?v=${usr.pv}" alt="" loading="lazy">` : '';
    return `<span class="av ${cls || ''}" style="--c:${colorOf(usr.name)}">${img ? '' : esc(initials(usr.name))}${img}${dot && isOn(u) ? '<i class="on"></i>' : ''}</span>`;
  }
  function avConv(c, cls, dot) {
    if (!c) return '<span class="av"></span>';
    if (c.kind === 'direct') return avUser(otherOf(c), cls, dot);
    return `<span class="av grp ${cls || ''}" style="--c:${colorOf(c.name)}">${c.pv ? `<img src="${BASE}group-photo/${c.id}?v=${c.pv}" alt="" loading="lazy">` : '<i class="bi bi-people-fill"></i>'}</span>`;
  }
  const otherOf = c => (c.members || []).find(u => u !== S.me) || (c.members || [])[0];
  const convName = c => !c ? '' : c.kind === 'group' ? c.name : realName(otherOf(c));

  /* ── message text: formatting, tags, NetStock links ────────────────── */
  const RX_TOK = /(<@[0-9a-f]{24}>)|(<#\/(?:assets|estimates|purchases|deliverables|pools)\/[0-9a-f]{24}\|[^<>|\n]{1,80}>)|(```[\s\S]+?```)|(https?:\/\/[^\s<>"']+[^\s<>"'.,;:!?)\]])/g;
  const REF_PATH = /^\/(assets|estimates|purchases|deliverables|pools)\/([0-9a-f]{24})\/?$/;
  function inline(s) {
    s = esc(s);
    s = s.replace(/(^|[\s(])`([^`\n]+)`/g, '$1<code>$2</code>');
    s = s.replace(/(^|[\s(>])\*(?=\S)([^*\n]*?\S)\*(?=$|[\s.,!?:;)<])/g, '$1<b>$2</b>');
    s = s.replace(/(^|[\s(>])_(?=\S)([^_\n]*?\S)_(?=$|[\s.,!?:;)<])/g, '$1<i>$2</i>');
    s = s.replace(/(^|[\s(>])~(?=\S)([^~\n]*?\S)~(?=$|[\s.,!?:;)<])/g, '$1<s>$2</s>');
    return s.replace(/\n/g, '<br>');
  }
  function fmt(text, cards) {
    let out = '', last = 0, m;
    RX_TOK.lastIndex = 0;
    while ((m = RX_TOK.exec(text))) {
      out += inline(text.slice(last, m.index)); last = RX_TOK.lastIndex;
      if (m[1]) { const u = m[1].slice(2, -1); out += `<span class="men${u === S.me ? ' me' : ''}" data-uid="${u}">@${esc(realName(u))}</span>`; }
      else if (m[2]) { const body = m[2].slice(2, -1), i = body.indexOf('|'), path = body.slice(0, i); out += `<a class="ref" href="${esc(path)}" target="_blank" rel="noopener">#${esc(body.slice(i + 1))}</a>`; cards && cards.push(path); }
      else if (m[3]) out += `<pre>${esc(m[3].slice(3, -3).replace(/^\n/, ''))}</pre>`;
      else if (m[4]) {
        const url = m[4]; let own = null;
        try { const p = new URL(url); if (p.host === location.host && REF_PATH.test(p.pathname)) own = p.pathname; } catch (e) {}
        out += `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url.length > 70 ? url.slice(0, 67) + '…' : url)}</a>`;
        if (own && cards) cards.push(own);
      }
    }
    return out + inline(text.slice(last));
  }
  function cutText(text, at) {
    // never cut through a tag or a NetStock link
    let cut = at, m; RX_TOK.lastIndex = 0;
    while ((m = RX_TOK.exec(text))) { if (m.index < cut && RX_TOK.lastIndex > cut) { cut = m.index; break; } if (m.index >= cut) break; }
    const sp = text.lastIndexOf(' ', cut); return text.slice(0, sp > cut - 80 ? sp : cut);
  }
  const plain = text => String(text || '').replace(/<@([0-9a-f]{24})>/g, (_, u) => '@' + realName(u)).replace(/<#[^|>]+\|([^>]+)>/g, '#$1');
  const RX_EMO = /^(?:\p{Extended_Pictographic}|\p{Emoji_Modifier}|\p{Regional_Indicator}|\u200d|\ufe0f|\u20e3|[#*0-9](?=\ufe0f?\u20e3)|\s)+$/u;
  function jumbo(text) {
    if (!text || text.length > 24 || !RX_EMO.test(text)) return false;
    try { return [...new Intl.Segmenter().segment(text.replace(/\s/g, ''))].length <= 3; } catch (e) { return text.length <= 8; }
  }
  const REF_ICON = { assets: 'bi-cpu', estimates: 'bi-clipboard2-data', purchases: 'bi-bag', deliverables: 'bi-person-workspace', pools: 'bi-wallet2' };
  let refQueue = new Set(), refTimer = null;
  function wantRef(path) {
    if (S.refs[path] !== undefined || refQueue.has(path)) return;
    refQueue.add(path); clearTimeout(refTimer);
    refTimer = setTimeout(async () => {
      const paths = [...refQueue]; refQueue = new Set();
      paths.forEach(p => { S.refs[p] = null; });
      try { const d = await api('ref?' + paths.map(p => 'path=' + encodeURIComponent(p)).join('&'), undefined, false, true); Object.assign(S.refs, d.cards); paths.forEach(p => { if (!S.refs[p]) S.refs[p] = { missing: true }; }); } catch (e) { paths.forEach(p => { delete S.refs[p]; }); }
      draw();
    }, 60);
  }
  function refCard(path) {
    const c = S.refs[path];
    if (c === undefined) wantRef(path);
    const kind = (REF_PATH.exec(path) || [])[1];
    if (!c) return `<a class="refc" href="${esc(path)}" target="_blank" rel="noopener"><span class="ri"><i class="bi ${REF_ICON[kind]}"></i></span><span class="rt"><small>${esc(t('ref_' + kind))}</small><b>…</b></span></a>`;
    if (c.denied || c.missing) return `<span class="refc denied"><span class="ri"><i class="bi bi-lock"></i></span><span class="rt"><small>${esc(t('ref_' + kind))}</small><span>${esc(t(c.denied ? 'ref_denied' : 'ref_missing'))}</span></span></span>`;
    const lab = kind === 'estimates' && c.rt === 'estimate' ? t('ref_estimate') : t('ref_' + kind);
    return `<a class="refc" href="${esc(c.url)}" target="_blank" rel="noopener"><span class="ri${kind === 'estimates' ? ' cop' : ''}"><i class="bi ${REF_ICON[kind]}"></i></span><span class="rt"><small>${esc(lab)}</small><b dir="auto">${esc(c.title)}</b>${c.sub || c.qty != null ? `<span dir="auto">${esc(c.sub || '')}${c.qty != null ? ' · ' + (HE ? 'במלאי: ' : 'In stock: ') + c.qty : ''}</span>` : ''}</span><i class="bi bi-box-arrow-up-${HE ? 'left' : 'right'}"></i></a>`;
  }

  /* ── ticks ─────────────────────────────────────────────────────────── */
  const TK1 = '<svg class="tk" viewBox="0 0 17 11" aria-hidden="true"><path d="M3.6 5.9l2.7 2.6 6-6.6"/></svg>';
  const TK2 = c => `<svg class="tk ${c}" viewBox="0 0 17 11" aria-hidden="true"><path d="M1 5.9l2.7 2.6 6-6.6M7.3 8l.5.5 6-6.6"/></svg>`;
  const TKW = '<svg class="tk wait" viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="4.6"/><path d="M6 3.5V6l1.7 1.1"/></svg>';
  const TKF = '<svg class="tk fail" viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="5" fill="currentColor" stroke="none"/><path d="M6 3.3v3.3M6 8.4v.2" stroke="#fff"/></svg>';
  function tickState(m) {
    const box = S.members[m.conv] || {}, c = S.convs[m.conv];
    const others = ((c && c.members) || []).filter(u => u !== S.me);
    if (!others.length) return 'sent';
    let read = true, dl = true;
    for (const u of others) { const r = box[u]; if (!r || (r.rd || 0) < m.seq) read = false; if (!r || (r.dl || 0) < m.seq) dl = false; }
    return read ? 'read' : dl ? 'dl' : 'sent';
  }
  const tickHTML = st => st === 'read' ? TK2('read') : st === 'dl' ? TK2('') : TK1;

  /* ── system lines ──────────────────────────────────────────────────── */
  function sysText(sys, c) {
    if (!sys || !W['sys_' + sys.action]) return '';
    const me = sys.by === S.me, us = (sys.users || []).map(u => u === S.me ? t('you_obj') : realName(u)).join(', ');
    return t('sys_' + sys.action + (me ? '_me' : ''), { by: realName(sys.by), u: us, n: sys.name || (c && c.name) || '' }).replace('את אותך', 'אותך');
  }

  /* ── one message as HTML ───────────────────────────────────────────── */
  function attHTML(m, pend) {
    const imgs = m.att.filter(a => a.kind === 'image'), docs = m.att.filter(a => a.kind !== 'image');
    let h = '';
    if (imgs.length) {
      const n = Math.min(imgs.length, 4), more = imgs.length - 4;
      const one = imgs.length === 1 && imgs[0].w && imgs[0].h ? ` style="aspect-ratio:${imgs[0].w}/${imgs[0].h}"` : '';
      h += `<div class="alb n${n}">` + imgs.slice(0, 4).map((a, i) => {
        const src = a.local || (BASE + 'file/' + a.id + (a.thumb ? '?thumb=1' : ''));
        const prog = pend && a.prog != null && a.prog < 1 ? `<span class="prog"><svg class="ring" viewBox="0 0 46 46"><circle class="bg" cx="23" cy="23" r="19"/><circle class="fg" cx="23" cy="23" r="19" stroke-dasharray="119.4" stroke-dashoffset="${(119.4 * (1 - a.prog)).toFixed(1)}"/></svg></span>` : '';
        return `<button type="button" data-act="img" data-file="${esc(a.id || '')}"${n === 1 ? one : ''} aria-label="${esc(a.name)}"><img src="${esc(src)}" alt="" loading="lazy" decoding="async">${i === 3 && more > 0 ? `<span class="more"><bdi dir="ltr">+${more}</bdi></span>` : ''}${prog}</button>`;
      }).join('') + '</div>';
    }
    docs.forEach(a => {
      const bar = pend && a.prog != null && a.prog < 1 ? `<span class="bar"><i style="width:${Math.round(a.prog * 100)}%"></i></span>` : '';
      h += `<button type="button" class="doc k-${a.kind}" data-act="doc" data-file="${esc(a.id || '')}" data-kind="${a.kind}" data-name="${esc(a.name)}"><span class="ic">${KIND_LABEL[a.kind] || ''}</span><span class="nfo"><b>${fname(a.name)}</b><small><bdi>${size(a.size)}</bdi> · ${KIND_LABEL[a.kind] || ''}</small>${bar}</span><span class="dl"><i class="bi bi-download"></i></span></button>`;
    });
    return h;
  }
  function quoteHTML(r) {
    if (!r) return '';
    const who = r.sender_id === S.me ? t('you') : (S.users[r.sender_id] ? S.users[r.sender_id].name : r.sender);
    const body = r.deleted ? '<i class="bi bi-slash-circle"></i> ' + esc(t('deleted')) : r.text ? esc(plain(r.text)) : r.kind === 'image' ? '<i class="bi bi-image"></i> ' + esc(t('photo')) : r.file ? '<i class="bi bi-file-earmark"></i> ' + esc(r.file) : '';
    return `<div class="q" data-act="quote" data-seq="${r.seq}" data-id="${esc(r.id)}" style="--c:${colorOf(who === t('you') ? (S.users[S.me] || {}).name : who)}"><div class="qt"><b>${esc(who)}</b><span dir="auto">${body}</span></div>${r.thumb ? `<img src="${BASE}file/${esc(r.thumb)}?thumb=1" alt="">` : ''}</div>`;
  }
  function msgHTML(m, prev, next, c) {
    if (m.kind === 'system') { const s = sysText(m.sys, c); return s ? `<div class="ch-sys" data-seq="${m.seq}" dir="auto">${esc(s)}</div>` : `<div class="ch-gap" data-seq="${m.seq}"></div>`; }
    const out = m.sid === S.me, grp = c.kind === 'group';
    const same = (a, b) => a && b && a.kind !== 'system' && b.kind !== 'system' && a.sid === b.sid && dayKey(new Date(a.at)) === dayKey(new Date(b.at)) && Math.abs(new Date(a.at) - new Date(b.at)) < 7 * 60000;
    const first = !same(prev, m);
    const cls = ['m', out ? 'out' : 'in', first ? 'first' : '', m._pend ? 'pending' : '', m._fail ? 'failed' : '', S.flash === m.id ? 'flash' : ''];
    let bub = '';
    if (m.del) {
      bub = `<div class="bub deleted"><span class="txt"><i class="bi bi-slash-circle"></i>${esc(t(out ? 'deleted_me' : 'deleted'))}<span class="sp" style="--mw:48px"></span></span><span class="meta">${hm(m.at)}</span></div>`;
    } else {
      const cards = [], hasMedia = m.att.length > 0 && m.att.every(a => a.kind === 'image');
      let body = m.text || '', more = '';
      if (body.length > 1100 && !S.expanded.has(m.id)) { body = cutText(body, 800); more = `<button type="button" class="m-more" data-act="more">${esc(t('read_more'))}</button>`; }
      const txt = body ? fmt(body, cards) + (more ? '… ' + more : '') : '';
      const big = !m.att.length && !m.rep && jumbo(m.text);
      const mw = 44 + (out ? 20 : 0) + (m.ed ? 46 : 0) + (m.star ? 14 : 0);
      const st = out ? (m._fail ? TKF : m._pend ? TKW : tickHTML(tickState(m))) : '';
      const meta = `<span class="meta">${m.star ? '<span class="st"><i class="bi bi-star-fill"></i></span>' : ''}${m.ed ? `<span class="ed">${esc(t('edited'))}</span>` : ''}<span title="${esc(fDate.format(new Date(m.at)) + ' ' + hm(m.at))}">${hm(m.at)}</span>${st}</span>`;
      const snd = grp && !out && first ? `<span class="snd" data-act="user" data-uid="${m.sid}" style="--c:${colorOf(realName(m.sid))}">${esc(realName(m.sid))}</span>` : '';
      const fwd = m.fwd ? `<span class="fwd"><i class="bi bi-forward-fill"></i>${esc(t('forwarded'))}</span>` : '';
      const textPart = txt ? `<span class="txt" dir="auto">${txt}<span class="sp" style="--mw:${mw}px"></span></span>` : (m.att.length && !hasMedia ? `<span class="txt"><span class="sp" style="--mw:${mw}px"></span></span>` : '');
      bub = `<div class="bub${big ? ' jumbo' : ''}${hasMedia ? ' has-media' : ''}${hasMedia && txt ? ' has-cap' : ''}">${snd}${fwd}${quoteHTML(m.rep)}${attHTML(m, m._pend)}${textPart}${[...new Set(cards)].slice(0, 3).map(refCard).join('')}${meta}</div>`;
    }
    const avatar = grp && !out ? `<div class="m-av">${first ? `<span data-act="user" data-uid="${m.sid}">${avUser(m.sid)}</span>` : ''}</div>` : '';
    const tools = m._pend || m.del ? '' : `<div class="m-tools"><button type="button" data-act="m-react" aria-label="${esc(t('emoji'))}"><i class="bi bi-emoji-smile"></i></button><button type="button" data-act="m-menu" aria-label="${esc(t('more'))}"><i class="bi bi-chevron-down"></i></button></div>`;
    const rx = Object.entries(m.rx || {});
    const rxh = rx.length ? `<div class="rxs">${rx.map(([e, us]) => `<button type="button" class="rx${us.includes(S.me) ? ' me' : ''}" data-act="rx" data-e="${esc(e)}" title="${esc(us.map(nameOf).join(', '))}">${esc(e)}${us.length > 1 ? `<b>${us.length}</b>` : ''}</button>`).join('')}</div>` : '';
    const fail = m._fail ? `<div class="m-fail"><span>${esc(m._err || t('failed'))}</span>${m._final ? '' : `<button type="button" data-act="retry">${esc(t('retry'))}</button>`}<button type="button" data-act="discard">${esc(t('discard'))}</button></div>` : '';
    return `<div class="${cls.filter(Boolean).join(' ')}" data-id="${esc(m.id)}" data-seq="${m.seq || ''}"><div class="m-row">${avatar}${bub}${tools}</div>${rxh}${fail}</div>`;
  }

  /* ── drawing the open conversation (only what changed is replaced) ─── */
  const tmpl = document.createElement('template');
  function reconcile(box, items) {
    const old = new Map(); for (const el of box.children) old.set(el.dataset.k, el);
    items.forEach((it, i) => {
      let el = old.get(it.k);
      if (!el || el._h !== it.h) { tmpl.innerHTML = it.h; el = tmpl.content.firstElementChild; el.dataset.k = it.k; el._h = it.h; }
      const cur = box.children[i];
      if (cur !== el) box.insertBefore(el, cur || null);
    });
    while (box.children.length > items.length) box.lastElementChild.remove();
  }
  const scrollEl = $('#chScroll'), msgsEl = $('#chMsgs');
  const atBottom = () => scrollEl.scrollHeight - scrollEl.scrollTop - scrollEl.clientHeight < 80;
  let stick = true;
  function drawConv() {
    const cid = S.active, c = S.convs[cid];
    if (!c) return;
    const st = storeOf(cid), mb = S.mine[cid] || {};
    const items = [];
    if (st.moreBefore) items.push({ k: 'more', h: `<div class="ch-more"><span class="spin"></span>${esc(t('loading_more'))}</div>` });
    else if (st.loaded) items.push({ k: 'start', h: `<div class="ch-start"><i class="bi bi-shield-lock"></i>${esc(t('start_note'))}</div>` });
    const list = st.list.concat((S.pending[cid] || []).map(p => p.msg));
    let lastDay = null, unrDone = false;
    const unrN = S.unrFrom != null ? st.list.filter(m => m.seq > S.unrFrom && m.sid !== S.me && m.kind !== 'system').length : 0;
    list.forEach((m, i) => {
      const dk = dayKey(new Date(m.at));
      if (dk !== lastDay) { items.push({ k: 'd' + dk, h: `<div class="ch-day">${esc(dayLabel(m.at))}</div>` }); lastDay = dk; }
      if (!unrDone && unrN && m.seq > S.unrFrom && !m._pend && m.sid !== S.me) { items.push({ k: 'unr', h: `<div class="ch-unr">${esc(unrN === 1 ? t('unread_1') : t('unread_n', { n: unrN }))}</div>` }); unrDone = true; }
      items.push({ k: m.id, h: msgHTML(m, list[i - 1], list[i + 1], c) });
    });
    // keep the reader's place
    stick = atBottom();
    let anchor = null, off = 0;
    if (!stick) { for (const el of msgsEl.children) { if ((el.dataset.id || el.dataset.seq) && el.offsetTop + el.offsetHeight > scrollEl.scrollTop) { anchor = el.dataset.k; off = el.offsetTop - scrollEl.scrollTop; break; } } }
    reconcile(msgsEl, items);
    scrollEl._prog = Date.now();     // the page moves the view itself: not a reason to close a menu
    if (stick && !st.moreAfter) scrollEl.scrollTop = scrollEl.scrollHeight;
    else if (anchor) { const el = msgsEl.querySelector(`[data-k="${CSS.escape(anchor)}"]`); if (el) scrollEl.scrollTop = el.offsetTop - off; }
    // typing bubble, header, pinned message, down button
    const typ = (S.typing[cid] || []).filter(u => u !== S.me);
    $('#chTyping').hidden = !typ.length;
    drawHead(); drawPin(); drawDown();
    const left = !mb.active;
    $('#chLeft').hidden = !left; $('.ch-row', app).hidden = left;
  }
  function drawHead() {
    const c = S.convs[S.active]; if (!c) return;
    $('.ch-head-av').innerHTML = avConv(c, '', true);
    $('.ch-head-name').textContent = convName(c);
    const sub = $('.ch-head-sub'), typ = (S.typing[c.id] || []).filter(u => u !== S.me);
    let txt = '', on = false;
    if (typ.length) { txt = c.kind === 'group' ? (typ.length > 1 ? t('typing_n', { n: typ.length }) : realName(typ[0]) + ' ' + t('typing')) : t('typing'); on = true; }
    else if (c.kind === 'direct') { const o = otherOf(c); if (isOn(o)) { txt = t('online'); on = true; } else txt = seenText(S.presence[o] && S.presence[o].seen); }
    else txt = [t('you')].concat(c.members.filter(u => u !== S.me).map(realName)).join(', ');
    sub.textContent = txt; sub.classList.toggle('on', on);
  }
  function drawPin() {
    const c = S.convs[S.active], bar = $('#chPinbar');
    const m = c && c.pin && storeOf(c.id).byId.get(c.pin);
    if (!c || !c.pin) { bar.hidden = true; return; }
    bar.hidden = false;
    const pp = c.pin_prev || {};
    const txt = m ? (m.text ? plain(m.text) : m.att.length ? (m.att[0].kind === 'image' ? t('photo') : m.att[0].name) : '') : (pp.text ? plain(pp.text) : pp.file || '…');
    bar.innerHTML = `<i class="bi bi-pin-angle-fill"></i><span class="t" dir="auto"><b>${esc(t('pinned'))}</b>${esc(txt)}</span>`;
    bar.dataset.id = c.pin; bar.dataset.seq = pp.seq || (m ? m.seq : '');
  }
  function drawDown() {
    const st = storeOf(S.active), btn = $('#chDown');
    const show = !atBottom() || st.moreAfter;
    btn.hidden = !show;
    const mb = S.mine[S.active] || {}, edge = scrollEl.scrollTop + scrollEl.clientHeight;
    // new incoming messages below what you are looking at
    const base = S.seenBottom != null ? S.seenBottom : (S.unrFrom != null ? S.unrFrom : Infinity);
    let n = 0;
    if (show) for (let i = msgsEl.children.length - 1; i >= 0; i--) {
      const el = msgsEl.children[i]; if (el.offsetTop < edge) break;
      if (el.classList.contains('in') && +el.dataset.seq > base) n++;
    }
    btn.querySelector('b').textContent = show && n ? (n > 99 ? '99+' : n) : '';
    btn.classList.toggle('men', !!mb.men);
  }

  /* ── the conversation list ─────────────────────────────────────────── */
  function previewHTML(c) {
    const typ = (S.typing[c.id] || []).filter(u => u !== S.me);
    if (typ.length) return `<span class="pv typing">${esc(c.kind === 'group' ? realName(typ[0]) + ' ' + t('typing') : t('typing'))}</span>`;
    if (c.id !== S.active) { try { const d = JSON.parse(store('chat.draft.' + c.id) || 'null'); if (d && d.v.trim()) return `<span class="pv"><b class="draft">${esc(t('draft'))}</b><span dir="auto">${esc(d.v.replace(/\s+/g, ' '))}</span></span>`; } catch (e) {} }
    const p = c.prev; if (!p) return '<span class="pv"></span>';
    if (p.kind === 'system') return `<span class="pv"><span dir="auto">${esc(sysText(p.sys, c) || p.text)}</span></span>`;
    let h = '';
    const mine = p.sender_id === S.me;
    if (mine && !p.deleted) h += tickHTML(tickState({ conv: c.id, seq: c.last_seq }));
    else if (c.kind === 'group' && p.sender_id) h += `<span class="who">${esc(realName(p.sender_id))}:</span>`;
    if (p.deleted) return `<span class="pv">${h}<i class="bi bi-slash-circle"></i><span>${esc(t(mine ? 'deleted_me' : 'deleted'))}</span></span>`;
    const ic = { image: 'bi-image', pdf: 'bi-file-earmark-pdf', word: 'bi-file-earmark-word', excel: 'bi-file-earmark-excel', ppt: 'bi-file-earmark-ppt', text: 'bi-file-earmark-text' }[p.kind];
    if (ic) h += `<i class="bi ${ic}"></i>`;
    const body = p.text || (p.kind === 'image' ? (p.n_att > 1 ? t('photos', { n: p.n_att }) : t('photo')) : p.file || '');
    return `<span class="pv">${h}<span dir="auto">${esc(body)}</span></span>`;
  }
  function visibleConvs() {
    const q = ($('#chSearch').value || '').trim().toLowerCase();
    return Object.values(S.convs).filter(c => {
      const mb = S.mine[c.id]; if (!mb) return false;
      if (mb.arch && !mb.active) return false;
      if (c.kind === 'direct' && !c.prev && c.id !== S.active) return false;   // opened but never written in
      if (q) return convName(c).toLowerCase().includes(q);
      if (S.filter === 'unread') return unreadOf(c.id) > 0 || c.id === S.active;
      if (S.filter === 'groups') return c.kind === 'group';
      if (S.filter === 'tags') return (mb.men || 0) > 0;
      return true;
    }).sort((a, b) => ((S.mine[b.id] || {}).pinned - (S.mine[a.id] || {}).pinned) || String(b.last_at || b.created).localeCompare(String(a.last_at || a.created)));
  }
  function itemHTML(c) {
    const mb = S.mine[c.id] || {}, n = unreadOf(c.id);
    const fl = (mb.muted ? '<i class="bi bi-bell-slash"></i>' : '') + (mb.men ? '<span class="men">@</span>' : '') + (n ? `<span class="cnt${mb.muted && !mb.men ? ' mute' : ''}">${n > 99 ? '99+' : n}</span>` : '') + (mb.pinned && !n ? '<i class="bi bi-pin-angle-fill"></i>' : '');
    return `<button type="button" class="ch-item${c.id === S.active ? ' is-on' : ''}${n ? ' unread' : ''}${mb.active ? '' : ' left'}" data-act="open" data-conv="${c.id}" role="listitem">${avConv(c, '', true)}<span><span class="r1"><span class="nm" dir="auto">${esc(convName(c))}</span><span class="tm">${esc(listTime(c.prev ? c.prev.at || c.last_at : c.created))}</span></span><span class="r2">${previewHTML(c)}<span class="fl">${fl}</span></span></span></button>`;
  }
  function drawList() {
    const list = visibleConvs(), box = $('#chList');
    const q = ($('#chSearch').value || '').trim();
    const counts = { unread: Object.keys(S.convs).filter(id => unreadOf(id) && S.mine[id] && !S.mine[id].muted).length, tags: Object.values(S.mine).filter(m => m.active && m.men).length };
    setHTML($('.ch-filters'), q ? '' : ['all', 'unread', 'groups', 'tags'].map(f => `<button type="button" role="tab" data-act="filter" data-f="${f}" aria-selected="${S.filter === f}">${esc(t(f))}${counts[f] ? `<b>${counts[f]}</b>` : ''}</button>`).join(''));
    const items = list.map(c => ({ k: c.id, h: itemHTML(c) }));
    if (q) {
      const have = new Set(list.filter(c => c.kind === 'direct').map(otherOf));
      const ql = q.toLowerCase();
      const people = Object.values(S.users).filter(u => u.id !== S.me && !have.has(u.id) && u.name.toLowerCase().includes(ql)).slice(0, 12);
      if (people.length) {
        items.push({ k: 'sec-people', h: `<div class="ch-sec">${esc(t('people'))}</div>` });
        people.forEach(u => items.push({ k: 'u' + u.id, h: `<button type="button" class="ch-item" data-act="dm" data-uid="${u.id}">${avUser(u.id, '', true)}<span><span class="r1"><span class="nm">${esc(u.name)}</span></span><span class="r2"><span class="pv">${esc(t('r_' + u.role) || '')}</span></span></span></button>` }));
      }
      if (searchHits) {
        items.push({ k: 'sec-msgs', h: `<div class="ch-sec">${esc(t('messages'))}</div>` });
        if (!searchHits.length) items.push({ k: 'nohit', h: `<div class="ch-list-empty">${esc(t('no_results'))}</div>` });
        searchHits.forEach(m => items.push({ k: 'h' + m.id, h: hitHTML(m, q) }));
      }
    } else if (!list.length) {
      items.push({ k: 'empty', h: `<div class="ch-list-empty"><i class="bi bi-chat-square-dots"></i>${esc(S.filter === 'all' ? t('empty_p') : t('no_results'))}</div>` });
    }
    reconcile(box, items);
  }
  function hitHTML(m, q) {
    const c = S.convs[m.conv];
    let tx = esc(plain(m.text) || (m.att[0] ? m.att[0].name : ''));
    if (q) { const re = new RegExp('(' + q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;') + ')', 'ig'); tx = tx.replace(re, '<mark>$1</mark>'); }
    return `<button type="button" class="ch-hit" data-act="hit" data-conv="${m.conv}" data-id="${m.id}" data-seq="${m.seq}"><span class="r1"><b dir="auto">${esc(convName(c))}</b><span>${esc(listTime(m.at))}</span></span><span class="tx" dir="auto">${c && c.kind === 'group' || m.sid === S.me ? esc(nameOf(m.sid)) + ': ' : ''}${tx}</span></button>`;
  }
  let searchHits = null, searchTimer = null;
  $('#chSearch').addEventListener('input', () => {
    const q = $('#chSearch').value.trim();
    $('[data-act=search-clear]').hidden = !q;
    clearTimeout(searchTimer); searchHits = null;
    if (q.length >= 2) searchTimer = setTimeout(async () => { try { const d = await api('search?q=' + encodeURIComponent(q)); if ($('#chSearch').value.trim() === q) { searchHits = d.messages; drawList(); } } catch (e) {} }, 280);
    drawList();
  });

  /* ── draw everything (batched to one frame) ────────────────────────── */
  let drawQueued = false;
  function draw() {
    if (drawQueued) return; drawQueued = true;
    requestAnimationFrame(() => {
      drawQueued = false;
      drawList(); paintBadges(); drawNotice();
      const wasHidden = $('#chConv').hidden;
      $('#chEmpty').hidden = !!S.active; $('#chConv').hidden = !S.active;
      if (S.active) { if (wasHidden) grow(); drawConv(); }
      if (drawerView && drawerView.live) drawerView.render();
    });
  }

  /* ── notifications ─────────────────────────────────────────────────── */
  let audio = null;
  function ding(strong) {
    if (store('chat.sound') === '0') return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      if (audio.state === 'suspended') return;
      const t0 = audio.currentTime;
      [[880, 0], [1320, 0.09]].concat(strong ? [[1760, 0.18]] : []).forEach(([f, d]) => {
        const o = audio.createOscillator(), g = audio.createGain();
        o.type = 'sine'; o.frequency.value = f;
        g.gain.setValueAtTime(0, t0 + d); g.gain.linearRampToValueAtTime(0.12, t0 + d + 0.015); g.gain.exponentialRampToValueAtTime(0.0001, t0 + d + 0.32);
        o.connect(g); g.connect(audio.destination); o.start(t0 + d); o.stop(t0 + d + 0.35);
      });
    } catch (e) {}
  }
  let popAt = 0;
  function softPop() {
    if (store('chat.sound') === '0' || Date.now() - popAt < 1500) return; popAt = Date.now();
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)(); if (audio.state === 'suspended') return;
      const t0 = audio.currentTime, o = audio.createOscillator(), g = audio.createGain();
      o.type = 'sine'; o.frequency.setValueAtTime(660, t0); o.frequency.exponentialRampToValueAtTime(990, t0 + 0.08);
      g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(0.05, t0 + 0.01); g.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.18);
      o.connect(g); g.connect(audio.destination); o.start(t0); o.stop(t0 + 0.2);
    } catch (e) {}
  }
  document.addEventListener('pointerdown', () => { try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); if (audio.state === 'suspended') audio.resume(); } catch (e) {} }, { capture: true });
  function announced(id) {
    let l = []; try { l = JSON.parse(store('chat.notified') || '[]'); } catch (e) {}
    if (l.includes(id)) return true; l.push(id); store('chat.notified', JSON.stringify(l.slice(-60))); return false;
  }
  function announce(news) {
    let any = false, loud = false;
    news.forEach(m => {
      if (m.sid === S.me || m.kind !== 'text' || m.del) return;
      if (Date.now() - new Date(m.at) > 120000) return;
      const mb = S.mine[m.conv]; if (!mb || !mb.active || m.seq <= (mb.rd || 0)) return;
      const men = (m.men || []).includes(S.me);
      if (mb.muted && !men) return;
      const looking = !document.hidden && m.conv === S.active && atBottom();
      if (looking) { softPop(); return; }
      if (announced(m.id)) return;
      any = true; loud = loud || men;
      if (!('Notification' in window) || Notification.permission !== 'granted' || store('chat.desktop') === '0' || !document.hidden && m.conv === S.active) return;
      const c = S.convs[m.conv], who = realName(m.sid);
      const body = (men ? t('tagged_you') + ': ' : '') + (plain(m.text) || (m.att[0] ? (m.att[0].kind === 'image' ? '📷 ' + t('photo') : '📎 ' + m.att[0].name) : ''));
      try {
        const u = S.users[m.sid];
        const n = new Notification(c && c.kind === 'group' ? c.name + ' · ' + who : who, { body: body.slice(0, 180), tag: 'chat-' + m.id, icon: u && u.pv ? BASE + 'avatar/' + m.sid + '?v=' + u.pv : ICON, dir: HE ? 'rtl' : 'ltr', lang: HE ? 'he' : 'en' });
        n.onclick = () => { window.focus(); openConv(m.conv, { msg: m.id, seq: m.seq }); n.close(); };
      } catch (e) {}
    });
    if (any) ding(loud);
  }
  function drawNotice() {
    const el = $('#chNotice');
    const can = 'Notification' in window && window.isSecureContext;
    if (!can || store('chat.notice') === 'x' || Notification.permission === 'granted') { el.hidden = true; return; }
    el.hidden = false;
    const denied = Notification.permission === 'denied';
    setHTML(el, `<i class="bi bi-bell"></i><div style="flex:1"><b>${esc(t('notif_h'))}</b>${esc(denied ? t('notif_denied') : t('notif_p'))}</div>${denied ? '' : `<button type="button" data-act="notif-on">${esc(t('notif_on'))}</button>`}<button type="button" class="x" data-act="notif-x" aria-label="${esc(t('close'))}"><i class="bi bi-x-lg"></i></button>`);
  }
  function setHTML(el, h) { if (el._h !== h) { el._h = h; el.innerHTML = h; } }

  /* ── keeping up to date ────────────────────────────────────────────── */
  let pollN = 0, pollTimer = null, fails = 0, inflight = false;
  async function poll() {
    clearTimeout(pollTimer);
    if (inflight) return; inflight = true;
    pollN++;
    try {
      const q = 'sync?since=' + S.rev + '&active=' + (document.hidden ? 0 : 1) + (pollN % 10 === 0 ? '&presence=1' : '') + (pollN % 5 === 0 ? '&full=1' : '');
      const d = await api(q);
      fails = 0; offline(false);
      if (d.reset) { await bootstrap(); Object.values(S.msgs).forEach(st => { st.loaded = false; }); if (S.active) await loadLatest(S.active); }
      else {
        if (d.users) S.users = d.users;
        if (d.presence) S.presence = d.presence;
        S.typing = d.typing || {};
        takeConvs(d.convs); takeMembers(d.members);
        const news = takeMessages(d.messages, true);
        if (d.rev > S.rev) S.rev = d.rev;
        if (news.length) announce(news);
        fillGaps();
        // a conversation I was just added to
        (d.convs || []).forEach(c => { if (!S.mine[c.id] && (c.members || []).includes(S.me)) needBoot = true; });
      }
      if (needBoot) { needBoot = false; await bootstrap(); }
      draw();
      maybeRead();
    } catch (e) { if (e.message !== 'auth') { fails++; if (fails >= 2) offline(true); } }
    inflight = false;
    if (stopped) return;
    pollTimer = setTimeout(poll, document.hidden ? 4000 : fails ? Math.min(1000 * fails, 2000) : 1000);
  }
  let needBoot = false;
  // Every conversation numbers its messages 1, 2, 3...: if the newest number is beyond what this
  // screen holds, fetch the missing ones. Under heavy load this is what guarantees nothing is lost.
  const filling = new Set();
  function fillGaps() {
    for (const cid in S.msgs) {
      const st = S.msgs[cid], c = S.convs[cid], mb = S.mine[cid];
      if (!st.loaded || st.moreAfter || st.loading || filling.has(cid) || !c || !mb) continue;
      const top = st.list.length ? st.list[st.list.length - 1].seq : (mb.js || 0);
      const limit = mb.ls != null ? Math.min(c.last_seq, mb.ls) : c.last_seq;
      if (limit <= top || st.gapAsked === limit + ':' + top) continue;
      filling.add(cid); st.gapAsked = limit + ':' + top;
      api('messages?conv=' + cid + '&after=' + top + '&limit=120', undefined, false, true).then(d => {
        const news = takeMessages(d.messages, true);
        if (news.length) announce(news);
        draw();
      }).catch(() => {}).then(() => filling.delete(cid));
    }
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { poll(); maybeRead(); } });
  let stopped = false;
  function chatOff() {
    if (stopped) return; stopped = true; clearTimeout(pollTimer);
    toast(HE ? 'הצ\'אט כובה על ידי מנהל המערכת' : 'Chat was turned off by the administrator');
    setTimeout(() => { location.href = '/'; }, 2500);
  }
  let offEl = null;
  function offline(on) {
    if (on && !offEl) { offEl = document.createElement('div'); offEl.className = 'ch-offline'; offEl.textContent = t('offline'); app.appendChild(offEl); }
    if (!on && offEl) { offEl.remove(); offEl = null; }
  }

  /* ── opening a conversation ────────────────────────────────────────── */
  async function loadLatest(cid) {
    const st = storeOf(cid);
    st.loading = true;
    try {
      const d = await api('messages?conv=' + cid);
      st.byId = new Map(); st.list = [];
      d.messages.forEach(m => { st.byId.set(m.id, m); st.list.push(m); S.seen.add(m.id); });
      st.moreBefore = d.more_before; st.moreAfter = false; st.loaded = true; st.gapAsked = null;
    } finally { st.loading = false; }
  }
  async function openConv(cid, opt) {
    opt = opt || {};
    if (!S.convs[cid]) { await bootstrap(); if (!S.convs[cid]) return; }
    if (S.active !== cid) {
      saveDraft();
      S.active = cid; S.reply = null; S.editing = null; S.tray.forEach(x => x.url && URL.revokeObjectURL(x.url)); S.tray = [];
      const mb = S.mine[cid] || {};
      S.unrFrom = unreadOf(cid) ? mb.rd || 0 : null; S.seenBottom = null;
      loadDraft(); drawCtx(); drawTray();
    }
    const fromList = app.dataset.pane !== 'conv';
    app.dataset.pane = 'conv';
    if (fromList && matchMedia('(max-width: 767.98px)').matches && !(history.state && history.state.chat)) history.pushState({ chat: 1 }, '', BASE + '?c=' + cid);
    else history.replaceState(history.state, '', BASE + '?c=' + cid);
    closeDrawerIfOther();
    const st = storeOf(cid);
    msgsEl.innerHTML = '';
    draw();
    if (!st.loaded) { try { await loadLatest(cid); } catch (e) { toast(errText(e)); return; } }
    if (S.active !== cid) return;
    stick = true;
    await new Promise(r => requestAnimationFrame(() => { drawQueued = false; drawList(); drawConv(); r(); }));
    if (opt.msg || opt.seq) await jumpTo(opt.msg, opt.seq);
    else {
      const u = msgsEl.querySelector('.ch-unr');
      if (u) scrollEl.scrollTop = Math.max(0, u.offsetTop - 80); else scrollEl.scrollTop = scrollEl.scrollHeight;
    }
    maybeRead();
    if (matchMedia('(min-width: 768px)').matches && !opt.noFocus) $('#chInput').focus({ preventScroll: true });
  }
  async function jumpTo(id, seq) {
    const cid = S.active, st = storeOf(cid);
    let m = id && st.byId.get(id);
    if (!m && (seq || id)) {
      try {
        const d = await api('messages?conv=' + cid + (seq ? '&around=' + seq : '&around_id=' + encodeURIComponent(id)));
        st.byId = new Map(); st.list = [];
        d.messages.forEach(x => { st.byId.set(x.id, x); st.list.push(x); });
        st.moreBefore = d.more_before; st.moreAfter = d.more_after; st.loaded = true;
        m = id ? st.byId.get(id) : st.list.find(x => x.seq === +seq);
      } catch (e) { return; }
    }
    if (!m) return;
    S.flash = m.id; drawQueued = false; drawConv();
    const el = msgsEl.querySelector(`[data-id="${CSS.escape(m.id)}"]`);
    if (el) scrollEl.scrollTop = Math.max(0, el.offsetTop - scrollEl.clientHeight / 3);
    setTimeout(() => { if (S.flash === m.id) { S.flash = null; draw(); } }, 1800);
    drawDown();
  }
  let readBusy = false;
  async function maybeRead() {
    const cid = S.active; if (!cid || document.hidden || readBusy) return;
    const mb = S.mine[cid], st = storeOf(cid); if (!mb || !mb.active || !st.loaded) return;
    // the chat is open on screen: everything in it counts as read
    const seq = st.moreAfter ? 0 : (st.list.length ? st.list[st.list.length - 1].seq : 0);
    if ((!seq || seq <= (mb.rd || 0)) && !mb.um) return;
    if (seq > (mb.rd || 0)) mb.rd = seq;
    mb.men = 0; mb.um = false; readBusy = true; draw();
    try { await api('read', { conv: cid, seq: seq || mb.rd || 0 }, false, true); } catch (e) {}
    readBusy = false;
  }
  scrollEl.addEventListener('scroll', () => {
    const st = storeOf(S.active);
    if (scrollEl.scrollTop < 240 && st.moreBefore && !st.loading) loadOlder();
    if (st.moreAfter && !st.loading && scrollEl.scrollHeight - scrollEl.scrollTop - scrollEl.clientHeight < 240) loadNewer();
    if (atBottom()) { const st2 = storeOf(S.active); S.seenBottom = st2.list.length ? st2.list[st2.list.length - 1].seq : 0; }
    drawDown(); clearTimeout(scrollEl._t); scrollEl._t = setTimeout(maybeRead, 250);
  }, { passive: true });
  async function loadOlder() {
    const cid = S.active, st = storeOf(cid); if (!st.list.length) return;
    st.loading = true;
    try {
      const d = await api('messages?conv=' + cid + '&before=' + st.list[0].seq);
      d.messages.forEach(m => { if (!st.byId.has(m.id)) { st.byId.set(m.id, m); st.list.push(m); } });
      sortList(st); st.moreBefore = d.more_before;
    } catch (e) {}
    st.loading = false;
    if (S.active === cid) {
      drawQueued = false; drawConv();
      if (st.moreBefore && scrollEl.scrollTop < 240) setTimeout(loadOlder, 60);   // still near the top: keep going
    }
  }
  async function loadNewer() {
    const cid = S.active, st = storeOf(cid); if (!st.list.length) return;
    st.loading = true;
    try {
      const d = await api('messages?conv=' + cid + '&after=' + st.list[st.list.length - 1].seq);
      d.messages.forEach(m => { if (!st.byId.has(m.id)) { st.byId.set(m.id, m); st.list.push(m); } });
      sortList(st); st.moreAfter = d.more_after;
    } catch (e) {}
    st.loading = false;
    if (S.active === cid) { drawQueued = false; drawConv(); }
  }
  // pictures load after the text: keep the bottom in view
  msgsEl.addEventListener('load', e => { if (e.target.tagName === 'IMG' && stick) scrollEl.scrollTop = scrollEl.scrollHeight; }, true);

  /* ── composer ──────────────────────────────────────────────────────── */
  const input = $('#chInput');
  function grow() { input.style.height = 'auto'; if (input.scrollHeight) input.style.height = Math.min(input.scrollHeight, 220) + 'px'; }
  function canSend() { $('#chSend').disabled = !(input.value.trim() || S.tray.some(x => !x.err)); }
  function saveDraft() { if (S.active && !S.editing) store('chat.draft.' + S.active, input.value ? JSON.stringify({ v: input.value, men: S.compMen, refs: S.compRefs }) : null); }
  function loadDraft() {
    input.value = ''; S.compMen = []; S.compRefs = [];
    try { const d = JSON.parse(store('chat.draft.' + S.active) || 'null'); if (d) { input.value = d.v; S.compMen = d.men || []; S.compRefs = d.refs || []; } } catch (e) {}
    grow(); canSend();
  }
  let typingAt = 0, draftT = null;
  input.addEventListener('input', () => {
    grow(); canSend();
    clearTimeout(draftT); draftT = setTimeout(saveDraft, 400);
    if (input.value && Date.now() - typingAt > 3000 && S.active) { typingAt = Date.now(); api('typing', { conv: S.active }).catch(() => {}); }
    tagCheck();
  });
  input.addEventListener('keydown', e => {
    if (pop.kind === 'tag' && !pop.el.hidden) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); tagMove(e.key === 'ArrowDown' ? 1 : -1); return; }
      if (e.key === 'Enter' || e.key === 'Tab') { e.preventDefault(); tagPick(); return; }
      if (e.key === 'Escape') { e.preventDefault(); closePop(); return; }
    }
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); return; }
    if (e.key === 'Escape' && (S.reply || S.editing)) { e.preventDefault(); cancelCtx(); return; }
    if (e.key === 'ArrowUp' && !input.value && !S.editing) {
      const st = storeOf(S.active);
      const mine = [...st.list].reverse().find(m => m.sid === S.me && m.kind === 'text' && !m.del);
      if (mine && editable(mine)) { e.preventDefault(); startEdit(mine); }
    }
  });
  input.addEventListener('click', tagCheck);
  input.addEventListener('paste', e => {
    const files = [...(e.clipboardData && e.clipboardData.files || [])];
    if (files.length) { e.preventDefault(); addFiles(files); }
  });
  function insertAtCaret(txt) {
    const s = input.selectionStart, en = input.selectionEnd;
    input.setRangeText(txt, s, en, 'end'); input.focus(); input.dispatchEvent(new Event('input'));
  }
  function encodeText(v) {
    let s = v;
    [...S.compMen].sort((a, b) => b.name.length - a.name.length).forEach(m => { s = s.split('@' + m.name).join('<@' + m.uid + '>'); });
    [...S.compRefs].sort((a, b) => b.label.length - a.label.length).forEach(r => { s = s.split('#' + r.label).join('<#' + r.path + '|' + r.label + '>'); });
    return s.trim();
  }
  function decodeText(v) {
    S.compMen = []; S.compRefs = [];
    return String(v || '').replace(/<@([0-9a-f]{24})>/g, (_, u) => { const n = realName(u); S.compMen.push({ uid: u, name: n }); return '@' + n; })
      .replace(/<#([^|>]+)\|([^>]+)>/g, (_, p, l) => { S.compRefs.push({ path: p, label: l }); return '#' + l; });
  }
  const editable = m => m.sid === S.me && m.kind === 'text' && !m.del && Date.now() - new Date(m.at) < (S.limits.edit_min || 15) * 60000;

  function drawCtx() {
    const el = $('#chCtx');
    if (S.editing) {
      el.hidden = false; el.style.setProperty('--c', 'var(--cop)');
      el.innerHTML = `<i class="bi bi-pencil ci"></i><div class="ct"><b>${esc(t('editing'))}</b><span dir="auto">${esc(plain(S.editing.text))}</span></div><button type="button" class="ch-ib" data-act="ctx-x" aria-label="${esc(t('cancel'))}"><i class="bi bi-x-lg"></i></button>`;
    } else if (S.reply) {
      const m = S.reply, who = m.sid === S.me ? t('you') : realName(m.sid), a = m.att[0];
      el.hidden = false; el.style.setProperty('--c', colorOf(realName(m.sid)));
      el.innerHTML = `<i class="bi bi-reply-fill ci"></i><div class="ct"><b>${esc(who)}</b><span dir="auto">${esc(plain(m.text) || (a ? (a.kind === 'image' ? t('photo') : a.name) : ''))}</span></div>${a && a.kind === 'image' && a.id ? `<img src="${BASE}file/${a.id}?thumb=1" alt="">` : ''}<button type="button" class="ch-ib" data-act="ctx-x" aria-label="${esc(t('cancel'))}"><i class="bi bi-x-lg"></i></button>`;
    } else el.hidden = true;
    input.placeholder = S.tray.length ? t('type_cap') : t('type_msg');
  }
  function cancelCtx() { if (S.editing) { S.editing = null; input.value = ''; loadDraft(); } S.reply = null; drawCtx(); }
  function startReply(m) { S.editing = null; S.reply = m; drawCtx(); input.focus(); }
  function startEdit(m) { saveDraft(); S.reply = null; S.editing = m; input.value = decodeText(m.text); grow(); canSend(); drawCtx(); input.focus(); input.setSelectionRange(input.value.length, input.value.length); }

  async function send() {
    const cid = S.active; if (!cid) return;
    const raw = input.value, text = encodeText(raw);
    const files = S.tray.filter(x => !x.err);
    if (S.editing) {
      const m = S.editing;
      if (!text && !m.att.length) { toast(t('e_empty')); return; }
      S.editing = null; input.value = ''; loadDraft(); drawCtx();
      typingAt = 0; api('typing', { conv: cid, stop: 1 }).catch(() => {});
      try { const d = await api('msg/' + m.id + '/edit', { text }); takeMessages([d.message]); draw(); } catch (e) { toast(errText(e)); }
      return;
    }
    if (!text && !files.length) return;
    if (text.length > (S.limits.max_text || 4000)) { toast(t('e_too_long')); return; }
    const cidc = uid();
    const rep = S.reply ? { id: S.reply.id, seq: S.reply.seq, sender_id: S.reply.sid, sender: S.reply.sn, text: plain(S.reply.text).slice(0, 200), kind: S.reply.att[0] ? S.reply.att[0].kind : 'text', file: S.reply.att[0] ? S.reply.att[0].name : '', thumb: S.reply.att[0] && S.reply.att[0].kind === 'image' ? S.reply.att[0].id : null } : null;
    const p = {
      cid: cidc, conv: cid, text, reply_to: S.reply ? S.reply.id : null, files,
      msg: { id: 'p-' + cidc, conv: cid, seq: 0, kind: 'text', sid: S.me, text, men: [], att: files.map(f => ({ id: '', name: f.name, size: f.size, kind: f.kind, w: f.w, h: f.h, local: f.url, prog: 0 })), rep, fwd: false, rx: {}, at: new Date().toISOString(), _pend: true },
    };
    (S.pending[cid] = S.pending[cid] || []).push(p);
    input.value = ''; store('chat.draft.' + cid, null); S.compMen = []; S.compRefs = []; S.reply = null; S.tray = [];
    grow(); canSend(); drawCtx(); drawTray(); closePop();
    typingAt = 0; api('typing', { conv: cid, stop: 1 }).catch(() => {});
    stick = true; draw();
    requestAnimationFrame(() => { scrollEl.scrollTop = scrollEl.scrollHeight; });
    deliver(p);
  }
  async function deliver(p) {
    p.msg._fail = false; p.msg._err = ''; draw();
    try {
      for (let i = 0; i < p.files.length; i++) {
        const f = p.files[i];
        if (f.id) continue;
        let r;
        try { r = await uploadFile(f, x => { p.msg.att[i].prog = x; draw(); }); }
        catch (e) { if (e.code === 'csrf') { await refreshCsrf(); r = await uploadFile(f, x => { p.msg.att[i].prog = x; draw(); }); } else throw e; }
        f.id = r.id; p.msg.att[i].id = r.id; p.msg.att[i].thumb = r.thumb; p.msg.att[i].prog = 1;
      }
      const d = await api('send', { conv: p.conv, text: p.text, client_id: p.cid, reply_to: p.reply_to, attachments: p.files.map(f => f.id) });
      takeMessages([d.message]);
      S.pending[p.conv] = (S.pending[p.conv] || []).filter(x => x !== p);
      p.files.forEach(f => f.url && setTimeout(() => URL.revokeObjectURL(f.url), 30000));
      const c = S.convs[p.conv];
      if (c) { c.last_seq = Math.max(c.last_seq, d.message.seq); const mb = S.mine[p.conv]; if (mb) mb.rd = Math.max(mb.rd || 0, d.message.seq); }
    } catch (e) {
      p.msg._fail = true; p.msg._err = e.code === 'net' ? t('e_net') : errText(e);
      p.msg._final = ['type', 'size', 'quota', 'too_long', 'empty', 'file_missing'].includes(e.code);
    }
    draw();
  }

  /* ── attachments tray ──────────────────────────────────────────────── */
  function loadImg(url) { return new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = url; }); }
  async function prepImage(item) {
    try {
      const img = await loadImg(item.url);
      item.w = img.naturalWidth; item.h = img.naturalHeight;
      const k = Math.min(1, 520 / Math.max(item.w, item.h));
      const cv = document.createElement('canvas'); cv.width = Math.max(1, Math.round(item.w * k)); cv.height = Math.max(1, Math.round(item.h * k));
      const g = cv.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height); g.drawImage(img, 0, 0, cv.width, cv.height);
      item.thumb = await new Promise(r => cv.toBlob(r, 'image/jpeg', 0.8));
    } catch (e) {}
  }
  async function addFiles(list) {
    if (!S.active || !(S.mine[S.active] || {}).active) return;
    const ext = S.limits.ext || [], max = (S.limits.max_mb || 15) * 1048576;
    for (const f of list) {
      if (S.tray.length >= (S.limits.max_att || 10)) break;
      const name = f.name || 'image.png', e = '.' + (name.split('.').pop() || '').toLowerCase();
      const item = { file: f, name, size: f.size, kind: extKind(name) };
      if (!ext.includes(e)) item.err = t('e_type');
      else if (f.size > max) item.err = t('e_size', { mb: S.limits.max_mb });
      if (item.kind === 'image' && !item.err) { item.url = URL.createObjectURL(f); await prepImage(item); }
      S.tray.push(item);
    }
    drawTray(); canSend(); drawCtx(); input.focus();
  }
  function drawTray() {
    const el = $('#chTray');
    if (!S.tray.length) { el.hidden = true; el.innerHTML = ''; return; }
    el.hidden = false;
    el.innerHTML = S.tray.map((x, i) => `<div class="ti${x.err ? ' bad' : ''}" title="${esc(x.name)}">${x.url ? `<img src="${x.url}" alt="">` : `<span class="doc-ic k-${x.kind}">${KIND_LABEL[x.kind] || '?'}</span>`}<small>${esc(x.err || x.name)}</small><button type="button" data-act="tray-x" data-i="${i}" aria-label="${esc(t('discard'))}"><i class="bi bi-x-lg"></i></button></div>`).join('') +
      (S.tray.length < (S.limits.max_att || 10) ? `<button type="button" class="ti add" data-act="attach-file" title="${esc(t('types_ok', { mb: S.limits.max_mb }))}"><i class="bi bi-plus-lg"></i></button>` : '');
  }
  $('#chFile').addEventListener('change', e => { addFiles([...e.target.files]); e.target.value = ''; });
  $('#chImg').addEventListener('change', e => { addFiles([...e.target.files]); e.target.value = ''; });
  const mainEl = $('.ch-main', app); let dragN = 0;
  mainEl.addEventListener('dragenter', e => { if (!S.active || ![...(e.dataTransfer.types || [])].includes('Files')) return; e.preventDefault(); dragN++; $('#chDrop').hidden = false; $('#chDrop small').textContent = t('types_ok', { mb: S.limits.max_mb }); });
  mainEl.addEventListener('dragover', e => { if ([...(e.dataTransfer.types || [])].includes('Files')) e.preventDefault(); });
  mainEl.addEventListener('dragleave', () => { if (--dragN <= 0) { dragN = 0; $('#chDrop').hidden = true; } });
  mainEl.addEventListener('drop', e => { e.preventDefault(); dragN = 0; $('#chDrop').hidden = true; if (e.dataTransfer.files.length) addFiles([...e.dataTransfer.files]); });

  /* ── popovers: menus, emoji, tags ──────────────────────────────────── */
  const pop = { el: $('#chPop'), kind: null, anchor: null };
  function openPop(kind, anchor, html, opts) {
    opts = opts || {};
    pop.kind = kind; pop.anchor = anchor; pop.at = Date.now(); pop.el.className = 'ch-pop ' + (opts.cls || '');
    pop.el.innerHTML = html; pop.el.hidden = false;
    $$('[aria-expanded=true]', app).forEach(b => b.setAttribute('aria-expanded', 'false'));
    if (anchor && anchor.setAttribute) anchor.setAttribute('aria-expanded', 'true');
    const r = opts.rect || anchor.getBoundingClientRect(), w = pop.el.offsetWidth, h = pop.el.offsetHeight;
    const vw = innerWidth, vh = innerHeight;
    let x = opts.alignStart === false ? r.left : (HE ? r.right - w : r.left);
    if (opts.alignEnd) x = HE ? r.left : r.right - w;
    x = Math.max(8, Math.min(x, vw - w - 8));
    let y = opts.above || r.bottom + h + 6 > vh ? r.top - h - 6 : r.bottom + 6;
    if (y < 8) y = Math.min(vh - h - 8, r.bottom + 6);
    pop.el.style.left = x + 'px'; pop.el.style.top = Math.max(8, y) + 'px';
    pop.el.style.setProperty('--o', (y < r.top ? 'bottom ' : 'top ') + (HE ? 'right' : 'left'));
  }
  function closePop() {
    if (pop.el.hidden) return;
    pop.el.hidden = true; pop.kind = null;
    $$('[aria-expanded=true]', app).forEach(b => b.setAttribute('aria-expanded', 'false'));
    $$('.m.menu-open', app).forEach(m => m.classList.remove('menu-open'));
  }
  const mi = (act, icon, label, extra) => `<button type="button" class="ch-mi${extra && extra.bad ? ' bad' : ''}" data-act="${act}"${extra && extra.data ? ' ' + extra.data : ''}><i class="bi ${icon}"></i><span>${esc(label)}</span>${extra && extra.sw != null ? `<span class="sw${extra.sw ? ' on' : ''}"></span>` : ''}</button>`;

  // emoji
  const EMO = {
    smile: '😀 😃 😄 😁 😆 😅 🤣 😂 🙂 🙃 😉 😊 😇 🥰 😍 🤩 😘 😋 😛 😜 🤪 😝 🤗 🤭 🤫 🤔 🤐 🤨 😐 😑 😶 😏 😒 🙄 😬 😌 😔 😪 😴 😷 🤒 🤕 🤢 🥵 🥶 🥴 😵 🤯 🤠 🥳 😎 🤓 🧐 😕 😟 🙁 😮 😯 😲 😳 🥺 😦 😧 😨 😰 😥 😢 😭 😱 😖 😣 😞 😓 😩 😫 🥱 😤 😡 😠 🤬 😈 💀 🤡 👻 🤖',
    hand: '👍 👎 👌 🤌 ✌️ 🤞 🤟 🤘 🤙 👈 👉 👆 👇 ☝️ ✋ 🤚 🖐️ 🖖 👋 👏 🙌 👐 🤲 🤝 🙏 ✍️ 💪 🫡 🫶 👀 🧠',
    heart: '❤️ 🧡 💛 💚 💙 💜 🖤 🤍 🤎 💔 ❣️ 💕 💞 💓 💗 💖 💘 💝 💯 ✨ ⭐ 🌟 🔥 💥 🎉 🎊 🎈 🎁 🏆 🥇 🎯',
    work: '💻 🖥️ ⌨️ 🖱️ 🖨️ 📱 ☎️ 📞 🔌 🔋 💾 💿 🧮 📡 🛰️ 📶 🔒 🔓 🔑 🛡️ ⚙️ 🔧 🔨 🛠️ 🪛 🔩 🧰 🧲 📦 📫 📬 🏷️ 🧾 📋 📌 📍 📎 🖇️ 📏 📐 ✂️ 🗂️ 📁 📂 🗃️ 🗄️ 📅 📆 🗓️ 📈 📉 📊 📝 ✏️ 🖊️ 📄 📃 📑 🔍 🔎 💡 🚚 🚛 🏭 🏢 ⏰ ⏳ ⌛ ⏱️',
    food: '☕ 🍵 🥤 🧃 🍕 🍔 🌭 🥙 🌯 🥗 🍟 🍿 🧆 🥐 🥯 🍩 🍪 🎂 🍰 🧁 🍫 🍬 🍎 🍉 🍇 🍓 🍌 🍒 🍋',
    nat: '🌞 🌤️ ⛅ 🌧️ ⛈️ 🌈 ❄️ ☃️ 🌊 🌸 🌻 🌹 🌷 🌱 🌳 🍀 🐶 🐱 🦁 🐯 🐻 🐼 🐨 🐵 🦊 🐸 🐢 🦄 🐝 🦋',
    sym: '✅ ☑️ ✔️ ❌ ❎ ⚠️ 🚫 ⛔ ❓ ❗ ‼️ ⁉️ ➕ ➖ ✖️ 🔴 🟠 🟡 🟢 🔵 🟣 ⚫ ⚪ 🟥 🟩 🟦 ⬆️ ⬇️ ⬅️ ➡️ 🔁 🔄 🆗 🆕 🆒 🔝',
  };
  const EMO_TAB = { smile: '😀', hand: '👍', heart: '❤️', work: '💻', food: '☕', nat: '🌻', sym: '✅' };
  const recent = () => { try { return JSON.parse(store('chat.emo') || '[]'); } catch (e) { return []; } };
  function useEmo(e) { store('chat.emo', JSON.stringify([e].concat(recent().filter(x => x !== e)).slice(0, 24))); }
  function emojiHTML() {
    const r = recent();
    const sec = (id, name, list) => `<h6 id="emo-${id}">${esc(name)}</h6>` + list.map(e => `<button type="button" data-act="emo" data-e="${e}">${e}</button>`).join('');
    return `<div class="ch-emo-tabs">${(r.length ? `<button type="button" data-act="emo-tab" data-t="recent" title="${esc(t('e_recent'))}">🕘</button>` : '') + Object.keys(EMO).map(k => `<button type="button" data-act="emo-tab" data-t="${k}" title="${esc(t('e_cat_' + k))}">${EMO_TAB[k]}</button>`).join('')}</div>` +
      `<div class="ch-emo-grid">${(r.length ? sec('recent', t('e_recent'), r) : '') + Object.keys(EMO).map(k => sec(k, t('e_cat_' + k), EMO[k].split(' '))).join('')}</div>`;
  }
  let emoTarget = null;   // null = composer, a message = reaction
  function openEmoji(anchor, msg) {
    emoTarget = msg || null;
    openPop('emoji', anchor, emojiHTML(), { cls: 'ch-emo', above: !msg });
  }

  // tags (@)
  let tagState = null;
  function tagCheck() {
    const c = S.convs[S.active]; if (!c) return;
    const before = input.value.slice(0, input.selectionStart);
    const m = /(^|\s)@([^\s@<>]{0,30})$/.exec(before);
    if (!m) { if (pop.kind === 'tag') closePop(); return; }
    const q = m[2].toLowerCase();
    const ids = c.members.filter(u => u !== S.me && S.users[u] && S.users[u].name.toLowerCase().includes(q)).slice(0, 8);
    if (!ids.length) { if (pop.kind === 'tag') closePop(); return; }
    tagState = { start: input.selectionStart - m[2].length - 1, end: input.selectionStart, ids, i: 0 };
    drawTags();
  }
  function drawTags() {
    const html = tagState.ids.map((u, i) => `<button type="button" class="ch-mi${i === tagState.i ? ' is-act' : ''}" data-act="tag" data-uid="${u}">${avUser(u, 'av-sm', true)}<span>${esc(realName(u))}</span><small>${esc(t('r_' + (S.users[u] || {}).role))}</small></button>`).join('');
    openPop('tag', $('.ch-field'), html, { cls: 'ch-tagl', above: true });
  }
  function tagMove(d) { tagState.i = (tagState.i + d + tagState.ids.length) % tagState.ids.length; drawTags(); }
  function tagPick(u) {
    u = u || tagState.ids[tagState.i];
    const name = realName(u);
    input.setRangeText('@' + name + ' ', tagState.start, tagState.end, 'end');
    if (!S.compMen.some(x => x.uid === u)) S.compMen.push({ uid: u, name });
    closePop(); input.focus(); input.dispatchEvent(new Event('input'));
  }

  /* ── message menu ──────────────────────────────────────────────────── */
  const msgOf = el => { const row = el.closest('.m'); if (!row) return null; const st = storeOf(S.active); return st.byId.get(row.dataset.id) || null; };
  function msgMenu(m, anchor, rect) {
    const c = S.convs[m.conv], mine = m.sid === S.me, mb = S.mine[m.conv] || {};
    const canPin = c.kind === 'direct' || (c.admins || []).includes(S.me);
    const quick = ['👍', '❤️', '😂', '😮', '😢', '🙏'];
    let h = '';
    if (mb.active) h += `<div class="ch-qr">${quick.map(e => `<button type="button" data-act="react" data-e="${e}" class="${(m.rx[e] || []).includes(S.me) ? 'me' : ''}">${e}</button>`).join('')}<button type="button" class="plus" data-act="react-more" aria-label="${esc(t('emoji'))}"><i class="bi bi-plus-lg"></i></button></div>`;
    if (mb.active) h += mi('reply', 'bi-reply', t('reply'));
    if (m.text) h += mi('copy', 'bi-copy', t('copy'));
    h += mi('forward', 'bi-forward', t('forward'));
    h += mi('star', m.star ? 'bi-star-fill' : 'bi-star', t(m.star ? 'unstar' : 'star'));
    if (canPin && mb.active) h += mi('pin', 'bi-pin-angle', t(c.pin === m.id ? 'unpin' : 'pin'));
    if (c.kind === 'group' && !mine) h += mi('private', 'bi-person', t('private_reply', { n: realName(m.sid) }));
    if (m.att.length === 1) h += mi('download', 'bi-download', t('download'));
    if (mine && editable(m)) h += mi('edit', 'bi-pencil', t('edit'));
    if (mine) h += mi('info', 'bi-info-circle', t('msg_info'));
    if (mine && Date.now() - new Date(m.at) < (S.limits.del_hours || 48) * 3600000) h += '<div class="ch-sep"></div>' + mi('delete', 'bi-trash3', t('delete'), { bad: true });
    pop.msg = m;
    const row = msgsEl.querySelector(`[data-id="${CSS.escape(m.id)}"]`); if (row) row.classList.add('menu-open');
    openPop('msg', anchor, h, { rect, alignEnd: mine });
  }
  async function react(m, e) {
    closePop();
    if (!m || m._pend) return;
    useEmo(e);
    // show it at once; the server answer replaces it
    const rx = {}; let had = false;
    for (const k in m.rx) { const us = m.rx[k].filter(u => u !== S.me); if (m.rx[k].includes(S.me) && k === e) had = true; if (us.length) rx[k] = us; }
    if (!had) (rx[e] = rx[e] || []).push(S.me);
    m.rx = rx; draw();
    try { const d = await api('msg/' + m.id + '/react', { emoji: e }); takeMessages([d.message]); draw(); } catch (er) { toast(errText(er)); }
  }
  async function msgAction(act, m) {
    closePop();
    if (act === 'reply') startReply(m);
    else if (act === 'copy') { try { await navigator.clipboard.writeText(plain(m.text)); toast(t('copied')); } catch (e) { const ta = document.createElement('textarea'); ta.value = plain(m.text); document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove(); toast(t('copied')); } }
    else if (act === 'forward') forwardDlg([m]);
    else if (act === 'star') { try { const d = await api('msg/' + m.id + '/star', {}); takeMessages([d.message]); draw(); } catch (e) { toast(errText(e)); } }
    else if (act === 'pin') { try { await api('msg/' + m.id + '/pin', {}); const c = S.convs[m.conv]; c.pin = c.pin === m.id ? null : m.id; draw(); } catch (e) { toast(errText(e)); } }
    else if (act === 'private') dm(m.sid);
    else if (act === 'download') { const a = m.att[0]; download(a.id, a.name); }
    else if (act === 'edit') startEdit(m);
    else if (act === 'info') infoDlg(m);
    else if (act === 'delete') {
      if (!await confirmDlg(t('del_q'), t('del_t'), t('del_ok'), true)) return;
      try { const d = await api('msg/' + m.id + '/delete', {}); takeMessages([d.message]); draw(); } catch (e) { toast(errText(e)); }
    }
  }
  function download(id, name) { const a = document.createElement('a'); a.href = BASE + 'file/' + id + '?dl=1'; a.download = name || ''; document.body.appendChild(a); a.click(); a.remove(); }

  /* ── dialogs ───────────────────────────────────────────────────────── */
  const modal = $('#chModal');
  let modalClose = null;
  function openModal(html, opts) {
    opts = opts || {};
    modal.className = 'ch-modal' + (opts.dark ? ' dark' : ''); modal.innerHTML = html; modal.hidden = false;
    modalClose = opts.onClose || null;
    const f = modal.querySelector('[autofocus]') || modal.querySelector('input, button.ch-btn-pri');
    if (f) setTimeout(() => f.focus(), 30);
  }
  function closeModal() { if (modal.hidden) return; modal.hidden = true; modal.innerHTML = ''; const f = modalClose; modalClose = null; if (f) f(); }
  modal.addEventListener('click', e => { if (e.target === modal) closeModal(); });
  function confirmDlg(title, text, ok, bad) {
    return new Promise(res => {
      openModal(`<div class="ch-dlg" role="dialog" aria-modal="true"><div class="ch-dlg-h">${esc(title)}</div><div class="ch-dlg-b">${esc(text)}</div><div class="ch-dlg-f"><button type="button" class="ch-btn" data-r="0">${esc(t('cancel'))}</button><button type="button" class="ch-btn ${bad ? 'ch-btn-bad' : 'ch-btn-pri'}" data-r="1" autofocus>${esc(ok)}</button></div></div>`, { onClose: () => res(false) });
      $$('[data-r]', modal).forEach(b => b.addEventListener('click', () => { modalClose = null; closeModal(); res(b.dataset.r === '1'); }));
    });
  }
  function promptDlg(title, value, opts) {
    opts = opts || {};
    return new Promise(res => {
      const field = opts.area ? `<textarea class="ch-in" maxlength="${opts.max || 400}" rows="4" dir="auto" autofocus>${esc(value || '')}</textarea>` : `<input class="ch-in" maxlength="${opts.max || 80}" value="${esc(value || '')}" dir="auto" autofocus>`;
      openModal(`<div class="ch-dlg" role="dialog" aria-modal="true"><div class="ch-dlg-h">${esc(title)}</div><div class="ch-dlg-b">${field}</div><div class="ch-dlg-f"><button type="button" class="ch-btn" data-r="0">${esc(t('cancel'))}</button><button type="button" class="ch-btn ch-btn-pri" data-r="1">${esc(t('save'))}</button></div></div>`, { onClose: () => res(null) });
      const f = modal.querySelector('.ch-in');
      const done = ok => { const v = f.value.trim(); modalClose = null; closeModal(); res(ok ? v : null); };
      $$('[data-r]', modal).forEach(b => b.addEventListener('click', () => done(b.dataset.r === '1')));
      f.addEventListener('keydown', e => { if (e.key === 'Enter' && !opts.area) { e.preventDefault(); done(true); } });
    });
  }
  async function infoDlg(m) {
    let d;
    try { d = await api('msg/' + m.id + '/info'); } catch (e) { toast(errText(e)); return; }
    const sec = (h, ids, tk) => ids.length ? `<h4 style="font-size:.85rem;color:var(--mut);margin:14px 0 6px;display:flex;gap:6px;align-items:center">${tk}${esc(h)}</h4>` + ids.map(u => `<div class="ch-row-u" style="cursor:default">${avUser(u, 'av-sm')}<span class="t"><b>${esc(realName(u))}</b></span></div>`).join('') : '';
    openModal(`<div class="ch-dlg" role="dialog" aria-modal="true"><div class="ch-dlg-h">${esc(t('msg_info'))}<button type="button" class="ch-ib" data-act="modal-x"><i class="bi bi-x-lg"></i></button></div><div class="ch-dlg-b" style="color:inherit">` +
      `<div style="background:var(--wall);border-radius:12px;padding:14px;margin-bottom:6px"><div class="m out"><div class="m-row" style="max-width:100%"><div class="bub"><span class="txt" dir="auto">${m.text ? fmt(m.text) : esc(m.att.map(a => a.name).join(', '))}</span></div></div></div></div>` +
      sec(t('read_by'), d.read, TK2('read')) + sec(t('delivered_to'), d.delivered, TK2('')) + sec(t('pending_to'), d.pending, TK1) + '</div></div>');
  }
  function forwardDlg(msgs) {
    const convs = Object.values(S.convs).filter(c => (S.mine[c.id] || {}).active).sort((a, b) => String(b.last_at).localeCompare(String(a.last_at)));
    const sel = new Set();
    const rows = q => convs.filter(c => !q || convName(c).toLowerCase().includes(q.toLowerCase())).map(c => `<button type="button" class="ch-row-u${sel.has(c.id) ? ' on' : ''}" data-conv="${c.id}">${avConv(c, 'av-sm')}<span class="t"><b dir="auto">${esc(convName(c))}</b></span><span class="chk"><i class="bi bi-check-lg"></i></span></button>`).join('');
    openModal(`<div class="ch-dlg wide" role="dialog" aria-modal="true"><div class="ch-dlg-h">${esc(t('fwd_h'))}<button type="button" class="ch-ib" data-act="modal-x"><i class="bi bi-x-lg"></i></button></div><div class="ch-dsearch" style="border:0;padding:4px 22px 8px"><input type="search" placeholder="${esc(t('search_people'))}" autofocus></div><div class="ch-dlg-b" style="padding:0 12px;color:inherit" id="fwdList">${rows('')}</div><div class="ch-dlg-f"><button type="button" class="ch-btn ch-btn-pri" id="fwdGo" disabled><i class="bi bi-forward-fill"></i>${esc(t('fwd_send'))}</button></div></div>`);
    const list = $('#fwdList', modal), go = $('#fwdGo', modal), q = $('input', modal);
    q.addEventListener('input', () => { list.innerHTML = rows(q.value); });
    list.addEventListener('click', e => { const b = e.target.closest('[data-conv]'); if (!b) return; const id = b.dataset.conv; if (sel.has(id)) sel.delete(id); else if (sel.size < 5) sel.add(id); b.classList.toggle('on', sel.has(id)); go.disabled = !sel.size; });
    go.addEventListener('click', async () => {
      go.disabled = true;
      try { await api('forward', { msg_ids: msgs.map(m => m.id), conv_ids: [...sel] }); closeModal(); toast(t('fwd_done')); poll(); if (sel.size === 1) openConv([...sel][0]); } catch (e) { go.disabled = false; toast(errText(e)); }
    });
  }
  function refDlg() {
    openModal(`<div class="ch-dlg wide" role="dialog" aria-modal="true"><div class="ch-dlg-h"><i class="bi bi-link-45deg" style="color:var(--act)"></i>${esc(t('ref_h'))}<button type="button" class="ch-ib" data-act="modal-x"><i class="bi bi-x-lg"></i></button></div><div class="ch-dsearch" style="border:0;padding:4px 22px 8px"><input type="search" placeholder="${esc(t('ref_ph'))}" autofocus></div><div class="ch-dlg-b" style="padding:0 12px 12px;color:inherit;min-height:220px" id="refList"></div></div>`);
    const q = $('input', modal), list = $('#refList', modal);
    let tm = null, n = 0;
    const run = async () => {
      const my = ++n;
      try {
        const d = await api('refsearch?q=' + encodeURIComponent(q.value.trim()));
        if (my !== n) return;
        list.innerHTML = d.results.length ? d.results.map(r => `<button type="button" class="ch-row-u" data-path="${esc(r.url)}" data-title="${esc(r.title)}"><span class="av av-sm" style="--c:#0C1D2D;color:${r.type === 'estimates' ? '#E39B70' : '#7CC4DC'}"><i class="bi ${REF_ICON[r.type]}"></i></span><span class="t"><b dir="auto">${esc(r.title)}</b><small dir="auto">${esc(t('ref_' + r.type))}${r.sub ? ' · ' + esc(r.sub) : ''}</small></span></button>`).join('') : `<div class="ch-list-empty">${esc(t('no_results'))}</div>`;
      } catch (e) {}
    };
    q.addEventListener('input', () => { clearTimeout(tm); tm = setTimeout(run, 200); });
    list.addEventListener('click', e => {
      const b = e.target.closest('[data-path]'); if (!b) return;
      const label = b.dataset.title.replace(/[<>|\n]/g, ' ').trim().slice(0, 80) || '…';
      S.compRefs.push({ path: b.dataset.path, label });
      closeModal();
      const pre = input.value && !/\s$/.test(input.value.slice(0, input.selectionStart)) ? ' ' : '';
      insertAtCaret(pre + '#' + label + ' ');
    });
    run();
  }

  /* pictures and PDF viewer */
  function lightbox(fileId) {
    const st = storeOf(S.active);
    const all = [];
    st.list.forEach(m => { if (!m.del) m.att.forEach(a => { if (a.kind === 'image' && a.id) all.push({ a, m }); }); });
    let i = Math.max(0, all.findIndex(x => x.a.id === fileId));
    if (!all.length) return;
    const paint = () => {
      const { a, m } = all[i];
      openModal(`<div class="ch-light" role="dialog" aria-modal="true"><div class="ch-light-h">${avUser(m.sid, 'av-sm')}<div class="who"><b>${esc(nameOf(m.sid))}</b><small>${esc(dayLabel(m.at))} ${hm(m.at)}</small></div><button type="button" class="ch-ib" data-lb="goto" title="${esc(t('goto_msg'))}"><i class="bi bi-chat-square-text"></i></button><button type="button" class="ch-ib" data-lb="dl" title="${esc(t('download'))}"><i class="bi bi-download"></i></button><button type="button" class="ch-ib" data-act="modal-x" title="${esc(t('close'))}"><i class="bi bi-x-lg"></i></button></div>` +
        `<div class="ch-light-img">${i > 0 ? `<button type="button" class="nav prev" data-lb="prev"><i class="bi bi-chevron-${HE ? 'right' : 'left'}"></i></button>` : ''}<img src="${BASE}file/${a.id}" alt="${esc(a.name)}">${i < all.length - 1 ? `<button type="button" class="nav next" data-lb="next"><i class="bi bi-chevron-${HE ? 'left' : 'right'}"></i></button>` : ''}${m.text ? `<div class="ch-light-cap" dir="auto">${esc(plain(m.text))}</div>` : ''}</div>` +
        `<div class="ch-light-strip">${all.map((x, j) => `<button type="button" data-lb="go" data-j="${j}" class="${j === i ? 'on' : ''}"><img src="${BASE}file/${x.a.id}${x.a.thumb ? '?thumb=1' : ''}" alt="" loading="lazy"></button>`).join('')}</div></div>`, { dark: true, onClose: () => { lbKeys = null; modal.onclick = null; } });
      const on = $('.ch-light-strip .on', modal); if (on) on.scrollIntoView({ inline: 'center', block: 'nearest' });
    };
    paint();
    lbKeys = e => {
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { const fwd = (e.key === 'ArrowLeft') === HE; const j = i + (fwd ? 1 : -1); if (j >= 0 && j < all.length) { i = j; paint(); } }
    };
    modal.onclick = e => {
      const b = e.target.closest('[data-lb]'); if (!b) return;
      const k = b.dataset.lb;
      if (k === 'prev' && i > 0) { i--; paint(); } else if (k === 'next' && i < all.length - 1) { i++; paint(); }
      else if (k === 'go') { i = +b.dataset.j; paint(); }
      else if (k === 'dl') download(all[i].a.id, all[i].a.name);
      else if (k === 'goto') { const m = all[i].m; closeModal(); jumpTo(m.id, m.seq); }
    };
  }
  let lbKeys = null;
  function pdfView(id, name) {
    openModal(`<div class="ch-pdf" role="dialog" aria-modal="true"><div class="ch-light-h" style="color:#fff"><span style="width:30px;height:36px;display:grid;place-items:center;background:#C0392B;color:#fff;font-size:.6rem;font-weight:700;border-radius:4px;flex:none">PDF</span><div class="who"><b>${fname(name)}</b></div><button type="button" class="ch-ib" data-pdf="new" title="${esc(t('open'))}"><i class="bi bi-box-arrow-up-${HE ? 'left' : 'right'}"></i></button><button type="button" class="ch-ib" data-pdf="dl" title="${esc(t('download'))}"><i class="bi bi-download"></i></button><button type="button" class="ch-ib" data-act="modal-x" title="${esc(t('close'))}"><i class="bi bi-x-lg"></i></button></div><iframe src="${BASE}file/${id}" title="${esc(name)}"></iframe></div>`, { dark: true });
    modal.onclick = e => { const b = e.target.closest('[data-pdf]'); if (!b) return; if (b.dataset.pdf === 'dl') download(id, name); else window.open(BASE + 'file/' + id, '_blank', 'noopener'); };
    modalClose = () => { modal.onclick = null; };
  }

  /* ── side drawer ───────────────────────────────────────────────────── */
  const drawer = $('#chDrawer');
  let drawerView = null;
  function openDrawer(view) {
    drawerView = view; drawer.hidden = false; drawer._h = null; view.render();
    const f = drawer.querySelector('[autofocus]'); if (f) setTimeout(() => f.focus(), 40);
  }
  function closeDrawer() { drawer.hidden = true; drawer.innerHTML = ''; drawer._h = null; drawerView = null; $$('[data-act=info]', app).forEach(b => b.classList.remove('on')); }
  function closeDrawerIfOther() { if (drawerView && drawerView.conv && drawerView.conv !== S.active) closeDrawer(); }
  const dHead = (title, back) => `<div class="ch-dh"><button type="button" class="ch-ib" data-act="${back ? 'd-back' : 'd-x'}" aria-label="${esc(t(back ? 'back' : 'close'))}"><i class="bi ${back ? (HE ? 'bi-arrow-right' : 'bi-arrow-left') : 'bi-x-lg'}"></i></button><h3>${esc(title)}</h3></div>`;
  function setDrawer(html) {
    if (drawer._h === html) return;
    drawer._h = html;
    const db = drawer.querySelector('.ch-db'), top = db ? db.scrollTop : 0;
    drawer.innerHTML = html;
    const nb = drawer.querySelector('.ch-db'); if (nb) nb.scrollTop = top;
  }
  function peoplePicker(opts) {
    // opts: title, exclude:Set, multi, onDone(ids), back, btn
    const sel = new Set(opts.preset || []);
    let q = '';
    const v = {
      render() {
        const list = Object.values(S.users).filter(u => u.id !== S.me && !(opts.exclude || new Set()).has(u.id) && (!q || u.name.toLowerCase().includes(q.toLowerCase()))).sort((a, b) => a.name.localeCompare(b.name, HE ? 'he' : 'en'));
        const top = opts.top || '';
        setDrawer(dHead(opts.title, opts.back) +
          (opts.multi ? `<div class="ch-chips">${[...sel].map(u => `<button type="button" class="ch-chip" data-pick="${u}">${avUser(u, 'av-xs')}${esc(realName(u))}<i class="bi bi-x"></i></button>`).join('')}</div>` : '') +
          `<div class="ch-dsearch"><input type="search" placeholder="${esc(t('search_people'))}" value="${esc(q)}" autofocus></div>` +
          `<div class="ch-db" style="padding:6px 8px">${q ? '' : top}${list.map(u => `<button type="button" class="ch-row-u${sel.has(u.id) ? ' on' : ''}" data-pick="${u.id}">${avUser(u.id, '', true)}<span class="t"><b>${esc(u.name)}</b><small>${esc(isOn(u.id) ? t('online') : t('r_' + u.role))}</small></span>${opts.multi ? '<span class="chk"><i class="bi bi-check-lg"></i></span>' : ''}</button>`).join('') || `<div class="ch-list-empty">${esc(t('no_results'))}</div>`}</div>` +
          (opts.multi ? `<div class="ch-dfoot"><button type="button" class="ch-btn ch-btn-pri" data-d="done"${sel.size ? '' : ' disabled'}>${esc(opts.btn || t('next'))}<i class="bi bi-arrow-${HE ? 'left' : 'right'}"></i></button></div>` : ''));
        const inp = drawer.querySelector('.ch-dsearch input');
        inp.addEventListener('input', () => { q = inp.value; const pos = inp.selectionStart; v.render(); const ni = drawer.querySelector('.ch-dsearch input'); ni.focus(); ni.setSelectionRange(pos, pos); });
      },
      click(e) {
        const p = e.target.closest('[data-pick]');
        if (p) { const u = p.dataset.pick; if (!opts.multi) { opts.onDone([u]); return true; } if (sel.has(u)) sel.delete(u); else sel.add(u); v.render(); return true; }
        if (e.target.closest('[data-d=done]')) { opts.onDone([...sel]); return true; }
        if (e.target.closest('[data-act=d-back]') && opts.onBack) { opts.onBack([...sel]); return true; }
        if (opts.extraClick) return opts.extraClick(e);
        return false;
      },
    };
    return v;
  }
  function newChatView() {
    return peoplePicker({
      title: t('new_chat'),
      top: `<button type="button" class="ch-row-u" data-d="group"><span class="ic-new"><i class="bi bi-people-fill"></i></span><span class="t"><b>${esc(t('new_group'))}</b></span></button><div class="ch-sec">${esc(t('people'))}</div>`,
      onDone: ids => { closeDrawer(); dm(ids[0]); },
      extraClick: e => { if (e.target.closest('[data-d=group]')) { openDrawer(newGroupView()); return true; } return false; },
    });
  }
  function newGroupView(preset) {
    return peoplePicker({
      title: t('choose_members'), multi: true, preset, back: true, btn: t('next'),
      onBack: () => openDrawer(newChatView()),
      onDone: ids => openDrawer(groupDetailsView(ids)),
    });
  }
  async function photoFromFile(file) {
    const url = URL.createObjectURL(file);
    try {
      const img = await loadImg(url), s = Math.min(img.naturalWidth, img.naturalHeight), k = 320;
      const cv = document.createElement('canvas'); cv.width = k; cv.height = k;
      cv.getContext('2d').drawImage(img, (img.naturalWidth - s) / 2, (img.naturalHeight - s) / 2, s, s, 0, 0, k, k);
      return cv.toDataURL('image/jpeg', 0.86);
    } finally { URL.revokeObjectURL(url); }
  }
  function pickPhoto() {
    return new Promise(res => {
      const f = document.createElement('input'); f.type = 'file'; f.accept = 'image/png,image/jpeg,image/webp';
      f.onchange = async () => { if (f.files[0]) { try { res(await photoFromFile(f.files[0])); } catch (e) { toast(t('e_photo')); res(null); } } else res(null); };
      f.click();
    });
  }
  function groupDetailsView(ids) {
    let photo = null, name = '', desc = '';
    const v = {
      render() {
        setDrawer(dHead(t('new_group'), true) + `<div class="ch-db"><div class="ch-prof"><button type="button" class="ph-btn" data-d="photo" title="${esc(t('group_photo'))}">${photo ? `<span class="av av-xl"><img src="${photo}" alt=""></span>` : `<span class="av av-xl grp" style="--c:#16536A"><i class="bi bi-camera"></i></span>`}</button></div>` +
          `<div style="padding:0 22px 18px"><label class="ch-lbl" for="gName">${esc(t('group_name'))}</label><input id="gName" class="ch-in" maxlength="80" value="${esc(name)}" dir="auto" autofocus>` +
          `<label class="ch-lbl" for="gDesc">${esc(t('group_desc'))}</label><textarea id="gDesc" class="ch-in" maxlength="400" rows="3" dir="auto">${esc(desc)}</textarea>` +
          `<label class="ch-lbl">${esc(t('members', { n: ids.length + 1 }))}</label><div class="ch-chips" style="padding:0;border:0">${ids.map(u => `<span class="ch-chip" style="cursor:default">${avUser(u, 'av-xs')}${esc(realName(u))}</span>`).join('')}</div></div></div>` +
          `<div class="ch-dfoot"><button type="button" class="ch-btn ch-btn-pri" data-d="create"${name.trim() ? '' : ' disabled'}><i class="bi bi-check-lg"></i>${esc(t('create'))}</button></div>`);
        const n = $('#gName', drawer), d = $('#gDesc', drawer);
        n.addEventListener('input', () => { name = n.value; drawer.querySelector('[data-d=create]').disabled = !name.trim(); });
        n.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); if (name.trim()) v.create(); } });
        d.addEventListener('input', () => { desc = d.value; });
      },
      async create() {
        const btn = drawer.querySelector('[data-d=create]'); btn.disabled = true;
        try { const r = await api('groups', { name: name.trim(), desc, members: ids, photo }); closeDrawer(); await bootstrap(); openConv(r.conv.id); }
        catch (e) { btn.disabled = false; toast(errText(e)); }
      },
      async click(e) {
        if (e.target.closest('[data-act=d-back]')) { openDrawer(newGroupView(ids)); return true; }
        if (e.target.closest('[data-d=photo]')) { const p = await pickPhoto(); if (p) { photo = p; v.render(); } return true; }
        if (e.target.closest('[data-d=create]')) { v.create(); return true; }
        return false;
      },
    };
    return v;
  }
  function infoView(cid) {
    let media = null;
    const v = {
      conv: cid, live: true,
      render() {
        const c = S.convs[cid]; if (!c) { closeDrawer(); return; }
        const mb = S.mine[cid] || {}, admin = (c.admins || []).includes(S.me) && mb.active;
        if (!media) { media = []; api('media?conv=' + cid + '&kind=media').then(d => { media = d.messages; if (drawerView === v) v.render(); }).catch(() => {}); }
        const imgs = []; media.forEach(m => m.att.forEach(a => { if (a.kind === 'image') imgs.push(a); }));
        let h = dHead(t('info')) + '<div class="ch-db">';
        if (c.kind === 'direct') {
          const o = otherOf(c), u = S.users[o] || {};
          h += `<div class="ch-prof"><button type="button" class="ph-btn" data-d="noop" style="cursor:default">${avUser(o, 'av-xl')}</button><h3>${esc(realName(o))}</h3><p>${esc(isOn(o) ? t('online') : seenText(S.presence[o] && S.presence[o].seen))}</p></div>`;
          h += `<div class="ch-dsec"><h4>${esc(t('role'))}</h4><div>${esc(t('r_' + u.role))}</div></div>`;
        } else {
          h += `<div class="ch-prof">${admin ? `<button type="button" class="ph-btn" data-d="photo" title="${esc(t('group_photo'))}">${avConv(c, 'av-xl')}</button>` : avConv(c, 'av-xl')}<h3><span dir="auto">${esc(c.name)}</span>${admin ? `<button type="button" class="ch-edit" data-d="rename" aria-label="${esc(t('edit'))}"><i class="bi bi-pencil"></i></button>` : ''}</h3><p>${esc(t('members', { n: c.members.length }))}</p></div>`;
          h += `<div class="ch-dsec"><h4>${esc(t('group_desc').replace(/\s*\(.*\)/, ''))}${admin ? `<button type="button" data-d="desc">${esc(t('edit'))}</button>` : ''}</h4><div class="ch-desc${c.desc ? '' : ' empty'}" dir="auto">${esc(c.desc || (admin ? t('add_desc') : t('none_yet')))}</div><div style="font-size:.8rem;color:var(--meta);margin-top:10px">${esc(t(c.by === S.me ? 'created_me' : 'created_by', { n: realName(c.by), d: c.created ? fShort.format(new Date(c.created)) : '' }))}</div></div>`;
        }
        h += `<div class="ch-dsec"><h4>${esc(t('media'))}<button type="button" data-d="media">${esc(t('all'))} <i class="bi bi-chevron-${HE ? 'left' : 'right'}"></i></button></h4>${imgs.length ? `<div class="ch-grid3">${imgs.slice(0, 6).map(a => `<button type="button" data-act="img" data-file="${a.id}"><img src="${BASE}file/${a.id}${a.thumb ? '?thumb=1' : ''}" alt="" loading="lazy"></button>`).join('')}</div>` : `<div style="color:var(--meta);font-size:.9rem">${esc(t('none_yet'))}</div>`}</div>`;
        h += `<div class="ch-dsec" style="padding:6px 0">` +
          `<button type="button" class="ch-act" data-d="mute" role="switch" aria-checked="${!!mb.muted}"><i class="bi ${mb.muted ? 'bi-bell-slash' : 'bi-bell'}"></i><span>${esc(t('mute'))}</span><span class="sw${mb.muted ? ' on' : ''}"></span></button>` +
          `<button type="button" class="ch-act" data-d="starred"><i class="bi bi-star"></i><span>${esc(t('star_h'))}</span></button>` +
          `<button type="button" class="ch-act" data-act="conv-search"><i class="bi bi-search"></i><span>${esc(t('search_in'))}</span></button></div>`;
        if (c.kind === 'group') {
          const mem = [...c.members].sort((a, b) => (b === S.me) - (a === S.me) || ((c.admins || []).includes(b) - (c.admins || []).includes(a)) || realName(a).localeCompare(realName(b), 'he'));
          h += `<div class="ch-dsec" style="padding-inline:8px"><h4 style="padding-inline:12px">${esc(t('members', { n: c.members.length }))}</h4>` +
            (admin ? `<button type="button" class="ch-row-u" data-d="add"><span class="ic-new"><i class="bi bi-person-plus-fill"></i></span><span class="t"><b>${esc(t('add_members'))}</b></span></button>` : '') +
            mem.map(u => `<button type="button" class="ch-row-u" data-d="member" data-uid="${u}">${avUser(u, '', true)}<span class="t"><b>${esc(u === S.me ? t('you') : realName(u))}</b><small>${esc(isOn(u) ? t('online') : t('r_' + (S.users[u] || {}).role))}</small></span>${(c.admins || []).includes(u) ? `<span class="tag">${esc(t('admin'))}</span>` : ''}</button>`).join('') + '</div>';
          h += `<div class="ch-dsec" style="padding:6px 0">${mb.active ? `<button type="button" class="ch-act bad" data-d="leave"><i class="bi bi-box-arrow-${HE ? 'left' : 'right'}"></i><span>${esc(t('leave'))}</span></button>` : `<button type="button" class="ch-act bad" data-d="hide"><i class="bi bi-trash3"></i><span>${esc(t('hide_chat'))}</span></button>`}</div>`;
        } else {
          const common = Object.values(S.convs).filter(g => g.kind === 'group' && g.members.includes(S.me) && g.members.includes(otherOf(c)));
          if (common.length) h += `<div class="ch-dsec" style="padding-inline:8px"><h4 style="padding-inline:12px">${esc(t('common_groups'))}</h4>${common.map(g => `<button type="button" class="ch-row-u" data-act="open" data-conv="${g.id}">${avConv(g, 'av-sm')}<span class="t"><b dir="auto">${esc(g.name)}</b><small>${esc(g.members.map(realName).join(', '))}</small></span></button>`).join('')}</div>`;
        }
        setDrawer(h + '</div>');
      },
      async click(e) {
        const c = S.convs[cid], b = e.target.closest('[data-d]'); if (!b) return false;
        const k = b.dataset.d, mb = S.mine[cid] || {};
        if (k === 'mute') { await prefs(cid, { muted: !mb.muted }); }
        else if (k === 'starred') openDrawer(starredView(cid));
        else if (k === 'media') openDrawer(mediaView(cid));
        else if (k === 'rename') { const n = await promptDlg(t('group_name'), c.name, { max: 80 }); if (n) { try { const r = await api('groups/' + cid, { name: n }); takeConvs([r.conv]); draw(); } catch (er) { toast(errText(er)); } } }
        else if (k === 'desc') { const n = await promptDlg(t('group_desc'), c.desc, { area: true, max: 400 }); if (n !== null) { try { const r = await api('groups/' + cid, { desc: n }); takeConvs([r.conv]); draw(); } catch (er) { toast(errText(er)); } } }
        else if (k === 'photo') { const p = await pickPhoto(); if (p) { try { const r = await api('groups/' + cid, { photo: p }); takeConvs([r.conv]); draw(); } catch (er) { toast(errText(er)); } } }
        else if (k === 'add') openDrawer(addMembersView(cid));
        else if (k === 'member') memberMenu(c, b.dataset.uid, b);
        else if (k === 'leave') { if (await confirmDlg(t('leave_q'), t('leave_t'), t('leave'), true)) { try { await api('groups/' + cid + '/leave', {}); await bootstrap(); draw(); } catch (er) { toast(errText(er)); } } }
        else if (k === 'hide') { try { await api('conv/' + cid + '/hide', {}); closeDrawer(); goList(); await bootstrap(); draw(); } catch (er) { toast(errText(er)); } }
        return true;
      },
    };
    return v;
  }
  function memberMenu(c, u, anchor) {
    if (u === S.me) return;
    const admin = (c.admins || []).includes(S.me) && (S.mine[c.id] || {}).active, isAdm = (c.admins || []).includes(u);
    let h = mi('dm-user', 'bi-chat', t('send_msg'), { data: `data-uid="${u}"` });
    if (admin) h += mi(isAdm ? 'unadmin' : 'admin', 'bi-shield-check', t(isAdm ? 'unmake_admin' : 'make_admin'), { data: `data-uid="${u}"` }) + mi('kick', 'bi-person-dash', t('remove'), { bad: true, data: `data-uid="${u}"` });
    pop.conv = c.id;
    openPop('member', anchor, h);
  }
  function addMembersView(cid) {
    const c = S.convs[cid];
    return peoplePicker({
      title: t('add_members'), multi: true, back: true, exclude: new Set(c.members), btn: t('add_members'),
      onBack: () => openDrawer(infoView(cid)),
      onDone: async ids => { try { const r = await api('groups/' + cid + '/members', { add: ids }); takeConvs([r.conv]); openDrawer(infoView(cid)); poll(); } catch (e) { toast(errText(e)); } },
    });
  }
  function mediaView(cid) {
    let tab = 'media'; const data = {};
    const v = {
      conv: cid,
      render() {
        if (!data[tab]) { data[tab] = 'loading'; api('media?conv=' + cid + '&kind=' + tab).then(d => { data[tab] = d.messages; if (drawerView === v) v.render(); }).catch(() => { data[tab] = []; }); }
        const list = Array.isArray(data[tab]) ? data[tab] : [];
        let body = '';
        if (data[tab] === 'loading') body = '<div class="ch-skel"></div><div class="ch-skel"></div>';
        else if (!list.length) body = `<div class="ch-list-empty"><i class="bi bi-images"></i>${esc(t('none_yet'))}</div>`;
        else if (tab === 'media') { const imgs = []; list.forEach(m => m.att.forEach(a => { if (a.kind === 'image') imgs.push(a); })); body = `<div class="ch-grid3" style="padding:10px">${imgs.map(a => `<button type="button" data-act="img" data-file="${a.id}"><img src="${BASE}file/${a.id}${a.thumb ? '?thumb=1' : ''}" alt="" loading="lazy"></button>`).join('')}</div>`; }
        else if (tab === 'docs') { body = '<div style="padding:8px">' + list.map(m => m.att.filter(a => a.kind !== 'image').map(a => `<button type="button" class="ch-docrow" data-act="doc" data-file="${a.id}" data-kind="${a.kind}" data-name="${esc(a.name)}"><span class="doc-ic" style="background:${{ pdf: '#C0392B', word: '#2B579A', excel: '#217346', ppt: '#C4501F' }[a.kind] || '#55687A'}">${KIND_LABEL[a.kind]}</span><span class="t"><b>${fname(a.name)}</b><small><bdi>${size(a.size)}</bdi> · ${esc(nameOf(m.sid))} · ${esc(fShort.format(new Date(m.at)))}</small></span></button>`).join('')).join('') + '</div>'; }
        else body = '<div class="ch-starred">' + list.map(m => hitHTML(m, '')).join('') + '</div>';
        setDrawer(dHead(t('media'), true) + `<div class="ch-db"><div class="ch-tabs">${['media', 'docs', 'links'].map(k => `<button type="button" data-tab="${k}" class="${tab === k ? 'on' : ''}">${esc(t(k + '_t'))}</button>`).join('')}</div>${body}</div>`);
      },
      click(e) {
        const b = e.target.closest('[data-tab]'); if (b) { tab = b.dataset.tab; v.render(); return true; }
        if (e.target.closest('[data-act=d-back]')) { openDrawer(infoView(cid)); return true; }
        return false;
      },
    };
    return v;
  }
  function starredView(cid) {
    let list = null;
    const v = {
      render() {
        if (!list) { list = 'loading'; api('starred').then(d => { list = d.messages.filter(m => !cid || m.conv === cid); if (drawerView === v) v.render(); }).catch(() => { list = []; }); }
        const body = list === 'loading' ? '<div class="ch-skel"></div><div class="ch-skel"></div>' : !list.length ? `<div class="ch-list-empty"><i class="bi bi-star"></i>${esc(t('star_none'))}</div>` : list.map(m => hitHTML(m, '')).join('');
        setDrawer(dHead(t('star_h'), !!cid) + `<div class="ch-db ch-starred" style="padding:6px 8px">${body}</div>`);
      },
      click(e) { if (e.target.closest('[data-act=d-back]') && cid) { openDrawer(infoView(cid)); return true; } return false; },
    };
    return v;
  }
  function convSearchView(cid) {
    let q = '', hits = null, tm = null;
    const v = {
      conv: cid,
      render() {
        setDrawer(dHead(t('search_in')) + `<div class="ch-dsearch"><input type="search" value="${esc(q)}" placeholder="${esc(t('search'))}" autofocus></div><div class="ch-db" style="padding:6px 8px">${hits == null ? '' : hits.length ? hits.map(m => hitHTML(m, q)).join('') : `<div class="ch-list-empty">${esc(t('no_results'))}</div>`}</div>`);
        const inp = drawer.querySelector('input');
        inp.addEventListener('input', () => {
          q = inp.value; clearTimeout(tm);
          if (q.trim().length < 2) { hits = null; return; }
          tm = setTimeout(async () => { try { const d = await api('search?conv=' + cid + '&q=' + encodeURIComponent(q.trim())); hits = d.messages; const pos = inp.selectionStart; v.render(); const ni = drawer.querySelector('input'); ni.focus(); ni.setSelectionRange(pos, pos); } catch (e) {} }, 250);
        });
      },
      click() { return false; },
    };
    return v;
  }
  drawer.addEventListener('click', async e => {
    if (e.target.closest('[data-act=d-x]')) { closeDrawer(); return; }
    if (drawerView && drawerView.click && await drawerView.click(e)) return;
  });

  /* ── actions ───────────────────────────────────────────────────────── */
  async function dm(u) {
    try { const d = await api('direct', { user_id: u }); takeConvs([d.conv]); if (!S.mine[d.conv.id]) await bootstrap(); $('#chSearch').value = ''; searchHits = null; openConv(d.conv.id); }
    catch (e) { toast(errText(e)); }
  }
  async function prefs(cid, o) {
    const mb = S.mine[cid]; if (mb) Object.assign(mb, { muted: o.muted != null ? o.muted : mb.muted, pinned: o.pinned != null ? o.pinned : mb.pinned });
    if ('unread' in o && mb) mb.um = !!o.unread;
    draw();
    try { await api('member/' + cid, o); } catch (e) { toast(errText(e)); }
  }
  function goList(fromBack) {
    S.active = null; app.dataset.pane = 'list';
    if (!fromBack && history.state && history.state.chat) { history.back(); } else history.replaceState(null, '', BASE);
    closeDrawer(); draw();
  }
  window.addEventListener('popstate', () => { if (app.dataset.pane === 'conv') goList(true); });
  let toastT = null;
  function toast(msg, action) {
    const el = $('#chToast'); el.hidden = false; el.innerHTML = `<span>${esc(msg)}</span>` + (action ? `<button type="button">${esc(action.label)}</button>` : '');
    if (action) el.querySelector('button').onclick = () => { el.hidden = true; action.fn(); };
    clearTimeout(toastT); toastT = setTimeout(() => { el.hidden = true; }, 3800);
  }

  app.addEventListener('click', async e => {
    const b = e.target.closest('[data-act]');
    if (!b || !app.contains(b) || (drawer.contains(b) && !['img', 'doc', 'open', 'hit', 'conv-search'].includes(b.dataset.act))) return;
    const a = b.dataset.act;
    if (pop.el.contains(b)) return popClick(b, a);
    closePop();
    switch (a) {
      case 'open': openConv(b.dataset.conv); break;
      case 'dm': dm(b.dataset.uid); break;
      case 'hit': { const cid = b.dataset.conv; if (S.active !== cid) await openConv(cid, { msg: b.dataset.id, seq: +b.dataset.seq }); else jumpTo(b.dataset.id, +b.dataset.seq); break; }
      case 'filter': S.filter = b.dataset.f; draw(); break;
      case 'search-clear': $('#chSearch').value = ''; $('#chSearch').dispatchEvent(new Event('input')); $('#chSearch').focus(); break;
      case 'new-chat': openDrawer(newChatView()); break;
      case 'menu': { const t2 = document.getElementById('sidebarToggle'); if (t2) t2.click(); break; }
      case 'side-menu': {
        const granted = 'Notification' in window && Notification.permission === 'granted';
        openPop('side', b, mi('new-group', 'bi-people', t('new_group')) + mi('starred', 'bi-star', t('star_h')) + mi('read-all', 'bi-check2-all', t('mark_all')) + '<div class="ch-sep"></div>' +
          mi('my-photo', 'bi-person-circle', t('my_photo')) + ((S.users[S.me] || {}).pv ? mi('my-photo-x', 'bi-person-x', t('remove_photo')) : '') + '<div class="ch-sep"></div>' +
          mi('t-sound', 'bi-volume-up', t('sound'), { sw: store('chat.sound') !== '0' }) + (granted ? mi('t-desk', 'bi-window-stack', t('desktop'), { sw: store('chat.desktop') !== '0' }) : '') +
          (D.role === 'super_admin' ? '<div class="ch-sep"></div>' + mi('settings', 'bi-gear', t('settings_link')) : ''), { alignEnd: true });
        break;
      }
      case 'back': goList(); break;
      case 'info': if (drawerView && drawerView.isInfo && drawerView.conv === S.active) closeDrawer(); else { const v = infoView(S.active); v.isInfo = true; openDrawer(v); } break;
      case 'conv-search': openDrawer(convSearchView(S.active)); break;
      case 'conv-menu': {
        const c = S.convs[S.active], mb = S.mine[S.active] || {};
        openPop('conv', b, mi('info', 'bi-info-circle', t('info')) + mi('c-media', 'bi-images', t('media')) + mi('conv-search', 'bi-search', t('search_in')) + '<div class="ch-sep"></div>' +
          mi('c-mute', mb.muted ? 'bi-bell' : 'bi-bell-slash', t(mb.muted ? 'unmute' : 'mute')) + mi('c-pin', 'bi-pin-angle', t(mb.pinned ? 'unpin_chat' : 'pin_chat')) + mi('c-unread', 'bi-envelope', t('mark_unread')) +
          (c.kind === 'group' && mb.active ? '<div class="ch-sep"></div>' + mi('c-leave', 'bi-box-arrow-left', t('leave'), { bad: true }) : '') + mi('back', 'bi-x-circle', t('close_chat')), { alignEnd: true });
        break;
      }
      case 'send': send(); break;
      case 'emoji': openEmoji(b); break;
      case 'attach': openPop('attach', b, mi('attach-img', 'bi-image', t('att_img')) + mi('attach-file', 'bi-file-earmark-arrow-up', t('att_file')) + mi('attach-ref', 'bi-link-45deg', t('att_ref')) + `<div style="font-size:.75rem;color:var(--meta);padding:6px 12px 4px;max-width:280px;white-space:normal">${esc(t('types_ok', { mb: S.limits.max_mb }))}</div>`, { above: true }); break;
      case 'attach-file': $('#chFile').click(); break;
      case 'tray-x': { const i = +b.dataset.i, x = S.tray[i]; if (x && x.url) URL.revokeObjectURL(x.url); S.tray.splice(i, 1); drawTray(); canSend(); drawCtx(); break; }
      case 'ctx-x': cancelCtx(); break;
      case 'down': { const st = storeOf(S.active); if (st.moreAfter) { try { await loadLatest(S.active); } catch (er) { toast(errText(er)); break; } drawQueued = false; drawConv(); } scrollEl.scrollTo({ top: scrollEl.scrollHeight, behavior: 'smooth' }); break; }
      case 'm-react': { const m = msgOf(b); if (m) openEmoji(b, m); break; }
      case 'm-menu': { const m = msgOf(b); if (m) msgMenu(m, b); break; }
      case 'rx': { const m = msgOf(b); if (m && (S.mine[m.conv] || {}).active) react(m, b.dataset.e); break; }
      case 'quote': jumpTo(b.dataset.id, +b.dataset.seq); break;
      case 'more': { const m = msgOf(b); if (m) { S.expanded.add(m.id); draw(); } break; }
      case 'user': if (b.dataset.uid !== S.me) userMenu(b.dataset.uid, b); break;
      case 'img': if (b.dataset.file) { if (drawer.contains(b)) lightboxFromMedia(b.dataset.file); else lightbox(b.dataset.file); } break;
      case 'doc': if (b.dataset.file) { if (b.dataset.kind === 'pdf') pdfView(b.dataset.file, b.dataset.name); else download(b.dataset.file, b.dataset.name); } break;
      case 'retry': { const p = pendingOf(b); if (p) deliver(p); break; }
      case 'discard': { const p = pendingOf(b); if (p) { p.files.forEach(f => f.url && URL.revokeObjectURL(f.url)); S.pending[p.conv] = S.pending[p.conv].filter(x => x !== p); draw(); } break; }
      case 'notif-on': try { await Notification.requestPermission(); } catch (er) {} draw(); break;
      case 'notif-x': store('chat.notice', 'x'); draw(); break;
      case 'modal-x': closeModal(); break;
    }
  });
  modal.addEventListener('click', e => { if (e.target.closest('[data-act=modal-x]')) closeModal(); });
  const pendingOf = b => { const row = b.closest('.m'); if (!row) return null; const id = row.dataset.id; return (S.pending[S.active] || []).find(p => p.msg.id === id); };
  function lightboxFromMedia(fileId) {
    // pictures from the drawer may not be in the loaded part of the chat: open the one picture
    const st = storeOf(S.active);
    if (st.list.some(m => m.att.some(a => a.id === fileId))) return lightbox(fileId);
    openModal(`<div class="ch-light"><div class="ch-light-h"><div class="who"></div><button type="button" class="ch-ib" data-lb="dl"><i class="bi bi-download"></i></button><button type="button" class="ch-ib" data-act="modal-x"><i class="bi bi-x-lg"></i></button></div><div class="ch-light-img"><img src="${BASE}file/${fileId}" alt=""></div><div></div></div>`, { dark: true });
    modal.onclick = e => { if (e.target.closest('[data-lb=dl]')) download(fileId, ''); };
    modalClose = () => { modal.onclick = null; };
  }
  function userMenu(u, anchor) {
    const usr = S.users[u] || {};
    openPop('user', anchor, `<div style="display:flex;gap:12px;align-items:center;padding:10px 12px 12px">${avUser(u, '', true)}<div><b>${esc(usr.name || '')}</b><div style="font-size:.8rem;color:var(--meta)">${esc(isOn(u) ? t('online') : t('r_' + usr.role))}</div></div></div>` + mi('dm-user', 'bi-chat', t('send_msg'), { data: `data-uid="${u}"` }));
  }
  async function popClick(b, a) {
    const m = pop.msg;
    switch (a) {
      case 'react': return react(m, b.dataset.e);
      case 'react-more': { const anchor = pop.anchor; closePop(); openEmoji(anchor, m); return; }
      case 'emo': {
        const e = b.dataset.e;
        if (emoTarget) { const tg = emoTarget; emoTarget = null; return react(tg, e); }
        useEmo(e); insertAtCaret(e); return;
      }
      case 'emo-tab': { const h = $('#emo-' + b.dataset.t, pop.el); if (h) h.parentElement.scrollTop = h.offsetTop - 44; $$('.ch-emo-tabs button', pop.el).forEach(x => x.classList.toggle('on', x === b)); return; }
      case 'tag': return tagPick(b.dataset.uid);
      case 'reply': case 'copy': case 'forward': case 'star': case 'pin': case 'private': case 'download': case 'edit': case 'info': case 'delete':
        if (pop.kind === 'msg') return msgAction(a, m);
        break;
      case 'dm-user': closePop(); return dm(b.dataset.uid);
      case 'admin': case 'unadmin': case 'kick': {
        const cid = pop.conv, u = b.dataset.uid; closePop();
        if (a === 'kick' && !await confirmDlg(t('remove') + '?', realName(u), t('remove'), true)) return;
        try { const r = await api('groups/' + cid + '/members', { [a === 'kick' ? 'remove' : a]: [u] }); takeConvs([r.conv]); draw(); poll(); } catch (e) { toast(errText(e)); }
        return;
      }
      case 'new-group': closePop(); return openDrawer(newGroupView());
      case 'my-photo': case 'my-photo-x': {
        closePop();
        const p = a === 'my-photo' ? await pickPhoto() : '';
        if (p === null) return;
        try { const d = await api('me/photo', { photo: p }); if (S.users[S.me]) S.users[S.me].pv = d.pv; toast(t(p ? 'photo_saved' : 'photo_removed')); draw(); } catch (e) { toast(errText(e)); }
        return;
      }
      case 'starred': closePop(); return openDrawer(starredView(null));
      case 'read-all': {
        closePop();
        for (const cid in S.convs) { const n = unreadOf(cid); if (n) { S.mine[cid].rd = S.convs[cid].last_seq; S.mine[cid].men = 0; api('read', { conv: cid, seq: S.convs[cid].last_seq }).catch(() => {}); } }
        draw(); return;
      }
      case 't-sound': store('chat.sound', store('chat.sound') === '0' ? '1' : '0'); b.querySelector('.sw').classList.toggle('on'); return;
      case 't-desk': store('chat.desktop', store('chat.desktop') === '0' ? '1' : '0'); b.querySelector('.sw').classList.toggle('on'); return;
      case 'settings': location.href = '/admin/settings?tab=system#chat'; return;
      case 'info': closePop(); { const v = infoView(S.active); v.isInfo = true; openDrawer(v); } return;
      case 'c-media': closePop(); return openDrawer(mediaView(S.active));
      case 'conv-search': closePop(); return openDrawer(convSearchView(S.active));
      case 'c-mute': closePop(); return prefs(S.active, { muted: !(S.mine[S.active] || {}).muted });
      case 'c-pin': closePop(); return prefs(S.active, { pinned: !(S.mine[S.active] || {}).pinned });
      case 'c-unread': { closePop(); const cid = S.active; goList(); return prefs(cid, { unread: true }); }
      case 'c-leave': closePop(); { const v = infoView(S.active); openDrawer(v); v.click({ target: drawer.querySelector('[data-d=leave]') || document.createElement('i') }); } return;
      case 'back': closePop(); return goList();
      case 'attach-img': closePop(); return $('#chImg').click();
      case 'attach-file': closePop(); return $('#chFile').click();
      case 'attach-ref': closePop(); return refDlg();
      case 'l-pin': case 'l-mute': case 'l-read': case 'l-unread': {
        const cid = pop.conv, mb = S.mine[cid] || {}; closePop();
        if (a === 'l-pin') return prefs(cid, { pinned: !mb.pinned });
        if (a === 'l-mute') return prefs(cid, { muted: !mb.muted });
        if (a === 'l-unread') return prefs(cid, { unread: true });
        if (a === 'l-read') { mb.rd = S.convs[cid].last_seq; mb.men = 0; mb.um = false; draw(); return api('read', { conv: cid, seq: S.convs[cid].last_seq }).catch(() => {}); }
      }
    }
  }
  // right-click: the same menus as the buttons
  app.addEventListener('contextmenu', e => {
    const bub = e.target.closest('.m .bub');
    if (bub && !e.target.closest('a')) { const m = msgOf(bub); if (m && !m._pend && !m.del) { e.preventDefault(); msgMenu(m, bub, { left: e.clientX, right: e.clientX, top: e.clientY, bottom: e.clientY }); } return; }
    const it = e.target.closest('.ch-item[data-conv]');
    if (it) {
      e.preventDefault();
      const cid = it.dataset.conv, mb = S.mine[cid] || {}, n = unreadOf(cid);
      pop.conv = cid;
      openPop('list', it, mi('l-pin', 'bi-pin-angle', t(mb.pinned ? 'unpin_chat' : 'pin_chat')) + mi('l-mute', mb.muted ? 'bi-bell' : 'bi-bell-slash', t(mb.muted ? 'unmute' : 'mute')) + mi(n ? 'l-read' : 'l-unread', n ? 'bi-envelope-open' : 'bi-envelope', t(n ? 'mark_read' : 'mark_unread')), { rect: { left: e.clientX, right: e.clientX, top: e.clientY, bottom: e.clientY } });
    }
  });
  $('#chPinbar').addEventListener('click', () => { const bar = $('#chPinbar'); jumpTo(bar.dataset.id, +bar.dataset.seq || null); });
  document.addEventListener('click', e => { if (!pop.el.hidden && !pop.el.contains(e.target) && !(pop.anchor && pop.anchor.contains && pop.anchor.contains(e.target)) && e.target !== input) closePop(); }, true);
  document.addEventListener('keydown', e => {
    if (lbKeys && !modal.hidden) lbKeys(e);
    if (e.key !== 'Escape') return;
    if (!pop.el.hidden) { closePop(); e.preventDefault(); return; }
    if (!modal.hidden) { closeModal(); e.preventDefault(); return; }
    if (drawerView) { closeDrawer(); e.preventDefault(); }
  });
  window.addEventListener('resize', closePop);
  scrollEl.addEventListener('scroll', () => { if (Date.now() - (scrollEl._prog || 0) > 150 && Date.now() - (pop.at || 0) > 300 && (pop.kind === 'msg' || (pop.kind === 'emoji' && emoTarget))) closePop(); }, { passive: true });

  app.addEventListener('error', e => { const el = e.target; if (el && el.tagName === 'IMG' && el.parentElement && el.parentElement.classList.contains('av')) el.remove(); }, true);

  /* ── start ─────────────────────────────────────────────────────────── */
  (async function start() {
    try { await bootstrap(); }
    catch (e) { if (e.message !== 'auth') { app.dataset.state = 'error'; toast(t('e_gen')); setTimeout(start, 4000); } return; }
    app.dataset.state = 'ready'; app.removeAttribute('aria-busy');
    $('#chFile').accept = (S.limits.ext || []).join(',');
    draw();
    if (D.open && S.convs[D.open]) await openConv(D.open, D.msg ? { msg: D.msg } : {});
    poll();
  })();
})();
