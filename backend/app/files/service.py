import uuid
import shutil
from pathlib import Path
from fastapi import UploadFile, HTTPException, status
from sqlalchemy import select, and_, literal, func
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.auth.models import User
from typing import TypeVar

from app.config import settings
from app.files.models import File, Folder
from app.files.schemas import FileOut, FileMetadata, FileContent, SearchResponse, StatsBucket, StatsResponse, TypeStats, FolderStats

Model = TypeVar("Model", File, Folder)

STORAGE_DIR = Path(settings.storage_dir)
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

def _folder_path_cache(db: Session):
    caminhos: dict[int | None, str] = {}

    def get_path(folder_id: int | None) -> str:
        if folder_id not in caminhos:
            caminhos[folder_id] = _folder_path(db, folder_id)
        return caminhos[folder_id]

    return get_path

def _descendant_folder_ids(db: Session, user: User, folder_id: int) -> list[int]:
    arvore = (
        select(Folder.id)
        .where(Folder.id == folder_id, Folder.owner_id == user.id)
        .cte("arvore_descendentes", recursive=True)
    )
    arvore = arvore.union_all(
        select(Folder.id).where(
            Folder.parent_id == arvore.c.id,
            Folder.owner_id == user.id,
        )
    )
    return list(db.scalars(select(arvore.c.id)))

def _trim_incomplete_utf8(chunk: bytes) -> bytes:
    """Se o chunk terminar no meio de um caractere UTF-8, recua até antes dele."""
    if not chunk:
        return chunk

    # Nenhum caractere UTF-8 passa de 4 bytes, então só olhamos os últimos 4.
    max_back = min(4, len(chunk))

    for i in range(1, max_back + 1):
        byte = chunk[-i]

        # 10xxxxxx = byte de continuação; ainda não é o início do caractere
        if (byte & 0b11000000) == 0b10000000:
            continue

        # Achamos o byte inicial da última sequência; vê quantos bytes ela exige
        if byte < 0x80:                          # 0xxxxxxx -> ASCII
            expected = 1
        elif (byte & 0b11100000) == 0b11000000:  # 110xxxxx
            expected = 2
        elif (byte & 0b11110000) == 0b11100000:  # 1110xxxx
            expected = 3
        elif (byte & 0b11111000) == 0b11110000:  # 11110xxx
            expected = 4
        else:
            # byte inválido como inicial: não é caractere cortado, deixa o
            # decode(errors="replace") lidar com ele
            return chunk

        if i < expected:
            # vieram menos bytes do que o caractere precisa -> recua tudo
            return chunk[:-i]

        # sequência completa (ou ASCII)
        return chunk

    # só havia bytes de continuação (ex.: offset veio no meio de um caractere):
    # não recorta pra não travar; o decode com replace resolve
    return chunk

def _get_folder_or_404(folder_id: int, db: Session):
    result = db.get(Folder, folder_id)
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Não encontrado")
    return result

def _check_user_permission(db: Session, user: User, model_id, model: type[Model]):
    result = db.get(model, model_id)
    if result is None or result.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Não encontrado")

def _folder_path(db, folder_id) -> str:

    if folder_id is None:
        return '/'

    arvore = (
        select(Folder.id, Folder.parent_id, Folder.name, literal(0).label("depth"))
        .where(Folder.id == folder_id)
        .cte("arvore", recursive=True)
    )
    arvore = arvore.union_all(
        select(Folder.id, Folder.parent_id, Folder.name, (arvore.c.depth + 1).label("depth"))
        .where(Folder.id == arvore.c.parent_id)
    )
    nomes = db.scalars(select(arvore.c.name).order_by(arvore.c.depth.desc())).all()
    return "/" + "/".join(nomes)

def _get_file_or_404(db, user, file_id):
    file = db.get(File, file_id)
    if not file or file.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Não encontrado")
    return file

