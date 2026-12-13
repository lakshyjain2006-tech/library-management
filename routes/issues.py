from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from models import BookRequest, db
from sqlalchemy.exc import IntegrityError
from models.book import Book
from models.issue import Issue
from models.user import User
from datetime import datetime
from routes.books import admin_required
from sqlalchemy.orm import joinedload

issues_bp = Blueprint('issues', __name__)


def loan_history():
    return Issue.query.options(joinedload(Issue.book), joinedload(Issue.user))


@issues_bp.get('/requests')
@login_required
def requests_list():
    query = BookRequest.query.options(joinedload(BookRequest.book), joinedload(BookRequest.user))
    if current_user.is_admin():
        query = query.filter_by(status='pending').order_by(BookRequest.id)
    else:
        query = query.filter_by(user_id=current_user.id).order_by(BookRequest.id.desc())
    return render_template('requests.html', requests=query.all())


@issues_bp.post('/request/<int:book_id>')
@login_required
def request_book(book_id):
    if current_user.role != 'member':
        abort(403)
    # Serialize with checkout without consuming a copy.
    available = Book.query.filter(Book.id == book_id, Book.available_copies > 0).update(
        {Book.available_copies: Book.available_copies}, synchronize_session=False)
    if not available:
        flash('No copies available for this book.', 'warning')
    elif Issue.query.filter(Issue.book_id == book_id, Issue.user_id == current_user.id,
                            Issue.status.in_(['issued', 'pending_return'])).first():
        flash('You already have this book on loan.', 'warning')
    else:
        db.session.add(BookRequest(user_id=current_user.id, book_id=book_id))
        try:
            db.session.commit()
            flash('Book requested. You can track it in My Requests.', 'success')
        except IntegrityError:
            db.session.rollback()
            flash('You already have a pending request for this book.', 'warning')
    return redirect(url_for('issues.requests_list'))


@issues_bp.post('/requests/<int:request_id>/close')
@login_required
def close_request(request_id):
    pending = BookRequest.query.filter_by(id=request_id, status='pending')
    if current_user.is_admin():
        status = 'declined'
    else:
        pending = pending.filter_by(user_id=current_user.id)
        status = 'cancelled'
    if pending.update({'status': status}):
        db.session.commit()
        flash(f'Request {status}.', 'success')
    else:
        flash('No matching pending request.', 'warning')
    return redirect(url_for('issues.requests_list'))


@issues_bp.post('/requests/<int:request_id>/approve', endpoint='approve_request')
@issues_bp.route('/issue', methods=['GET', 'POST'])
@login_required
@admin_required
def issue_book(request_id=None):
    if request.method == 'POST':
        if request_id is not None:
            item = db.get_or_404(BookRequest, request_id)
            book_id, user_id = item.book_id, item.user_id
        else:
            book_id = request.form.get('book_id', type=int)
            user_id = request.form.get('user_id', type=int)

        if (not book_id or not user_id or not 0 < book_id <= 2147483647
                or not 0 < user_id <= 2147483647
                or not User.query.filter_by(id=user_id, role='member').first()):
            flash('Please select both a member and a book.', 'danger')
            return redirect(url_for('issues.issue_book'))

        # Reserve stock first to serialize competing loans for this title.
        reserved = Book.query.filter(Book.id == book_id, Book.available_copies > 0).update(
            {Book.available_copies: Book.available_copies - 1}, synchronize_session=False)
        if not reserved:
            flash('No copies available for this book.', 'danger')
            return redirect(url_for('issues.requests_list' if request_id else 'issues.issue_book'))

        pending = BookRequest.query.filter_by(book_id=book_id, user_id=user_id, status='pending')
        if request_id is not None:
            pending = pending.filter_by(id=request_id)
        approved = pending.update({'status': 'approved'})
        if request_id is not None and not approved:
            db.session.rollback()
            flash('This request is no longer pending.', 'warning')
            return redirect(url_for('issues.requests_list'))

        existing = Issue.query.filter(
            Issue.user_id == user_id,
            Issue.book_id == book_id,
            Issue.status.in_(['issued', 'pending_return'])
        ).first()
        if existing:
            db.session.rollback()
            flash('This book is already issued to that member.', 'warning')
            return redirect(url_for('issues.issue_book'))

        issue = Issue(user_id=user_id, book_id=book_id)
        book = db.session.get(Book, book_id)
        db.session.add(issue)
        db.session.commit()
        flash(f'"{book.title}" issued successfully.', 'success')
        return redirect(url_for('issues.requests_list' if request_id else 'books.dashboard'))

    books = Book.query.filter(Book.available_copies > 0).order_by(Book.title).all()
    members = User.query.filter_by(role='member').order_by(User.username).all()
    return render_template('issue_book.html', books=books, members=members)


