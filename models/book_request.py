from datetime import datetime

from . import db


class BookRequest(db.Model):
    __tablename__ = 'book_requests'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    status = db.Column(db.String(16), nullable=False, default='pending')
    book = db.relationship('Book', backref='requests')
    user = db.relationship('User')

    __table_args__ = (
        db.Index('one_pending_request', user_id, book_id, unique=True,
                 sqlite_where=status == 'pending', postgresql_where=status == 'pending'),
    )
