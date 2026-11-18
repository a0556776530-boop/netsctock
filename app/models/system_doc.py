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
