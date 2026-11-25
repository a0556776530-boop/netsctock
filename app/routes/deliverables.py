import io
from datetime import datetime

from flask import (Blueprint, render_template, redirect, url_for, flash,
                   request, abort, g, jsonify, send_file)
from flask_login import login_required, current_user

from app.models.deliverable import Deliverable, STATUSES, STATUS_COLORS
from app.models.deliverable_file import DeliverableFile, read_pdf
from app.models.purchase import CURRENCIES
from app.routes.purchases import _parse_date, _parse_amount
from app.utils.mongo_helpers import get_or_404
from app.utils.audit import audit, diff, summary

deliverables_bp = Blueprint('deliverables', __name__, url_prefix='/deliverables')


def _no_warehouse():
    if current_user.is_warehouse:
        abort(403)


def _snap(d):
    return {'Name': d.name, 'Status': d.status, 'Budget date': d.budget_date.strftime('%Y-%m-%d') if d.budget_date else None,
            'Amount': d.amount, 'Currency': d.currency, 'EMF': d.emf, 'Requirement': d.requirement,
            'Order': d.order, 'Notes': d.notes, 'Order file': d.file_name}


def _fill(d, form):
    """Copy the posted form into a Deliverable. Returns an error message or None."""
    name = (form.get('name') or '').strip()
    if not name:
        return 'flash_name_required'
    try:
        _parse_amount(form.get('amount'))
    except ValueError:
        return 'flash_amount_invalid'
    status = form.get('status', d.status or STATUSES[0])
    currency = form.get('currency', d.currency or 'ILS')
    d.name = name[:200]
    d.status = status if status in STATUSES else STATUSES[0]
    d.currency = currency if currency in CURRENCIES else 'ILS'
    d.budget_date = _parse_date(form.get('budget_date'))
    d.amount = _parse_amount(form.get('amount'))
    d.emf = (form.get('emf') or '').strip()[:200] or None
    d.requirement = (form.get('requirement') or '').strip()[:200] or None
    d.order = (form.get('order') or '').strip()[:200] or None
    d.notes = (form.get('notes') or '').strip()[:2000] or None
    return None


MAX_MB = DeliverableFile.MAX_BYTES // (1024 * 1024)


def _file_error(key, t):
    return t.get(key, 'The file must be a PDF, up to {mb}MB.').format(mb=MAX_MB)


def _store_file(d, name, data):
    """Bytes first, then the details the lists show - a failure in between never shows a file that is not there."""
    now = datetime.utcnow()
    DeliverableFile(deliverable=d.id, filename=name, size=len(data), data=data,
                    uploaded_at=now, uploaded_by=current_user.name).save()
    d.file_name, d.file_size, d.file_at, d.file_by = name, len(data), now, current_user.name
    d.save()


@deliverables_bp.route('/<id>/file', methods=['GET'])
@login_required
def order_file(id):
    """The order output PDF: opens in the browser, or downloads with ?dl=1."""
    _no_warehouse()
    d = get_or_404(Deliverable, id)
    f = DeliverableFile.objects(deliverable=d.id).first()
    if f is None:
        abort(404)
    resp = send_file(io.BytesIO(f.data), mimetype='application/pdf',
                     as_attachment=request.args.get('dl') == '1', download_name=f.filename)
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@deliverables_bp.route('/<id>/file', methods=['POST'])
@login_required
def upload_order_file(id):
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    d = get_or_404(Deliverable, id)
    name, data, err = read_pdf(request.files.get('order_file'))
    if err:
        flash(_file_error(err, t), 'danger')
    elif not name:
        flash(t.get('flash_order_file_choose', 'Choose a file first.'), 'warning')
    else:
        old = d.file_name
        _store_file(d, name, data)
        audit('deliverables', 'file', d.name, f'{old} → {name}' if old else name)
        flash(t.get('flash_order_file_saved', 'Order file uploaded.'), 'success')
    return redirect(url_for('deliverables.detail', id=d.id) + '#order-file')


@deliverables_bp.route('/<id>/file/delete', methods=['POST'])
@login_required
def delete_order_file(id):
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    d = get_or_404(Deliverable, id)
    old = d.file_name
    if old:
        d.file_name = d.file_size = d.file_at = d.file_by = None
        d.save()
        DeliverableFile.objects(deliverable=d.id).delete()
        audit('deliverables', 'file_delete', d.name, old)
        flash(t.get('flash_order_file_removed', 'Order file removed.'), 'info')
    return redirect(url_for('deliverables.detail', id=d.id) + '#order-file')


