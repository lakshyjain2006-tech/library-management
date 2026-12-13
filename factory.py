import os
import json
import secrets
from pathlib import Path

import click
from flask import Flask, redirect, url_for
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from config import Config
from models import User, db, is_demo
from demo import setup_demo

login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message_category = 'warning'


@login_manager.user_loader
def load_user(user_id):
    if user_id.startswith('demo:'):
        if not is_demo():
            return None
        user = db.session.get(User, int(user_id.removeprefix('demo:')))
        if user:
            user.demo_account = True
        return user
    return db.session.get(User, int(user_id))


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(config or {})
    if not app.testing and not app.config['SESSION_COOKIE_SECURE']:
        for role in ('member', 'admin'):
            card = Path(app.instance_path) / f'{role}.json'
            if card.is_file():
                app.config[f'LOCAL_{role.upper()}'] = json.loads(card.read_text(encoding='utf-8'))
    if not app.secret_key:
        if app.config['SESSION_COOKIE_SECURE']:
            raise RuntimeError('Set SECRET_KEY in production.')
        if app.testing:
            app.secret_key = secrets.token_hex(32)
        else:
            key = Path(app.instance_path) / 'secret'
            key.parent.mkdir(exist_ok=True)
            try:
                with key.open('x') as stream:
                    stream.write(secrets.token_hex(32))
            except FileExistsError:
                pass
            app.secret_key = key.read_text()

    db.init_app(app)
    login_manager.init_app(app)
    CSRFProtect(app)

    from routes.auth import auth_bp
    from routes.books import books_bp
    from routes.issues import issues_bp

    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(books_bp, url_prefix='/books')
    app.register_blueprint(issues_bp, url_prefix='/issues')

    @app.get('/')
    def home():
        return redirect(url_for('books.dashboard'))

    @app.cli.command('set-admin-password')
    @click.argument('username')
    @click.password_option()
    def set_admin_password(username, password):
        """Rotate an existing administrator's password."""
        admin = User.query.filter_by(username=username, role='admin').first()
        if not admin or len(password) < 8:
            raise click.ClickException('Use an existing admin and at least 8 characters.')
        admin.set_password(password)
        db.session.commit()
        click.echo('Password updated.')

    with app.app_context():
        setup_demo(app)
        app.jinja_env.globals['is_demo'] = is_demo
        db.create_all()
        if not app.testing and os.getenv('ADMIN_PASSWORD') and not User.query.filter_by(role='admin').first():
            admin = User(username=os.getenv('ADMIN_USERNAME', 'admin'),
                         email=os.getenv('ADMIN_EMAIL', 'admin@library.com'), role='admin')
            admin.set_password(os.environ['ADMIN_PASSWORD'])
            db.session.add(admin)
            db.session.commit()

    return app
