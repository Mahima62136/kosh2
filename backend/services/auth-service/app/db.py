from sqlalchemy.orm import DeclarativeBase

from kosh_common.db import as_utc, make_engine, make_session_factory, utcnow

__all__ = ["Base", "as_utc", "make_engine", "make_session_factory", "utcnow"]


class Base(DeclarativeBase):
    pass
