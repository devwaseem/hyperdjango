"""Native dispatch remains concurrent, cancellable, and protocol-compatible."""

import asyncio
import threading
from types import SimpleNamespace

import django
import pytest
from asgiref.sync import ThreadSensitiveContext, sync_to_async
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core import signals
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.test import AsyncRequestFactory, override_settings
from django.utils.decorators import method_decorator
from django.utils.functional import SimpleLazyObject
from hyperdjango import AsyncHyperView
from hyperdjango.actions import HTML, action
from hyperdjango.page import HyperPageTemplate, HyperView
from hyperdjango.runtime.dispatcher import (
    DispatchError,
    dispatch_page,
    dispatch_page_async,
)


@pytest.fixture(autouse=True)
def _ensure_settings():
    if not settings.configured:
        settings.configure(
            DEFAULT_CHARSET="utf-8",
            SECRET_KEY="test",
            ALLOWED_HOSTS=["*"],
        )
        django.setup()


@pytest.fixture
def renderable_page(monkeypatch, tmp_path):
    frontend_dir = tmp_path / "hyper"
    page_file = frontend_dir / "routes" / "native" / "+page.py"
    page_file.parent.mkdir(parents=True)
    page_file.write_text("# test")
    page_file.with_name("index.html").write_text(
        "Full:{% block update %}{{ base }}:{{ title }}:{{ lazy.value }}{% endblock %}"
    )
    page_file.with_name("preview.html").write_text(
        "Preview:{{ base }}:{{ title }}:{{ lazy.value }}"
    )
    monkeypatch.setattr("hyperdjango.page.get_frontend_dir", lambda: frontend_dir)

    class LazyValue:
        @property
        def value(self):
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()
            return "evaluated"

    class RenderContext:
        @classmethod
        def _get_file_path(cls):
            return str(page_file)

        def get_context(self, request):
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()
            return {"base": request.path, "title": "default", "lazy": LazyValue()}

    with override_settings(
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "DIRS": [frontend_dir],
                "APP_DIRS": True,
                "OPTIONS": {"context_processors": []},
            }
        ]
    ):
        yield RenderContext


@pytest.mark.parametrize("mode", ["default", "get", "action", "arender"])
def test_async_rendering_keeps_context_and_lazy_templates_off_loop(
    renderable_page, mode
):
    class Page(renderable_page, AsyncHyperView):
        @action(method="POST")
        async def update(self, request):
            return {"title": "action"}

    if mode == "get":
        async def get(self, request):
            return {"title": "get"}
        Page.get = get
    elif mode == "arender":
        async def get(self, request):
            return await self.arender(
                request=request,
                relative_template_name="preview.html",
                context_updates={"title": "arender"},
            )
        Page.get = get

    async def exercise():
        factory = AsyncRequestFactory()
        request = (
            factory.post("/native/", headers={"X-Hyper-Action": "update"})
            if mode == "action"
            else factory.get("/native/")
        )
        response = await Page.as_view()(request)
        assert response.status_code == 200
        if mode == "action":
            body = b"".join([chunk async for chunk in response.streaming_content])
            assert b"/native/:action:evaluated" in body
            assert b"Full:" not in body
            assert body.endswith(b"event: end\ndata: {}\n\n")
        else:
            prefix = "Preview" if mode == "arender" else "Full"
            title = mode if mode != "default" else "default"
            assert response.content == f"{prefix}:/native/:{title}:evaluated".encode()

    asyncio.run(exercise())


def test_async_dispatch_renders_context_without_get(renderable_page):
    class Page(renderable_page, HyperPageTemplate):
        pass

    async def exercise():
        response = await dispatch_page_async(
            Page(), AsyncRequestFactory().get("/fallback/")
        )
        assert response.content == b"Full:/fallback/:default:evaluated"

    asyncio.run(exercise())


