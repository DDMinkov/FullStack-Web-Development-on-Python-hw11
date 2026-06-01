# mail_services.py
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from pydantic import SecretStr, NameEmail  # <--- Імпортуємо NameEmail замість EmailStr
from config import settings

conf = ConnectionConfig(
    MAIL_USERNAME=settings.MAIL_USERNAME,
    MAIL_PASSWORD=SecretStr(settings.MAIL_PASSWORD),
    MAIL_FROM=settings.MAIL_FROM,
    MAIL_PORT=settings.MAIL_PORT,
    MAIL_SERVER=settings.MAIL_SERVER,
    MAIL_STARTTLS=True,
    MAIL_SSL_TLS=False,
    USE_CREDENTIALS=True,
    VALIDATE_CERTS=True
)

async def send_verification_email(email: str, host: str, token: str):
    link = f"{host}auth/verify/{token}"
    message = MessageSchema(
        subject="Підтвердження реєстрації",
        recipients=[email],  # type: ignore
        body=f"Будь ласка, підтвердіть свій email, перейшовши за посиланням: {link}",
        subtype=MessageType.plain
    )
    fm = FastMail(conf)
    await fm.send_message(message)