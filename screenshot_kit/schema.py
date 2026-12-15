"""Unified schema, Apple screenshot specifications, and App Store Connect locale catalog."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Any

# Official Apple App Store Connect accepted pixel dimensions (portrait primary).
APPLE_ACCEPTED_SIZES: dict[str, set[tuple[int, int]]] = {
    "iphone": {
        (1320, 2868),  # 6.9-inch (iPhone 16/17 Pro Max)
        (1290, 2796),  # 6.7/6.9-inch
        (1260, 2736),  # 6.9-inch alternate
        (1284, 2778),  # 6.5-inch
        (1242, 2688),  # 6.5-inch alternate
        (1179, 2556),  # 6.1-inch
        (1170, 2532),  # 6.1-inch alternate
    },
    "ipad": {
        (2064, 2752),  # 13-inch iPad Pro (M4/M5)
        (2048, 2732),  # 12.9-inch iPad Pro
    },
}


@dataclass(frozen=True)
class LocaleSpec:
    asc_locale: str
    apple_language: str
    apple_locale: str
    char_wrap: bool = False
    rtl: bool = False


# Comprehensive App Store Connect locale catalog.
LOCALE_CATALOG: dict[str, LocaleSpec] = {
    "en-US": LocaleSpec("en-US", "en", "en_US"),
    "en-GB": LocaleSpec("en-GB", "en-GB", "en_GB"),
    "en-AU": LocaleSpec("en-AU", "en-AU", "en_AU"),
    "en-CA": LocaleSpec("en-CA", "en-CA", "en_CA"),
    "ko": LocaleSpec("ko", "ko", "ko_KR"),
    "ja": LocaleSpec("ja", "ja", "ja_JP", char_wrap=True),
    "zh-Hans": LocaleSpec("zh-Hans", "zh-Hans", "zh_Hans_CN", char_wrap=True),
    "zh-Hant": LocaleSpec("zh-Hant", "zh-Hant", "zh_Hant_TW", char_wrap=True),
    "de-DE": LocaleSpec("de-DE", "de", "de_DE"),
    "fr-FR": LocaleSpec("fr-FR", "fr", "fr_FR"),
    "fr-CA": LocaleSpec("fr-CA", "fr-CA", "fr_CA"),
    "es-ES": LocaleSpec("es-ES", "es", "es_ES"),
    "es-MX": LocaleSpec("es-MX", "es-MX", "es_MX"),
    "pt-BR": LocaleSpec("pt-BR", "pt-BR", "pt_BR"),
    "pt-PT": LocaleSpec("pt-PT", "pt-PT", "pt_PT"),
    "it": LocaleSpec("it", "it", "it_IT"),
    "ru": LocaleSpec("ru", "ru", "ru_RU"),
    "nl-NL": LocaleSpec("nl-NL", "nl", "nl_NL"),
    "sv": LocaleSpec("sv", "sv", "sv_SE"),
    "da": LocaleSpec("da", "da", "da_DK"),
    "fi": LocaleSpec("fi", "fi", "fi_FI"),
    "no": LocaleSpec("no", "nb", "nb_NO"),
    "pl": LocaleSpec("pl", "pl", "pl_PL"),
    "tr": LocaleSpec("tr", "tr", "tr_TR"),
    "uk": LocaleSpec("uk", "uk", "uk_UA"),
    "vi": LocaleSpec("vi", "vi", "vi_VN"),
    "th": LocaleSpec("th", "th", "th_TH", char_wrap=True),
    "id": LocaleSpec("id", "id", "id_ID"),
    "ms": LocaleSpec("ms", "ms", "ms_MY"),
    "hi": LocaleSpec("hi", "hi", "hi_IN"),
    "ar-SA": LocaleSpec("ar-SA", "ar", "ar_SA", rtl=True),
    "he": LocaleSpec("he", "he", "he_IL", rtl=True),
    "cs": LocaleSpec("cs", "cs", "cs_CZ"),
    "el": LocaleSpec("el", "el", "el_GR"),
    "hu": LocaleSpec("hu", "hu", "hu_HU"),
    "ro": LocaleSpec("ro", "ro", "ro_RO"),
    "sk": LocaleSpec("sk", "sk", "sk_SK"),
    "hr": LocaleSpec("hr", "hr", "hr_HR"),
    "ca": LocaleSpec("ca", "ca", "ca_ES"),
}


def resolve_locale_spec(asc_locale: str) -> LocaleSpec:
    """Return a LocaleSpec for any ASC locale, synthesizing a safe fallback if unlisted."""
    if asc_locale in LOCALE_CATALOG:
        return LOCALE_CATALOG[asc_locale]
    parts = asc_locale.replace("_", "-").split("-")
    lang = parts[0]
    region = parts[1].upper() if len(parts) > 1 else lang.upper()
    return LocaleSpec(
        asc_locale=asc_locale,
        apple_language=asc_locale,
        apple_locale=f"{lang}_{region}",
        char_wrap=lang in {"ja", "zh", "th"},
        rtl=lang in {"ar", "he"},
    )


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_json(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass
class BuildAdapterConfig:
    kind: str = "xcode"  # xcode | xcodegen | swiftpm | flutter | react-native | prebuilt
    project: str | None = None
    workspace: str | None = None
    xcodegen_spec: str | None = None
    scheme: str | None = None
    configuration: str = "Debug"
    app_name: str | None = None
    prebuilt_app: str | None = None
    derived_data: str = ".derivedData/appstore-screenshots"
    flutter_bin: str = "flutter"
    watch_paths: list[str] = field(default_factory=list)
    extra_xcodebuild_args: list[str] = field(default_factory=list)
    min_free_disk_gb: float = 15.0


@dataclass
class SimulatorConfig:
    runtime: str = "auto"  # "auto", prefix like "iOS-27", or full identifier
    device_types: dict[str, str] = field(
        default_factory=lambda: {
            "iphone": "auto",
            "ipad": "auto",
        }
    )
    launch_args_mode: str = "-screenshotMode"
    launch_args_route: str = "-screenshotRoute"
    launch_args_locale: str | None = None
    app_group: str | None = None
    fixture_filename: str = "screenshot-fixture.json"
    receipt_filename: str | None = None
    settle_seconds: float = 3.0
    boot_quiet_seconds: float = 5.0
    override_status_bar: bool = True
    status_bar_time: str = "9:41"


@dataclass
class PageSpec:
    slug: str
    route: str
    intent: str = ""
    background_colors: tuple[tuple[int, int, int], tuple[int, int, int]] | None = None
    dark: bool = False
    viewport_crop: dict[str, list[int]] = field(default_factory=dict)


@dataclass
class CalloutSpec:
    page_index: int
    crop: list[int]
    width_ratio: float = 0.82
    dy_ratio: float = 0.30
    dx_ratio: float = 0.0
    crop_by_locale: dict[str, list[int]] = field(default_factory=dict)


@dataclass
class LayoutThemeConfig:
    brand_label: str = ""
    accent_hex: str = "#BF4506"
    ink_hex: str = "#231F1C"
    muted_hex: str = "#60574F"
    dark_bg_hex: str = "#222321"
    dark_ink_hex: str = "#FAF8F2"
    dark_muted_hex: str = "#C7C8C2"
    light_bg_palette: list[str] = field(
        default_factory=lambda: ["#FAF7F1", "#F9F3EC", "#F4F7F3", "#F5F5F9"]
    )
    status_strip_crop: dict[str, int] = field(
        default_factory=lambda: {"iphone": 180, "ipad": 52}
    )
    show_counter: bool = True


@dataclass
class ProjectConfig:
    schema_version: int
    app_name: str
    bundle_id: str
    release_locales: list[str]
    targets: dict[str, tuple[int, int]]
    pages: list[PageSpec]
    copy: dict[str, dict[str, tuple[str, str]]]
    config_path: Path
    adapter: BuildAdapterConfig = field(default_factory=BuildAdapterConfig)
    simulator: SimulatorConfig = field(default_factory=SimulatorConfig)
    theme: LayoutThemeConfig = field(default_factory=LayoutThemeConfig)
    callouts: dict[int, CalloutSpec] = field(default_factory=dict)
    raw_dir: str = "fastlane/screenshots"
    combined_dir: str = "fastlane/screenshots-combined"
    backgrounds_dir: str = "fastlane/screenshot-backgrounds"
    background_sources_dir: str = "fastlane/screenshot-background-sources"
    review_dir: str = "docs/harness/appstore-screenshots/contact-sheets"
    manifest_prefix: str = "_screenshot_kit"
    extra: dict[str, Any] = field(default_factory=dict)

    def copy_sha256(self) -> str:
        return sha256_file(self.config_path)


def _parse_target_size(value: Any) -> tuple[int, int]:
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return int(value[0]), int(value[1])
    if isinstance(value, str) and "x" in value.lower():
        w_str, h_str = value.lower().split("x", 1)
        return int(w_str.strip()), int(h_str.strip())
    raise ValueError(f"Invalid target size specification: {value!r}")


def _parse_targets(doc: dict[str, Any]) -> dict[str, tuple[int, int]]:
    raw_targets = doc.get("targets") or doc.get("target_sizes")
    if not isinstance(raw_targets, dict) or not raw_targets:
        raise ValueError("Config must declare non-empty 'targets' or 'target_sizes'")
    out: dict[str, tuple[int, int]] = {}
    for family, spec in raw_targets.items():
        fam = family.strip().lower()
        if fam not in ("iphone", "ipad"):
            raise ValueError(f"Unsupported device family: {family!r}")
        w, h = _parse_target_size(spec)
        if w <= 0 or h <= 0:
            raise ValueError(f"Target dimensions must be positive: {(w, h)}")
        out[fam] = (w, h)
    return out


def load_project_config(config_path: Path) -> ProjectConfig:
    """Load both universal v2 configs and legacy askew/readlate v1 screenshot-copy.json files."""
    path = config_path.resolve()
    doc = json.loads(path.read_text(encoding="utf-8"))
    schema_version = int(doc.get("schema_version", 1))
    app_name = str(doc.get("app_name") or doc.get("app") or path.parent.parent.name or "App")
    bundle_id = str(doc.get("bundle_id") or "")

    locales = doc.get("release_locales")
    if not isinstance(locales, list) or not locales:
        raise ValueError("Config must declare non-empty 'release_locales'")
    release_locales = [str(loc).strip() for loc in locales if str(loc).strip()]

    targets = _parse_targets(doc)

    raw_pages = doc.get("pages")
    if not isinstance(raw_pages, list) or not raw_pages:
        raise ValueError("Config must declare non-empty 'pages'")
    pages: list[PageSpec] = []
    seen_slugs: set[str] = set()
    for idx, p in enumerate(raw_pages):
        slug = str(p["slug"]).strip()
        route = str(p["route"]).strip()
        if not slug or not route:
            raise ValueError(f"Page {idx} must have non-empty slug and route")
        if slug in seen_slugs:
            raise ValueError(f"Duplicate page slug: {slug}")
        seen_slugs.add(slug)
        bg_colors = None
        if isinstance(p.get("background_colors"), list) and len(p["background_colors"]) == 2:
            c0, c1 = p["background_colors"]
            bg_colors = (tuple(int(x) for x in c0), tuple(int(x) for x in c1))
        pages.append(
            PageSpec(
                slug=slug,
                route=route,
                intent=str(p.get("intent", "")),
                background_colors=bg_colors,
                dark=bool(p.get("dark", False)),
                viewport_crop=dict(p.get("viewport_crop") or {}),
            )
        )

    raw_copy = doc.get("copy")
    if not isinstance(raw_copy, dict):
        raise ValueError("Config must declare 'copy' mapping")
    copy_map: dict[str, dict[str, tuple[str, str]]] = {}
    for locale in release_locales:
        locale_block = raw_copy.get(locale)
        if not isinstance(locale_block, dict):
            raise ValueError(f"Missing copy block for release locale: {locale}")
        copy_map[locale] = {}
        for page in pages:
            pair = locale_block.get(page.slug)
            if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(s, str) and s.strip() for s in pair):
                raise ValueError(f"Missing or malformed copy pair for {locale}/{page.slug}")
            copy_map[locale][page.slug] = (pair[0], pair[1])

    adapter_raw = doc.get("adapter") or {}
    adapter = BuildAdapterConfig(
        kind=str(adapter_raw.get("kind", "xcode")),
        project=adapter_raw.get("project"),
        workspace=adapter_raw.get("workspace"),
        xcodegen_spec=adapter_raw.get("xcodegen_spec"),
        scheme=adapter_raw.get("scheme"),
        configuration=str(adapter_raw.get("configuration", "Debug")),
        app_name=adapter_raw.get("app_name"),
        prebuilt_app=adapter_raw.get("prebuilt_app"),
        derived_data=str(adapter_raw.get("derived_data", ".derivedData/appstore-screenshots")),
        flutter_bin=str(adapter_raw.get("flutter_bin", "flutter")),
        watch_paths=list(adapter_raw.get("watch_paths") or []),
        extra_xcodebuild_args=list(adapter_raw.get("extra_xcodebuild_args") or []),
        min_free_disk_gb=float(adapter_raw.get("min_free_disk_gb", 15.0)),
    )

    sim_raw = doc.get("simulator") or {}
    simulator = SimulatorConfig(
        runtime=str(sim_raw.get("runtime", "auto")),
        device_types=dict(sim_raw.get("device_types") or {"iphone": "auto", "ipad": "auto"}),
        launch_args_mode=str(sim_raw.get("launch_args_mode", "-screenshotMode")),
        launch_args_route=str(sim_raw.get("launch_args_route", "-screenshotRoute")),
        launch_args_locale=sim_raw.get("launch_args_locale"),
        app_group=sim_raw.get("app_group"),
        fixture_filename=str(sim_raw.get("fixture_filename", "screenshot-fixture.json")),
        receipt_filename=sim_raw.get("receipt_filename"),
        settle_seconds=float(sim_raw.get("settle_seconds", 3.0)),
        boot_quiet_seconds=float(sim_raw.get("boot_quiet_seconds", 5.0)),
        override_status_bar=bool(sim_raw.get("override_status_bar", True)),
        status_bar_time=str(sim_raw.get("status_bar_time", "9:41")),
    )

    theme_raw = doc.get("theme") or {}
    theme = LayoutThemeConfig(
        brand_label=str(theme_raw.get("brand_label", app_name)),
        accent_hex=str(theme_raw.get("accent_hex", "#BF4506")),
        ink_hex=str(theme_raw.get("ink_hex", "#231F1C")),
        muted_hex=str(theme_raw.get("muted_hex", "#60574F")),
        dark_bg_hex=str(theme_raw.get("dark_bg_hex", "#222321")),
        dark_ink_hex=str(theme_raw.get("dark_ink_hex", "#FAF8F2")),
        dark_muted_hex=str(theme_raw.get("dark_muted_hex", "#C7C8C2")),
        light_bg_palette=list(
            theme_raw.get("light_bg_palette") or ["#FAF7F1", "#F9F3EC", "#F4F7F3", "#F5F5F9"]
        ),
        status_strip_crop=dict(theme_raw.get("status_strip_crop") or {"iphone": 180, "ipad": 52}),
        show_counter=bool(theme_raw.get("show_counter", True)),
    )

    callouts: dict[int, CalloutSpec] = {}
    for k, v in (doc.get("callouts") or {}).items():
        idx = int(k)
        callouts[idx] = CalloutSpec(
            page_index=idx,
            crop=[int(x) for x in v["crop"]],
            width_ratio=float(v.get("width", v.get("width_ratio", 0.82))),
            dy_ratio=float(v.get("dy", v.get("dy_ratio", 0.30))),
            dx_ratio=float(v.get("dx", v.get("dx_ratio", 0.0))),
            crop_by_locale={
                str(loc): [int(x) for x in box]
                for loc, box in (v.get("crop_by_locale") or {}).items()
            },
        )

    paths_raw = doc.get("paths") or {}
    return ProjectConfig(
        schema_version=schema_version,
        app_name=app_name,
        bundle_id=bundle_id,
        release_locales=release_locales,
        targets=targets,
        pages=pages,
        copy=copy_map,
        config_path=path,
        adapter=adapter,
        simulator=simulator,
        theme=theme,
        callouts=callouts,
        raw_dir=str(paths_raw.get("raw_dir", "fastlane/screenshots")),
        combined_dir=str(paths_raw.get("combined_dir", "fastlane/screenshots-combined")),
        backgrounds_dir=str(paths_raw.get("backgrounds_dir", "fastlane/screenshot-backgrounds")),
        background_sources_dir=str(paths_raw.get("background_sources_dir", "fastlane/screenshot-background-sources")),
        review_dir=str(paths_raw.get("review_dir", "docs/harness/appstore-screenshots/contact-sheets")),
        manifest_prefix=str(paths_raw.get("manifest_prefix", f"_{app_name.lower().replace(' ', '_')}_screenshot")),
        extra={k: v for k, v in doc.items() if k not in {
            "schema_version", "app_name", "app", "bundle_id", "release_locales", "targets",
            "target_sizes", "pages", "copy", "adapter", "simulator", "theme", "callouts", "paths",
        }},
    )
