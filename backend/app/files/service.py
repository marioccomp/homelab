import uuid
import shutil
from pathlib import Path
from sqlalchemy.orm import Session
from fastapi import UploadFile, HTTPException, status
from sqlalchemy import select, and_
from fastapi.responses import FileResponse


from app.config import settings
from app.files.models import File, Folder
from app.files.schemas import FileOut

STORAGE_DIR = Path(settings.storage_dir)
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

def _get_folder_or_404(folder_id: int, db: Session):
    result = db.get(Folder, folder_id)
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pasta nao encontrada")
    return result

def save_upload(db: Session, folder_id: int | None, upload: UploadFile) -> File:

    storage_filename = uuid.uuid4().hex

    if folder_id is not None:
        _get_folder_or_404(folder_id, db)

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

def list_folders(db: Session, parent_id: int | None = None) -> list[Folder]:
    if parent_id is not None:
        _get_folder_or_404(parent_id, db)
    stmt = select(Folder).where(parent_id == Folder.parent_id)
    folders = db.execute(stmt).scalars().all()
    return folders

def list_files(db: Session, folder_id: int | None = None) -> list[FileOut]:
    if folder_id is not None:
        _get_folder_or_404(folder_id, db)
    stmt = select(File).where(File.folder_id == folder_id)
    files = db.execute(stmt).scalars().all()
    return files

def create_folder(db: Session, folder_name: str, parent_id: int | None = None) -> Folder:

    if "\\" in folder_name or "/" in folder_name or not folder_name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nome invalido de pasta") 
    

    if parent_id is not None:
        _get_folder_or_404(parent_id, db)

    stmt = select(Folder).where(and_(
        Folder.name == folder_name,
        Folder.parent_id == parent_id
    ))
    result = db.execute(stmt).scalar_one_or_none()
    if result is None:
        print('Nao tem pasta com esse nome e com esse pai')
        folder_record = Folder(
            name = folder_name,
            parent_id = parent_id
        )
        db.add(folder_record)
        db.commit()
        db.refresh(folder_record)
        return folder_record
    else:
        print('tem pasta com esse nome')
        return None

def delete_folder(db: Session, folder_id: int):
    folder = _get_folder_or_404(folder_id, db)
    

    arvore = (
        select(Folder.id)
        .where(Folder.id == folder_id)         
        .cte("arvore", recursive=True)
    )
    arvore = arvore.union_all(
        select(Folder.id)
        .where(Folder.parent_id == arvore.c.id) 
    )

    stmt = select(File.storage_filename).where(File.folder_id.in_(select(arvore.c.id)))
    storage_filenames = db.execute(stmt).scalars().all()

    db.delete(folder)
    db.commit()
    
    for storage_filename in storage_filenames:
        (STORAGE_DIR / storage_filename).unlink(missing_ok=True)


def delete_file(db: Session, file_id: int):
    file = db.get(File, file_id)
    if not file:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Arquivo nao encontrado")
    db.delete(file)
    db.commit()
    (STORAGE_DIR / file.storage_filename).unlink(missing_ok=True)

def download_file(db: Session, file_id: int):
    file = db.get(File, file_id)
    if not file:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Arquivo nao encontrado")

    return FileResponse(
        path = STORAGE_DIR / file.storage_filename,
        filename = file.original_filename,
        media_type = file.content_type,
    )