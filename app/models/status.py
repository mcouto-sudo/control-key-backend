import uuid
from sqlalchemy import Column, Integer, String, TIMESTAMP, UniqueConstraint
from app.core.database import Base
from app.core.timezone import get_now_br_naive


class Status(Base):
    __tablename__ = "tb_statuses"
    __table_args__ = (
        UniqueConstraint("name", "entity", name="uk_status_name_entity"),
        UniqueConstraint("code", "entity", name="uk_status_code_entity"),
        {"extend_existing": True},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    public_id = Column(
        String(36),
        unique=True,
        nullable=False,
        default=lambda: str(uuid.uuid4()),
    )
    code = Column(String(50), nullable=False)
    name = Column(String(50), nullable=False)
    description = Column(String(150), nullable=True)
    color = Column(String(20), nullable=False, default="#64748B", server_default="#64748B")
    entity = Column(String(50), nullable=False)
    created_at = Column(TIMESTAMP, nullable=False, default=get_now_br_naive)