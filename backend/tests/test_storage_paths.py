import os
import subprocess
import sys
import unittest
from pathlib import Path


class StoragePathTest(unittest.TestCase):
    def test_default_storage_paths_stay_under_backend(self):
        """환경 변수가 없으면 저장 위치를 계산하는 네 파일이 모두 같은 backend 폴더를 가리킨다."""
        # 실제 저장소를 만들거나 열지 않도록 Chroma와 폴더 생성을 막는다.
        script = """
import os
from unittest.mock import MagicMock, patch
with (
    patch("dotenv.load_dotenv"),
    patch("langchain_chroma.Chroma", MagicMock()),
    patch("os.makedirs"),
):
    from app.crawling import crawl_and_index, crawl_registry, warmup_crawler
    from app.rag import vectorstore
store = os.path.join(os.getcwd(), ".chroma_store")
assert vectorstore.CHROMA_PERSIST_DIR == store, vectorstore.CHROMA_PERSIST_DIR
assert crawl_and_index.CHROMA_PERSIST_DIR == store, crawl_and_index.CHROMA_PERSIST_DIR
assert crawl_registry.CHROMA_PERSIST_DIR == store, crawl_registry.CHROMA_PERSIST_DIR
assert os.path.isfile(warmup_crawler.DEFAULT_YAML_PATH)
assert os.path.dirname(warmup_crawler.DEFAULT_YAML_PATH) == os.getcwd()
"""
        env = {k: v for k, v in os.environ.items() if k != "CHROMA_PERSIST_DIR"}
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=Path(__file__).resolve().parents[1],
            env={**env, "OPENAI_API_KEY": "test"},
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
