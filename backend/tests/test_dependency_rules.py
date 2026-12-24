"""폴더 사이의 의존 방향과 순환 import를 검사한다 (docs/specs/backend-structure.md).

ast로 읽으므로 함수 안의 지연 import도 검사 대상이다. import_module() 같은 동적 import와
외부 라이브러리 사용은 검사하지 않는다.
"""

import ast
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]

# 폴더마다 import할 수 있는 곳. 같은 폴더 안은 항상 허용한다.
ALLOWED = {
    "app.api": ("app.agent", "app.crawling.warmup_crawler"),
    "app.agent": ("app.rag", "app.crawling", "app.checkout", "app.domain"),
    "app.crawling": ("app.rag.vectorstore", "app.domain"),
    "app.rag": ("app.domain",),
    "app.checkout": ("app.domain",),
    "app.domain": (),
    "automation_worker": (),
}
SELLER_TABLE = "app.domain.seller_normalization"
# 판매처마다 다른 크롤러 함수·설정을 연결하는 곳이라 판매처 코드를 나열해야 한다.
SELLER_LIST_ALLOWED = {SELLER_TABLE, "app.crawling.runner"}


def _load_sources() -> dict[str, str]:
    sources = {}
    for package in ("app", "automation_worker"):
        for path in sorted((BACKEND_DIR / package).rglob("*.py")):
            parts = path.relative_to(BACKEND_DIR).with_suffix("").parts
            if parts[-1] == "__init__":
                parts = parts[:-1]
            sources[".".join(parts)] = path.read_text(encoding="utf-8")
    return sources


