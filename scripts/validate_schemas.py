#!/usr/bin/env python3
"""Auto-detect and validate schema artifacts in the repository.

Checks performed (each is skipped when no matching artifact exists):
  * JSON and YAML syntax for all config/schema files
  * OpenAPI 2.0/3.x documents (openapi/swagger key)
  * JSON Schema definitions (*.schema.json|yaml|yml or documents with ``$schema``)
  * Alembic migration scripts (``alembic heads`` must report a single head)
  * Pydantic v2 models (imports schema/model modules and generates JSON Schema)

TypeScript schema definitions are validated separately by running ``tsc --noEmit``
in the CI Schema Validation job when ``frontend/tsconfig.json`` exists.
"""

from __future__ import annotations

import configparser
import importlib
import inspect
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "dist",
    "build",
    "out",
    "coverage",
    "htmlcov",
    ".next",
    ".vite",
    ".nuxt",
    ".svelte-kit",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    ".idea",
    ".vscode",
    ".pnpm-store",
    "site-packages",
}

JSON_SUFFIXES = {".json"}
YAML_SUFFIXES = {".yaml", ".yml"}
SCHEMA_SUFFIXES = (".schema.json", ".schema.yaml", ".schema.yml")


def iter_files(suffixes: set[str]) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            if path.suffix.lower() in suffixes:
                files.append(path)
    return files


def strip_jsonc(text: str) -> str:
    """Strip comments and trailing commas from JSONC (e.g. tsconfig files)."""
    out: list[str] = []
    index = 0
    length = len(text)
    in_string = False
    while index < length:
        char = text[index]
        if in_string:
            out.append(char)
            if char == "\\" and index + 1 < length:
                out.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            index += 1
            continue
        if char == "/" and index + 1 < length:
            next_char = text[index + 1]
            if next_char == "/":
                index += 2
                while index < length and text[index] not in "\r\n":
                    index += 1
                continue
            if next_char == "*":
                index += 2
                while index + 1 < length and not (
                    text[index] == "*" and text[index + 1] == "/"
                ):
                    index += 1
                index = index + 2 if index + 1 < length else length
                continue
        out.append(char)
        index += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def load_document(path: Path, yaml_module: Any) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        if path.name.startswith("tsconfig"):
            text = strip_jsonc(text)
        return json.loads(text)
    documents = list(yaml_module.safe_load_all(text))
    return documents[0] if len(documents) == 1 else documents


def validate_documents(errors: list[str]) -> dict[str, int]:
    try:
        import yaml
        from jsonschema.validators import validator_for
        from openapi_spec_validator import validate as validate_openapi
    except ImportError as exc:  # pragma: no cover - exercised only without dev deps
        print(
            "[FAIL] Missing schema validation dependency "
            f"({exc}). Install with: pip install -r backend/requirements-dev.txt",
            file=sys.stderr,
        )
        raise SystemExit(2) from exc

    counts = {"parsed": 0, "openapi": 0, "json_schema": 0}
    files = iter_files(JSON_SUFFIXES | YAML_SUFFIXES)

    if not files:
        print("[SKIP] No JSON/YAML files found.")
        return counts

    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        try:
            document = load_document(path, yaml)
            counts["parsed"] += 1
        except Exception as exc:  # noqa: BLE001 - report every parse failure
            errors.append(f"{rel}: failed to parse: {type(exc).__name__}: {exc}")
            continue

        if not isinstance(document, dict):
            continue

        is_openapi_candidate = (
            "openapi" in document or "swagger" in document
        ) and isinstance(document.get("openapi", document.get("swagger")), str)

        if is_openapi_candidate:
            try:
                validate_openapi(document)
                counts["openapi"] += 1
                print(f"[PASS] OpenAPI document valid: {rel}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{rel}: invalid OpenAPI document: {type(exc).__name__}: {exc}")
            continue

        is_schema_file = rel.lower().endswith(SCHEMA_SUFFIXES)
        has_schema_keyword = isinstance(document.get("$schema"), str)
        if is_schema_file or has_schema_keyword:
            try:
                validator_cls = validator_for(document)
                validator_cls.check_schema(document)
                counts["json_schema"] += 1
                print(f"[PASS] JSON Schema valid: {rel}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{rel}: invalid JSON Schema: {type(exc).__name__}: {exc}")

    print(f"[INFO] Parsed {counts['parsed']} JSON/YAML file(s).")
    return counts


