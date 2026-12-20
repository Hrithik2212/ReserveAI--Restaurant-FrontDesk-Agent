"""Standalone provider profile registry with lazy plugin discovery.

Plugins live in ``plugins/model-providers/<name>/`` with:
  - ``__init__.py`` — calls ``register_provider(profile)`` at import
  - ``plugin.yaml`` — manifest (``name``, ``kind: model-provider``, ``version``, ``description``)

Usage::

    from providers import get_provider_profile, list_providers, detect_provider
    profile = get_provider_profile("openrouter")   # or alias "or"
    profile = get_provider_profile("gemini")       # or alias "google"
    profile = get_provider_profile("custom")       # -> openai-compatible
"""

from __future__ import annotations

import importlib.util
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Mapping

from providers.base import (
    OMIT_TEMPERATURE,
    ProviderProfile,
    base_url_host_matches,
    base_url_hostname,
)

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parent.parent
_PLUGINS_DIR = _REPO_ROOT / "plugins" / "model-providers"

_REGISTRY: dict[str, ProviderProfile] = {}
_ALIASES: dict[str, str] = {}
_MANIFESTS: dict[str, dict[str, str]] = {}
_DISCOVERED = False
_DISCOVERY_LOCK = threading.RLock()

# Preferred probe order when auto-detecting a provider solely from env API keys.
_AUTO_DETECT_ORDER: tuple[str, ...] = (
    "vaaya",
    "openai-compatible",
    "openrouter",
    "gemini",
)


def _parse_plugin_manifest(plugin_dir: Path) -> dict[str, str]:
    """Minimal stdlib YAML line parser for flat ``plugin.yaml`` manifests."""
    for filename in ("plugin.yaml", "plugin.yml"):
        manifest = plugin_dir / filename
        if not manifest.is_file():
            continue
        try:
            text = manifest.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return {}
        parsed: dict[str, str] = {}
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or ":" not in stripped:
                continue
            key, _, value = stripped.partition(":")
            parsed[key.strip()] = value.strip().strip("\"'")
        return parsed
    return {}


def register_provider(profile: ProviderProfile) -> None:
    """Register a provider profile by canonical name and aliases (last-writer-wins)."""
    canonical = profile.name.strip().lower()
    _REGISTRY[canonical] = profile
    for alias in profile.aliases:
        alias_key = str(alias).strip().lower()
        if alias_key:
            _ALIASES[alias_key] = canonical


def _import_plugin_dir(plugin_dir: Path) -> None:
    """Import ``plugins/model-providers/<name>/__init__.py`` so it self-registers."""
    init_file = plugin_dir / "__init__.py"
    if not init_file.is_file():
        return
    manifest = _parse_plugin_manifest(plugin_dir)
    if manifest and manifest.get("kind") and manifest.get("kind") != "model-provider":
        logger.debug("Skipping non-model-provider plugin %s (kind=%s)", plugin_dir.name, manifest.get("kind"))
        return

    safe_name = plugin_dir.name.replace("-", "_")
    module_name = f"plugins.model_providers.{safe_name}"
    if module_name in sys.modules:
        # Ensure re-discovery after reset_registry() re-executes plugin registration.
        del sys.modules[module_name]
    # Ensure sibling submodules (e.g. plugins.model_providers.gemini.native) import cleanly.
    spec = importlib.util.spec_from_file_location(
        module_name,
        init_file,
        submodule_search_locations=[str(plugin_dir)],
    )
    if spec is None or spec.loader is None:
        return
    try:
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        _MANIFESTS[plugin_dir.name] = manifest
    except Exception as exc:
        logger.warning("Failed to load provider plugin %s: %s", plugin_dir.name, exc)
        sys.modules.pop(module_name, None)


def _discover_providers() -> None:
    """Lazily discover and import all plugins under ``plugins/model-providers/``."""
    global _DISCOVERED
    if _DISCOVERED:
        return
    with _DISCOVERY_LOCK:
        if _DISCOVERED:
            return
        # Flip before scanning so plugin imports calling register_provider() don't recurse.
        _DISCOVERED = True
        if not _PLUGINS_DIR.is_dir():
            return
        for child in sorted(_PLUGINS_DIR.iterdir()):
            if child.is_dir() and not child.name.startswith(("_", ".")):
                _import_plugin_dir(child)


