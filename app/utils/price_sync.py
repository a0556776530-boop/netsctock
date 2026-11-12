"""Keep pool charges in step with their allocations.

Rules:
- An allocation keeps the prices it was made with. Changing an item's price in the
  inventory never touches existing allocations or pools.
- A pool's charge for an allocation equals that allocation's own total (so editing its
  quantities, moving it to another pool or deleting it adjusts the pool).
"""
from bson import ObjectId


def _vat():
    from app.models.settings import AppSetting
    return float(AppSetting.get('vat_factor') or 1.18)


def _oid(v):
    v = getattr(v, 'id', v)
    return v if isinstance(v, ObjectId) else (ObjectId(str(v)) if v else None)


def totals(items, usd_rate, maint, vat):
    """(total_usd, total_nis) for raw item dicts or EstimateItem objects - same rounding as the forms."""
    usd = nis = 0.0
    for i in items:
        price = (i.get('unit_price_usd') if isinstance(i, dict) else i.unit_price_usd) or 0
        qty = (i.get('quantity') if isinstance(i, dict) else i.quantity) or 0
        usd += price * qty
        nis += round(price * float(usd_rate or 0) * float(maint or 1.7) * vat * qty, 2)
    return round(usd, 2), round(nis, 2)


def charge_for(currency, total_nis, usd_rate):
    """What a pool is charged for an allocation: the full shekel total, or its dollar equivalent."""
    total_nis = float(total_nis or 0)
    if currency == 'ILS':
        return round(total_nis, 2)
    rate = float(usd_rate or 0)
    return round(total_nis / rate, 2) if rate else 0.0


def sync_pools(est_id, total_nis, usd_rate):
    """Set every pool charge of this allocation to its current total. Returns [(pool, old, new)]."""
    from app.models.pool import Pool
    est_id = _oid(est_id)
    col = Pool._get_collection()
    changed = []
    for p in col.find({'transactions.estimate': est_id}, {'name': 1, 'currency': 1, 'transactions': 1}):
        for tx in p.get('transactions') or []:
            if tx.get('estimate') != est_id:
                continue
            old = round(float(tx.get('amount_drawn') or 0), 2)
            new = charge_for(tx.get('currency') or p.get('currency') or 'ILS', total_nis, usd_rate)
            if abs(new - old) < 0.005:
                continue
            col.update_one({'_id': p['_id']},
                           {'$set': {'transactions.$[t].amount_drawn': new},
                            '$inc': {'consumed_amount': round(new - old, 2)}},
                           array_filters=[{'t.estimate': est_id}])
            changed.append((p.get('name'), old, new))
    return changed


def unlink_pools(est_id, keep_pool_id=None):
    """Remove this allocation's charge from every pool (except keep_pool_id) and refund it."""
    from app.models.pool import Pool
    est_id = _oid(est_id)
    keep = _oid(keep_pool_id) if keep_pool_id else None
    col = Pool._get_collection()
    refunded = []
    for p in col.find({'transactions.estimate': est_id}, {'name': 1, 'transactions': 1}):
        if keep and p['_id'] == keep:
            continue
        amount = round(sum(float(tx.get('amount_drawn') or 0) for tx in p.get('transactions') or []
                           if tx.get('estimate') == est_id), 2)
        col.update_one({'_id': p['_id']},
                       {'$inc': {'consumed_amount': -amount},
                        '$pull': {'transactions': {'estimate': est_id}}})
        refunded.append((p.get('name'), amount))
    return refunded


def link_pool(estimate, pool, user=None):
    """Charge `pool` for `estimate` (once). Returns the amount, or None if it was already linked."""
    from app.models.pool import Pool, PoolTransaction
    amount = charge_for(pool.currency, estimate.total_nis, estimate.usd_rate)
    tx = PoolTransaction(estimate=estimate, amount_drawn=amount, currency=pool.currency,
                         exchange_rate=float(estimate.usd_rate or 0), created_by=user)
    matched = Pool.objects(id=pool.id, transactions__estimate__ne=estimate).update_one(
        inc__consumed_amount=amount, push__transactions=tx)
    return amount if matched else None
