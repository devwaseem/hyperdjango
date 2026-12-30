# Changelog

All notable changes to this project will be documented in this file.

## Unreleased

## 0.47.0 - 2026-12-30

- Add `AsyncHyperView` with a default async GET and awaited `arender()` API,
  preserving existing synchronous `HyperView` pages. Its async dispatch also
  preserves Django's async-aware method decorators.
- Dispatch async handlers and actions natively on the request loop, preserving
  concurrency, cancellation, lazy async streams, and the existing action protocol.
- Keep synchronous handlers, form parsing, context construction, and full-page or
  action-block template rendering in a thread-sensitive worker.
- Preserve Django streaming responses returned by page handlers and actions
  without consuming their content during dispatch.

## 0.46.0 - 2026-12-23

- Add optional build-backed SHA-384 Subresource Integrity for framework,
  Vite, stylesheet, preload, action-module, and inspector assets, with a
  private manifest built after static postprocessing by `hyper_integrity`.
- Fail closed on invalid configured production metadata. Emit one
  nonce-authorized module-integrity map before module loading, preserving
  existing nonce behavior and direct SRI on older browsers.
- Preserve integrity through dynamic loading and head reconciliation. Use a
  full requested GET for successful cross-release navigation, but retain the
  current document and drafts on failed responses. Keep query-bearing action
  URLs compatible with their build metadata.
- Document immutable asset delivery, CORS, and the lack of transitive module
  protection in browsers without native import-map integrity or in workers.
- Update the website's scoped SVGO dependencies to patched `css-what` and
  `domutils` releases while retaining its existing selector API. Keep the
  security gates unchanged.

## 0.45.2 - 2026-12-22

- Preserve focus on native date and other non-text inputs without attempting
  unsupported text selection or interrupting the remaining action response.
  Text inputs and textareas retain their existing cursor behavior.

## 0.45.1 - 2026-12-21

- Realize Django's lazy request nonce before rendering framework runtime and
  module tags, so their nonce matches the response's CSP header.
- Preserve the original document nonce across navigation, form, action, and
  streamed responses. Rebase only script/style nonces explicitly authorized
  by the same-origin response's enforcing CSP, respecting effective directives
  and multiple policies. Unmarked or unmatched scripts no longer inherit a
  nonce automatically; ordinary fragment scripts remain inert.
- Keep explicit dynamic module loading independent of replacement DOM nonce
  attributes. Document Chromium 151's separate detached-parser style reports;
  successful nonce rebasing does not imply violation-free reporting in that browser.
- Refresh the locked Django and documentation-website Vite dependencies to
  patched versions without weakening the existing security checks.
- Synchronize the WSGI heartbeat regression with its producer rather than
  assuming worker startup always completes before the first heartbeat.

## 0.45.0 - 2026-10-15

- Made enhanced links and GET forms participate in browser Navigation API
  transitions when available, while Back and Forward now re-fetch with
  `cache: "no-store"` and morph full-page bodies instead of replacing them.
- Kept `init_signals` values from leaking through `hyper:signals` and overwriting
  client values that were already present.
- Kept the persistent Request Inspector synchronized with `hyper-nav` by selecting
  the destination page trace after a visit, without letting ordinary action traces
  replace an explicitly selected trace.
- Renamed every JavaScript-style Hyper browser event to a colon-separated
  namespace, including `hyper:request:before`, `hyper:request:after`,
  `hyper:stream:event`, `hyper:upload:progress`, and `hyper:action:switch`.

## 0.44.0 - 2026-10-12

- Added an Agent Skills-compatible HyperDjango guide, one-command and scaffold
  installation, an AI quickstart, prompt-based convention evaluations, and a
  concise `/llms.txt` index with the full corpus moved to `/llms-full.txt`.
- Reworked the README into a standalone installation, architecture, development,
  and production guide, and completed the scaffold command reference.
