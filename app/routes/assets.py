import csv
import io
import json
import re
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, g, Response, current_app, jsonify
from markupsafe import Markup
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, SelectField, TextAreaField, SubmitField, DecimalField, IntegerField
from wtforms.validators import DataRequired, Optional, Length, NumberRange
from collections import defaultdict

from mongoengine.errors import NotUniqueError
from app.models.asset import Asset, AssetType, AssetEvent, SubCategory
from app.models.purchase import Purchase, ACTIVE_STATUSES
from app.utils.events import log_event
from app.utils.audit import audit, diff, summary
from app.utils.validators import Finite
from app.utils.translations import localize_form
from app.utils.mongo_helpers import get_or_404
from app.utils.cache import cache

assets_bp = Blueprint('assets', __name__, url_prefix='/assets')

CATEGORY_ORDER = [
    'Routers', 'Core Router', 'Aggregation', 'Access switches', 'Sfp', 'Cards',
    'Power supplies', 'Power cords', 'Console cables',
]
CATEGORY_LABELS = {c: c for c in CATEGORY_ORDER}


@cache.memoize(timeout=45)
def _assets_aggregations():
    from app.models.estimate import Estimate
    from app.models.purchase import Purchase, ACTIVE_STATUSES

    commitments = {str(r['_id']): r['total']
                   for r in Estimate._get_collection().aggregate([
                       {'$match': {'status': 'pending'}},   # active allocations AND estimates
                       {'$unwind': '$items'},
                       {'$match': {'items.asset': {'$exists': True, '$ne': None}}},
                       {'$group': {'_id': '$items.asset', 'total': {'$sum': '$items.quantity'}}},
                   ])}

    in_purchase = {str(r['_id']): r['total']
                   for r in Purchase._get_collection().aggregate([
                       {'$match': {'status': {'$in': ACTIVE_STATUSES}}},
                       {'$unwind': '$items'},
                       {'$match': {'items.asset': {'$exists': True, '$ne': None}}},
                       {'$group': {'_id': '$items.asset', 'total': {'$sum': {'$max': [0, {'$subtract': [   # what is still on its way: ordered less received
                                {'$ifNull': ['$items.quantity', 0]}, {'$ifNull': ['$items.received_qty', 0]}]}]}}}},
                   ])}

    open_order_counts = {str(r['_id']): r['count']
                         for r in Purchase._get_collection().aggregate([
                             {'$match': {'status': {'$in': ACTIVE_STATUSES}}},
                             {'$unwind': '$items'},
                             {'$match': {'items.asset': {'$exists': True, '$ne': None}}},
                             {'$group': {'_id': {'asset': '$items.asset', 'purchase': '$_id'}}},
                             {'$group': {'_id': '$_id.asset', 'count': {'$sum': 1}}},
                         ])}

    closed_order_counts = {str(r['_id']): r['count']
                           for r in Purchase._get_collection().aggregate([
                               {'$match': {'status': 'Order Received in Warehouse'}},
                               {'$unwind': '$items'},
                               {'$match': {'items.asset': {'$exists': True, '$ne': None}}},
                               {'$group': {'_id': {'asset': '$items.asset', 'purchase': '$_id'}}},
                               {'$group': {'_id': '$_id.asset', 'count': {'$sum': 1}}},
                           ])}

    return dict(
        commitments=commitments,
        in_purchase=in_purchase,
        open_order_counts=open_order_counts,
        closed_order_counts=closed_order_counts,
    )


@cache.memoize(timeout=120)
def _all_asset_types_sorted():
    all_types = list(AssetType.objects)
    return sorted(all_types,
                  key=lambda t: CATEGORY_ORDER.index(t.name) if t.name in CATEGORY_ORDER else len(CATEGORY_ORDER))


@cache.memoize(timeout=60)
def _global_settings_json():
    from app.models.settings import AppSetting
    return AppSetting.all_as_dict()


def _ordered(qs, sort_field, order):
    """'created_at' (the default) respects manual drag-and-drop position first,
    falling back to creation order for anything never dragged. Any other explicit
    column sort (price, quantity, ...) ignores manual order, as expected."""
    if sort_field == 'created_at':
        return qs.order_by('sort_order', '-created_at')
    return qs.order_by(sort_field if order == 'asc' else f'-{sort_field}')


def _asset_snapshot(a):
    try:
        cat = a.asset_type.name if a.asset_type else ''
    except Exception:
        cat = ''
    return {'Product ID': a.serial_number, 'Component ID': a.component_id, 'Description': a.model,
            'Manufacturer': a.manufacturer, 'Category': cat, 'Sub-category': a.subcategory,
            'Price USD': a.price_usd, 'Price NIS': a.price_nis, 'Red line': a.min_threshold, 'Notes': a.notes}


def _clear_asset_caches():
    """Everything that shows item data (prices, stock, names) is cached for a short time.
    Call this after ANY write to an item so the allocation form, the inventory list and
    the dashboard all show the new values straight away."""
    cache.delete_memoized(_fetch_assets_unfiltered)
    try:
        from app.routes.estimates import _priced_assets_for_form
        cache.delete_memoized(_priced_assets_for_form)
    except Exception:
        pass
    try:
        from app.routes.main import _dashboard_data
        cache.delete_memoized(_dashboard_data)
    except Exception:
        pass


@cache.memoize(timeout=45)
def _fetch_assets_unfiltered(sort_field, order):
    """Full assets list — photo excluded (fetched lazily per-asset via /assets/<id>/photo)."""
    qs = _ordered(Asset.objects.exclude('photo'), sort_field, order)
    return list(qs.select_related())



@cache.memoize(timeout=60)
def _type_choices():
    return [
        (str(t.id), f'{t.name} ({t.category})' if t.category else t.name)
        for t in AssetType.objects.only('id', 'name', 'category').order_by('category', 'name')
    ]


def _invalidate_type_caches():
    cache.delete_memoized(_all_asset_types_sorted)
    cache.delete_memoized(_type_choices)


class AssetForm(FlaskForm):
    component_id  = StringField('Asset ID',       validators=[Optional(), Length(max=50)])
    serial_number = StringField('Product ID',      validators=[DataRequired(), Length(max=100)])
    asset_type_id = SelectField('Asset Type', coerce=str, validators=[DataRequired()])
    model         = StringField('Description',     validators=[Optional(), Length(max=150)])
    manufacturer  = StringField('Manufacturer',    validators=[Optional(), Length(max=150)])
    subcategory_id = SelectField('Sub-category', coerce=str, validators=[Optional()])
    notes         = TextAreaField('Notes',         validators=[Optional()])
    price_usd     = DecimalField('Price USD ($)',  validators=[Optional(), Finite(), NumberRange(min=0, max=1e9)], places=None)  # keep cents
    price_nis     = DecimalField('Price NIS (₪)',  validators=[Optional(), Finite(), NumberRange(min=0, max=1e9)], places=None)
    quantity      = IntegerField('Stock Qty',      validators=[Optional(), NumberRange(min=0)])
    min_threshold = IntegerField('Min Threshold',  validators=[Optional(), NumberRange(min=0, max=10 ** 8)])
    submit        = SubmitField('Save Asset')

    def populate_choices(self):
        self.asset_type_id.choices = _type_choices()
        self.subcategory_id.choices = _subcat_choices(with_type=True)


# ── Sub-categories inside a category ─────────────────────────────────────────

