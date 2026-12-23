from __future__ import annotations

import base64
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path

import django
import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.template import Context, Engine
from django.test import override_settings

from hyperdjango.actions import LoadJS
from hyperdjango.assets import ModulePreloadTag, ModuleTag, StyleSheetTag
from hyperdjango.assets.integrity import (
    asset_integrity,
    build_integrity_manifest,
    render_integrity_importmap,
)
from hyperdjango.checks import check_asset_integrity_metadata
from hyperdjango.runtime.responses import serialize_action_item


class Tags(HTMLParser):
    def __init__(self, html: str):
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


@pytest.fixture
def assets(tmp_path):
    if not settings.configured:
        settings.configure(DEFAULT_CHARSET="utf-8", SECRET_KEY="test")
        django.setup()
    root = tmp_path / "public"
    root.mkdir()
    (root / "entry.js").write_bytes(b"import './chunk.js';")
    (root / "chunk.js").write_bytes(b"export const value = 42;")
    (root / "style.css").write_bytes(b"body { color: green; }")
    manifest = tmp_path / "integrity.json"
    build_integrity_manifest(root, manifest)
    with override_settings(
        HYPER_DEV=False,
        DEBUG=False,
        STATIC_URL="https://cdn.example/static/",
        HYPER_INTEGRITY_MANIFEST=manifest,
    ):
        yield root, manifest


def test_build_hashes_final_bytes_and_does_not_rehash_at_render_time(assets):
    root, manifest = assets
    expected = (
        "sha384-"
        + base64.b64encode(
            hashlib.sha384((root / "entry.js").read_bytes()).digest()
        ).decode()
    )
    assert json.loads(manifest.read_text())["files"]["entry.js"] == expected
    (root / "entry.js").write_bytes(b"altered after the trusted build")
    assert (
        asset_integrity("https://cdn.example/static/entry.js?v=1#fragment") == expected
    )


@pytest.mark.parametrize("tag", [ModuleTag, ModulePreloadTag, StyleSheetTag])
def test_static_asset_tags_carry_trusted_integrity_and_anonymous_cors(assets, tag):
    url = "https://cdn.example/static/entry.js"
    rendered = Tags(str(tag(src=url).render())).tags[0][1]
    assert rendered["integrity"] == asset_integrity(url)
    assert rendered["crossorigin"] == "anonymous"


def test_generic_tag_does_not_require_a_page_context(assets):
    engine = Engine(libraries={"hyper_tags": "hyperdjango.templatetags.hyper_tags"})
    template = engine.from_string(
        '{% load hyper_tags %}<link href="{{ url }}" {% hyper_asset_attrs url %}>'
    )
    url = "https://cdn.example/static/style.css"
    attrs = Tags(template.render(Context({"url": url}))).tags[0][1]
    assert attrs["href"] == url
    assert attrs["integrity"] == asset_integrity(url)
    assert attrs["crossorigin"] == "anonymous"


def test_action_modules_keep_the_same_trusted_digest(assets):
    url = "https://cdn.example/static/entry.js"
    event, payload = serialize_action_item(LoadJS(src=url))
    assert event == "load_js"
    assert payload == {"src": url, "integrity": asset_integrity(url)}


def test_complete_module_map_uses_physical_public_urls_and_escapes_nonce(assets):
    html = str(render_integrity_importmap('nonce" onerror="bad'))
    attrs = Tags(html).tags[0][1]
    assert attrs["type"] == "importmap"
    assert attrs["nonce"] == 'nonce" onerror="bad'
    assert "onerror" not in attrs
    payload = json.loads(html.split(">", 1)[1].rsplit("</script>", 1)[0])
    assert payload == {
        "integrity": {
            "https://cdn.example/static/entry.js": asset_integrity(
                "https://cdn.example/static/entry.js"
            ),
            "https://cdn.example/static/chunk.js": asset_integrity(
                "https://cdn.example/static/chunk.js"
            ),
        }
    }


def test_missing_static_entry_fails_closed_but_dynamic_endpoints_are_excluded(assets):
    with pytest.raises(ImproperlyConfigured, match="missing"):
        asset_integrity("https://cdn.example/static/missing.js")
    assert asset_integrity("/admin/jsi18n/") is None
    assert asset_integrity("https://other.example/static/entry.js") is None


def test_relative_static_prefix_and_percent_encoded_filename(assets):
    root, _ = assets
    (root / "space name.js").write_bytes(b"export default 1;")
    manifest = root.parent / "encoded.json"
    build_integrity_manifest(root, manifest)
    with override_settings(STATIC_URL="/static/", HYPER_INTEGRITY_MANIFEST=manifest):
        assert (
            asset_integrity("/static/space%20name.js")
            == json.loads(manifest.read_text())["files"]["space name.js"]
        )
        with pytest.raises(ImproperlyConfigured):
            asset_integrity("/static/%2e%2e/entry.js")


@pytest.mark.parametrize(
    "contents",
    [
        "invalid JSON",
        '{"version":2,"files":{}}',
        '{"version":1,"files":{"entry.js":"sha256-invalid"}}',
        '{"version":1,"files":{"../entry.js":"sha384-' + "A" * 64 + '"}}',
    ],
)
def test_invalid_manifest_is_a_configuration_error_not_unsigned_fallback(
    assets, contents
):
    root, _ = assets
    broken = root.parent / "broken.json"
    broken.write_text(contents)
    with override_settings(HYPER_INTEGRITY_MANIFEST=broken):
        with pytest.raises(ImproperlyConfigured):
            asset_integrity("https://cdn.example/static/entry.js")
        assert [error.id for error in check_asset_integrity_metadata(None)] == [
            "hyperdjango.E007"
        ]


def test_missing_manifest_fails_production_but_vite_development_is_excluded(assets):
    root, _ = assets
    with override_settings(HYPER_INTEGRITY_MANIFEST=root.parent / "missing.json"):
        with pytest.raises(ImproperlyConfigured):
            asset_integrity("https://cdn.example/static/entry.js")
        with override_settings(HYPER_DEV=True):
            assert asset_integrity("https://cdn.example/static/entry.js") is None
            assert render_integrity_importmap() == ""


def test_builder_does_not_publish_metadata_or_follow_symlinks(assets):
    root, _ = assets
    with pytest.raises(ValueError, match="outside"):
        build_integrity_manifest(root, root / "integrity.json")
    (root / "staticfiles.json").write_text('{"paths":{}}')
    output = root.parent / "rebuilt.json"
    build_integrity_manifest(root, output)
    assert "staticfiles.json" not in json.loads(output.read_text())["files"]
    (root / "linked.js").symlink_to(root / "entry.js")
    with pytest.raises(ValueError, match="symlinks"):
        build_integrity_manifest(root, output)