- Validated assembled action arguments against the bound method before invocation.
  Missing or unexpected names now return an actionable `400` response instead
  of an opaque `500`, while exceptions raised inside a valid action remain
  application failures.

## 0.43.0 - 2026-10-06

- Flattened generated production asset filenames and limited scaffolded Django
  staticfiles configuration to `dist/assets/`. Public URLs no longer expose the
  frontend source tree, and `.vite/manifest.json` remains server-side.
- Added full-document head reconciliation, explicit morph/replace strategies,
  `hyper-preserve` islands, `hyper-select` navigation, action-driven viewport
  loading, hidden-tab suspension for resumable GET streams, and non-destructive
  Alpine signal initialization.

## 0.42.6 - 2026-09-24

- Stopped `hyperdjango/base.html` from referencing the Django Debug Toolbar
  bridge unless `HYPER_DEBUG_TOOLBAR` is enabled. Disabled production pages no
  longer request the debug-only asset, while enabled pages retain CSP nonces,
  script ordering, and the toolbar state handling introduced in 0.42.5.

## 0.42.5 - 2026-09-24

- Preserved the developer's Django Debug Toolbar visibility choice across
  body-targeted Hyper actions. Append and prepend swaps no longer force the
  toolbar open, full-body replacements restore it only when it was previously
  visible, and streamed HyperDjango panel refreshes continue unchanged.

## 0.42.4 - 2026-09-22

- Emitted Django's `got_request_exception` signal for unexpected synchronous
  and asynchronous action failures while the original exception context is
  active. Standard Django exception integrations can now capture these errors
  without changing HyperDjango's existing logged HTTP 500 action response.

## 0.42.3 - 2026-08-31

- Fixed development asset URLs when Vite selects a port other than 5173.
  Vite-backed module tags now resolve the runtime server URL when rendered
  instead of freezing the configured fallback during page-class import.

## 0.42.2 - 2026-08-29

- Made `hyper_runserver` start Django on port 8000 by default and advance to the
  next available port when 8000 is occupied.

## 0.42.1 - 2026-08-17

- Refreshed the locked development and website dependencies to patched Django and
  nanoid releases so the release security scan is clean at HIGH and CRITICAL severity.

## 0.42.0 - 2026-08-17

- Added configurable SSE comment heartbeats for idle generator action streams. Sync and
  async responses now emit `: heartbeat` every 15 seconds by default without dispatching
  application events or advancing resume checkpoints; set
  `HYPER_SSE_HEARTBEAT_INTERVAL` to another number of seconds, or `0` to disable them.

## 0.41.1 - 2026-08-13

- Kept `hyper_runserver` alive across Django reloads when an environment sync
  makes its custom management-command module briefly unavailable; reload children
  now enter through Django's standard `runserver` command while the stable parent
  continues supervising Vite and prefixing Django output.

## 0.41.0 - 2026-08-12

- Cleared unpinned Request Inspector traces on full browser refresh while preserving pinned traces; documented that both traces and pins otherwise live only in Django process memory.
- Kept the currently selected Request Inspector trace stable when newer traces arrive;
  incoming traces now update the request tape without stealing the detail view.
- Restored the collapsed Request Inspector launcher position only after its isolated
  stylesheet and fonts finish loading, preventing refresh-time left/right jumps caused
  by measuring an unstyled launcher.
- Added an opt-in `RequestInspectorAccessLogFilter` for suppressing only the Request
  Inspector's internal `django.server` access logs while preserving ordinary page and
  action request logs and leaving Django logging unchanged by default.
- Changed SSE retry selection to a client-only, method-aware policy: GET actions retry
  by default, POST actions do not, and an explicit per-call `retry` boolean overrides
  either default. Removed `retry` from `@action`, action metadata, and the
  `SwitchAction` wire payload; switched destinations now recompute their default from
  their own method instead of inheriting source policy.
