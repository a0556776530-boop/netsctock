import mongoengine as me
from datetime import datetime


class AuditLog(me.Document):
    """Who did what, and when. Written by app.utils.audit.audit() from every
    route that changes data. Separate from the dashboard activity feed."""

    meta = {
        'collection': 'audit_log',
        'indexes': ['-at', 'action', 'user_name', 'area'],
        'ordering': ['-at'],
    }

    RETENTION_DAYS = 730  # two years

    at         = me.DateTimeField(default=datetime.utcnow)
    user_name  = me.StringField(max_length=100)
    user_id    = me.StringField(max_length=40)
    area       = me.StringField(max_length=30)    # inventory | purchases | deliverables | allocations | pools | users | settings | system
    action     = me.StringField(max_length=40)    # create | update | delete | status | import | reset | login | backup ...
    target     = me.StringField(max_length=200)   # what was touched, e.g. an item's Product ID
    details    = me.StringField(max_length=2000)  # human readable: "price 100 -> 120"
    ip         = me.StringField(max_length=60)
