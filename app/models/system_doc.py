import mongoengine as me
from datetime import datetime


class SystemDoc(me.Document):
    """The system file (תיק מערכת), kept in the database so it survives restarts and
    is included in the full backup. One row per format: 'pdf' to read, 'docx' to edit."""
    meta = {'collection': 'system_docs'}

    KINDS = {
        'pdf':  {'ext': ('.pdf',),  'mime': 'application/pdf', 'magic': b'%PDF'},
        'docx': {'ext': ('.docx',), 'mime': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                 'magic': b'PK\x03\x04'},
    }
    MAX_BYTES = 15 * 1024 * 1024   # a MongoDB document holds at most 16MB

    kind         = me.StringField(primary_key=True, choices=list(KINDS))
    filename     = me.StringField(max_length=255, required=True)
    size         = me.IntField(default=0)
    data         = me.BinaryField(required=True)
    uploaded_at  = me.DateTimeField(default=datetime.utcnow)
    uploaded_by  = me.StringField(max_length=100)


# The system file that ships inside the image (app/system_docs/system_file.pdf / .docx).
BUNDLED_BY = 'עדכון גרסה'
BUNDLED_NAME = 'תיק_מערכת_NetStock'


def _build_date():
    """The day this version was built (BUILD_DATE=YYYY-MM-DD, set in the image), or None."""
    import os
    from datetime import date
    try:
        return date.fromisoformat((os.environ.get('BUILD_DATE') or '').strip())
    except ValueError:
        return None


def load_bundled(folder, build_date=None):
    """Put the system file that ships with this version into the database.
    A slot is written when it is empty, or when what is there differs and either
      - came from an earlier version (uploaded_by == BUNDLED_BY), or
      - was uploaded by a person BEFORE the day this version was built, so the shipped
        edition is newer than it.
    A file a person uploads after the version was built (from the build day on) is never touched.
    Returns the kinds that were written."""
    import os
    build_date = build_date or _build_date()
    done = []
    for kind, spec in SystemDoc.KINDS.items():
        path = os.path.join(folder, f'system_file.{kind}')
        if not os.path.isfile(path):
            continue
        with open(path, 'rb') as f:
            data = f.read()
        if not data.startswith(spec['magic']) or len(data) > SystemDoc.MAX_BYTES:
            continue
        cur = SystemDoc.objects(kind=kind).first()
        if cur is not None:
            if cur.data == data:
                continue
            older_upload = bool(build_date and cur.uploaded_at and cur.uploaded_at.date() < build_date)
            if cur.uploaded_by != BUNDLED_BY and not older_upload:
                continue   # a person uploaded it after this version was built - keep theirs
        # upsert: two server workers start together and may both get here
        SystemDoc.objects(kind=kind).update_one(
            upsert=True, set__filename=f'{BUNDLED_NAME}.{kind}', set__size=len(data), set__data=data,
            set__uploaded_at=datetime.utcnow(), set__uploaded_by=BUNDLED_BY)
        done.append(kind)
    return done


# ── The in-system edition: the system file as an editable page ───────────────
class SystemText(me.Document):
    """The system file as HTML, read and edited inside the system (one row, id 'main').
    source: 'bundled' = came with a version update and nobody edited it since; 'edited' = a person saved it.
    pending_*: a newer edition that came with an update while the page held a person's edits -
    it waits for a super admin to switch to it, so an update never overwrites someone's work."""
    meta = {'collection': 'system_text', 'strict': False}
    MAX_CHARS = 8 * 1024 * 1024

    key          = me.StringField(primary_key=True, default='main')
    html         = me.StringField(required=True)
    rev          = me.IntField(default=1)          # +1 on every save, guards against two editors at once
    source       = me.StringField(default='bundled')
    updated_at   = me.DateTimeField(default=datetime.utcnow)
    updated_by   = me.StringField(max_length=100)
    pending_html = me.StringField()
    pending_at   = me.DateTimeField()


class SystemTextVersion(me.Document):
    """An earlier state of the page - kept so any save, restore or update can be undone."""
    meta = {'collection': 'system_text_versions', 'strict': False, 'ordering': ['-saved_at'],
            'indexes': ['-saved_at']}
    KEEP = 30

    html     = me.StringField(required=True)
    rev      = me.IntField()
    saved_at = me.DateTimeField(default=datetime.utcnow)
    saved_by = me.StringField(max_length=100)
    note     = me.StringField(max_length=200)

    @classmethod
    def keep(cls, html, rev, by, note):
        cls(html=html, rev=rev, saved_at=datetime.utcnow(), saved_by=by, note=note).save()
        old = [v.id for v in cls.objects.only('id').order_by('-saved_at').skip(cls.KEEP)]
        if old:
            cls.objects(id__in=old).delete()


def save_text(html, by, base_rev=None, note='edit', source='edited'):
    """Store a new state of the page. The state it replaces goes to the versions.
    Returns the new rev, or None when someone else saved since base_rev (nothing is written)."""
    cur = SystemText.objects(key='main').first()
    if cur is None:
        try:
            SystemText(key='main', html=html, rev=1, source=source, updated_at=datetime.utcnow(),
                       updated_by=by).save(force_insert=True)
        except me.NotUniqueError:
            return None   # another server worker wrote it at the same moment
        return 1
    if base_rev is not None and int(base_rev) != (cur.rev or 1):
        return None
    if cur.html == html and cur.source == source:
        return cur.rev
    new_rev = (cur.rev or 1) + 1
    # compare-and-set on rev: two saves at the same moment cannot both win
    ok = SystemText.objects(key='main', rev=cur.rev).update_one(
        set__html=html, set__rev=new_rev, set__source=source,
        set__updated_at=datetime.utcnow(), set__updated_by=by)
    if not ok:
        return None
    SystemTextVersion.keep(cur.html, cur.rev, cur.updated_by, note)
    return new_rev


def load_bundled_text(folder):
    """Put the in-system edition that ships with this version (system_file.html) in place.
    - nothing there yet, or what is there came from an earlier update -> the new edition goes in
      (the old one is kept in the versions);
    - a person edited the page -> it is NOT touched; the new edition waits as 'pending' until a
      super admin switches to it from the page.
    Returns 'loaded', 'pending' or None."""
    import os
    path = os.path.join(folder, 'system_file.html')
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as f:
        html = f.read()
    from app.utils.html_clean import clean_html
    html = clean_html(html)
    if not html.strip() or len(html) > SystemText.MAX_CHARS:
        return None
    cur = SystemText.objects(key='main').first()
    if cur is not None and cur.html == html:
        return None
    if cur is None or cur.source == 'bundled':
        return 'loaded' if save_text(html, BUNDLED_BY, note='update', source='bundled') else None
    if cur.pending_html == html:
        return None
    SystemText.objects(key='main').update_one(set__pending_html=html, set__pending_at=datetime.utcnow())
    return 'pending'
