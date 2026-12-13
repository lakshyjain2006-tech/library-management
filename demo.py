from datetime import datetime
from secrets import token_hex

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from models import Book, Issue, User, db


def setup_demo(app):
    """Only public sample accounts live in this separate, temporary database."""
    engine = create_engine('sqlite://', poolclass=StaticPool,
                           connect_args={'check_same_thread': False})
    app.extensions['demo_engine'] = engine
    db.metadata.create_all(engine)
    accounts = {}
    public_names = {'member': 'Lakshy_001', 'admin': 'admin'}
    with Session(engine) as sample:
        for role in ('member', 'admin'):
            password = app.config.get(f'PUBLIC_{role.upper()}_PASSWORD')
            name = public_names[role] if password else 'demo_' + role
            password = password or 'LibraryDemo-' + role
            accounts[role] = dict(username=name, password=password)
            user = User(username=name, email=name + '@example.org', role=role)
            user.set_password(password)
            sample.add(user)
            if role == 'member':
                member = user

        # Reproduce the catalogue's availability without copying borrower identities.
        reader = User(username='Sample Reader', email='reader@example.org', role='member')
        reader.set_password(token_hex(32))
        sample.add(reader)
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
            sample.add(book)
            if borrower is not None:
                loan = Issue(user=borrower, book=book)
                if isbn == '503-C':
                    loan.status = 'pending_return'
                    loan.return_date = datetime.utcnow()
                sample.add(loan)
        sample.commit()
    app.extensions['demo_accounts'] = accounts
    app.jinja_env.globals['demo_accounts'] = accounts
