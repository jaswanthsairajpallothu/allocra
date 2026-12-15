"""
Error model per PRD §12.1 -- one canonical error code per failure mode,
mapped to a fixed HTTP status. FORBIDDEN never reveals *why* (avoids
leaking which layer denied); NOT_FOUND is used instead of FORBIDDEN for
cross-tenant probes so existence itself isn't leaked.
"""
from fastapi import Request
from fastapi.responses import JSONResponse


class AllocraError(Exception):
    code = "INTERNAL_ERROR"
    status_code = 500

    def __init__(self, message: str = ""):
        self.message = message or self.code
        super().__init__(self.message)


class AuthRequired(AllocraError):
    code, status_code = "AUTH_REQUIRED", 401


class SessionRefreshRequired(AllocraError):
    code, status_code = "SESSION_REFRESH_REQUIRED", 401


class AuthConfigurationError(AllocraError):
    code, status_code = "AUTH_CONFIGURATION_ERROR", 500


class Forbidden(AllocraError):
    code, status_code = "FORBIDDEN", 403

    def __init__(self, message: str = "Not permitted."):
        # Deliberately generic -- never states which RBAC layer denied.
        super().__init__(message)


class NotFound(AllocraError):
    code, status_code = "NOT_FOUND", 404


class ValidationError(AllocraError):
    code, status_code = "VALIDATION_ERROR", 422


class Conflict(AllocraError):
    code, status_code = "CONFLICT", 409


class RateLimited(AllocraError):
    code, status_code = "RATE_LIMITED", 429


class AIUnavailable(AllocraError):
    code, status_code = "AI_UNAVAILABLE", 503


class AllocationFailed(AllocraError):
    code, status_code = "ALLOCATION_FAILED", 422


class ToolInputInvalid(AllocraError):
    code, status_code = "TOOL_INPUT_INVALID", 422


class ToolTimeout(AllocraError):
    code, status_code = "TOOL_TIMEOUT", 503


class OtpRequired(AllocraError):
    code, status_code = "OTP_REQUIRED", 428


class VoucherInvalid(AllocraError):
    code, status_code = "VOUCHER_INVALID", 422


class VoucherNotApplicable(AllocraError):
    code, status_code = "VOUCHER_NOT_APPLICABLE", 409


async def allocra_exception_handler(request: Request, exc: AllocraError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.code, "message": exc.message},
    )
