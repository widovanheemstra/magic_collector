"""domain/ holds pure logic: no Flask, SQLAlchemy, sqlite3 or requests."""

import ast
from pathlib import Path

import magic_collector.domain as domain_package

FORBIDDEN = {"flask", "sqlalchemy", "sqlite3", "requests", "werkzeug", "alembic"}


def _imported_roots(path: Path) -> set[str]:
    roots = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_domain_modules_import_no_framework_or_io_library():
    package_dir = Path(domain_package.__file__).parent
    modules = sorted(package_dir.glob("*.py"))
    assert modules
    for module in modules:
        assert not (_imported_roots(module) & FORBIDDEN), module.name


def test_domain_modules_only_import_other_domain_modules_from_the_package():
    package_dir = Path(domain_package.__file__).parent
    for module in package_dir.glob("*.py"):
        for node in ast.walk(ast.parse(module.read_text())):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("magic_collector")
            ):
                assert node.module.startswith("magic_collector.domain"), module.name
