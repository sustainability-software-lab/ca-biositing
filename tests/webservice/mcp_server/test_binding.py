from __future__ import annotations

from sqlmodel import Session, select

from ca_biositing.datamodels.models import ApiUser, ApiUserAudit
from ca_biositing.webservice.mcp.auth.binding import BindRefused, bind_google_identity


def _bind(engine, sub, email):
    with Session(engine) as s:
        return bind_google_identity(s, sub, email)


def test_links_single_unlinked_email_match_and_audits(rw_engine, make_user):
    u = make_user(email="a@example.org")
    assert _bind(rw_engine, "g-1", "a@example.org").id == u.id
    with Session(rw_engine) as s:
        assert s.get(ApiUser, u.id).google_sub == "g-1"
        audit = s.exec(select(ApiUserAudit)).one()
        assert (audit.actor_id, audit.target_id, audit.field) == (u.id, u.id, "google_sub")


def test_existing_link_wins_even_if_email_changed(rw_engine, make_user):
    u = make_user(email="old@example.org", google_sub="g-1")
    assert _bind(rw_engine, "g-1", "new@example.org").id == u.id


def test_bind_refuses_email_already_linked_to_other_sub(rw_engine, make_user):
    make_user(email="a@example.org", google_sub="g-victim")
    assert _bind(rw_engine, "g-attacker", "a@example.org") == BindRefused.ALREADY_LINKED


def test_refuses_no_match_ambiguous_and_disabled(rw_engine, make_user):
    assert _bind(rw_engine, "g-1", "nobody@example.org") == BindRefused.NO_ACCOUNT
    make_user(username="d1", email="dup@example.org")
    make_user(username="d2", email="DUP@example.org")
    assert _bind(rw_engine, "g-2", "dup@example.org") == BindRefused.NO_ACCOUNT
    make_user(username="off", email="off@example.org", disabled=True)
    assert _bind(rw_engine, "g-3", "off@example.org") == BindRefused.NO_ACCOUNT
    make_user(username="linkedoff", email="lo@example.org", google_sub="g-4", disabled=True)
    assert _bind(rw_engine, "g-4", "lo@example.org") == BindRefused.NO_ACCOUNT


def test_conditional_update_loses_race(rw_engine, make_user, monkeypatch):
    u = make_user(email="a@example.org")
    import ca_biositing.webservice.mcp.auth.binding as binding

    real = binding._claim

    def racing(session, user_id, email, sub):
        with Session(rw_engine) as other:
            other.get(ApiUser, user_id).google_sub = "g-other"
            other.commit()
        return real(session, user_id, email, sub)

    monkeypatch.setattr(binding, "_claim", racing)
    assert _bind(rw_engine, "g-1", "a@example.org") == BindRefused.ALREADY_LINKED
    with Session(rw_engine) as s:
        assert s.get(ApiUser, u.id).google_sub == "g-other"


def test_email_change_between_match_and_claim_refuses_link(rw_engine, make_user, monkeypatch):
    """An admin changing the email mid-login must not let the old email's Google account link."""
    u = make_user(email="a@example.org")
    import ca_biositing.webservice.mcp.auth.binding as binding

    real = binding._claim

    def racing(session, user_id, email, sub):
        with Session(rw_engine) as other:
            other.get(ApiUser, user_id).email = "moved@example.org"
            other.commit()
        return real(session, user_id, email, sub)

    monkeypatch.setattr(binding, "_claim", racing)
    assert _bind(rw_engine, "g-1", "a@example.org") == BindRefused.ALREADY_LINKED
    with Session(rw_engine) as s:
        assert s.get(ApiUser, u.id).google_sub is None


def test_disable_between_match_and_claim_refuses_link(rw_engine, make_user, monkeypatch):
    """An admin disabling the account mid-login must stop the link and the handoff."""
    u = make_user(email="a@example.org")
    import ca_biositing.webservice.mcp.auth.binding as binding

    real = binding._claim

    def racing(session, user_id, email, sub):
        with Session(rw_engine) as other:
            other.get(ApiUser, user_id).disabled = True
            other.commit()
        return real(session, user_id, email, sub)

    monkeypatch.setattr(binding, "_claim", racing)
    assert _bind(rw_engine, "g-1", "a@example.org") == BindRefused.NO_ACCOUNT
    with Session(rw_engine) as s:
        assert s.get(ApiUser, u.id).google_sub is None
