import os
import re
import secrets
import traceback
from datetime import datetime
from flask import (Blueprint, render_template, redirect, url_for, flash,
                   request, abort, g, current_app, jsonify, send_from_directory)
from flask_login import login_required, current_user
from app import cache

from app.models.purchase import Purchase, PurchaseItem, STATUSES, ACTIVE_STATUSES, MANUAL_STATUSES, CURRENCIES, STATUS_COLORS
from app.models.asset import Asset
from app.utils.mongo_helpers import get_or_404
from app.utils.audit import audit, diff, summary

purchases_bp = Blueprint('purchases', __name__, url_prefix='/purchases')




ALLOWED_EXTENSIONS = {'pdf', 'xlsx', 'xls', 'csv', 'doc', 'docx', 'png', 'jpg'}


def _invalidate_purchases_cache():
    cache.delete('purchases_active')
    cache.delete('purchases_history')
    # the inventory list and the dashboard show what is on order
    try:
        from app.routes.assets import _assets_aggregations
        from app.routes.main import _dashboard_data
        for fn in (_assets_aggregations, _dashboard_data):
            cache.delete_memoized(fn)
    except Exception:
        pass


def _allowed(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def _bom_dir():
    d = os.path.join(current_app.root_path, 'uploads', 'bom')
    os.makedirs(d, exist_ok=True)
    return d


def _save_bom_file(file):
    if not file or not file.filename:
        return None
    if not _allowed(file.filename):
        return None
    # keep the (Hebrew) name; secure_filename drops every Hebrew letter and two files became one
    stem, ext = os.path.splitext(os.path.basename(file.filename.replace('\\', '/')))
    stem = re.sub(r'[^\w\-. ()]+', '_', stem).strip(' .')[:60] or 'file'
    filename = f"{datetime.utcnow():%Y%m%d%H%M%S}_{secrets.token_hex(3)}_{stem}{ext.lower()}"
    file.save(os.path.join(_bom_dir(), filename))
    return filename


@purchases_bp.route('/bom/<path:filename>')
@login_required
def serve_bom(filename):
    if not current_user.can_edit:
        abort(403)
    return send_from_directory(_bom_dir(), filename)


def _parse_date(val):
    if not val:
        return None
    try:
        return datetime.strptime(val.strip(), '%Y-%m-%d')
    except ValueError:
        return None


def _parse_items(form, assets_by_id):
    items = []
    ids  = form.getlist('item_asset_id')
    qtys = form.getlist('item_quantity')
    for aid, qty in zip(ids, qtys):
        if not aid or not qty:
            continue
        asset = assets_by_id.get(aid)
        if not asset:
            continue
        try:
            q = int(qty)
        except ValueError:
            continue
        if q < 1:
            continue
        # the same item twice on one order is one line with both quantities
        same = next((i for i in items if i.asset.id == asset.id), None)
        if same:
            same.quantity += q
        else:
            items.append(PurchaseItem(asset=asset, quantity=q))
    return items


def _po_snapshot(p):
    return {'Name': p.name, 'Status': p.status, 'Amount': p.amount, 'Currency': p.currency, 'EMF': p.emf,
            'Requirement': p.requirement, 'Order': p.order, 'Estimate no.': p.estimate_number,
            'BOM file': p.bom_file, 'Order file': p.order_file, 'Notes': p.notes,
            'Items': len(p.items or [])}


def _parse_amount(val):
    """'5,000.50' -> 5000.5 (rounded to whole agorot/cents). Empty -> None.
    Anything else that is not a normal non-negative number raises ValueError."""
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
    s = str(val or '').replace(',', '').replace('₪', '').replace('$', '').replace(' ', '').replace(' ', '').strip()
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(val)
    if not d.is_finite() or d < 0 or d > Decimal('1e13'):
        raise ValueError(val)
    return float(d.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def _amount_ok(val):
    try:
        _parse_amount(val)
        return True
    except ValueError:
        return False


def _merge_items(new_items, old_items):
    """Keep what was already received (and the unit price) for items that stay on the order."""
    old, got = {}, {}
    for it in old_items or []:
        try:
            key = str(it.asset.id)
            old[key] = it
            got[key] = got.get(key, 0) + (it.received_qty or 0)
        except Exception:
            pass
    for it in new_items:
        prev = old.get(str(it.asset.id))
        if prev:
            it.received_qty = got[str(it.asset.id)]
            it.unit_price = prev.unit_price or 0
            if it.quantity < it.received_qty:
                it.quantity = it.received_qty
    return new_items


def _grouped_assets():
    from collections import defaultdict
    # select_related eagerly loads asset_type — prevents N lazy-load queries in the loop
    assets = list(Asset.objects.only(
        'id', 'component_id', 'serial_number', 'model', 'asset_type', 'price_usd', 'price_nis'
    ).order_by('component_id').select_related(max_depth=1))
    groups = defaultdict(list)
    for a in assets:
        try:
            cat = a.asset_type.name if a.asset_type else '—'
        except Exception:
            cat = '—'
        groups[cat].append(a)
    return assets, sorted(groups.items())


_HISTORY_STATUSES = ['Order Received in Warehouse', 'בוטל']


@purchases_bp.route('/')
@login_required
def list_purchases():
    if current_user.is_warehouse:
        abort(403)
    try:
        purchases = cache.get('purchases_active')
        if purchases is None:
            purchases = list(Purchase.objects.order_by('-created_at'))
            cache.set('purchases_active', purchases, timeout=30)
    except Exception:
        err = traceback.format_exc()
        current_app.logger.error('list_purchases error:\n' + err)
        flash('שגיאה בטעינת רכשים. נסה שוב.', 'danger')
        purchases = []
    return render_template('purchases/list.html', purchases=purchases, manual_statuses=MANUAL_STATUSES)


@purchases_bp.route('/history')
@login_required
def purchase_history():
    if current_user.is_warehouse:
        abort(403)
    try:
        purchases = cache.get('purchases_history')
        if purchases is None:
            purchases = list(Purchase.objects(status__in=_HISTORY_STATUSES).order_by('-created_at'))
            cache.set('purchases_history', purchases, timeout=30)
    except Exception:
        err = traceback.format_exc()
        current_app.logger.error('purchase_history error:\n' + err)
        flash('שגיאה בטעינת היסטוריה. נסה שוב.', 'danger')
        purchases = []
    return render_template('purchases/history.html', purchases=purchases)


# ── Reception: signed orders only, read-only, with file downloads ─────────────
RECEPTION_STATUS = 'Order Signed'


def _reception_allowed():
    if not current_user.is_reception:   # this page is for the reception role only
        abort(403)


def _reception_purchase(id):
    """A purchase the reception page may show: only one whose order is signed."""
    _reception_allowed()
    purchase = get_or_404(Purchase, id)
    if purchase.status != RECEPTION_STATUS:
        abort(404)
    return purchase


@purchases_bp.route('/reception')
@login_required
def reception():
    _reception_allowed()
    q = (request.args.get('q') or '').strip()
    purchases = list(Purchase.objects(status=RECEPTION_STATUS).only(
        'name', 'emf', 'requirement', 'order', 'estimate_number', 'bom_date', 'bom_file',
        'order_file', 'created_at', 'items', 'status').order_by('-created_at'))
    if q:
        ql = q.lower()
        purchases = [p for p in purchases
                     if any(ql in (v or '').lower() for v in (p.name, p.emf, p.requirement, p.order, p.estimate_number))]
    return render_template('purchases/reception.html', purchases=purchases, q=q)


@purchases_bp.route('/reception/<id>')
@login_required
def reception_detail(id):
    purchase = _reception_purchase(id)
    return render_template('purchases/reception_detail.html', purchase=purchase)


@purchases_bp.route('/reception/<id>/file/<which>')
@login_required
def reception_file(id, which):
    purchase = _reception_purchase(id)
    name = {'bom': purchase.bom_file, 'order': purchase.order_file}.get(which)
    if not name:
        abort(404)
    return send_from_directory(_bom_dir(), name, as_attachment=True)


@purchases_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new_purchase():
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})

    try:
        assets, grouped_assets = _grouped_assets()
    except Exception:
        err = traceback.format_exc()
        current_app.logger.error('new_purchase _grouped_assets error:\n' + err)
        flash('Error loading data. Please try again.', 'danger')
        return redirect(url_for('purchases.list_purchases') + '?status=all')

    assets_by_id = {str(a.id): a for a in assets}

    if request.method == 'POST':
        try:
            bom_filename = None
            f = request.files.get('bom_file')
            if f and f.filename:
                bom_filename = _save_bom_file(f)
            order_filename = _save_bom_file(request.files.get('order_file'))

            status = request.form.get('status', 'BOM Transferred')
            if status not in STATUSES:
                status = 'BOM Transferred'
            currency = request.form.get('currency', 'ILS')
            if currency not in CURRENCIES:
                currency = 'ILS'

            name = request.form.get('name', '').strip()
            amount_ok = _amount_ok(request.form.get('amount'))
            if not name or not amount_ok:
                flash(t.get('flash_name_required', 'Purchase name is required.') if not name
                      else t.get('flash_amount_invalid', 'The amount is not a valid number.'), 'danger')
                # Build prefill_items so the items list is preserved
                asset_ids = request.form.getlist('item_asset_id')
                quantities = request.form.getlist('item_quantity')
                prefill_items = []
                for aid, qty in zip(asset_ids, quantities):
                    a = assets_by_id.get(aid)
                    if a:
                        prefill_items.append({'asset': a, 'quantity': int(qty or 1)})
                return render_template('purchases/form.html', purchase=None,
                                       assets=assets, grouped_assets=grouped_assets,
                                       statuses=MANUAL_STATUSES, currencies=CURRENCIES,
                                       form_data=request.form,
                                       prefill_items=prefill_items)

            bom_date = _parse_date(request.form.get('bom_date'))
            estimate_number = request.form.get('estimate_number', '').strip() or None
            amount = _parse_amount(request.form.get('amount'))
            emf = request.form.get('emf', '').strip() or None
            requirement = request.form.get('requirement', '').strip() or None
            order = request.form.get('order', '').strip() or None
            notes = request.form.get('notes', '').strip()[:2000] or None
            items = _parse_items(request.form, assets_by_id)

            p = Purchase(
                name            = name,
                bom_date        = bom_date,
                estimate_number = estimate_number,
                amount          = amount,
                currency        = currency,
                emf             = emf,
                requirement     = requirement,
                order           = order,
                notes           = notes,
                status          = status,
                bom_file        = bom_filename,
                order_file      = order_filename,
                items           = items,
            )
            p.save()
            _invalidate_purchases_cache()
            audit('purchases', 'create', p.name, summary(_po_snapshot(p)))
            flash(t.get('flash_purchase_created', 'Purchase created successfully.'), 'success')
            return redirect(url_for('purchases.list_purchases') + '?status=all')

        except Exception:
            err = traceback.format_exc()
            current_app.logger.error('Purchase create error:\n' + err)
            flash('שגיאה ביצירת רכש. נסה שוב.', 'danger')

    return render_template('purchases/form.html', purchase=None,
                           assets=assets, grouped_assets=grouped_assets,
                           statuses=[s for s in MANUAL_STATUSES if s != 'בוטל'],
                           currencies=CURRENCIES,
                           form_data=None, prefill_items=[])


