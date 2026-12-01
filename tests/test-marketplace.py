import json
import re
import sys
from pathlib import Path
from typing import NoReturn


ROOT = Path(__file__).resolve().parents[1]
AGENTS_MARKETPLACE = ROOT / ".agents" / "plugins" / "marketplace.json"
CLAUDE_MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
SHOWCASE_FIXTURES = ROOT / "tests" / "showcase_validation_fixtures.json"

SEMVER = re.compile(
    r"^(0|[1-9]\d*)\."
    r"(0|[1-9]\d*)\."
    r"(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?"
    r"(?:\+[0-9A-Za-z.-]+)?$"
)
MD_LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
VALID_SIZE_CLASSES = {"XXS", "XS", "normal", "XL", "XXL"}

errors: list[str] = []


def fail(message: str) -> NoReturn:
    """Hard stop: nothing else can run."""
    print(f"FAIL: {message}")
    sys.exit(1)


def error(message: str) -> None:
    """Soft failure: record it and keep going."""
    errors.append(message)


def load_json(path: Path):
    """Raises ValueError so the caller decides whether this is a hard or soft stop."""
    if not path.is_file():
        raise ValueError(f"Missing file: {path.relative_to(ROOT)}")

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path.relative_to(ROOT)}: {exc}")


def parse_frontmatter(path: Path) -> dict[str, str] | None:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    return None


def check_markdown_links(md_path: Path, label: str) -> None:
    text = md_path.read_text(encoding="utf-8")
    for raw_target in MD_LINK.findall(text):
        target = raw_target.strip()
        if (
            not target
            or target.startswith("#")
            or target.startswith("http://")
            or target.startswith("https://")
            or target.startswith("mailto:")
        ):
            continue
        clean_target = target.split("#", 1)[0]
        resolved = (md_path.parent / clean_target).resolve()
        try:
            resolved.relative_to(ROOT)
        except ValueError:
            error(
                f"{label}: link '{raw_target}' in "
                f"{md_path.relative_to(ROOT)} escapes repository root"
            )
            continue
        if not resolved.exists():
            error(
                f"{label}: broken link '{raw_target}' in "
                f"{md_path.relative_to(ROOT)}"
            )


def check_secondary_manifest(
    plugin_dir: Path,
    rel_manifest: str,
    label: str,
    expected_name: str,
    expected_version: str | None,
    expected_description: str | None,
) -> None:
    manifest_path = plugin_dir / rel_manifest
    try:
        manifest = load_json(manifest_path)
    except ValueError as exc:
        error(f"{label}: {exc}")
        return

    if not isinstance(manifest, dict):
        error(f"{label}: {rel_manifest} must contain an object")
        return

    if manifest.get("name") != expected_name:
        error(
            f"{label}: {rel_manifest} name '{manifest.get('name')}' "
            f"does not match '{expected_name}'"
        )

    version = manifest.get("version")
    if not isinstance(version, str) or not SEMVER.fullmatch(version):
        error(f"{label}: {rel_manifest} has invalid semantic version '{version}'")
    elif expected_version is not None and version != expected_version:
        error(
            f"{label}: {rel_manifest} version '{version}' "
            f"does not match plugin.json version '{expected_version}'"
        )

    description = manifest.get("description")
    if not isinstance(description, str) or not description.strip():
        error(f"{label}: {rel_manifest} is missing a valid description")
    elif expected_description is not None and description != expected_description:
        error(
            f"{label}: {rel_manifest} description does not match plugin.json"
        )

    skills_rel = manifest.get("skills")
    if not isinstance(skills_rel, str) or not skills_rel:
        error(f"{label}: {rel_manifest} is missing skills path")
    else:
        skills_path = (plugin_dir / skills_rel).resolve()
        if not skills_path.is_dir():
            error(
                f"{label}: {rel_manifest} skills path '{skills_rel}' "
                "does not exist"
            )


