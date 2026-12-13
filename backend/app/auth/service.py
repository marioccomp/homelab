import jwt
from pwdlib import PasswordHash
from app.auth.models import User
from sqlalchemy import select, and_, or_
from fastapi import UploadFile, HTTPException, status, Depends
from sqlalchemy.orm import Session
from datetime import UTC, datetime, timedelta
from app.config import settings
from app.auth.schemas import UserOut, TokenOut
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jwt.exceptions import InvalidTokenError
from app.database import get_db




password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")
dummy_password = password_hash.hash("dummy")


def verify_password(plain_password, hashed_password):
    return password_hash.verify(plain_password, hashed_password)

def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return encoded_jwt


def register(username: str, password: str, email: str, db: Session) -> UserOut:

    stmt = select(User).where(or_(
        username == User.username,
        email == User.email
    ))

    result = db.execute(stmt).scalar_one_or_none()

    if result is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username ou e-mail já em uso")

    hashed_password = password_hash.hash(password)

    user_record = User (
        username = username,
        password = hashed_password,
        email = email
    )

    db.add(user_record)
    db.commit()

    return user_record
        

def login(username: str | None, email: str | None, password: str, db: Session):

    invalid_credentials = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais invalidas"
    )

    stmt = select(User).where(or_(
        User.username == username,
        User.email == email
    ))

    result = db.execute(stmt).scalar_one_or_none()

    if not result:
        verify_password(password, dummy_password)
        raise invalid_credentials
    if not verify_password(password, result.password):
        raise invalid_credentials
    
    token = create_access_token({
        "sub": str(result.id)
    }, timedelta(minutes=settings.access_token_expire_minutes))


    return TokenOut(access_token=token)

def get_current_user(db: Session = Depends(get_db), token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais invalidas",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        id = payload.get("sub")
        if id is None:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception
    user = db.get(User, int(id))
    if user is None:
        raise credentials_exception
    return user
