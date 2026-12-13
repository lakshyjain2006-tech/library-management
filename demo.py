from datetime import datetime
from secrets import token_hex

from models import Book, Issue, User, db


def setup_demo(app):
    """Seed the shared library only when public logins are explicitly configured."""
    accounts = {}
    app.jinja_env.globals['demo_accounts'] = accounts
    if not (app.config.get('PUBLIC_MEMBER_PASSWORD') and app.config.get('PUBLIC_ADMIN_PASSWORD')):
        return
    users = {}
    for role, name in [('member', 'Lakshy_001'), ('admin', 'admin')]:
        password = app.config[f'PUBLIC_{role.upper()}_PASSWORD']
        user = User.query.filter_by(username=name).first()
        if user is None:
            user = User(username=name, email=f'{role}@library.invalid', role=role)
            user.set_password(password)
            db.session.add(user)
        elif user.role != role or not user.check_password(password):
            raise RuntimeError(f'Public {role} credentials conflict with an existing account.')
        users[role] = user
        accounts[role] = dict(username=name, password=password)

    if not Book.query.first() and not User.query.filter_by(email='reader@library.invalid').first():
        member = users['member']
        # Reproduce the catalogue's availability without copying borrower identities.
        reader = User(username='Sample Reader', email='reader@library.invalid', role='member')
        reader.set_password(token_hex(32))
        db.session.add(reader)
        catalogue = [
            ('TOC', 'Santosh Sir', '501', 'Computer Science', 18, reader),
            ('DBMS', 'Narendra Sir', '502', 'Database', 16, None),
            ('Data analytics', 'Ronak Sir', '503-A', 'Data Science', 12, member),
            ('Cyber Security', 'Ritika Mam', '503-C', 'Cyber', 14, reader),
            ('IWT', 'Praveen Sir', '503-B', 'Computer Science', 12, reader),
            ('Python', 'Rupali Mam', '506', 'Programming', 20, None),
            ('Linux', 'Rashid Sir', '505', 'OS', 10, reader),
        ]
        for title, author, isbn, category, total, borrower in catalogue:
            book = Book(title=title, author=author, isbn=isbn, category=category,
                        total_copies=total, available_copies=total - int(borrower is not None))
            db.session.add(book)
            if borrower is not None:
                loan = Issue(user=borrower, book=book)
                if isbn == '503-C':
                    loan.status = 'pending_return'
                    loan.return_date = datetime.utcnow()
                db.session.add(loan)
    db.session.commit()
