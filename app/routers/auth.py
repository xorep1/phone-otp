"""Authentication routes: register -> verify-otp, login (phone/username)."""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.database import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginPhoneRequest,
    LoginUsernameRequest,
    MessageResponse,
    RegisterRequest,
    ResendOTPRequest,
    TokenResponse,
    UserResponse,
    VerifyOTPRequest,
)
from app.services import otp as otp_service
from app.services.send_sms import send2_provider

router = APIRouter(prefix="/auth", tags=["auth"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login/username")


# ---------- helpers ----------
def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found/inactive")
    return user


# ---------- registration ----------
@router.post("/register", response_model=MessageResponse)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.scalar(
        select(User).where(
            or_(User.username == data.username, User.phone == data.phone)
        )
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username or phone already registered")

    remaining = otp_service.is_on_cooldown(data.phone)
    if remaining:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Please wait {remaining}s before requesting another OTP")

    code = otp_service.store_pending_registration(
        data.username, data.phone, hash_password(data.password)
    )
    
    if settings.sms:
        send2_provider(code,data.phone)
    
    # TODO: send `code` via SMS provider. For demo we return it as debug_otp.
    print(f"[OTP] phone={data.phone} code={code}")
    
    return MessageResponse(
        message="OTP sent. Verify it to complete registration.",
        debug_otp=code if settings.debug else None,
    )


@router.post("/verify-otp", response_model=TokenResponse)
def verify_otp(data: VerifyOTPRequest, db: Session = Depends(get_db)):
    pending = otp_service.get_pending_registration(data.phone)
    if not pending:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "No pending registration. Please register again.")

    ok, msg = otp_service.verify_code(data.phone, data.code)
    if not ok:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, msg)

    # double-check uniqueness before persisting
    if db.scalar(select(User).where(
        or_(User.username == pending["username"], User.phone == pending["phone"]))
    ):
        otp_service.clear_pending(data.phone)
        raise HTTPException(status.HTTP_409_CONFLICT, "User already exists")

    user = User(
        username=pending["username"],
        phone=pending["phone"],
        hashed_password=pending["hashed_password"],
        is_phone_verified=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    otp_service.clear_pending(data.phone)

    token = create_access_token(user.id, extra={"username": user.username})
    return TokenResponse(access_token=token)


@router.post("/resend-otp", response_model=MessageResponse)
def resend_otp(data: ResendOTPRequest):
    if not otp_service.get_pending_registration(data.phone):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No pending registration")
    remaining = otp_service.is_on_cooldown(data.phone)
    if remaining:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Please wait {remaining}s before resending")
    code = otp_service.regenerate_code(data.phone)
    
    if settings.sms:
        send2_provider(code,data.phone)
        
    print(f"[OTP-RESEND] phone={data.phone} code={code}")
    return MessageResponse(message="OTP resent.",
                           debug_otp=code if settings.debug else None)


# ---------- login ----------
@router.post("/login/phone", response_model=TokenResponse)
def login_phone(data: LoginPhoneRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.phone == data.phone))
    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid phone or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account disabled")
    token = create_access_token(user.id, extra={"username": user.username})
    return TokenResponse(access_token=token)


@router.post("/login/username", response_model=TokenResponse)
def login_username(data: LoginUsernameRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == data.username))
    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account disabled")
    token = create_access_token(user.id, extra={"username": user.username})
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    return current_user