def check_plugin(entry, index: int, seen_names: set[str]) -> dict[str, dict] | None:
    label = f"plugins[{index}]"

    # Guards: each `return` means the checks below would crash without it.
    if not isinstance(entry, dict):
        error(f"{label}: entry must be an object, got {type(entry).__name__}")
        return None

    name = entry.get("name")

    if not isinstance(name, str) or not name:
        error(f"{label}: missing a valid name")
        return None

    label = name

    # Independent: record it, keep checking this entry.
    if name in seen_names:
        error(f"{label}: duplicate marketplace plugin name")
    seen_names.add(name)

    source = entry.get("source")

    if not isinstance(source, dict):
        error(f"{label}: missing source configuration")
        return None

    if source.get("source") != "local":
        error(f"{label}: expected local source")
        return None

    relative_path = source.get("path")

    if not isinstance(relative_path, str) or not relative_path.startswith("./"):
        error(f"{label}: source path must begin with './'")
        return None

    plugin_dir = (ROOT / relative_path).resolve()

    try:
        plugin_dir.relative_to(ROOT)
    except ValueError:
        error(f"{label}: source path escapes repository root")
        return None

    if not plugin_dir.is_dir():
        error(f"{label}: plugin directory does not exist: {relative_path}")
        return None

    try:
        manifest = load_json(plugin_dir / "plugin.json")
    except ValueError as exc:
        error(f"{label}: {exc}")
        return None

    if not isinstance(manifest, dict):
        error(f"{label}: plugin.json must contain an object")
        return None

    # Independent checks on the manifest.
    manifest_name = manifest.get("name")

    if manifest_name != name:
        error(
            f"{label}: marketplace name does not match "
            f"plugin.json name '{manifest_name}'"
        )

    schema = manifest.get("$schema")

    if not isinstance(schema, str) or not schema:
        error(f"{label}: plugin.json is missing $schema")

    version = manifest.get("version")
    valid_version: str | None = None
    if not isinstance(version, str) or not SEMVER.fullmatch(version):
        error(f"{label}: invalid semantic version '{version}'")
    else:
        valid_version = version

    description = manifest.get("description")
    valid_description: str | None = None
    if not isinstance(description, str) or not description.strip():
        error(f"{label}: plugin.json is missing a valid description")
    else:
        valid_description = description

    check_secondary_manifest(
        plugin_dir,
        ".claude-plugin/plugin.json",
        label,
        name,
        valid_version,
        valid_description,
    )
    check_secondary_manifest(
        plugin_dir,
        ".codex-plugin/plugin.json",
        label,
        name,
        valid_version,
        valid_description,
    )

    skills_dir = plugin_dir / "skills"

    if skills_dir.exists():
        if not skills_dir.is_dir():
            error(f"{label}: skills exists but is not a directory")
            return None

        for skill_dir in sorted(skills_dir.iterdir()):
            if not skill_dir.is_dir():
                continue

            skill_md = skill_dir / "SKILL.md"
            if not skill_md.is_file():
                error(
                    f"{label}: skill '{skill_dir.name}' "
                    "does not contain SKILL.md"
                )
                continue

            frontmatter = parse_frontmatter(skill_md)
            if frontmatter is None:
                error(f"{label}: skill '{skill_dir.name}' SKILL.md is missing valid YAML frontmatter")
            else:
                if frontmatter.get("name") != skill_dir.name:
                    error(
                        f"{label}: skill '{skill_dir.name}' frontmatter name "
                        f"'{frontmatter.get('name')}' does not match directory name"
                    )
                if not frontmatter.get("description"):
                    error(
                        f"{label}: skill '{skill_dir.name}' SKILL.md frontmatter "
                        "is missing a description"
                    )

            check_markdown_links(skill_md, f"{label}/{skill_dir.name}")

            references_dir = skill_dir / "references"
            if references_dir.is_dir():
                for ref_md in sorted(references_dir.glob("*.md")):
                    check_markdown_links(ref_md, f"{label}/{skill_dir.name}")

    return {
        name: {
            "path": relative_path,
            "description": valid_description,
        }
    }


