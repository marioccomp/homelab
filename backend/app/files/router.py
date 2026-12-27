from fastapi import APIRouter, Depends, UploadFile, File as FastAPIFile, Query, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.files import service
from app.files.schemas import FileOut, FolderCreate, FolderOut, FileMetadata, FileContent, SearchResponse, StatsResponse
from app.auth.service import get_current_user
from app.auth.models import User

router = APIRouter()

@router.post("/", response_model=FileOut)
def upload_file(folder_id: int | None = None, upload: UploadFile = FastAPIFile(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.save_upload(db=db, user=user, folder_id=folder_id, upload=upload)

@router.get("/", response_model=list[FileOut])
def list_files(folder_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.list_files(db, user, folder_id)

@router.post('/folder', status_code=status.HTTP_201_CREATED, response_model=FolderOut)
def create_folder(body: FolderCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    result = service.create_folder(db, user, body.name, body.parent_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="já existe uma pasta com esse nome")
    return result

@router.get('/folder', response_model=list[FolderOut])
def list_folders(parent_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.list_folders(db, user, parent_id)

@router.delete('/folder/{folder_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_folder(folder_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service.delete_folder(db, user, folder_id)

@router.delete('/{file_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_file(file_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service.delete_file(db, user, file_id)

@router.get('/{file_id}/download')
def download_file(file_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.download_file(db, user, file_id)

@router.get('/{file_id}/metadata', status_code=status.HTTP_200_OK, response_model=FileMetadata)
def metadata_file(file_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.metadata_file(file_id, user, db)

@router.get('/{file_id}/content', status_code=status.HTTP_200_OK, response_model=FileContent)
def read_file(
    file_id: int,
    offset: int = Query(0, ge=0),
    max_bytes: int | None = Query(None, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.read_file(db, user, file_id, offset=offset, max_read_bytes=max_bytes)

@router.get('/search', response_model=SearchResponse)
def search_files(
    folder_id: int | None = Query(None, ge=1),
    name: str | None = Query(None, min_length=1, max_length=255),
    content_type: str | None = Query(None, min_length=1),
    max_results: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.search_files(
        db,
        user,
        folder_id=folder_id,
        name=name,
        content_type=content_type,
        max_results=max_results
    )

@router.get('/stats', response_model=StatsResponse)
def stats(
    folder_id: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.get_stats(db, user, folder_id)