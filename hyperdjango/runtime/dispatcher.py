from __future__ import annotations

import inspect
import json
import logging
from typing import Any

from asgiref.sync import async_to_sync, sync_to_async
from django.core import signals
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse
from django.http import Http404
from django.http.response import HttpResponseBase

from hyperdjango.actions import ActionResult, BoundAction
from hyperdjango.conf import get_switch_action_max_depth
from hyperdjango.integrations.debug_toolbar.tracing import (
    operation as debug_operation,
    record_action as debug_record_action,
    record_dispatch as debug_record_dispatch,
    record_exception as debug_record_exception,
    record_render as debug_record_render,
    record_render_output as debug_record_render_output,
    record_result as debug_record_result,
)
from hyperdjango.runtime.requests import (
    DATA_HEADER,
    get_action_name,
    get_target_name,
    is_action_request,
)
from hyperdjango.runtime.responses import (
    ensure_action_response_headers,
    is_action_item,
    is_action_item_async_iterable,
    is_action_item_iterable,
    to_action_exception_response,
    to_action_http_response,
)


class DispatchError(Exception):
    pass


_NO_PAGE_RESULT = object()
logger = logging.getLogger("django.request")


async def _await_result(result: Any) -> Any:
    return await result


def dispatch_page(page: Any, request: HttpRequest, **params: Any) -> HttpResponseBase:
    return dispatch_page_sync(page, request, **params)


def dispatch_page_sync(
    page: Any, request: HttpRequest, **params: Any
) -> HttpResponseBase:
    action_name = get_action_name(request) if is_action_request(request) else ""
    method = request.method if isinstance(request.method, str) else "GET"
    handler_name = f"action:{action_name}" if action_name else method.lower()
    debug_record_dispatch(request, page, handler=handler_name, route_params=params)
    try:
        with debug_operation(request, "dispatch"):
            return _dispatch_page_sync(page, request, **params)
    except BaseException as exc:
        debug_record_exception(request, exc, phase="dispatch")
        raise


def _dispatch_page_sync(
    page: Any, request: HttpRequest, **params: Any
) -> HttpResponseBase:
    if is_action_request(request):
        action_name = get_action_name(request)
        return _dispatch_action_sync(page, request, action_name=action_name, **params)

    request_method = request.method
    method = request_method if isinstance(request_method, str) else "GET"
    handler_name = method.lower()
    if not hasattr(page, handler_name):
        if handler_name == "get" and hasattr(page, "get_context"):
            return _to_full_response(page, request, _NO_PAGE_RESULT)
        raise DispatchError(
            f"Method {method} not allowed for page {page.__class__.__name__}"
        )
    handler = getattr(page, handler_name)
    result = handler(request, **params)
    if inspect.isawaitable(result):
        result = async_to_sync(_await_result)(result)
    return _to_full_response(page, request, result)


async def dispatch_page_async(
    page: Any, request: HttpRequest, **params: Any
) -> HttpResponseBase:
    action_name = get_action_name(request) if is_action_request(request) else ""
    method = request.method if isinstance(request.method, str) else "GET"
    handler_name = f"action:{action_name}" if action_name else method.lower()
    debug_record_dispatch(request, page, handler=handler_name, route_params=params)
    try:
        with debug_operation(request, "dispatch"):
            return await _dispatch_page_async(page, request, **params)
    except BaseException as exc:
        debug_record_exception(request, exc, phase="dispatch")
        raise


async def _invoke_async(handler: Any, request: HttpRequest, **params: Any) -> Any:
    function = handler.action.func if isinstance(handler, BoundAction) else handler
    if inspect.iscoroutinefunction(function) or inspect.isasyncgenfunction(function):
        result = handler(request, **params)
    else:
        result = await sync_to_async(handler, thread_sensitive=True)(request, **params)
    return await result if inspect.isawaitable(result) else result


async def _dispatch_page_async(
    page: Any, request: HttpRequest, **params: Any
) -> HttpResponseBase:
    if is_action_request(request):
        return await _dispatch_action_async(
            page, request, action_name=get_action_name(request), **params
        )

    request_method = request.method
    method = request_method if isinstance(request_method, str) else "GET"
    handler_name = method.lower()
    if not hasattr(page, handler_name):
        if handler_name == "get" and hasattr(page, "get_context"):
            result = _NO_PAGE_RESULT
        else:
            raise DispatchError(
                f"Method {method} not allowed for page {page.__class__.__name__}"
            )
    else:
        result = await _invoke_async(getattr(page, handler_name), request, **params)
    if result is _NO_PAGE_RESULT or isinstance(result, dict):
        # Django context processors, ORM-backed context, and templates are sync.
        return await sync_to_async(_to_full_response, thread_sensitive=True)(
            page, request, result
        )
    return _to_full_response(page, request, result)


