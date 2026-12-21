# Template Tags

Load tags:

```django
{% load hyper_tags %}
```

Available tags:

- `{% hyper_csp_nonce %}`
- `{% hyper_preloads %}`
- `{% hyper_stylesheets %}`
- `{% hyper_head_scripts %}`
- `{% hyper_body_scripts %}`
- `{% hyper_custom_entry "admin" %}`

These read asset information from the current `page` object.

If `page` is missing from template context, HyperDjango raises `PageContextNotFoundError`.

## `hyper_csp_nonce`

Returns the current request CSP nonce when Django's CSP middleware has attached
one to `request._csp_nonce`. Lazy nonce values are materialized before testing
whether a nonce is available, including when this is the first nonce use in
the response.

HyperDjango's shipped base template uses it for the runtime scripts. Without
nonce middleware, the tag returns an empty string and emits no nonce attribute.

## `hyper_preloads`

Renders module preload tags collected from the current page and its inherited templates/layouts.

Source:

- `page.preload_imports`

## `hyper_stylesheets`

Renders stylesheet tags collected from Vite entry imports.

Source:

- `page.stylesheets`

Nonce behavior:

- if `request._csp_nonce` exists, the nonce is attached to the rendered tags
- the client captures the original document nonce when the runtime starts;
  explicit dynamic module loads use that value even after the original DOM
  script elements have been removed
- scripts activated from a full-document body response, and newly reconciled
  head scripts/styles, use the original document nonce only when their incoming
  nonce is explicitly authorized by that same-origin response's
  `Content-Security-Policy` header
- `script-src-elem` / `style-src-elem` take precedence over their respective
  `*-src` directives, then `default-src`; multiple enforcing policies must all
  permit that nonce wherever they constrain the element type
- missing or unmatched nonce attributes are not granted authorization.
  Cross-origin responses, report-only headers, and meta-only policies do not
  authorize nonce rebasing. Their incoming attributes remain subject to the
  browser's existing document policy

Use one request nonce consistently for scripts and styles. Render nonce-bearing
content before response headers are sent; first realizing a nonce inside an
already-started stream is too late to include it in the header. Do not cache
nonce-bearing markup across requests or render untrusted content as executable
HTML. Nonces do not authorize inline event-handler or style attributes.

Ordinary fragment swaps do not activate script bodies. Full-document responses
swapped into `body` with `inner` mode do; selected non-body fragments remain
inert. Prefer external entries or explicit `LoadJS` actions for dynamic behavior.

**Browser reporting limitation:** Chromium 151 emits `style-src-elem` reports
while `DOMParser` parses a detached document containing the response's different
style nonce, before rebasing and insertion. The resulting authorized styles
apply, but those reports remain visible; they are not suppressed. Chrome 159
did not emit them in the exercised real-Django navigation scenario. Validate
reporting against supported browsers before calling a rollout violation-free.

## `hyper_head_scripts`

Renders module scripts discovered from `entry.head.js` or `entry.head.ts`.

Source:

- `page.head_imports`

## `hyper_body_scripts`

Renders module scripts discovered from `entry.js` or `entry.ts`.

Source:

- `page.body_imports`

## `hyper_custom_entry "name"`

Looks for:

- `name.entry.js`
- `name.entry.ts`

If neither exists, HyperDjango raises `FileNotFoundError`.

Resolution order:

1. `name.entry.js`
2. `name.entry.ts`
