# third party
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from datetime import timedelta

#standart library
from app.db import models
from app.core import security
from app.services.auth_limit import check_attempt

# local modules
from app.schemas import UserSchema
from app.db.session import get_db


router = APIRouter(tags=["Authentication & Users"]) 

#=============================
#          REGISTER
#=============================
@router.post("/register", status_code=201)
def register_user(user: UserSchema, request: Request, db: Session = Depends(get_db)):
    check_attempt(request, "register", user.username)
    hashed_pwd = security.get_password_hash(user.password)

    new_user = models.UserDB(
        username = user.username,
        hashed_password = hashed_pwd 
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.query(models.UserDB.id).filter_by(username=user.username).first() is None:
            raise
        raise HTTPException(status_code=409, detail="Username already registered") from None
    db.refresh(new_user)

    return {"message": "User created succesfully", "username": new_user.username}

#=============================
#           LOGIN
#=============================

@router.post("/login")
def login(request: Request, form_data : OAuth2PasswordRequestForm = Depends(),
          db: Session = Depends(get_db)
          ):
    check_attempt(request, "login", form_data.username)
    user = db.query(models.UserDB).filter(models.UserDB.username == form_data.username).first()

    if not user or not security.verif_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    
    acces_token_expires = timedelta(minutes=30)
    acces_token = security.create_acces_token(
        data = {"sub": user.username}, 
        expires_delta=acces_token_expires
    )

    return {"access_token": acces_token, "token_type": "bearer"}