- Replaced automatic numeric event IDs and server replay-and-skip behavior with explicit
  named GET-stream checkpoints. Actions can yield `Checkpoint(name)`, producing the
  control-only marker `event: checkpoint` with ID
  `<request-id>:checkpoint:<name>`, and use
  `get_resume_checkpoint(request, allowed=...)` to skip completed stages on a new retry
  request. Invalid, stale, cross-request, unknown, and non-GET cursors safely restart.

## 0.40.1 - 2026-08-12

- Prevented refresh-time Request Inspector flashes by concealing the outgoing toolbar during unload/page-hide, waiting for its independent fonts before reveal, and restoring a persisted open drawer without replaying its entrance animation.

## 0.40.0 - 2026-08-12

- Added `HYPER_DEBUG_TOOLBAR_CONFIG["RECORD_PAGE_REQUESTS"]`; set it to `False` to keep the standalone inspector available on HTML pages while recording only Hyper action requests.
- Kept the standalone inspector fully hidden until `DOMContentLoaded`, its stylesheet, and its initial trace state are ready, preventing refresh-time flashes and layout jumps.
- Excluded Django Debug Toolbar's internal `djdt` endpoints from standalone inspector capture and injection so history polling does not create recursive HyperDjango traces or request-log links.

## 0.39.0 - 2026-08-11

- Added the terminal `SwitchAction` typed item for coordinated command-to-query handoffs: a non-retried short command can transfer its request lane and uninterrupted loading lifecycle to a separately identified, retryable read-only action without navigation or inherited SSE resume state.
- Added fluent `action.switch_to(...)` construction with Python-signature validation and decorator-derived action name, HTTP method, and retry policy. Added `action.at(route, route_kwargs=..., query=...).switch_to(...)` for ownership-checked cross-endpoint handoffs resolved through Django URL names without raw URLs.
- Added same-origin switch URL validation, structured malformed-payload errors, configurable switch-depth loop protection, `hyper:action:switch` lifecycle metadata, Request Inspector chain correlation, Python/browser coverage, and an interrupted-watcher example.
- Added a live `SwitchAction` demonstration to the website showing a `POST retry:false` command handing its loading lane to a retryable read-only `GET` watcher. The watcher deliberately disconnects so the page and its Playwright coverage prove that the mutation executes once, the watcher reconnects with its own request ID and `Last-Event-ID`, and loading remains continuous through the handoff.

## 0.38.1 - 2026-08-11

- Fixed the standalone request inspector scrolling long pages to the bottom while rendering its tab strip or restoring an open drawer after refresh.
- Prevented the standalone request inspector from flashing briefly during page refresh by revealing it only after the page and initial inspector state are ready.

## 0.38.0

