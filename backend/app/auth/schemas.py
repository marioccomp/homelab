from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

class CreateUser(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=30, pattern=r"^[a-z0-9_.-]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username", mode="before")
    @classmethod
    def normalizar_username(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("email")
    @classmethod
    def normalizar_email(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def senha_diferente_dos_identificadores(self):
        if self.password.lower() in (self.username, self.email):
            raise ValueError("a senha não pode ser igual ao username ou ao e-mail")
        return self 

class UserOut(BaseModel):
    id: int
    username: str
    email: str
    created_at: datetime

    class Config:
        from_attributes = True

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"

class FileMetadata(BaseModel):
    id: int
    name: str
    folder_path: str
    mime_type: str
    size_bytes: int
    created_at: datetime