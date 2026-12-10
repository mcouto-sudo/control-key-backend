from datetime import datetime, timezone
import zoneinfo

# Fuso horário padrão do sistema (Brasília / São Paulo)
TZ_BR = zoneinfo.ZoneInfo("America/Sao_Paulo")


def get_now_br() -> datetime:
    """Retorna o datetime atual no fuso de Brasília (aware, com tzinfo=-03:00)."""
    return datetime.now(TZ_BR)


def get_now_br_naive() -> datetime:
    """Retorna o datetime atual de Brasília sem tzinfo (naive)."""
    return datetime.now(TZ_BR).replace(tzinfo=None)


def to_br_aware(dt: datetime | None) -> datetime | None:
    """Garante que um datetime esteja no fuso America/Sao_Paulo com tzinfo."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        # Assume que datetimes naive salvos pelo sistema já estão no horário de Brasília
        return dt.replace(tzinfo=TZ_BR)
    return dt.astimezone(TZ_BR)


def to_br_naive(dt: datetime | None) -> datetime | None:
    """Converte um datetime (aware ou naive) para horário de Brasília sem tzinfo."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(TZ_BR).replace(tzinfo=None)
    return dt


def format_br_datetime(dt: datetime | None = None, fmt: str = "%d/%m/%Y %H:%M:%S") -> str:
    """Formata uma data para string no padrão brasileiro."""
    target_dt = to_br_aware(dt) if dt is not None else get_now_br()
    return target_dt.strftime(fmt)