@purchases_bp.route('/<id>')
@login_required
def detail(id):
    if current_user.is_warehouse:
        abort(403)
    purchase = get_or_404(Purchase, id)
    from app.routes.estimates import linked_records
    linked, linked_hidden = linked_records('budget_purchase', purchase.id)
    return render_template('purchases/detail.html', purchase=purchase,
                           linked=linked, linked_hidden=linked_hidden)


@purchases_bp.route('/<id>/edit', methods=['GET', 'POST'])
@login_required
def edit(id):
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    purchase = get_or_404(Purchase, id)
    try:
        assets, grouped_assets = _grouped_assets()
    except Exception:
        err = traceback.format_exc()
        current_app.logger.error('edit _grouped_assets error:\n' + err)
        flash('Error loading data. Please try again.', 'danger')
        return redirect(url_for('purchases.detail', id=id))
    assets_by_id = {str(a.id): a for a in assets}

    if purchase.status in ('Order Received in Warehouse', 'בוטל'):
        flash(t.get('flash_purchase_edit_locked', 'Cannot edit an order in this status.'), 'warning')
        return redirect(url_for('purchases.detail', id=purchase.id))

    if request.method == 'POST':
        new_file = request.files.get('bom_file')
        bom_filename = purchase.bom_file
        if new_file and new_file.filename:
            saved = _save_bom_file(new_file)
            if saved:
                bom_filename = saved

        order_filename = purchase.order_file
        new_order = request.files.get('order_file')
        if new_order and new_order.filename:
            saved_o = _save_bom_file(new_order)
            if saved_o:
                order_filename = saved_o

        old_status = purchase.status
        if old_status in ('Order Received in Warehouse', 'בוטל'):
            flash(t.get('flash_purchase_edit_locked', 'Cannot edit an order in this status.'), 'warning')
            return redirect(url_for('purchases.detail', id=purchase.id))
        status = request.form.get('status', purchase.status)
        if status not in STATUSES:
            status = purchase.status
        # Cannot set TO "Order Received in Warehouse" from edit form — warehouse page only
        if status == 'Order Received in Warehouse':
            status = purchase.status
        currency = request.form.get('currency', purchase.currency)
        if currency not in CURRENCIES:
            currency = purchase.currency

        name = request.form.get('name', '').strip()
        if not name:
            flash(t.get('flash_name_required', 'Task name is required.'), 'danger')
            return redirect(url_for('purchases.edit', id=purchase.id))
        if not _amount_ok(request.form.get('amount')):
            flash(t.get('flash_amount_invalid', 'The amount is not a valid number.'), 'danger')
            return redirect(url_for('purchases.edit', id=purchase.id))
        _before = _po_snapshot(purchase)
        purchase.name            = name
        purchase.bom_date        = _parse_date(request.form.get('bom_date'))
        purchase.estimate_number = request.form.get('estimate_number', '').strip() or None
        purchase.amount          = _parse_amount(request.form.get('amount'))
        purchase.currency        = currency
        purchase.emf             = request.form.get('emf', '').strip() or None
        purchase.requirement     = request.form.get('requirement', '').strip() or None
        purchase.order           = request.form.get('order', '').strip() or None
        purchase.notes           = request.form.get('notes', '').strip()[:2000] or None
        purchase.status          = status
        purchase.bom_file        = bom_filename
        purchase.order_file      = order_filename
        purchase.items           = _merge_items(_parse_items(request.form, assets_by_id), purchase.items)
        try:
            purchase.save()
            _invalidate_purchases_cache()
        except Exception as e:
            current_app.logger.error('Purchase save error: %s', e)
            flash('שגיאה בשמירת הרכש. נסה שוב.', 'danger')
            return render_template('purchases/form.html', purchase=purchase,
                                   assets=assets, grouped_assets=grouped_assets,
                                   statuses=MANUAL_STATUSES, currencies=CURRENCIES)

        _RECEIVED  = 'Order Received in Warehouse'
        _CANCELLED = 'בוטל'

        if old_status == _RECEIVED and status in ACTIVE_STATUSES:
            Purchase._get_collection().update_one(
                {'_id': purchase.id},
                {'$unset': {'received_at': ''}}
            )
            flash('הסטטוס שונה בחזרה — הקליטה בוטלה.', 'warning')

        elif old_status == _CANCELLED and status in ACTIVE_STATUSES:
            flash('ההזמנה הופעלה מחדש.', 'info')

        elif old_status != _CANCELLED and status == _CANCELLED:
            if old_status == _RECEIVED:
                Purchase._get_collection().update_one(
                    {'_id': purchase.id},
                    {'$unset': {'received_at': ''}}
                )
            flash('ההזמנה בוטלה.', 'warning')

        _ch = diff(_before, _po_snapshot(purchase))
        if _ch:
            audit('purchases', 'update', purchase.name, _ch)
        flash(t.get('flash_purchase_updated', 'Purchase updated successfully.'), 'success')
        return redirect(url_for('purchases.detail', id=purchase.id))

    return render_template('purchases/form.html', purchase=purchase,
                           assets=assets, grouped_assets=grouped_assets,
                           statuses=MANUAL_STATUSES, currencies=CURRENCIES,
                           ACTIVE_STATUSES=ACTIVE_STATUSES)


