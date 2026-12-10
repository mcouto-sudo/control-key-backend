import uuid
from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, Text, TIMESTAMP
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.core.timezone import get_now_br_naive


class Key(Base):
    __tablename__ = "tb_keys"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    identifier_code = Column(String(30), unique=True, nullable=False)
    qr_code = Column(Text, nullable=True)
    key_number = Column(String(20), nullable=True)
    room_name = Column(String(120), nullable=False)
    has_copy = Column(Boolean, nullable=False, default=False)
    department_id = Column(Integer, ForeignKey("tb_departments.id", ondelete="SET NULL"), nullable=True)
    block_id = Column(Integer, ForeignKey("tb_blocks.id", ondelete="SET NULL"), nullable=True)
    floor_id = Column(Integer, ForeignKey("tb_floors.id", ondelete="SET NULL"), nullable=True)
    status_id = Column(Integer, ForeignKey("tb_statuses.id"), nullable=False)
    notes = Column(String(255), nullable=True)
    created_at = Column(TIMESTAMP, nullable=False, default=get_now_br_naive)
    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        default=get_now_br_naive,
        onupdate=get_now_br_naive,
    )

    department = relationship("Department")
    block = relationship("Block")
    floor = relationship("Floor")
    status = relationship("Status")
    movements = relationship("KeyMovement", back_populates="key")