import uuid
from sqlalchemy import (
    Boolean,
    Column,
    Enum,
    ForeignKey,
    Integer,
    String,
    TIMESTAMP,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class Role(Base):
    __tablename__ = "tb_roles"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(
        String(36),
        unique=True,
        nullable=False,
        default=lambda: str(uuid.uuid4()),
    )
    code = Column(String(50), unique=True, nullable=False)
    name = Column(String(80), unique=True, nullable=False)
    description = Column(String(255), nullable=True)
    is_system = Column(Boolean, default=False, nullable=False)
    status_id = Column(Integer, ForeignKey("tb_statuses.id"), nullable=False)
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=True,
    )
    updated_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
        nullable=True,
    )

    status = relationship("Status")
    role_permissions = relationship(
        "RolePermission",
        back_populates="role",
        cascade="all, delete-orphan",
    )
    role_screens = relationship(
        "RoleScreen",
        back_populates="role",
        cascade="all, delete-orphan",
    )
    user_roles = relationship(
        "SystemUserRole",
        back_populates="role",
        cascade="all, delete-orphan",
    )


class Permission(Base):
    __tablename__ = "tb_permissions"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(
        String(36),
        unique=True,
        nullable=False,
        default=lambda: str(uuid.uuid4()),
    )
    code = Column(String(80), unique=True, nullable=False)
    name = Column(String(100), nullable=False)
    module = Column(String(50), nullable=False)
    description = Column(String(255), nullable=True)
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=True,
    )

    role_permissions = relationship(
        "RolePermission",
        back_populates="permission",
        cascade="all, delete-orphan",
    )
    user_permissions = relationship(
        "SystemUserPermission",
        back_populates="permission",
        cascade="all, delete-orphan",
    )
    screens = relationship(
        "Screen",
        back_populates="permission",
    )


class RolePermission(Base):
    __tablename__ = "tb_role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_tb_role_permissions"),
        {"extend_existing": True},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    role_id = Column(
        Integer,
        ForeignKey("tb_roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    permission_id = Column(
        Integer,
        ForeignKey("tb_permissions.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=False,
    )

    role = relationship("Role", back_populates="role_permissions")
    permission = relationship("Permission", back_populates="role_permissions")


class SystemUserRole(Base):
    __tablename__ = "tb_system_user_roles"
    __table_args__ = (
        UniqueConstraint(
            "system_user_id",
            "role_id",
            name="uq_tb_system_user_roles",
        ),
        {"extend_existing": True},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    system_user_id = Column(
        Integer,
        ForeignKey("tb_system_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role_id = Column(
        Integer,
        ForeignKey("tb_roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    assigned_by = Column(
        Integer,
        ForeignKey("tb_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=False,
    )

    system_user = relationship("SystemUser", back_populates="user_roles")
    role = relationship("Role", back_populates="user_roles")
    assigned_by_user = relationship("User", foreign_keys=[assigned_by])


class SystemUserPermission(Base):
    __tablename__ = "tb_system_user_permissions"
    __table_args__ = (
        UniqueConstraint(
            "system_user_id",
            "permission_id",
            name="uq_tb_system_user_permissions",
        ),
        {"extend_existing": True},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    system_user_id = Column(
        Integer,
        ForeignKey("tb_system_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    permission_id = Column(
        Integer,
        ForeignKey("tb_permissions.id", ondelete="CASCADE"),
        nullable=False,
    )
    effect = Column(
        Enum("ALLOW", "DENY", name="permission_effect_enum"),
        default="ALLOW",
        nullable=False,
    )
    assigned_by = Column(
        Integer,
        ForeignKey("tb_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=False,
    )

    system_user = relationship("SystemUser", back_populates="user_permissions")
    permission = relationship("Permission", back_populates="user_permissions")
    assigned_by_user = relationship("User", foreign_keys=[assigned_by])


class Screen(Base):
    __tablename__ = "tb_screens"
    __table_args__ = {"extend_existing": True}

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
    module = Column(String(50), nullable=False)
    parent_id = Column(
        Integer,
        ForeignKey("tb_screens.id", ondelete="SET NULL"),
        nullable=True,
    )
    permission_id = Column(
        Integer,
        ForeignKey("tb_permissions.id", ondelete="SET NULL"),
        nullable=True,
    )
    sort_order = Column(Integer, default=0, nullable=False)
    is_visible = Column(Boolean, default=True, nullable=False)
    status_id = Column(Integer, ForeignKey("tb_statuses.id"), nullable=False)
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=True,
    )
    updated_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
        nullable=True,
    )

    status = relationship("Status")
    permission = relationship("Permission", back_populates="screens")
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
    role_screens = relationship(
        "RoleScreen",
        back_populates="screen",
        cascade="all, delete-orphan",
    )
    user_screens = relationship(
        "SystemUserScreen",
        back_populates="screen",
        cascade="all, delete-orphan",
    )


class RoleScreen(Base):
    __tablename__ = "tb_role_screens"
    __table_args__ = (
        UniqueConstraint("role_id", "screen_id", name="uq_tb_role_screens"),
        {"extend_existing": True},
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
    )
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=False,
    )

    role = relationship("Role", back_populates="role_screens")
    screen = relationship("Screen", back_populates="role_screens")


class SystemUserScreen(Base):
    __tablename__ = "tb_system_user_screens"
    __table_args__ = (
        UniqueConstraint(
            "system_user_id",
            "screen_id",
            name="uq_tb_system_user_screens",
        ),
        {"extend_existing": True},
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
    )
    effect = Column(
        Enum("ALLOW", "DENY", name="screen_effect_enum"),
        default="ALLOW",
        nullable=False,
    )
    assigned_by = Column(
        Integer,
        ForeignKey("tb_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(
        TIMESTAMP,
        server_default=func.current_timestamp(),
        nullable=False,
    )

    system_user = relationship("SystemUser", back_populates="user_screens")
    screen = relationship("Screen", back_populates="user_screens")
    assigned_by_user = relationship("User", foreign_keys=[assigned_by])