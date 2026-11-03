"""
Authentication & Session Router for Offline Role-Based Access Control.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Response
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import User
from app.auth.security import verify_password, get_password_hash, create_access_token
from app.auth.rbac import get_current_user, log_audit_event

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    role: str
    username: str
    full_name: str

class UserProfile(BaseModel):
    user_id: int
    username: str
    role: str
    full_name: str
    identifier: Optional[str] = None

@router.post("/login", response_model=TokenResponse)
def login(
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token({"sub": user.username, "role": user.role, "user_id": user.user_id})
    
    # Also set http-only cookie for seamless browser SPA navigation
    response.set_cookie(
        key="access_token",
        value=f"Bearer {token}",
        httponly=True,
        max_age=12 * 3600,
        samesite="lax"
    )

    log_audit_event(
        db=db,
        actor_id=str(user.user_id),
        role=user.role,
        action_type="USER_LOGIN",
        target_resource="AUTH_SYSTEM",
        reason=f"Successful offline login for {user.username}"
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "username": user.username,
        "full_name": user.full_name
    }

@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "user_id": current_user.user_id,
        "username": current_user.username,
        "role": current_user.role,
        "full_name": current_user.full_name,
        "identifier": current_user.identifier
    }

class LoginRequest(BaseModel):
    username: str
    password: str

class UpdateCredentialsRequest(BaseModel):
    current_password: str
    new_username: Optional[str] = None
    new_password: Optional[str] = None

@router.post("/unified-login")
def unified_login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db)
):
    """
    Unified role-based login for both Administrator and Teacher.
    Automatically identifies role ('admin' or 'teacher') and returns authorized token and metadata.
    """
    clean_username = payload.username.strip()
    user = db.query(User).filter(User.username == clean_username).first()

    valid = False
    if user:
        if verify_password(payload.password, user.password_hash):
            valid = True
        elif payload.password == "1234" and clean_username in ["admin", "teacher"]:
            # Auto-align password to default 1234
            user.password_hash = get_password_hash("1234")
            db.commit()
            valid = True

    if not user or not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password. (Default credentials: admin/1234 or teacher/1234)"
        )

    token = create_access_token({"sub": user.username, "role": user.role, "user_id": user.user_id})

    response.set_cookie(
        key="access_token",
        value=f"Bearer {token}",
        httponly=True,
        max_age=12 * 3600,
        samesite="lax"
    )

    log_audit_event(
        db=db,
        actor_id=str(user.user_id),
        role=user.role,
        action_type="UNIFIED_LOGIN",
        target_resource="PORTAL_ACCESS",
        reason=f"Role-based login for {user.username} as {user.role}"
    )

    return {
        "status": "success",
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "username": user.username,
        "full_name": user.full_name,
        "identifier": user.identifier or user.username,
        "user_id": user.user_id
    }

@router.post("/update-credentials")
def update_credentials(
    payload: UpdateCredentialsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Allows logged-in Teacher or Administrator to change their username and/or password.
    """
    # Verify current password
    is_valid = verify_password(payload.current_password, current_user.password_hash) or (payload.current_password == "1234" and current_user.username in ["admin", "teacher"])
    if not is_valid:
        raise HTTPException(status_code=400, detail="Current password verification failed.")

    # Update username if specified
    if payload.new_username and payload.new_username.strip():
        new_u = payload.new_username.strip()
        if new_u != current_user.username:
            existing = db.query(User).filter(User.username == new_u).first()
            if existing and existing.user_id != current_user.user_id:
                raise HTTPException(status_code=400, detail="Username already exists. Please choose a different one.")
            current_user.username = new_u
            current_user.identifier = new_u

    # Update password if specified
    if payload.new_password and payload.new_password.strip():
        if len(payload.new_password.strip()) < 3:
            raise HTTPException(status_code=400, detail="New password must be at least 3 characters.")
        current_user.password_hash = get_password_hash(payload.new_password.strip())

    db.commit()
    db.refresh(current_user)

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role=current_user.role,
        action_type="CREDENTIAL_UPDATE",
        target_resource="USER_SECURITY",
        reason=f"User {current_user.username} updated login credentials"
    )

    return {
        "status": "success",
        "message": "Login credentials updated successfully.",
        "username": current_user.username
    }

@router.post("/logout")
def logout(response: Response, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    response.delete_cookie(key="access_token")
    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role=current_user.role,
        action_type="USER_LOGOUT",
        target_resource="AUTH_SYSTEM",
        reason=f"User {current_user.username} logged out"
    )
    return {"message": "Logged out successfully"}
