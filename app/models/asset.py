import mongoengine as me
from datetime import datetime


class AssetType(me.Document):
    meta = {'collection': 'asset_types'}

    name     = me.StringField(max_length=100, required=True)
    category = me.StringField(max_length=100)

    def __repr__(self):
        return f'<AssetType {self.name}>'


class Asset(me.Document):
    meta = {
        'collection': 'assets',
        'strict': False,
        'index_background': True,
        'indexes': [
            'status',
            'quantity',
            'component_id',
            'asset_type',        # filter assets by type
            '-created_at',       # default sort
            {'fields': ['price_usd'], 'sparse': True},  # estimates form filter
        ],
    }

    STATUSES = ['in_use', 'in_storage', 'assigned', 'faulty']
    STATUS_LABELS = {
        'in_use': 'בשימוש', 'in_storage': 'באחסון',
        'assigned': 'מוקצה', 'faulty': 'פגום',
    }
    STATUS_COLORS = {
        'in_use': 'success', 'in_storage': 'info',
        'assigned': 'primary', 'faulty': 'danger',
    }

    component_id   = me.StringField(max_length=50)
    serial_number  = me.StringField(max_length=100, required=True, unique=True, sparse=True)
    barcode        = me.StringField(max_length=100, sparse=True)
    asset_type     = me.ReferenceField('AssetType', db_field='asset_type_id')
    model          = me.StringField(max_length=150)
    manufacturer   = me.StringField(max_length=150)
    subcategory    = me.StringField(max_length=60)   # optional manual sub-group inside the category; blank = automatic
    status         = me.StringField(default='in_storage', choices=STATUSES)
    notes          = me.StringField()
    price          = me.FloatField()
    price_nis      = me.FloatField()
    price_usd      = me.FloatField()
    conversion_fee = me.FloatField()
    quantity       = me.IntField()
    min_threshold  = me.IntField()
    photo          = me.StringField()
    specs          = me.DictField()
    sort_order     = me.IntField()  # manual drag-and-drop position within its category; unset = falls back to created_at
    created_at     = me.DateTimeField(default=datetime.utcnow)
    updated_at     = me.DateTimeField(default=datetime.utcnow)

    def __repr__(self):
        return f'<Asset {self.serial_number}>'

    @property
    def status_label(self):
        return self.STATUS_LABELS.get(self.status, self.status)

    @property
    def status_color(self):
        return self.STATUS_COLORS.get(self.status, 'secondary')

    def _safe_ref(self, field):
        try:
            return getattr(self, field)
        except Exception:
            return None

    @property
    def safe_asset_type(self):
        return self._safe_ref('asset_type')


class AssetEvent(me.Document):
    meta = {
        'collection': 'asset_events',
        'ordering': ['-event_date'],
        'index_background': True,
        'indexes': [
            '-event_date',
            ('asset', '-event_date'),  # asset detail page: events for a specific asset
        ],
    }

    EVENT_TYPES = ['dismantled', 'moved', 'assigned', 'returned', 'repaired',
                   'created', 'retired', 'status_change']
    EVENT_LABELS = {
        'dismantled': 'פורק', 'moved': 'הועבר', 'assigned': 'הוקצה',
        'returned': 'הוחזר', 'repaired': 'תוקן', 'created': 'נוצר',
        'retired': 'הוצא משירות', 'status_change': 'סטטוס שונה',
    }
    EVENT_ICONS = {
        'dismantled': 'bi-tools', 'moved': 'bi-arrow-left-right',
        'assigned': 'bi-person-check', 'returned': 'bi-arrow-return-left',
        'repaired': 'bi-wrench', 'created': 'bi-plus-circle',
        'retired': 'bi-archive', 'status_change': 'bi-arrow-repeat',
    }

    asset             = me.ReferenceField('Asset', required=True, db_field='asset_id')
    event_type        = me.StringField(required=True)
    from_site         = me.ReferenceField('Site', db_field='from_site_id')
    to_site           = me.ReferenceField('Site', db_field='to_site_id')
    performed_by_user = me.ReferenceField('User', required=True, db_field='performed_by_id')
    notes             = me.StringField()
    event_date        = me.DateTimeField(default=datetime.utcnow)

    def __repr__(self):
        return f'<AssetEvent {self.event_type}>'

    def _safe_ref(self, field):
        try:
            return getattr(self, field)
        except Exception:
            return None

    @property
    def performer_name(self):
        try:
            return self.performed_by_user.name if self.performed_by_user else '—'
        except Exception:
            return '—'

    @property
    def safe_from_site(self):
        return self._safe_ref('from_site')

    @property
    def safe_to_site(self):
        return self._safe_ref('to_site')

    @property
    def safe_asset(self):
        return self._safe_ref('asset')

    @property
    def event_label(self):
        return self.EVENT_LABELS.get(self.event_type, self.event_type)

    @property
    def event_icon(self):
        return self.EVENT_ICONS.get(self.event_type, 'bi-circle')


class SubCategory(me.Document):
    """A named group inside a category (e.g. "ASR" inside "Routers"). The
    category owns the list; an Asset belongs to one by carrying its name in
    Asset.subcategory (the name is only meaningful together with the asset's
    category)."""
    meta = {
        'collection': 'sub_categories',
        'indexes': [{'fields': ['asset_type', 'name'], 'unique': True}],
    }

    asset_type = me.ReferenceField('AssetType', required=True, db_field='asset_type_id')
    name       = me.StringField(max_length=60, required=True)
    sort_order = me.IntField(default=0)
    created_at = me.DateTimeField(default=datetime.utcnow)
