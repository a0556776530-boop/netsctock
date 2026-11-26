"""Settings hub: money & rates, activity log, version & backup, about/credit.
Registered on the admin blueprint (see app/routes/admin.py)."""
import io
import json
import os
import zipfile
from datetime import datetime, timedelta

from flask import render_template, redirect, url_for, flash, request, abort, g, Response, current_app
from flask_login import login_required, current_user

from app.models.settings import AppSetting
from app.utils.audit import audit, diff

RATE_FIELDS = [
    # key, min, max
    ('usd_base_rate', 0.5, 20.0),
    ('bina_factor', 0.5, 3.0),
    ('maintenance_factor', 0.5, 10.0),
    ('vat_factor', 1.0, 2.0),
]
CREDIT_DEFAULT_NAME = 'צבי בלוי ואור מוניס'
CREDIT_DEFAULT_TITLE = 'צוות הנדסת רשת ספיר'

AREAS = ['inventory', 'purchases', 'deliverables', 'allocations', 'pools', 'users', 'settings', 'system']
LOG_PAGE = 50


def clear_rate_caches():
    """After a rate change: pages that show shekel prices must use the new rates straight away."""
    try:
        from app.utils.cache import cache
        from app.routes.assets import _global_settings_json
        cache.delete_memoized(_global_settings_json)
    except Exception:
        pass


def credit():
    """Fixed credit line - shown in the footer, on the login screen and in Settings > About.
    Not editable from the UI on purpose."""
    return {'name': CREDIT_DEFAULT_NAME, 'title': CREDIT_DEFAULT_TITLE}


def version_info():
    return {
        'version': os.environ.get('APP_VERSION') or 'dev',
        'build_date': os.environ.get('BUILD_DATE') or '',
    }


def _need_super():
    if not current_user.is_super_admin:
        abort(403)


def _rates():
    return {k: float(AppSetting.get(k)) for k, _, _ in RATE_FIELDS}


def _system_status():
    from mongoengine.connection import get_db
    info = {'db_ok': False, 'db_name': '', 'mongo_version': '', 'collections': [], 'error': ''}
    try:
        db = get_db()
        info['db_name'] = db.name
        info['mongo_version'] = db.client.server_info().get('version', '')
        names = sorted(n for n in db.list_collection_names() if not n.startswith('system.'))
        info['collections'] = [(n, db[n].estimated_document_count()) for n in names]
        info['db_ok'] = True
    except Exception as e:  # shown on the page instead of crashing it
        info['error'] = str(e)[:300]
    return info


def _log_query(args):
    from mongoengine import Q
    from app.models.audit import AuditLog
    q = Q()
    if args.get('area') in AREAS:
        q &= Q(area=args['area'])
    if args.get('user'):
        q &= Q(user_name=args['user'])
    text = (args.get('q') or '').strip()
    if text:
        q &= (Q(target__icontains=text) | Q(details__icontains=text) | Q(user_name__icontains=text))
    for key, op in (('from', 'gte'), ('to', 'lt')):
        val = args.get(key)
        if val:
            try:
                d = datetime.strptime(val, '%Y-%m-%d')
                if key == 'to':
                    d += timedelta(days=1)
                # dates are entered in Israel time; stored in UTC (Israel is UTC+2/+3)
                d -= timedelta(hours=2)
                q &= Q(**{f'at__{op}': d})
            except ValueError:
                pass
    return AuditLog.objects(q).order_by('-at', '-id')


