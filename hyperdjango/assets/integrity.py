"""Build and consume integrity metadata for final, collected static bytes."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
from functools import lru_cache
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urljoin, urlsplit

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.html import escapejs, format_html, format_html_join
from django.utils.safestring import SafeString

from hyperdjango.conf import is_dev_env

_DIGEST = re.compile(r"sha384-[A-Za-z0-9+/]{64}")


def _valid_path(name: str) -> bool:
    path = PurePosixPath(name)
    return (
        bool(name)
        and not path.is_absolute()
        and ".." not in path.parts
        and "\\" not in name
        and "\x00" not in name
        and str(path) == name
    )


def build_integrity_manifest(root: Path, output: Path) -> None:
    """Atomically record SHA-384 hashes after static postprocessing completes.

    Both original and hashed files are included: Vite module imports may use
    original Vite filenames even when Django hashes the HTML entry URL again.
    Metadata stays outside the public static tree and never reads a remote URL.
    """
    root = root.resolve(strict=True)
    output = output.resolve()
    if not root.is_dir() or output.is_relative_to(root):
        raise ValueError(
            "Integrity metadata must be written outside the static directory"
        )
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Integrity builds require collected files, not symlinks")
        if not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        if name == "staticfiles.json":
            continue
        if not _valid_path(name):
            raise ValueError("Invalid collected asset path")
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha384").digest()
        files[name] = "sha384-" + base64.b64encode(digest).decode("ascii")
    if not files:
        raise ValueError(
            "Cannot build integrity metadata for an empty static directory"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=output.parent, delete=False
        ) as target:
            temporary = Path(target.name)
            json.dump(
                {"version": 1, "files": files},
                target,
                sort_keys=True,
                separators=(",", ":"),
            )
            target.write("\n")
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@lru_cache(maxsize=16)
def _load_manifest(path: str) -> dict[str, str]:
    try:
        with Path(path).open(encoding="utf-8") as source:
            value = json.load(source)
    except (OSError, ValueError) as exc:
        raise ImproperlyConfigured(
            "Cannot read the configured asset integrity manifest"
        ) from exc
    if (
        not isinstance(value, dict)
        or set(value) != {"version", "files"}
        or type(value["version"]) is not int
        or value["version"] != 1
    ):
        raise ImproperlyConfigured("Unsupported asset integrity manifest schema")
    files = value["files"]
    if (
        not isinstance(files, dict)
        or not files
        or any(
            not isinstance(name, str)
            or not _valid_path(name)
            or not isinstance(digest, str)
            or _DIGEST.fullmatch(digest) is None
            for name, digest in files.items()
        )
    ):
        raise ImproperlyConfigured("Invalid asset integrity manifest entries")
    return files


def _configured_manifest() -> dict[str, str] | None:
    if is_dev_env():
        return None
    path = getattr(settings, "HYPER_INTEGRITY_MANIFEST", None)
    if not path:
        return None
    return _load_manifest(str(Path(path).resolve()))


def asset_integrity(url: str) -> str | None:
    """Resolve a rendered static URL to its build-trusted integrity value.

    Dynamic application endpoints, such as Admin's translation catalog, are
    outside this static contract. A configured but missing static entry is an
    error, not permission to render an unprotected resource.
    """
    files = _configured_manifest()
    if files is None:
        return None
    base = urlsplit(str(settings.STATIC_URL))
    resource = urlsplit(url)
    if resource.scheme or resource.netloc:
        if (resource.scheme, resource.netloc) != (base.scheme, base.netloc):
            return None
    elif base.scheme or base.netloc:
        return None
    prefix = base.path.rstrip("/") + "/"
    if not resource.path.startswith(prefix):
        return None
    name = unquote(resource.path[len(prefix) :])
    if not _valid_path(name) or name not in files:
        raise ImproperlyConfigured(
            "Static resource is missing from the asset integrity manifest"
        )
    return files[name]


def integrity_attributes(url: str) -> SafeString:
    """Render escaped SRI and anonymous-CORS attributes for a static URL."""
    digest = asset_integrity(url)
    if digest is None:
        return SafeString("")
    return format_html('integrity="{}" crossorigin="anonymous"', digest)


@lru_cache(maxsize=16)
def _module_map(path: str, static_url: str) -> tuple[SafeString, str]:
    files = _load_manifest(path)
    integrity = {
        urljoin(static_url.rstrip("/") + "/", quote(name, safe="/")): digest
        for name, digest in files.items()
        if name.endswith((".js", ".mjs"))
    }
    entries = format_html_join(
        ",",
        '"{}":"{}"',
        (
            (escapejs(url), escapejs(digest))
            for url, digest in sorted(integrity.items())
        ),
    )
    payload = format_html('{{"integrity":{{{}}}}}', entries)
    identity = hashlib.sha256(payload.encode()).hexdigest()
    return payload, identity


def render_integrity_importmap(nonce: str | None = None) -> SafeString:
    """Pin the complete document module graph before any module fetch starts.

    Native import-map integrity is progressive enhancement. Workers are not
    governed by document import maps; older browsers still enforce direct SRI.
    """
    files = _configured_manifest()
    if files is None:
        return SafeString("")
    path = str(Path(settings.HYPER_INTEGRITY_MANIFEST).resolve())
    payload, identity = _module_map(path, str(settings.STATIC_URL))
    nonce_attr = format_html(' nonce="{}"', nonce) if nonce else ""
    return format_html(
        '<script type="importmap" data-hyper-integrity="{}"{}>{}</script>',
        identity,
        nonce_attr,
        payload,
    )
