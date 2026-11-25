import csv
import io

def _csv_safe(v):
    """Prevent spreadsheet formula injection."""
    s = str(v) if v is not None else ''
    if s and s[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + s
    return s
import json
from datetime import date, timedelta, datetime, timezone

from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, Response, jsonify, g
from mongoengine import Q
from mongoengine.errors import NotUniqueError
from flask_login import login_required, current_user

from app.models.estimate import Estimate, EstimateItem
from app.utils.audit import audit, diff
from app.models.asset import Asset, AssetType
from app.models.pool import Pool, PoolTransaction
from app.models.settings import AppSetting
from app.utils.mongo_helpers import get_or_404
from app import cache

estimates_bp = Blueprint('estimates', __name__, url_prefix='/estimates')

# Fields needed for list views — excludes heavy 'items' embedded list
_LIST_FIELDS = (
    'allocation_number', 'task_name', 'project_name',
    'created_date', 'valid_until', 'total_nis', 'total_usd',
    'status', 'record_type', 'warehouse_status', 'budget_status',
)

def _est_label(e):
    num = f'#{e.allocation_number} ' if e.allocation_number else ''
    return f'{num}{e.task_name}'


def _est_snap(e):
    return {'Name': e.task_name, 'Project': e.project_name, 'Number': e.allocation_number,
            'Items': sum(i.quantity or 0 for i in (e.items or [])), 'Total USD': e.total_usd,
            'Total NIS': e.total_nis, 'Warehouse notes': e.warehouse_notes,
            'Pool': getattr(e.pool, 'name', None) if e.pool else None}


def _invalidate_list_cache():
    cache.delete('est_list_pending')
    cache.delete('est_list_budget')
    cache.delete('est_active_pools')
    # Commitments (inventory list + dashboard) count active allocations and estimates — refresh now
    try:
        from app.routes.assets import _assets_aggregations
        from app.routes.main import _dashboard_data, _expiring_estimates
        for fn in (_assets_aggregations, _dashboard_data, _expiring_estimates):
            cache.delete_memoized(fn)
    except Exception:
        pass


def _active_pools():
    hit = cache.get('est_active_pools')
    if hit is not None:
        return hit
    from mongoengine import Q as _Q
    from app.models.pool import Pool as _Pool
    pools = list(_Pool.objects(
        _Q(is_active=True) | _Q(is_active__exists=False)
    ).order_by('name').only('id', 'name', 'emf_number', 'currency', 'total_amount', 'consumed_amount'))
    cache.set('est_active_pools', pools, timeout=60)
    return pools


@cache.memoize(timeout=120)
def _priced_assets_for_form():
    """Every inventory item as a plain dict — cached 2 min, used by new/edit estimate forms.

    Items without a USD price are listed too (price 0, flagged no_price) so an item that is
    in stock can always be added; the form marks it so the missing price is visible."""
    types = {str(t.id): t.name for t in AssetType.objects.only('id', 'name')}
    out = []
    for a in Asset.objects.order_by('serial_number').no_dereference():
        ref = a.asset_type
        type_id = str(getattr(ref, 'id', ref)) if ref else ''   # DBRef, ObjectId or Document
        try:
            price = float(a.price_usd) if a.price_usd is not None else 0.0
        except (TypeError, ValueError):
            price = 0.0
        out.append({
            'id':            str(a.id),
            'component_id':  a.component_id or '',
            'serial_number': a.serial_number or '',
            'model':         a.model or '',
            'manufacturer':  a.manufacturer or '',
            'type':          types.get(type_id, ''),
            'price_usd':     price,
            'no_price':      not price,
            'quantity':      a.quantity if a.quantity is not None else 0,
        })
    return out


def _dense_max_allocation():
    """Find the highest allocation number that belongs to the main sequence.

    Sorts all allocation numbers and scans from the top. Whenever the gap
    between consecutive numbers exceeds 50, everything above the gap is
    treated as a manual outlier and ignored.  This ensures that an
    accidental high number (e.g. 1080 when the sequence was at 1018)
    does not permanently shift the counter.
    """
    nums = sorted([
        r['allocation_number']
        for r in Estimate._get_collection().find(
            {'allocation_number': {'$exists': True, '$ne': None}},
            {'allocation_number': 1, '_id': 0},
        )
        if isinstance(r.get('allocation_number'), int)
    ])
    if not nums:
        return 1000
    # Walk backwards; stop at the first gap > 50 (outlier boundary)
    for i in range(len(nums) - 1, 0, -1):
        if nums[i] - nums[i - 1] > 50:
            return nums[i - 1]
    return nums[-1]


def _next_allocation_number():
    """Return next suggested allocation number based on internal counter.

    Counter only advances when the user accepts the auto-suggestion.
    Manual overrides never shift it.
    """
    counter = int(AppSetting.get('alloc_counter') or 0)
    if counter == 0:
        # First use — seed from the dense max (ignore outliers)
        counter = _dense_max_allocation()
        AppSetting.set('alloc_counter', counter)

    proposed = counter + 1
    while Estimate.objects(allocation_number=proposed).first():
        proposed += 1
    return proposed


@estimates_bp.route('/')
@login_required
def list_estimates():
    estimates = cache.get('est_list_pending')
    if estimates is None:
        estimates = list(
            Estimate.objects(
                Q(status='pending') & Q(record_type__ne='estimate') & Q(warehouse_status__ne='completed')
            ).order_by('-created_at').only(*_LIST_FIELDS)
        )
        cache.set('est_list_pending', estimates, timeout=45)
    return render_template('estimates/list.html', estimates=estimates)


@estimates_bp.route('/budget')
@login_required
def list_budget_estimates():
    if not current_user.is_super_admin:
        abort(403)
    estimates = cache.get('est_list_budget')
    if estimates is None:
        estimates = list(
            Estimate.objects(record_type='estimate', status__ne='withdrawn')
                .order_by('-created_at').only(*_LIST_FIELDS)
        )
        cache.set('est_list_budget', estimates, timeout=45)
    return render_template('estimates/budget_list.html', estimates=estimates)


@estimates_bp.route('/history')
@login_required
def history():
    issued = Q(record_type__ne='estimate') & Q(warehouse_status='completed') & Q(status__ne='withdrawn')
    qs = Estimate.objects(Q(status='withdrawn') | issued)
    if not current_user.is_super_admin:
        qs = qs.filter(record_type__ne='estimate')
    estimates = list(qs)
    # newest closing first (withdrawn date, or the date the warehouse issued it)
    estimates.sort(key=lambda e: e.withdrawn_at or e.warehouse_completed_at or e.created_at or datetime.min, reverse=True)
    return render_template('estimates/history.html', estimates=estimates)


@estimates_bp.route('/check-allocation')
@login_required
def check_allocation():
    num        = request.args.get('num', type=int)
    if num and not 0 < num < 2 ** 31:
        return jsonify(exists=False)
    exclude_id = request.args.get('exclude', '')
    if not num:
        return jsonify(exists=False)
    from bson import ObjectId
    from bson.errors import InvalidId
    qs = Estimate.objects(allocation_number=num)
    if exclude_id:
        try:
            qs = qs.filter(id__ne=ObjectId(exclude_id))
        except (InvalidId, Exception):
            pass
    conflict = qs.only('task_name', 'status', 'record_type', 'warehouse_status').first()
    if conflict:
        t = getattr(g, 't', {})
        if conflict.status == 'withdrawn':
            where = t.get('alloc_where_withdrawn', 'withdrawn - in History')
        elif conflict.warehouse_status == 'completed':
            where = t.get('alloc_where_issued', 'issued by the warehouse - in History')
        elif conflict.record_type == 'estimate':
            where = t.get('alloc_where_estimate', 'a price estimate')
        else:
            where = t.get('alloc_where_active', 'active allocation')
        if conflict.record_type == 'estimate' and not current_user.is_super_admin:
            return jsonify(exists=True, task_name='', where=where, url='')
        return jsonify(exists=True, task_name=conflict.task_name, where=where,
                       url=url_for('estimates.detail', id=str(conflict.id)))
    return jsonify(exists=False)


@estimates_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new_estimate():
    if not current_user.can_edit:
        abort(403)
    usd_rate     = round(AppSetting.get('usd_base_rate') * AppSetting.get('bina_factor'), 6)
    vat_factor   = float(AppSetting.get('vat_factor') or 1.18)
    today        = date.today()
    validity     = today + timedelta(days=90)

    # Always build assets list (needed for both GET and POST re-render)
    assets_list  = _priced_assets_for_form()
    maint_factor = float(AppSetting.get('maintenance_factor') or 1.7)

    active_pools = _active_pools()

    def _rerender(error_msg, form_data):
        flash(error_msg, 'danger')
        return render_template('estimates/new.html',
                               assets_list=assets_list,
                               usd_rate=float(usd_rate),
                               maint_factor=maint_factor,
                               vat_factor=vat_factor,
                               today=today,
                               valid_until=validity,
                               next_num=form_data.get('next_num', _next_allocation_number()),
                               active_pools=active_pools,
                               prefill=form_data)

    if request.method == 'POST':
        task_name    = (request.form.get('task_name') or '').strip()[:200]
        project_name = (request.form.get('project_name') or '').strip()[:200]
        wh_notes     = (request.form.get('warehouse_notes') or '').strip()[:1000]
        items_raw    = request.form.get('items_json', '[]')
        alloc_raw    = (request.form.get('allocation_number') or '').strip()
        record_type  = request.form.get('record_type', 'allocation')
        pool_id      = (request.form.get('pool_id') or '').strip()

        suggested_raw = (request.form.get('alloc_suggested') or '').strip()
        suggested_num = int(suggested_raw) if suggested_raw.isdigit() else None

        try:
            _items_parsed = json.loads(items_raw) if isinstance(items_raw, str) else []
            if not isinstance(_items_parsed, list):
                _items_parsed = []
        except Exception:
            _items_parsed = []
        _form_data = {
            'task_name':    task_name,
            'project_name': project_name,
            'warehouse_notes': wh_notes,
            'items_parsed': _items_parsed,
            'alloc_num':    alloc_raw,
            'record_type':  record_type,
            'pool_id':      pool_id,
            'next_num':     int(alloc_raw[:10]) if alloc_raw.isdecimal() and 0 < int(alloc_raw[:10]) < 2 ** 31 else _next_allocation_number(),
            'suggested':    suggested_num,
        }

        if not task_name:
            return _rerender('חובה למלא שם מבקש.' if getattr(g, 'lang', 'he') == 'he' else 'Requester name is required.', _form_data)

        try:
            items_data = json.loads(items_raw)
        except (json.JSONDecodeError, TypeError):
            items_data = []

        next_num = _form_data['next_num']

        conflict = Estimate.objects(allocation_number=next_num).first()
        if conflict:
            return _rerender(
                (f'מספר {next_num} כבר תפוס. יש לבחור מספר אחר.' if getattr(g, 'lang', 'he') == 'he' else f'Number {next_num} is already in use. Please choose a different number.'),
                _form_data,
            )

        if record_type not in ('allocation', 'estimate'):
            record_type = 'allocation'

        selected_pool = Pool.objects(Q(id=pool_id) & (Q(is_active=True) | Q(is_active__exists=False))).first() if pool_id else None

        estimate = Estimate(
            allocation_number=next_num,
            task_name=task_name,
            project_name=project_name or None,
            warehouse_notes=wh_notes or None,
            created_date=today,
            valid_until=validity,
            usd_rate=usd_rate,
            maintenance_factor=maint_factor,
            vat_factor=vat_factor,
            record_type=record_type,
            pool=selected_pool,
            created_by=current_user._get_current_object(),
        )

        total_nis = 0.0
        for item in items_data:
            try:
                asset_id = str(item['asset_id'])
                qty      = max(1, int(item.get('quantity', 1)))
            except (KeyError, ValueError, TypeError):
                continue
            asset = Asset.objects(id=asset_id).first()
            if not asset:
                continue
            unit_usd = float(asset.price_usd or 0)   # an item without a price still goes in (at 0)
            line_nis  = round(unit_usd * float(usd_rate) * maint_factor * vat_factor * qty, 2)
            total_nis += line_nis
            estimate.items.append(EstimateItem(asset=asset, quantity=qty, unit_price_usd=unit_usd))

        if not estimate.items:
            return _rerender('לא ניתן לשמור בלי פריטים. הוסף לפחות פריט אחד.', _form_data)

        estimate.total_nis = round(total_nis, 2)
        estimate.total_usd = round(sum((item.unit_price_usd or 0) * item.quantity for item in estimate.items), 2)
        try:
            estimate.save()
        except NotUniqueError:
            estimate.allocation_number = _next_allocation_number()
            try:
                estimate.save()
            except NotUniqueError:
                flash('מספר הקצאה נתפס במקביל. נסה שוב.', 'danger')
                return redirect(url_for('estimates.new_estimate'))
        _invalidate_list_cache()

        from app.utils.activity import log_activity
        log_activity(
            'estimate_created' if record_type == 'estimate' else 'allocation_created',
            f'{task_name} (#{estimate.allocation_number})',
            current_user,
        )

        if selected_pool:
            from app.utils.price_sync import link_pool
            link_pool(estimate, selected_pool, current_user._get_current_object())

        # Advance counter ONLY when user accepted the auto-suggestion.
        # Manual overrides (higher or lower) are saved as-is but never
        # shift the counter — next suggestion stays coherent.
        suggested = _form_data.get('suggested')
        if suggested and next_num == suggested:
            AppSetting.set('alloc_counter', next_num)

        audit('allocations', 'create', _est_label(estimate),
              f"{'estimate' if record_type == 'estimate' else 'allocation'}; {len(estimate.items)} lines; total ${estimate.total_usd or 0:,.2f}")
        flash(f'"{task_name}" נשמר.' if getattr(g, 'lang', 'he') == 'he' else f'"{task_name}" saved.', 'success')
        if record_type == 'estimate':
            return redirect(url_for('estimates.list_budget_estimates'))
        return redirect(url_for('estimates.list_estimates'))

    # GET
    return render_template('estimates/new.html',
                           assets_list=assets_list,
                           usd_rate=float(usd_rate),
                           maint_factor=maint_factor,
                           vat_factor=vat_factor,
                           today=today,
                           valid_until=validity,
                           next_num=_next_allocation_number(),
                           active_pools=active_pools,
                           prefill=None)


@estimates_bp.route('/<id>')
@login_required
def detail(id):
    estimate = get_or_404(Estimate, id)
    rec_type = getattr(estimate, 'record_type', 'allocation') or 'allocation'
    # Budget estimates are super-admin only
    if rec_type == 'estimate' and not current_user.is_super_admin:
        abort(403)
    # Warehouse workers can only view allocations
    if current_user.is_warehouse and rec_type != 'allocation':
        abort(403)
    sync = None
    if current_user.can_edit:
        from app.utils.price_sync import sync_preview
        sync = sync_preview(estimate.id)
    return render_template('estimates/detail.html', estimate=estimate, vat_factor=estimate.vat, sync=sync,
                           pool_charged=_pool_charged(estimate), can_budget=_can_budget(estimate))


@estimates_bp.route('/<id>/sync-prices', methods=['POST'])
@login_required
def sync_prices(id):
    """Bring this allocation / estimate to the prices the inventory shows now (only when asked to)."""
    if not current_user.can_edit:
        abort(403)
    estimate = get_or_404(Estimate, id)
    if estimate.record_type == 'estimate' and not current_user.is_super_admin:
        abort(403)
    t = getattr(g, 't', {})
    back = redirect(url_for('estimates.detail', id=str(estimate.id)))
    from app.utils.price_sync import sync_apply
    mode = 'full' if request.form.get('mode') == 'full' else 'prices'
    result, plan = sync_apply(estimate.id, mode, request.form.get('token') or '', current_user.name)
    if result == 'done':
        _invalidate_list_cache()
        parts = [f"{_fmt2(plan['old_nis'])} -> {_fmt2(plan['new_nis'])} NIS"]
        parts += [f"pool {p}: {_fmt2(o)} -> {_fmt2(n)}" for p, o, n in plan['pool_changes']]
        if plan['rates_changed']:
            o, n = plan['old'], plan['new']
            parts.append(f"rate {o['rate']:g} -> {n['rate']:g}, factor {o['maint']:g} -> {n['maint']:g}, VAT {o['vat']:g} -> {n['vat']:g}")
        parts += [f"{x['pn']}: ${_fmt2(x['old_usd'])} -> ${_fmt2(x['new_usd'])}" for x in plan['lines'] if x['usd_changed']]
        audit('allocations', 'price_sync', _est_label(estimate), '; '.join(parts))
        msg = t.get('sync_done', 'Synced: {o} -> {n} NIS.').format(o=_fmt2(plan['old_nis']), n=_fmt2(plan['new_nis']))
        if plan['pool_changes']:
            msg += ' ' + t.get('sync_done_pools', 'Pool charge updated: {p}.').format(p=', '.join(c[0] or '' for c in plan['pool_changes']))
        if plan['n_kept']:
            msg += ' ' + t.get('sync_done_kept', '{k} lines kept their price.').format(k=plan['n_kept'])
        flash(msg, 'success')
    else:
        key, cat = {'same': ('sync_same', 'info'), 'closed': ('sync_closed', 'warning')}.get(result, ('sync_stale', 'warning'))
        flash(t.get(key, 'Nothing was changed.'), cat)
    return back


def _fmt2(v):
    return f'{float(v or 0):,.2f}'


def _pool_charged(estimate):
    """Is this allocation linked to / charged to any pool?"""
    if Pool.objects(transactions__estimate=estimate.id).only('id').first():
        return True
    try:
        return bool(estimate.pool)
    except Exception:
        return False


def _guard_estimate(estimate):
    """Price estimates belong to the super admin only - also by a direct link or a direct request."""
    if estimate.record_type == 'estimate' and not current_user.is_super_admin:
        abort(403)


@estimates_bp.route('/<id>/withdraw', methods=['POST'])
@login_required
def withdraw(id):
    if not current_user.can_edit:
        abort(403)
    estimate = get_or_404(Estimate, id)
    _guard_estimate(estimate)
    if estimate.status != 'pending':
        flash('לא ניתן לבצע פעולה זו — ההקצאה אינה במצב פעיל.', 'warning')
        return redirect(url_for('estimates.detail', id=str(estimate.id)))
    estimate.status       = 'withdrawn'
    israel_tz = timezone(timedelta(hours=3))
    estimate.withdrawn_at = datetime.now(israel_tz).replace(tzinfo=None)
    estimate.withdrawn_by = current_user.name
    estimate.save()
    _invalidate_list_cache()
    audit('allocations', 'withdrawn', _est_label(estimate), '')
    flash(f'{estimate.allocation_number} סומן כנמשך ועבר להיסטוריה.' if getattr(g, 'lang', 'he') == 'he' else f'{estimate.allocation_number} marked as withdrawn and moved to History.', 'success')
    return redirect(url_for('estimates.detail', id=str(estimate.id)))


@estimates_bp.route('/<id>/restore', methods=['POST'])
@login_required
def restore(id):
    if not current_user.can_edit:
        abort(403)
    estimate = get_or_404(Estimate, id)
    _guard_estimate(estimate)
    if estimate.status != 'withdrawn' and estimate.warehouse_status != 'completed':
        flash('לא ניתן לשחזר הקצאה שאינה בארכיון.', 'warning')
        return redirect(url_for('estimates.detail', id=str(estimate.id)))
    was = []
    if estimate.status == 'withdrawn':
        was.append(f"{getattr(g, 't', {}).get('lbl_withdrawn_by', 'Withdrawn by')} {estimate.withdrawn_by or '?'}")
    if estimate.warehouse_status == 'completed':
        was.append(f"{getattr(g, 't', {}).get('lbl_issued_by', 'Issued by')} {estimate.warehouse_completed_by or '?'}")
    estimate.status       = 'pending'
    estimate.withdrawn_at = None
    estimate.withdrawn_by = None
    estimate.warehouse_status = 'pending'
    estimate.warehouse_completed_at = None
    estimate.warehouse_completed_by = None
    estimate.restored_at = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None)
    estimate.restored_by = current_user.name
    estimate.save()
    _invalidate_list_cache()
    audit('allocations', 'restore', _est_label(estimate), '; '.join(was))
    flash(f'{estimate.allocation_number} הוחזר לפעילות.' if getattr(g, 'lang', 'he') == 'he' else f'{estimate.allocation_number} is active again.', 'success')
    return redirect(url_for('estimates.detail', id=str(estimate.id)))