def save_upload(db: Session, user: User, folder_id: int | None, upload: UploadFile) -> File:


    storage_filename = uuid.uuid4().hex

    if folder_id is not None:
        _get_folder_or_404(folder_id, db)
        _check_user_permission(db, user, folder_id, Folder)


    destination = STORAGE_DIR / storage_filename

    with destination.open("wb") as buffer:
        shutil.copyfileobj(upload.file, buffer) # chunks

    file_record = File(
        original_filename = upload.filename or "nome_padrao",
        storage_filename = storage_filename,
        content_type = upload.content_type or "application/octet-stream",
        size_bytes = destination.stat().st_size,
        folder_id = folder_id,
        owner_id = user.id
    )

    db.add(file_record)
    db.commit()
    db.refresh(file_record)
    return file_record

def list_folders(db: Session, user: User, parent_id: int | None = None) -> list[Folder]:

    if parent_id is not None:
        _get_folder_or_404(parent_id, db)
        _check_user_permission(db, user, parent_id, Folder)

    stmt = select(Folder).where(and_(
        parent_id == Folder.parent_id,
        Folder.owner_id == user.id
                                     ))
    folders = db.execute(stmt).scalars().all()
    return folders

def list_files(db: Session, user: User, folder_id: int | None = None) -> list[FileOut]:


    if folder_id is not None:
        _get_folder_or_404(folder_id, db)
        _check_user_permission(db, user, folder_id, Folder)

    stmt = select(File).where(and_(
        File.folder_id == folder_id,
        File.owner_id == user.id))
    files = db.execute(stmt).scalars().all()
    return files

def create_folder(db: Session, user: User, folder_name: str, parent_id: int | None = None) -> Folder:


    if "\\" in folder_name or "/" in folder_name or not folder_name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nome invalido de pasta") 
    

    if parent_id is not None:
        _get_folder_or_404(parent_id, db)
        _check_user_permission(db, user, parent_id, Folder)


    stmt = select(Folder).where(and_(
        Folder.name == folder_name,
        Folder.parent_id == parent_id,
        Folder.owner_id == user.id
    ))
    result = db.execute(stmt).scalar_one_or_none()
    if result is None:
        print('Nao tem pasta com esse nome e com esse pai')
        folder_record = Folder(
            name = folder_name,
            parent_id = parent_id,
            owner_id = user.id
        )
        db.add(folder_record)
        db.commit()
        db.refresh(folder_record)
        return folder_record
    else:
        print('tem pasta com esse nome')
        return None

def delete_folder(db: Session, user: User, folder_id: int):
    folder = _get_folder_or_404(folder_id, db)
    _check_user_permission(db, user, folder_id, Folder)
    

    ids = _descendant_folder_ids(db, user, folder_id)
    
    stmt = select(File.storage_filename).where(File.folder_id.in_(ids))
    storage_filenames = db.execute(stmt).scalars().all()

    db.delete(folder)
    db.commit()
    
    for storage_filename in storage_filenames:
        (STORAGE_DIR / storage_filename).unlink(missing_ok=True)


def delete_file(db: Session, user: User, file_id: int):

    file = _get_file_or_404(db, user, file_id)

    db.delete(file)
    db.commit()
    (STORAGE_DIR / file.storage_filename).unlink(missing_ok=True)

def download_file(db: Session, user: User, file_id: int):

    file = _get_file_or_404(db, user, file_id)

    return FileResponse(
        path = STORAGE_DIR / file.storage_filename,
        filename = file.original_filename,
        media_type = file.content_type,
    )

def metadata_file(file_id: int, user: User, db: Session) -> FileMetadata:
    file = _get_file_or_404(db, user, file_id)
    folder_path = _folder_path(db, file.folder_id)

    return FileMetadata(
        id=file.id,
        name=file.original_filename,
        mime_type=file.content_type,
        size_bytes=file.size_bytes,
        created_at=file.created_at,
        folder_path=folder_path,
    )