def _oid(raw):
    from bson import ObjectId
    raw = str(raw or '').strip()
    return ObjectId(raw) if raw and ObjectId.is_valid(raw) else None


def _norm_sub_name(raw):
    return re.sub(r'\s+', ' ', raw or '').strip()[:60]


def _subcats_by_type():
    """{asset_type_id (str): [{'id', 'name'}, ...]} in display order. Read straight
    from the collection so a sub-category whose category is gone can never raise
    while being dereferenced."""
    out = defaultdict(list)
    for d in SubCategory._get_collection().find({}).sort([('sort_order', 1), ('name', 1)]):
        out[str(d.get('asset_type_id'))].append({'id': str(d['_id']), 'name': d['name']})
    return out


def _build_sections(items, subs):
    """Splits one category's items into display sections. A category with no
    sub-categories gets one heading-less section (name None). Otherwise every
    sub-category gets a section, empty ones included, in the user's order; items
    without a (still existing) sub-category go to a trailing section named ''."""
    if not subs:
        for a in items:
            a._subgroup = ''
        return [{'name': None, 'id': None, 'items': items, 'first': True, 'last': True}]
    by_name = {s['name']: [] for s in subs}
    loose = []
    for a in items:
        name = (getattr(a, 'subcategory', None) or '').strip()
        if name in by_name:
            a._subgroup = name
            by_name[name].append(a)
        else:
            a._subgroup = ''
            loose.append(a)
    sections = [{'name': s['name'], 'id': s['id'], 'items': by_name[s['name']],
                 'first': i == 0, 'last': i == len(subs) - 1} for i, s in enumerate(subs)]
    if loose:
        sections.append({'name': '', 'id': None, 'items': loose, 'first': False, 'last': True})
    return sections


def _subcat_choices(with_type=False):
    """Dropdown choices: ('', none) then every sub-category as 'Category > Name'.
    with_type adds each option's category id (data-type), so the item form can
    show only the sub-categories of the category being chosen."""
    arrow = ' ' + chr(0x203a) + ' '
    types = {str(t.id): t.name for t in AssetType.objects.only('name')}
    rows = []
    for tid, subs in _subcats_by_type().items():
        for s in subs:
            label = types.get(tid, '?') + arrow + s['name']
            rows.append((s['id'], label, {'data-type': tid}) if with_type else (s['id'], label))
    rows.sort(key=lambda r: r[1].lower())
    dash = chr(0x2014)
    return [('', dash, {})] + rows if with_type else [('', dash)] + rows


def _subcategory_name(sub_id, asset_type):
    """The sub-category name to store on an asset, or None if the chosen one
    doesn't belong to the asset's category."""
    oid = _oid(sub_id)
    if oid is None or asset_type is None:
        return None
    sc = SubCategory.objects(id=oid, asset_type=asset_type).first()
    return sc.name if sc else None


def _category_and_sub(sub_id, asset_type):
    """(category, sub-category name) to store. The form lets you pick ANY sub-category;
    one that lives in another category moves the item into that category."""
    oid = _oid(sub_id)
    if oid is not None:
        sc = SubCategory.objects(id=oid).first()
        if sc is not None:
            return sc.asset_type, sc.name
    return asset_type, None


def _subcategory_id_of(asset):
    name = (asset.subcategory or '').strip()
    at = asset.safe_asset_type
    if not name or at is None:
        return ''
    sc = SubCategory.objects(asset_type=at, name=name).first()
    return str(sc.id) if sc else ''


# ── List ─────────────────────────────────────────────────────────────────────

@assets_bp.route('/')
@login_required
def list_assets():
    q             = request.args.get('q', '').strip()
    status_filter = request.args.get('status', '')
    type_filter   = request.args.get('type', '')
    sort          = request.args.get('sort', 'created_at')
    order         = request.args.get('order', 'desc')

    qs = Asset.objects
    if q:
        import re
        pattern = re.compile(re.escape(q), re.IGNORECASE)
        qs = qs.filter(__raw__={
            '$or': [
                {'serial_number': {'$regex': pattern.pattern, '$options': 'i'}},
                {'model':         {'$regex': pattern.pattern, '$options': 'i'}},
                {'component_id':  {'$regex': pattern.pattern, '$options': 'i'}},
            ]
        })
    if status_filter:
        qs = qs(status=status_filter)
    if type_filter:
        at = AssetType.objects(id=type_filter).first()
        if at:
            qs = qs(asset_type=at)

    sort_map = {
        'component_id': 'component_id', 'serial_number': 'serial_number',
        'status': 'status', 'created_at': 'created_at',
        'price': 'price', 'price_nis': 'price_nis', 'price_usd': 'price_usd',
        'quantity': 'quantity',
    }
    sort_field = sort_map.get(sort, 'created_at')
    qs = _ordered(qs, sort_field, order)

    if not q and not status_filter and not type_filter:
        assets = _fetch_assets_unfiltered(sort_field, order)
    else:
        assets = list(qs.exclude('photo').select_related())

    asset_types  = _all_asset_types_sorted()
    global_settings = _global_settings_json()

    # Build type lookup from cached list — avoids per-asset reference dereference
    _type_name_map = {str(t.id): t.name for t in asset_types}

    by_type = defaultdict(list)
    for asset in assets:
        raw = asset._data.get('asset_type')
        if raw is None:
            type_name = 'Other'
            asset._resolved_type_id   = ''
            asset._resolved_type_name = 'Other'
        else:
            try:
                if hasattr(raw, 'name'):  # Already resolved AssetType object
                    type_name = raw.name
                    asset._resolved_type_id   = str(raw.pk)
                    asset._resolved_type_name = raw.name
                elif hasattr(raw, 'id'):  # DBRef
                    tid = str(raw.id)
                    type_name = _type_name_map.get(tid, 'Other')
                    asset._resolved_type_id   = tid
                    asset._resolved_type_name = type_name
                else:                     # bare ObjectId
                    tid = str(raw)
                    type_name = _type_name_map.get(tid, 'Other')
                    asset._resolved_type_id   = tid
                    asset._resolved_type_name = type_name
            except Exception:
                type_name = 'Other'
                asset._resolved_type_id   = ''
                asset._resolved_type_name = 'Other'
        by_type[type_name].append(asset)

    grouped_assets = []
    seen = set()
    for cat in CATEGORY_ORDER:
        if cat in by_type:
            grouped_assets.append((CATEGORY_LABELS.get(cat, cat), by_type[cat]))
            seen.add(cat)
    rest = [(cat, items) for cat, items in by_type.items() if cat not in seen]
    if sort == 'created_at':   # dragging rows must not move their whole category: newest item decides, as for rows never dragged
        rest.sort(key=lambda g: max((x.created_at for x in g[1] if x.created_at), default=datetime.min), reverse=True)
    for cat, items in rest:
        if cat not in seen:
            grouped_assets.append((cat, items))

    subs_by_type = _subcats_by_type()
    group_sections, flat_groups = {}, []
    for label, items in grouped_assets:
        type_id = items[0]._resolved_type_id if items else ''
        sections = _build_sections(items, subs_by_type.get(type_id, []))
        group_sections[label] = sections
        flat_groups.append((label, [a for sec in sections for a in sec['items']]))
    grouped_assets = flat_groups

    # Commitments + purchase aggregations — cached 45s (same for all filter combos)
    _agg = _assets_aggregations()
    commitments       = _agg['commitments']
    in_purchase       = _agg['in_purchase']
    open_order_counts = _agg['open_order_counts']
    closed_order_counts = _agg['closed_order_counts']

    stock_summary = None
    if current_user.is_admin:
        agg = list(Asset._get_collection().aggregate([
            {'$match': {'quantity': {'$gt': 0}}},
            {'$group': {'_id': None, 'items': {'$sum': 1}, 'units': {'$sum': '$quantity'}}},
        ]))
        stock_summary = agg[0] if agg else {'items': 0, 'units': 0}

    return render_template(
        'assets/list.html',
        assets=assets,
        grouped_assets=grouped_assets,
        asset_types=asset_types,
        q=q,
        status_filter=status_filter,
        type_filter=type_filter,
        sort=sort,
        order=order,
        global_settings=global_settings,
        commitments=commitments,
        in_purchase=in_purchase,
        open_order_counts=open_order_counts,
        closed_order_counts=closed_order_counts,
        stock_summary=stock_summary,
        group_sections=group_sections,
        subcat_options=_subcat_choices()[1:] if current_user.can_edit else [],
    )


