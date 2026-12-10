import uuid
from sqlalchemy import Column, Integer, String, Enum, ForeignKey, JSON, TIMESTAMP, func
from sqlalchemy.orm import relationship
from app.core.database import Base


class AuditLog(Base):
    __tablename__ = "tb_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    user_id = Column(Integer, ForeignKey("tb_users.id", ondelete="SET NULL"), nullable=True)
    affected_table = Column(String(50), nullable=False)
    record_id = Column(Integer, nullable=False)
    action = Column(Enum("INSERT", "UPDATE", "DELETE", name="audit_action_enum"), nullable=False)
    old_data = Column(JSON, nullable=True)
    new_data = Column(JSON, nullable=True)
    ip_address = Column(String(45), nullable=True)
    notes = Column(String(255), nullable=True)
    created_at = Column(TIMESTAMP, server_default=func.current_timestamp())

    user = relationship("User")