- Added `hyper_runserver`, a single Django development command that supervises Django and Vite, preserves Django autoreloading, automatically assigns a free Vite port, accepts normal `runserver` host/port arguments, and supports automatic Django port selection.
- Added unified development output with a compact URL/readiness banner, `[django]` and `[vite]` log prefixes, preserved ANSI colors, package-manager detection, Vite readiness checks, coordinated process shutdown, and actionable startup failures.
- Added `hyper_runserver` options for fixed or public Vite hosts and ports, Bun/pnpm/Yarn/npm selection, browser opening, verbose Vite output, and Django-only operation.
- Added Django system checks for route compilation, frontend configuration, colocated Vite entries, and missing or stale production manifests.
- Updated new scaffolds and the bundled example projects to Vite 8, and documented its Node.js `>=20.19` requirement.
- Updated the website Docker and publishing workflow to build from the repository context and install the local HyperDjango package without relying on an editable parent-directory dependency in the deployed image.
- Corrected the client runtime reference to reflect that `_action` is accepted from POST form data but intentionally ignored in GET query strings.
- Added a standalone HyperDjango Request Inspector with independent assets, bounded request history, route/action/output inspection, execution and SSE waterfalls, sanitized request/response data, exception tracebacks, and final sync/async stream metadata.
- Expanded the inspector with actual browser swap outcomes, exact DOM locating, explicit added/removed/changed diffs, per-item SSE content and pacing, SQL/N+1 diagnostics, request-scoped logs, payload costs, action replay, contextual copy controls, and per-trace pinning alongside pause, clear, search, and filters.
- Added contract and stream-health diagnostics, Python/template source navigation, SSE retry, stall, cancellation, terminal-event and target-outcome analysis, responsive bottom-drawer/fullscreen layouts, and a simplified eight-tab information architecture.
- Added a dedicated file-route inspector with URL-to-directory resolution, page/template/layout sources, HTTP handlers, route action inventory, Vite entry files, resolved assets, and current-document load status; the Overview now shows the human route identity instead of its generated class name.
- Made `HYPER_DEBUG_TOOLBAR` the authoritative inspector enablement switch independently of Django's `DEBUG` setting, while retaining `DEBUG`-guarded setup as the recommended development convention.
- Enabled the Request Inspector on the HyperDjango website as a live demonstration and added eight Playwright scenarios covering the complete toolbar, real actions, exceptions, completed SSE streams, DOM outcomes, controls, independent assets, and responsive layouts with `DEBUG=False`.
- Added the standalone and Django Debug Toolbar guides to the website documentation registry and generated `/llms.txt` corpus.
- Updated the Django Debug Toolbar panel after SSE iteration completes so sync and async generator actions report their yielded item types and sanitized metadata without being consumed early.
- Made interrupted SSE action streams reconnect with bounded exponential backoff, `retry:` support, event IDs, and `Last-Event-ID` resume semantics.
- Added per-action `retry: false` and global `sseRetry: false` options for disabling automatic SSE reconnect attempts.
- Added native browser connectivity state, network lifecycle events, declarative online/offline class toggles, and offline-aware SSE reconnection.
- Fixed SSE parsing for CRLF and CR line endings in addition to LF.

### Project upgrade notes

- Existing projects are not rewritten automatically by `hyper_scaffold`. Update the project's `package.json` to use `"vite": "^8.0.0"`, use Node.js `>=20.19` (or `>=22.12`), and regenerate the package-manager lockfile before committing the upgrade. For npm projects, run `npm install` and verify `npm run build`.
- Replace separate Django and Vite development terminals with `python manage.py hyper_runserver`. Keep a project-local `package.json` with a `dev` script that starts Vite. Existing `runserver` addresses remain valid, including `0.0.0.0:8000`; use `--vite-public-host` when browsers must reach Vite through a different LAN, container, or remote-development hostname.
- Existing fixed `HYPER_VITE_DEV_SERVER_URL` settings may remain for developers who still use Django's ordinary `runserver`. While `hyper_runserver` is active, it temporarily supplies its selected Vite URL to the Django process and restores the previous environment afterward. Use `--vite-port` and `--vite-public-host` when a managed development server needs stable or externally reachable Vite coordinates.
- Do not use `?_action=...` links to invoke actions. Call actions through HyperDjango's client runtime, which sends `X-Hyper-Action`, or submit `_action` in POST form data. Ordinary GET query strings now always remain page-navigation state.
- Resolve new `hyperdjango.*` system-check errors instead of silencing them by default. Development projects should have a valid Vite configuration and colocated entries; production images should run `npm run build` before Django checks so `HYPER_VITE_OUTPUT_DIR/.vite/manifest.json` exists and is newer than its source entries.
- Monorepos that install HyperDjango through a local path dependency must use the repository root as the Docker build context and copy the HyperDjango package metadata and source before `uv sync`. Projects installing a published HyperDjango release from PyPI do not need this Docker change.
- `HYPER_DEBUG_TOOLBAR=True` now enables the standalone inspector regardless of `DEBUG`. Existing `if DEBUG:` configuration remains valid and recommended; deployments that set the toolbar flag outside that condition should review access to traces and debugging controls.
- No Alpine or morphing migration is required. HyperDjango remains usable without Alpine, continues to prefer Alpine Morph when Alpine is available, and retains morphdom as the framework-independent fallback.

