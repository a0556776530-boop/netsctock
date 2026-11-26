"""Internal chat. Works with no connection outside the server: browsers ask /chat/api/sync
(about once a second while the chat is open) for everything that changed since the last change
number they saw. No push services, no web sockets, no third-party code."""
import io
import re
import zlib
import base64
from datetime import datetime, timedelta

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, render_template, request, jsonify, abort, g, send_file, url_for, Response
from flask_login import login_required, current_user

from app import limiter
from app.models.chat import (Conversation, ChatMember, ChatMessage, ChatFile, Attachment,
                             next_rev, current_rev, next_seq)
from app.models.user import User
from app.utils.cache import cache
from app.utils import chat_files as cf

chat_bp = Blueprint('chat', __name__, url_prefix='/chat')

EDIT_WINDOW = timedelta(minutes=15)
DELETE_WINDOW = timedelta(hours=48)
MAX_TEXT = 4000
MAX_ATT = 10
MAX_GROUP = 256
DAY_QUOTA = 300 * 1024 * 1024    # what one person may upload in 24 hours
ONLINE_SECS = 35
OVERLAP = 40
OVERLAP_FULL = 600
_MENTION = re.compile(r'<@([0-9a-f]{24})>')
_REF = re.compile(r'<#(/(?:assets|estimates|purchases|deliverables|pools)/[0-9a-f]{24})\|([^<>|\n]{1,80})>')
_REF_PATH = re.compile(r'^/(assets|estimates|purchases|deliverables|pools)/([0-9a-f]{24})/?$')


# ── who may chat ────────────────────────────────────────────────────────────────

def chat_enabled():
    try:
        from app.models.settings import AppSetting
        return AppSetting.get_str('chat_enabled', '1') != '0'
    except Exception:
        return False


def can_chat(user):
    return bool(user and getattr(user, 'is_authenticated', False) and getattr(user, 'role', '') != 'reception')


@chat_bp.before_request
def _gate():
    if not current_user.is_authenticated:
        return    # login_required on each view answers this
    if not chat_enabled() or not can_chat(current_user):
        abort(404)
    # background asks (sync / pulse) do not extend the idle sign-out time
    if request.endpoint in ('chat.sync', 'chat.pulse') or request.headers.get('X-Chat-Auto') == '1':
        g.background_request = True


def _per_user():
    """Limits count per person, not per computer address: many people can share one address
    (a terminal server, a proxy), and they must not block each other."""
    return 'chat-user:' + str(current_user.get_id() if current_user.is_authenticated else request.remote_addr)


def _me():
    return str(current_user.id)


def _oid(v):
    try:
        return ObjectId(str(v))
    except (InvalidId, TypeError):
        abort(400)


def _body():
    b = request.get_json(silent=True)
    return b if isinstance(b, dict) else {}


def _strs(v, n):
    """A list of up to n strings from the browser (anything else is ignored)."""
    return [x for x in v if isinstance(x, str)][:n] if isinstance(v, list) else []


def _str(v, n):
    return v.strip()[:n] if isinstance(v, str) else ''


def _int(v, default=None, lo=None, hi=None):
    """A whole number from a request, or 400."""
    if v is None or v == '':
        if default is None:
            abort(400)
        return default
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        abort(400)
    try:
        n = int(v)
    except ValueError:
        abort(400)
    n = max(-2 ** 31 if lo is None else lo, min(2 ** 31 if hi is None else hi, n))
    return n


def _iso(dt):
    return dt.isoformat(timespec='milliseconds') + 'Z' if dt else None


def _bad(code, status=400):
    return jsonify({'ok': False, 'error': code}), status


# ── users ──────────────────────────────────────────────────────────────────────

def _photo_v(photo):
    return zlib.crc32(photo.encode()) & 0xffffff if photo else 0


def _directory():
    """Everyone who can chat: id -> {name, role, pv}. Cached briefly, shared by every request."""
    hit = cache.get('chat:dir')
    if hit is not None:
        return hit
    out = {}
    for u in User.objects(role__ne='reception').only('id', 'name', 'role', 'profile_photo'):
        out[str(u.id)] = {'id': str(u.id), 'name': u.name, 'role': u.role or 'viewer',
                          'pv': _photo_v(u.profile_photo)}
    cache.set('chat:dir', out, timeout=30)
    return out


def _presence():
    hit = cache.get('chat:presence')
    if hit is not None:
        return hit
    now = datetime.utcnow()
    out = {}
    for u in User.objects(role__ne='reception', last_seen__ne=None).only('id', 'last_seen'):
        out[str(u.id)] = {'on': (now - u.last_seen).total_seconds() < ONLINE_SECS, 'seen': _iso(u.last_seen)}
    cache.set('chat:presence', out, timeout=4)
    return out


def _touch_presence():
    now = datetime.utcnow()
    ls = current_user.last_seen
    if ls is None or (now - ls).total_seconds() > 15:
        User.objects(id=current_user.id).update_one(set__last_seen=now)
        current_user.last_seen = now


# ── text helpers ───────────────────────────────────────────────────────────────

def _plain(text, names=None):
    """Message text for a preview or a notification: tags shown as @name, links as #title."""
    names = names or _directory()
    text = _MENTION.sub(lambda m: '@' + names.get(m.group(1), {}).get('name', '?'), text or '')
    text = _REF.sub(lambda m: '#' + m.group(2), text)
    return text


def _preview(msg):
    if msg.kind == 'system':
        return {'kind': 'system', 'text': _system_text(msg), 'sys': dict(msg.system or {}),
                'sender_id': msg.sender_id, 'at': _iso(msg.created_at)}
    att = msg.attachments[0] if msg.attachments else None
    return {'kind': att.kind if att else 'msg', 'text': _plain(msg.text)[:140], 'sender_id': msg.sender_id,
            'sender': msg.sender_name, 'deleted': bool(msg.deleted), 'n_att': len(msg.attachments or []),
            'file': att.name if att else '', 'at': _iso(msg.created_at)}


def _system_text(msg):
    s = msg.system or {}
    d = _directory()
    who = d.get(s.get('by'), {}).get('name', '')
    users = ', '.join(d.get(u, {}).get('name', '?') for u in s.get('users', []))
    return {'created': f'{who} יצר/ה את הקבוצה', 'added': f'{who} הוסיף/ה את {users}',
            'removed': f'{who} הסיר/ה את {users}', 'left': f'{who} יצא/ה מהקבוצה',
            'renamed': f'{who} שינה/תה את שם הקבוצה ל"{s.get("name", "")}"',
            'photo': f'{who} החליף/ה את תמונת הקבוצה', 'desc': f'{who} שינה/תה את תיאור הקבוצה',
            'admin': f'{who} מינה/תה את {users} למנהל/ת'}.get(s.get('action'), '')


# ── shaping data for the browser ───────────────────────────────────────────────

