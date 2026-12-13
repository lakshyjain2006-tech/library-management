from flask import current_app, has_request_context, session
from flask_sqlalchemy import SQLAlchemy
from flask_sqlalchemy.session import Session


def is_demo():
    return has_request_context() and session.get('_user_id', '').startswith('demo:')


class LibrarySession(Session):
    def get_bind(self, *args, **kwargs):
        if is_demo():
            return current_app.extensions['demo_engine']
        return super().get_bind(*args, **kwargs)


db = SQLAlchemy(session_options={'class_': LibrarySession})

from .user import User
from .book import Book
from .issue import Issue
from .book_request import BookRequest
