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


def load_bundled(folder):
    """Put the system file that ships with this version into the database.
    A slot is filled when it is empty, or replaced when what is there came from an earlier
    version (uploaded_by == BUNDLED_BY) and differs. A file a person uploaded is never touched.
    Returns the kinds that were written."""
    import os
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
        if cur is not None and (cur.uploaded_by != BUNDLED_BY or cur.data == data):
            continue
        # upsert: two server workers start together and may both get here
        SystemDoc.objects(kind=kind).update_one(
            upsert=True, set__filename=f'{BUNDLED_NAME}.{kind}', set__size=len(data), set__data=data,
            set__uploaded_at=datetime.utcnow(), set__uploaded_by=BUNDLED_BY)
        done.append(kind)
    return done