@purchases_bp.route('/<id>/order-file', methods=['POST'])
@login_required
def order_file(id):
    """Upload, replace or remove the order output file. Allowed in every status,
    because it is normally attached after the order was received."""
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    purchase = get_or_404(Purchase, id)
    if request.form.get('remove') == '1':
        purchase.order_file = None
        purchase.save()
        audit('purchases', 'update', purchase.name, 'order file removed')
        flash(t.get('flash_order_file_removed', 'Order file removed.'), 'info')
        return redirect(url_for('purchases.detail', id=purchase.id))
    f = request.files.get('order_file')
    if not f or not f.filename:
        flash(t.get('flash_order_file_choose', 'Choose a file first.'), 'warning')
    elif not _allowed(f.filename):
        flash(t.get('flash_order_file_type', 'File type not allowed (pdf, xlsx, xls, csv, doc, docx, png, jpg).'), 'danger')
    else:
        purchase.order_file = _save_bom_file(f)
        purchase.save()
        audit('purchases', 'update', purchase.name, 'order file: ' + (purchase.order_file or ''))
        flash(t.get('flash_order_file_saved', 'Order file uploaded.'), 'success')
    return redirect(url_for('purchases.detail', id=purchase.id))


@purchases_bp.route('/<id>/quick-status', methods=['POST'])
@login_required
def quick_status(id):
    if not current_user.can_edit:
        return jsonify({'ok': False, 'error': 'אין הרשאה'}), 403
    purchase = get_or_404(Purchase, id)
    new_status = request.form.get('status', '').strip()
    if new_status not in MANUAL_STATUSES:
        return jsonify({'ok': False, 'error': 'סטטוס לא חוקי'}), 400

    old_status = purchase.status
    _RECEIVED  = 'Order Received in Warehouse'
    _CANCELLED = 'בוטל'
    t = getattr(g, 't', {})

    # "Order Received in Warehouse" is a warehouse-only terminal status — admin cannot
    # change FROM it either. Use delete or a dedicated admin action to correct mistakes.
    if old_status == _RECEIVED:
        return jsonify({'ok': False, 'error': t.get('flash_purchase_status_locked', 'Cannot change the status of a received order.')}), 400

    purchase.status = new_status

    if old_status == _RECEIVED and new_status in ACTIVE_STATUSES:
        Purchase._get_collection().update_one(
            {'_id': purchase.id}, {'$unset': {'received_at': ''}}
        )

    elif old_status != _CANCELLED and new_status == _CANCELLED:
        if old_status == _RECEIVED:
            Purchase._get_collection().update_one(
                {'_id': purchase.id}, {'$unset': {'received_at': ''}}
            )

    purchase.save()
    _invalidate_purchases_cache()

    key = 'purchase_status_' + new_status.lower().replace(' ', '_')
    label = t.get(key, new_status)
    if old_status != new_status:
        audit('purchases', 'status', purchase.name, f'{old_status} → {new_status}')
    return jsonify({'ok': True, 'status': new_status, 'color': STATUS_COLORS.get(new_status, 'secondary'), 'label': label})


