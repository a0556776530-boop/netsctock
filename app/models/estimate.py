import mongoengine as me
from datetime import datetime


class EstimateItem(me.EmbeddedDocument):
    asset          = me.ReferenceField('Asset')
    quantity       = me.IntField(default=1)
    unit_price_usd = me.FloatField()

    @property
    def safe_asset(self):
        try:
            return self.asset
        except Exception:
            return None

    def line_total_nis(self, usd_rate, maintenance_factor=1.7, vat_factor=1.18):
        if not self.unit_price_usd:
            return 0.0
        return round(self.unit_price_usd * float(usd_rate) * maintenance_factor * vat_factor * self.quantity, 2)


class Estimate(me.Document):
    meta = {
        'collection': 'estimates',
        'strict': False,
        'index_background': True,
        'indexes': [
            'status',
            'record_type',
            'warehouse_status',
            'allocation_number',
            '-created_at',
            ('status', 'record_type'),
            ('status', 'record_type', 'valid_until'),
            {'fields': ['budget_purchase'], 'sparse': True},
            {'fields': ['budget_deliverable'], 'sparse': True},
        ],
    }

    allocation_number  = me.IntField(unique=True, sparse=True)
    status             = me.StringField(default='pending')
    record_type        = me.StringField(default='allocation')
    warehouse_status   = me.StringField(default='pending')
    warehouse_completed_at = me.DateTimeField()
    task_name          = me.StringField(max_length=200, required=True)
    project_name       = me.StringField(max_length=200)
    warehouse_notes    = me.StringField(max_length=1000)
    created_date       = me.DateField()
    valid_until        = me.DateField()
    usd_rate           = me.FloatField(default=3.0)
    maintenance_factor = me.FloatField(default=1.7)
    vat_factor         = me.FloatField()   # VAT at the time the allocation was made
    total_nis          = me.FloatField()
    total_usd          = me.FloatField()   # stored so list view doesn't need items
    created_by         = me.ReferenceField('User')
    created_at         = me.DateTimeField(default=datetime.utcnow)
    withdrawn_at       = me.DateTimeField()
    withdrawn_by       = me.StringField(max_length=100)
    warehouse_completed_by = me.StringField(max_length=100)
    restored_at        = me.DateTimeField()
    restored_by        = me.StringField(max_length=100)
    price_synced_at    = me.DateTimeField()                  # last sync to the inventory prices (UTC)
    price_synced_by    = me.StringField(max_length=100)
    price_synced_from  = me.FloatField()                     # total in shekels before that sync

    pool  = me.ReferenceField('Pool', null=True)
    items = me.EmbeddedDocumentListField(EstimateItem)

    # Budget: None = waiting, 'received' = linked to an order (purchase / deliverable),
    # 'not_received' = issued as an allocation without a budget.
    budget_status      = me.StringField(choices=('received', 'not_received'), null=True)
    budget_purchase    = me.ReferenceField('Purchase', null=True)
    budget_deliverable = me.ReferenceField('Deliverable', null=True)
    budget_ref_label   = me.StringField(max_length=300)   # kept if the order is deleted later
    budget_marked_at   = me.DateTimeField()
    budget_marked_by   = me.StringField(max_length=100)

    @property
    def budget_link(self):
        """The order this record's budget is linked to, as a dict, or None."""
        if self.budget_status != 'received':
            return None
        from flask import url_for
        for kind, field, ep in (('purchase', 'budget_purchase', 'purchases.detail'),
                                ('deliverable', 'budget_deliverable', 'deliverables.detail')):
            try:
                o = getattr(self, field)
            except Exception:
                o = None
            if isinstance(o, me.Document) and o.id:
                return {'kind': kind, 'name': o.name, 'emf': o.emf, 'requirement': o.requirement,
                        'order': o.order, 'url': url_for(ep, id=str(o.id)), 'missing': False}
        return {'kind': None, 'name': self.budget_ref_label or '—', 'emf': None, 'requirement': None,
                'order': None, 'url': None, 'missing': True}

    @property
    def vat(self):
        """The VAT this allocation was priced with. Older records did not store it:
        it is worked out from their own saved totals (falls back to 1.18)."""
        if self.vat_factor:
            return float(self.vat_factor)
        try:
            base = float(self.total_usd or 0) * float(self.usd_rate or 0) * float(self.maintenance_factor or 1.7)
            if base > 0 and self.total_nis:
                v = round(float(self.total_nis) / base, 2)
                if 1.0 <= v <= 2.0:
                    return v
        except Exception:
            pass
        return 1.18

    @property
    def formatted_total_usd(self):
        v = self.total_usd
        if v is None:
            # fallback: compute from items (only if items are loaded)
            try:
                v = sum((item.unit_price_usd or 0) * item.quantity for item in self.items)
            except Exception:
                return '—'
        return '${:,.2f}'.format(v) if v else '—'

    @property
    def formatted_total(self):
        if self.total_nis is None:
            return '—'
        return '{:,.2f} ₪'.format(float(self.total_nis))
