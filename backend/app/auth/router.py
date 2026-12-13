from fastapi import APIRouter
from fastapi import UploadFile, HTTPException, status, Depends
from fastapi.security import OAuth2PasswordRequestForm
from app.auth import service
from app.database import get_db
from sqlalchemy.orm import Session
from app.auth.schemas import UserOut, CreateUser, TokenOut



router = APIRouter()


@router.post('/register', status_code=status.HTTP_201_CREATED, response_model=UserOut)
def register(body: CreateUser, db: Session = Depends(get_db)):
    return service.register(body.username, body.password, body.email, db)

@router.post('/login', status_code=status.HTTP_200_OK, response_model=TokenOut)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    return service.login(form.username.strip().lower(), form.username.strip().lower(), form.password, db)