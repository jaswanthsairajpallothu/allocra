from datetime import datetime, timedelta
import hashlib
import secrets

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_principal
from app.core.database import get_db
from app.core.errors import Conflict, Forbidden, NotFound, OtpRequired, ValidationError, VoucherInvalid, VoucherNotApplicable
from app.core.security import Principal, evaluate_capability
from app.models.models import AuditLog, Subscription, Voucher, VoucherRedemption
from app.services.outbox import emit_event

router = APIRouter(tags=["billing"])


class IssueVoucherIn(BaseModel):
    tier: str = Field(pattern="^(PRO|TEAM|ENTERPRISE)$")
    duration_days: int = Field(ge=1, le=730)
    redeem_by: datetime
    max_redemptions: int = Field(default=1, ge=1)
    reason: str = Field(min_length=1, max_length=500)
    entitlement_overrides: dict | None = None
    otp_verified: bool = False


class RedeemVoucherIn(BaseModel):
    code: str = Field(min_length=1)


class RevokeVoucherIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    terminate_active: bool = False
    otp_verified: bool = False


def _require_super_admin(principal: Principal) -> None:
    if principal.platform_role != "SUPER_ADMIN":
        raise Forbidden()


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


@router.post("/admin/vouchers")
def issue_voucher(body: IssueVoucherIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    _require_super_admin(principal)
    if not body.otp_verified:
        raise OtpRequired()
    if body.tier == "ENTERPRISE" and body.entitlement_overrides is None:
        raise ValidationError("Enterprise vouchers require entitlement_overrides.")

    code = secrets.token_urlsafe(18)
    voucher = Voucher(
        code_hash=_hash_code(code),
        code_prefix=code[:4],
        tier=body.tier,
        entitlement_overrides=body.entitlement_overrides,
        duration_days=body.duration_days,
        redeem_by=body.redeem_by,
        max_redemptions=body.max_redemptions,
        status="ISSUED",
        reason=body.reason,
        issued_by=principal.user_id,
    )
    db.add(voucher)
    db.flush()
    db.add(AuditLog(actor_id=principal.user_id, capability="billing.voucher.manage",
                    resource=f"voucher:{voucher.id}", decision="ALLOW",
                    reason="VOUCHER_ISSUED"))
    emit_event(db, "voucher.issued", {
        "voucher_id": voucher.id,
        "tier": voucher.tier,
        "duration_days": voucher.duration_days,
    }, tenant_id=None, actor_id=principal.user_id)
    db.commit()
    return {"id": voucher.id, "code": code, "code_prefix": voucher.code_prefix,
            "tier": voucher.tier, "status": voucher.status}


@router.get("/admin/vouchers")
def list_vouchers(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    _require_super_admin(principal)
    return [{"id": v.id, "code_prefix": v.code_prefix, "tier": v.tier,
             "status": v.status, "redemption_count": v.redemption_count}
            for v in db.query(Voucher).order_by(Voucher.issued_at.desc()).all()]


@router.get("/admin/vouchers/{voucher_id}")
def get_voucher(voucher_id: str, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    _require_super_admin(principal)
    voucher = db.get(Voucher, voucher_id)
    if voucher is None:
        raise NotFound()
    redemptions = db.query(VoucherRedemption).filter_by(voucher_id=voucher_id).all()
    return {"id": voucher.id, "code_prefix": voucher.code_prefix, "tier": voucher.tier,
            "status": voucher.status, "redemption_count": voucher.redemption_count,
            "redemptions": [{"id": r.id, "user_id": r.user_id, "redeemed_at": r.redeemed_at.isoformat()}
                            for r in redemptions]}


@router.post("/billing/vouchers/redeem")
def redeem_voucher(body: RedeemVoucherIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    code_hash = _hash_code(body.code)
    voucher = db.query(Voucher).filter_by(code_hash=code_hash).with_for_update().first()
    now = datetime.utcnow()
    if voucher is None or voucher.status != "ISSUED" or voucher.redeem_by <= now or voucher.redemption_count >= voucher.max_redemptions:
        raise VoucherInvalid("VOUCHER_INVALID")

    active = db.query(Subscription).filter_by(user_id=principal.user_id, status="ACTIVE").first()
    if active and active.source == "PAID":
        raise VoucherNotApplicable("VOUCHER_NOT_APPLICABLE")
    if active and active.source == "VOUCHER":
        tier_rank = {"PRO": 1, "TEAM": 2, "ENTERPRISE": 3}
        if tier_rank.get(active.tier, 0) >= tier_rank.get(voucher.tier, 0):
            raise VoucherNotApplicable("VOUCHER_NOT_APPLICABLE")
        active.status = "REPLACED"

    subscription = Subscription(
        user_id=principal.user_id,
        tier=voucher.tier,
        status="ACTIVE",
        source="VOUCHER",
        voucher_id=voucher.id,
        current_period_end=now + timedelta(days=voucher.duration_days),
    )
    db.add(subscription)
    db.flush()

    try:
        voucher.redemption_count += 1
        if voucher.redemption_count >= voucher.max_redemptions:
            voucher.status = "EXHAUSTED"
        redemption = VoucherRedemption(
            voucher_id=voucher.id,
            user_id=principal.user_id,
            subscription_id=subscription.id,
        )
        db.add(redemption)
        db.flush()
    except IntegrityError:
        db.rollback()
        raise VoucherInvalid("VOUCHER_INVALID")

    db.add(AuditLog(actor_id=principal.user_id, capability="billing.voucher.redeem",
                    resource=f"voucher:{voucher.id}", decision="ALLOW",
                    reason="VOUCHER_REDEEMED"))
    emit_event(db, "voucher.redeemed", {
        "voucher_id": voucher.id,
        "subscription_id": subscription.id,
        "tier": subscription.tier,
    }, tenant_id=None, actor_id=principal.user_id)
    db.commit()
    return {"subscription_id": subscription.id, "tier": subscription.tier,
            "source": "VOUCHER", "current_period_end": subscription.current_period_end.isoformat()}


@router.post("/admin/vouchers/{voucher_id}/revoke")
def revoke_voucher(voucher_id: str, body: RevokeVoucherIn,
                   principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    _require_super_admin(principal)
    if not body.otp_verified:
        raise OtpRequired()
    voucher = db.get(Voucher, voucher_id)
    if voucher is None:
        raise NotFound()

    voucher.status = "REVOKED"
    voucher.revoked_by = principal.user_id
    voucher.revoked_at = datetime.utcnow()
    voucher.revoke_reason = body.reason

    if body.terminate_active:
        db.query(Subscription).filter_by(voucher_id=voucher_id, status="ACTIVE").update(
            {"status": "FREE", "current_period_end": datetime.utcnow()},
            synchronize_session=False,
        )

    db.add(AuditLog(actor_id=principal.user_id, capability="billing.voucher.manage",
                    resource=f"voucher:{voucher.id}", decision="ALLOW",
                    reason="VOUCHER_REVOKED"))
    emit_event(db, "voucher.revoked", {
        "voucher_id": voucher.id,
        "terminate_active": body.terminate_active,
    }, tenant_id=None, actor_id=principal.user_id)
    db.commit()
    return {"id": voucher.id, "status": voucher.status}
