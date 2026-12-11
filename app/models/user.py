import uuid
from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    TIMESTAMP,
    func,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class User(Base):
    __tablename__ = "tb_users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(
        String(36),
        unique=True,
        nullable=False,
        default=lambda: str(uuid.uuid4()),
    )
    registration_number = Column(String(20), unique=True, nullable=True)
    qr_code = Column(Text, nullable=True)
    name = Column(String(100), nullable=False)
    user_type = Column(
        Enum("system_user", "requester", name="user_type_enum"),
        nullable=False,
    )
    status_id = Column(Integer, ForeignKey("tb_statuses.id"), nullable=False)
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=True,
    )

    status = relationship("Status")
    requester = relationship(
        "Requester",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    system_user = relationship(
        "SystemUser",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )


class Job(Base):
    __tablename__ = "tb_jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(
        String(36),
        unique=True,
        nullable=False,
        default=lambda: str(uuid.uuid4()),
    )
    name = Column(String(50), unique=True, nullable=False)
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=True,
    )


class Requester(Base):
    __tablename__ = "tb_requesters"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("tb_users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    job_id = Column(
        Integer,
        ForeignKey("tb_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    department_id = Column(
        Integer,
        ForeignKey("tb_departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    document_number = Column(String(20), nullable=True)
    phone = Column(String(20), nullable=True)
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=True,
    )

    user = relationship("User", back_populates="requester")
    job = relationship("Job")
    department = relationship("Department")


class SystemUser(Base):
    __tablename__ = "tb_system_users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("tb_users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    email = Column(String(100), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    last_login = Column(DateTime, nullable=True)
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=True,
    )

    user = relationship("User", back_populates="system_user")
    user_roles = relationship(
        "SystemUserRole",
        back_populates="system_user",
        cascade="all, delete-orphan",
    )
    user_permissions = relationship(
        "SystemUserPermission",
        back_populates="system_user",
        cascade="all, delete-orphan",
    )
    user_screens = relationship(
        "SystemUserScreen",
        back_populates="system_user",
        cascade="all, delete-orphan",
    )