def _imports(
    module: str, source: str, modules: set[str], packages: set[str]
) -> set[tuple[str, str]]:
    """프로젝트 안에서 import한 (모듈, 이름) 목록. 모듈 자체를 가져오면 이름은 빈 문자열이다."""
    found = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found |= {(alias.name, "") for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                package = module if module in packages else module.rpartition(".")[0]
                parents = package.split(".")
                parents = parents[: len(parents) - node.level + 1]
                base = ".".join([*parents, *([base] if base else [])])
            for alias in node.names:
                full = f"{base}.{alias.name}"
                found.add((full, "") if full in modules else (base, alias.name))
    return {
        (target, name)
        for target, name in found
        if target.split(".")[0] in {"app", "automation_worker"}
    }


def _private_module_attributes(source: str, modules: set[str]) -> list[str]:
    """`import 모듈 as p` 뒤에 `p._이름`으로 app.agent의 비공개 이름을 쓰는 곳."""
    tree = ast.parse(source)
    bound: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            bound |= {alias.asname or alias.name: alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                full = f"{node.module}.{alias.name}"
                if full in modules:
                    bound[alias.asname or alias.name] = full
    return [
        f"{bound[ast.unparse(node.value)]}.{node.attr}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and node.attr.startswith("_")
        and not node.attr.startswith("__")
        and _within(bound.get(ast.unparse(node.value), ""), "app.agent")
    ]


def _listed_sellers(source: str) -> set[str]:
    """도메인·표시 이름·별칭·크롤러 코드 중 하나라도 문자열로 적힌 판매처."""
    from app.domain.seller_normalization import SELLER_CANONICALS

    texts = {
        node.value.lower()
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    return {
        code
        for code, seller in SELLER_CANONICALS.items()
        if texts
        & {seller["domain"], seller["display"], seller["crawler"], *seller["aliases"]}
    }


def _within(module: str, package: str) -> bool:
    return module == package or module.startswith(f"{package}.")


def _violations(module: str, targets: set[tuple[str, str]]) -> list[str]:
    layer = next((name for name in ALLOWED if _within(module, name)), None)
    if layer is None:
        return [f"{module}: 규칙에 없는 폴더"] if module != "app" else []
    return [
        f"{module} -> {target}"
        for target, _ in sorted(targets)
        if not any(_within(target, allowed) for allowed in (layer, *ALLOWED[layer]))
    ]


def _find_cycle(graph: dict[str, set[str]]) -> list[str] | None:
    done: set[str] = set()

    def visit(module: str, path: list[str]) -> list[str] | None:
        if module in path:
            return [*path[path.index(module) :], module]
        if module in done:
            return None
        for target in sorted(graph.get(module, ())):
            if cycle := visit(target, [*path, module]):
                return cycle
        done.add(module)
        return None

    for module in sorted(graph):
        if cycle := visit(module, []):
            return cycle
    return None


class DependencyRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = _load_sources()
        modules = set(cls.sources)
        cls.packages = {
            m for m in modules if any(o.startswith(f"{m}.") for o in modules)
        }
        cls.imports = {
            module: _imports(module, source, modules, cls.packages)
            for module, source in cls.sources.items()
        }

    def test_imports_follow_allowed_directions(self):
        violations = [
            violation
            for module, targets in self.imports.items()
            for violation in _violations(module, targets)
        ]
        self.assertEqual(violations, [])

    def test_checker_catches_forbidden_lazy_and_relative_imports(self):
        """검사기가 지연 import와 상대 경로 import도 놓치지 않는지 확인한다."""
        modules = set(self.sources)
        cases = {
            "app.domain.x": "def f():\n    from app.agent import graph\n",
            "app.rag.x": "from ..crawling import crawl_and_index\n",
            "app.crawling.x": "import app.rag.rag_search\n",
            "app.api.x": "from app.rag.vectorstore import vectorstore\n",
            "automation_worker.x": "from app.domain import seller_selection\n",
            "app.checkout.x": "import automation_worker.main\n",
        }
        for module, source in cases.items():
            with self.subTest(module=module):
                targets = _imports(module, source, modules, self.packages)
                self.assertEqual(len(_violations(module, targets)), 1)

    def test_no_circular_imports(self):
        graph = {
            module: {target for target, _ in targets if target != module}
            for module, targets in self.imports.items()
        }
        self.assertIsNone(_find_cycle(graph))
        self.assertEqual(
            _find_cycle({"a": {"b"}, "b": {"c"}, "c": {"b"}}), ["b", "c", "b"]
        )

    def test_agent_modules_do_not_import_each_others_private_names(self):
        private = [
            f"{module} -> {target}.{name}"
            for module, targets in self.imports.items()
            for target, name in sorted(targets)
            if _within(module, "app.agent")
            and _within(target, "app.agent")
            and name.startswith("_")
        ]
        private += [
            f"{module} -> {name}"
            for module, source in self.sources.items()
            if _within(module, "app.agent")
            for name in _private_module_attributes(source, set(self.sources))
        ]
        self.assertEqual(private, [])
        for source in (
            "import app.agent.graph as g\ng._x()\n",
            "from app.agent import graph\ngraph._x()\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(
                    _private_module_attributes(source, set(self.sources)),
                    ["app.agent.graph._x"],
                )

    def test_seller_table_lives_in_one_module(self):
        """판매처를 두 곳 이상 나열한 표는 한 파일에만 있어야 한다."""
        copies = [
            module
            for module, source in self.sources.items()
            if module not in SELLER_LIST_ALLOWED and len(_listed_sellers(source)) >= 2
        ]
        self.assertEqual(copies, [])
        self.assertEqual(
            _listed_sellers('X = ["crazy11", "soccer boom", "capostore.co.kr"]'),
            {"crazy11", "soccerboom", "cafostore"},
        )

    def test_service_code_does_not_edit_sys_path(self):
        edited = [m for m, source in self.sources.items() if "sys.path" in source]
        self.assertEqual(edited, [])

    def test_agent_modules_import_standalone(self):
        modules = [m for m in self.sources if _within(m, "app.agent")]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            env = {
                **os.environ,
                "OPENAI_API_KEY": "test",
                "TAVILY_API_KEY": "test",
                "LANGSMITH_TRACING": "false",
                "CHROMA_PERSIST_DIR": directory,
            }

            def import_module(module: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [sys.executable, "-c", f"import {module}"],
                    cwd=BACKEND_DIR,
                    env={**env, "CHROMA_PERSIST_DIR": os.path.join(directory, module)},
                    capture_output=True,
                    text=True,
                    timeout=120,
                )

            # 모듈마다 새 프로세스가 필요해 느리므로 네 개씩 동시에 띄운다.
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = dict(zip(modules, pool.map(import_module, modules)))
        for module, result in results.items():
            with self.subTest(module=module):
                self.assertEqual(result.returncode, 0, result.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