@purchases_bp.route('/<id>/delete', methods=['POST'])
@login_required
def delete(id):
    if not current_user.is_admin:
        abort(403)
    t = getattr(g, 't', {})
    purchase = get_or_404(Purchase, id)
    was_received = purchase.status == 'Order Received in Warehouse'
    was_history  = purchase.status in _HISTORY_STATUSES

    from app.models.estimate import Estimate
    Estimate.objects(budget_purchase=purchase.id).update(set__budget_purchase=None)
    purchase.delete()
    _invalidate_purchases_cache()
    audit('purchases', 'delete', purchase.name, f'status: {purchase.status}')
    flash(t.get('flash_purchase_deleted', 'Purchase deleted.'), 'warning')

    # Route back to history if the purchase was in the history list
    if was_history:
        return redirect(url_for('purchases.purchase_history'))
    return redirect(url_for('purchases.list_purchases') + '?status=all')


@purchases_bp.route('/<id>/items-json')
@login_required
def items_json(id):
    if not current_user.can_edit:
        return jsonify({'ok': False, 'error': 'אין הרשאה'}), 403
    purchase = get_or_404(Purchase, id)
    items = []
    for item in purchase.items:
        a = item.safe_asset
        if not a:
            continue
        items.append({
            'asset_id':        str(a.id),
            'serial_number':   a.serial_number or '',
            'model':           a.model or '',
            'quantity':        item.quantity or 0,
            'received_qty':    item.received_qty or 0,
            'is_fully_received': item.is_fully_received,
        })
    return jsonify({'ok': True, 'name': purchase.name, 'items': items})