def check_claude_marketplace(expected_plugins: dict[str, dict]) -> None:
    try:
        marketplace = load_json(CLAUDE_MARKETPLACE)
    except ValueError as exc:
        error(str(exc))
        return

    if not isinstance(marketplace, dict):
        error(".claude-plugin/marketplace.json must contain an object")
        return

    plugins = marketplace.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        error(".claude-plugin/marketplace.json must contain a non-empty plugins array")
        return

    seen: dict[str, dict] = {}
    for index, entry in enumerate(plugins):
        if not isinstance(entry, dict):
            error(f".claude-plugin/marketplace.json plugins[{index}] must be an object")
            continue
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            error(f".claude-plugin/marketplace.json plugins[{index}] missing valid name")
            continue
        if name in seen:
            error(f".claude-plugin/marketplace.json duplicate plugin '{name}'")
        seen[name] = entry

    for name, expected in expected_plugins.items():
        if name not in seen:
            error(f".claude-plugin/marketplace.json is missing plugin '{name}'")
            continue
        entry = seen[name]
        if entry.get("source") != expected["path"]:
            error(
                f".claude-plugin/marketplace.json plugin '{name}' source "
                f"'{entry.get('source')}' does not match '{expected['path']}'"
            )
        if expected["description"] and entry.get("description") != expected["description"]:
            error(
                f".claude-plugin/marketplace.json plugin '{name}' description "
                "does not match plugin.json"
            )

    for name in seen:
        if name not in expected_plugins:
            error(f".claude-plugin/marketplace.json has unexpected plugin '{name}'")


def check_showcase_fixtures() -> None:
    if not SHOWCASE_FIXTURES.exists():
        return
    try:
        data = load_json(SHOWCASE_FIXTURES)
    except ValueError as exc:
        error(str(exc))
        return

    if not isinstance(data, dict) or not isinstance(data.get("fixtures"), list):
        error("showcase_validation_fixtures.json must contain a fixtures array")
        return

    seen_ids: set[str] = set()
    for index, fixture in enumerate(data["fixtures"]):
        label = f"showcase_fixtures[{index}]"
        if not isinstance(fixture, dict):
            error(f"{label}: fixture must be an object")
            continue
        fid = fixture.get("id")
        if not isinstance(fid, str) or not fid:
            error(f"{label}: missing valid id")
        else:
            label = f"showcase_fixtures[{fid}]"
            if fid in seen_ids:
                error(f"{label}: duplicate fixture id")
            seen_ids.add(fid)

        for field in ("height_m", "weight_kg"):
            val = fixture.get(field)
            if isinstance(val, bool) or not isinstance(val, (int, float)) or val < 0:
                error(f"{label}: {field} must be a nonnegative number")

        size_class = fixture.get("size_class")
        if size_class not in VALID_SIZE_CLASSES:
            error(f"{label}: invalid size_class '{size_class}'")

        ivs = fixture.get("ivs")
        iv_sum = fixture.get("iv_sum")
        if not isinstance(ivs, dict):
            error(f"{label}: ivs must be an object")
        else:
            iv_vals = [ivs.get("attack"), ivs.get("defense"), ivs.get("stamina")]
            if any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 15 for v in iv_vals):
                error(f"{label}: ivs attack/defense/stamina must be integers in 0..15")
            elif iv_sum != sum(iv_vals):
                error(f"{label}: iv_sum {iv_sum} does not match sum of ivs {sum(iv_vals)}")

        calcy = fixture.get("calcy_species_relative_range")
        if calcy is not None:
            if (
                not isinstance(calcy, dict)
                or not isinstance(calcy.get("min"), (int, float))
                or not isinstance(calcy.get("max"), (int, float))
                or calcy["min"] > calcy["max"]
            ):
                error(f"{label}: calcy_species_relative_range must have numeric min <= max")


def main() -> None:
    # Hard stops: without these there is nothing to loop over.
    try:
        marketplace = load_json(AGENTS_MARKETPLACE)
    except ValueError as exc:
        fail(str(exc))

    if not isinstance(marketplace, dict):
        fail("marketplace.json must contain an object")

    plugins = marketplace.get("plugins")

    if not isinstance(plugins, list):
        fail("marketplace.json must contain a plugins array")

    if not plugins:
        fail("marketplace.json contains no plugins")

    seen_names: set[str] = set()
    expected_plugins: dict[str, dict] = {}

    for index, entry in enumerate(plugins):
        info = check_plugin(entry, index, seen_names)
        if info:
            expected_plugins.update(info)

    check_claude_marketplace(expected_plugins)
    check_showcase_fixtures()

    if errors:
        for message in errors:
            print(f"FAIL: {message}")
        print(f"\n{len(errors)} problem(s) found")
        sys.exit(1)

    print(
        f"PASS: marketplace, manifest parity, skill links, and fixtures verified "
        f"for {len(plugins)} plugin(s)"
    )


if __name__ == "__main__":
    main()
