import uuid
import shutil
from pathlib import Path
from sqlalchemy.orm import Session
from fastapi import UploadFile, HTTPException, status
from sqlalchemy import select, and_


from app.config import settings
from app.files.models import File, Folder
from app.files.schemas import FileOut

STORAGE_DIR = Path(settings.storage_dir)
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

def _safe_path(relative: str) -> Path:
    base = STORAGE_DIR.resolve()
    path = (base / relative).resolve()
    if not path.is_relative_to(base):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Caminho inválido")
    return path


def save_upload(db: Session, folder_id: int | None, upload: UploadFile) -> File:

    storage_filename = f"{uuid.uuid4().hex}"

    if folder_id is not None:
        stmt = select(Folder).where(Folder.id == folder_id)
        folder_result = db.execute(stmt).scalar_one_or_none()
        if not folder_result:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pasta nao encontrada")

    destination = STORAGE_DIR / storage_filename

    with destination.open("wb") as buffer:
        shutil.copyfileobj(upload.file, buffer) # chunks

    file_record = File(
        original_filename = upload.filename or "nome_padrao",
        storage_filename = storage_filename,
        content_type = upload.content_type or "application/octet-stream",
        size_bytes = destination.stat().st_size,
        folder_id = folder_id
    )

    db.add(file_record)
    db.commit()
    db.refresh(file_record)
    return file_record

def list_files(db: Session, folder_path: str) -> list[FileOut]:
    # preciso mexer no esquema de pastas pra ter pastas dentro de pastas
    last_folder = Path(folder_path).name
    stmt = select(Folder).where(last_folder == Folder.name)
    result = db.execute(stmt).scalar_one_or_none()
    stmt = select(File).where(File.folder_id == result.id)
    files = db.execute(stmt).scalars().all()
    return files

def create_folder(db: Session, folder_name: str, parent_id: int | None = None) -> Folder:
    stmt = select(Folder).where(and_(
        Folder.name == folder_name,
        Folder.parent_id == parent_id
    ))
    result = db.execute(stmt).scalar_one_or_none()
    if result == None:
        print('Nao tem pasta com esse nome e com esse pai')
        path = _safe_path(folder_name)
        folder_record = Folder(
            name = folder_name,
            parent_id = parent_id
        )

        # path.mkdir(parents=True, exist_ok=True)

        db.add(folder_record)
        db.commit()
        db.refresh(folder_record)
        return folder_record
    else:
        print('tem pasta com esse nome')
        return None