def msg_dict(m, me):
    rep = dict(m.reply_to or {})
    return {
        'id': str(m.id), 'conv': str(m.conv_id), 'seq': m.seq, 'kind': m.kind,
        'sid': m.sender_id, 'sn': m.sender_name, 'cid': m.client_id,
        'text': '' if m.deleted else m.text, 'men': [] if m.deleted else list(m.mentions or []),
        'att': [] if m.deleted else [{'id': a.file_id, 'name': a.name, 'size': a.size, 'kind': a.kind,
                                      'w': a.w, 'h': a.h, 'thumb': bool(a.thumb)} for a in m.attachments],
        'rep': rep or None, 'fwd': bool(m.forwarded),
        'rx': {} if m.deleted else {k: list(v) for k, v in (m.reactions or {}).items() if v},
        'star': me in (m.starred_by or []), 'sys': dict(m.system or {}) or None,
        'at': _iso(m.created_at), 'ed': _iso(m.edited_at), 'del': bool(m.deleted), 'rev': m.rev,
    }


def conv_dict(c, mb=None):
    """A conversation as one member may see it. Someone who left or was removed sees it as it was
    when they left: no later messages, members, pins or previews."""
    d = {
        'id': str(c.id), 'kind': c.kind, 'name': c.name or '', 'desc': c.description or '',
        'pv': c.photo_v if c.photo else 0, 'members': list(c.member_ids or []), 'admins': list(c.admin_ids or []),
        'by': c.created_by, 'created': _iso(c.created_at), 'last_seq': c.last_seq or 0,
        'last_at': _iso(c.last_at), 'prev': c.last_preview or None, 'pin': c.pinned_msg,
        'pin_prev': c.pinned_prev or None, 'rev': c.rev,
    }
    if mb is not None and not mb.active:
        d.update(name=mb.left_name or d['name'], rev=mb.rev, members=[], admins=[], pin=None, pin_prev=None,
                 desc='', pv=0, last_seq=mb.left_seq or 0,
                 prev=mb.left_prev or None, last_at=_iso(mb.left_at) or d['created'])
    elif mb is not None and d['pin_prev'] and (d['pin_prev'].get('seq') or 0) <= (mb.joined_seq or 0):
        d.update(pin=None, pin_prev=None)     # pinned before this person joined
    if mb is not None and d['prev'] and mb.active and (c.prev_seq or 0) and c.prev_seq <= (mb.joined_seq or 0):
        d['prev'] = None
    return d


def member_dict(mb, me):
    d = {'conv': str(mb.conv_id), 'uid': mb.user_id, 'active': mb.active, 'rd': mb.last_read_seq or 0,
         'dl': mb.delivered_seq or 0, 'rev': mb.rev}
    if mb.user_id == me:
        rd = mb.last_read_seq or 0
        d.update({'js': mb.joined_seq or 0, 'ls': mb.left_seq, 'muted': mb.muted, 'pinned': mb.pinned,
                  'arch': mb.archived, 'um': bool(mb.marked_unread),
                  'men': len([s for s in (mb.mention_seqs or []) if s > rd])})
    return d


def _visible(mb, seq):
    return seq > (mb.joined_seq or 0) and (mb.left_seq is None or seq <= mb.left_seq)


def _my_rows():
    return {str(r.conv_id): r for r in ChatMember.objects(user_id=_me())}


def _membership(conv_id, active=True):
    """The current user's row in a conversation, or 404."""
    mb = ChatMember.objects(user_id=_me(), conv_id=_oid(conv_id)).first()
    if not mb or (active and not mb.active):
        abort(404)
    return mb


def _conv(conv_id):
    c = Conversation.objects(id=_oid(conv_id)).first()
    if not c:
        abort(404)
    return c


def _bump_conv(c, msg=None, **sets):
    """Mark a conversation changed (and, with msg, make msg its latest preview)."""
    if msg is not None:   # an older message never replaces a newer preview
        Conversation.objects(__raw__={'_id': c.id, '$or': [{'prev_seq': {'$lte': msg.seq}},
                                                           {'prev_seq': {'$exists': False}}]}).update_one(
            set__last_preview=_preview(msg), set__last_at=msg.created_at, set__prev_seq=msg.seq)
    upd = {'max__rev': next_rev()}
    for k, v in sets.items():
        upd['set__' + k] = v
    Conversation.objects(id=c.id).update_one(**upd)


def _seen_own(conv_id, seq, user_id=None):
    """The writer has read and received what they wrote (never moves backwards)."""
    ChatMember.objects(conv_id=conv_id, user_id=user_id or _me()).update_one(
        max__last_read_seq=seq, max__delivered_seq=seq, max__rev=next_rev())


def _store(conv, make):
    """Give the next message number to the message `make(seq, rev)` builds and save it. If saving
    fails, that number is filled with an empty placeholder so no gap is ever left behind."""
    seq = next_seq(conv.id)
    rev = next_rev()
    try:
        return make(seq, rev).save()
    except Exception:
        ChatMessage(conv_id=conv.id, seq=seq, kind='system', deleted=True, system={'action': 'gap'},
                    crev=rev, rev=rev).save()
        raise


def _system(c, action, **extra):
    m = _store(c, lambda seq, rev: ChatMessage(
        conv_id=c.id, seq=seq, kind='system', sender_id=_me(), sender_name=current_user.name,
        system=dict(action=action, by=_me(), **extra), crev=rev, rev=rev))
    _bump_conv(c, m)
    _seen_own(c.id, m.seq)
    return m


# ── page ───────────────────────────────────────────────────────────────────────

@chat_bp.route('/')
@login_required
def index():
    return render_template('chat/app.html', open_conv=request.args.get('c', ''), open_msg=request.args.get('m', ''))


@chat_bp.route('/api/csrf')
@login_required
def csrf_token_api():
    from flask_wtf.csrf import generate_csrf
    return jsonify({'token': generate_csrf()})