def register(bp):

    @bp.route('/settings', methods=['GET'])
    @login_required
    def settings():
        _need_super()
        tab = request.args.get('tab', 'money')
        if tab not in ('money', 'log', 'system', 'about'):
            tab = 'money'
        ctx = dict(tab=tab, rates=_rates(), rate_fields=RATE_FIELDS, credit=credit(), version=version_info(),
                   alloc_counter=int(AppSetting.get('alloc_counter') or 0))
        from app.models.audit import AuditLog
        if tab == 'money':
            ctx['rate_history'] = list(AuditLog.objects(area='settings', action='rates').order_by('-at', '-id').limit(15))
        elif tab == 'log':
            qs = _log_query(request.args)
            total = qs.count()
            try:
                page = max(1, int(request.args.get('page', 1)))
            except ValueError:
                page = 1
            pages = max(1, (total + LOG_PAGE - 1) // LOG_PAGE)
            page = min(page, pages)
            ctx.update(entries=list(qs.skip((page - 1) * LOG_PAGE).limit(LOG_PAGE)), total=total, page=page, pages=pages,
                       areas=AREAS, users=sorted(u for u in AuditLog.objects.distinct('user_name') if u),
                       f=request.args)
        elif tab == 'system':
            ctx['status'] = _system_status()
            from app.routes.chat import chat_enabled
            ctx['chat_on'] = chat_enabled()
        elif tab == 'about':
            from app.models.system_doc import SystemDoc
            ctx['sysdocs'] = {d.kind: d for d in SystemDoc.objects.exclude('data')}
            ctx['sysdoc_max_mb'] = SystemDoc.MAX_BYTES // (1024 * 1024)
            from app.models.system_doc import SystemText
            ctx['sf_text'] = SystemText.objects(key='main').exclude('html').first()
        return render_template('admin/settings.html', **ctx)

    # ── System file (תיק מערכת): PDF to read, Word to edit ──────────────────
    @bp.route('/settings/system-doc/<kind>', methods=['GET'])
    @login_required
    def system_doc_download(kind):
        _need_super()
        from app.models.system_doc import SystemDoc
        if kind not in SystemDoc.KINDS:
            abort(404)
        doc = SystemDoc.objects(kind=kind).first()
        if not doc:
            abort(404)
        from flask import send_file
        inline = kind == 'pdf' and request.args.get('view') == '1'
        resp = send_file(io.BytesIO(doc.data), mimetype=SystemDoc.KINDS[kind]['mime'],
                         as_attachment=not inline, download_name=doc.filename)
        resp.headers['Cache-Control'] = 'no-store'
        return resp

    @bp.route('/settings/system-doc/<kind>', methods=['POST'])
    @login_required
    def system_doc_upload(kind):
        _need_super()
        from app.models.system_doc import SystemDoc
        t = getattr(g, 't', {})
        back = redirect(url_for('admin.settings', tab='about') + '#sysdoc')
        if kind not in SystemDoc.KINDS:
            abort(404)
        spec = SystemDoc.KINDS[kind]
        f = request.files.get('file')
        name = os.path.basename((f.filename or '').replace('\\', '/')).strip() if f else ''
        if not name:
            flash(t.get('sysdoc_err_nofile', 'Choose a file first.'), 'warning')
            return back
        data = f.read(SystemDoc.MAX_BYTES + 1)
        if not name.lower().endswith(spec['ext']) or not data.startswith(spec['magic']):
            flash(t.get('sysdoc_err_type', 'This is not a {k} file.').format(k=kind.upper()), 'danger')
            return back
        if len(data) > SystemDoc.MAX_BYTES:
            flash(t.get('sysdoc_err_size', 'The file is too big (max {mb}MB).').format(mb=SystemDoc.MAX_BYTES // (1024 * 1024)), 'danger')
            return back
        old = SystemDoc.objects(kind=kind).exclude('data').first()
        SystemDoc(kind=kind, filename=name[:255], size=len(data), data=data,
                  uploaded_at=datetime.utcnow(), uploaded_by=current_user.name).save()
        audit('system', 'sysdoc', name, f'{kind.upper()} {len(data) / 1024:,.0f} KB' + (f' (replaced {old.filename})' if old else ''))
        flash(t.get('sysdoc_saved', '{name} saved.').format(name=name), 'success')
        return back

    @bp.route('/settings/system-doc/<kind>/delete', methods=['POST'])
    @login_required
    def system_doc_delete(kind):
        _need_super()
        from app.models.system_doc import SystemDoc
        t = getattr(g, 't', {})
        doc = SystemDoc.objects(kind=kind).exclude('data').first()
        if doc:
            SystemDoc.objects(kind=kind).delete()
            audit('system', 'sysdoc_delete', doc.filename, kind.upper())
            flash(t.get('sysdoc_deleted', '{name} removed.').format(name=doc.filename), 'warning')
        return redirect(url_for('admin.settings', tab='about') + '#sysdoc')

    # ── The system file as a page inside the system: read, edit, versions ────
    def _sf_meta(cur):
        return {'rev': cur.rev if cur else 0,
                'updated_at': current_app.jinja_env.filters['localtime'](cur.updated_at).strftime('%d/%m/%Y %H:%M')
                              if cur and cur.updated_at else '',
                'updated_by': (cur.updated_by if cur else '') or ''}

    @bp.route('/settings/system-file', methods=['GET'])
    @login_required
    def system_file_page():
        _need_super()
        from app.models.system_doc import SystemText
        cur = SystemText.objects(key='main').first()
        return render_template('admin/system_file.html', doc=cur, mode='view', meta=_sf_meta(cur),
                               html=cur.html if cur else '')

    @bp.route('/settings/system-file/edit', methods=['GET'])
    @login_required
    def system_file_edit():
        _need_super()
        from app.models.system_doc import SystemText
        cur = SystemText.objects(key='main').first()
        return render_template('admin/system_file.html', doc=cur, mode='edit', meta=_sf_meta(cur),
                               html=cur.html if cur else '')

    @bp.route('/settings/system-file/save', methods=['POST'])
    @login_required
    def system_file_save():
        _need_super()
        from flask import jsonify
        from app.models.system_doc import SystemText, save_text
        from app.utils.html_clean import clean_html
        t = getattr(g, 't', {})
        data = request.get_json(silent=True) or {}
        raw = data.get('html')
        if not isinstance(raw, str):
            return jsonify(ok=False, error=t.get('sf_err_empty', 'Nothing to save.')), 400
        if len(raw) > SystemText.MAX_CHARS:
            return jsonify(ok=False, error=t.get('sf_err_size', 'The file is too big to save.')), 413
        html = clean_html(raw)
        if not html.strip():
            return jsonify(ok=False, error=t.get('sf_err_empty', 'Nothing to save.')), 400
        try:
            base = int(data.get('rev') or 0)
        except (TypeError, ValueError):
            base = 0
        cur = SystemText.objects(key='main').only('rev').first()
        rev = save_text(html, current_user.name, base_rev=base if cur else None, note='edit')
        if rev is None:
            return jsonify(ok=False, conflict=True,
                           error=t.get('sf_err_conflict', 'Someone else saved the file in the meantime. Your text is still here: copy it, reload the page and add it again.')), 409
        audit('system', 'sysfile_edit', 'system file', f'rev {rev}, {len(html) / 1024:,.0f} KB')
        cur = SystemText.objects(key='main').first()
        return jsonify(ok=True, **_sf_meta(cur))

    @bp.route('/settings/system-file/versions', methods=['GET'])
    @login_required
    def system_file_versions():
        _need_super()
        from app.models.system_doc import SystemTextVersion
        vs = list(SystemTextVersion.objects.exclude('html').order_by('-saved_at'))
        return render_template('admin/system_file_versions.html', versions=vs)

    @bp.route('/settings/system-file/versions/<vid>', methods=['GET'])
    @login_required
    def system_file_version(vid):
        _need_super()
        from app.models.system_doc import SystemText, SystemTextVersion
        from app.utils.mongo_helpers import get_or_404
        v = get_or_404(SystemTextVersion, vid)
        cur = SystemText.objects(key='main').first()
        return render_template('admin/system_file.html', doc=cur, mode='version', version=v, meta=_sf_meta(cur),
                               html=v.html)

    @bp.route('/settings/system-file/versions/<vid>/restore', methods=['POST'])
    @login_required
    def system_file_restore(vid):
        _need_super()
        from app.models.system_doc import SystemTextVersion, save_text
        from app.utils.mongo_helpers import get_or_404
        t = getattr(g, 't', {})
        v = get_or_404(SystemTextVersion, vid)
        save_text(v.html, current_user.name, note='before restore')
        audit('system', 'sysfile_restore', 'system file',
              f'restored the version of {v.saved_at.strftime("%d/%m/%Y %H:%M") if v.saved_at else "?"}')
        flash(t.get('sf_restored', 'The version was restored. The text it replaced is in the earlier versions.'), 'success')
        return redirect(url_for('admin.system_file_page'))

    @bp.route('/settings/system-file/pending', methods=['POST'])
    @login_required
    def system_file_pending():
        """A newer edition came with an update while the page held edits: switch to it, or keep the edits."""
        _need_super()
        from app.models.system_doc import SystemText, save_text
        t = getattr(g, 't', {})
        cur = SystemText.objects(key='main').first()
        if not cur or not cur.pending_html:
            return redirect(url_for('admin.system_file_page'))
        if request.form.get('action') == 'switch':
            save_text(cur.pending_html, current_user.name, note='before the new edition', source='bundled')
            audit('system', 'sysfile_new_edition', 'system file', 'switched to the edition from the update')
            flash(t.get('sf_switched', 'The new edition is in. Your edited text is kept in the earlier versions.'), 'success')
        else:
            audit('system', 'sysfile_keep_edits', 'system file', 'kept the edited text, new edition dismissed')
            flash(t.get('sf_kept', 'Your edited text stays. The new edition was dismissed.'), 'info')
        SystemText.objects(key='main').update_one(unset__pending_html=True, unset__pending_at=True)
        return redirect(url_for('admin.system_file_page'))

    @bp.route('/settings/chat', methods=['POST'])
    @login_required
    def save_chat():
        _need_super()
        t = getattr(g, 't', {})
        on = request.form.get('chat_enabled') == '1'
        AppSetting.set('chat_enabled', '1' if on else '0')
        from app.models.settings import _cache as _sc
        _sc.pop('s:chat_enabled', None)
        audit('settings', 'chat', t.get('chat_title', 'Chat'), t.get('chat_on' if on else 'chat_off', ''))
        flash(t.get('chat_saved_on' if on else 'chat_saved_off', 'Saved.'), 'success')
        return redirect(url_for('admin.settings', tab='system') + '#chat')

    @bp.route('/settings/rates', methods=['POST'])
    @login_required
    def save_rates():
        _need_super()
        t = getattr(g, 't', {})
        before = _rates()
        new = {}
        for key, lo, hi in RATE_FIELDS:
            raw = (request.form.get(key) or '').replace(',', '').strip()
            try:
                val = float(raw)
            except ValueError:
                flash(t.get('flash_rates_invalid', 'Invalid value: {f}').format(f=t.get('rate_' + key, key)), 'danger')
                return redirect(url_for('admin.settings', tab='money'))
            if not (lo <= val <= hi):
                flash(t.get('flash_rates_range', '{f} must be between {lo} and {hi}.').format(
                    f=t.get('rate_' + key, key), lo=lo, hi=hi), 'danger')
                return redirect(url_for('admin.settings', tab='money'))
            new[key] = round(val, 6)
        changed = {k: v for k, v in new.items() if abs(v - before[k]) > 1e-9}
        for k, v in changed.items():
            AppSetting.set(k, v)
        if changed:
            clear_rate_caches()
            labels = {k: t.get('rate_' + k, k) for k, _, _ in RATE_FIELDS}
            audit('settings', 'rates', t.get('settings_tab_money', 'Money & rates'),
                  diff({k: before[k] for k in changed}, changed, labels))
            flash(t.get('flash_rates_saved', 'Rates saved. New allocations use them from now on.'), 'success')
        else:
            flash(t.get('flash_rates_nochange', 'Nothing changed.'), 'info')
        return redirect(url_for('admin.settings', tab='money'))

    @bp.route('/settings/alloc-counter', methods=['POST'])
    @login_required
    def set_alloc_counter():
        _need_super()
        t = getattr(g, 't', {})
        val = request.form.get('alloc_counter', '').strip()
        if val.isdecimal() and len(val) <= 9 and int(val) > 0:
            old = int(AppSetting.get('alloc_counter') or 0)
            AppSetting.set('alloc_counter', int(val))
            audit('settings', 'counter', t.get('settings_counter_title', 'Allocation number counter'), f'{old} → {int(val)}')
            flash(t.get('flash_counter_saved', 'Counter set to {v}. Next suggestion: {n}.').format(v=val, n=int(val) + 1), 'success')
        else:
            flash(t.get('flash_counter_invalid', 'Invalid value.'), 'danger')
        return redirect(url_for('admin.settings', tab='money'))

    @bp.route('/settings/backup')
    @login_required
    def download_backup():
        _need_super()
        from bson import json_util
        from bson.json_util import JSONOptions, JSONMode
        from mongoengine.connection import get_db
        db = get_db()
        opts = JSONOptions(json_mode=JSONMode.CANONICAL)
        now = datetime.utcnow()
        stamp = now.strftime('%Y-%m-%d_%H%M')
        buf = io.BytesIO()
        manifest = {'created_utc': now.isoformat(timespec='seconds'), 'by': current_user.name,
                    'app_version': version_info()['version'], 'database': db.name, 'collections': {}, 'files': 0}
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for name in sorted(n for n in db.list_collection_names() if not n.startswith('system.')):
                docs = list(db[name].find())
                manifest['collections'][name] = len(docs)
                z.writestr(f'collections/{name}.json', json_util.dumps(docs, json_options=opts))
            up = os.path.join(current_app.root_path, 'uploads')
            if os.path.isdir(up):
                for root, _, files in os.walk(up):
                    for fn in files:
                        full = os.path.join(root, fn)
                        z.write(full, 'uploads/' + os.path.relpath(full, up).replace(os.sep, '/'))
                        manifest['files'] += 1
            z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
            z.writestr('README.txt', (
                'NetStock full backup\n'
                f'Created (UTC): {manifest["created_utc"]}  by {manifest["by"]}  version {manifest["app_version"]}\n\n'
                'collections/<name>.json  - one file per MongoDB collection (Extended JSON, canonical)\n'
                'uploads/                 - attached files (BOM / order files)\n\n'
                'Restore one collection (MongoDB Database Tools):\n'
                '  mongoimport --uri "<MONGO_URI>" --collection <name> --jsonArray --file collections/<name>.json\n'
                'Add --drop to replace the collection instead of adding to it.\n'
                'Or in MongoDB Compass: open the collection > ADD DATA > Import JSON > choose the file.\n'
            ))
        audit('system', 'backup', f'netstock-backup-{stamp}.zip',
              f'{sum(manifest["collections"].values())} records, {len(manifest["collections"])} collections, {manifest["files"]} files')
        return Response(buf.getvalue(), mimetype='application/zip',
                        headers={'Content-Disposition': f'attachment; filename="netstock-backup-{stamp}.zip"'})