@estimates_bp.route('/<id>/edit', methods=['GET', 'POST'])
@login_required
def edit(id):
    if not current_user.can_edit:
        abort(403)
    estimate   = get_or_404(Estimate, id)
    _guard_estimate(estimate)
    usd_rate   = float(estimate.usd_rate)
    vat_factor = estimate.vat          # the VAT the allocation was made with, not today's

    if request.method == 'POST':
        _before = _est_snap(estimate)
        _seen = {'total_nis': estimate.total_nis, 'usd_rate': estimate.usd_rate, 'status': estimate.status,
                 'price_synced_at': estimate.price_synced_at}
        task_name    = (request.form.get('task_name') or '').strip()[:200]
        project_name = (request.form.get('project_name') or '').strip()[:200]
        items_raw    = request.form.get('items_json', '[]')
        pool_id      = (request.form.get('pool_id') or '').strip()

        if not task_name:
            flash('חובה למלא שם מבקש.' if getattr(g, 'lang', 'he') == 'he' else 'Requester name is required.', 'danger')
            return redirect(url_for('estimates.edit', id=str(estimate.id)))

        try:
            items_data = json.loads(items_raw)
        except (json.JSONDecodeError, TypeError):
            items_data = []

        alloc_raw = (request.form.get('allocation_number') or '').strip()
        if alloc_raw.isdecimal() and 0 < int(alloc_raw[:10]) < 2 ** 31:
            new_alloc = int(alloc_raw[:10])
            for e in Estimate.objects(allocation_number=new_alloc):
                if str(e.id) != str(estimate.id):
                    flash(
                        (f'מספר {new_alloc} כבר תפוס. יש לבחור מספר אחר.' if getattr(g, 'lang', 'he') == 'he' else f'Number {new_alloc} is already in use. Please choose a different number.'),
                        'danger',
                    )
                    return redirect(url_for('estimates.edit', id=str(estimate.id)))
            estimate.allocation_number = new_alloc

        maint_factor = float(estimate.maintenance_factor or AppSetting.get('maintenance_factor') or 1.7)
        estimate.task_name    = task_name
        estimate.project_name = project_name or None
        estimate.warehouse_notes = (request.form.get('warehouse_notes') or '').strip()[:1000] or None
        # items already in the allocation keep the price they had when it was made;
        # only newly added items take today's inventory price
        kept_prices = {}
        for it in estimate.items:
            try:
                if it.unit_price_usd:   # an item saved at 0 (no price then) takes today's price
                    kept_prices[str(it.asset.id)] = it.unit_price_usd
            except Exception:
                pass
        estimate.items        = []

        total_nis = 0.0
        for item in items_data:
            try:
                asset_id = str(item['asset_id'])
                qty      = max(1, int(item.get('quantity', 1)))
            except (KeyError, ValueError, TypeError):
                continue
            asset = Asset.objects(id=asset_id).first()
            unit_usd = kept_prices.get(asset_id)
            if unit_usd is None and asset:
                unit_usd = asset.price_usd
            if not asset:
                continue
            unit_usd  = float(unit_usd or 0)   # an item without a price still goes in (at 0)
            line_nis  = round(unit_usd * usd_rate * maint_factor * vat_factor * qty, 2)
            total_nis += line_nis
            estimate.items.append(EstimateItem(asset=asset, quantity=qty, unit_price_usd=unit_usd))

        if not estimate.items:
            flash('לא ניתן לשמור בלי פריטים. הוסף לפחות פריט אחד.', 'danger')
            return redirect(url_for('estimates.edit', id=str(estimate.id)))

        try:
            old_pool = estimate.pool
        except Exception:
            old_pool = None
        pool_moved = False
        if 'pool_id' in request.form:
            new_pool = Pool.objects(Q(id=pool_id) & (Q(is_active=True) | Q(is_active__exists=False))).first() if pool_id else None
            # an inactive pool is not in the dropdown - an empty choice must not silently drop it
            if not (new_pool is None and old_pool is not None and old_pool.is_active is False):
                pool_moved = (getattr(new_pool, 'id', None) != getattr(old_pool, 'id', None))
                estimate.pool = new_pool
        estimate.vat_factor = vat_factor
        estimate.total_nis = round(total_nis, 2)
        estimate.total_usd = round(sum((item.unit_price_usd or 0) * item.quantity for item in estimate.items), 2)
        from mongoengine.errors import SaveConditionError
        try:
            estimate.save(save_condition=_seen)
        except SaveConditionError:
            flash(getattr(g, 't', {}).get('est_changed_meanwhile', 'The record was changed by someone else meanwhile. Nothing was saved - check it and try again.'), 'danger')
            return redirect(url_for('estimates.edit', id=str(estimate.id)))
        except NotUniqueError:
            flash('מספר הקצאה נתפס במקביל. נסה שוב.', 'danger')
            return redirect(url_for('estimates.edit', id=str(estimate.id)))
        from app.utils.price_sync import sync_pools, unlink_pools, link_pool
        if pool_moved:
            unlink_pools(estimate.id, keep_pool_id=getattr(estimate.pool, 'id', None))
            if estimate.pool:
                link_pool(estimate, estimate.pool, current_user._get_current_object())
        sync_pools(estimate.id, estimate.total_nis, estimate.usd_rate)
        _invalidate_list_cache()
        _ch = diff(_before, _est_snap(estimate))
        if _ch:
            audit('allocations', 'update', _est_label(estimate), _ch)
        flash('השינויים נשמרו.' if getattr(g, 'lang', 'he') == 'he' else 'Changes saved.', 'success')
        return redirect(url_for('estimates.detail', id=str(estimate.id)))

    assets_list = _priced_assets_for_form()
    frozen = {}
    for it in estimate.items:
        try:
            frozen[str(it.asset.id)] = it.unit_price_usd
        except Exception:
            pass
    assets_list = [dict(a, price_usd=float(frozen[a['id']]), no_price=False) if frozen.get(a['id']) else a for a in assets_list]
    # an item whose inventory price was removed must stay in the allocation at its own price
    listed = {a['id'] for a in assets_list}
    for it in estimate.items:
        a = it.safe_asset
        if a and str(a.id) not in listed and it.unit_price_usd:
            try:
                atype = a.asset_type.name if a.asset_type else ''
            except Exception:
                atype = ''
            assets_list.append({'id': str(a.id), 'component_id': a.component_id or '', 'serial_number': a.serial_number,
                                'model': a.model or '', 'manufacturer': a.manufacturer or '', 'type': atype,
                                'price_usd': float(it.unit_price_usd),
                                'quantity': a.quantity if a.quantity is not None else 0})
            listed.add(str(a.id))

    selected_list = [{
        'asset_id': str(item.safe_asset.id) if item.safe_asset and getattr(item.safe_asset, 'serial_number', None) else None,
        'quantity': item.quantity,
    } for item in estimate.items]
    try:
        current_pool_id = str(estimate.pool.id) if estimate.pool and getattr(estimate.pool, 'name', None) else ''
    except Exception:
        current_pool_id = ''

    stored_factor = float(estimate.maintenance_factor or AppSetting.get('maintenance_factor') or 1.7)
    active_pools  = list(Pool.objects(Q(is_active=True) | Q(is_active__exists=False)).order_by('name').only('id', 'name', 'emf_number', 'currency', 'total_amount', 'consumed_amount'))
    return render_template('estimates/edit.html',
                           estimate=estimate, assets_list=assets_list,
                           selected_list=selected_list, usd_rate=usd_rate,
                           maint_factor=stored_factor,
                           vat_factor=vat_factor,
                           active_pools=active_pools, current_pool_id=current_pool_id)


