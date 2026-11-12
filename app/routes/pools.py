from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, jsonify, g
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, DecimalField, TextAreaField, SelectField, SubmitField
from wtforms.validators import DataRequired, Optional, Length, NumberRange
from mongoengine import Q
from mongoengine.errors import NotUniqueError

from app.models.pool import Pool, PoolTransaction
from app.models.estimate import Estimate
from app.utils.mongo_helpers import get_or_404
from app.utils.audit import audit

pools_bp = Blueprint('pools', __name__, url_prefix='/pools')


class PoolForm(FlaskForm):
    name         = StringField('Pool Name',    validators=[DataRequired(), Length(max=200)])
    emf_number   = StringField('EMF Number',   validators=[DataRequired(), Length(max=50)])
    total_amount = DecimalField('Total Amount', validators=[DataRequired()], places=2)
    currency     = SelectField('Currency',     choices=[('ILS', '₪ ILS'), ('USD', '$ USD')])
    notes        = TextAreaField('Notes',      validators=[Optional()])
    submit       = SubmitField('Save')

    def localize(self, t):
        self.name.label.text         = t.get('pool_label_name',     self.name.label.text)
        self.emf_number.label.text   = t.get('pool_label_emf',      self.emf_number.label.text)
        self.total_amount.label.text = t.get('pool_label_amount',   self.total_amount.label.text)
        self.currency.label.text     = t.get('pool_label_currency', self.currency.label.text)
        self.notes.label.text        = t.get('pool_label_notes',    self.notes.label.text)
        self.submit.label.text       = t.get('pool_btn_save',       self.submit.label.text)


# ── List ──────────────────────────────────────────────────────────────────────

@pools_bp.route('/')
@login_required
def list_pools():
    if not current_user.can_edit:
        abort(403)
    pools = list(Pool.objects.order_by('-created_at'))
    return render_template('pools/list.html', pools=pools)


# ── Create ────────────────────────────────────────────────────────────────────

@pools_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new_pool():
    if not current_user.can_edit:
        abort(403)
    form = PoolForm()
    form.localize(getattr(g, 't', {}))
    if form.validate_on_submit():
        emf = form.emf_number.data.strip()
        if Pool.objects(emf_number=emf).first():
            flash('מספר EMF כבר קיים במערכת.', 'danger')
        else:
            try:
                Pool(
                    name=form.name.data.strip(),
                    emf_number=emf,
                    total_amount=float(form.total_amount.data),
                    currency=form.currency.data,
                    notes=form.notes.data.strip() if form.notes.data else '',
                    created_by=current_user._get_current_object(),
                ).save()
            except NotUniqueError:
                flash('מספר EMF כבר קיים במערכת.', 'danger')
                return render_template('pools/form.html', form=form, pool=None)
            audit('pools', 'create', form.name.data.strip(), f'EMF {emf}; {float(form.total_amount.data):,.2f} {form.currency.data}')
            flash('פול נוצר בהצלחה.', 'success')
            return redirect(url_for('pools.list_pools'))
    return render_template('pools/form.html', form=form, pool=None)


# ── Detail ────────────────────────────────────────────────────────────────────

@pools_bp.route('/<id>')
@login_required
def detail(id):
    if not current_user.can_edit:
        abort(403)
    pool = get_or_404(Pool, id)
    return render_template('pools/detail.html', pool=pool)


# ── Edit ──────────────────────────────────────────────────────────────────────

@pools_bp.route('/<id>/edit', methods=['GET', 'POST'])
@login_required
def edit_pool(id):
    if not current_user.can_edit:
        abort(403)
    pool = get_or_404(Pool, id)
    form = PoolForm(obj=pool)
    form.localize(getattr(g, 't', {}))
    if form.validate_on_submit():
        new_emf = form.emf_number.data.strip()
        conflict = Pool.objects(emf_number=new_emf, id__ne=pool.id).first()
        if conflict:
            flash(f'מספר EMF "{new_emf}" כבר קיים בפול אחר.', 'danger')
            return render_template('pools/form.html', form=form, pool=pool)

        pool.name         = form.name.data.strip()
        pool.emf_number   = new_emf
        pool.total_amount = float(form.total_amount.data)
        if form.currency.data != pool.currency and pool.transactions:
            flash('לא ניתן לשנות מטבע לפול שכבר יש בו חיובים — הסכומים הקיימים רשומים במטבע הנוכחי.', 'danger')
            return render_template('pools/form.html', form=form, pool=pool)
        pool.currency     = form.currency.data
        pool.notes        = form.notes.data.strip() if form.notes.data else ''
        try:
            pool.save()
        except NotUniqueError:
            flash(f'מספר EMF "{new_emf}" כבר קיים בפול אחר.', 'danger')
            return render_template('pools/form.html', form=form, pool=pool)
        audit('pools', 'update', pool.name, f'EMF {pool.emf_number}; total {pool.total_amount:,.2f} {pool.currency}')
        flash('פול עודכן.', 'success')
        return redirect(url_for('pools.detail', id=pool.id))
    return render_template('pools/form.html', form=form, pool=pool)


# ── Delete ────────────────────────────────────────────────────────────────────

@pools_bp.route('/<id>/delete', methods=['POST'])
@login_required
def delete_pool(id):
    if not current_user.is_admin:
        abort(403)
    pool = get_or_404(Pool, id)
    from app.models.estimate import Estimate
    Estimate._get_collection().update_many({'pool': pool.id}, {'$set': {'pool': None}})
    pool.delete()
    audit('pools', 'delete', pool.name, f'EMF {pool.emf_number}; consumed {pool.consumed_amount or 0:,.2f} of {pool.total_amount or 0:,.2f}')
    flash('פול נמחק.', 'success')
    return redirect(url_for('pools.list_pools'))


