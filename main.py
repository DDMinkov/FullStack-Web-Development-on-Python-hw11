# main.py
# type: ignore

import cloudinary
import cloudinary.uploader
from fastapi import FastAPI, Depends, HTTPException, Query, status, Request, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
import jwt
from typing import List

import crud, models, schemas, database, auth_services, mail_services
from dependencies import get_current_user
from config import settings

app = FastAPI(title="Contacts API Secure")

# Налаштування CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Налаштування Cloudinary
cloudinary.config(
    cloud_name=settings.CLOUDINARY_NAME,
    api_key=settings.CLOUDINARY_API_KEY,
    api_secret=settings.CLOUDINARY_API_SECRET
)

@app.on_event("startup")
async def startup():
    # Створення таблиць
    async with database.engine.begin() as conn:
        await conn.run_sync(models.Base.metadata.create_all)

# --- РОУТИ АУТЕНТИФІКАЦІЇ ---

@app.post("/auth/signup", response_model=schemas.UserResponse, status_code=status.HTTP_201_CREATED)
async def signup(user_data: schemas.UserCreate, request: Request, db: AsyncSession = Depends(database.get_db)):
    exist_user = await crud.get_user_by_email(db, user_data.email)
    if exist_user:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Користувач з таким Email вже існує")
    
    new_user = await crud.create_user(db, user_data)
    token = auth_services.create_email_token({"sub": str(new_user.email)})
    await mail_services.send_verification_email(str(new_user.email), str(request.base_url), token)
    return new_user

@app.post("/auth/login", response_model=schemas.Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(database.get_db)):
    user = await crud.get_user_by_email(db, str(form_data.username)) 
    if not user or not auth_services.verify_password(form_data.password, user.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Невірний email або пароль")
    
    if not bool(user.is_verified):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Будь ласка, верифікуйте ваш Email перед входом")
        
    access_token = auth_services.create_access_token(data={"sub": str(user.email)})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/auth/verify/{token}")
async def verify_email(token: str, db: AsyncSession = Depends(database.get_db)):
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        email = payload.get("sub")
        user = await crud.get_user_by_email(db, email)
        if user is None:
            raise HTTPException(status_code=404, detail="Користувача не знайдено")
        if bool(user.is_verified):
            return {"message": "Email вже верифіковано"}
        
        setattr(user, "is_verified", True)
        await db.commit()
        return {"message": "Email успешно верифицирован!"}
    except jwt.PyJWTError:
        raise HTTPException(status_code=400, detail="Недійсний токен верифікації")

# --- РОУТ /me (БЕЗ ЛІМІТЕРА) ---

@app.get("/me", response_model=schemas.UserResponse)
async def get_me(current_user: models.User = Depends(get_current_user)):
    return current_user

@app.post("/me/avatar", response_model=schemas.UserResponse)
async def update_avatar(file: UploadFile = File(...), current_user: models.User = Depends(get_current_user), db: AsyncSession = Depends(database.get_db)):
    r = cloudinary.uploader.upload(file.file, public_id=f"avatars/{current_user.id}", overwrite=True)
    avatar_url = r.get("secure_url")
    user = await crud.update_user_avatar(db, int(current_user.id), avatar_url)
    return user

# --- ЗАХИЩЕНІ РОУТИ КОНТАКТІВ ---

@app.post("/contacts/", response_model=schemas.ContactResponse, status_code=status.HTTP_201_CREATED)
async def create_contact(contact: schemas.ContactCreate, db: AsyncSession = Depends(database.get_db), current_user: models.User = Depends(get_current_user)):
    return await crud.create_contact(db, contact, int(current_user.id))

@app.get("/contacts/", response_model=List[schemas.ContactResponse])
async def read_contacts(
    name: str = Query(None), 
    last_name: str = Query(None), 
    email: str = Query(None), 
    db: AsyncSession = Depends(database.get_db),
    current_user: models.User = Depends(get_current_user)
):
    return await crud.get_contacts(db, int(current_user.id), name, last_name, email)

@app.get("/contacts/upcoming-birthdays", response_model=List[schemas.ContactResponse])
async def upcoming_birthdays(db: AsyncSession = Depends(database.get_db), current_user: models.User = Depends(get_current_user)):
    return await crud.get_upcoming_birthdays(db, int(current_user.id))

@app.get("/contacts/{contact_id}", response_model=schemas.ContactResponse)
async def read_contact(contact_id: int, db: AsyncSession = Depends(database.get_db), current_user: models.User = Depends(get_current_user)):
    db_contact = await crud.get_contact(db, contact_id, int(current_user.id))
    if db_contact is None:
        raise HTTPException(status_code=404, detail="Contact not found or access denied")
    return db_contact

@app.put("/contacts/{contact_id}", response_model=schemas.ContactResponse)
async def update_contact(contact_id: int, contact: schemas.ContactUpdate, db: AsyncSession = Depends(database.get_db), current_user: models.User = Depends(get_current_user)):
    db_contact = await crud.update_contact(db, contact_id, contact, int(current_user.id))
    if db_contact is None:
        raise HTTPException(status_code=404, detail="Contact not found or access denied")
    return db_contact

@app.delete("/contacts/{contact_id}")
async def delete_contact(contact_id: int, db: AsyncSession = Depends(database.get_db), current_user: models.User = Depends(get_current_user)):
    success = await crud.delete_contact(db, contact_id, int(current_user.id))
    if not success:
        raise HTTPException(status_code=404, detail="Contact not found or access denied")
    return {"message": "Contact deleted successfully"}