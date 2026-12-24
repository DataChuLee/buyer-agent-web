"""멈춘 대화를 저장해 두고, 새로 만든 전체 그래프로 이어가는 회귀 테스트.

서버를 재시작하거나 모듈 위치를 옮긴 뒤에도(이슈 #36) 이전 대화가 재개되어야 한다.
체크포인터만 유지하고 그래프는 단계마다 새로 만들어 이 상황을 재현한다.
"""

import os
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGSMITH_TRACING", "false")

import app.agent.condition_extraction as condition_extraction  # noqa: E402
import app.agent.graph as buyer_graph  # noqa: E402
import app.agent.orchestration.supervisor as supervisor  # noqa: E402
import app.agent.orchestration.workers as workers  # noqa: E402
from app.agent.product_analysis_agent import ProductAnalysisResult  # noqa: E402

CAPABILITIES = ["product_search", "seller_search", "product_analysis"]
# 저장된 대화가 이 이름으로 재개 위치를 찾는다. 바꾸면 멈춰 있던 대화가 이어지지 않는다.
RENAME_WARNING = "이름을 바꾸면 이미 저장된 멈춘 대화가 재개되지 않는다"
NODE_NAMES = {
    "load_user_memory",
    "extract_conditions_and_intent",
    "check_conditions",
    "ask_missing_node",
    "supervisor_node",
    "product_search_worker_node",
    "seller_search_worker_node",
    "product_analysis_worker_node",
    "product_guide_node",
    "purchase_prepare_node",
    "chitchat_node",
    "queue_user_memory_save",
}
SEARCH_TASKS = {
    "product_search_search",
    "seller_search_search",
    "product_analysis_search",
}
ANALYSIS_CARD = {
    "name": "나이키 머큐리얼 베이퍼 TF",
    "seller": "크레이지11",
    "price": "109,000원",
    "url": "https://example.test/item",
}