#### Adopting the HyperDjango Request Inspector

The inspector is optional and has no external runtime dependency. Existing projects
that do not enable it require no changes. To add it, register the app and place its
middleware near the start of the middleware list so it surrounds HyperDjango dispatch:

```python
INSTALLED_APPS += ["hyperdjango.integrations.devtools"]

MIDDLEWARE = [
    "hyperdjango.integrations.devtools.middleware.HyperDjangoDebugToolbarMiddleware",
    *MIDDLEWARE,
]

HYPER_DEBUG_TOOLBAR = True
HYPER_DEBUG_TOOLBAR_CONFIG = {
    "MAX_HISTORY": 50,
    "URL_PREFIX": "__hyperdebug__",
}
```

If the project uses `GZipMiddleware`, place the inspector middleware immediately after
it so toolbar injection occurs before compression. Mount the inspector endpoints before
HyperDjango's broad file routes, and keep the mounted prefix synchronized with
`HYPER_DEBUG_TOOLBAR_CONFIG["URL_PREFIX"]`:

```python
from django.urls import include, path
from hyperdjango.urls import include_routes

urlpatterns = [
    path(
        "__hyperdebug__/",
        include("hyperdjango.integrations.devtools.urls"),
    ),
    *include_routes(),
]
```

`HYPER_DEBUG_TOOLBAR` is the authoritative switch and is intentionally independent of
Django's `DEBUG` setting. Most projects should wrap the app, middleware, setting, and
URLs in their existing `if DEBUG:` development configuration. Projects enabling it
with `DEBUG=False` must serve HyperDjango's packaged static assets through their normal
production static-file pipeline and should explicitly control who can access sanitized
request metadata, SQL, exception details, replay, pause, pin, and clear controls.

The toolbar keeps a bounded, process-local history. Configure `MAX_HISTORY` for the
expected development workload, and remember that histories are not shared between
workers and disappear on process restart. Do not enable both the standalone inspector
and HyperDjango's optional Django Debug Toolbar panel unless both interfaces are
intentionally required.

## 0.37.0
- Breaking: HyperDjango no longer dispatches actions from the `_action` query parameter on GET requests. Actions should be invoked through the `X-Hyper-Action` header used by HyperDjango's client runtime, or through POST form data.
- Added an optional first-class Django Debug Toolbar panel with request-local route, action, render, result, exception, and timing diagnostics; sensitive action values are redacted and streaming generators are not consumed for inspection.
- Added Django Debug Toolbar configuration checks and full-body navigation refresh support, with documented `UPDATE_ON_FETCH`, middleware, panel, and URL setup.
- Kept `hyper-loading` active until response bodies are parsed and caller response handling finishes, including awaited swap lifecycles through settle completion for actions, visits, SSE events, and plain navigation forms.

## 0.36.0
- Emit history events in both window and document
## 0.35.0
- Added CSP nonce support for HyperDjango's shipped runtime scripts.
- Added the `{% hyper_csp_nonce %}` template tag for reading Django's request CSP nonce.
- Propagated the active page nonce to dynamically inserted module scripts and scripts activated from partial HTML.

## 0.34.0
- Activated newly inserted inline and external body scripts during full-document history restores while avoiding duplicate execution for scripts already present before the swap.
- Added `hyper:history:restore:before` and `hyper:history:restore:after` events around Back/Forward restoration.
- Made Back/Forward restoration default to `body` when `hyper-pop-target` is omitted from the page.
- Added a dedicated History guide documenting URL restoration, pop targets, full-document swaps, body script activation, and restore lifecycle events.

## 0.33.0
- Fixed browser back/forward restoration after `History(...)` updates by safely handling full-document responses during body swaps.
- Added a `/history-demo/` example that exercises `History(push_url=...)` and browser Back restoration.

