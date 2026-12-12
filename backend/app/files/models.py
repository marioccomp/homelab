from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint
from datetime import datetime, timezone
from app.database import Base

class File(Base):
    __tablename__ = "files"

    id = Column(Integer, primary_key=True, index=True)
    original_filename = Column(String, nullable=False, unique=False)
    storage_filename = Column(String, nullable=False, unique=True)
    content_type = Column(String, nullable=False)
    size_bytes = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    folder_id = Column(Integer, ForeignKey("folders.id", name="fk_file_folder", ondelete="CASCADE"), nullable=True)

class Folder(Base):
    __tablename__ = "folders"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=False)
    size_bytes = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    parent_id = Column(Integer, ForeignKey("folders.id", name="fk_folder_parent", ondelete="CASCADE"), nullable=True, unique=False)


    __table_args__ = (
        UniqueConstraint("parent_id", "name", name="unique_name_parent", postgresql_nulls_not_distinct=True),
)
