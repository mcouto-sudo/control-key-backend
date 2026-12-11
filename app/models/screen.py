import uuid
from datetime import datetime
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class Screen(Base):
    __tablename__ = "tb_screens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(
        String(36),
        unique=True,
        nullable=False,
        default=lambda: str(uuid.uuid4()),
    )
    code = Column(String(80), unique=True, nullable=False)
    name = Column(String(100), nullable=False)
    route = Column(String(150), unique=True, nullable=False)
    icon = Column(String(60), nullable=True)
    module = Column(String(50), nullable=False, index=True)

    parent_id = Column(
        Integer,
        ForeignKey("tb_screens.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    permission_id = Column(
        Integer,
        ForeignKey("tb_permissions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    sort_order = Column(Integer, nullable=False, default=0)
    is_visible = Column(Boolean, nullable=False, default=True)

    status_id = Column(
        Integer,
        ForeignKey("tb_statuses.id"),
        nullable=False,
        index=True,
    )
    created_at = Column(DateTime, server_default=func.now(), nullable=True)
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=True,
    )

    # Relacionamentos
    parent = relationship(
        "Screen",
        remote_side=[id],
        back_populates="children",
    )
    children = relationship(
        "Screen",
        back_populates="parent",
        order_by="Screen.sort_order",
    )
    permission = relationship("Permission", lazy="joined")
    status = relationship("Status", lazy="joined")

    role_links = relationship(
        "RoleScreen",
        back_populates="screen",
        cascade="all, delete-orphan",
    )
    user_overrides = relationship(
        "SystemUserScreen",
        back_populates="screen",
        cascade="all, delete-orphan",
    )


class RoleScreen(Base):
    __tablename__ = "tb_role_screens"
    __table_args__ = (
        UniqueConstraint("role_id", "screen_id", name="uq_tb_role_screens"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    role_id = Column(
        Integer,
        ForeignKey("tb_roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    screen_id = Column(
        Integer,
        ForeignKey("tb_screens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    # Relacionamentos
    role = relationship("Role", back_populates="screen_links")
    screen = relationship("Screen", back_populates="role_links")


class SystemUserScreen(Base):
    __tablename__ = "tb_system_user_screens"
    __table_args__ = (
        UniqueConstraint(
            "system_user_id",
            "screen_id",
            name="uq_tb_system_user_screens",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    system_user_id = Column(
        Integer,
        ForeignKey("tb_system_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    screen_id = Column(
        Integer,
        ForeignKey("tb_screens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    effect = Column(
        Enum("ALLOW", "DENY", name="screen_effect_enum"),
        nullable=False,
        default="ALLOW",
    )
    assigned_by = Column(
        Integer,
        ForeignKey("tb_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    # Relacionamentos
    system_user = relationship("SystemUser", back_populates="screen_overrides")
    screen = relationship("Screen", back_populates="user_overrides")
    assigner = relationship("User", foreign_keys=[assigned_by])