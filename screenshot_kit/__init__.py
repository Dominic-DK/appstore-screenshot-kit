"""Deterministic App Store screenshot harness and multi-engine compositor."""

from __future__ import annotations

__version__ = "1.1.1"

from .schema import (
    APPLE_ACCEPTED_SIZES,
    LOCALE_CATALOG,
    BuildAdapterConfig,
    CalloutSpec,
    LayoutThemeConfig,
    PageSpec,
    ProjectConfig,
    SimulatorConfig,
    load_project_config,
)

__all__ = [
    "__version__",
    "APPLE_ACCEPTED_SIZES",
    "LOCALE_CATALOG",
    "BuildAdapterConfig",
    "CalloutSpec",
    "LayoutThemeConfig",
    "PageSpec",
    "ProjectConfig",
    "SimulatorConfig",
    "load_project_config",
]