# ── Member requests a return (sets status → pending_return) ─────────────────
@issues_bp.route('/request-return/<int:issue_id>', methods=['POST'])
@login_required
def request_return(issue_id):
    issue = db.get_or_404(Issue, issue_id)

    # Members can only act on their own issues
    if issue.user_id != current_user.id:
        flash('Unauthorised action.', 'danger')
        return redirect(url_for('books.dashboard'))

    if not Issue.query.filter_by(id=issue_id, status='issued').update(
            {'status': 'pending_return', 'return_date': datetime.utcnow()}):
        flash('This book is not in an issued state.', 'warning')
        return redirect(url_for('issues.my_issues'))

    db.session.commit()

    flash('Return request submitted. Waiting for admin to verify and confirm.', 'info')
    return redirect(url_for('issues.my_issues'))


# ── Admin confirms the physical return ──────────────────────────────────────
@issues_bp.route('/confirm-return/<int:issue_id>', methods=['POST'])
@login_required
@admin_required
def confirm_return(issue_id):
    issue = db.get_or_404(Issue, issue_id)

    if not Issue.query.filter_by(id=issue_id, status='pending_return').update(
            {'status': 'returned', 'return_date': datetime.utcnow()}):
        flash('This issue is not awaiting return verification.', 'warning')
        return redirect(url_for('issues.pending_returns'))

    db.session.refresh(issue)
    issue.fine = issue.calculate_fine()
    Book.query.filter_by(id=issue.book_id).update(
        {Book.available_copies: Book.available_copies + 1})
    db.session.commit()

    if issue.fine > 0:
        flash(
            f'Return confirmed for "{issue.book.title}" '
            f'(member: {issue.user.username}). '
            f'Overdue fine: ₹{issue.fine:.2f}',
            'warning'
        )
    else:
        flash(
            f'Return confirmed for "{issue.book.title}" '
            f'(member: {issue.user.username}). No fine.',
            'success'
        )
    return redirect(url_for('issues.pending_returns'))


# ── Admin rejects the return request (puts book back to issued) ──────────────
@issues_bp.route('/reject-return/<int:issue_id>', methods=['POST'])
@login_required
@admin_required
def reject_return(issue_id):
    issue = db.get_or_404(Issue, issue_id)

    if not Issue.query.filter_by(id=issue_id, status='pending_return').update(
            {'status': 'issued', 'return_date': None}):
        flash('This issue is not awaiting return verification.', 'warning')
        return redirect(url_for('issues.pending_returns'))

    db.session.commit()

    flash(
        f'Return request for "{issue.book.title}" rejected. '
        f'Book is back to issued for {issue.user.username}.',
        'danger'
    )
    return redirect(url_for('issues.pending_returns'))


# ── Admin: list all pending return requests ──────────────────────────────────
@issues_bp.route('/pending-returns')
@login_required
@admin_required
def pending_returns():
    pending = (
        loan_history()
        .filter_by(status='pending_return')
        .order_by(Issue.return_date.asc())
        .all()
    )
    return render_template('pending_returns.html', pending=pending)


# ── Admin: all issues (with status filter) ───────────────────────────────────
@issues_bp.route('/all')
@login_required
@admin_required
def all_issues():
    status_filter = request.args.get('status', 'all')
    q = loan_history()
    if status_filter == 'issued':
        q = q.filter_by(status='issued')
    elif status_filter == 'pending':
        q = q.filter_by(status='pending_return')
    elif status_filter == 'returned':
        q = q.filter_by(status='returned')
    issues = q.order_by(Issue.issue_date.desc()).all()
    return render_template(
        'issue_book.html',
        issues=issues,
        status_filter=status_filter,
        view='all'
    )


# ── Member: my issues ────────────────────────────────────────────────────────
@issues_bp.route('/my')
@login_required
def my_issues():
    issues = (
        loan_history()
        .filter_by(user_id=current_user.id)
        .order_by(Issue.issue_date.desc())
        .all()
    )
    return render_template('issue_book.html', issues=issues, view='my')
