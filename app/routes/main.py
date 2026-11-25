import types
from datetime import date, timedelta, datetime
from urllib.parse import urlparse

from flask import Blueprint, render_template, jsonify, redirect, request, session, url_for, send_from_directory, g
import os as _os
from flask_login import login_required, current_user
from app.utils.cache import cache

from app.models.asset import Asset
from app.models.task import Task

main_bp = Blueprint('main', __name__)


@main_bp.route('/sw.js')
def service_worker():
    from flask import current_app
    resp = send_from_directory(
        _os.path.join(current_app.root_path, 'static', 'js'),
        'sw.js',
        mimetype='application/javascript'
    )
    resp.headers['Service-Worker-Allowed'] = '/'
    resp.headers['Cache-Control'] = 'no-cache'
    return resp


@main_bp.route('/healthz')
def healthz():
    """Liveness probe — process is up and can serve HTTP. No DB access."""
    return {'status': 'ok'}, 200


@main_bp.route('/readyz')
def readyz():
    """Readiness probe — confirms the MongoDB connection is actually usable."""
    from mongoengine.connection import get_db
    try:
        get_db().command('ping')
    except Exception:
        return {'status': 'unavailable'}, 503
    return {'status': 'ok'}, 200


@main_bp.route('/set-lang/<code>')
def set_lang(code):
    if code in ('en', 'he'):
        session['lang'] = code
        session.permanent = True
    # Extract only the path from the Referer to prevent open-redirect via a
    # spoofed Referer header pointing to an external host.
    ref = request.referrer or ''
    safe_back = '/' + urlparse(ref).path.replace('\\', '/').lstrip('/')
    return redirect(safe_back)


@main_bp.route('/api/ping')
@login_required
def ping():
    from datetime import datetime
    from app.models.user import User
    now = datetime.utcnow()
    ls  = current_user.last_seen
    if ls is None or (now - ls).total_seconds() > 15:
        User.objects(id=current_user.id).update_one(set__last_seen=now)
        current_user.last_seen = now
    return jsonify({'ok': True})




@main_bp.route('/api/user-activity')
@login_required
def user_activity_api():
    if not current_user.is_admin:
        return jsonify({'ok': False}), 403
    _hit = cache.get('user_activity_api')
    if _hit is not None:
        return jsonify(_hit)
    from app.models.user import User
    now_utc = datetime.utcnow()
    result = []
    for u in User.objects.order_by('-last_seen').only('id', 'name', 'role', 'last_seen', 'last_login'):
        if u.last_seen:
            diff = (now_utc - u.last_seen).total_seconds()
            if diff < 35:
                status = 'online'
            elif diff < 600:
                status = 'away'
            else:
                status = 'offline'
            diff_min = int(diff / 60)
            diff_sec = int(diff)
        else:
            status = 'never'
            diff_min = None
            diff_sec = None
        result.append({
            'id':         str(u.id),
            'name':       u.name,
            'role':       u.role,
            'status':     status,
            'diff_sec':   diff_sec,
            'diff_min':   diff_min,
            'last_login': u.last_login.strftime('%d/%m') if u.last_login else None,
            'last_seen_utc': u.last_seen.strftime('%H:%M:%S') if u.last_seen else None,
        })
    payload = {'ok': True, 'users': result, 'now': now_utc.isoformat()}
    cache.set('user_activity_api', payload, timeout=10)
    return jsonify(payload)


@main_bp.route('/api/settings', methods=['GET'])
@login_required
def get_settings():
    from app.models.settings import AppSetting
    return jsonify(AppSetting.all_as_dict())


@main_bp.route('/api/settings', methods=['POST'])
@login_required
def save_settings():
    # same rules as Settings > Money & rates: super admin only, values within sane ranges
    if not current_user.is_super_admin:
        return jsonify({'ok': False, 'error': 'Forbidden'}), 403
    from app.models.settings import AppSetting
    from app.routes.settings_hub import RATE_FIELDS
    data = request.get_json(silent=True) or {}
    new = {}
    for key, lo, hi in RATE_FIELDS:
        if key in data:
            try:
                val = float(data[key])
            except (ValueError, TypeError):
                return jsonify({'ok': False, 'error': f'{key}: not a number'}), 400
            if not (lo <= val <= hi):
                return jsonify({'ok': False, 'error': f'{key} must be between {lo} and {hi}'}), 400
            new[key] = round(val, 6)
    changes = []
    for key, val in new.items():
        old = float(AppSetting.get(key))
        if abs(old - val) > 1e-9:
            AppSetting.set(key, val)
            changes.append(f'{key}: {old:g} \u2192 {val:g}')
    if changes:
        from app.utils.audit import audit
        audit('settings', 'rates', 'inventory page', '; '.join(changes))
        from app.routes.settings_hub import clear_rate_caches
        clear_rate_caches()
    return jsonify({'ok': True})



