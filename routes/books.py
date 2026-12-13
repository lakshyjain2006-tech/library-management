from datetime import datetime
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload
from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from models import BookRequest, db
from models.book import Book
from models.issue import Issue
from functools import wraps

books_bp = Blueprint('books', __name__)


def admin_required(f):
    """Decorator: restricts route to admin users only."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            flash('Admin access required.', 'danger')
            return redirect(url_for('books.dashboard'))
        return f(*args, **kwargs)
    return decorated


@books_bp.route('/')
@books_bp.route('/dashboard')
@login_required
def dashboard():
    total_books    = Book.query.count()
    history = Issue.query
    if not current_user.is_admin():
        history = history.filter_by(user_id=current_user.id)
    active = history.filter(Issue.status.in_(['issued', 'pending_return']))
    total_issued = active.count()
    overdue_count = active.filter(Issue.due_date < datetime.utcnow()).count()
    pending_count = history.filter_by(status='pending_return').count()
    pending_requests = BookRequest.query.filter_by(status='pending')
    if not current_user.is_admin():
        pending_requests = pending_requests.filter_by(user_id=current_user.id)

    recent_issues = (
        history.options(joinedload(Issue.book), joinedload(Issue.user))
        .order_by(Issue.issue_date.desc())
        .limit(5)
        .all()
    )
    return render_template(
        'dashboard.html',
        total_books=total_books,
        total_issued=total_issued,
        overdue_count=overdue_count,
        pending_count=pending_count,
        request_count=pending_requests.count(),
        recent_issues=recent_issues,
    )


@books_bp.route('/list')
@login_required
def list_books():
    query = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()

    books_query = Book.query
    if query:
        books_query = books_query.filter(
            db.or_(*(field.icontains(query, autoescape=True)
                     for field in (Book.title, Book.author, Book.isbn)))
        )
    if category:
        books_query = books_query.filter(Book.category == category)

    books = books_query.order_by(Book.title).all()
    categories = db.session.query(Book.category).distinct().order_by(Book.category).all()
    borrowed, requested = set(), set()
    if not current_user.is_admin():
        borrowed = {row.book_id for row in Issue.query.with_entities(Issue.book_id).filter(
            Issue.user_id == current_user.id, Issue.status.in_(['issued', 'pending_return']))}
        requested = {row.book_id for row in BookRequest.query.with_entities(BookRequest.book_id)
                     .filter_by(user_id=current_user.id, status='pending')}
    return render_template('books.html', books=books, query=query, categories=categories,
                           selected_category=category, borrowed=borrowed, requested=requested)


@books_bp.route('/edit/<int:book_id>', methods=['GET', 'POST'], endpoint='edit_book')
@books_bp.route('/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_book(book_id=None):
    book = db.get_or_404(Book, book_id) if book_id is not None else None

    def form():
        return render_template('books.html', show_form=True, book=book)

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        author = request.form.get('author', '').strip()
        isbn = request.form.get('isbn', '').strip()
        category = request.form.get('category', '').strip()
        copies = request.form.get('copies', type=int)
        if not copies or not 1 <= copies <= 2147483647:
            flash('Enter a positive whole number of copies.', 'danger')
            return form()

        if len(title) > 200 or len(author) > 150 or len(isbn) > 20 or len(category) > 80:
            flash('A book field exceeds its maximum length.', 'danger')
            return form()

        if not title or not author or not isbn:
            flash('Title, author, and ISBN are required.', 'danger')
            return form()

        fields = dict(title=title, author=author, isbn=isbn, category=category,
                      total_copies=copies)
        try:
            if book is None:
                db.session.add(Book(**fields, available_copies=copies))
            else:
                borrowed = Book.total_copies - Book.available_copies
                updated = Book.query.filter(Book.id == book_id, borrowed <= copies).update(
                    dict(fields, available_copies=copies - borrowed), synchronize_session=False)
                if not updated:
                    db.session.rollback()
                    flash('Total copies cannot be less than copies on loan.', 'danger')
                    return form()
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('A book with that ISBN already exists.', 'danger')
            return form()
        flash(f'"{title}" saved successfully.', 'success')
        return redirect(url_for('books.list_books'))

    return form()


@books_bp.route('/delete/<int:book_id>', methods=['POST'])
@login_required
@admin_required
def delete_book(book_id):
    book = db.get_or_404(Book, book_id)
    title = book.title
    deleted = Book.query.filter(
        Book.id == book_id, Book.available_copies == Book.total_copies,
        ~Book.issues.any(), ~Book.requests.any()
    ).delete(synchronize_session=False)
    db.session.commit()
    if deleted:
        flash(f'"{title}" deleted.', 'success')
    else:
        flash('Books with loan history or requests are kept for your records.', 'warning')
    return redirect(url_for('books.list_books'))