@pytest.mark.parametrize("returns_awaitable", [False, True])
def test_async_dispatch_supports_sync_handlers_and_awaitable_results(returns_awaitable):
    async def exercise():
        loop = asyncio.get_running_loop()

        async def result():
            assert asyncio.get_running_loop() is loop
            return HttpResponse("awaited")

        class Page(HyperView):
            def get(self, request):
                with pytest.raises(RuntimeError, match="no running event loop"):
                    asyncio.get_running_loop()
                return result() if returns_awaitable else HttpResponse("sync")

        response = await dispatch_page_async(
            Page(), AsyncRequestFactory().get("/sync/")
        )
        assert response.content == (b"awaited" if returns_awaitable else b"sync")

    asyncio.run(exercise())


def test_async_action_parses_form_off_loop(monkeypatch):
    class Page(AsyncHyperView):
        @action(method="POST")
        async def echo(self, request, value):
            return HttpResponse(value)

    async def exercise():
        request = AsyncRequestFactory().post(
            "/actions/", {"value": "parsed"}, headers={"X-Hyper-Action": "echo"}
        )
        parse_form = request._load_post_and_files

        def checked_parse():
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()
            return parse_form()

        monkeypatch.setattr(request, "_load_post_and_files", checked_parse)
        response = await Page.as_view()(request)
        assert response.content == b"parsed"

    asyncio.run(exercise())


@pytest.mark.parametrize("native_async", [False, True])
@pytest.mark.parametrize("action_request", [False, True])
def test_streaming_http_responses_pass_through_without_consumption(
    native_async, action_request
):
    produced = []

    def chunks():
        produced.append("chunk")
        yield b"stream body"

    async def async_chunks():
        produced.append("chunk")
        yield b"stream body"

    response = StreamingHttpResponse(
        async_chunks() if native_async else chunks(),
        content_type="text/plain",
        status=202,
    )
    response["X-Stream"] = "preserved"

    class SyncPage(HyperView):
        def get(self, request):
            return response

        @action(method="GET")
        def stream(self, request):
            return response

    class AsyncPage(AsyncHyperView):
        async def get(self, request):
            return response

        @action(method="GET")
        async def stream(self, request):
            return response

    request = AsyncRequestFactory().get(
        "/stream/",
        headers={"X-Hyper-Action": "stream"} if action_request else {},
    )

    async def exercise():
        actual = await dispatch_page_async(AsyncPage(), request)
        assert actual is response
        assert produced == []
        return b"".join([chunk async for chunk in actual.streaming_content])

    if native_async:
        body = asyncio.run(exercise())
    else:
        actual = dispatch_page(SyncPage(), request)
        assert actual is response
        assert produced == []
        body = b"".join(actual.streaming_content)

    assert body == b"stream body"
    assert produced == ["chunk"]
    assert response.status_code == 202
    assert response["Content-Type"] == "text/plain"
    assert response["X-Stream"] == "preserved"


@pytest.mark.skipif(django.VERSION < (5, 1), reason="Async auth decorators require Django 5.1")
def test_async_dispatch_preserves_async_authentication_decorators():
    @method_decorator(login_required, name="dispatch")
    class Page(AsyncHyperView):
        async def get(self, request):
            return HttpResponse("authenticated")

    async def exercise():
        request = AsyncRequestFactory().get("/protected/")

        def sync_user():
            raise AssertionError("Authentication must use request.auser()")

        async def async_user():
            await asyncio.sleep(0)
            return SimpleNamespace(is_authenticated=True)

        request.user = SimpleLazyObject(sync_user)
        request.auser = async_user
        response = await Page.as_view()(request)
        assert response.status_code == 200
        assert response.content == b"authenticated"

    asyncio.run(exercise())