@chat_bp.route('/api/bootstrap')
@login_required
def bootstrap():
    me = _me()
    rev = current_rev()
    rows = _my_rows()
    convs = Conversation.objects(id__in=[r.conv_id for r in rows.values()])
    others = ChatMember.objects(conv_id__in=[r.conv_id for r in rows.values()], user_id__ne=me,
                                active=True).only('conv_id', 'user_id', 'active', 'last_read_seq', 'delivered_seq', 'rev')
    _touch_presence()
    return jsonify({
        'ok': True, 'me': me, 'rev': rev, 'users': _directory(), 'presence': _presence(),
        'convs': [conv_dict(c, rows.get(str(c.id))) for c in convs],
        'members': [member_dict(r, me) for r in rows.values()] + [member_dict(r, me) for r in others
                                                                  if rows[str(r.conv_id)].active],
        'limits': {'max_mb': cf.MAX_BYTES // (1024 * 1024), 'max_att': MAX_ATT, 'max_text': MAX_TEXT,
                   'edit_min': int(EDIT_WINDOW.total_seconds() // 60), 'del_hours': int(DELETE_WINDOW.total_seconds() // 3600),
                   'ext': list(cf.ALLOWED_EXT)},
    })


def _typing_for(conv_ids, me):
    data = cache.get('chat:typing') or {}
    now = datetime.utcnow().timestamp()
    out = {}
    for cid in conv_ids:
        who = [u for u, ts in (data.get(cid) or {}).items() if u != me and now - ts < 6]
        if who:
            out[cid] = who
    return out


def _mark_delivered(rows, convs_last):
    """The messages reached this person's screen: two grey ticks for the sender."""
    rev = None
    for cid, mb in rows.items():
        last = convs_last.get(cid, 0)
        if mb.active and last > (mb.delivered_seq or 0):
            hi = min(last, mb.left_seq) if mb.left_seq else last
            rev = rev or next_rev()     # one change number for this whole round
            ChatMember.objects(id=mb.id, delivered_seq__lt=hi).update_one(max__delivered_seq=hi, max__rev=rev)


@chat_bp.route('/api/sync')
@login_required
def sync():
    """Everything that changed since change number `since` in this person's conversations."""
    me = _me()
    try:
        since = int(request.args.get('since', 0))
    except ValueError:
        since = 0
    if request.args.get('active') == '1':
        _touch_presence()
    rows = _my_rows()
    active_ids = [cid for cid, r in rows.items() if r.active]
    out = {'ok': True, 'typing': _typing_for(active_ids, me)}
    if request.args.get('presence') == '1':
        out['presence'] = _presence()
        out['users'] = _directory()
    rev = current_rev()
    if since >= rev and request.args.get('full') != '1':
        out['rev'] = since
        return jsonify(out)
    conv_ids = [r.conv_id for r in rows.values()]
    # A change number is taken a moment before its write lands, so a slightly lower number can
    # still arrive after a higher one. Looking a little further back catches it; the browser
    # ignores what it already has.
    full = request.args.get('full') == '1'
    # the whole-picture round also looks much further back, so a late edit or reaction is not missed
    low = max(0, since - (OVERLAP_FULL if full else OVERLAP)) if since else 0
    msgs = list(ChatMessage.objects(conv_id__in=conv_ids, rev__gt=max(0, since - OVERLAP) if since else 0)
                .order_by('rev').limit(501))
    if len(msgs) > 500:
        out.update(rev=rev, reset=True)
        return jsonify(out)
    if full and since:   # late edits / reactions / deletions only (new messages are filled by number)
        have = {m.id for m in msgs}
        msgs += [m for m in ChatMessage.objects(__raw__={'conv_id': {'$in': conv_ids}, 'rev': {'$gt': low},
                                                         '$expr': {'$gt': ['$rev', '$crev']}}).order_by('-rev').limit(200)
                 if m.id not in have]
    if full:
        # every few seconds: the whole picture of my conversations, so nothing can stay behind
        convs = list(Conversation.objects(id__in=conv_ids))
        members = list(ChatMember.objects(__raw__={'conv_id': {'$in': conv_ids},
                                                   '$or': [{'user_id': me}, {'active': True}]}))
    else:
        convs = [c for c in Conversation.objects(id__in=conv_ids, rev__gt=low) if rows[str(c.id)].active] + \
                [c for c in Conversation.objects(id__in=[r.conv_id for r in rows.values() if not r.active and (r.rev or 0) > low])]
        members = list(ChatMember.objects(conv_id__in=conv_ids, rev__gt=low))
    top = max([since] + [m.rev for m in msgs] + [c.rev for c in convs] + [mb.rev for mb in members])
    out['messages'] = [msg_dict(m, me) for m in msgs if str(m.conv_id) in rows and _visible(rows[str(m.conv_id)], m.seq)]
    out['convs'] = [conv_dict(c, rows.get(str(c.id))) for c in convs]
    out['members'] = [member_dict(mb, me) for mb in members
                      if mb.user_id == me or (mb.active and rows[str(mb.conv_id)].active)]
    # stay at the highest number actually read, so nothing written meanwhile is skipped
    out['rev'] = top if top > since else since
    if full or not since:     # everything waiting for this person reached their screen
        _mark_delivered(rows, {str(c.id): c.last_seq or 0 for c in convs})
    elif any(m.sender_id != me for m in msgs):
        last = {}
        for m in msgs:
            if m.sender_id != me:
                last[str(m.conv_id)] = max(last.get(str(m.conv_id), 0), m.seq)
        _mark_delivered(rows, last)
    return jsonify(out)


@chat_bp.route('/api/pulse')
@login_required
def pulse():
    """For every other page: how many unread, and what is new to announce."""
    me = _me()
    try:
        since = int(request.args.get('since', 0))
    except ValueError:
        since = 0
    rev = current_rev()
    rows = {cid: r for cid, r in _my_rows().items() if r.active}
    out = {'ok': True, 'rev': rev}
    if not rows:
        out.update(unread=0, mentions=0, notify=[])
        return jsonify(out)
    key = 'chat:pulse:' + me
    hit = cache.get(key)
    if hit and hit.get('rev') == rev and since >= rev:
        hit = dict(hit)
        hit['notify'] = []
        return jsonify(hit)
    convs = {str(c.id): c for c in Conversation.objects(id__in=[r.conv_id for r in rows.values()])
             .only('id', 'kind', 'name', 'last_seq', 'member_ids')}
    unread = mentions = chats = 0
    for cid, r in rows.items():
        c = convs.get(cid)
        if not c:
            continue
        n = max(0, (c.last_seq or 0) - (r.last_read_seq or 0)) or (1 if r.marked_unread else 0)
        men = len([s for s in (r.mention_seqs or []) if s > (r.last_read_seq or 0)])
        mentions += men
        if n and (not r.muted or men) and not r.archived:
            unread += n
            chats += 1
    out.update(unread=unread, chats=chats, mentions=mentions, notify=[])
    _mark_delivered(rows, {cid: c.last_seq or 0 for cid, c in convs.items()})
    if 0 < since < rev:
        d = _directory()
        new = ChatMessage.objects(conv_id__in=[r.conv_id for r in rows.values()], crev__gt=max(0, since - OVERLAP),
                                  sender_id__ne=me, kind='text', deleted=False).order_by('crev').limit(20)
        last = {}
        for m in new:
            cid = str(m.conv_id)
            r = rows[cid]
            last[cid] = max(last.get(cid, 0), m.seq)
            mentioned = me in (m.mentions or [])
            if m.seq <= (r.last_read_seq or 0) or (r.muted and not mentioned):
                continue
            c = convs.get(cid)
            out['notify'].append({
                'id': str(m.id), 'conv': cid, 'group': c.kind == 'group' if c else False,
                'title': (c.name if c and c.kind == 'group' else m.sender_name) or '',
                'sender': m.sender_name, 'sid': m.sender_id, 'pv': d.get(m.sender_id, {}).get('pv', 0),
                'text': _plain(m.text, d)[:160] or (('📎 ' + m.attachments[0].name) if m.attachments else ''),
                'mention': mentioned})
        _mark_delivered(rows, last)
    cache.set(key, {k: v for k, v in out.items() if k != 'notify'}, timeout=10)
    return jsonify(out)


# ── messages ───────────────────────────────────────────────────────────────────

@chat_bp.route('/api/messages')
@login_required
def messages():
    """A page of one conversation: the latest, older than `before`, or around message `around`."""
    me = _me()
    mb = _membership(request.args.get('conv'), active=False)
    q = ChatMessage.objects(conv_id=mb.conv_id, seq__gt=mb.joined_seq or 0)
    if mb.left_seq is not None:
        q = q.filter(seq__lte=mb.left_seq)
    limit = _int(request.args.get('limit'), 60, 2, 120)
    around = request.args.get('around')
    if request.args.get('around_id'):
        am = ChatMessage.objects(id=_oid(request.args['around_id']), conv_id=mb.conv_id).only('seq').first()
        if not am:
            abort(404)
        around = str(am.seq)
    if around:
        seq = _int(around)
        older = list(q.filter(seq__lte=seq).order_by('-seq').limit(limit // 2))
        newer = list(q.filter(seq__gt=seq).order_by('seq').limit(limit // 2))
        items = older[::-1] + newer
        return jsonify({'ok': True, 'messages': [msg_dict(m, me) for m in items],
                        'more_before': len(older) == limit // 2, 'more_after': len(newer) == limit // 2})
    before = request.args.get('before')
    if before:
        q = q.filter(seq__lt=_int(before))
    after = request.args.get('after')
    if after:
        items = list(q.filter(seq__gt=_int(after)).order_by('seq').limit(limit))
        return jsonify({'ok': True, 'messages': [msg_dict(m, me) for m in items], 'more_after': len(items) == limit})
    items = list(q.order_by('-seq').limit(limit))[::-1]
    return jsonify({'ok': True, 'messages': [msg_dict(m, me) for m in items], 'more_before': len(items) == limit})


def _parse_text(text, conv):
    if not isinstance(text, str):
        text = ''
    text = text.replace('\r\n', '\n').strip()
    if len(text) > MAX_TEXT:
        return None, None
    members = set(conv.member_ids or [])
    mentions = []
    for uid in _MENTION.findall(text):
        if uid in members and uid not in mentions:
            mentions.append(uid)
    # tags of people who are not in the chat become plain text
    text = _MENTION.sub(lambda m: m.group(0) if m.group(1) in members else '@' + _directory().get(m.group(1), {}).get('name', ''), text)
    if len(text) > MAX_TEXT:
        return None, None
    return text, mentions


def _push_mentions(conv, seq, mentions, me):
    for uid in mentions:
        if uid != me:
            ChatMember.objects(conv_id=conv.id, user_id=uid, active=True).update_one(add_to_set__mention_seqs=seq, max__rev=next_rev())


@chat_bp.route('/api/send', methods=['POST'])
@login_required
@limiter.limit('90/minute', key_func=_per_user)
def send():
    me = _me()
    b = _body()
    mb = _membership(b.get('conv'))
    conv = _conv(b.get('conv'))
    cid = str(b.get('client_id') or '')[:40] or None
    if cid:
        dup = ChatMessage.objects(sender_id=me, client_id=cid).first()
        if dup:
            return jsonify({'ok': True, 'message': msg_dict(dup, me)})
    text, mentions = _parse_text(b.get('text'), conv)
    if text is None:
        return _bad('too_long')
    atts = []
    ids = _strs(b.get('attachments'), MAX_ATT)
    if ids:
        files = {str(f.id): f for f in ChatFile.objects(id__in=[_oid(i) for i in ids], owner_id=me).only(
            'id', 'name', 'size', 'kind', 'mime', 'w', 'h', 'thumb', 'conv_ids')}
        for i in ids:
            f = files.get(i)
            if not f:
                return _bad('file_missing')
            atts.append(Attachment(file_id=i, name=f.name, size=f.size, kind=f.kind, mime=f.mime, w=f.w, h=f.h,
                                   thumb=bool(f.thumb)))
    if not text and not atts:
        return _bad('empty')
    reply = None
    if b.get('reply_to'):
        r = ChatMessage.objects(id=_oid(b['reply_to']), conv_id=conv.id).first()
        if r and _visible(mb, r.seq) and not r.deleted and r.kind == 'text':
            a0 = r.attachments[0] if r.attachments else None
            reply = {'id': str(r.id), 'seq': r.seq, 'sender_id': r.sender_id, 'sender': r.sender_name,
                     'text': _plain(r.text)[:200], 'kind': a0.kind if a0 else 'text', 'file': a0.name if a0 else '',
                     'thumb': a0.file_id if a0 and a0.kind == 'image' else None}
    ChatMessage(conv_id=conv.id, seq=1, sender_id=me, sender_name=current_user.name, client_id=cid, text=text,
                mentions=mentions, attachments=atts, reply_to=reply or {}).validate()   # fail before taking a number
    try:
        m = _store(conv, lambda seq, rev: ChatMessage(
            conv_id=conv.id, seq=seq, sender_id=me, sender_name=current_user.name, client_id=cid, text=text,
            mentions=mentions, attachments=atts, reply_to=reply or {}, crev=rev, rev=rev))
    except Exception:
        dup = ChatMessage.objects(sender_id=me, client_id=cid).first() if cid else None
        if dup:      # the same message sent twice at once: the first one won
            return jsonify({'ok': True, 'message': msg_dict(dup, me)})
        raise
    seq = m.seq
    if atts:
        ChatFile.objects(id__in=[_oid(a.file_id) for a in atts]).update(add_to_set__conv_ids=str(conv.id))
    _bump_conv(conv, m)
    _seen_own(conv.id, seq)
    _push_mentions(conv, seq, mentions, me)
    cache.delete('chat:pulse:' + me)
    return jsonify({'ok': True, 'message': msg_dict(m, me)})


def _own_msg(msg_id):
    m = ChatMessage.objects(id=_oid(msg_id)).first()
    if not m:
        abort(404)
    mb = _membership(m.conv_id)
    if not _visible(mb, m.seq):
        abort(404)
    return m, mb


@chat_bp.route('/api/msg/<msg_id>/edit', methods=['POST'])
@login_required
def edit(msg_id):
    me = _me()
    m, mb = _own_msg(msg_id)
    if m.sender_id != me or m.kind != 'text' or m.deleted:
        abort(403)
    if datetime.utcnow() - m.created_at > EDIT_WINDOW:
        return _bad('too_late')
    conv = _conv(m.conv_id)
    text, mentions = _parse_text(_body().get('text'), conv)
    if text is None:
        return _bad('too_long')
    if not text and not m.attachments:
        return _bad('empty')
    new_men = [u for u in mentions if u not in (m.mentions or [])]
    ChatMessage.objects(id=m.id).update_one(set__text=text, set__mentions=mentions, set__edited_at=datetime.utcnow(),
                                            max__rev=next_rev())
    m.reload()
    ChatMessage.objects(conv_id=m.conv_id, reply_to__id=str(m.id)).update(
        set__reply_to__text=_plain(text)[:200], max__rev=next_rev())
    sets = {}
    if conv.pinned_msg == str(m.id):
        sets['pinned_prev'] = dict(conv.pinned_prev or {}, text=text[:200])
    _bump_conv(conv, m, **sets)
    _push_mentions(conv, m.seq, new_men, me)
    return jsonify({'ok': True, 'message': msg_dict(m, me)})


@chat_bp.route('/api/msg/<msg_id>/delete', methods=['POST'])
@login_required
def delete(msg_id):
    me = _me()
    m, mb = _own_msg(msg_id)
    if m.sender_id != me or m.kind != 'text':
        abort(403)
    if m.deleted:
        return jsonify({'ok': True, 'message': msg_dict(m, me)})
    if datetime.utcnow() - m.created_at > DELETE_WINDOW:
        return _bad('too_late')
    fids = [a.file_id for a in m.attachments]
    ChatMessage.objects(id=m.id).update_one(set__deleted=True, set__text='', set__attachments=[], set__mentions=[],
                                            set__reactions={}, max__rev=next_rev())
    m.reload()
    # replies quoting it no longer show its text or picture
    ChatMessage.objects(conv_id=m.conv_id, reply_to__id=str(m.id)).update(
        set__reply_to__text='', set__reply_to__thumb=None, set__reply_to__file='', set__reply_to__deleted=True,
        max__rev=next_rev())
    for fid in fids:   # the bytes go too, unless the file was forwarded somewhere
        if not ChatMessage.objects(attachments__file_id=fid, deleted=False).first():
            ChatFile.objects(id=_oid(fid), conv_ids__size=1).delete()
    conv = _conv(m.conv_id)
    sets = {}
    if conv.pinned_msg == str(m.id):
        sets['pinned_msg'] = None
        sets['pinned_prev'] = {}
    _bump_conv(conv, m, **sets)
    ChatMember.objects(conv_id=conv.id, mention_seqs=m.seq).update(pull__mention_seqs=m.seq, max__rev=next_rev())
    return jsonify({'ok': True, 'message': msg_dict(m, me)})


_EMOJI_OK = re.compile(r'^[^\x00-\x7f<>]{1,12}$')


@chat_bp.route('/api/msg/<msg_id>/react', methods=['POST'])
@login_required
def react(msg_id):
    me = _me()
    m, mb = _own_msg(msg_id)
    if m.deleted or m.kind != 'text':
        abort(400)
    emoji = _str(_body().get('emoji'), 16)
    if emoji and not _EMOJI_OK.match(emoji):
        abort(400)
    had = me in (m.reactions or {}).get(emoji, [])
    coll = ChatMessage._get_collection()
    # one reaction per person, changed in place so two people reacting at once never erase each other
    olds = [k for k, v in (m.reactions or {}).items() if me in v]
    if olds:
        coll.update_one({'_id': m.id}, {'$pull': {'reactions.' + k: me for k in olds}})
    if emoji and not had:   # the same one again takes it off
        coll.update_one({'_id': m.id}, {'$addToSet': {'reactions.' + emoji: me}})
    ChatMessage.objects(id=m.id).update_one(max__rev=next_rev())
    m.reload()
    return jsonify({'ok': True, 'message': msg_dict(m, me)})


@chat_bp.route('/api/msg/<msg_id>/star', methods=['POST'])
@login_required
def star(msg_id):
    me = _me()
    m, mb = _own_msg(msg_id)
    if me in (m.starred_by or []):
        ChatMessage.objects(id=m.id).update_one(pull__starred_by=me, max__rev=next_rev())
    else:
        ChatMessage.objects(id=m.id).update_one(add_to_set__starred_by=me, max__rev=next_rev())
    m.reload()
    return jsonify({'ok': True, 'message': msg_dict(m, me)})


@chat_bp.route('/api/msg/<msg_id>/pin', methods=['POST'])
@login_required
def pin(msg_id):
    m, mb = _own_msg(msg_id)
    conv = _conv(m.conv_id)
    if m.deleted or m.kind != 'text':
        abort(400)
    if conv.kind == 'group' and _me() not in (conv.admin_ids or []):
        abort(403)
    on = conv.pinned_msg != str(m.id)
    a0 = m.attachments[0] if m.attachments else None
    _bump_conv(conv, pinned_msg=str(m.id) if on else None,
               pinned_prev={'seq': m.seq, 'text': m.text[:200], 'file': a0.name if a0 else ''} if on else {})
    return jsonify({'ok': True})


@chat_bp.route('/api/msg/<msg_id>/info')
@login_required
def info(msg_id):
    """Who received and who read one of my messages."""
    m, mb = _own_msg(msg_id)
    if m.sender_id != _me():
        abort(403)
    rows = ChatMember.objects(conv_id=m.conv_id, active=True, user_id__ne=_me(), joined_seq__lt=m.seq)
    return jsonify({'ok': True, 'read': [r.user_id for r in rows if (r.last_read_seq or 0) >= m.seq],
                    'delivered': [r.user_id for r in rows if (r.delivered_seq or 0) >= m.seq > (r.last_read_seq or 0)],
                    'pending': [r.user_id for r in rows if (r.delivered_seq or 0) < m.seq]})


@chat_bp.route('/api/forward', methods=['POST'])
@login_required
@limiter.limit('30/minute', key_func=_per_user)
def forward():
    me = _me()
    b = _body()
    src = []
    for mid in _strs(b.get('msg_ids'), 10):
        m, mb = _own_msg(mid)
        if not m.deleted and m.kind == 'text':
            src.append(m)
    targets = []
    for cid in _strs(b.get('conv_ids'), 5):
        targets.append((_membership(cid), _conv(cid)))
    if not src or not targets:
        return _bad('empty')
    src.sort(key=lambda m: (m.created_at, m.seq))
    done = 0
    for mb, conv in targets:
        for s in src:
            text, mentions = _parse_text(s.text, conv)
            if text is None:
                text = _plain(s.text)[:MAX_TEXT]
            atts = [Attachment(**a.to_mongo().to_dict()) for a in s.attachments]
            if atts:     # give the new chat access first, so the bytes are never seen as unused
                ChatFile.objects(id__in=[_oid(a.file_id) for a in atts]).update(add_to_set__conv_ids=str(conv.id))
                if ChatFile.objects(id__in=[_oid(a.file_id) for a in atts]).count() < len(atts):
                    continue     # the original was deleted meanwhile
            try:
                m = _store(conv, lambda seq, rev: ChatMessage(
                    conv_id=conv.id, seq=seq, sender_id=me, sender_name=current_user.name, text=text, mentions=[],
                    attachments=atts, forwarded=True, crev=rev, rev=rev))
            except Exception:
                continue
            _bump_conv(conv, m)
            _seen_own(conv.id, m.seq)
            done += 1
    return jsonify({'ok': bool(done)}) if done else _bad('gen')


@chat_bp.route('/api/read', methods=['POST'])
@login_required
def read():
    b = _body()
    mb = _membership(b.get('conv'))
    conv = _conv(b.get('conv'))
    seq = min(_int(b.get('seq'), 0, 0), conv.last_seq or 0)
    if mb.marked_unread:
        ChatMember.objects(id=mb.id).update_one(set__marked_unread=False, max__rev=next_rev())
        cache.delete('chat:pulse:' + _me())
    if seq > (mb.last_read_seq or 0):
        ChatMember._get_collection().update_one({'_id': mb.id}, {
            '$max': {'last_read_seq': seq, 'delivered_seq': seq, 'rev': next_rev()},
            '$pull': {'mention_seqs': {'$lte': seq}}})
        cache.delete('chat:pulse:' + _me())
    return jsonify({'ok': True})


@chat_bp.route('/api/member/<conv_id>', methods=['POST'])
@login_required
def member_prefs(conv_id):
    mb = _membership(conv_id, active=False)
    b = _body()
    upd = {}
    for k in ('muted', 'pinned', 'archived'):
        if k in b:
            upd['set__' + k] = bool(b[k])
    if 'unread' in b:
        upd['set__marked_unread'] = bool(b['unread'])
    if upd:
        upd['max__rev'] = next_rev()
        ChatMember.objects(id=mb.id).update_one(**upd)
        cache.delete('chat:pulse:' + _me())
    return jsonify({'ok': True})


@chat_bp.route('/api/typing', methods=['POST'])
@login_required
@limiter.limit('60/minute', key_func=_per_user)
def typing():
    mb = _membership(_body().get('conv'))
    cid = str(mb.conv_id)
    data = cache.get('chat:typing') or {}
    now = datetime.utcnow().timestamp()
    data = {c: {u: t for u, t in v.items() if now - t < 8} for c, v in data.items()}
    data = {c: v for c, v in data.items() if v}
    if _body().get('stop'):
        (data.get(cid) or {}).pop(_me(), None)
    else:
        data.setdefault(cid, {})[_me()] = now
    cache.set('chat:typing', data, timeout=30)
    return jsonify({'ok': True})


# ── conversations and groups ───────────────────────────────────────────────────

def _join(conv, uid, seq):
    """Add (or bring back) a person to a conversation from message `seq` onwards."""
    rev = next_rev()
    ChatMember.objects(user_id=uid, conv_id=conv.id).update_one(
        upsert=True, set__active=True, set__joined_seq=seq, set__left_seq=None, set__last_read_seq=seq,
        set__delivered_seq=seq, set__mention_seqs=[], set__archived=False, set__rev=rev)


@chat_bp.route('/api/direct', methods=['POST'])
@login_required
def direct():
    me = _me()
    other = _str(_body().get('user_id'), 30)
    if other == me or other not in _directory():
        return _bad('user')
    key = '_'.join(sorted([me, other]))
    c = Conversation.objects(direct_key=key).first()
    if not c:
        try:
            c = Conversation(kind='direct', direct_key=key, member_ids=[me, other], created_by=me,
                             rev=next_rev()).save()
        except Exception:
            c = Conversation.objects(direct_key=key).first()
        for uid in (me, other):
            if not ChatMember.objects(user_id=uid, conv_id=c.id).first():
                _join(c, uid, 0)
    return jsonify({'ok': True, 'conv': conv_dict(c)})


def _clean_ids(ids, me=None):
    d = _directory()
    out = []
    for u in ids or []:
        u = str(u)
        if u in d and u != me and u not in out:
            out.append(u)
    return out


@chat_bp.route('/api/groups', methods=['POST'])
@login_required
@limiter.limit('20/minute', key_func=_per_user)
def new_group():
    me = _me()
    b = _body()
    name = _str(b.get('name'), 80)
    members = _clean_ids(_strs(b.get('members'), MAX_GROUP), me)[:MAX_GROUP - 1]
    if not name:
        return _bad('name')
    if not members:
        return _bad('members')
    photo = cf.check_data_uri_photo(b.get('photo')) if isinstance(b.get('photo'), str) and b.get('photo') else None
    c = Conversation(kind='group', name=name, description=_str(b.get('desc'), 400),
                     member_ids=[me] + members, admin_ids=[me], created_by=me, photo=photo,
                     photo_v=1 if photo else 0, rev=next_rev()).save()
    for uid in [me] + members:
        _join(c, uid, 0)
    _system(c, 'created')
    c.reload()
    return jsonify({'ok': True, 'conv': conv_dict(c)})


def _group_admin(conv_id):
    c = _conv(conv_id)
    _membership(conv_id)
    if c.kind != 'group':
        abort(400)
    if _me() not in (c.admin_ids or []):
        abort(403)
    return c


@chat_bp.route('/api/groups/<conv_id>', methods=['POST'])
@login_required
def edit_group(conv_id):
    c = _group_admin(conv_id)
    b = _body()
    if 'name' in b:
        name = _str(b.get('name'), 80)
        if not name:
            return _bad('name')
        if name != c.name:
            Conversation.objects(id=c.id).update_one(set__name=name)
            _system(c, 'renamed', name=name)
    if 'desc' in b:
        desc = _str(b.get('desc'), 400)
        if desc != (c.description or ''):
            Conversation.objects(id=c.id).update_one(set__description=desc)
            _system(c, 'desc')
    if 'photo' in b:
        raw = b.get('photo') if isinstance(b.get('photo'), str) else None
        photo = cf.check_data_uri_photo(raw) if raw else None
        if b.get('photo') and not photo:
            return _bad('photo')
        Conversation.objects(id=c.id).update_one(set__photo=photo, set__photo_v=(c.photo_v or 0) + 1)
        _system(c, 'photo')
    c.reload()
    return jsonify({'ok': True, 'conv': conv_dict(c)})


@chat_bp.route('/api/groups/<conv_id>/members', methods=['POST'])
@login_required
def group_members(conv_id):
    me = _me()
    c = _group_admin(conv_id)
    b = _body()
    add = [u for u in _clean_ids(_strs(b.get('add'), MAX_GROUP), me) if u not in c.member_ids]
    if len(c.member_ids) + len(add) > MAX_GROUP:
        return _bad('too_many')
    remove = [u for u in _clean_ids(_strs(b.get('remove'), MAX_GROUP), me) if u in c.member_ids]
    admin = [u for u in _clean_ids(_strs(b.get('admin'), MAX_GROUP), me) if u in c.member_ids and u not in c.admin_ids]
    unadmin = [u for u in _clean_ids(_strs(b.get('unadmin'), MAX_GROUP), me) if u in c.admin_ids]
    if add:
        Conversation.objects(id=c.id).update_one(add_to_set__member_ids=add)
        for u in add:
            _join(c, u, c.last_seq or 0)
        _system(c, 'added', users=add)
    if remove:
        Conversation.objects(id=c.id).update_one(pull_all__member_ids=remove, pull_all__admin_ids=remove)
        m = _system(c, 'removed', users=remove)
        ChatMember.objects(conv_id=c.id, user_id__in=remove).update(
            set__active=False, set__left_seq=m.seq, set__left_prev=_preview(m), set__left_at=m.created_at,
            set__left_name=c.name,
            max__rev=next_rev())
    if admin:
        Conversation.objects(id=c.id).update_one(add_to_set__admin_ids=admin)
        _system(c, 'admin', users=admin)
    if unadmin:
        Conversation.objects(id=c.id).update_one(pull_all__admin_ids=unadmin)
        _bump_conv(c)
    c.reload()
    return jsonify({'ok': True, 'conv': conv_dict(c)})


@chat_bp.route('/api/groups/<conv_id>/leave', methods=['POST'])
@login_required
def leave_group(conv_id):
    me = _me()
    mb = _membership(conv_id)
    c = _conv(conv_id)
    if c.kind != 'group':
        abort(400)
    m = _system(c, 'left')
    Conversation.objects(id=c.id).update_one(pull__member_ids=me, pull__admin_ids=me)
    c.reload()
    if c.member_ids and not c.admin_ids:   # someone must stay in charge
        Conversation.objects(id=c.id).update_one(add_to_set__admin_ids=c.member_ids[0])
    _bump_conv(c)
    ChatMember.objects(id=mb.id).update_one(set__active=False, set__left_seq=m.seq, max__last_read_seq=m.seq,
                                            set__left_prev=_preview(m), set__left_at=m.created_at,
                                            set__left_name=c.name, max__rev=next_rev())
    return jsonify({'ok': True})


@chat_bp.route('/api/conv/<conv_id>/hide', methods=['POST'])
@login_required
def hide_conv(conv_id):
    """Remove a conversation I left from my list."""
    mb = _membership(conv_id, active=False)
    if mb.active:
        abort(400)
    ChatMember.objects(id=mb.id).update_one(set__archived=True, max__rev=next_rev())
    return jsonify({'ok': True})


# ── files ──────────────────────────────────────────────────────────────────────

@chat_bp.route('/api/upload', methods=['POST'])
@login_required
@limiter.limit('60/minute', key_func=_per_user)
def upload():
    f = request.files.get('file')
    if not f:
        return _bad('empty')
    me = _me()
    day = datetime.utcnow() - timedelta(days=1)
    # files picked but never sent, older than a day, are not kept
    ChatFile.objects(owner_id=me, conv_ids__size=0, created_at__lt=day).delete()
    used = ChatFile.objects(owner_id=me, created_at__gte=day).sum('size')
    name = cf.clean_name(f.filename)
    data = f.read(cf.MAX_BYTES + 1)
    kind, mime, err = cf.check_file(name, data)
    if err:
        return _bad(err)
    if used + len(data) > DAY_QUOTA:
        return _bad('quota')
    doc = ChatFile(owner_id=_me(), name=name, mime=mime, kind=kind, size=len(data), data=data)
    if kind == 'image':
        t = request.files.get('thumb')
        tb = t.read(cf.THUMB_MAX + 1) if t else None
        if tb and cf.check_thumb(tb):
            doc.thumb = tb
        try:
            doc.w = max(0, min(int(request.form.get('w', 0)), 20000)) or None
            doc.h = max(0, min(int(request.form.get('h', 0)), 20000)) or None
        except ValueError:
            pass
    doc.save()
    return jsonify({'ok': True, 'file': {'id': str(doc.id), 'name': name, 'size': len(data), 'kind': kind,
                                         'w': doc.w, 'h': doc.h, 'thumb': bool(doc.thumb)}})


def _file_allowed(f):
    """The uploader, or someone who can see (now) a message that carries the file. Joining a group
    later, or guessing file numbers, does not open files sent before you were there."""
    if f.owner_id == _me():
        return True
    if not f.conv_ids:
        return False
    rows = {r.conv_id: r for r in ChatMember.objects(user_id=_me(), conv_id__in=[_oid(c) for c in f.conv_ids], active=True)}
    if not rows:
        return False
    for m in ChatMessage.objects(conv_id__in=list(rows), attachments__file_id=str(f.id), deleted=False).only('conv_id', 'seq'):
        if _visible(rows[m.conv_id], m.seq):
            return True
    return False


@chat_bp.route('/file/<file_id>')
@login_required
@limiter.limit('600/minute', key_func=_per_user)
def file(file_id):
    f = ChatFile.objects(id=_oid(file_id)).exclude('data', 'thumb').first()
    if not f or not _file_allowed(f):
        abort(404)
    data = None
    if request.args.get('thumb') == '1':
        t = ChatFile.objects(id=f.id).only('thumb').first()
        data = t.thumb if t else None
        mime = cf.image_kind(data) if data else None
    if not data:
        full = ChatFile.objects(id=f.id).only('data').first()
        if not full:
            abort(404)
        data, mime = full.data, f.mime
    inline = f.kind in ('image', 'pdf') and request.args.get('dl') != '1'
    resp = send_file(io.BytesIO(data), mimetype=mime, as_attachment=not inline, download_name=f.name)
    resp.headers['Cache-Control'] = 'private, max-age=86400'
    if f.kind == 'pdf' and inline:     # shown inside the chat's own viewer
        resp.headers['X-Frame-Options'] = 'SAMEORIGIN'
        resp.headers['Content-Security-Policy'] = "frame-ancestors 'self'"
    else:
        resp.headers['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return resp


def _data_uri_response(uri):
    try:
        head, b64 = uri.split(',', 1)
        mime = head[5:].split(';')[0]
        raw = base64.b64decode(b64)
    except Exception:
        abort(404)
    if cf.image_kind(raw) not in ('image/jpeg', 'image/png', 'image/webp', 'image/gif'):
        abort(404)
    resp = Response(raw, mimetype=cf.image_kind(raw))
    resp.headers['Cache-Control'] = 'private, max-age=604800'
    resp.headers['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return resp


@chat_bp.route('/avatar/<user_id>')
@login_required
def avatar(user_id):
    u = User.objects(id=_oid(user_id), role__ne='reception').only('profile_photo').first()
    if not u or not u.profile_photo:
        abort(404)
    return _data_uri_response(u.profile_photo)


@chat_bp.route('/api/me/photo', methods=['POST'])
@login_required
@limiter.limit('20/minute', key_func=_per_user)
def my_photo():
    """My own profile picture (the same one an admin can set on the users page)."""
    raw = _body().get('photo')
    photo = cf.check_data_uri_photo(raw) if raw else None
    if raw and not photo:
        return _bad('photo')
    User.objects(id=current_user.id).update_one(set__profile_photo=photo)
    current_user.profile_photo = photo
    try:
        from app.models.user import _user_cache
        _user_cache.pop(str(current_user.id), None)
    except Exception:
        pass
    cache.delete('chat:dir')
    return jsonify({'ok': True, 'pv': _photo_v(photo)})


@chat_bp.route('/group-photo/<conv_id>')
@login_required
def group_photo(conv_id):
    _membership(conv_id)
    c = Conversation.objects(id=_oid(conv_id)).only('photo').first()
    if not c or not c.photo:
        abort(404)
    return _data_uri_response(c.photo)


# ── finding things ─────────────────────────────────────────────────────────────

@chat_bp.route('/api/search')
@login_required
@limiter.limit('40/minute', key_func=_per_user)
def search():
    me = _me()
    q = (request.args.get('q') or '').strip()
    if len(q) < 2:
        return jsonify({'ok': True, 'messages': []})
    rows = _my_rows()
    if request.args.get('conv'):
        rows = {k: v for k, v in rows.items() if k == request.args.get('conv')}
    rx = re.compile(re.escape(q[:80]), re.IGNORECASE)
    found = ChatMessage.objects(conv_id__in=[r.conv_id for r in rows.values()], kind='text', deleted=False).filter(
        __raw__={'$or': [{'text': {'$regex': rx}}, {'attachments.name': {'$regex': rx}}]}).order_by('-created_at').limit(80)
    return jsonify({'ok': True, 'messages': [msg_dict(m, me) for m in found if _visible(rows[str(m.conv_id)], m.seq)][:50]})


@chat_bp.route('/api/media')
@login_required
def media():
    """Pictures, documents or links of one conversation, newest first."""
    me = _me()
    mb = _membership(request.args.get('conv'), active=False)
    kind = request.args.get('kind', 'media')
    q = ChatMessage.objects(conv_id=mb.conv_id, deleted=False, seq__gt=mb.joined_seq or 0)
    if mb.left_seq is not None:
        q = q.filter(seq__lte=mb.left_seq)
    if kind == 'media':
        q = q.filter(attachments__kind='image')
    elif kind == 'docs':
        q = q.filter(attachments__kind__in=['pdf', 'word', 'excel', 'ppt', 'text'])
    else:
        q = q.filter(__raw__={'text': {'$regex': r'https?://|<#/'}})
    if request.args.get('before'):
        q = q.filter(seq__lt=_int(request.args['before']))
    return jsonify({'ok': True, 'messages': [msg_dict(m, me) for m in q.order_by('-seq').limit(60)]})


@chat_bp.route('/api/starred')
@login_required
def starred():
    me = _me()
    rows = _my_rows()
    found = ChatMessage.objects(starred_by=me, conv_id__in=[r.conv_id for r in rows.values()], deleted=False).order_by('-created_at').limit(200)
    return jsonify({'ok': True, 'messages': [msg_dict(m, me) for m in found if _visible(rows[str(m.conv_id)], m.seq)]})


# ── NetStock cards: links to items, allocations, orders ────────────────────────

def _ref_card(kind, oid):
    """{type, title, sub, url} for a record this person may open, {'denied': True} otherwise."""
    u = current_user
    url = f'/{kind}/{oid}'
    if kind == 'assets':
        from app.models.asset import Asset
        a = Asset.objects(id=oid).only('serial_number', 'model', 'quantity').first()
        return a and {'type': kind, 'title': a.serial_number, 'sub': a.model or '', 'qty': a.quantity, 'url': url}
    if kind == 'estimates':
        from app.models.estimate import Estimate
        e = Estimate.objects(id=oid).only('allocation_number', 'project_name', 'task_name', 'record_type').first()
        if not e:
            return None
        rt = e.record_type or 'allocation'
        if (rt == 'estimate' and not u.is_super_admin) or (u.is_warehouse and rt != 'allocation'):
            return {'denied': True}
        return {'type': kind, 'rt': rt, 'title': e.project_name or e.task_name,
                'sub': (f'#{e.allocation_number} · ' if e.allocation_number else '') + (e.task_name or ''), 'url': url}
    if kind in ('purchases', 'deliverables'):
        if u.is_warehouse:
            return {'denied': True}
        if kind == 'purchases':
            from app.models.purchase import Purchase as M
        else:
            from app.models.deliverable import Deliverable as M
        r = M.objects(id=oid).only('name', 'status').first()
        return r and {'type': kind, 'title': r.name, 'sub': r.status or '', 'url': url}
    if kind == 'pools':
        if not u.can_edit:
            return {'denied': True}
        from app.models.pool import Pool
        p = Pool.objects(id=oid).only('name').first()
        return p and {'type': kind, 'title': p.name, 'sub': '', 'url': url}
    return None


@chat_bp.route('/api/ref')
@login_required
def ref():
    from urllib.parse import urlparse
    out = {}
    for raw in request.args.getlist('path')[:20]:
        p = urlparse(raw)
        if p.netloc and p.netloc != request.host:
            continue
        m = _REF_PATH.match(p.path)
        if m:
            card = _ref_card(m.group(1), ObjectId(m.group(2)))
            out[raw] = card or {'missing': True}
    return jsonify({'ok': True, 'cards': out})


@chat_bp.route('/api/refsearch')
@login_required
@limiter.limit('60/minute', key_func=_per_user)
def refsearch():
    """Search for something in NetStock to link into a message (the # button)."""
    q = (request.args.get('q') or '').strip()[:60]
    u = current_user
    out = []
    rx = re.compile(re.escape(q), re.IGNORECASE) if q else None
    from app.models.asset import Asset
    from app.models.estimate import Estimate
    aq = Asset.objects(__raw__={'$or': [{'serial_number': rx}, {'model': rx}]}) if rx else Asset.objects.order_by('-updated_at')
    for a in aq.only('id', 'serial_number', 'model').limit(6):
        out.append({'type': 'assets', 'url': f'/assets/{a.id}', 'title': a.serial_number, 'sub': a.model or ''})
    types = ['allocation'] + (['estimate'] if u.is_super_admin else [])
    eq = Estimate.objects(record_type__in=types)
    if rx:
        cond = [{'project_name': rx}, {'task_name': rx}]
        if q.isdigit():
            cond.append({'allocation_number': int(q)})
        eq = eq.filter(__raw__={'$or': cond})
    for e in eq.order_by('-created_at').only('id', 'project_name', 'task_name', 'allocation_number').limit(6):
        out.append({'type': 'estimates', 'url': f'/estimates/{e.id}', 'title': e.project_name or e.task_name,
                    'sub': (f'#{e.allocation_number} · ' if e.allocation_number else '') + (e.task_name or '')})
    if not u.is_warehouse:
        from app.models.purchase import Purchase
        from app.models.deliverable import Deliverable
        for M, kind in ((Purchase, 'purchases'), (Deliverable, 'deliverables')):
            mq = M.objects(name=rx) if rx else M.objects
            for r in mq.order_by('-id').only('id', 'name', 'status').limit(4):
                out.append({'type': kind, 'url': f'/{kind}/{r.id}', 'title': r.name, 'sub': r.status or ''})
    return jsonify({'ok': True, 'results': out})
