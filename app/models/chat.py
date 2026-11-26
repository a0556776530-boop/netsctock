"""Internal chat: conversations, members, messages and attached files.

Everything lives in MongoDB, nothing leaves the server. Browsers learn about changes by asking
the server (/chat/api/sync) with the last change number ("rev") they have seen. Every write takes
a new number from one shared counter, so "what changed since rev N" is a single indexed query.
"""
import mongoengine as me
from datetime import datetime
from pymongo import ReturnDocument


def next_rev():
    """A new change number, larger than every number handed out before (atomic, all pods)."""
    from mongoengine.connection import get_db
    doc = get_db()['chat_counters'].find_one_and_update(
        {'_id': 'rev'}, {'$inc': {'n': 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    n = int(doc['n'])
    try:
        from app.utils.cache import cache
        cache.set('chat:rev', n, timeout=1)
    except Exception:
        pass
    return n


def current_rev():
    """The latest change number (cached for a few seconds; the database is the truth)."""
    try:
        from app.utils.cache import cache
        n = cache.get('chat:rev')
        if n is not None:
            return int(n)
    except Exception:
        pass
    from mongoengine.connection import get_db
    doc = get_db()['chat_counters'].find_one({'_id': 'rev'})
    n = int(doc['n']) if doc else 0
    try:
        from app.utils.cache import cache
        cache.set('chat:rev', n, timeout=1)
    except Exception:
        pass
    return n


def next_seq(conv_id):
    """The next message number inside one conversation (1, 2, 3 ...)."""
    from mongoengine.connection import get_db
    doc = get_db()['chat_conversations'].find_one_and_update(
        {'_id': conv_id}, {'$inc': {'last_seq': 1}}, return_document=ReturnDocument.AFTER,
        projection={'last_seq': 1})
    return int(doc['last_seq'])


class Conversation(me.Document):
    """A private chat between two people, or a group."""
    meta = {'collection': 'chat_conversations', 'strict': False,
            'indexes': ['member_ids', '-rev',
                        {'fields': ['direct_key'], 'unique': True, 'sparse': True}]}

    kind        = me.StringField(choices=('direct', 'group'), required=True)
    direct_key  = me.StringField(max_length=60)          # "<uid>_<uid>" sorted, direct chats only
    member_ids  = me.ListField(me.StringField())          # active members
    admin_ids   = me.ListField(me.StringField())          # group admins
    name        = me.StringField(max_length=80)
    description = me.StringField(max_length=400)
    photo       = me.StringField()                        # small data URI (jpeg/png/webp)
    photo_v     = me.IntField(default=0)
    created_by  = me.StringField()
    created_at  = me.DateTimeField(default=datetime.utcnow)
    last_seq    = me.IntField(default=0)
    last_at     = me.DateTimeField(default=datetime.utcnow)
    last_preview = me.DictField()                         # {text, sender_id, sender, kind, deleted}
    pinned_msg  = me.StringField()                        # message pinned at the top
    pinned_prev = me.DictField()                          # {seq, text, file} of the pinned message
    prev_seq    = me.IntField(default=0)                  # seq of the message in last_preview
    rev         = me.IntField(default=0)


class ChatMember(me.Document):
    """One person's place in one conversation: what they read, mute, pin."""
    meta = {'collection': 'chat_members', 'strict': False,
            'indexes': [{'fields': ['user_id', 'conv_id'], 'unique': True},
                        ('conv_id', 'rev'), ('user_id', 'rev')]}

    user_id       = me.StringField(required=True)
    conv_id       = me.ObjectIdField(required=True)
    active        = me.BooleanField(default=True)
    joined_seq    = me.IntField(default=0)       # sees messages after this one
    left_seq      = me.IntField()                # left / removed: sees nothing after this one
    last_read_seq = me.IntField(default=0)
    delivered_seq = me.IntField(default=0)
    mention_seqs  = me.ListField(me.IntField())  # unread messages that tag this person
    muted         = me.BooleanField(default=False)
    pinned        = me.BooleanField(default=False)
    archived      = me.BooleanField(default=False)
    marked_unread = me.BooleanField(default=False)   # "mark as unread": only for me, the sender's ticks stay
    left_prev     = me.DictField()               # what the list shows after leaving: frozen at that moment
    left_at       = me.DateTimeField()
    left_name     = me.StringField(max_length=80)  # the group's name when this person left
    rev           = me.IntField(default=0)


class Attachment(me.EmbeddedDocument):
    file_id = me.StringField(required=True)
    name    = me.StringField(max_length=200)
    size    = me.IntField(default=0)
    kind    = me.StringField(max_length=12)      # image | pdf | word | excel | ppt | text
    mime    = me.StringField(max_length=100)
    w       = me.IntField()
    h       = me.IntField()
    thumb   = me.BooleanField(default=False)


class ChatMessage(me.Document):
    meta = {'collection': 'chat_messages', 'strict': False,
            'indexes': [('conv_id', '-seq'), 'rev', 'crev', ('starred_by', '-created_at'),
                        ('conv_id', 'attachments.kind', '-seq'),
                        'attachments.file_id',
                        {'fields': ['sender_id', 'client_id'], 'unique': True,
                         'partialFilterExpression': {'client_id': {'$type': 'string'}}}]}

    conv_id     = me.ObjectIdField(required=True)
    seq         = me.IntField(required=True)
    kind        = me.StringField(default='text')   # text | system
    sender_id   = me.StringField()
    sender_name = me.StringField(max_length=100)
    client_id   = me.StringField(max_length=40)    # set by the browser, so a retry is not sent twice
    text        = me.StringField(max_length=4000, default='')
    mentions    = me.ListField(me.StringField())
    attachments = me.EmbeddedDocumentListField(Attachment)
    reply_to    = me.DictField()                    # {id, seq, sender_id, sender, text, kind}
    forwarded   = me.BooleanField(default=False)
    reactions   = me.DictField()                    # {"👍": ["uid", ...]}
    starred_by  = me.ListField(me.StringField())
    system      = me.DictField()                    # {action, by, users, name}
    created_at  = me.DateTimeField(default=datetime.utcnow)
    edited_at   = me.DateTimeField()
    deleted     = me.BooleanField(default=False)
    crev        = me.IntField(default=0)            # change number when created
    rev         = me.IntField(default=0)            # change number of the last change


class ChatFile(me.Document):
    """The bytes of one attached file. Kept apart so messages stay light."""
    meta = {'collection': 'chat_files', 'strict': False, 'indexes': [('owner_id', '-created_at'), 'conv_ids']}

    MAX_BYTES = 15 * 1024 * 1024   # one MongoDB document holds at most 16MB

    owner_id    = me.StringField(required=True)
    conv_ids    = me.ListField(me.StringField())   # conversations whose members may open it
    name        = me.StringField(max_length=200)
    mime        = me.StringField(max_length=100)
    kind        = me.StringField(max_length=12)
    size        = me.IntField(default=0)
    data        = me.BinaryField(required=True)
    thumb       = me.BinaryField()                 # small jpeg preview of an image
    w           = me.IntField()
    h           = me.IntField()
    created_at  = me.DateTimeField(default=datetime.utcnow)