def read_file(db: Session, user: User, file_id: int, offset: int, max_read_bytes: int | None = None) -> FileContent:

    file = _get_file_or_404(db, user, file_id)

    if offset > file.size_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Offset {offset} maior do que o tamanho do arquivo ({file.size_bytes})")


    metadata = metadata_file(file_id, user, db)

    if max_read_bytes is None:
        
        max_read_bytes = settings.default_read_bytes

    max_read_bytes = max(4, min(max_read_bytes, settings.max_read_bytes))

    path = STORAGE_DIR / file.storage_filename

    
    with path.open("rb") as f:
        amostra = f.read(8192)
        if b"\x00" in amostra:
            return FileContent (
                metadata = metadata,
                content = None,
                returned_bytes = 0,
                truncated = False,
                next_offset = None,
                offset = offset,
                total_bytes = file.size_bytes
            )
        f.seek(offset)
        chunk = f.read(max_read_bytes)

        if offset + len(chunk) < file.size_bytes:
            chunk = _trim_incomplete_utf8(chunk)
        
        content = chunk.decode("utf-8", errors="replace")

        returned_bytes = len(chunk)
        next_offset = offset + returned_bytes
        truncated = next_offset < file.size_bytes

        return FileContent(
            metadata=metadata,
            content=content,
            offset=offset,
            returned_bytes=returned_bytes,
            total_bytes=file.size_bytes,
            truncated=truncated,
            next_offset=next_offset if truncated else None,
        )

def search_files(db: Session, user: User, folder_id: int | None, name: str | None, content_type: str | None, max_results: int) -> SearchResponse:
    stmt = select(File)

    if folder_id is not None:
        _get_folder_or_404(folder_id, db)
        _check_user_permission(db, user, folder_id, Folder)
        ids = _descendant_folder_ids(db, user, folder_id)
        stmt = stmt.where(File.folder_id.in_(ids))
    if name is not None:
        stmt = stmt.where(File.original_filename.icontains(name, autoescape=True))
    if content_type is not None:
        stmt = stmt.where(File.content_type.icontains(content_type, autoescape=True))
    stmt = stmt.where(File.owner_id == user.id).order_by(File.id).limit(max_results + 1)

    arquivos = list(db.scalars(stmt))

    has_more = len(arquivos) > max_results 
    if has_more:
        arquivos = arquivos[:max_results]

    
    caminho_da_pasta = _folder_path_cache(db)


    resultados = [
        FileMetadata(
            id=f.id,
            name=f.original_filename,
            mime_type=f.content_type,
            size_bytes=f.size_bytes,
            created_at=f.created_at,
            folder_path=caminho_da_pasta(f.folder_id),
        ) for f in arquivos
    ]

    return SearchResponse(
        results=resultados,
        has_more=has_more
    )

def get_stats(db: Session, user: User, folder_id: int | None = None) -> StatsResponse:

    conditions = [File.owner_id == user.id]

    if folder_id is not None:
        _get_folder_or_404(folder_id, db)
        _check_user_permission(db, user, folder_id, Folder)
        ids = _descendant_folder_ids(db, user, folder_id)
        conditions.append(File.folder_id.in_(ids))

    total_stmt = select(
        func.count(File.id).label("file_count"),
        func.coalesce(func.sum(File.size_bytes), 0).label("total_bytes")).where(*conditions)

    file_count, total_bytes = db.execute(total_stmt).one()
    total = StatsBucket(file_count=file_count, total_bytes=total_bytes)


    type_stmt = (
    select(
        File.content_type,
        func.count(File.id).label("file_count"),
        func.coalesce(func.sum(File.size_bytes), 0).label("total_bytes"),
    )
    .where(*conditions)
    .group_by(File.content_type)
    .order_by(func.sum(File.size_bytes).desc())
    )

    by_type = [
        TypeStats(content_type=content_type, file_count=file_count, total_bytes=total_bytes)
        for content_type, file_count, total_bytes in db.execute(type_stmt)
    ]

    folder_stmt = (
        select(
            File.folder_id,
            func.count(File.id).label("file_count"),
            func.coalesce(func.sum(File.size_bytes), 0).label("total_bytes"),
        )
        .where(*conditions)
        .group_by(File.folder_id)
        .order_by(func.sum(File.size_bytes).desc())
    )

    path_de = _folder_path_cache(db)
    by_folder = [
        FolderStats(
            folder_path=path_de(folder_id),
            file_count=file_count,
            total_bytes=total_bytes,
        )
        for folder_id, file_count, total_bytes in db.execute(folder_stmt)
    ]

    return StatsResponse(total=total, by_type=by_type, by_folder=by_folder)

    