def _dispatch_action_sync(
    page: Any, request: HttpRequest, action_name: str, **params: Any
) -> HttpResponseBase:
    setattr(page, "_hyper_action_route_params", dict(params))
    depth_error = _switch_depth_error(request)
    if depth_error is not None:
        return depth_error
    action_method = page.get_action(action_name)
    if action_method is None:
        if request.headers.get("X-Hyper-Switch-Depth"):
            return _prepare_action_exception_response(
                request,
                status=404,
                message=f"Switched action '{action_name}' not found",
            )
        raise DispatchError(
            f"Action '{action_name}' not found on page {page.__class__.__name__}"
        )
    method_error = _action_method_error(request, action_method)
    if method_error is not None:
        return method_error

    request_kwargs = _extract_action_kwargs(request)
    action_kwargs = {**request_kwargs, **params}
    debug_record_action(
        request,
        name=action_name,
        target=get_target_name(request),
        arguments=action_kwargs,
        handler=action_method,
    )
    argument_error = _action_argument_error(
        request,
        action_name=action_name,
        action_method=action_method,
        action_kwargs=action_kwargs,
        request_kwargs=request_kwargs,
        route_params=params,
    )
    if argument_error is not None:
        return argument_error
    try:
        with debug_operation(request, "action"):
            result = action_method(request, **action_kwargs)
            if inspect.isawaitable(result):
                result = async_to_sync(_await_result)(result)
    except PermissionDenied as exc:
        debug_record_exception(request, exc, phase="action")
        message = str(exc).strip() or "Forbidden"
        logger.warning(
            "Hyper action '%s' denied on %s: %s",
            action_name,
            request.path,
            message,
            exc_info=True,
        )
        return _prepare_action_exception_response(request, status=403, message=message)
    except Http404 as exc:
        debug_record_exception(request, exc, phase="action")
        message = str(exc).strip() or "Not found"
        logger.warning(
            "Hyper action '%s' not found on %s: %s",
            action_name,
            request.path,
            message,
            exc_info=True,
        )
        return _prepare_action_exception_response(request, status=404, message=message)
    except Exception as exc:
        debug_record_exception(request, exc, phase="action")
        signals.got_request_exception.send(sender=None, request=request)
        logger.exception(
            "Unhandled exception in hyper action '%s' on %s",
            action_name,
            request.path,
        )
        return _prepare_action_exception_response(
            request, status=500, message="Internal server error"
        )

    return _dispatch_action_result(page, request, action_name, result)


async def _dispatch_action_async(
    page: Any, request: HttpRequest, action_name: str, **params: Any
) -> HttpResponseBase:
    setattr(page, "_hyper_action_route_params", dict(params))
    depth_error = _switch_depth_error(request)
    if depth_error is not None:
        return depth_error
    action_method = page.get_action(action_name)
    if action_method is None:
        if request.headers.get("X-Hyper-Switch-Depth"):
            return _prepare_action_exception_response(
                request,
                status=404,
                message=f"Switched action '{action_name}' not found",
            )
        raise DispatchError(
            f"Action '{action_name}' not found on page {page.__class__.__name__}"
        )
    method_error = _action_method_error(request, action_method)
    if method_error is not None:
        return method_error

    # Form parsing may read a spooled body or invoke synchronous upload handlers.
    request_kwargs = await sync_to_async(
        _extract_action_kwargs, thread_sensitive=True
    )(request)
    action_kwargs = {**request_kwargs, **params}
    debug_record_action(
        request,
        name=action_name,
        target=get_target_name(request),
        arguments=action_kwargs,
        handler=action_method,
    )
    argument_error = _action_argument_error(
        request,
        action_name=action_name,
        action_method=action_method,
        action_kwargs=action_kwargs,
        request_kwargs=request_kwargs,
        route_params=params,
    )
    if argument_error is not None:
        return argument_error
    try:
        with debug_operation(request, "action"):
            result = await _invoke_async(action_method, request, **action_kwargs)
    except (PermissionDenied, Http404) as exc:
        debug_record_exception(request, exc, phase="action")
        status = 403 if isinstance(exc, PermissionDenied) else 404
        message = str(exc).strip() or ("Forbidden" if status == 403 else "Not found")
        await sync_to_async(logger.warning, thread_sensitive=True)(
            "Hyper action '%s' rejected on %s: %s",
            action_name,
            request.path,
            message,
            exc_info=exc,
        )
        return _prepare_action_exception_response(
            request, status=status, message=message
        )
    except Exception as exc:
        debug_record_exception(request, exc, phase="action")
        # Exception receivers inspect sys.exc_info(). Preserve that context in
        # the worker; Signal.asend() on Django 5.2 schedules it away.
        await sync_to_async(
            signals.got_request_exception.send, thread_sensitive=True
        )(sender=None, request=request)
        await sync_to_async(logger.exception, thread_sensitive=True)(
            "Unhandled exception in hyper action '%s' on %s",
            action_name,
            request.path,
            exc_info=exc,
        )
        return _prepare_action_exception_response(
            request, status=500, message="Internal server error"
        )

    if isinstance(result, dict):
        return await sync_to_async(_dispatch_action_result, thread_sensitive=True)(
            page, request, action_name, result
        )
    return _dispatch_action_result(page, request, action_name, result)


