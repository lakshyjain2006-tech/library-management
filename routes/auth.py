import re
from sqlalchemy.exc import IntegrityError
from flask import Blueprint, current_app, render_template, redirect, url_for, flash, request
from sqlalchemy.orm import Session
from flask_login import login_user, logout_user, login_required, current_user
from models import db
from models.user import User

auth_bp = Blueprint('auth', __name__)


def authenticate(username, password, role, remember):
    account = current_app.extensions['demo_accounts'][role]
    if username == account['username'] and password == account['password']:
        with Session(current_app.extensions['demo_engine']) as sample:
            user = sample.query(User).filter_by(username=username, role=role).first()
            if not user or not user.check_password(password):
                return False
            user.demo_account = True
            return login_user(user, remember=False)
    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password) or user.role != role:
        return False
    return login_user(user, remember=remember)


# ── Member login ────────────────────────────────────────────────────────────
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('books.dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))

        if authenticate(username, password, 'member', remember):
            flash('Logged in successfully!', 'success')
            return redirect(url_for('books.dashboard'))
        else:
            flash('Invalid username or password.', 'danger')

    return render_template('login.html', active_tab='member')


# ── Admin login ─────────────────────────────────────────────────────────────
@auth_bp.route('/admin-login', methods=['GET', 'POST'])
def admin_login():
    if current_user.is_authenticated:
        return redirect(url_for('books.dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))

        if authenticate(username, password, 'admin', remember):
            flash(f'Welcome, Admin {current_user.username}!', 'success')
            return redirect(url_for('books.dashboard'))
        else:
            flash('Invalid admin credentials.', 'danger')

    return render_template('login.html', active_tab='admin')


# ── Register (members only) ─────────────────────────────────────────────────
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('books.dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm  = request.form.get('confirm_password', '')

        if not username or not email or not password:
            flash('All fields are required.', 'danger')
            return render_template('register.html')

        if len(username) > 80 or len(email) > 120 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            flash('Enter a valid email and a username of up to 80 characters.', 'danger')
            return render_template('register.html')

        if len(password) < 8:
            flash('Use at least 8 characters for your password.', 'danger')
            return render_template('register.html')

        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')

        public_names = {a['username'] for a in current_app.extensions['demo_accounts'].values()}
        if username in public_names or User.query.filter_by(username=username).first():
            flash('Username already taken.', 'danger')
            return render_template('register.html')

        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return render_template('register.html')

        user = User(username=username, email=email, role='member')
        user.set_password(password)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('Username or email already registered.', 'danger')
            return render_template('register.html')

        flash('Account created! Please log in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('register.html')


# ── Logout ──────────────────────────────────────────────────────────────────
@auth_bp.post('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))