def reset_registry() -> None:
    """Clear registered profiles and discovery flag (primarily for unit tests)."""
    global _DISCOVERED
    with _DISCOVERY_LOCK:
        _REGISTRY.clear()
        _ALIASES.clear()
        _MANIFESTS.clear()
        _DISCOVERED = False
        for key in [k for k in sys.modules if k.startswith("plugins.model_providers.")]:
            sys.modules.pop(key, None)


def get_provider_profile(name: str | None) -> ProviderProfile | None:
    """Look up a registered provider profile by canonical name or alias."""
    _discover_providers()
    if not name:
        return None
    key = str(name).strip().lower()
    if not key:
        return None
    canonical = _ALIASES.get(key, key)
    return _REGISTRY.get(canonical)


def list_providers() -> list[ProviderProfile]:
    """Return all registered provider profiles (one entry per canonical name)."""
    _discover_providers()
    seen: set[int] = set()
    result: list[ProviderProfile] = []
    for profile in _REGISTRY.values():
        if id(profile) not in seen:
            seen.add(id(profile))
            result.append(profile)
    return result


def get_plugin_manifest(dir_name: str) -> dict[str, str]:
    """Return the parsed ``plugin.yaml`` metadata dict for a loaded plugin directory."""
    _discover_providers()
    return dict(_MANIFESTS.get(dir_name, {}))


def profile_for_host(url: str | None) -> ProviderProfile | None:
    """Return the registered profile whose ``hostnames`` or default host matches ``url``."""
    host = base_url_hostname(url) if url else ""
    if not host:
        return None
    _discover_providers()
    for profile in list_providers():
        candidates = (*profile.hostnames,)
        default_host = profile.get_hostname()
        if default_host and default_host not in candidates:
            candidates = (*candidates, default_host)
        if any(base_url_host_matches(url, claimed) for claimed in candidates):
            return profile
    return None


def detect_provider(env: Mapping[str, str] | None = None) -> ProviderProfile | None:
    """Select the active provider profile from environment configuration.

    Resolution priority:
    1. Explicit ``LLM_PROVIDER`` env var (name or alias).
    2. Hostname match against ``LLM_BASE_URL``.
    3. First provider in ``_AUTO_DETECT_ORDER`` with a configured API key in ``env``.
    4. Fallback to ``openai-compatible`` profile when registered (preserving legacy
       ``LLM_API_KEY`` / Groq default behavior).
    """
    _discover_providers()
    source = env if env is not None else os.environ

    explicit = (source.get("LLM_PROVIDER") or "").strip()
    if explicit:
        profile = get_provider_profile(explicit)
        if profile is not None:
            return profile
        logger.warning("Unknown LLM_PROVIDER=%r; falling back to auto-detection", explicit)

    base_url = (source.get("LLM_BASE_URL") or "").strip()
    if base_url:
        matched = profile_for_host(base_url)
        if matched is not None:
            return matched
        # Arbitrary custom URL -> openai-compatible
        compat = get_provider_profile("openai-compatible")
        if compat is not None:
            return compat

    # Explicit universal key without provider/url -> openai-compatible default
    if (source.get("LLM_API_KEY") or "").strip():
        compat = get_provider_profile("openai-compatible")
        if compat is not None:
            return compat

    ordered: list[ProviderProfile] = []
    seen: set[str] = set()
    for name in _AUTO_DETECT_ORDER:
        p = get_provider_profile(name)
        if p is not None and p.name not in seen:
            ordered.append(p)
            seen.add(p.name)
    for p in list_providers():
        if p.name not in seen:
            ordered.append(p)
            seen.add(p.name)

    for profile in ordered:
        if profile.resolve_api_key(source):
            return profile

    return get_provider_profile("openai-compatible")


__all__ = [
    "OMIT_TEMPERATURE",
    "ProviderProfile",
    "base_url_host_matches",
    "base_url_hostname",
    "detect_provider",
    "get_plugin_manifest",
    "get_provider_profile",
    "list_providers",
    "profile_for_host",
    "register_provider",
    "reset_registry",
]