## 0.31.0
- Fixed SSE streaming for async action generators so yielded events flush incrementally with pauses preserved on both sync and async request paths.

## 0.30.0
- Removed the `replace` flag from `Redirect` so redirect actions always perform a normal browser navigation and use a single SSE payload shape.

## 0.29.0
- Fixed HyperView dispatch so Django class-based view setup runs correctly for sync and async handlers, restoring `self.request` for mixins and keeping async `get(...)` / `post(...)` support working.

## 0.27.0
- Fixed async `HyperView` routing so `async def get(...)` and `async def post(...)` work without Django trying to await a plain `HttpResponse`.
- Fixed async `@action` support for both awaited return values and async generators that stream SSE updates.
- Fixed SSE behavior under ASGI/Uvicorn by streaming through async iterators when available.
- Updated the example app and website routes to exercise async handlers and async streaming directly.

## 0.26.0
- Added async page handler support so `async def get(...)`, `async def post(...)`, and other async HTTP method handlers work through the normal `dispatch` path.
- Added async action support so `async def` `@action` methods are awaited correctly.
- Fixed SSE streaming under ASGI by using async streaming responses where appropriate, preventing production buffering behavior with Uvicorn.
- Added async iterable support for streamed action responses.
- Updated examples and the website to exercise async handlers and async streaming actions directly.

## 0.25.0
- Restructured documentation into a comprehensive reference guide with exhaustive parameter and functionality details.
- Added explicit reference pages for Actions, Client Runtime, HTML Loading APIs, Asset Resolver, SSE Payloads, and Exceptions.
- Refined runtime events and shortcuts (`render_template_page`, `render_template_block`) documentation.
- Completed removal of route-local `layout.py` support by cleaning up unused internal routing helper functions.

## 0.24.0
- Renamed the request data header from `X-Hyper-Signals` to `X-Hyper-Data` and removed the old fallback.
- Clarified and updated the docs around request/action data flow, signals, and the current core vs Alpine integration split.

## 0.23.0

- Added `default_app_config`.

## 0.22.0

- Added `hyper-loading-class` and `hyper-loading-remove-class` for htmx-style class toggling during active requests.
- Reused the existing loading identifiers (`hyper-loading`, `hyper-loading-key`, `hyper-loading-action`) as the scope controls for loading class toggles.
- Removed the root `<html hyper-loading>` marker so request activity no longer mutates the document element with that attribute.
- Renamed the preferred transition naming attribute to `hyper-view-transition-name` while keeping `hyper-view-name` as a backward-compatible alias.
- Updated docs and examples to reflect the new loading class behavior and the preferred view-transition attribute name.

## 0.21.0

- Added automatic target inference for `HTML(...)` patches from the root element id in returned HTML when no explicit target is provided.
- Explicit server `target` still takes priority over inferred ids.
- Changed the default `HTML(...)` swap mode to `outer` so returned fragments replace their root target by default.

## 0.20.0

- Removed `OOB` from the action/runtime model and simplified multi-region updates to use multiple targeted `HTML(...)` and `Delete(...)` items.
- Removed `oob` from `action_response(...)` and deleted old runtime support for `patch_oob` events.
- Shifted action UI control fully to the server for normal action calls: targets, swaps, transitions, focus, history, and related patch behavior now come from server-returned items.
- Narrowed `$action(...)` to request concerns such as `data`, `form`, `method`, `url`, `sync`, `key`, and `onUploadProgress`.
- Added `Event(name=..., payload={...}, target=None)` as a first-class typed action item for dispatching browser events, defaulting to `window` when no target selector is provided.
- Split Alpine support out of core into `hyper-alpine.js`; core `hyper.js` is now Alpine-agnostic while the Alpine bridge auto-detects Alpine and installs `$action` plus signal patching.
- Moved `Signal` and `Signals` to `hyperdjango.integrations.alpine.actions` while keeping compatibility imports from `hyperdjango.actions`.
- Changed core signal handling so framework-agnostic integrations should use `hyper:stream:event`, while `hyper:signals` is emitted by the Alpine bridge only.
- Removed public `ErrorMessage` from the action API and kept exception-to-error-event conversion as internal runtime behavior.
- Prefer Alpine Morph for HTML patch morphing when Alpine is present, with `morphdom` retained as the non-Alpine fallback.
- Fixed frontend autoreload registration by connecting the watcher at module import time instead of `AppConfig.ready()`.
- Updated scaffold output, examples, and docs to reflect the Alpine integration split, the `title` context pattern, and the renamed multi-patch workflow guide.