@estimates_bp.route('/<id>/export.csv')
@login_required
def export_csv(id):
    estimate = get_or_404(Estimate, id)
    if estimate.record_type == 'estimate' and not current_user.is_super_admin:
        abort(403)
    buf = io.StringIO()
    w   = csv.writer(buf)
    w.writerow(['Allocation Number', estimate.allocation_number or ''])
    w.writerow(['Project', estimate.project_name or ''])
    w.writerow(['Requester Name', estimate.task_name])
    w.writerow(['Date',        estimate.created_date.strftime('%d %b %Y') if estimate.created_date else ''])
    w.writerow(['Valid Until', estimate.valid_until.strftime('%d %b %Y') if estimate.valid_until else ''])
    w.writerow([])
    w.writerow(['Part No.','Description','Type','Qty','Unit Price (USD)','Unit Price (ILS)','Line Total (ILS)'])
    rate       = float(estimate.usd_rate)
    factor     = float(estimate.maintenance_factor or 1.7)
    vat        = estimate.vat
    for item in estimate.items:
        # Resolve asset safely — it may be a dangling reference if the asset was deleted
        try:
            asset  = item.asset          # triggers dereference; raises DoesNotExist if gone
            sn     = (asset.serial_number or '') if asset else ''
            model  = (asset.model         or '') if asset else ''
            try:
                atype = asset.asset_type.name if asset and asset.asset_type else ''
            except Exception:
                atype = ''
        except Exception:
            sn, model, atype = '[נמחק]', '', ''

        unit_usd = float(item.unit_price_usd) if item.unit_price_usd else 0.0
        unit_ils = round(unit_usd * rate * factor * vat, 2)
        line_ils = round(unit_usd * rate * factor * vat * item.quantity, 2)   # same rounding as the saved total
        w.writerow([_csv_safe(sn), _csv_safe(model), _csv_safe(atype), item.quantity,
                    f'{unit_usd:.2f}', f'{unit_ils:.2f}', f'{line_ils:.2f}'])
    w.writerow([])
    w.writerow(['', '', '', '', '', 'TOTAL (ILS)', estimate.formatted_total.replace(' ₪', '')])
    from werkzeug.utils import secure_filename
    # secure_filename strips non-ASCII (e.g. Hebrew) → apply fallback AFTER the call
    safe_name = secure_filename((estimate.task_name or '').replace(' ', '_')) or 'estimate'
    filename  = f"estimate_{safe_name}_{estimate.created_date or 'unknown'}.csv"
    return Response(buf.getvalue(), mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"'})


@estimates_bp.route('/<id>/warehouse-complete', methods=['POST'])
@login_required
def warehouse_complete(id):
    if not current_user.is_warehouse and not current_user.is_admin:
        abort(403)
    estimate = get_or_404(Estimate, id)
    if estimate.status == 'withdrawn' or estimate.record_type == 'estimate' or estimate.warehouse_status == 'completed':
        flash('לא ניתן לסמן כבוצע — ההקצאה אינה פעילה.', 'warning')
        return redirect(url_for('estimates.list_estimates'))
    estimate.warehouse_status = 'completed'
    estimate.warehouse_completed_at = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None)
    estimate.warehouse_completed_by = current_user.name
    estimate.save()
    _invalidate_list_cache()
    audit('allocations', 'issued', _est_label(estimate), 'warehouse completed')
    flash('ההזמנה סומנה כבוצעה ועברה להיסטוריה.', 'success')
    return redirect(url_for('estimates.list_estimates'))


