import mongoengine as me
from datetime import datetime


class DeliverableFile(me.Document):
    """The order output (a PDF) of one deliverable. Kept in the database and not on the server's
    disk, so it survives restarts, is served by every pod and is included in the full backup."""
    meta = {'collection': 'deliverable_files'}

    MAX_BYTES = 15 * 1024 * 1024   # a MongoDB document holds at most 16MB

    deliverable = me.ObjectIdField(primary_key=True)
    filename    = me.StringField(max_length=255, required=True)
    size        = me.IntField(default=0)
    data        = me.BinaryField(required=True)
    uploaded_at = me.DateTimeField(default=datetime.utcnow)
    uploaded_by = me.StringField(max_length=100)


def read_pdf(f):
    """(filename, bytes, None) for a posted PDF, (None, None, error_key) when it is not acceptable,
    (None, None, None) when nothing was chosen."""
    import os
    name = os.path.basename((f.filename or '').replace('\\', '/')).strip() if f else ''
    name = ''.join(c for c in name if c.isprintable())
    if not name:
        return None, None, None
    data = f.read(DeliverableFile.MAX_BYTES + 1)
    if len(data) > DeliverableFile.MAX_BYTES:
        return None, None, 'dlf_err_size'
    if not name.lower().endswith('.pdf') or not data.startswith(b'%PDF-'):
        return None, None, 'dlf_err_type'
    if len(name) > 200:
        name = name[:196] + '.pdf'
    return name, data, None
