import re
import unittest
from datetime import datetime, timedelta

from factory import create_app
from models import Book, BookRequest, Issue, User, db


class LibraryTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(dict(TESTING=True, SQLALCHEMY_DATABASE_URI='sqlite://',
                                   PUBLIC_MEMBER_PASSWORD=None, PUBLIC_ADMIN_PASSWORD=None))
        self.client = self.app.test_client()
        with self.app.app_context():
            for name in ('admin', 'reader', 'other'):
                user = User(username=name, email=name + '@example.org',
                            role='admin' if name == 'admin' else 'member')
                user.set_password('test-password')
                db.session.add(user)
            db.session.commit()

    def post(self, url, **data):
        page = self.client.get('/auth/login', follow_redirects=True)
        data['csrf_token'] = re.search(rb'name="csrf_token" value="([^"]+)"', page.data)[1].decode()
        return self.client.post(url, data=data, follow_redirects=True)

    def login(self, name):
        self.client = self.app.test_client()
        url = '/auth/admin-login' if name == 'admin' else '/auth/login'
        self.assertIn(b'Dashboard', self.post(url, username=name, password='test-password').data)

    def test_public_login_cards(self):
        self.app.config.update(SESSION_COOKIE_SECURE=True, LOCAL_MEMBER={'username': 'private-user'},
                               LOCAL_ADMIN={'username': 'private-admin', 'password': 'private-value'})
        page = self.client.get('/auth/login', base_url='https://library.example.org').data
        self.assertNotIn(b'data-demo=', page)
        self.assertNotIn(b'private-user', page)
        self.assertNotIn(b'private-admin', page)
        self.assertNotIn(b'private-value', page)

    def test_custom_public_cards(self):
        app = create_app(dict(TESTING=True, SQLALCHEMY_DATABASE_URI='sqlite://',
                              SECRET_KEY='testing', SESSION_COOKIE_SECURE=True,
                              PUBLIC_MEMBER_PASSWORD='example-member',
                              PUBLIC_ADMIN_PASSWORD='example-admin'))
        base = 'https://library.example.org'
        for name, password, path in [('admin', 'example-admin', '/auth/admin-login'),
                                     ('Lakshy_001', 'example-member', '/auth/login')]:
            client = app.test_client()
            page = client.get(path, base_url=base).data
            self.assertIn(f'data-username>{name}<'.encode(), page)
            self.assertIn(f'data-password>{password}<'.encode(), page)
            token = re.search(rb'name="csrf_token" value="([^"]+)"', page)[1].decode()
            result = client.post(path, base_url=base, headers={'Referer': base + path},
                                 data=dict(username=name, password=password, csrf_token=token))
            self.assertEqual(result.status_code, 302)
            dashboard = client.get('/books/dashboard', base_url=base).data
            self.assertIn(b'<h3>7</h3>', dashboard)
            self.assertNotIn(b'Public administrators can see', dashboard)
        with app.app_context():
            self.assertEqual(User.query.count(), 3)

    def test_local_admin_card(self):
        self.app.config['LOCAL_ADMIN'] = dict(username='local-staff', password='example-only')
        page = self.client.get('/auth/admin-login').data
        self.assertIn(b'data-username>local-staff<', page)
        self.assertNotIn(b'data-demo="admin"', page)

    def test_shared_catalogue(self):
        from demo import setup_demo
        self.app = create_app(dict(TESTING=True, SQLALCHEMY_DATABASE_URI='sqlite://',
                                   PUBLIC_MEMBER_PASSWORD='sample-member',
                                   PUBLIC_ADMIN_PASSWORD='sample-admin'))
        self.client = self.app.test_client()
        self.post('/auth/register', username='new-reader', email='new@example.org',
                  password='test-password', confirm_password='test-password')
        self.login('new-reader')
        self.assertIn(b'<h3>7</h3>', self.client.get('/books/dashboard').data)
        self.assertNotIn(b'Data analytics', self.client.get('/issues/my').data)
        with self.app.app_context():
            book_id = Book.query.filter_by(title='DBMS').one().id
        self.post(f'/issues/request/{book_id}')
        reader = self.client
        self.client = self.app.test_client()
        self.post('/auth/admin-login', username='admin', password='sample-admin')
        self.assertIn(b'new-reader', self.client.get('/issues/requests').data)
        self.assertNotIn(b'new@example.org', self.client.get('/issues/issue').data)
        self.post('/issues/requests/1/approve')
        self.assertIn(b'DBMS', reader.get('/issues/my').data)
        with self.app.app_context():
            setup_demo(self.app)
            self.assertEqual(Book.query.count(), 7)
            self.assertEqual(Book.query.filter_by(title='DBMS').one().available_copies, 15)
            self.assertEqual(Issue.query.count(), 6)

    def test_access(self):
        self.assertEqual(self.client.post('/auth/login').status_code, 400)
        self.assertEqual(self.client.get('/auth/logout').status_code, 405)
        self.assertIn(b'at least 8', self.post('/auth/register', username='new',
                      email='new@example.org', password='x', confirm_password='x').data)
        self.login('reader')
        self.assertIn(b'Admin access required', self.post('/books/add').data)
        self.assertIn(b'logged out', self.post('/auth/logout').data)

    def test_circulation(self):
        self.login('admin')
        book = dict(title="Reader's guide", author='A', isbn='123456')
        for value in ('0', '-1', 'abc'):
            self.assertIn(b'positive whole', self.post('/books/add', copies=value, **book).data)
        self.post('/books/add', copies='2', **book)
        self.assertIn(b'guide', self.client.get('/books/list?q=123456').data)
        self.post('/issues/issue', user_id=1, book_id=1)
        self.post('/issues/issue', user_id=2, book_id=1)
        self.post('/issues/issue', user_id=2, book_id=1)
        with self.app.app_context():
            self.assertEqual(Issue.query.one().user_id, 2)
            self.assertEqual(Book.query.one().available_copies, 1)
            Issue.query.one().due_date = datetime.utcnow() - timedelta(days=3)
            db.session.commit()
        self.login('other')
        self.assertIn(b'Unauthorised', self.post('/issues/request-return/1').data)
        self.assertNotIn(b'guide', self.client.get('/books/dashboard').data)
        for action in ('reject', 'confirm'):
            self.login('reader')
            self.post('/issues/request-return/1')
            self.login('admin')
            self.assertIn(b'guide', self.client.get('/issues/pending-returns').data)
            self.post('/issues/' + action + '-return/1')
        self.post('/issues/confirm-return/1')
        self.assertIn(b'loan history', self.post('/books/delete/1').data)
        self.assertIn(b'guide', self.client.get('/issues/all?status=returned').data)
        with self.app.app_context():
            self.assertEqual(Book.query.one().available_copies, 2)
            self.assertEqual(Issue.query.one().fine, 15)

    def test_book_requests(self):
        self.login('admin')
        self.post('/books/add', copies=1, title='Sample', author='A', isbn='100')
        self.login('reader')
        self.assertIn(b'Request Book', self.client.get('/books/list').data)
        self.assertIn(b'Pending', self.post('/issues/request/1').data)
        self.post('/issues/request/1')
        self.post('/issues/requests/1/approve')
        self.login('other')
        self.post('/issues/requests/1/close')
        self.assertNotIn(b'Sample', self.client.get('/issues/requests').data)
        self.post('/issues/request/1')
        with self.app.app_context():
            self.assertEqual(BookRequest.query.filter_by(status='pending').count(), 2)
            self.assertEqual(Book.query.one().available_copies, 1)
        self.login('admin')
        self.assertIn(b'Approve &amp; Issue', self.client.get('/issues/requests').data)
        self.post('/issues/requests/1/approve', user_id=3)
        self.post('/issues/requests/2/approve')
        with self.app.app_context():
            self.assertEqual(Issue.query.one().user_id, 2)
            self.assertEqual(Book.query.one().available_copies, 0)
            self.assertEqual(BookRequest.query.filter_by(status='pending').count(), 1)
        self.post('/issues/requests/2/close')
        self.login('other')
        self.assertIn(b'Declined', self.client.get('/issues/requests').data)
        self.login('reader')
        self.assertIn(b'Approved', self.client.get('/issues/requests').data)

    def test_cancel_and_direct_issue(self):
        self.login('admin')
        self.post('/books/add', copies=2, title='Sample', author='A', isbn='100')
        self.login('reader')
        self.post('/issues/request/1')
        self.assertIn(b'Cancelled', self.post('/issues/requests/1/close').data)
        self.post('/issues/request/1')
        self.login('admin')
        self.post('/issues/requests/1/approve')
        self.post('/issues/issue', user_id=2, book_id=1)
        self.post('/issues/requests/2/approve')
        with self.app.app_context():
            self.assertEqual([r.status for r in BookRequest.query.order_by(BookRequest.id)],
                             ['cancelled', 'approved'])
            self.assertEqual(Book.query.one().available_copies, 1)
            self.assertEqual(Issue.query.count(), 1)

    def test_inventory_edits(self):
        self.login('admin')
        fields = dict(title='Sample', author='A', isbn='100')
        self.post('/books/add', copies=2, **fields)
        self.assertIn(b'Sample', self.client.get('/books/edit/1').data)
        self.post('/issues/issue', user_id=2, book_id=1)
        self.post('/issues/issue', user_id=3, book_id=1)
        self.assertIn(b'less than', self.post('/books/edit/1', copies=1, **fields).data)
        self.post('/books/edit/1', copies=3, **fields)
        with self.app.app_context():
            self.assertEqual(Book.query.one().available_copies, 1)
        self.post('/books/add', copies=1, title='Unused', author='A', isbn='101')
        self.assertNotIn(b'Unused</td>', self.post('/books/delete/2').data)
        with self.app.app_context():
            self.assertEqual(Book.query.one().isbn, '100')
