from typing import Optional
from sqlalchemy.orm import Session
from app.models.audit_log import AuditLog


class AuditLogRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        user_id: Optional[int],
        affected_table: str,
        record_id: int,
        action: str,
        old_data: Optional[dict] = None,
        new_data: Optional[dict] = None,
        ip_address: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> AuditLog:
        log = AuditLog(
            user_id=user_id,
            affected_table=affected_table,
            record_id=record_id,
            action=action,
            old_data=old_data,
            new_data=new_data,
            ip_address=ip_address,
            notes=notes,
        )
        self.db.add(log)
        return log

    def create_log(
        self,
        user_id: Optional[int],
        affected_table: str,
        record_id: int,
        action: str,
        old_data: Optional[dict] = None,
        new_data: Optional[dict] = None,
        ip_address: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> AuditLog:
        return self.create(
            user_id=user_id,
            affected_table=affected_table,
            record_id=record_id,
            action=action,
            old_data=old_data,
            new_data=new_data,
            ip_address=ip_address,
            notes=notes,
        )