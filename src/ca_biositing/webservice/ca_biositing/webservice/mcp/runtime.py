"""Wrap a sync tool handler for the SDK (spec §4 Runtime wrapper)."""

from __future__ import annotations

import inspect
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

import anyio
from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from ca_biositing.webservice.mcp.principal import DATA_READ, Principal, principal_from_token
from ca_biositing.webservice.mcp.ratelimit import consume
from ca_biositing.webservice.mcp.registry import ToolSpec

logger = logging.getLogger(__name__)
DEV_PRINCIPAL = Principal(0, "dev", "dev", frozenset({DATA_READ}))


@dataclass
class ToolRuntime:
    ro_session_factory: Callable[[], Session]
    rw_session_factory: Callable[[], Session]
    rate_limit_per_minute: int
    # Above the role's 10 s statement_timeout, so Postgres normally cancels first.
    deadline_seconds: float = 12.0
    dev_mode: bool = False


def _consume(rt: ToolRuntime, api_user_id: int) -> Optional[int]:
    with rt.rw_session_factory() as session:
        return consume(session, api_user_id, rt.rate_limit_per_minute)


def _is_query_cancel(exc: BaseException) -> bool:
    """statement_timeout (57014) or lock_timeout (55P03)."""
    orig = getattr(exc, "orig", None)
    return (getattr(orig, "sqlstate", None) in ("57014", "55P03")
            or type(orig).__name__ in ("QueryCanceled", "LockNotAvailable"))


def make_tool(spec: ToolSpec, rt: ToolRuntime):
    """Wrap a sync tool handler as the async callable the SDK registers.

    The wrapper checks the caller's scopes and rate limit, runs the handler in a
    worker thread on a read-only session within the deadline, checks the output
    type, maps errors to ToolError, and logs one line per call. Its signature
    drops the handler's `session` parameter so the SDK's input schema omits it.
    """
    sig = inspect.signature(spec.handler)
    public_params = list(sig.parameters.values())[1:]

    def run_handler(kwargs: dict):
        session = rt.ro_session_factory()
        try:
            return spec.handler(session, **kwargs)
        finally:
            session.close()

    async def tool(**kwargs):
        started = time.monotonic()
        outcome = "error"
        principal: Optional[Principal] = None
        try:
            principal = principal_from_token(get_access_token())
            if principal is None and rt.dev_mode:
                principal = DEV_PRINCIPAL
            if principal is None:
                outcome = "unauthenticated"
                raise ToolError("authentication required")
            if not set(spec.scopes) <= principal.scopes:
                outcome = "forbidden"
                raise ToolError("insufficient scope")
            # The deadline covers the rate-limit check as well as the handler.
            with anyio.fail_after(rt.deadline_seconds):
                if principal.kind != "dev":
                    retry = await anyio.to_thread.run_sync(
                        _consume, rt, principal.api_user_id, abandon_on_cancel=True)
                    if retry is not None:
                        outcome = "rate_limited"
                        raise ToolError(f"rate limit exceeded; retry after {retry} s")
                result = await anyio.to_thread.run_sync(run_handler, kwargs, abandon_on_cancel=True)
            if not isinstance(result, spec.output_model):
                raise TypeError(f"{spec.name} returned {type(result).__name__}")
            outcome = "ok"
            return result
        except ToolError:
            raise
        except TimeoutError:
            outcome = "timeout"
            raise ToolError("query timed out; narrow the arguments and retry") from None
        except HTTPException as exc:
            if exc.status_code < 500:
                outcome = "client_error"
                raise ToolError(str(exc.detail)) from None
            return _internal(spec)
        except OperationalError as exc:
            if _is_query_cancel(exc):
                outcome = "timeout"
                raise ToolError("query timed out; narrow the arguments and retry") from None
            return _internal(spec)
        except Exception:
            return _internal(spec)
        finally:
            logger.info(
                "mcp_tool_call tool=%s api_user_id=%s kind=%s tier=%s duration_ms=%d outcome=%s",
                spec.name,
                principal.api_user_id if principal else None,
                principal.kind if principal else None,
                spec.tier,
                (time.monotonic() - started) * 1000,
                outcome,
            )

    tool.__name__ = spec.name
    tool.__doc__ = spec.description
    tool.__signature__ = sig.replace(parameters=public_params, return_annotation=spec.output_model)
    return tool


def _internal(spec: ToolSpec):
    ref = uuid.uuid4().hex
    logger.exception("mcp tool %s failed (ref=%s)", spec.name, ref)
    raise ToolError(f"Internal error (ref={ref})") from None