_RESET_CONFIRM_WORDS = {'אפס', 'reset'}


@assets_bp.route('/reset-quantities', methods=['POST'])
@login_required
def reset_quantities():
    """Sets the stock quantity of EVERY asset to 0 (ignores the list's current
    search/filter). Requires the confirmation word typed in the modal — checked
    here too, so a stray POST can't wipe the inventory."""
    if not current_user.is_admin:
        abort(403)
    t = getattr(g, 't', {})
    if (request.form.get('confirm_word') or '').strip().lower() not in _RESET_CONFIRM_WORDS:
        flash(t.get('flash_stock_reset_cancelled', 'Reset cancelled — the confirmation word was not typed.'), 'warning')
        return redirect(url_for('assets.list_assets'))

    count = Asset.objects(quantity__ne=0).update(set__quantity=0)
    _clear_asset_caches()
    audit('inventory', 'reset', t.get('btn_reset_stock', 'Reset stock'), f'{count} items set to 0')
    flash(t.get('flash_stock_reset', 'Stock reset: {count} items set to 0.').format(count=count), 'success')
    return redirect(url_for('assets.list_assets'))


# ── Create ───────────────────────────────────────────────────────────────────

@assets_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new_asset():
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    form = AssetForm()
    form.populate_choices()
    localize_form(form, t, submit_key='form_save_asset')

    if request.method == 'GET':
        prefill = request.args.get('serial', '').strip().upper()
        if prefill:
            form.serial_number.data = prefill

    if form.validate_on_submit():
        existing = Asset.objects(serial_number=form.serial_number.data.strip().upper()).first()
        if existing:
            flash(
                Markup(t.get('flash_asset_duplicate', 'Model already registered: <a href="{url}">{sn}</a>').format(
                    url=url_for('assets.detail', id=str(existing.id)),
                    sn=Markup.escape(existing.serial_number),
                )),
                'danger',
            )
            return redirect(url_for('assets.new_asset'))

        asset_type = AssetType.objects(id=form.asset_type_id.data).first()
        _PHOTO_MIME = ('data:image/jpeg;', 'data:image/png;', 'data:image/gif;', 'data:image/webp;')
        MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB
        photo_data = request.form.get('photo_data', '').strip()
        if photo_data and not any(photo_data.startswith(m) for m in _PHOTO_MIME):
            photo_data = ''
        if photo_data and len(photo_data.encode('ascii', errors='ignore')) > MAX_PHOTO_BYTES:
            photo_data = ''
        asset = Asset(
            component_id  = (form.component_id.data or '').strip() or None,
            serial_number = form.serial_number.data.strip().upper(),
            asset_type    = _category_and_sub(form.subcategory_id.data, asset_type)[0],
            model         = (form.model.data or '').strip() or None,
            manufacturer  = (form.manufacturer.data or '').strip() or None,
            subcategory   = _category_and_sub(form.subcategory_id.data, asset_type)[1],
            status        = 'in_storage',
            notes         = (form.notes.data or '').strip() or None,
            price_usd     = float(form.price_usd.data) if form.price_usd.data is not None else None,
            price_nis     = float(form.price_nis.data) if form.price_nis.data is not None else None,
            quantity      = 0,
            min_threshold = form.min_threshold.data,
            photo         = photo_data if photo_data else None,
        )
        try:
            asset.save()
        except NotUniqueError:
            flash(t.get('flash_asset_duplicate_generic', 'Another asset already uses that Product ID.'), 'danger')
            return redirect(url_for('assets.new_asset'))
        log_event(asset, 'created', current_user, notes=f'Asset registered. Status: {asset.status_label}')
        from app.utils.activity import log_activity
        log_activity('asset_created', asset.serial_number, current_user)
        _clear_asset_caches()
        audit('inventory', 'create', asset.serial_number, summary(_asset_snapshot(asset)))
        flash(t.get('flash_asset_created', '{sn} registered successfully.').format(sn=asset.serial_number), 'success')
        return redirect(url_for('assets.list_assets'))

    return render_template('assets/form.html', form=form, asset=None,
                           title=t.get('form_title_register_asset', 'Register New Asset'))


# ── Commitments drill-down ───────────────────────────────────────────────────

def _commitment_breakdown(asset_id):
    """Which active allocations / estimates hold this item, and how many units each.

    Uses the same rule as the "Commitments" column (status == 'pending', any
    record type), so the rows always add up to the number shown in the list.
    Budget estimates are super-admin only: other users get just their total.
    """
    from datetime import date, datetime as _dt
    from bson import ObjectId
    from app.models.estimate import Estimate
    try:
        oid = ObjectId(str(asset_id))
    except Exception:
        return None
    today = date.today()
    can_see_estimates = current_user.is_super_admin
    rows, hidden_n, hidden_qty, alloc_qty, issued_qty, est_qty = [], 0, 0, 0, 0, 0
    cur = Estimate._get_collection().find(
        {'status': 'pending', 'items.asset': oid},
        {'record_type': 1, 'allocation_number': 1, 'project_name': 1, 'task_name': 1, 'items': 1,
         'created_date': 1, 'created_at': 1, 'valid_until': 1, 'warehouse_status': 1,
         'warehouse_completed_at': 1, 'warehouse_completed_by': 1})
    for d in cur:
        qty = sum(int(i.get('quantity') or 0) for i in (d.get('items') or []) if i.get('asset') == oid)
        if qty <= 0:
            continue
        kind = 'estimate' if d.get('record_type') == 'estimate' else 'allocation'
        if kind == 'estimate':
            est_qty += qty
            if not can_see_estimates:
                hidden_n += 1
                hidden_qty += qty
                continue
        elif d.get('warehouse_status') == 'completed':
            kind = 'issued'          # an allocation the warehouse already handed out: its own group
            issued_qty += qty
        else:
            alloc_qty += qty
        done = d.get('warehouse_completed_at') if kind == 'issued' else None
        vu = d.get('valid_until')
        vu_d = vu.date() if isinstance(vu, _dt) else vu
        created = d.get('created_date') or d.get('created_at')
        rows.append({
            'id': str(d['_id']),
            'kind': kind,
            'number': d.get('allocation_number') or '',
            'project': (d.get('project_name') or '').strip(),
            'requester': (d.get('task_name') or '').strip(),
            'qty': qty,
            'created': created.strftime('%d/%m/%Y') if created else '',
            'created_sort': created.isoformat() if created else '',
            'valid_until': vu_d.strftime('%d/%m/%Y') if vu_d else '',
            'expired': bool(vu_d and vu_d < today),
            'issued': kind == 'issued',
            'issued_at': done.strftime('%d/%m/%Y %H:%M') if done else '',
            'issued_by': (d.get('warehouse_completed_by') or '') if kind == 'issued' else '',
            'url': url_for('estimates.detail', id=str(d['_id'])),
        })
    # allocations, then what was issued, then estimates; newest first inside each group
    rows.sort(key=lambda r: r['created_sort'], reverse=True)
    rows.sort(key=lambda r: ('allocation', 'issued', 'estimate').index(r['kind']))
    return {
        'rows': rows,
        'total': alloc_qty + issued_qty + est_qty,
        'alloc_qty': alloc_qty,
        'issued_qty': issued_qty,
        'est_qty': est_qty,
        'hidden_n': hidden_n,
        'hidden_qty': hidden_qty,
    }