def test_async_view_does_not_wait_for_the_sync_worker() -> None:
    class Page(AsyncHyperView):
        async def get(self, request):
            return HttpResponse("native")

    async def exercise():
        loop = asyncio.get_running_loop()
        started = asyncio.Event()
        release = threading.Event()

        def occupy_worker():
            loop.call_soon_threadsafe(started.set)
            assert release.wait(5)

        async with ThreadSensitiveContext():
            worker = asyncio.create_task(sync_to_async(occupy_worker)())
            try:
                await asyncio.wait_for(started.wait(), timeout=2)
                response = await asyncio.wait_for(
                    Page.as_view()(AsyncRequestFactory().get("/native/")), timeout=1
                )
                assert response.content == b"native"
            finally:
                release.set()
                await worker

    asyncio.run(exercise())


@pytest.mark.parametrize("result", ["native body", None])
def test_async_page_response_contract(result) -> None:
    class Page(AsyncHyperView):
        async def get(self, request):
            return result

    async def exercise():
        view = Page.as_view()
        request = AsyncRequestFactory().get("/native/")
        if result is None:
            with pytest.raises(DispatchError, match="Unsupported"):
                await view(request)
        else:
            assert (await view(request)).content == b"native body"

    asyncio.run(exercise())


def test_async_actions_overlap_and_cancel_on_the_request_loop() -> None:
    async def exercise():
        loop = asyncio.get_running_loop()
        arrived = asyncio.Event()
        cancelled = asyncio.Event()
        blocked = asyncio.Event()
        calls = []

        class Page(AsyncHyperView):
            @action(method="POST")
            async def rendezvous(self, request, value):
                assert asyncio.get_running_loop() is loop
                calls.append(value)
                if len(calls) == 2:
                    arrived.set()
                await arrived.wait()
                return HttpResponse(value)

            @action(method="POST")
            async def wait(self, request):
                blocked.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()

        view = Page.as_view()
        factory = AsyncRequestFactory()

        def request(name, data=None):
            return factory.post(
                "/actions/", data or {}, headers={"X-Hyper-Action": name}
            )

        async with ThreadSensitiveContext():
            responses = await asyncio.wait_for(
                asyncio.gather(
                    view(request("rendezvous", {"value": "one"})),
                    view(request("rendezvous", {"value": "two"})),
                ),
                timeout=2,
            )
            assert [response.content for response in responses] == [b"one", b"two"]
            task = asyncio.create_task(view(request("wait")))
            await asyncio.wait_for(blocked.wait(), timeout=2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert cancelled.is_set()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("headers", "method", "status", "text"),
    [
        ({"X-Hyper-Action": "echo"}, "get", 405, b"requires POST"),
        ({"X-Hyper-Action": "echo"}, "post", 400, b"Invalid arguments"),
        (
            {"X-Hyper-Action": "echo", "X-Hyper-Switch-Depth": "bad"},
            "post",
            400,
            b"Invalid Hyper action switch depth",
        ),
        (
            {"X-Hyper-Action": "echo", "X-Hyper-Switch-Depth": "-1"},
            "post",
            400,
            b"Invalid Hyper action switch depth",
        ),
        (
            {"X-Hyper-Action": "echo", "X-Hyper-Switch-Depth": "5"},
            "post",
            409,
            b"depth limit exceeded",
        ),
        (
            {"X-Hyper-Action": "absent", "X-Hyper-Switch-Depth": "1"},
            "post",
            404,
            b"not found",
        ),
    ],
)
@override_settings(HYPER_SWITCH_ACTION_MAX_DEPTH=4)
def test_async_actions_preserve_protocol_rejections(headers, method, status, text):
    class Page(AsyncHyperView):
        @action(method="POST")
        async def echo(self, request, value):
            raise AssertionError("Rejected action must not run")

    async def exercise():
        request = getattr(AsyncRequestFactory(), method)("/actions/", headers=headers)
        response = await Page.as_view()(request)
        assert response.status_code == status
        assert "no-store" in response["Cache-Control"]
        assert b"X-Hyper-Action" in response["Vary"].encode()
        body = b"".join([chunk async for chunk in response.streaming_content])
        assert text in body

    asyncio.run(exercise())