@estimates_bp.route('/warehouse-history')
@login_required
def warehouse_history():
    if not current_user.is_warehouse and not current_user.is_admin:
        abort(403)
    estimates = list(
        Estimate.objects(record_type__ne='estimate', warehouse_status='completed').order_by('-warehouse_completed_at')
    )
    return render_template('estimates/warehouse_history.html', estimates=estimates)


@estimates_bp.route('/<id>/convert-to-allocation', methods=['POST'])
@login_required
def convert_to_allocation(id):
    if not current_user.is_super_admin:
        abort(403)
    estimate = get_or_404(Estimate, id)
    estimate.record_type = 'allocation'
    estimate.save()
    _invalidate_list_cache()
    audit('allocations', 'convert', _est_label(estimate), 'estimate → allocation')
    flash(f'"{estimate.task_name}" עבר להקצאות.' if getattr(g, 'lang', 'he') == 'he' else f'"{estimate.task_name}" moved to allocations.', 'success')
    return redirect(url_for('estimates.list_estimates'))


@estimates_bp.route('/<id>/convert-to-estimate', methods=['POST'])
@login_required
def convert_to_estimate(id):
    """Active allocation -> price estimate (super admin). Not when it is linked to a pool -
    a pool allocation is a real allocation. Prices, number and items stay as they are."""
    if not current_user.is_super_admin:
        abort(403)
    t = getattr(g, 't', {})
    estimate = get_or_404(Estimate, id)
    if (estimate.record_type == 'estimate' or estimate.status != 'pending'
            or estimate.warehouse_status == 'completed'):
        flash(t.get('convert_to_estimate_not_active', 'Only an active allocation can be moved to estimates.'), 'warning')
        return redirect(url_for('estimates.detail', id=str(estimate.id)))
    if _pool_charged(estimate):
        flash(t.get('convert_to_estimate_pool_block', 'An allocation linked to a pool cannot become an estimate.'), 'warning')
        return redirect(url_for('estimates.detail', id=str(estimate.id)))
    estimate.record_type = 'estimate'
    estimate.save()
    _invalidate_list_cache()
    audit('allocations', 'convert', _est_label(estimate), 'allocation → estimate')
    flash(t.get('flash_converted_to_estimate', 'Moved to estimates.'), 'success')
    return redirect(url_for('estimates.detail', id=str(estimate.id)))


