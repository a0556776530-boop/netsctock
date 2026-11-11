"""One call to record an action in the activity log (Settings > Activity log).

    audit('inventory', 'update', asset.serial_number, 'price 100 -> 120')

Never raises: logging must not break the action that is being logged."""
from datetime import datetime, timedelta

_last_purge = [datetime.min]


def _fmt(v):
    if v is None or v == '':
        return '—'
    if isinstance(v, float):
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
