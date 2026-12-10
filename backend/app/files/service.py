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

def list_files(db: Session, folder_id: int | None = None) -> list[FileOut]:
    if folder_id is not None:
        stmt_folder = select(Folder).where(Folder.id == folder_id)
        folder = db.execute(stmt_folder).scalar()
        if not folder:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pasta nao encontrada")
    stmt = select(File).where(File.folder_id == folder_id)
    files = db.execute(stmt).scalars().all()
    return files

def create_folder(db: Session, folder_name: str, parent_id: int | None = None) -> Folder:

    if "\\" in folder_name or "/" in folder_name or not folder_name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nome invalido de pasta") 
    

    if parent_id is not None:
        result = db.execute(select(Folder).where(Folder.id == parent_id)).scalar()
        if not result:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pasta pai não encontrada")

    stmt = select(Folder).where(and_(
        Folder.name == folder_name,
        Folder.parent_id == parent_id
    ))
    result = db.execute(stmt).scalar_one_or_none()
    if result == None:
        print('Nao tem pasta com esse nome e com esse pai')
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