@cache.memoize(timeout=45)
def _expiring_estimates():
    from mongoengine import Q
    from app.models.estimate import Estimate
    from datetime import date, timedelta
    today = date.today()
    cutoff = today + timedelta(days=7)
    return list(Estimate.objects(
        Q(status='pending') & Q(record_type__ne='estimate') & Q(valid_until__lte=cutoff)
    ).order_by('valid_until').limit(8))


@cache.memoize(timeout=60)
def _dashboard_data():
    """All heavy dashboard computations — cached 60s, returns primitive types only."""
    from mongoengine import Q
    from app.models.estimate import Estimate
    from app.models.purchase import Purchase, ACTIVE_STATUSES, STATUSES as PURCHASE_STATUSES

    total_assets             = Asset.objects.count()
    open_tasks_count         = Task.objects(status__ne='done').count()
    pending_allocations_count= Estimate.objects(Q(status='pending') & Q(record_type__ne='estimate')).count()
    open_purchases_count     = Purchase.objects(status__in=ACTIVE_STATUSES).count()

    dash_commitments = {str(r['_id']): r['total']
                        for r in Estimate._get_collection().aggregate([
                            {'$match': {'status': 'pending'}},   # active allocations AND estimates
                            {'$unwind': '$items'},
                            {'$match': {'items.asset': {'$exists': True, '$ne': None}}},
                            {'$group': {'_id': '$items.asset', 'total': {'$sum': '$items.quantity'}}},
                        ])}

    dash_in_purchase = {str(r['_id']): r['total']
                        for r in Purchase._get_collection().aggregate([
                            {'$match': {'status': {'$in': ACTIVE_STATUSES}}},
                            {'$unwind': '$items'},
                            {'$match': {'items.asset': {'$exists': True, '$ne': None}}},
                            {'$group': {'_id': '$items.asset', 'total': {'$sum': {'$max': [0, {'$subtract': [   # what is still on its way: ordered less received
                                {'$ifNull': ['$items.quantity', 0]}, {'$ifNull': ['$items.received_qty', 0]}]}]}}}},
                        ])}

    # Low stock — use projection only, store as dicts (picklable)
    low_stock_raw = []
    red_line_count = 0
    for a in Asset.objects(quantity__exists=True, quantity__ne=None).only(
        'id', 'component_id', 'serial_number', 'model', 'quantity', 'min_threshold', 'price_usd'
    ):
        stock     = a.quantity or 0
        committed = dash_commitments.get(str(a.id), 0)
        purchased = dash_in_purchase.get(str(a.id), 0)
        after     = stock + purchased - committed
        threshold = a.min_threshold if (a.min_threshold is not None and a.min_threshold > 0) else None
        if (threshold is not None and after <= threshold) or after < 0:
            red_line_count += 1
            low_stock_raw.append(dict(
                id=str(a.id), component_id=a.component_id, serial_number=a.serial_number,
                model=a.model, quantity=a.quantity, price_usd=a.price_usd,
                after=after, threshold=threshold, committed=committed, purchased=purchased,
            ))
    low_stock_raw.sort(key=lambda x: x['after'])
    low_stock_raw = low_stock_raw[:10]   # the ten that are shortest

    purchase_status_counts = {r['_id']: r['count']
                              for r in Purchase._get_collection().aggregate([
                                  {'$group': {'_id': '$status', 'count': {'$sum': 1}}}]) if r['_id']}
    purchases_pipeline = [(s, purchase_status_counts.get(s, 0)) for s in PURCHASE_STATUSES]

    _rows = list(Estimate._get_collection().aggregate([
        {'$match': {'status': 'pending'}},   # active allocations AND estimates
        {'$unwind': '$items'},
        {'$match': {'items.asset': {'$exists': True, '$ne': None}}},
        {'$group': {'_id': '$items.asset', 'committed': {'$sum': '$items.quantity'}}},
        {'$sort': {'committed': -1}},
        {'$limit': 6},
    ]))
    _asset_ids  = [r['_id'] for r in _rows if r.get('_id')]
    _assets_map = {
        str(a.id): dict(serial_number=a.serial_number, model=a.model,
                        quantity=a.quantity, component_id=a.component_id)
        for a in Asset.objects(id__in=_asset_ids).only('serial_number', 'model', 'quantity', 'component_id')
    }
    top_committed_raw = [
        {'asset': _assets_map[str(r['_id'])], 'committed': r['committed']}
        for r in _rows if r.get('_id') and str(r['_id']) in _assets_map
    ]

    return dict(
        total_assets=total_assets,
        open_tasks_count=open_tasks_count,
        pending_allocations_count=pending_allocations_count,
        open_purchases_count=open_purchases_count,
        low_stock_raw=low_stock_raw,
        red_line_count=red_line_count,
        purchases_pipeline=purchases_pipeline,
        top_committed_raw=top_committed_raw,
    )