@assets_bp.route('/<id>/commitments')
@login_required
def asset_commitments(id):
    data = _commitment_breakdown(id)
    if data is None:
        abort(404)
    return jsonify(data)


# ── Detail ───────────────────────────────────────────────────────────────────

@assets_bp.route('/<id>')
@login_required
def detail(id):
    t = getattr(g, 't', {})
    asset  = get_or_404(Asset, id)
    events = list(AssetEvent.objects(asset=asset).order_by('-event_date').select_related())

    all_purchases    = list(Purchase.objects(items__asset=asset))
    open_purchases   = [p for p in all_purchases if p.status in ACTIVE_STATUSES]
    closed_purchases = [p for p in all_purchases if p.status == 'Order Received in Warehouse']

    return render_template(
        'assets/detail.html',
        asset=asset, events=events,
        open_purchases=open_purchases,
        closed_purchases=closed_purchases,
        commit=_commitment_breakdown(asset.id),
    )


# ── Edit ─────────────────────────────────────────────────────────────────────

@assets_bp.route('/<id>/edit', methods=['GET', 'POST'])
@login_required
def edit(id):
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    asset = get_or_404(Asset, id)
    form  = AssetForm()
    form.populate_choices()
    localize_form(form, t, submit_key='form_save_asset')

    if request.method == 'GET':
        form.component_id.data  = asset.component_id or ''
        form.serial_number.data = asset.serial_number
        form.asset_type_id.data = str(asset.safe_asset_type.id) if asset.safe_asset_type else ''
        form.model.data         = asset.model or ''
        form.manufacturer.data  = asset.manufacturer or ''
        form.subcategory_id.data = _subcategory_id_of(asset)
        form.notes.data         = asset.notes or ''
        form.price_usd.data     = asset.price_usd
        form.price_nis.data     = asset.price_nis
        form.quantity.data      = asset.quantity
        form.min_threshold.data = asset.min_threshold

    if form.validate_on_submit():
        _before = _asset_snapshot(asset)
        photo_data = request.form.get('photo_data', '').strip()
        if photo_data and photo_data != 'REMOVE' and (
                not photo_data.startswith(('data:image/jpeg;', 'data:image/png;', 'data:image/gif;', 'data:image/webp;'))
                or len(photo_data) > 5 * 1024 * 1024):
            photo_data = ''
        asset.component_id  = (form.component_id.data or '').strip() or None
        asset.serial_number = form.serial_number.data.strip().upper()
        asset.asset_type, asset.subcategory = _category_and_sub(
            form.subcategory_id.data, AssetType.objects(id=form.asset_type_id.data).first())
        asset.model         = (form.model.data or '').strip() or None
        asset.manufacturer  = (form.manufacturer.data or '').strip() or None
        asset.notes         = (form.notes.data or '').strip() or None
        asset.price_usd     = float(form.price_usd.data) if form.price_usd.data is not None else None
        asset.price_nis     = float(form.price_nis.data) if form.price_nis.data is not None else None
        asset.min_threshold = form.min_threshold.data
        if photo_data == 'REMOVE':
            asset.photo = None
        elif photo_data:
            asset.photo = photo_data
        try:
            asset.save()
        except NotUniqueError:
            flash(t.get('flash_asset_duplicate_generic', 'Another asset already uses that Product ID.'), 'danger')
            return redirect(url_for('assets.edit', id=str(asset.id)))
        _clear_asset_caches()
        _changes = diff(_before, _asset_snapshot(asset))
        if photo_data:
            _changes = (_changes + '; ' if _changes else '') + ('photo removed' if photo_data == 'REMOVE' else 'photo changed')
        if _changes:
            audit('inventory', 'update', asset.serial_number, _changes)
        if asset.price_usd and asset.price_usd > 0 and _before.get('Price USD') != asset.price_usd:
            _fill_price_in_allocations(asset, t)
        flash(t.get('flash_asset_updated', 'Asset updated successfully.'), 'success')
        return redirect(url_for('assets.list_assets'))

    return render_template('assets/form.html', form=form, asset=asset,
                           title=t.get('form_title_edit_asset', 'Edit Asset'))


def _fill_price_in_allocations(asset, t):
    """The item now has a price: active allocations / estimates that hold it at 0 take it,
    and their pools are charged the difference."""
    from app.utils.price_sync import fill_missing_prices
    try:
        done = fill_missing_prices(asset.id, asset.price_usd)
    except Exception:
        current_app.logger.exception('fill_missing_prices failed for %s', asset.id)
        return
    if not done:
        return
    try:
        from app.routes.estimates import _invalidate_list_cache
        _invalidate_list_cache()
    except Exception:
        pass
    for label, old, new, pools in done:
        extra = '; '.join(f'pool {p}: {o:,.2f} -> {n:,.2f}' for p, o, n in pools)
        audit('allocations', 'price_filled', label,
              f'{asset.serial_number}: {old:,.2f} -> {new:,.2f} NIS' + (f'; {extra}' if extra else ''))
    n_pools = sum(len(p) for _, _, _, p in done)
    flash(t.get('flash_price_filled', 'The new price went into {n} allocations/estimates that held this item without a price.'
                ).format(n=len(done)) + ((' ' + t.get('flash_price_filled_pools', '{p} pool charges were updated.').format(p=n_pools))
                                         if n_pools else ''), 'info')


def _detach_asset_everywhere(asset_oid):
    """Remove an item from every purchase order and allocation/estimate that lists it,
    so it can always be deleted. Stored estimate totals are computed again from the lines that stay."""
    from app.models.estimate import Estimate
    from app.models.purchase import Purchase
    Purchase._get_collection().update_many({'items.asset': asset_oid},
                                           {'$pull': {'items': {'asset': asset_oid}}})
    col = Estimate._get_collection()
    from app.utils.price_sync import sync_pools, totals
    for found in list(col.find({'items.asset': asset_oid}, {'_id': 1})):
        for _ in range(6):
            d = col.find_one({'_id': found['_id'], 'items.asset': asset_oid})
            if d is None:
                break
            left = [i for i in d.get('items') or [] if i.get('asset') != asset_oid]
            vat = Estimate(vat_factor=d.get('vat_factor'), total_usd=d.get('total_usd'), usd_rate=d.get('usd_rate'),
                           maintenance_factor=d.get('maintenance_factor'), total_nis=d.get('total_nis')).vat
            usd, nis = totals(left, d.get('usd_rate'), d.get('maintenance_factor'), vat)
            res = col.update_one({'_id': d['_id'], 'items': d.get('items'), 'total_nis': d.get('total_nis')},
                                 {'$set': {'items': left, 'total_usd': usd, 'total_nis': nis, 'vat_factor': vat}})
            if res.matched_count:
                sync_pools(d['_id'], nis, d.get('usd_rate'))
                break


