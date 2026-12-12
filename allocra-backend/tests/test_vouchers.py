from datetime import datetime, timedelta

import pytest

from app.api.routes_vouchers import IssueVoucherIn, RedeemVoucherIn, RevokeVoucherIn
from app.api.routes_vouchers import get_voucher, issue_voucher, redeem_voucher, revoke_voucher
from app.core.errors import OtpRequired, VoucherInvalid, VoucherNotApplicable
from app.core.security import Principal, PrincipalType
from app.models.models import User, Voucher


def _super_admin():
    return Principal(
        principal_type=PrincipalType.HUMAN,
        user_id="admin-1",
        platform_role="SUPER_ADMIN",
    )


def _user(user_id):
    return Principal(
        principal_type=PrincipalType.HUMAN,
        user_id=user_id,
        platform_role="USER",
    )


def test_issue_redeem_and_revoke_voucher(db_session):
    db_session.add(User(id="admin-1", email="admin@example.com", name="Admin"))
    db_session.add(User(id="u1", email="u1@example.com", name="User"))
    db_session.commit()

    issue = issue_voucher(IssueVoucherIn(
        tier="PRO",
        duration_days=30,
        redeem_by=datetime.utcnow() + timedelta(days=30),
        reason="Launch cohort",
        otp_verified=True,
    ), principal=_super_admin(), db=db_session)
    voucher_id = issue["id"]
    raw_code = issue["code"]

    voucher = db_session.get(Voucher, voucher_id)
    assert voucher.code_hash != raw_code
    assert voucher.code_prefix == raw_code[:4]

    redeemed = redeem_voucher(
        RedeemVoucherIn(code=raw_code),
        principal=_user("u1"),
        db=db_session,
    )
    assert redeemed["source"] == "VOUCHER"
    assert redeemed["tier"] == "PRO"

    revoked = revoke_voucher(
        voucher_id,
        RevokeVoucherIn(reason="Abuse review", terminate_active=True, otp_verified=True),
        principal=_super_admin(),
        db=db_session,
    )
    assert revoked["status"] == "REVOKED"


def test_voucher_redemption_rejects_invalid_code(db_session):
    db_session.add(User(id="u1", email="u1@example.com", name="User"))
    db_session.commit()

    with pytest.raises(VoucherInvalid):
        redeem_voucher(
            RedeemVoucherIn(code="not-a-real-code"),
            principal=_user("u1"),
            db=db_session,
        )


def test_issue_and_revoke_require_otp(db_session):
    db_session.add(User(id="admin-1", email="admin@example.com", name="Admin"))
    db_session.commit()

    with pytest.raises(OtpRequired):
        issue_voucher(IssueVoucherIn(
            tier="TEAM",
            duration_days=30,
            redeem_by=datetime.utcnow() + timedelta(days=30),
            reason="Test",
            otp_verified=False,
        ), principal=_super_admin(), db=db_session)
