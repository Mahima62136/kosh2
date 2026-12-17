import pytest
from sqlalchemy import func, select

from app.ingest import InvalidAuditEvent, store
from app.models import AuditEvent
from tests.conftest import event_dict


def count(app) -> int:
    with app.state.session_factory() as session:
        return session.scalar(select(func.count()).select_from(AuditEvent))


def test_stores_a_valid_event_once(app):
    raw = event_dict()
    with app.state.session_factory() as session:
        assert store(session, raw) is True
        assert store(session, raw) is False  # duplicate delivery
    assert count(app) == 1


def test_rejects_extra_fields_so_personal_data_cannot_slip_in(app):
    raw = event_dict()
    raw["payload"]["email"] = "ravi@example.com"
    with app.state.session_factory() as session, pytest.raises(InvalidAuditEvent):
        store(session, raw)
    assert count(app) == 0


def test_rejects_non_audit_event_types(app):
    raw = event_dict(event_type="audit.access")
    raw["event_type"] = "document.uploaded"
    with app.state.session_factory() as session, pytest.raises(InvalidAuditEvent):
        store(session, raw)


def test_stored_rows_cannot_be_changed_or_deleted_through_the_orm(app):
    with app.state.session_factory() as session:
        store(session, event_dict())
    with app.state.session_factory() as session:
        row = session.scalar(select(AuditEvent))
        row.outcome = "denied"
        with pytest.raises(PermissionError):
            session.commit()
    with app.state.session_factory() as session:
        row = session.scalar(select(AuditEvent))
        session.delete(row)
        with pytest.raises(PermissionError):
            session.commit()
    assert count(app) == 1
