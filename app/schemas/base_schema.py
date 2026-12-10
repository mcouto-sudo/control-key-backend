from typing import Generic, Optional, TypeVar
from pydantic import BaseModel

DataT = TypeVar("DataT")


class APIResponse(BaseModel, Generic[DataT]):
    """Generic standard envelope for outbound API responses across all endpoints."""

    success: bool = True
    message: str
    data: Optional[DataT] = None


class APIRequest(BaseModel, Generic[DataT]):
    """Generic standard wrapper envelope for incoming API request payloads."""

    data: DataT


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int
    has_next: bool
    has_previous: bool