def _stored_bytes(value) -> bytes:
    """MemorySaver 안의 중첩된 dict·tuple에서 직렬화된 바이트를 모두 모은다."""
    if isinstance(value, bytes):
        return value
    if isinstance(value, dict):
        return b"\n".join(_stored_bytes(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return b"\n".join(_stored_bytes(v) for v in value)
    if value is None or isinstance(value, (str, int, float)):
        return b""
    raise TypeError(f"저장 데이터에서 모르는 타입: {type(value).__name__}")


def _project_modules() -> set[str]:
    """지금까지 import된 모듈 중 backend/ 아래에 있는 것 (backend/venv의 패키지 제외).

    `app`처럼 점이 없는 짧은 이름은 저장된 문장에 우연히 들어갈 수 있어 뺀다.
    """
    return {
        name
        for name, module in list(sys.modules.items())
        if (path := getattr(module, "__file__", None) or "").startswith(
            BACKEND_DIR + os.sep
        )
        and "site-packages" not in path
        and "." in name
    }


class GraphResumeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.saver = MemorySaver()
        self.config = {"configurable": {"thread_id": "resume-after-restart"}}
        self.product_search = AsyncMock(return_value="상품 답변")
        self.seller_search = AsyncMock(return_value="판매처 답변")
        self.analysis = AsyncMock(
            return_value=ProductAnalysisResult(answer="분석 답변", docs=["doc"])
        )
        classifier = AsyncMock()
        classifier.ainvoke.return_value = supervisor.SupervisorDecision(
            next="product_search", remaining_order=CAPABILITIES
        )
        purchase_fields = AsyncMock(return_value=buyer_graph.PurchaseExtractionResult())
        products = [{"name": "나이키 머큐리얼"}, {"name": "나이키 팬텀"}]
        sellers = [{"name": "크레이지11"}, {"name": "사커붐"}]
        # 조건 추출은 LLM만 바꿔 실제 노드가 저장하는 값을 검사한다
        llm = MagicMock()
        llm.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=condition_extraction.ExtractionResult(
                intent="shopping",
                requested_capabilities=CAPABILITIES,
                conditions=condition_extraction.ExtractedConditions(
                    brand="나이키",
                    budget="10만원대",
                    surface="TF",
                    product_name="머큐리얼",
                ),
            )
        )
        for target, name, value in [
            (condition_extraction, "llm", llm),
            (buyer_graph, "save_user_memory", AsyncMock(return_value={})),
            (buyer_graph, "_extract_purchase_fields", purchase_fields),
            (supervisor, "_get_supervisor_classifier", lambda: classifier),
            (workers, "product_search_agent", self.product_search),
            (workers, "_parse_products", AsyncMock(return_value=products)),
            (workers, "seller_search_agent", self.seller_search),
            (workers, "_parse_sellers", AsyncMock(return_value=sellers)),
            (workers, "product_analysis_agent", self.analysis),
            (
                workers,
                "build_analysis_cards_from_docs",
                lambda docs, limit: [ANALYSIS_CARD],
            ),
        ]:
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _new_graph(self):
        return buyer_graph._build_graph(self.saver, InMemoryStore())

    async def _start(self):
        return await self._new_graph().ainvoke(
            {
                "session_id": "s",
                "user_id": "u",
                "messages": [HumanMessage(content="추천하고 판매처 찾아 비교해줘")],
            },
            config=self.config,
        )

    async def _resume(self, message: str):
        """재시작한 서버처럼 새 그래프가 저장된 상태를 읽어 이어간다."""
        graph = self._new_graph()
        snapshot = await graph.aget_state(self.config)
        self.assertTrue(snapshot.interrupts, "새 그래프가 멈춘 상태를 찾지 못함")
        return await graph.ainvoke(Command(resume=message), config=self.config)

    async def test_resumes_every_review_with_new_graph(self):
        result = await self._start()
        self.assertEqual(result["__interrupt__"][0].value["type"], "ps_review")

        result = await self._resume("1")
        self.assertEqual(result["selected_series"], "나이키 머큐리얼")
        self.assertEqual(result["__interrupt__"][0].value["type"], "ss_review")

        result = await self._resume("1")
        self.assertEqual(result["selected_seller"]["crawler_code"], "crazy11")
        self.assertEqual(result["__interrupt__"][0].value["type"], "pa_review")

        result = await self._resume("1")
        self.assertNotIn("__interrupt__", result)
        self.assertEqual(result["selected_product"]["url"], ANALYSIS_CARD["url"])

        # 재개할 때 저장된 검색 결과를 쓰고, 검색을 다시 실행하지 않는다
        self.product_search.assert_awaited_once()
        self.seller_search.assert_awaited_once()
        self.analysis.assert_awaited_once()

    async def test_checkpoint_has_no_project_class(self):
        """저장 데이터에 이 저장소의 모듈 경로가 있으면 파일을 옮긴 뒤 읽지 못할 수 있다."""
        await self._start()
        for _ in CAPABILITIES:
            await self._resume("1")

        stored = _stored_bytes(
            [dict(self.saver.storage), dict(self.saver.writes), dict(self.saver.blobs)]
        )
        # 클래스가 저장될 때 모듈 경로가 남는지 확인하는 대조군
        self.assertIn(b"langchain_core.messages", stored)
        modules = _project_modules()
        self.assertIn(workers.__name__, modules)
        leaked = {name for name in modules if name.encode() in stored}
        self.assertEqual(leaked, set())

    async def test_node_and_task_names_are_stable(self):
        graph = self._new_graph()
        self.assertEqual(set(graph.nodes) - {"__start__"}, NODE_NAMES, RENAME_WARNING)

        names = set()
        real_task = workers.task

        def recording_task(*args, name, **kwargs):
            names.add(name)
            return real_task(*args, name=name, **kwargs)

        with patch.object(workers, "task", recording_task):
            await self._start()
            await self._resume("1")
            await self._resume("1")
        self.assertEqual(names, SEARCH_TASKS, RENAME_WARNING)


if __name__ == "__main__":
    unittest.main()
