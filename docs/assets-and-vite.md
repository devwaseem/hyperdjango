# Assets and Vite

HyperDjango is built around automatic asset discovery.

Pages, layouts, and template packages can load nearby Vite entries without hand-wiring script tags for every feature.

## Core Settings

```python
HYPER_FRONTEND_DIR = BASE_DIR / "hyper"
HYPER_VITE_OUTPUT_DIR = BASE_DIR / "dist"
HYPER_DEV = DEBUG

TEMPLATES[0]["DIRS"].append(HYPER_FRONTEND_DIR)
STATICFILES_DIRS = [("assets", HYPER_VITE_OUTPUT_DIR / "assets")]
```

### `HYPER_FRONTEND_DIR`

Where HyperDjango finds your `hyper/` tree.

### `HYPER_VITE_OUTPUT_DIR`

Where Vite writes built assets. In production, HyperDjango reads the manifest here.
The prefixed `STATICFILES_DIRS` tuple maps only `dist/assets/` to
`/static/assets/`. Do not add the whole output directory: that would also make
the source-keyed `.vite/manifest.json` discoverable through Django staticfiles.

### `HYPER_VITE_DEV_SERVER_URL` (optional)

Fallback Vite dev server URL when development assets are used without
`hyper_runserver`. The default is `http://localhost:5173/`.
`hyper_runserver` discovers Vite's actual URL and makes it authoritative at
runtime, including when Vite selects another free port.

### `HYPER_DEV`

Whether to use dev-server assets or manifest-based production assets.

## Automatic Entry Discovery

HyperDjango looks for nearby files such as:

- `entry.ts`
- `entry.js`
- `entry.head.ts`
- `entry.head.js`
- custom entries like `admin.entry.ts`

This works for:

- routed pages
- layout packages
- standalone template packages

## What Gets Loaded

- `entry.ts` / `entry.js`: body module scripts
- `entry.head.ts` / `entry.head.js`: head module scripts
- CSS imported by those entries
- Vite module preloads

## Development vs Production

In development:

- HyperDjango injects the Vite dev server URL
- Vite client is added automatically where needed
- `python manage.py hyper_runserver` starts both servers, discovers Vite's
  actual URL, and uses it for every asset
- Vite readiness is confirmed before Django starts, with startup failures surfaced inline

In production:

- HyperDjango resolves built assets from `dist/.vite/manifest.json`
- Django system checks report missing or stale manifests before serving traffic

### Production Asset URLs

The manifest must keep source-relative keys so HyperDjango can look up each
entry, but those keys do not need to appear in public asset URLs. Use hashed,
flat output names in existing Vite projects:

```javascript
build: {
  manifest: true,
  rollupOptions: {
    input: inputs,
    output: {
      entryFileNames: "assets/entry-[hash].js",
      chunkFileNames: "assets/chunk-[hash].js",
      assetFileNames: "assets/asset-[hash][extname]",
    },
  },
},
```

New `hyper_scaffold` projects include this output configuration. It produces
URLs such as `/static/assets/entry-abc123.js` while the private manifest still
maps `hyper/routes/.../entry.ts` to that file.

Treat this as information-disclosure hardening, not an access-control boundary:
all browser-delivered JavaScript is public regardless of its filename. Keep
secrets and authorization decisions on the server, set `HYPER_DEV = False`,
leave production source maps disabled unless they are intentionally published,
and expose only the built `assets/` directory through the web server. In
particular, do not make `dist/.vite/manifest.json` or frontend source files
public.

## Optional Subresource Integrity

Production projects can pin browser assets to the exact bytes collected by
their trusted build:

```bash
npm run build
python manage.py collectstatic --noinput
python manage.py hyper_integrity --root /path/to/collected-static --output /private/integrity.json
```

Configure `HYPER_INTEGRITY_MANIFEST` to that private local JSON file in the
deployed application. Generate it **after** all CSS/static postprocessing,
and deploy the same collected bytes without rewriting them. The command
requires an output outside the public static root and excludes
`staticfiles.json`. It hashes the final files with SHA-384 and never fetches
or trusts a remote asset to establish its expected digest.

When configured, framework scripts, Vite entries, stylesheets, module
preloads, action `LoadJS` modules, and development-toolbar assets carry SRI
and anonymous CORS attributes. Missing or malformed production metadata and
missing in-scope static entries fail closed; Django reports `hyperdjango.E007`
for invalid configured metadata. Vite development mode deliberately excludes
this production contract. Leaving the setting absent preserves the library's
existing unsigned behavior.

For additional static tags, use the same metadata without a page context:

```django
{% load static hyper_tags %}
{% static "site.css" as stylesheet %}
<link rel="stylesheet" href="{{ stylesheet }}" {% hyper_asset_attrs stylesheet %}>
```

`hyperdjango/base.html` emits one nonce-authorized integrity import map before
module fetches. Custom base templates must place `{% hyper_integrity_importmap %}`
before all module scripts and preloads. It covers every `.js` and `.mjs` file
in the collection, including Vite's already-hashed original chunk names.
Keep those originals available when Django also hashes entry filenames.
The map uses actual public filenames, not a second static-manifest alias.

Native import-map integrity is progressive enhancement: older browsers retain
direct script/stylesheet SRI but do not gain transitive import verification.
Document import maps do **not** cover workers. No browser-version floor or
worker rewrite is introduced.

Use immutable asset URLs and retain assets referenced by live documents and
rolling releases; query parameters alone do not make an overwritten file
immutable. Cross-origin static servers must return suitable CORS headers.
A requested enhanced GET crossing integrity-map identities becomes a normal
full navigation, rather than merging multiple maps. An action requesting a
module outside the existing document map fails instead of silently loading
an unpinned graph; the user must reload before using the new module. Asset
errors never trigger an automatic draft-discarding reload or unsigned retry.
Dynamic application endpoints such as Admin's translation catalog are not
static assets and cannot use build-time SRI.

## Template Tags

Load the tags:

```django
{% load hyper_tags %}
```

Available tags:

- `{% hyper_preloads %}`
- `{% hyper_stylesheets %}`
- `{% hyper_head_scripts %}`
- `{% hyper_body_scripts %}`
- `{% hyper_custom_entry "admin" %}`

These tags read asset information from the current `page` object in template context.
