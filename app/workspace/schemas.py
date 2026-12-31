from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class CollectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)


class CollectionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)


class CollectionItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    offering_id: int
    created_at: datetime


class CollectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    item_count: int = 0


class CollectionDetailOut(CollectionOut):
    items: list[CollectionItemOut] = []


class CollectionItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offering_id: int = Field(ge=1)


class BookmarkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offering_id: int = Field(ge=1)


class BookmarkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    offering_id: int
    created_at: datetime


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offering_id: Optional[int] = Field(default=None, ge=1)
    title: str = Field(default="Note", min_length=1, max_length=200)
    body: str = Field(default="", max_length=10000)


class NoteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    body: Optional[str] = Field(default=None, max_length=10000)


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    offering_id: Optional[int] = None
    title: str
    body: str
    created_at: datetime
    updated_at: datetime


class TagCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=60)


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class OfferingTagCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offering_id: int = Field(ge=1)
    tag_id: int = Field(ge=1)


class OfferingTagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    offering_id: int
    tag_id: int
    tag_name: str = ""


class ApiConfigCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider_name: str = Field(min_length=1, max_length=160)
    model_name: Optional[str] = Field(default=None, max_length=200)
    endpoint: Optional[str] = Field(default=None, max_length=500)
    documentation_url: Optional[str] = Field(default=None, max_length=500)
    env_var_name: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=5000)


class ApiConfigUpdate(ApiConfigCreate):
    provider_name: Optional[str] = Field(default=None, min_length=1, max_length=160)


class ApiConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    provider_name: str
    model_name: Optional[str] = None
    endpoint: Optional[str] = None
    documentation_url: Optional[str] = None
    env_var_name: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime