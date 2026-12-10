import uuid
from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, TIMESTAMP, UniqueConstraint, func
from sqlalchemy.orm import relationship
from app.core.database import Base


class BlockFloor(Base):
    __tablename__ = "tb_block_floors"
    __table_args__ = (
        UniqueConstraint("block_id", "floor_id", name="uq_block_floors_block_floor"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    block_id = Column(
        Integer,
        ForeignKey("tb_blocks.id", ondelete="CASCADE"),
        nullable=False,
    )
    floor_id = Column(
        Integer,
        ForeignKey("tb_floors.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at = Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False)


class Block(Base):
    __tablename__ = "tb_blocks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), unique=True, nullable=False)
    has_floors = Column(Boolean, nullable=False, default=True, server_default="1")
    status_id = Column(Integer, ForeignKey("tb_statuses.id"), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.current_timestamp())

    status = relationship("Status")
    floors = relationship(
        "Floor",
        secondary="tb_block_floors",
        back_populates="blocks",
    )


class Department(Base):
    __tablename__ = "tb_departments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), unique=True, nullable=False)
    status_id = Column(Integer, ForeignKey("tb_statuses.id"), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.current_timestamp())

    status = relationship("Status")


class Floor(Base):
    __tablename__ = "tb_floors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), unique=True, nullable=False)
    status_id = Column(Integer, ForeignKey("tb_statuses.id"), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.current_timestamp())

    status = relationship("Status")
    blocks = relationship(
        "Block",
        secondary="tb_block_floors",
        back_populates="floors",
    )