@assets_bp.route('/<id>/delete', methods=['POST'])
@login_required
def delete(id):
    if not current_user.is_admin:
        abort(403)
    t = getattr(g, 't', {})
    asset = get_or_404(Asset, id)
    sn = asset.serial_number
    asset_oid = asset.id

    _detach_asset_everywhere(asset_oid)
    AssetEvent.objects(asset=asset).delete()
    asset.delete()
    _clear_asset_caches()
    audit('inventory', 'delete', sn, '')
    flash(t.get('flash_retired', '{sn} deleted.').format(sn=sn), 'danger')
    return redirect(url_for('assets.list_assets'))


@assets_bp.route('/bulk-delete', methods=['POST'])
@login_required
def bulk_delete():
    if not current_user.is_admin:
        abort(403)
    t = getattr(g, 't', {})
    ids = [o for o in (_oid(x) for x in request.form.getlist('ids')[:5000]) if o is not None]
    n = 0
    gone = []
    for asset in Asset.objects(id__in=ids):
        gone.append(asset.serial_number)
        _detach_asset_everywhere(asset.id)
        AssetEvent.objects(asset=asset).delete()
        asset.delete()
        n += 1
    _clear_asset_caches()
    if n:
        audit('inventory', 'delete', f'{n} items', ', '.join(gone))
    flash(t.get('flash_bulk_deleted', '{n} items deleted.').format(n=n), 'danger' if n else 'warning')
    return redirect(url_for('assets.list_assets'))


# ── Drag-and-drop reorder ──────────────────────────────────────────────────

@assets_bp.route('/reorder', methods=['POST'])
@login_required
def reorder_assets():
    """Called after a drag-and-drop drop on the assets list. Payload is the
    DESTINATION group's full new row order — covers both a same-category
    reorder and a cross-category move in a single call (the source category's
    remaining rows keep their relative order untouched, so nothing to send for it)."""
    if not current_user.can_edit:
        abort(403)

    data = request.get_json(silent=True) or {}
    group = (data.get('group') or '').strip()
    ordered_ids = data.get('ordered_ids')
    if not isinstance(ordered_ids, list) or not ordered_ids:
        return jsonify({'ok': False, 'error': 'Invalid payload'}), 400

    from bson import ObjectId
    from bson.errors import InvalidId

    asset_type = None
    if group and group != 'Other':
        asset_type = AssetType.objects(name=group).first()
        if not asset_type:
            return jsonify({'ok': False, 'error': 'Unknown category'}), 400

    for idx, raw_id in enumerate(ordered_ids[:2000]):
        try:
            oid = ObjectId(raw_id)
        except InvalidId:
            continue
        if asset_type is not None:
            Asset.objects(id=oid).update(set__sort_order=idx, set__asset_type=asset_type)
        else:
            Asset.objects(id=oid).update(set__sort_order=idx, unset__asset_type=1)

    # Dropping a row under a different sub-heading saves that sub-group on the row.
    moved_id = data.get('moved_id')
    if moved_id is not None and 'subgroup' in data:
        sub = str(data.get('subgroup') or '').strip()[:60]
        try:
            moved = Asset.objects(id=ObjectId(str(moved_id)))
        except InvalidId:
            moved = None
        if moved is not None:
            valid = (bool(sub) and asset_type is not None and
                     SubCategory.objects(asset_type=asset_type, name=sub).first() is not None)
            if valid:
                moved.update(set__subcategory=sub)
            else:
                moved.update(unset__subcategory=1)

    _clear_asset_caches()
    return jsonify({'ok': True})


# ── CSV quantity import ───────────────────────────────────────────────────────

# Invisible bidi/format marks that Hebrew exports (Tiltan, Excel) sprinkle into cells.
_INVISIBLE_RE = re.compile('[\ufeff\u00a0\u200b-\u200f\u202a-\u202e\u2066-\u2069]')
# Quote-like marks: ASCII " ' `, Hebrew geresh/gershayim ׳ ״, typographic quotes.
_QUOTES = '"\'`\u05f3\u05f4\u201c\u201d\u201e\u2018\u2019'
_SCI_RE      = re.compile(r'^[+-]?\d+(\.\d+)?[eE][+-]?\d+$')
_THOUSANDS_RE = re.compile(r'^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$')


def _csv_norm(s):
    """Header normalisation: 'מק"ט', 'מק״ט', ' מקט ' and 'מק\'ט' all become 'מקט'."""
    s = _INVISIBLE_RE.sub('', s or '').lower()
    return re.sub(r'[\s.\-_#/\\:()' + re.escape(_QUOTES) + ']', '', s)


def _clean_cell(v):
    v = _INVISIBLE_RE.sub(' ', v or '').strip()
    if v.startswith('="') and v.endswith('"'):   # Excel text-forcing form: ="0801234"
        v = v[2:-1]
    return v.strip().strip(_QUOTES).strip()


def _clean_makat(v):
    """Returns (display_value, problem). Numbers Excel turned into '801234567.0'
    are restored; scientific notation ('8.01E+08') has lost digits and can't be."""
    v = re.sub(r'\s+', ' ', _clean_cell(v))
    if v.startswith("'"):
        v = v[1:].strip()
    if not v:
        return '', None
    if _SCI_RE.match(v):
        return v, 'sci'
    m = re.fullmatch(r'(\d+)\.0+', v)
    if m:
        v = m.group(1)
    return v, None


def _match_key(v):
    return re.sub(r'\s+', ' ', _INVISIBLE_RE.sub(' ', v or '')).strip().lower()


def _parse_qty(v):
    """Returns (Decimal or None, problem). Blank counts as 0. Handles '1,234',
    '15.0', '15 ', '"15"'. Anything else is rejected rather than guessed."""
    from decimal import Decimal, InvalidOperation
    v = _clean_cell(v).replace(' ', '')
    if not v:
        return Decimal(0), 'blank'
    if _THOUSANDS_RE.match(v):
        v = v.replace(',', '')
    try:
        d = Decimal(v)
    except InvalidOperation:
        return None, 'invalid'
    if not d.is_finite():
        return None, 'invalid'
    return d, None


# Recognised header names, in priority order (first match wins).
_ID_COLS = (
    'מקט', 'מקט רכיב', 'מספר קטלוגי', 'קוד פריט', 'מספר פריט', 'שם רכיב',
    'component id', 'componentid', 'component', 'asset id', 'assetid', 'makat',
    'product id', 'productid', 'מקט יצרן', 'part number', 'part no', 'partnumber',
    'partno', 'serial number', 'serial',
)
_QTY_COLS  = ('מלאי קיים', 'כמות', 'כמות במלאי', 'מלאי', 'quantity', 'qty', 'stock qty', 'stockqty', 'stock')
_MFR_COLS  = ('מספר יצרן', 'מקט יצרן', 'mfr part no', 'manufacturer part no',
              'manufacturer part number', 'part number')

_ID_FALLBACK_IDX  = 0   # column A — the Tiltan export's מק"ט
_QTY_FALLBACK_IDX = 4   # column E — the Tiltan export's מלאי קיים


def _col_letter(idx):
    s = ''
    idx += 1
    while idx:
        idx, r = divmod(idx - 1, 26)
        s = chr(65 + r) + s
    return s