@deliverables_bp.route('/')
@login_required
def list_deliverables():
    _no_warehouse()
    items = list(Deliverable.objects.order_by('-created_at'))
    return render_template('deliverables/list.html', items=items, statuses=STATUSES,
                           status_colors=STATUS_COLORS)


@deliverables_bp.route('/<id>')
@login_required
def detail(id):
    _no_warehouse()
    d = get_or_404(Deliverable, id)
    from app.routes.estimates import linked_records
    linked, linked_hidden = linked_records('budget_deliverable', d.id)
    return render_template('deliverables/detail.html', d=d, status_colors=STATUS_COLORS,
                           linked=linked, linked_hidden=linked_hidden, max_mb=MAX_MB)


@deliverables_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new_deliverable():
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    d = Deliverable(created_by=current_user._get_current_object())
    if request.method == 'POST':
        fname, fdata, ferr = read_pdf(request.files.get('order_file'))
        err = _fill(d, request.form) or ferr
        if err:
            flash(_file_error(err, t) if err.startswith('dlf_') else t.get(err, 'Task name is required.'), 'danger')
            return render_template('deliverables/form.html', d=d, is_edit=False, statuses=STATUSES,
                                   currencies=CURRENCIES, max_mb=MAX_MB, form_data=request.form)
        d.save()
        if fname:
            _store_file(d, fname, fdata)
        audit('deliverables', 'create', d.name, summary(_snap(d)))
        flash(t.get('flash_deliverable_created', 'Deliverable created.'), 'success')
        return redirect(url_for('deliverables.list_deliverables'))
    return render_template('deliverables/form.html', d=d, is_edit=False, statuses=STATUSES,
                           currencies=CURRENCIES, max_mb=MAX_MB, form_data=None)


@deliverables_bp.route('/<id>/edit', methods=['GET', 'POST'])
@login_required
def edit(id):
    if not current_user.can_edit:
        abort(403)
    t = getattr(g, 't', {})
    d = get_or_404(Deliverable, id)
    if request.method == 'POST':
        _before = _snap(d)
        fname, fdata, ferr = read_pdf(request.files.get('order_file'))
        err = _fill(d, request.form) or ferr
        if err:
            flash(_file_error(err, t) if err.startswith('dlf_') else t.get(err, 'Task name is required.'), 'danger')
            return render_template('deliverables/form.html', d=d, is_edit=True, statuses=STATUSES,
                                   currencies=CURRENCIES, max_mb=MAX_MB, form_data=request.form)
        d.save()
        if fname:
            _store_file(d, fname, fdata)
        _ch = diff(_before, _snap(d))
        if _ch:
            audit('deliverables', 'update', d.name, _ch)
        flash(t.get('flash_deliverable_updated', 'Deliverable updated.'), 'success')
        return redirect(url_for('deliverables.list_deliverables'))
    return render_template('deliverables/form.html', d=d, is_edit=True, statuses=STATUSES,
                           currencies=CURRENCIES, max_mb=MAX_MB, form_data=None)


@deliverables_bp.route('/<id>/status', methods=['POST'])
@login_required
def set_status(id):
    if not current_user.can_edit:
        return jsonify({'ok': False, 'error': 'forbidden'}), 403
    d = get_or_404(Deliverable, id)
    new = (request.form.get('status') or '').strip()
    if new not in STATUSES:
        return jsonify({'ok': False, 'error': 'invalid status'}), 400
    old = d.status
    d.status = new
    d.save()
    if old != new:
        audit('deliverables', 'status', d.name, f'{old} → {new}')
    return jsonify({'ok': True, 'status': new, 'color': STATUS_COLORS[new]})


@deliverables_bp.route('/<id>/delete', methods=['POST'])
@login_required
def delete(id):
    if not current_user.is_admin:
        abort(403)
    t = getattr(g, 't', {})
    d = get_or_404(Deliverable, id)
    audit('deliverables', 'delete', d.name, f'{d.status}; amount {d.amount or 0} {d.currency}')
    from app.models.estimate import Estimate
    Estimate.objects(budget_deliverable=d.id).update(set__budget_deliverable=None)
    d.delete()
    DeliverableFile.objects(deliverable=d.id).delete()
    flash(t.get('flash_deliverable_deleted', 'Deliverable deleted.'), 'warning')
    return redirect(url_for('deliverables.list_deliverables'))