@main_bp.route('/')
@login_required
def dashboard():
    if current_user.is_warehouse:
        return redirect(url_for('estimates.list_estimates'))

    from app.models.user import User

    today   = date.today()
    now_utc = datetime.utcnow()

    # ── Heavy data from cache (counts + aggregations) ─────────────────────────
    _d = _dashboard_data()

    # low_stock_assets: wrap dicts in SimpleNamespace so templates use dot notation
    low_stock_assets = [
        types.SimpleNamespace(
            id=x['id'], component_id=x['component_id'], serial_number=x['serial_number'],
            model=x['model'], quantity=x['quantity'], price_usd=x['price_usd'],
            _after=x['after'], _threshold=x['threshold'],
            _committed=x['committed'], _purchased=x['purchased'],
        ) for x in _d['low_stock_raw']
    ]

    # ── Live data ─────────────────────────────────────────────────────────────
    expiring_estimates = _expiring_estimates()

    # user list — cached 15s (no profile_photo — use separate cache)
    _users_raw = cache.get('_dash_users')
    if _users_raw is None:
        _users_raw = list(
            User.objects.only('id', 'name', 'last_seen', 'role', 'last_login')
                        .order_by('-last_seen')
        )
        cache.set('_dash_users', _users_raw, timeout=15)

    all_users = []
    for u in _users_raw:
        if u.last_seen:
            diff     = (now_utc - u.last_seen).total_seconds()
            status   = 'online' if diff < 35 else ('away' if diff < 600 else 'offline')
            diff_min = int(diff / 60)
        else:
            status, diff_min = 'never', None
        all_users.append({'user': u, 'status': status, 'diff_min': diff_min})

    # photos from shared cache (90s TTL) — no extra DB query
    from app.routes.tasks import _user_photos
    user_photos = _user_photos()

    # ── Recent activity feed ────────────────────────────────────────────────
    from app.utils.audit import activity_feed
    recent_activity = activity_feed(getattr(g, 't', {}), limit=12)

    return render_template('dashboard.html',
        total_assets=_d['total_assets'],
        open_tasks_count=_d['open_tasks_count'],
        pending_allocations_count=_d['pending_allocations_count'],
        open_purchases_count=_d['open_purchases_count'],
        low_stock_assets=low_stock_assets,
        red_line_count=_d['red_line_count'],
        purchases_pipeline=_d['purchases_pipeline'],
        top_committed=_d['top_committed_raw'],
        expiring_estimates=expiring_estimates,
        all_users=all_users,
        user_photos=user_photos,
        now_utc=now_utc,
        today=today,
        recent_activity=recent_activity,
    )


@main_bp.route('/activity/export')
@login_required
def export_activity():
    from flask import abort
    if not current_user.is_admin:
        abort(403)
    import io
    from flask import Response
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from app.models.activity import ActivityLog

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'פעילות'
    ws.sheet_view.rightToLeft = True

    headers = ['תאריך ושעה', 'פעולה', 'פירוט', 'בוצע ע"י']
    ws.append(headers)

    header_fill = PatternFill('solid', fgColor='1e293b')
    header_font = Font(bold=True, color='FFFFFF', size=11)
    center = Alignment(horizontal='center', vertical='center')
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center

    def _safe(v):
        s = str(v) if v else ''
        return ("'" + s) if s and s[0] in ('=', '+', '-', '@', '\t', '\r') else s

    from app.utils.audit import activity_feed
    for a in activity_feed(getattr(g, 't', {})):
        ws.append([
            a.created_at.strftime('%d/%m/%Y %H:%M') if a.created_at else '',
            _safe(a.action_label),
            _safe(a.description),
            _safe(a.performed_by),
        ])

    for col in ws.columns:
        max_len = max((len(str(cell.value or '')) for cell in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 6, 40)
        for cell in col[1:]:
            cell.alignment = center

    ws.row_dimensions[1].height = 24

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return Response(
        buf.read(),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename="activity_history.xlsx"'}
    )
