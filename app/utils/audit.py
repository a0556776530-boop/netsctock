"""One call to record an action in the activity log (Settings > Activity log).

    audit('inventory', 'update', asset.serial_number, 'price 100 -> 120')

Never raises: logging must not break the action that is being logged."""
from datetime import datetime, timedelta

_last_purge = [datetime.min]


def _fmt(v):
    if v is None or v == '':
        return '—'
    if isinstance(v, float):
        if v != v or v in (float('inf'), float('-inf')):
            return str(v)
        return ('{:,.2f}'.format(v)).rstrip('0').rstrip('.') if v != int(v) else '{:,}'.format(int(v))
    return str(v)


FIELD_HE = {
    'Product ID': 'מק"ט יצרן', 'Component ID': 'מק"ט רכיב',
    'Description': 'תיאור', 'Manufacturer': 'יצרן', 'Category': 'קטגוריה',
    'Sub-category': 'תת-קטגוריה', 'Price USD': 'מחיר $', 'Price NIS': 'מחיר ₪',
    'Red line': 'קו אדום', 'Notes': 'הערות', 'Name': 'שם', 'name': 'שם',
    'title': 'תפקיד', 'Status': 'סטטוס', 'Amount': 'סכום',
    'Currency': 'מטבע', 'Requirement': 'מספר דרישה', 'Order': 'מספר הזמנה',
    'Estimate no.': "מס' Estimate", 'BOM file': 'קובץ BOM', 'Order file': 'קובץ פלט הזמנה',
    'Items': 'פריטים', 'Budget date': 'תאריך קבלת תקציב',
    'Project': 'פרויקט', 'Number': 'מספר', 'Total USD': 'סה"כ $', 'Total NIS': 'סה"כ ₪',
    'Warehouse notes': 'הערות למחסנאי', 'Pool': 'פול',
}


def _label(k, labels):
    if k in labels:
        return labels[k]
    try:
        from flask import g
        if getattr(g, 'lang', 'en') == 'he':
            return FIELD_HE.get(k, k)
    except Exception:
        pass
    return k


def diff(before, after, labels=None):
    """'price 100 -> 120; qty 3 -> 5' for the keys whose values differ."""
    labels = labels or {}
    parts = []
    for k, old in before.items():
        new = after.get(k)
        if (old or None) != (new or None) and str(old) != str(new):
            parts.append(f'{_label(k, labels)}: {_fmt(old)} → {_fmt(new)}')
    return '; '.join(parts)


def summary(values, labels=None):
    """'Name: X; Amount: 5,000' - the non-empty fields of a new record."""
    labels = labels or {}
    return '; '.join(f'{_label(k, labels)}: {_fmt(v)}' for k, v in values.items() if v not in (None, '', 0))


def audit(area, action, target='', details='', user=None):
    try:
        from flask import request
        from flask_login import current_user
        from app.models.audit import AuditLog
        u = user
        if u is None:
            try:
                u = current_user._get_current_object() if current_user.is_authenticated else None
            except Exception:
                u = None
        ip = ''
        try:
            ip = (request.headers.get('X-Forwarded-For', '') or request.remote_addr or '').split(',')[0].strip()
        except Exception:
            pass
        AuditLog(
            user_name=getattr(u, 'name', None) or '',
            user_id=str(getattr(u, 'id', '') or ''),
            area=area, action=action,
            target=(target or '')[:200], details=(details or '')[:2000], ip=ip[:60],
        ).save()
        now = datetime.utcnow()
        if now - _last_purge[0] > timedelta(hours=6):
            _last_purge[0] = now
            AuditLog.objects(at__lt=now - timedelta(days=AuditLog.RETENTION_DAYS)).delete()
    except Exception:
        pass


AREA_ICONS = {
    'inventory': 'bi-cpu', 'purchases': 'bi-bag', 'deliverables': 'bi-person-workspace',
    'allocations': 'bi-clipboard2-data', 'pools': 'bi-wallet2', 'users': 'bi-people',
    'settings': 'bi-gear', 'system': 'bi-hdd-stack',
}
AREA_COLORS = {
    'inventory': '#0d6efd', 'purchases': '#7c3aed', 'deliverables': '#0891b2', 'allocations': '#198754',
    'pools': '#b45309', 'users': '#475569', 'settings': '#dc2626', 'system': '#0f172a',
}
ACTION_ICONS = {'withdrawn': 'bi-check2-circle', 'issued': 'bi-box-seam', 'restore': 'bi-arrow-counterclockwise',
                'delete': 'bi-trash3', 'import': 'bi-file-earmark-arrow-up', 'reset': 'bi-arrow-repeat',
                'sysdoc': 'bi-journal-richtext', 'sysdoc_delete': 'bi-journal-x',
                'budget': 'bi-cash-coin', 'price_sync': 'bi-arrow-repeat', 'file': 'bi-file-earmark-pdf',
                'file_delete': 'bi-file-earmark-x'}
FEED_SKIP = ('login', 'backup')


def activity_feed(t, limit=None):
    """The dashboard's 'Recent activity': everything from the activity log (except sign-ins
    and backups), plus the older dashboard entries recorded before the log existed."""
    from types import SimpleNamespace
    from app.models.audit import AuditLog
    from app.models.activity import ActivityLog
    out = []
    qs = AuditLog.objects(action__nin=FEED_SKIP).order_by('-at', '-id')
    if limit:
        qs = qs.limit(limit)
    for e in qs:
        label = t.get(f'feed_{e.area}_{e.action}') or (
            t.get('area_' + (e.area or ''), e.area or '') + ' · ' + t.get('act_' + (e.action or ''), e.action or ''))
        desc = e.target or ''
        if e.details and e.action not in ('create',):
            short = e.details if len(e.details) <= 90 else e.details[:87] + '...'
            desc = f'{desc} · {short}' if desc else short
        out.append(SimpleNamespace(
            action_label=label, description=desc, performed_by=e.user_name, created_at=e.at,
            action_icon=ACTION_ICONS.get(e.action, AREA_ICONS.get(e.area, 'bi-circle')),
            action_color=AREA_COLORS.get(e.area, '#64748b')))
    first = AuditLog.objects.order_by('at').only('at').first()
    old = ActivityLog.objects(created_at__lt=first.at) if first else ActivityLog.objects
    old = old.order_by('-created_at')
    if limit:
        old = old.limit(limit)
    out.extend(old)
    out.sort(key=lambda a: a.created_at or datetime.min, reverse=True)
    return out[:limit] if limit else out
