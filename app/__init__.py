import traceback as _tb
from flask import Flask, request
from flask_login import LoginManager
from flask_bcrypt import Bcrypt
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import mongoengine as me

import click
from .config import Config, MONGO_URI

login_manager = LoginManager()
bcrypt        = Bcrypt()
csrf          = CSRFProtect()
limiter       = Limiter(key_func=get_remote_address, default_limits=[])

from .utils.cache import cache

# Expose db as the mongoengine module so models can do `from app import db`
# and call db.Document, db.StringField, etc.
db = me


def _avatar_color(name):
    _pal = ['#0B6E88','#4A5B8C','#2B7A55','#8A5A14','#A9552A','#16536A','#8C2F5E','#55687A']
    if not name:
        return _pal[0]
    return _pal[sum(map(ord, name)) % len(_pal)]   # the same colour in every server process


def create_app(config_class=Config):
    class _Request(Flask.request_class):
        max_form_memory_size = 20 * 1024 * 1024   # item photos are sent inside the form

    from flask.sessions import SecureCookieSessionInterface

    class _Session(SecureCookieSessionInterface):
        # A background ask from an open page (the chat checking for new messages) must not
        # keep the session alive, or the idle sign-out would never happen.
        def should_set_cookie(self, app, session):
            from flask import g
            if g.get('background_request'):
                return False
            return super().should_set_cookie(app, session)

    app = Flask(__name__)
    app.request_class = _Request
    app.session_interface = _Session()
    app.config.from_object(config_class)

    # Connect MongoEngine to Atlas
    me.connect(host=MONGO_URI, alias='default',
               serverSelectionTimeoutMS=15000,
               socketTimeoutMS=20000,
               connectTimeoutMS=10000,
               maxPoolSize=100,
               minPoolSize=5,
               maxIdleTimeMS=45000,
               retryWrites=True)

    login_manager.init_app(app)
    bcrypt.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    # One cache on disk shared by every server worker, so a change made through one worker
    # (a price, a rate) is not hidden by another worker's stale copy.
    import hashlib, os as _os, tempfile
    _cache_dir = _os.path.join(tempfile.gettempdir(), 'netstock-cache-' + hashlib.sha1(
        str(MONGO_URI or 'default').encode()).hexdigest()[:10])
    cache.init_app(app, config={'CACHE_TYPE': 'FileSystemCache', 'CACHE_DIR': _cache_dir,
                                'CACHE_THRESHOLD': 3000, 'CACHE_DEFAULT_TIMEOUT': 60})

    # Jinja2 globals — set once at startup, zero per-request cost
    app.jinja_env.globals['avatar_color'] = _avatar_color

    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'warning'

    from .routes.auth import auth_bp
    from .routes.main import main_bp
    from .routes.assets import assets_bp
    from .routes.tasks import tasks_bp
    from .routes.admin import admin_bp
    from .routes.estimates import estimates_bp
    from .routes.purchases import purchases_bp
    from .routes.pools import pools_bp
    from .routes.deliverables import deliverables_bp
    from .routes.chat import chat_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(assets_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(estimates_bp)
    app.register_blueprint(purchases_bp)
    app.register_blueprint(pools_bp)
    app.register_blueprint(deliverables_bp)
    app.register_blueprint(chat_bp)

    @app.context_processor
    def inject_chat():
        from flask_login import current_user
        from .routes.chat import chat_enabled, can_chat
        try:
            on = can_chat(current_user) and chat_enabled()
        except Exception:
            on = False
        return {'chat_on': on}

    # The system file shipped with this version goes into the database on start-up, in the
    # background so a slow database never holds up the server. Never raises.
    if not app.config.get('TESTING'):
        def _load_system_file():
            try:
                from .models.system_doc import load_bundled
                done = load_bundled(_os.path.join(app.root_path, 'system_docs'))
                if done:
                    app.logger.info('system file loaded from this version: %s', ', '.join(done))
                from .models.system_doc import load_bundled_text
                page = load_bundled_text(_os.path.join(app.root_path, 'system_docs'))
                if page:
                    app.logger.info('in-system system file: %s', page)
            except Exception as exc:
                app.logger.warning('system file not loaded: %s', exc)
        import threading
        threading.Thread(target=_load_system_file, daemon=True).start()

    from datetime import datetime
    from .utils.translations import TRANSLATIONS

    @app.before_request
    def set_locale():
        from flask import g, session
        from flask_login import current_user
        session.permanent = True  # enforce PERMANENT_SESSION_LIFETIME idle timeout
        lang = session.get('lang', 'en')
        if lang not in TRANSLATIONS:
            lang = 'en'
        g.lang = lang
        g.t = TRANSLATIONS[lang]
        g.dir_html = 'rtl' if lang == 'he' else 'ltr'

    # Reception users reach only the reception page (signed purchase orders, read-only)
    _RECEPTION_ENDPOINTS = {
        'static', 'auth.login', 'auth.logout', 'auth.change_password',
        'main.set_lang', 'main.service_worker', 'main.healthz', 'main.readyz', 'main.ping',
        'purchases.reception', 'purchases.reception_detail', 'purchases.reception_file',
    }

    @app.before_request
    def reception_only():
        from flask import request, redirect, url_for, abort
        from flask_login import current_user
        if (current_user.is_authenticated and getattr(current_user, 'role', None) == 'reception'
                and request.endpoint not in _RECEPTION_ENDPOINTS):
            if request.method == 'GET' and not request.path.startswith('/api/'):
                return redirect(url_for('purchases.reception'))
            abort(403)



    from zoneinfo import ZoneInfo
    from datetime import timezone as _tz
    _IL = ZoneInfo('Asia/Jerusalem')

    @app.template_filter('localtime')
    def localtime_filter(dt):
        if dt is None:
            return dt
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_tz.utc)
        return dt.astimezone(_IL)

    @app.context_processor
    def inject_globals():
        from flask import g
        from .utils.exchange import get_usd_to_nis
        return {
            'now': datetime.utcnow(),
            'usd_nis_rate': get_usd_to_nis(),
            'lang': getattr(g, 'lang', 'en'),
            'dir_html': getattr(g, 'dir_html', 'ltr'),
            't': getattr(g, 't', TRANSLATIONS['en']),
            'site_credit': _site_credit(),
        }

    def _site_credit():
        try:
            from .routes.settings_hub import credit, version_info
            c = credit()
            c['version'] = version_info()['version']
            return c
        except Exception:
            return {'name': '', 'title': '', 'version': ''}

    from .seed import register_commands
    register_commands(app)

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault('X-Frame-Options', 'DENY')
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        response.headers.setdefault('Permissions-Policy', 'geolocation=(), microphone=(), camera=(self)')
        if request.is_secure:
            response.headers.setdefault(
                'Strict-Transport-Security', 'max-age=31536000; includeSubDomains'
            )
        response.headers.setdefault('Content-Security-Policy',
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "font-src 'self' data:; "
            "img-src 'self' data: blob:; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )
        return response

    def _error_page(code):
        """A readable page for a person; anything that is not a page load gets a plain answer."""
        from flask import render_template, g
        if 'text/html' not in (request.headers.get('Accept') or '') or request.path.startswith('/api/'):
            return '', code
        if not hasattr(g, 'lang'):
            g.lang, g.dir_html = 'he', 'rtl'
        return render_template('error.html', code=code), code

    @app.errorhandler(404)
    def handle_404(e):
        return _error_page(404)

    @app.errorhandler(403)
    def handle_403(e):
        return _error_page(403)

    @app.errorhandler(429)
    def handle_429(e):
        return _error_page(429)

    @app.errorhandler(500)
    def handle_500(e):
        tb = _tb.format_exc()
        app.logger.error('500 error:\n' + tb)
        from flask import render_template_string
        detail = tb if app.debug else 'An internal server error occurred. Please try again or contact your administrator.'
        return render_template_string(
            '<html><body style="font-family:monospace;padding:20px;direction:ltr">'
            '<h2 style="color:#dc2626">Server Error</h2>'
            '<pre style="background:#fee2e2;padding:12px;border-radius:6px;white-space:pre-wrap;font-size:.85rem">{{ detail }}</pre>'
            '<a href="/">Back to Home</a></body></html>',
            detail=detail
        ), 500

    return app