def _prepare_action_exception_response(
    request: HttpRequest, *, status: int, message: str
) -> HttpResponse:
    with debug_operation(request, "response preparation"):
        return to_action_exception_response(
            status=status, message=message, request=request
        )


def _switch_depth_error(request: HttpRequest) -> HttpResponse | None:
    raw_depth = request.headers.get("X-Hyper-Switch-Depth", "0").strip()
    if not raw_depth:
        return None
    try:
        depth = int(raw_depth)
    except ValueError:
        return _prepare_action_exception_response(
            request, status=400, message="Invalid Hyper action switch depth"
        )
    if depth < 0:
        return _prepare_action_exception_response(
            request, status=400, message="Invalid Hyper action switch depth"
        )
    if depth > get_switch_action_max_depth():
        return _prepare_action_exception_response(
            request,
            status=409,
            message="Hyper action switch depth limit exceeded",
        )
    return None


def _action_method_error(
    request: HttpRequest, action_method: Any
) -> HttpResponse | None:
    declared_method = getattr(action_method, "_hyper_action_method", None)
    if not declared_method or request.method.upper() == declared_method:
        return None
    return _prepare_action_exception_response(
        request,
        status=405,
        message=(
            f"Action '{getattr(action_method, '_hyper_action_name', 'unknown')}' "
            f"requires {declared_method}"
        ),
    )


def _action_argument_error(
    request: HttpRequest,
    *,
    action_name: str,
    action_method: Any,
    action_kwargs: dict[str, Any],
    request_kwargs: dict[str, Any],
    route_params: dict[str, Any],
) -> HttpResponse | None:
    action_signature = inspect.signature(action_method)
    try:
        action_signature.bind(request, **action_kwargs)
    except TypeError as exc:
        message = (
            f"Invalid arguments for action '{action_name}': {exc}. "
            f"Declared signature: {action_signature}. "
            f"Request arguments: {_format_argument_names(request_kwargs)}. "
            f"Route arguments: {_format_argument_names(route_params)}."
        )
        logger.warning(
            "Invalid arguments for hyper action '%s' on %s: %s",
            action_name,
            request.path,
            message,
        )
        return _prepare_action_exception_response(
            request,
            status=400,
            message=message,
        )
    return None


def _format_argument_names(arguments: dict[str, Any]) -> str:
    return ", ".join(sorted(arguments)) or "none"


def _dispatch_action_result(
    page: Any, request: HttpRequest, action_name: str, result: Any
) -> HttpResponseBase:
    debug_record_result(request, result)
    with debug_operation(request, "response preparation"):
        if isinstance(result, HttpResponseBase):
            return ensure_action_response_headers(result)
        if isinstance(result, ActionResult):
            return to_action_http_response(result, request=request)
        if isinstance(result, str):
            return to_action_http_response(ActionResult(html=result), request=request)
        if isinstance(result, dict):
            block_name = get_target_name(request) or action_name
            html = page.render_block(
                request=request,
                block_name=block_name,
                context_updates=result,
            )
            return to_action_http_response(ActionResult(html=html), request=request)
        if (
            is_action_item(result)
            or is_action_item_iterable(result)
            or is_action_item_async_iterable(result)
        ):
            return to_action_http_response(result, request=request)

    raise DispatchError(f"Unsupported action return type: {type(result).__name__}")


def _extract_action_kwargs(request: HttpRequest) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}

    raw_kwargs = request.META.get(DATA_HEADER, "")
    if raw_kwargs:
        try:
            payload = json.loads(raw_kwargs)
            if isinstance(payload, dict):
                kwargs.update(payload)
        except json.JSONDecodeError:
            pass

    for key, values in request.GET.lists():
        if key == "_action":
            continue
        if key not in kwargs:
            kwargs[key] = values[-1] if values else ""

    request_method = request.method
    method = request_method if isinstance(request_method, str) else "GET"
    if method.upper() != "GET":
        for key, values in request.POST.lists():
            if key == "_action":
                continue
            if key not in kwargs:
                kwargs[key] = values[-1] if values else ""

    return kwargs


def _to_full_response(page: Any, request: HttpRequest, result: Any) -> HttpResponseBase:
    with debug_operation(request, "response preparation"):
        if isinstance(result, HttpResponseBase):
            return result
        if isinstance(result, str):
            return HttpResponse(result.encode())
        if result is _NO_PAGE_RESULT or isinstance(result, dict):
            context_updates = result if isinstance(result, dict) else None
            if hasattr(page, "_build_context") and hasattr(
                page, "_render_template_name"
            ):
                context = page._build_context(request, context_updates)
                template_name = page.get_template_name()
                render_event = debug_record_render(
                    request, kind="full page", template=template_name
                )
                with debug_operation(request, "render", render_event):
                    html = page._render_template_name(
                        template_name,
                        request=request,
                        context=context,
                    )
                debug_record_render_output(request, render_event, html, context)
            else:
                html = page.render(request=request, context_updates=context_updates)
            return HttpResponse(html.encode())
    raise DispatchError(
        f"Unsupported page handler return type: {type(result).__name__}"
    )
