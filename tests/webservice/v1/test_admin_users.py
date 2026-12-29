"""Admin user list/update (spec §5 Admin operations; okf
requirements/webservice-admin-endpoints-jwt-only)."""

from __future__ import annotations

from sqlmodel import Session, select

from ca_biositing.datamodels.models import ApiKey, ApiUser, ApiUserAudit
from ca_biositing.webservice.services.auth_service import generate_api_key, get_password_hash


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _add(engine, username, email=None, google_sub=None):
    with Session(engine) as s:
        u = ApiUser(username=username, hashed_password=get_password_hash("x" * 10),
                    email=email, google_sub=google_sub)
        s.add(u)
        s.commit()
        s.refresh(u)
        return u.id


def test_list_requires_admin(auth_client, user_token):
    assert auth_client.get("/v1/auth/users", headers=_h(user_token)).status_code == 403


def test_list_rejects_api_key(auth_client, auth_engine, admin_user):
    ApiKey.__table__.create(auth_engine, checkfirst=True)
    raw, prefix, hashed = generate_api_key()
    with Session(auth_engine) as s:
        s.add(ApiKey(api_user_id=admin_user.id, name="k", key_prefix=prefix, key_hash=hashed))
        s.commit()
    resp = auth_client.get("/v1/auth/users", headers={"X-API-Key": raw})
    assert resp.status_code == 401


def test_list_returns_no_hashes_and_google_flag(auth_client, admin_token, auth_engine):
    _add(auth_engine, "linked", "l@example.org", google_sub="g-1")
    body = auth_client.get("/v1/auth/users", headers=_h(admin_token)).json()
    assert body["total"] >= 2
    row = next(u for u in body["items"] if u["username"] == "linked")
    assert row["google_sub_set"] is True
    assert "hashed_password" not in row and "google_sub" not in row


def test_list_filters_missing_and_duplicate_emails(auth_client, admin_token, auth_engine):
    _add(auth_engine, "noemail")
    _add(auth_engine, "dup1", "Same@Example.org")
    _add(auth_engine, "dup2", "same@example.org ")
    _add(auth_engine, "unique", "u@example.org")
    missing = auth_client.get("/v1/auth/users?email_missing=true", headers=_h(admin_token)).json()
    assert "noemail" in {u["username"] for u in missing["items"]}
    assert "unique" not in {u["username"] for u in missing["items"]}
    dup = auth_client.get("/v1/auth/users?email_duplicate=true", headers=_h(admin_token)).json()
    assert {u["username"] for u in dup["items"]} == {"dup1", "dup2"}


def test_list_paginates(auth_client, admin_token, auth_engine):
    for i in range(3):
        _add(auth_engine, f"p{i}")
    page = auth_client.get("/v1/auth/users?limit=2&offset=1", headers=_h(admin_token)).json()
    assert (page["limit"], page["offset"], len(page["items"])) == (2, 1, 2)


def test_patch_email_normalizes_clears_google_sub_and_audits(auth_client, admin_token, admin_user, auth_engine):
    uid = _add(auth_engine, "target", "old@example.org", google_sub="g-1")
    resp = auth_client.patch(f"/v1/auth/users/{uid}", json={"email": " New@Example.org "}, headers=_h(admin_token))
    assert resp.status_code == 200, resp.text
    assert resp.json()["email"] == "new@example.org"
    assert resp.json()["google_sub_set"] is False
    with Session(auth_engine) as s:
        rows = s.exec(select(ApiUserAudit).where(ApiUserAudit.target_id == uid)).all()
    fields = {(r.field, r.actor_id) for r in rows}
    assert fields == {("email", admin_user.id), ("google_sub", admin_user.id)}


def test_patch_email_conflict_is_409(auth_client, admin_token, auth_engine):
    _add(auth_engine, "owner", "taken@example.org")
    uid = _add(auth_engine, "other", "o@example.org")
    resp = auth_client.patch(f"/v1/auth/users/{uid}", json={"email": "TAKEN@example.org"}, headers=_h(admin_token))
    assert resp.status_code == 409


def test_patch_disable_and_clear_google_sub(auth_client, admin_token, auth_engine):
    uid = _add(auth_engine, "t2", "t2@example.org", google_sub="g-2")
    resp = auth_client.patch(
        f"/v1/auth/users/{uid}", json={"disabled": True, "clear_google_sub": True}, headers=_h(admin_token)
    )
    assert resp.status_code == 200
    assert resp.json()["disabled"] is True and resp.json()["google_sub_set"] is False


def test_patch_noop_writes_no_audit(auth_client, admin_token, auth_engine):
    uid = _add(auth_engine, "same", "s@example.org")
    resp = auth_client.patch(f"/v1/auth/users/{uid}", json={"email": "s@example.org"}, headers=_h(admin_token))
    assert resp.status_code == 200, resp.text
    with Session(auth_engine) as s:
        assert s.exec(select(ApiUserAudit).where(ApiUserAudit.target_id == uid)).all() == []