def find_pydantic_modules() -> list[tuple[Path, str]]:
    backend = ROOT / "backend"
    if not backend.is_dir():
        return []

    modules: list[tuple[Path, str]] = []
    for path in sorted(backend.rglob("*.py")):
        rel = path.relative_to(backend)
        if any(part in SKIP_DIRS or part == "alembic" for part in rel.parts):
            continue
        if any(part == "tests" or part.startswith("test_") for part in rel.parts):
            continue
        try:
            source = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if "BaseModel" not in source:
            continue

        module_parts = rel.parts[:-1] if path.name == "__init__.py" else rel.with_suffix("").parts
        if not module_parts or any(not part.isidentifier() for part in module_parts):
            continue
        modules.append((path, ".".join(module_parts)))
    return modules


def validate_pydantic(errors: list[str]) -> int:
    modules = find_pydantic_modules()
    if not modules:
        print("[SKIP] No Pydantic schema/model modules found under backend/.")
        return 0

    backend = ROOT / "backend"
    sys.path.insert(0, str(backend))
    try:
        from pydantic import BaseModel
        from pydantic.version import VERSION as PYDANTIC_VERSION
    except ImportError as exc:
        print(
            "[FAIL] Pydantic is not installed; install backend/requirements-dev.txt "
            f"before validating models ({exc}).",
            file=sys.stderr,
        )
        raise SystemExit(2) from exc

    major = int(PYDANTIC_VERSION.split(".", 1)[0])
    total = 0
    for path, module_name in modules:
        rel = path.relative_to(ROOT).as_posix()
        try:
            if module_name in sys.modules:
                module = importlib.reload(sys.modules[module_name])
            else:
                module = importlib.import_module(module_name)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{rel}: failed to import Pydantic module: {type(exc).__name__}: {exc}")
            continue

        model_count = 0
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if obj is BaseModel or not issubclass(obj, BaseModel):
                continue
            if obj.__module__ != module.__name__:
                continue
            try:
                if major >= 2:
                    obj.model_json_schema()
                else:  # pragma: no cover - Pydantic v1 fallback
                    obj.schema()
                model_count += 1
            except Exception as exc:  # noqa: BLE001
                errors.append(
                    f"{rel}: {obj.__name__} failed JSON Schema generation: "
                    f"{type(exc).__name__}: {exc}"
                )
        total += model_count
        if model_count:
            print(f"[PASS] {rel}: generated JSON Schema for {model_count} Pydantic model(s).")
        elif not any(err.startswith(f"{rel}:") for err in errors):
            print(f"[INFO] {rel}: no module-defined Pydantic models found.")
    return total


def validate_alembic(errors: list[str]) -> int:
    checked = 0
    for base in (ROOT / "backend", ROOT):
        ini_path = base / "alembic.ini"
        if not ini_path.is_file():
            continue

        rel_ini = ini_path.relative_to(ROOT).as_posix()
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read(ini_path, encoding="utf-8")
        except configparser.Error as exc:
            errors.append(f"{rel_ini}: failed to parse alembic.ini: {exc}")
            continue

        location = parser.get("alembic", "script_location", fallback="alembic")
        location = location.replace("%(here)s", str(base))
        script_dir = Path(location)
        if not script_dir.is_absolute():
            script_dir = (base / script_dir).resolve()
        versions_dir = script_dir / "versions"
        revisions = (
            sorted(p for p in versions_dir.glob("*.py") if p.name != "__init__.py")
            if versions_dir.is_dir()
            else []
        )
        if not revisions:
            print(f"[SKIP] {rel_ini}: no Alembic revision files under {versions_dir}.")
            continue

        result = subprocess.run(
            [sys.executable, "-m", "alembic", "heads"],
            cwd=base,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip()
            errors.append(f"{rel_ini}: alembic heads failed: {details}")
            continue

        heads = [line for line in result.stdout.splitlines() if "(head)" in line]
        if len(heads) != 1:
            errors.append(
                f"{rel_ini}: expected exactly 1 Alembic head, found {len(heads)}: "
                f"{heads or result.stdout.strip()}"
            )
            continue

        checked += 1
        print(f"[PASS] {rel_ini}: {len(revisions)} migration(s), single head: {heads[0].strip()}")
    if checked == 0 and not any("alembic" in err for err in errors):
        print("[SKIP] No Alembic migrations found.")
    return checked


def main() -> int:
    errors: list[str] = []

    print("== JSON / YAML / OpenAPI / JSON Schema ==")
    validate_documents(errors)

    print("\n== Pydantic models ==")
    validate_pydantic(errors)

    print("\n== Alembic migrations ==")
    validate_alembic(errors)

    if errors:
        print("\nSchema validation failed:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print("\nSchema validation passed (or no artifacts to validate).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