@purchases_bp.route('/<id>/verify', methods=['POST'])
@login_required
def verify(id):
    if not current_user.can_edit:
        return jsonify({'ok': False, 'error': 'אין הרשאה'}), 403
    t = getattr(g, 't', {})
    purchase = get_or_404(Purchase, id)

    if purchase.status not in ('Order Signed', 'Partial Delivery'):
        return jsonify({'ok': False, 'error': t.get('flash_purchase_receive_early', 'לא ניתן לקלוט בסטטוס זה')}), 400

    verified_ids = set(request.form.getlist('verified_ids[]'))

    for item in purchase.items:
        a = item.safe_asset
        if not a:
            continue
        asset_id_str = str(a.id)
        if asset_id_str in verified_ids and not item.is_fully_received:
            remaining = (item.quantity or 0) - (item.received_qty or 0)
            try:
                qty = int(request.form.get('qty_' + asset_id_str, remaining))
            except (ValueError, TypeError):
                qty = remaining
            qty = max(0, min(qty, remaining))
            if qty > 0:
                item.received_qty = (item.received_qty or 0) + qty

    active_items  = [i for i in purchase.items if i.safe_asset]
    total         = len(active_items)
    fully_done    = sum(1 for i in active_items if i.is_fully_received)
    any_received  = sum(1 for i in active_items if (i.received_qty or 0) > 0)

    if fully_done == total and total > 0:
        purchase.status = 'Order Received in Warehouse'
        if not purchase.received_at:
            purchase.received_at = datetime.utcnow()
    elif any_received > 0:
        purchase.status = 'Partial Delivery'

    purchase.save()
    _invalidate_purchases_cache()
    audit('purchases', 'receive', purchase.name, f'{fully_done}/{total} lines fully received; status: {purchase.status}')

    skey  = 'purchase_status_' + purchase.status.lower().replace(' ', '_')
    label = t.get(skey, purchase.status)
    return jsonify({
        'ok':        True,
        'status':    purchase.status,
        'color':     STATUS_COLORS.get(purchase.status, 'secondary'),
        'label':     label,
        'fully_done': fully_done,
        'total':     total,
    })