def _find_col(norm_headers, names, exclude=()):
    for name in names:
        n = _csv_norm(name)
        for i, h in enumerate(norm_headers):
            if h == n and i not in exclude:
                return i
    return None


def _decode_csv(raw):
    for enc in ('utf-8-sig', 'cp1255'):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode('latin-1'), 'latin-1'


def _sniff_delimiter(text):
    sample = '\n'.join(text.splitlines()[:20])
    try:
        return csv.Sniffer().sniff(sample, delimiters=',;\t|').delimiter
    except csv.Error:
        return ','


@assets_bp.route('/<id>/photo')
@login_required
def asset_photo(id):
    """Lightweight endpoint — returns only the photo field for a single asset."""
    from flask import jsonify
    asset = Asset.objects(id=id).only('photo').first()
    if not asset:
        return jsonify({'photo': ''}), 404
    return jsonify({'photo': asset.photo or ''})


@assets_bp.route('/export-csv')
@login_required
def export_csv():
    if not current_user.can_edit:
        abort(403)
    import io
    from flask import Response
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'מלאי'
    ws.sheet_view.rightToLeft = True

    headers = ['מקט יצרן', 'מקט רכיב', 'כמות במחסן']
    ws.append(headers)

    # Style header row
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

    # Data rows
    for a in Asset.objects.order_by('serial_number').only('serial_number', 'component_id', 'quantity'):
        ws.append([
            _safe(a.component_id),
            _safe(a.serial_number),
            a.quantity if a.quantity is not None else 0,
        ])

    # Center all data cells + auto-fit columns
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
        headers={'Content-Disposition': 'attachment; filename="netstock_inventory.xlsx"'}
    )


@assets_bp.route('/export-selected', methods=['POST'])
@login_required
def export_selected():
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    from bson import ObjectId
    from bson.errors import InvalidId
    ids = []
    for raw in request.form.getlist('ids')[:5000]:
        try:
            ids.append(ObjectId(raw))
        except InvalidId:
            continue
    if not ids:
        flash(t.get('flash_no_selection', 'No assets selected.'), 'warning')
        return redirect(url_for('assets.list_assets'))

    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'ציוד נבחר'
    ws.sheet_view.rightToLeft = True

    headers = ['מקט רכיב', 'מקט יצרן', 'דגם', 'יצרן', 'סטטוס', 'כמות']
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

    for a in Asset.objects(id__in=ids).order_by('serial_number'):
        ws.append([
            _safe(a.component_id),
            _safe(a.serial_number),
            _safe(a.model),
            _safe(a.manufacturer),
            _safe(a.status_label),
            a.quantity if a.quantity is not None else 0,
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
        headers={'Content-Disposition': 'attachment; filename="selected_assets.xlsx"'}
    )


@assets_bp.route('/import-qty/template')
@login_required
def import_qty_template():
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n')
    w.writerow(['מק"ט', 'תאור פריט', 'מספר יצרן', 'מיקום', 'מלאי קיים'])
    w.writerow(['801234567', 'מודול אופטי', 'GLC-SX-MMD', 'מחסן 1', '30'])
    w.writerow(['801234567', 'מודול אופטי', 'GLC-SX-MMD', 'מחסן 2', '12'])
    w.writerow(['801234999', 'ספק כוח', 'PWR-C1-350WAC', 'מחסן 1', '5'])
    return Response(buf.getvalue().encode('utf-8-sig'), mimetype='text/csv; charset=utf-8-sig',
                    headers={'Content-Disposition': 'attachment; filename="qty_template.csv"'})


@assets_bp.route('/import-qty', methods=['GET'])
@login_required
def import_qty():
    if not current_user.can_edit:
        abort(403)
    return render_template('assets/import_qty.html')


@assets_bp.route('/import-qty/preview', methods=['POST'])
@login_required
def import_qty_preview():
    if not current_user.can_edit:
        abort(403)

    f = request.files.get('csv_file')
    if not f or not (f.filename or '').lower().endswith('.csv'):
        return jsonify({'ok': False, 'error': 'יש להעלות קובץ CSV בלבד.'}), 400

    try:
        result = _build_qty_preview(f.stream.read())
    except ValueError as e:
        return jsonify({'ok': False, 'error': str(e)}), 400
    except Exception:
        import traceback as _tb
        current_app.logger.error('import_qty_preview error:\n' + _tb.format_exc())
        return jsonify({'ok': False, 'error': 'שגיאה בעיבוד הקובץ. בדוק את הפורמט ונסה שוב.'}), 400

    return jsonify({'ok': True, **result})


def _build_qty_preview(raw):
    """Parses the uploaded CSV and returns one row per item, with the quantity
    SUMMED over every line in the file that belongs to it (Tiltan lists the
    same מק"ט once per storage location). Raises ValueError with a Hebrew
    message for problems the user has to fix in the file."""
    from decimal import Decimal, ROUND_HALF_UP

    text, encoding = _decode_csv(raw)
    if not text.strip():
        raise ValueError('הקובץ ריק.')
    delimiter = _sniff_delimiter(text)
    lines = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter)]
    while lines and not any(_clean_cell(c) for c in lines[0]):
        lines.pop(0)
    if not lines:
        raise ValueError('הקובץ ריק.')

    header = lines[0]
    norm_headers = [_csv_norm(h) for h in header]
    id_idx   = _find_col(norm_headers, _ID_COLS)
    qty_idx  = _find_col(norm_headers, _QTY_COLS, exclude={id_idx})
    has_header = id_idx is not None or qty_idx is not None
    ncols = max(len(r) for r in lines[:50])

    if id_idx is None:
        id_idx = _ID_FALLBACK_IDX
    if qty_idx is None:
        if ncols <= _QTY_FALLBACK_IDX:
            raise ValueError('לא נמצאה עמודת כמות. צפוי: כותרת "מלאי קיים" / "כמות", או כמות בעמודה E.')
        qty_idx = _QTY_FALLBACK_IDX
    if id_idx == qty_idx:
        raise ValueError('עמודת המק"ט ועמודת הכמות זוהו כאותה עמודה — בדוק את שורת הכותרות.')

    mfr_idx  = _find_col(norm_headers, _MFR_COLS, exclude={id_idx, qty_idx}) if has_header else None

    data_lines = lines[1:] if has_header else lines
    first_line_no = 2 if has_header else 1

    def col_info(idx):
        if idx is None:
            return None
        name = _clean_cell(header[idx]) if has_header and idx < len(header) else ''
        return {'letter': _col_letter(idx), 'name': name}

    # Lookup tables for matching. Product IDs are unique; Asset IDs are not
    # enforced unique, so an ambiguous Asset ID is reported rather than guessed.
    by_comp, by_serial, ambiguous_comp = {}, {}, set()
    for a in Asset.objects.only('id', 'component_id', 'serial_number', 'model', 'quantity'):
        if a.component_id:
            k = _match_key(str(a.component_id))
            if k in by_comp and by_comp[k].id != a.id:
                ambiguous_comp.add(k)
            by_comp.setdefault(k, a)
        if a.serial_number:
            by_serial.setdefault(_match_key(str(a.serial_number)), a)

    def find_asset(makat, mfr):
        k = _match_key(makat)
        if k and k not in ambiguous_comp and k in by_comp:
            return by_comp[k], 'makat'
        if k and k in by_serial:
            return by_serial[k], 'makat'
        if mfr:
            for cand in (mfr, mfr.split('|')[0]):
                ck = _match_key(cand)
                if ck and ck in by_serial:
                    return by_serial[ck], 'mfr'
        return None, None

    def cell(r, idx):
        return r[idx] if idx is not None and idx < len(r) else ''

    groups = {}
    order = []
    stats = {'data_lines': 0, 'used_lines': 0, 'blank_qty': 0}
    problems = {'no_makat': [], 'bad_qty': [], 'sci': []}

    for offset, r in enumerate(data_lines):
        line_no = first_line_no + offset
        if not any(_clean_cell(c) for c in r):
            continue
        stats['data_lines'] += 1

        makat, makat_problem = _clean_makat(cell(r, id_idx))
        if not makat:
            problems['no_makat'].append(line_no)
            continue
        if makat_problem == 'sci':
            problems['sci'].append({'line': line_no, 'value': makat})
            continue

        qty, qty_problem = _parse_qty(cell(r, qty_idx))
        if qty is None:
            problems['bad_qty'].append({'line': line_no, 'makat': makat,
                                        'value': _clean_cell(cell(r, qty_idx))[:30]})
            continue
        if qty_problem == 'blank':
            stats['blank_qty'] += 1

        mfr  = re.sub(r'\s+', ' ', _clean_cell(cell(r, mfr_idx)))
        asset, match_by = find_asset(makat, mfr)
        gkey = ('asset', str(asset.id)) if asset else ('makat', _match_key(makat))

        g = groups.get(gkey)
        if g is None:
            g = groups[gkey] = {
                'asset': asset, 'match_by': match_by, 'makats': [], 'mfr': mfr,
                'total': Decimal(0), 'parts': [], 'lines': 0,
                'first_line': line_no,
            }
            order.append(gkey)
        if makat not in g['makats']:
            g['makats'].append(makat)
        if not g['mfr'] and mfr:
            g['mfr'] = mfr
        if match_by == 'makat':
            g['match_by'] = 'makat'
        g['total'] += qty
        g['lines'] += 1
        if len(g['parts']) < 60:
            g['parts'].append({'line': line_no, 'qty': _fmt_decimal(qty)})
        stats['used_lines'] += 1

    if not groups:
        if problems['sci']:
            raise ValueError('כל המק"טים בקובץ בפורמט מדעי (כמו 8.01E+08) — הקובץ נשמר ב-Excel והמספרים נפגמו. '
                             'יש לייצא מחדש מהתלתן ולהעלות בלי לשמור ב-Excel.')
        raise ValueError(f'לא נמצאו שורות עם מק"ט בעמודה {_col_letter(id_idx)}. בדוק שזה קובץ הייצוא הנכון.')

    rows = []
    for gkey in order:
        g = groups[gkey]
        total = g['total']
        flags = []
        if total != total.to_integral_value():
            flags.append('fraction')
        qty_int = int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))
        if qty_int < 0:
            flags.append('negative')
            qty_int = 0
        a = g['asset']
        rows.append({
            'serial':       g['makats'][0],
            'makats':       g['makats'],
            'mfr':          g['mfr'],
            'lines':        g['lines'],
            'parts':        g['parts'],
            'sum_exact':    _fmt_decimal(total),
            'flags':        flags,
            'add_qty':      qty_int,
            'found':        a is not None,
            'match_by':     g['match_by'],
            'asset_id':     str(a.id) if a else None,
            'product_id':   (a.serial_number or '') if a else '',
            'component_id': (a.component_id or '') if a else '',
            'description':  (a.model or '') if a else '',
            'current_qty':  int(a.quantity or 0) if a else 0,
        })

    return {
        'rows': rows,
        'columns': {'id': col_info(id_idx), 'qty': col_info(qty_idx),
                    'mfr': col_info(mfr_idx)},
        'has_header': has_header,
        'encoding': encoding,
        'stats': {**stats, 'items': len(rows),
                  'merged_lines': stats['used_lines'] - len(rows)},
        'problems': {
            'no_makat': problems['no_makat'][:50], 'no_makat_count': len(problems['no_makat']),
            'bad_qty':  problems['bad_qty'][:50],  'bad_qty_count':  len(problems['bad_qty']),
            'sci':      problems['sci'][:50],      'sci_count':      len(problems['sci']),
        },
    }


