"""Keep allocations and pools in step with inventory prices.

Rules:
- An OPEN allocation / price estimate (not withdrawn, not issued by the warehouse) always
  uses the current inventory price. Changing an item's price updates it right away.
- A CLOSED one (withdrawn or issued) keeps the prices it was closed with.
- A pool's charge for an allocation always equals that allocation's current total;
  the pool's consumed amount moves by the difference.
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


def sync_asset_price(asset):
    """An item's price changed: re-price every OPEN allocation/estimate that lists it,
    and fix the pools they are charged to. Returns the number of allocations updated."""
    from app.models.estimate import Estimate
    new_price = asset.price_usd
    if not new_price or new_price <= 0:
        return 0           # price removed - keep what the allocations already have
    new_price = float(new_price)
    oid = _oid(asset.id)
    vat = _vat()
    col = Estimate._get_collection()
    count = 0
    for d in col.find({'items.asset': oid, 'status': {'$ne': 'withdrawn'},
                       'warehouse_status': {'$ne': 'completed'}},
                      {'items': 1, 'usd_rate': 1, 'maintenance_factor': 1}):
        items = d.get('items') or []
        changed = False
        for it in items:
            if it.get('asset') == oid and abs(float(it.get('unit_price_usd') or 0) - new_price) > 1e-9:
                it['unit_price_usd'] = new_price
                changed = True
        if not changed:
            continue
        t_usd, t_nis = totals(items, d.get('usd_rate'), d.get('maintenance_factor'), vat)
        col.update_one({'_id': d['_id']}, {'$set': {'items': items, 'total_usd': t_usd, 'total_nis': t_nis}})
        sync_pools(d['_id'], t_nis, d.get('usd_rate'))
        count += 1
    return count
