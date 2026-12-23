from __future__ import annotations

from typing import cast

from django import template
from django.utils.html import format_html_join
from django.utils.safestring import SafeString

from hyperdjango.assets import AssetTag
from hyperdjango.assets.integrity import integrity_attributes, render_integrity_importmap
from hyperdjango.integrations.devtools import is_enabled
from hyperdjango.page import HyperPageTemplate


register = template.Library()


class PageContextNotFoundError(Exception):
    pass


def _get_page(context: template.Context) -> HyperPageTemplate:
    if "page" not in context:
        raise PageContextNotFoundError("Page not found in template context")
    return cast(HyperPageTemplate, context["page"])


def _render_tags(tags: list[AssetTag], nonce: str | None = None) -> SafeString:
    return format_html_join(
        "\n", "{}", ((tag.render(nonce=nonce),) for tag in tags)
    )


def _get_csp_nonce(context: template.Context) -> str | None:
    request = context.get("request")
    if not request:
        return None
    nonce = getattr(request, "_csp_nonce", None)
    # Django's LazyNonce is falsey until rendered; don't test its truthiness.
    return str(nonce) if nonce is not None else None


@register.simple_tag(takes_context=True)
def hyper_csp_nonce(context: template.Context) -> str:
    return _get_csp_nonce(context) or ""


@register.simple_tag
def hyper_asset_attrs(url: str) -> SafeString:
    """Add integrity and CORS attributes to a rendered static asset URL."""
    return integrity_attributes(url)


@register.simple_tag(takes_context=True)
def hyper_integrity_importmap(context: template.Context) -> SafeString:
    """Pin all document modules before preloads or module scripts are emitted."""
    return render_integrity_importmap(_get_csp_nonce(context))


@register.simple_tag
def hyper_debug_toolbar_enabled() -> bool:
    return is_enabled()


@register.simple_tag(takes_context=True)
def hyper_preloads(context: template.Context) -> str:
    page = _get_page(context)
    return _render_tags(cast(list[AssetTag], page.preload_imports))


@register.simple_tag(takes_context=True)
def hyper_stylesheets(context: template.Context) -> str:
    page = _get_page(context)
    return _render_tags(
        cast(list[AssetTag], page.stylesheets), nonce=_get_csp_nonce(context)
    )


@register.simple_tag(takes_context=True)
def hyper_head_scripts(context: template.Context) -> str:
    page = _get_page(context)
    return _render_tags(
        cast(list[AssetTag], page.head_imports), nonce=_get_csp_nonce(context)
    )


@register.simple_tag(takes_context=True)
def hyper_body_scripts(context: template.Context) -> str:
    page = _get_page(context)
    return _render_tags(
        cast(list[AssetTag], page.body_imports), nonce=_get_csp_nonce(context)
    )


@register.simple_tag(takes_context=True)
def hyper_custom_entry(context: template.Context, name: str) -> str:
    page = _get_page(context)
    files = [f"{name}.entry.js", f"{name}.entry.ts"]
    tags: list[AssetTag] = []
    for file_name in files:
        try:
            tags.extend(list(page.resolve_import(file_name=file_name)))
        except FileNotFoundError:
            continue
    if not tags:
        raise FileNotFoundError(
            f"Could not find custom entry '{name}'. Tried: {', '.join(files)}"
        )
    return _render_tags(tags, nonce=_get_csp_nonce(context))
