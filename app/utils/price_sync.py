"""Keep pool charges in step with their allocations.

Rules:
- An allocation keeps the prices it was made with. Changing an item's price in the
  inventory never touches a line that already has a price.
- A line saved WITHOUT a price (0) takes the item's price as soon as the item gets one
  (fill_missing_prices), and the pool charge follows.
- A person may bring an ACTIVE record to today's inventory prices with the sync button
  (sync_preview / sync_apply) - the only thing that changes a price that was already saved.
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


def fill_missing_prices(asset_id, price_usd):
    """An item got a price after it was added to allocations without one.
    Every ACTIVE allocation / estimate line of this item that was saved at 0 (or empty)
    takes the new price, the record's totals are recomputed with its own locked rate,
    factor and VAT, and the pool charge follows the new total.
    Lines that already had a price, and closed (withdrawn) records, are never touched.
    Returns [(record_label, old_total_nis, new_total_nis, [(pool, old, new)])]."""
    from app.models.estimate import Estimate
    price = float(price_usd or 0)
    oid = _oid(asset_id)
    if price <= 0 or oid is None:
        return []
    col = Estimate._get_collection()
    vat_now = _vat()
    out = []
    query = {'status': 'pending',
             'items': {'$elemMatch': {'asset': oid, '$or': [{'unit_price_usd': None}, {'unit_price_usd': 0},
                                                            {'unit_price_usd': {'$exists': False}}]}}}
    for d in col.find(query, {'items': 1, 'usd_rate': 1, 'maintenance_factor': 1, 'vat_factor': 1,
                              'total_nis': 1, 'task_name': 1, 'allocation_number': 1}):
        items = d.get('items') or []
        for i in items:
            if i.get('asset') == oid and not i.get('unit_price_usd'):
                i['unit_price_usd'] = price
        vat = float(d.get('vat_factor') or vat_now)
        new_usd, new_nis = totals(items, d.get('usd_rate'), d.get('maintenance_factor'), vat)
        # only lines of this item that are still at 0 change - a concurrent edit of the record wins
        col.update_one({'_id': d['_id']},
                       {'$set': {'items.$[l].unit_price_usd': price, 'total_usd': new_usd, 'total_nis': new_nis}},
                       array_filters=[{'l.asset': oid, '$or': [{'l.unit_price_usd': None}, {'l.unit_price_usd': 0}]}])
        pools = sync_pools(d['_id'], new_nis, d.get('usd_rate'))
        label = f"{d.get('task_name') or ''} (#{d.get('allocation_number') or ''})"
        out.append((label, round(float(d.get('total_nis') or 0), 2), new_nis, pools))
    return out


# ── Sync one allocation / estimate to today's inventory prices (by request only) ─────────────
def sync_open(d):
    """Only an active record is synced: not withdrawn and not issued by the warehouse."""
    return (d.get('status') or 'pending') == 'pending' and d.get('warehouse_status') != 'completed'


def _raw(est_id):
    from app.models.estimate import Estimate
    return Estimate._get_collection().find_one({'_id': _oid(est_id)})


def _plan(d, assets, own_vat, today, with_rates):
    """What the record would look like after a sync. Nothing is written."""
    old = {'rate': float(d.get('usd_rate') or 0), 'maint': float(d.get('maintenance_factor') or 1.7), 'vat': own_vat}
    new = dict(today) if with_rates else dict(old)

    def unit(price, f):
        return round(price * f['rate'] * f['maint'] * f['vat'], 2)

    def line(item, f):
        return totals([item], f['rate'], f['maint'], f['vat'])[1]

    lines, new_items = [], []
    for i in d.get('items') or []:
        a = assets.get(_oid(i.get('asset')))
        was = float(i.get('unit_price_usd') or 0)
        stock = float((a or {}).get('price_usd') or 0)
        # an item that has no price in the inventory now (or was deleted) keeps the price it has
        now = stock if stock > 0 else was
        after = dict(i, unit_price_usd=now)
        before_nis, after_nis = line(i, old), line(after, new)
        usd_changed = abs(now - was) > 1e-9
        lines.append({'pn': (a or {}).get('serial_number') or '—', 'model': (a or {}).get('model') or '',
                      'qty': int(i.get('quantity') or 0), 'old_usd': was, 'new_usd': now,
                      'old_unit': unit(was, old), 'new_unit': unit(now, new), 'old_nis': before_nis, 'new_nis': after_nis,
                      'note': 'gone' if a is None else ('no_price' if stock <= 0 else ''),
                      'usd_changed': usd_changed, 'changed': usd_changed or abs(after_nis - before_nis) >= 0.005})
        new_items.append(after)
    rates_changed = any(abs(new[k] - old[k]) > 1e-9 for k in old)
    new_usd, new_nis = totals(new_items, new['rate'], new['maint'], new['vat'])
    old_usd, old_nis = round(float(d.get('total_usd') or 0), 2), round(float(d.get('total_nis') or 0), 2)
    return {'lines': lines, 'items': new_items, 'old': old, 'new': new, 'rates_changed': rates_changed,
            'old_nis': old_nis, 'new_nis': new_nis, 'old_usd': old_usd, 'new_usd': new_usd,
            'diff': round(new_nis - old_nis, 2), 'n_kept': sum(1 for x in lines if x['note']),
            'changed': bool(lines) and (rates_changed or any(x['usd_changed'] for x in lines)
                                        or abs(new_nis - old_nis) >= 0.005 or abs(new_usd - old_usd) >= 0.005)}


def _pool_effect(est_id, total_nis, usd_rate):
    """What sync_pools would do to every pool charged for this record, and the balance after it."""
    from app.models.pool import Pool
    out = []
    for p in Pool._get_collection().find({'transactions.estimate': est_id},
                                         {'name': 1, 'currency': 1, 'transactions': 1, 'total_amount': 1, 'consumed_amount': 1}):
        for tx in p.get('transactions') or []:
            if tx.get('estimate') != est_id:
                continue
            cur = tx.get('currency') or p.get('currency') or 'ILS'
            old = round(float(tx.get('amount_drawn') or 0), 2)
            new = charge_for(cur, total_nis, usd_rate)
            bal = float(p.get('total_amount') or 0) - float(p.get('consumed_amount') or 0)
            out.append({'name': p.get('name'), 'sym': '₪' if cur == 'ILS' else '$', 'old': old, 'new': new,
                        'bal_new': round(bal - (new - old), 2)})
    return out


def sync_preview(est_id, d=None):
    """{'full': plan, 'prices': plan, ...}. 'full' = prices + today's rate, factors and VAT (equal to what the
    inventory shows now); 'prices' = only the dollar prices, at the record's own locked rate.
    Each plan carries a token of everything it was computed from, so what is applied is what was shown."""
    import hashlib
    import json
    from app.models.asset import Asset
    from app.models.estimate import Estimate
    from app.models.settings import AppSetting
    d = d or _raw(est_id)
    if d is None:
        return None
    ids = [_oid(i.get('asset')) for i in d.get('items') or []]
    assets = {a['_id']: a for a in Asset._get_collection().find(
        {'_id': {'$in': ids}}, {'serial_number': 1, 'model': 1, 'price_usd': 1})}
    own_vat = Estimate(vat_factor=d.get('vat_factor'), total_usd=d.get('total_usd'), usd_rate=d.get('usd_rate'),
                       maintenance_factor=d.get('maintenance_factor'), total_nis=d.get('total_nis')).vat
    today = {'rate': round(AppSetting.get('usd_base_rate') * AppSetting.get('bina_factor'), 6),
             'maint': float(AppSetting.get('maintenance_factor') or 1.7), 'vat': _vat()}
    out = {'doc': d, 'open': sync_open(d)}
    for mode in ('full', 'prices'):
        p = _plan(d, assets, own_vat, today, mode == 'full')
        p['pools'] = _pool_effect(d['_id'], p['new_nis'], p['new']['rate'])
        seen = [mode, p['old'], p['new'], p['old_nis'], p['new_nis'],
                [[str(i.get('asset')), x['qty'], x['old_usd'], x['new_usd']] for i, x in zip(p['items'], p['lines'])]]
        p['token'] = hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()[:32]
        out[mode] = p
    return out


def sync_apply(est_id, mode, token, by):
    """Write the plan the user saw. Returns (result, plan); result is
    'done' | 'same' (already up to date) | 'closed' | 'stale' (something changed since the preview) | 'missing'."""
    from datetime import datetime
    from app.models.estimate import Estimate
    from app.models.pool import Pool
    d = _raw(est_id)
    if d is None:
        return 'missing', None
    if not sync_open(d):
        return 'closed', None
    plan = sync_preview(est_id, d)['full' if mode == 'full' else 'prices']
    if not plan['changed']:
        return 'same', plan
    if token != plan['token']:
        return 'stale', plan
    new = plan['new']
    # compare-and-set: an edit, withdrawal or second sync that got in first makes this one a no-op
    same = {k: d.get(k) for k in ('items', 'status', 'warehouse_status', 'usd_rate', 'maintenance_factor',
                                  'vat_factor', 'total_nis')}
    res = Estimate._get_collection().update_one(
        dict(same, _id=d['_id']),
        {'$set': {'items': plan['items'], 'usd_rate': new['rate'], 'maintenance_factor': new['maint'],
                  'vat_factor': new['vat'], 'total_nis': plan['new_nis'], 'total_usd': plan['new_usd'],
                  'price_synced_at': datetime.utcnow(), 'price_synced_by': by, 'price_synced_from': plan['old_nis']}})
    if not res.matched_count:
        return 'stale', plan
    plan['pool_changes'] = sync_pools(d['_id'], plan['new_nis'], new['rate'])
    if plan['rates_changed']:
        Pool._get_collection().update_many({'transactions.estimate': d['_id']},
                                           {'$set': {'transactions.$[t].exchange_rate': new['rate']}},
                                           array_filters=[{'t.estimate': d['_id']}])
    return 'done', plan
