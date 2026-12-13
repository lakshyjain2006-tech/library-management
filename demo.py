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
        sample.add_all([
            Book(title='The Great Gatsby', author='F. Scott Fitzgerald',
                 isbn='9780743273565', category='Fiction', total_copies=2, available_copies=1),
            Book(title='Clean Code', author='Robert C. Martin',
                 isbn='9780132350884', category='Technology'),
        ])
        sample.flush()
        sample.add(Issue(user_id=1, book_id=1))
        sample.commit()
    app.extensions['demo_accounts'] = accounts
    app.jinja_env.globals['demo_accounts'] = accounts