def _fmt_decimal(d):
    s = format(d.normalize(), 'f')
    return s if s not in ('-0',) else '0'


@assets_bp.route('/import-qty/commit', methods=['POST'])
@login_required
def import_qty_commit():
    if not current_user.can_edit:
        abort(403)

    data = request.get_json(silent=True)
    if not data or not isinstance(data, list):
        return jsonify({'ok': False, 'error': 'Invalid payload'}), 400
    if len(data) == 0:
        return jsonify({'ok': False, 'error': 'אין פריטים לעדכון.'}), 400

    from bson import ObjectId
    from bson.errors import InvalidId

    # The preview already merges every file line of an item into one row; if the
    # same asset still arrives twice, the quantities are added, never overwritten.
    targets, order, errors = {}, [], []
    for item in data:
        if not isinstance(item, dict):
            continue
        serial = str(item.get('serial') or '?')
        try:
            qty = int(item.get('add_qty'))
            oid = ObjectId(str(item.get('asset_id')))
        except (ValueError, TypeError, InvalidId):
            errors.append(serial)
            continue
        if qty < 0:
            errors.append(serial)
            continue
        if oid not in targets:
            targets[oid] = 0
            order.append((oid, serial))
        targets[oid] += qty

    updated = []
    for oid, serial in order:
        asset = Asset.objects(id=oid).first()
        if not asset:
            errors.append(serial)
            continue
        old_qty = int(asset.quantity or 0)
        asset.quantity = targets[oid]
        asset.save()
        updated.append({
            'serial':       asset.serial_number,
            'component_id': asset.component_id or '',
            'model':        asset.model or '',
            'old_qty':      old_qty,
            'new_qty':      asset.quantity,
        })

    if updated:
        _clear_asset_caches()
        changed = [u for u in updated if u['old_qty'] != u['new_qty']]
        audit('inventory', 'import', f'{len(updated)} items',
              f'{len(changed)} quantities changed: ' + '; '.join(f"{u['serial']} {u['old_qty']}→{u['new_qty']}" for u in changed[:200])
              + (' ...' if len(changed) > 200 else ''))

    return jsonify({'ok': True, 'updated': updated, 'errors': errors})


# ── Sub-category management ──────────────────────────────────────────────────

def _back_to_list():
    return redirect(url_for('assets.list_assets'))


@assets_bp.route('/subcategories/new', methods=['POST'])
@login_required
def new_subcategory():
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    name = _norm_sub_name(request.form.get('name'))
    oid = _oid(request.form.get('category_id'))
    at = AssetType.objects(id=oid).first() if oid else None
    if at is None or not name:
        flash(t.get('flash_subcat_invalid', 'Choose a category and type a name for the sub-category.'), 'danger')
        return _back_to_list()
    existing = list(SubCategory.objects(asset_type=at))
    if any(x.name.lower() == name.lower() for x in existing):
        flash(t.get('flash_subcat_exists', 'A sub-category named "{name}" already exists in this category.').format(name=name), 'danger')
        return _back_to_list()
    SubCategory(asset_type=at, name=name,
                sort_order=max([x.sort_order or 0 for x in existing], default=-1) + 1).save()

    moved = 0
    prefix = (request.form.get('prefix') or '').strip()
    if prefix:
        # Only items not already in one of this category's sub-categories are pulled in.
        moved = Asset.objects(asset_type=at, serial_number__istartswith=prefix,
                              subcategory__nin=[x.name for x in existing]).update(set__subcategory=name)
    _clear_asset_caches()
    msg = t.get('flash_subcat_created', 'Sub-category "{name}" created.').format(name=name)
    if prefix:
        msg += ' ' + t.get('flash_subcat_moved', '{n} items were added to it.').format(n=moved)
    audit('inventory', 'create', name, 'sub-category')
    flash(msg, 'success')
    return _back_to_list()