def test_async_action_arguments_keep_route_precedence_and_legacy_sync_support():
    class Page(AsyncHyperView):
        @action(method="POST")
        async def echo(self, request, value, extra):
            return HttpResponse(f"{value}:{extra}")

        @action(method="POST")
        def legacy(self, request):
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()
            return "legacy"

    async def exercise():
        view = Page.as_view()
        factory = AsyncRequestFactory()
        response = await view(
            factory.post(
                "/actions/?value=query&extra=query",
                {"value": "form", "extra": "form"},
                headers={
                    "X-Hyper-Action": "echo",
                    "X-Hyper-Data": '{"value":"header","extra":"header"}',
                },
            ),
            value="route",
        )
        assert response.content == b"route:header"
        response = await view(
            factory.post("/actions/", headers={"X-Hyper-Action": "legacy"})
        )
        assert b"legacy" in b"".join(
            [chunk async for chunk in response.streaming_content]
        )
        with pytest.raises(DispatchError, match="not found"):
            await view(factory.post("/actions/", headers={"X-Hyper-Action": "absent"}))
        with pytest.raises(DispatchError, match="Method TRACE not allowed"):
            await view(factory.generic("TRACE", "/actions/"))

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("error", "status", "message"),
    [
        (PermissionDenied, 403, b"Forbidden"),
        (Http404, 404, b"Not found"),
        (RuntimeError, 500, b"Internal server error"),
    ],
)
def test_async_action_errors_keep_status_and_private_failures(error, status, message):
    failures = []

    def notified(sender, request, **kwargs):
        failures.append(request.path)

    class Page(AsyncHyperView):
        @action(method="POST")
        async def fail(self, request):
            raise error("private-failure-detail" if status == 500 else "")

    async def exercise():
        request = AsyncRequestFactory().post(
            "/actions/", headers={"X-Hyper-Action": "fail"}
        )
        response = await Page.as_view()(request)
        assert response.status_code == status
        body = b"".join([chunk async for chunk in response.streaming_content])
        assert message in body
        assert b"private-failure-detail" not in body

    signals.got_request_exception.connect(notified, weak=False)
    try:
        asyncio.run(exercise())
    finally:
        signals.got_request_exception.disconnect(notified)
    assert failures == (["/actions/"] if status == 500 else [])


@pytest.mark.parametrize("cancel", [False, True])
def test_async_action_streams_remain_lazy_ordered_and_cancellable(cancel):
    async def exercise():
        loop = asyncio.get_running_loop()
        paused = asyncio.Event()
        release = asyncio.Event()
        closed = asyncio.Event()
        produced = []

        class Page(AsyncHyperView):
            @action(method="GET")
            async def stream(self, request):
                try:
                    assert asyncio.get_running_loop() is loop
                    produced.append("first")
                    yield HTML("first")
                    paused.set()
                    await release.wait()
                    produced.append("second")
                    yield HTML("second")
                finally:
                    closed.set()

        response = await Page.as_view()(
            AsyncRequestFactory().get("/actions/", headers={"X-Hyper-Action": "stream"})
        )
        assert isinstance(response, StreamingHttpResponse)
        assert response.is_async
        assert produced == []
        chunks = []

        async def consume():
            async for chunk in response.streaming_content:
                chunks.append(chunk)

        task = asyncio.create_task(consume())
        try:
            await asyncio.wait_for(paused.wait(), timeout=2)
            assert produced == ["first"]
            if cancel:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                release.set()
                await asyncio.wait_for(task, timeout=2)
                body = b"".join(chunks)
                assert body.index(b"first") < body.index(b"second")
                assert body.endswith(b"event: end\ndata: {}\n\n")
            assert closed.is_set()
        finally:
            release.set()
            if not task.done():
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task

    asyncio.run(exercise())
