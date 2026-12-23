#!/usr/bin/env python3
"""
Devanshi AI — Automated Store Builder (GitHub Actions + Local CLI)
File: scripts/build_store.py

Scans ./packages/*, validates manifests & Python syntax, builds deterministic
.dpk archives (fixed ZIP timestamps so unchanged packages keep identical SHA-256),
generates dist_packages/release_plan.json for changed packages, and updates
root catalog.json automatically.

Usage:
  python3 scripts/build_store.py \
    --repo thesahilchopraa/devanshipackages \
    --packages-dir packages \
    --output-dir dist_packages \
    --catalog catalog.json \
    --plan-out dist_packages/release_plan.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import py_compile
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    "__pycache__", ".git", ".svn", ".hg", ".venv", "venv",
    "node_modules", ".idea", ".vscode", ".pytest_cache",
}
SKIP_FILES = {".DS_Store", "Thumbs.db"}
SKIP_EXTS = {".pyc", ".pyo", ".dpk", ".tmp"}

# Fixed ZIP timestamp so identical package source always yields identical SHA-256 in CI
FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)

# Strict safe PEP-508 subset matching Devanshi core/package_manager.py
_SAFE_DEP_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}"
    r"(?:\[[A-Za-z0-9,._-]{1,64}\])?"
    r"(?:(?:==|>=|<=|!=|~=|>|<)[A-Za-z0-9._*+-]{1,32}"
    r"(?:,(?:==|>=|<=|!=|~=|>|<)[A-Za-z0-9._*+-]{1,32})*)?$"
)


def _sanitize_pkg_id(pkg_id: str) -> str:
    clean = (pkg_id or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,48}", clean):
        return ""
    return clean


def _compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def _validate_python_dependencies(raw_deps: Any, pkg_label: str) -> list[str]:
    if raw_deps is None:
        return []
    if not isinstance(raw_deps, list):
        raise SystemExit(f"❌ [{pkg_label}] 'python_dependencies' must be a JSON list.")
    if len(raw_deps) > 20:
        raise SystemExit(f"❌ [{pkg_label}] Too many python_dependencies ({len(raw_deps)} > 20).")

    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw_deps:
        spec = re.sub(r"\s+", "", str(item or "").strip())
        if not spec:
            continue
        if spec.startswith("-") or not _SAFE_DEP_RE.fullmatch(spec):
            raise SystemExit(
                f"❌ [{pkg_label}] Invalid/unsafe dependency specifier in manifest.json: '{item}'"
            )
        low = spec.lower()
        if low not in seen:
            seen.add(low)
            cleaned.append(spec)
    return cleaned


def _validate_package_dir(src_dir: Path) -> dict[str, Any] | None:
    manifest_path = src_dir / "manifest.json"
    if not manifest_path.is_file():
        print(f"⚠️ Skipping '{src_dir.name}' (no manifest.json found).")
        return None

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as e:
        raise SystemExit(f"❌ [{src_dir.name}] Invalid JSON in manifest.json: {e}")

    if not isinstance(manifest, dict):
        raise SystemExit(f"❌ [{src_dir.name}] manifest.json must be a JSON object.")

    # Allow draft/unpublished packages inside repo without publishing them
    if manifest.get("published") is False:
        print(f"⏸️ Skipping '{src_dir.name}' (published=false in manifest.json).")
        return None

    pkg_id = _sanitize_pkg_id(str(manifest.get("id") or ""))
    if not pkg_id:
        raise SystemExit(
            f"❌ [{src_dir.name}] manifest.json 'id' must be 2–49 lowercase chars (a-z, 0-9, _, -)."
        )

    name = str(manifest.get("name") or "").strip()
    version = str(manifest.get("version") or "").strip()
    if not name or not version:
        raise SystemExit(f"❌ [{pkg_id}] manifest.json must define both 'name' and 'version'.")

    py_deps = _validate_python_dependencies(manifest.get("python_dependencies"), pkg_id)

    ui_page = str(manifest.get("ui_page") or "").strip().lstrip("/")
    if ui_page:
        first_seg = ui_page.replace("\\", "/").split("/", 1)[0].lower()
        if first_seg not in ("ui", "assets"):
            raise SystemExit(f"❌ [{pkg_id}] ui_page '{ui_page}' must start with 'ui/' or 'assets/'.")
        if not (src_dir / ui_page).is_file():
            raise SystemExit(f"❌ [{pkg_id}] ui_page file not found: {src_dir / ui_page}")

    # Syntax-check every Python file before packaging
    py_errors: list[str] = []
    for root, dirs, files in os.walk(src_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for fn in sorted(files):
            if fn.endswith(".py"):
                full_py = Path(root) / fn
                try:
                    py_compile.compile(str(full_py), doraise=True)
                except py_compile.PyCompileError as e:
                    py_errors.append(str(e))

    if py_errors:
        print(f"❌ [{pkg_id}] Python syntax error(s) detected:", file=sys.stderr)
        for err in py_errors:
            print("  ", err, file=sys.stderr)
        raise SystemExit(1)

    manifest["id"] = pkg_id
    manifest["name"] = name
    manifest["version"] = version
    manifest["ui_page"] = ui_page
    manifest["python_dependencies"] = py_deps
    return manifest


def _build_deterministic_dpk(src_dir: Path, out_dir: Path, manifest: dict[str, Any]) -> tuple[Path, str, float, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_ver = re.sub(r"[^0-9A-Za-z._-]", "_", manifest["version"])
    dpk_name = f"{manifest['id']}_v{safe_ver}.dpk"
    dpk_path = out_dir / dpk_name

    collected: list[tuple[Path, str]] = []
    for root, dirs, files in os.walk(src_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for fn in sorted(files):
            if fn in SKIP_FILES:
                continue
            full_p = Path(root) / fn
            if full_p.suffix.lower() in SKIP_EXTS:
                continue
            rel = full_p.relative_to(src_dir).as_posix()
            collected.append((full_p, rel))

    collected.sort(key=lambda pair: pair[1])

    with zipfile.ZipFile(dpk_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for full_p, rel in collected:
            zi = zipfile.ZipInfo(filename=rel, date_time=FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, full_p.read_bytes())

    sha256 = _compute_sha256(dpk_path)
    size_mb = round(dpk_path.stat().st_size / (1024 * 1024), 3)
    return dpk_path, sha256, size_mb, len(collected)


def _load_existing_catalog(catalog_path: Path) -> dict[str, Any]:
    if not catalog_path.is_file():
        return {"schema_version": "1.1", "packages": []}
    try:
        raw = json.loads(catalog_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return raw
    except Exception:
        pass
    return {"schema_version": "1.1", "packages": []}


def _make_catalog_entry(
    manifest: dict[str, Any],
    repo: str,
    tag: str,
    dpk_name: str,
    sha256: str,
    size_mb: float,
) -> dict[str, Any]:
    download_url = f"https://github.com/{repo}/releases/download/{tag}/{dpk_name}"
    tags = [str(t).strip().lower() for t in (manifest.get("tags") or []) if str(t).strip()]
    voice_kws = [str(k).strip().lower() for k in (manifest.get("voice_keywords") or []) if str(k).strip()]
    changelog = str(manifest.get("changelog") or "").strip() or f"Release v{manifest['version']}"

    entry: dict[str, Any] = {
        "id": manifest["id"],
        "name": manifest["name"],
        "version": manifest["version"],
        "type": str(manifest.get("type") or "skill_pack").strip().lower(),
        "category": str(manifest.get("category") or manifest.get("type") or "skills").strip().lower(),
        "icon": str(manifest.get("icon") or "").strip(),
        "description": str(manifest.get("description") or "").strip(),
        "author": str(manifest.get("author") or "Devanshi AI").strip(),
        "ui_page": manifest["ui_page"],
        "offline_only": bool(manifest.get("offline_only", False)),
        "python_dependencies": list(manifest.get("python_dependencies") or []),
        "voice_keywords": voice_kws,
        "tags": tags,
        "size_mb": max(0.01, round(size_mb, 2)),
        "download_url": download_url,
        "sha256": sha256,
        "changelog": changelog,
    }
    return entry


def _make_release_notes(entry: dict[str, Any], file_count: int) -> str:
    deps = entry.get("python_dependencies") or []
    deps_line = ", ".join(f"`{d}`" for d in deps) if deps else "None (zero extra dependencies)"
    offline_line = "100% Offline" if entry.get("offline_only") else "Online / Hybrid"
    return (
        f"## {entry['name']} (v{entry['version']})\n\n"
        f"{entry['description']}\n\n"
        f"- **Package ID:** `{entry['id']}`\n"
        f"- **Category:** `{entry['category']}`\n"
        f"- **Mode:** {offline_line}\n"
        f"- **Auto-Dependencies:** {deps_line}\n"
        f"- **Files:** {file_count} ({entry['size_mb']} MB)\n"
        f"- **SHA-256:** `{entry['sha256']}`\n\n"
        f"### Changelog\n{entry['changelog']}\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build all Devanshi AI store packages & catalog.json.")
    parser.add_argument("--repo", default="thesahilchopraa/devanshipackages", help="GitHub owner/repo slug")
    parser.add_argument("--packages-dir", default="packages", help="Directory containing package folders")
    parser.add_argument("--output-dir", default="dist_packages", help="Output folder for .dpk files")
    parser.add_argument("--catalog", default="catalog.json", help="Path to root catalog.json")
    parser.add_argument("--plan-out", default="dist_packages/release_plan.json", help="Release plan JSON path for CI")
    parser.add_argument("--force", action="store_true", help="Force release plan for all built packages")
    args = parser.parse_args()

    packages_dir = Path(args.packages_dir).resolve()
    output_dir = Path(args.output_dir).resolve()
    catalog_path = Path(args.catalog).resolve()
    plan_path = Path(args.plan_out).resolve()

    if not packages_dir.is_dir():
        print(f"⚠️ Packages directory not found: {packages_dir} — creating empty folder.")
        packages_dir.mkdir(parents=True, exist_ok=True)

    existing_catalog = _load_existing_catalog(catalog_path)
    existing_by_id: dict[str, dict[str, Any]] = {
        str(p.get("id") or "").strip().lower(): p
        for p in (existing_catalog.get("packages") or [])
        if isinstance(p, dict) and p.get("id")
    }

    built_entries: dict[str, dict[str, Any]] = {}
    release_plan: list[dict[str, Any]] = []

    for sub in sorted(packages_dir.iterdir(), key=lambda p: p.name.lower()):
        if not sub.is_dir():
            continue
        if sub.name.startswith(("_", ".")):
            continue

        manifest = _validate_package_dir(sub)
        if manifest is None:
            continue

        pkg_id = manifest["id"]
        if pkg_id in built_entries:
            raise SystemExit(f"❌ Duplicate package id '{pkg_id}' detected in '{sub.name}'.")

        dpk_path, sha256, size_mb, file_count = _build_deterministic_dpk(sub, output_dir, manifest)
        safe_ver = re.sub(r"[^0-9A-Za-z._-]", "_", manifest["version"])
        tag = f"{pkg_id}-v{safe_ver}"

        entry = _make_catalog_entry(
            manifest=manifest,
            repo=args.repo.strip(),
            tag=tag,
            dpk_name=dpk_path.name,
            sha256=sha256,
            size_mb=size_mb,
        )
        built_entries[pkg_id] = entry

        prev = existing_by_id.get(pkg_id) or {}
        changed = (
            args.force
            or prev.get("version") != entry["version"]
            or prev.get("sha256") != entry["sha256"]
            or prev.get("download_url") != entry["download_url"]
        )

        status_lbl = "PUBLISH" if changed else "UNCHANGED"
        print(
            f"✅ [{status_lbl}] {pkg_id} v{entry['version']} "
            f"({file_count} files, {size_mb:.3f} MB, sha256={sha256[:12]}...)"
        )

        if changed:
            release_plan.append({
                "id": pkg_id,
                "version": entry["version"],
                "tag": tag,
                "dpk_path": str(dpk_path.relative_to(Path.cwd()).as_posix())
                if dpk_path.is_relative_to(Path.cwd())
                else str(dpk_path),
                "title": f"{entry['name']} v{entry['version']}",
                "notes": _make_release_notes(entry, file_count),
                "sha256": sha256,
            })

    # Preserve explicitly marked coming_soon / external placeholders not yet in packages/
    final_packages: list[dict[str, Any]] = list(built_entries.values())
    for old_id, old_entry in existing_by_id.items():
        if old_id not in built_entries and (
            old_entry.get("coming_soon") is True or old_entry.get("external") is True
        ):
            final_packages.append(old_entry)

    final_packages.sort(key=lambda x: str(x.get("id") or ""))

    prev_packages_sorted = sorted(
        [p for p in (existing_catalog.get("packages") or []) if isinstance(p, dict)],
        key=lambda x: str(x.get("id") or ""),
    )
    catalog_changed = (final_packages != prev_packages_sorted) or (not catalog_path.is_file())

    updated_at = (
        datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        if catalog_changed
        else str(existing_catalog.get("updated_at") or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"))
    )

    new_catalog = {
        "schema_version": "1.1",
        "repo": args.repo.strip(),
        "updated_at": updated_at,
        "packages": final_packages,
    }

    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_cat = catalog_path.with_suffix(".json.tmp")
    tmp_cat.write_text(json.dumps(new_catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_cat, catalog_path)

    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(json.dumps(release_plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"\n📦 Catalog written : {catalog_path} ({len(final_packages)} package(s))")
    print(f"🚀 Release plan    : {plan_path} ({len(release_plan)} release(s) to publish)")


if __name__ == "__main__":
    main()