# ── Estimate search API ───────────────────────────────────────────────────────

@pools_bp.route('/api/search-estimates')
@login_required
def search_estimates():
    if not current_user.can_edit:
        abort(403)
    q = request.args.get('q', '').strip()

    base = Q(status='pending') & Q(record_type__ne='estimate')

    if len(q) >= 2:
        search = Q(task_name__icontains=q) | Q(project_name__icontains=q)
        try:
            search = search | Q(allocation_number=int(q))
        except ValueError:
            pass
        base = base & search

    results = []
    from app.utils.price_sync import charge_for
    pool_cur = request.args.get('currency') or 'ILS'
    for e in Estimate.objects(base).order_by('-allocation_number').limit(100):
        results.append({
            'charge':            charge_for(pool_cur, e.total_nis, e.usd_rate),
            'id':                str(e.id),
            'task_name':         e.task_name,
            'project_name':      e.project_name or '',
            'allocation_number': e.allocation_number,
            'total_nis':         round(e.total_nis or 0, 2),
            'total_usd':         round(e.total_usd or 0, 2),
            'status':            e.status,
        })
    return jsonify(results)


# ── Link estimate → draw from pool ───────────────────────────────────────────

@pools_bp.route('/<id>/link', methods=['POST'])
@login_required
def link_estimate(id):
    if not current_user.can_edit:
        abort(403)

    pool        = get_or_404(Pool, id)
    estimate_id = request.form.get('estimate_id', '').strip()
    notes       = request.form.get('notes', '').strip()

    if not estimate_id:
        flash('לא נבחרה הקצאה.', 'danger')
        return redirect(url_for('pools.detail', id=id))

    estimate = Estimate.objects(id=estimate_id).first()
    if not estimate:
        flash('הקצאה לא נמצאה.', 'danger')
        return redirect(url_for('pools.detail', id=id))

    usd_rate = float(estimate.usd_rate or 0)   # the rate the allocation was priced with

    other = Pool.objects(transactions__estimate=estimate.id, id__ne=pool.id).only('name').first()
    if other:
        flash(f'ההקצאה כבר מחויבת בפול "{other.name}". כדי להעביר אותה, ערוך את ההקצאה ובחר את הפול החדש.', 'warning')
        return redirect(url_for('pools.detail', id=id))

    from app.utils.price_sync import charge_for
    amount = charge_for(pool.currency, estimate.total_nis, estimate.usd_rate)

    if amount <= 0:
        flash('להקצאה אין סכום לחיוב.', 'danger')
        return redirect(url_for('pools.detail', id=id))

    tx = PoolTransaction(
        estimate=estimate,
        amount_drawn=amount,
        currency=pool.currency,
        exchange_rate=usd_rate,
        created_by=current_user._get_current_object(),
        notes=notes,
    )

    # Atomic: duplicate-guard only — deficit is intentionally allowed.
    matched = Pool.objects(
        id=pool.id,
        transactions__estimate__ne=estimate,
    ).update_one(inc__consumed_amount=amount, push__transactions=tx)

    if not matched:
        flash('הקצאה זו כבר מקושרת לפול זה.', 'warning')
        return redirect(url_for('pools.detail', id=id))

    try:
        has_pool = bool(estimate.pool)
    except Exception:          # points at a pool that no longer exists
        has_pool = False
    if not has_pool:
        Estimate.objects(id=estimate.id).update_one(set__pool=pool)
    audit('pools', 'link', pool.name, f'allocation {getattr(estimate, "allocation_number", "")} {estimate.task_name}: charged {amount:,.2f}')
    flash(f'הקצאה קושרה. חויב {pool.fmt(amount)} מהפול.', 'success')
    fresh = Pool.objects(id=pool.id).first()
    if fresh and fresh.balance < 0:
        flash(
            f'⚠️ הפול עבר למינוס! גירעון: {pool.fmt(abs(fresh.balance))}',
            'warning'
        )
    return redirect(url_for('pools.detail', id=id))


# ── Unlink estimate → refund to pool ─────────────────────────────────────────

@pools_bp.route('/<id>/unlink/<int:tx_index>', methods=['POST'])
@login_required
def unlink_estimate(id, tx_index):
    if not current_user.can_edit:
        abort(403)

    pool = get_or_404(Pool, id)
    try:
        tx     = pool.transactions[tx_index]
        amount = round(float(tx.amount_drawn), 2)
        try:
            est_id = tx.estimate.id
        except Exception:
            flash('לא ניתן לגשת להקצאה (ייתכן שנמחקה). נסה שוב.', 'danger')
            return redirect(url_for('pools.detail', id=id))

        # Single atomic operation: decrement consumed_amount AND pull transaction
        from bson import ObjectId
        result = Pool._get_collection().update_one(
            {'_id': pool.id},
            {
                '$inc':  {'consumed_amount': -amount},
                '$pull': {'transactions': {'estimate': ObjectId(str(est_id))}},
            }
        )
        if result.modified_count:
            Estimate.objects(id=est_id, pool=pool.id).update_one(unset__pool=True)
            audit('pools', 'unlink', pool.name, f'refunded {amount:,.2f}')
            flash(f'קישור בוטל. {pool.fmt(amount)} הוחזרו לפול.', 'success')
        else:
            flash('לא הצלחנו לבטל את הקישור. נסה שוב.', 'danger')
    except (IndexError, AttributeError):
        flash('טרנזקציה לא נמצאה.', 'danger')

    return redirect(url_for('pools.detail', id=id))
