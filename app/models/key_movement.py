import uuid
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.core.timezone import get_now_br_naive


class KeyMovement(Base):
    __tablename__ = "tb_key_movements"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(
        String(36),
        unique=True,
        nullable=False,
        default=lambda: str(uuid.uuid4()),
    )
    key_id = Column(Integer, ForeignKey("tb_keys.id"), nullable=False)
    checkout_time = Column(DateTime, nullable=False, default=get_now_br_naive)
    requester_user_id = Column(Integer, ForeignKey("tb_users.id"), nullable=False)
    operator_user_id = Column(Integer, ForeignKey("tb_users.id"), nullable=False)
    checkin_time = Column(DateTime, nullable=True)
    return_user_id = Column(Integer, ForeignKey("tb_users.id"), nullable=True)
    return_operator_user_id = Column(Integer, ForeignKey("tb_users.id"), nullable=True)
    status_id = Column(Integer, ForeignKey("tb_statuses.id"), nullable=False)
    notes = Column(Text, nullable=True)

    key = relationship("Key", back_populates="movements")
    requester_user = relationship("User", foreign_keys=[requester_user_id])
    operator_user = relationship("User", foreign_keys=[operator_user_id])
    return_user = relationship("User", foreign_keys=[return_user_id])
    return_operator_user = relationship("User", foreign_keys=[return_operator_user_id])
    status = relationship("Status")