@assets_bp.route('/subcategories/<id>/rename', methods=['POST'])
@login_required
def rename_subcategory(id):
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    sc = get_or_404(SubCategory, id)
    new = _norm_sub_name(request.form.get('name'))
    old = sc.name
    if not new:
        flash(t.get('flash_subcat_invalid', 'Choose a category and type a name for the sub-category.'), 'danger')
    elif new != old:
        if SubCategory.objects(asset_type=sc.asset_type, name__iexact=new, id__ne=sc.id).first():
            flash(t.get('flash_subcat_exists', 'A sub-category named "{name}" already exists in this category.').format(name=new), 'danger')
        else:
            Asset.objects(asset_type=sc.asset_type, subcategory=old).update(set__subcategory=new)
            sc.name = new
            sc.save()
            _clear_asset_caches()
            audit('inventory', 'update', new, 'sub-category renamed')
            flash(t.get('flash_subcat_renamed', 'Sub-category renamed to "{name}".').format(name=new), 'success')
    return _back_to_list()


@assets_bp.route('/subcategories/<id>/delete', methods=['POST'])
@login_required
def delete_subcategory(id):
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    sc = get_or_404(SubCategory, id)
    name = sc.name
    Asset.objects(asset_type=sc.asset_type, subcategory=name).update(unset__subcategory=1)
    sc.delete()
    _clear_asset_caches()
    audit('inventory', 'delete', name, 'sub-category')
    flash(t.get('flash_subcat_deleted', 'Sub-category "{name}" deleted. Its items stay in the category.').format(name=name), 'warning')
    return _back_to_list()


@assets_bp.route('/subcategories/<id>/move', methods=['POST'])
@login_required
def move_subcategory(id):
    if not current_user.can_edit:
        abort(403)
    sc = get_or_404(SubCategory, id)
    siblings = list(SubCategory.objects(asset_type=sc.asset_type).order_by('sort_order', 'name'))
    pos = [x.id for x in siblings].index(sc.id)
    other = pos - 1 if request.form.get('direction') == 'up' else pos + 1
    if 0 <= other < len(siblings):
        siblings[pos], siblings[other] = siblings[other], siblings[pos]
    for i, x in enumerate(siblings):
        if x.sort_order != i:
            x.update(set__sort_order=i)
    return _back_to_list()


@assets_bp.route('/bulk-subcategory', methods=['POST'])
@login_required
def bulk_subcategory():
    """Moves every checked asset into one sub-category (or out of any, if none is chosen).
    Assets from a different category than the sub-category are skipped."""
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    ids = [o for o in (_oid(x) for x in request.form.getlist('ids')[:5000]) if o is not None]
    if not ids:
        flash(t.get('flash_no_selection', 'No assets selected.'), 'warning')
        return _back_to_list()
    sc_oid = _oid(request.form.get('subcategory_id'))
    if sc_oid is None:
        n = Asset.objects(id__in=ids).update(unset__subcategory=1)
        flash(t.get('flash_subcat_cleared', '{n} items removed from their sub-category.').format(n=n), 'success')
    else:
        sc = SubCategory.objects(id=sc_oid).first()
        if sc is None:
            flash(t.get('flash_subcat_invalid', 'Choose a category and type a name for the sub-category.'), 'danger')
            return _back_to_list()
        n = Asset.objects(id__in=ids, asset_type=sc.asset_type).update(set__subcategory=sc.name)
        recat = 0
        if request.form.get('move_category') == '1':
            # Explicitly allowed by the picker: items from other categories change category too.
            recat = Asset.objects(id__in=ids, asset_type__ne=sc.asset_type).update(
                set__asset_type=sc.asset_type, set__subcategory=sc.name)
        total = n + recat
        msg = t.get('flash_subcat_assigned', '{n} items moved to "{name}".').format(n=total, name=sc.name)
        if recat:
            msg += ' ' + t.get('flash_subcat_recat', '{c} of them changed category.').format(c=recat)
        if total < len(ids):
            msg += ' ' + t.get('flash_subcat_skipped', '{k} items from other categories were not moved.').format(k=len(ids) - total)
        if total:
            audit('inventory', 'move', sc.name, f'{total} items moved to sub-category')
        flash(msg, 'success' if total else 'warning')
    _clear_asset_caches()
    return _back_to_list()


# ── Category (AssetType) management ──────────────────────────────────────────

class CategoryForm(FlaskForm):
    name     = StringField('Category Name', validators=[DataRequired(), Length(max=100)])
    category = StringField('Group',         validators=[Optional(), Length(max=100)])
    submit   = SubmitField('Save')


@assets_bp.route('/categories')
@login_required
def list_categories():
    cats = list(AssetType.objects.order_by('category', 'name'))
    counts = {r['_id']: r['count'] for r in Asset._get_collection().aggregate([
        {'$group': {'_id': '$asset_type_id', 'count': {'$sum': 1}}}
    ])}
    for cat in cats:
        cat.asset_count = counts.get(cat.id, 0)
    return render_template('assets/categories.html', categories=cats)


@assets_bp.route('/categories/new', methods=['GET', 'POST'])
@login_required
def new_category():
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    form = CategoryForm()
    if form.validate_on_submit():
        AssetType(name=form.name.data.strip(), category=form.category.data.strip()).save()
        _invalidate_type_caches()
        audit('inventory', 'create', form.name.data, 'category')
        flash(t.get('flash_category_created', 'Category "{name}" created.').format(name=form.name.data), 'success')
        return redirect(url_for('assets.list_assets'))
    return render_template('assets/category_form.html', form=form, title='New Category')


@assets_bp.route('/categories/<id>/edit', methods=['GET', 'POST'])
@login_required
def edit_category(id):
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    cat  = get_or_404(AssetType, id)
    form = CategoryForm(obj=cat)
    if form.validate_on_submit():
        cat.name     = form.name.data.strip()
        cat.category = form.category.data.strip()
        cat.save()
        _invalidate_type_caches()
        audit('inventory', 'update', cat.name, 'category')
        flash(t.get('flash_category_updated', 'Category "{name}" updated.').format(name=cat.name), 'success')
        return redirect(url_for('assets.list_assets'))
    return render_template('assets/category_form.html', form=form, title='Edit Category', cat=cat)


@assets_bp.route('/categories/<id>/delete', methods=['POST'])
@login_required
def delete_category(id):
    if not current_user.is_admin:
        abort(403)
    t = getattr(g, 't', {})
    cat = get_or_404(AssetType, id)
    name = cat.name
    if Asset.objects(asset_type=cat).count():
        flash(t.get('flash_category_in_use', 'Cannot delete "{name}" — it is used by existing assets.').format(name=name), 'danger')
    else:
        SubCategory.objects(asset_type=cat).delete()
        cat.delete()
        _invalidate_type_caches()
        audit('inventory', 'delete', name, 'category')
        flash(t.get('flash_category_deleted', 'Category "{name}" deleted.').format(name=name), 'warning')
    return redirect(url_for('assets.list_assets'))
