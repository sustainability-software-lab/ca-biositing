"""Pydantic schemas for authentication request/response payloads."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Token(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str


def normalize_email(v: Optional[str]) -> Optional[str]:
    """Trim and lowercase; empty becomes None; reject malformed addresses."""
    if v is None:
        return None
    v = v.strip().lower()
    if not v:
        return None
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
        raise ValueError("Invalid email address")
    return v


class UserCreate(BaseModel):
    """Payload for creating a new API user."""

    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    email: Optional[str] = Field(default=None, max_length=254)
    full_name: Optional[str] = None
    is_admin: bool = False

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        return normalize_email(v)


class UserResponse(BaseModel):
    """Public representation of an API user (no password hash)."""

    id: int
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    is_admin: bool
    disabled: bool


class ApiKeyCreate(BaseModel):
    """Payload for creating a new per-client API key."""

    name: str = Field(min_length=1, max_length=128)
    api_user_id: int
    rate_limit_per_minute: int = Field(default=60, ge=0)


class ApiKeyCreateResponse(BaseModel):
    """Response after creating a new API key.

    raw_key is the only time the plaintext key is returned — it is not stored.
    """

    id: int
    name: str
    key_prefix: str
    raw_key: str
    rate_limit_per_minute: int
    created_at: Optional[datetime] = None


class ApiKeyResponse(BaseModel):
    """Public representation of an API key (no hash, no raw key)."""

    id: int
    name: str
    key_prefix: str
    api_user_id: int
    is_active: bool
    rate_limit_per_minute: int
    last_used_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class ApiKeyUpdate(BaseModel):
    """Payload for updating a key's name or rate limit.

    Only ``name`` and ``rate_limit_per_minute`` are mutable via PATCH.
    To deactivate a key use DELETE (soft-deactivation); re-activation
    requires issuing a new key.
    """

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    rate_limit_per_minute: Optional[int] = Field(default=None, ge=0)


class AdminUserResponse(BaseModel):
    id: int
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    is_admin: bool
    disabled: bool
    google_sub_set: bool
    created_at: Optional[datetime] = None
    # null = not attempted; false = WorkOS failed, retry with DELETE /v1/auth/users/{id}/mcp-grants
    mcp_grants_revoked: Optional[bool] = None


class AdminUserList(BaseModel):
    items: list[AdminUserResponse]
    total: int
    limit: int
    offset: int


class AdminUserUpdate(BaseModel):
    """Fields an admin may change. Omitted fields are left unchanged; "email": null clears it."""

    model_config = ConfigDict(extra="forbid")

    email: Optional[str] = Field(default=None, max_length=254)
    full_name: Optional[str] = Field(default=None, max_length=256)
    disabled: Optional[bool] = None
    clear_google_sub: bool = False

    @field_validator("email")
    @classmethod
    def _email(cls, v: Optional[str]) -> Optional[str]:
        return normalize_email(v)


class McpGrant(BaseModel):
    application_id: str
    name: Optional[str] = None
    oauth_resource: Optional[str] = None
    granted_scopes: list[str] = []


class McpGrantRevocation(BaseModel):
    revoked: int = Field(description="Number of authorized MCP client applications revoked")