def _can_budget(estimate):
    """Who may mark the budget: editors for allocations, super admin for estimates."""
    if not current_user.can_edit or current_user.is_warehouse:
        return False
    if estimate.record_type == 'estimate':
        return current_user.is_super_admin
    return True


def _order_label(kind, o):
    t = getattr(g, 't', {})
    word = t.get('budget_kind_' + kind, kind)
    bits = [f'{word}: {o.name}']
    if o.emf:
        bits.append(f'EMF {o.emf}')
    if o.order:
        bits.append(f"{t.get('purchase_col_order', 'Order')} {o.order}")
    return ' · '.join(bits)[:300]


@estimates_bp.route('/budget-targets')
@login_required
def budget_targets():
    """Purchases and deliverables an allocation/estimate can be linked to (not cancelled)."""
    if not current_user.can_edit or current_user.is_warehouse:
        abort(403)
    from app.models.purchase import Purchase
    from app.models.deliverable import Deliverable
    t = getattr(g, 't', {})
    out = []
    for kind, model, ep, prefix in (('purchase', Purchase, 'purchases.detail', 'purchase_status_'),
                                    ('deliverable', Deliverable, 'deliverables.detail', 'deliverable_status_')):
        qs = model.objects(status__ne='בוטל').only('id', 'name', 'emf', 'requirement', 'order', 'status',
                                                  'created_at').order_by('-created_at')
        for o in qs:
            st = o.status or ''
            out.append({'id': str(o.id), 'kind': kind, 'name': o.name or '', 'emf': o.emf or '',
                        'requirement': o.requirement or '', 'order': o.order or '',
                        'status': t.get(prefix + st.lower().replace(' ', '_'), st),
                        'url': url_for(ep, id=str(o.id))})
    resp = jsonify(out)
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@estimates_bp.route('/<id>/budget', methods=['POST'])
@login_required
def set_budget(id):
    """action=link (kind + target): budget received, linked to that order; an estimate becomes
    an allocation. action=no_budget: no budget - an estimate is issued as an allocation anyway.
    action=clear: back to 'waiting for budget' (an allocation stays an allocation)."""
    t = getattr(g, 't', {})
    estimate = get_or_404(Estimate, id)
    if not _can_budget(estimate):
        abort(403)
    back = redirect(url_for('estimates.detail', id=str(estimate.id)) + '#budget')
    action = request.form.get('action', '')
    if estimate.status == 'withdrawn' and action != 'clear':
        flash(t.get('budget_err_withdrawn', 'This record is closed.'), 'warning')
        return back
    was_estimate = estimate.record_type == 'estimate'
    now = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None)
    label = _est_label(estimate)

    if action == 'link':
        from app.models.purchase import Purchase
        from app.models.deliverable import Deliverable
        kind = request.form.get('kind', '')
        model = {'purchase': Purchase, 'deliverable': Deliverable}.get(kind)
        target = None
        if model is not None:
            try:
                target = model.objects(id=request.form.get('target', '')).first()
            except Exception:
                target = None
        if target is None or target.status == 'בוטל':
            flash(t.get('budget_err_target', 'Choose an order from the list.'), 'warning')
            return back
        estimate.budget_status = 'received'
        estimate.budget_purchase = target if kind == 'purchase' else None
        estimate.budget_deliverable = target if kind == 'deliverable' else None
        estimate.budget_ref_label = _order_label(kind, target)
        detail_txt = f'budget received → {estimate.budget_ref_label}'
        msg = t.get('flash_budget_linked', 'Budget marked as received and linked.')
    elif action == 'no_budget':
        estimate.budget_status = 'not_received'
        estimate.budget_purchase = None
        estimate.budget_deliverable = None
        estimate.budget_ref_label = None
        detail_txt = 'no budget'
        msg = t.get('flash_budget_none', 'Marked: no budget.')
    elif action == 'clear':
        if not estimate.budget_status:
            return back
        detail_txt = f'budget mark removed (was: {estimate.budget_ref_label or estimate.budget_status})'
        estimate.budget_status = None
        estimate.budget_purchase = None
        estimate.budget_deliverable = None
        estimate.budget_ref_label = None
        msg = t.get('flash_budget_cleared', 'Budget mark removed.')
    else:
        abort(400)

    estimate.budget_marked_at = now if estimate.budget_status else None
    estimate.budget_marked_by = current_user.name if estimate.budget_status else None
    if was_estimate and action in ('link', 'no_budget') and estimate.status == 'pending':
        estimate.record_type = 'allocation'
        detail_txt += '; estimate → allocation'
        msg += ' ' + t.get('flash_budget_became_alloc', 'The estimate is now an allocation.')
    estimate.save()
    _invalidate_list_cache()
    audit('allocations', 'budget', label, detail_txt)
    flash(msg, 'success')
    return back


def linked_records(field, obj_id):
    """Allocations/estimates linked to an order, for the purchase / deliverable page.
    Estimates are shown only to the super admin; others get a count."""
    rows, hidden = [], 0
    for e in Estimate.objects(**{field: obj_id}).only(*_LIST_FIELDS).order_by('-created_at'):
        if e.record_type == 'estimate' and not current_user.is_super_admin:
            hidden += 1
            continue
        rows.append(e)
    return rows, hidden


@estimates_bp.route('/<id>/delete', methods=['POST'])
@login_required
def delete(id):
    if not current_user.is_admin:
        abort(403)
    estimate = get_or_404(Estimate, id)
    _guard_estimate(estimate)
    name = estimate.task_name
    from app.utils.price_sync import unlink_pools
    refunded = unlink_pools(estimate.id)
    extra = ''.join(f'; refunded {a:,.2f} to pool {n}' for n, a in refunded)
    audit('allocations', 'delete', _est_label(estimate), f'total ${estimate.total_usd or 0:,.2f}{extra}')
    estimate.delete()
    _invalidate_list_cache()
    flash(f'"{name}" נמחק.' if getattr(g, 'lang', 'he') == 'he' else f'"{name}" deleted.', 'info')
    return redirect(url_for('estimates.list_estimates'))