def test_patch_cannot_disable_self(auth_client, admin_token, admin_user):
    resp = auth_client.patch(f"/v1/auth/users/{admin_user.id}", json={"disabled": True}, headers=_h(admin_token))
    assert resp.status_code == 400


def test_patch_unknown_user_404_and_unknown_field_422(auth_client, admin_token, admin_user):
    assert auth_client.patch("/v1/auth/users/99999", json={"full_name": "x"}, headers=_h(admin_token)).status_code == 404
    assert auth_client.patch(f"/v1/auth/users/{admin_user.id}", json={"is_admin": True}, headers=_h(admin_token)).status_code == 422


def test_patch_invalid_email_is_422(auth_client, admin_token, auth_engine):
    uid = _add(auth_engine, "bad", "b@example.org")
    resp = auth_client.patch(f"/v1/auth/users/{uid}", json={"email": "nope"}, headers=_h(admin_token))
    assert resp.status_code == 422


def test_patch_email_null_clears_it(auth_client, admin_token, auth_engine):
    uid = _add(auth_engine, "clr", "c@example.org")
    resp = auth_client.patch(f"/v1/auth/users/{uid}", json={"email": None}, headers=_h(admin_token))
    assert resp.status_code == 200 and resp.json()["email"] is None


def test_patch_non_string_email_is_422(auth_client, admin_token, auth_engine):
    uid = _add(auth_engine, "typed", "t@example.org")
    for bad in (123, [], {}, True):
        resp = auth_client.patch(f"/v1/auth/users/{uid}", json={"email": bad}, headers=_h(admin_token))
        assert resp.status_code == 422, (bad, resp.text)


def test_update_audits_value_actually_overwritten(auth_engine, admin_user):
    from ca_biositing.webservice.services import user_admin

    uid = _add(auth_engine, "racer", "original@example.org")
    with Session(auth_engine) as stale:
        user = stale.get(ApiUser, uid)
        actor = stale.get(ApiUser, admin_user.id)
        with Session(auth_engine) as other:
            user_admin.update_user(other, other.get(ApiUser, admin_user.id), other.get(ApiUser, uid),
                                   {"email": "first@example.org"})
        user_admin.update_user(stale, actor, user, {"email": "second@example.org"})
    with Session(auth_engine) as s:
        rows = s.exec(select(ApiUserAudit).where(ApiUserAudit.target_id == uid).order_by(ApiUserAudit.id)).all()
    assert [(r.old_value, r.new_value) for r in rows] == [
        ("original@example.org", "first@example.org"),
        ("first@example.org", "second@example.org"),
    ]


def test_concurrent_updates_cannot_share_an_email():
    """Two admins setting the same email at once: one wins, the other gets a conflict (Postgres only)."""
    import threading

    import pytest
    import sqlalchemy as sa

    from ca_biositing.datamodels.config import settings
    from ca_biositing.webservice.services import user_admin

    engine = sa.create_engine(settings.database_url)
    try:
        with Session(engine) as s:
            users = [ApiUser(username=f"zz_race{i}", hashed_password="x") for i in range(3)]
            s.add_all(users)
            s.commit()
            actor_id, a_id, b_id = (u.id for u in users)
    except sa.exc.OperationalError:
        engine.dispose()
        pytest.skip("local Postgres not available")
    barrier, results = threading.Barrier(2), {}

    def update(target_id):
        with Session(engine) as s:
            real_exec = s.exec

            def exec_then_wait(stmt, *args, **kwargs):
                out = real_exec(stmt, *args, **kwargs)
                if "lower(trim(" in str(stmt):
                    try:
                        barrier.wait(timeout=2)
                    except threading.BrokenBarrierError:
                        pass
                return out

            s.exec = exec_then_wait
            try:
                user_admin.update_user(s, s.get(ApiUser, actor_id), s.get(ApiUser, target_id),
                                       {"email": "zz-shared@example.org"})
                results[target_id] = "ok"
            except user_admin.UserUpdateConflict:
                results[target_id] = "conflict"

    try:
        threads = [threading.Thread(target=update, args=(t,)) for t in (a_id, b_id)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(15)
        assert sorted(results.values()) == ["conflict", "ok"]
        with Session(engine) as s:
            assert len(s.exec(select(ApiUser).where(ApiUser.email == "zz-shared@example.org")).all()) == 1
    finally:
        with Session(engine) as s:
            ids = (actor_id, a_id, b_id)
            for row in s.exec(select(ApiUserAudit).where(ApiUserAudit.target_id.in_(ids))).all():
                s.delete(row)
            for row in s.exec(select(ApiUser).where(ApiUser.id.in_(ids))).all():
                s.delete(row)
            s.commit()
        engine.dispose()