@purchases_bp.route('/<id>/receive', methods=['GET', 'POST'])
@login_required
def receive(id):
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    purchase = get_or_404(Purchase, id)

    if purchase.status not in ('Order Signed', 'Partial Delivery', 'Order Received in Warehouse'):
        flash(t.get('flash_purchase_receive_early', 'Items can only be received after the order is signed.'), 'warning')
        return redirect(url_for('purchases.list_purchases') + '?status=all')

    if request.method == 'GET':
        return render_template('purchases/receive.html', purchase=purchase)

    # POST — process received quantities
    any_received = False
    posted = {}   # units still to book per item (an old order may list an item on two lines)
    for item in purchase.items:
        a = item.safe_asset
        if not a:
            continue
        key = str(a.id)
        if key not in posted:
            posted[key] = 0
            for v in request.form.getlist(f'received_now_{key}'):
                try:
                    posted[key] += max(0, int(v or 0))
                except (ValueError, TypeError):
                    pass
        now_val = posted[key]
        now_val = max(0, min(now_val, item.remaining_qty))
        if now_val > 0:
            item.received_qty = (item.received_qty or 0) + now_val
            posted[str(a.id)] -= now_val
            any_received = True

    # Recalculate status
    active_items = [i for i in purchase.items if i.safe_asset]
    total        = len(active_items)
    fully_done   = sum(1 for i in active_items if i.is_fully_received)
    any_received_total = sum(1 for i in active_items if (i.received_qty or 0) > 0)

    fully_received_now = fully_done == total and total > 0
    if fully_received_now:
        purchase.status = 'Order Received in Warehouse'
        if not purchase.received_at:
            purchase.received_at = datetime.utcnow()
        audit('purchases', 'receive', purchase.name, 'all items received')
        flash(t.get('flash_all_items_received', 'All items received — order completed!'), 'success')
    elif any_received_total > 0:
        purchase.status = 'Partial Delivery'
        received_units = sum(i.received_qty or 0 for i in active_items)
        total_units    = sum(i.quantity or 0 for i in active_items)
        audit('purchases', 'receive', purchase.name, f'{received_units}/{total_units} units received')
        flash(t.get('flash_partial_receipt', 'Receipt updated — {received} of {total} units received.').format(received=received_units, total=total_units), 'info')
    elif not any_received:
        flash(t.get('flash_no_quantities_entered', 'No quantities were entered.'), 'warning')

    purchase.save()
    _invalidate_purchases_cache()
    return redirect(url_for('purchases.list_purchases') + '?status=all')