## 0.19.0

- Logged Hyper action exceptions through Django's request logger before converting them into SSE error responses.
- Preserved structured action error handling for the client while making `runserver` output visible again for `PermissionDenied`, `Http404`, and unexpected action exceptions.

## 0.18.0

- Added `Delete(target=...)` as a first-class typed action item for removal flows.
- Compiled `Delete(...)` into the existing `patch_html` transport with `swap: "delete"` behind the scenes.
- Updated the todo example to use `Delete(...)` instead of `swap="delete"`.
- Updated docs to recommend `Delete(...)` and the explicit single-patch `OOB(...)` form in the typed action item model.

## 0.17.0

- Added `Actions(...)` as a common typed wrapper for returning multiple action items without spelling out large union list annotations.
- Changed action failure handling to prefer exceptions for `403`, `404`, and `500` instead of `action_response(status=...)`.
- Converted action exceptions like `PermissionDenied` and `Http404` into structured SSE error events.
- Merged structured action error payloads into `hyper:request:error`, including a `message` field when available.
- Added a new `/error-demo` example showing how to catch `hyper:request:error` and turn server-generated failures into UI toasts and inline error states.

## 0.16.0

- Refined typed OOB patches so `OOB` now represents a single explicit patch item (`content`, `target`, `swap`) instead of a wrapped payload batch.
- Kept `action_response(oob=...)` compatibility by compiling legacy selector-keyed OOB payloads into multiple single-patch `OOB(...)` items.
- Fixed the profile example action signature so form POST fields passed through action kwargs no longer conflict with the handler.

## 0.15.1

- Refined typed OOB patches so `OOB` now represents a single explicit patch item (`content`, `target`, `swap`) instead of a wrapped payload batch.
- Kept `action_response(oob=...)` compatibility by compiling legacy selector-keyed OOB payloads into multiple single-patch `OOB(...)` items.
- Fixed the profile example action signature so form POST fields passed through action kwargs no longer conflict with the handler.

## 0.15.0

- Switched action responses to SSE-framed event streams, including one-shot actions.
- Added typed action items such as `Signal`, `Signals`, `HTML`, `Toast`, `OOB`, `Redirect`, `History`, and `LoadJS`.
- Added generator-based action streaming support for incremental live updates from the server.
- Updated the runtime to parse and apply streamed action events like `patch_signals`, `patch_html`, `toast`, `patch_oob`, `redirect`, `history`, `load_js`, and `end`.
- Added a new `/sse-demo` example showing a long-running streamed action with live progress and appended server log updates.
- Updated examples, scaffold output, and primary docs to prefer typed action items over monolithic `action_response(...)` payloads.

## 0.14.1

- Fixed action upload progress wiring so `$action(..., { onUploadProgress })` correctly switches to the XHR upload path.
- Fixed the upload progress example so both `window.action(...)` and Alpine `$action(...)` show live progress updates.

## 0.14.0

- Added upload progress support for `$action(...)` via the `onUploadProgress` option.
- Added the `hyper:upload:progress` browser event for building upload progress UIs.
- Documented how to correlate upload progress using request `key` and `id`.

## 0.13.1

- Fixed non-form `POST` actions to send a URL-encoded request body with `_action`.
- Kept form-backed actions using real `FormData` uploads.
- Improved action dispatch reliability for imperative `POST` calls.
