import mongoengine as me
from datetime import datetime

STATUSES = ['Requirement Created', 'Budget Received', 'Order Signed', 'בוטל']

STATUS_COLORS = {
    'Requirement Created': '#0284c7',
    'Budget Received':     '#16a34a',
    'Order Signed':        '#2563eb',
    'בוטל':                '#dc2626',
}


class Deliverable(me.Document):
    """A "תוצר": outside professionals brought in for daily work. Belongs to the
    purchasing area but is tracked on its own (no stock items)."""
    meta = {
        'collection': 'deliverables',
        'strict': False,
        'ordering': ['-created_at'],
        'indexes': ['-created_at', 'status'],
    }

    name        = me.StringField(required=True, max_length=200)     # task name
    status      = me.StringField(default='Requirement Created')
    budget_date = me.DateTimeField()                                # date the budget was received
    amount      = me.FloatField()
    currency    = me.StringField(default='ILS')
    emf         = me.StringField(max_length=200)
    requirement = me.StringField(max_length=200)
    order       = me.StringField(max_length=200)
    notes       = me.StringField(max_length=2000)
    # the order output PDF - its bytes are in DeliverableFile, only what the lists show is here
    file_name   = me.StringField(max_length=255)
    file_size   = me.IntField()
    file_at     = me.DateTimeField()
    file_by     = me.StringField(max_length=100)
    created_at  = me.DateTimeField(default=datetime.utcnow)
    created_by  = me.ReferenceField('User')
