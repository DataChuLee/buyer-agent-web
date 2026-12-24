"""docs/specs/recent-messages.md의 인수조건 (LLM·외부 접속 없음)."""

import asyncio
import os
import sys
import unittest
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGSMITH_TRACING", "false")

from app.agent import condition_extraction, graph  # noqa: E402

CHITCHAT_SYSTEM = "당신은 축구화 구매를 돕는 한국어 챗봇입니다."
GUIDE_SYSTEM = (
    "당신은 축구화 구매 가이드 전문가입니다. "
    "FG/AG/TF/IC 지면 선택, 포지션별 추천, 브랜드 특징, 스터드 종류 등 "
    "일반적인 구매 가이드를 안내합니다. "
    "실제 재고·가격은 알 수 없으므로 상품 검색은 하지 않습니다. "
    "한국어로 답하세요."
)
NAMESPACE = ("users", "u", "profile")
NODES = (graph.chitchat_node, graph.product_guide_node)


def _messages(count: int) -> list:
    return [
        (HumanMessage if i % 2 == 0 else AIMessage)(content=f"메시지{i}")
        for i in range(count)
    ]


async def _store_with(profile: dict) -> InMemoryStore:
    store = InMemoryStore()
    await store.aput(NAMESPACE, "profile", {"kind": "UserProfile", "content": profile})
    return store


class RecentMessagesTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.llm = MagicMock()
        self.llm.ainvoke = AsyncMock(return_value=AIMessage(content="답변"))
        self.extractor = AsyncMock()
        self.extractor.ainvoke.return_value = graph.UserProfile()
        for name, value in [("llm", self.llm), ("_profile_extractor", self.extractor)]:
            patcher = patch.object(graph, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    async def _sent(self, node, store=None, **state: Any) -> tuple[str, list[str]]:
        """LLM에 보낸 (시스템 프롬프트, 대화 메시지)."""
        state = {"user_id": "u", "messages": _messages(1), **state}
        await node(state, store or InMemoryStore())
        system, *messages = self.llm.ainvoke.await_args.args[0]
        return system.content, [m.content for m in messages]

    async def test_answers_send_only_the_last_10_messages(self):
        for node in NODES:
            for count, first in [(30, 20), (11, 1), (10, 0), (3, 0)]:
                with self.subTest(node=node.__name__, count=count):
                    _, sent = await self._sent(node, messages=_messages(count))
                    self.assertEqual(sent, [f"메시지{i}" for i in range(first, count)])

    async def test_profile_save_reads_last_20_messages_and_masks_shipping(self):
        messages = _messages(30)
        messages[28] = HumanMessage(content="전화번호는 010-1234-5678이야")
        await graph.save_user_memory(
            {"user_id": "u", "messages": messages}, InMemoryStore()
        )
        _, *sent = self.extractor.ainvoke.await_args.args[0]
        self.assertEqual(len(sent), 20)
        self.assertEqual(sent[0].content, "메시지10")
        self.assertEqual(sent[18].content, "[purchase pii omitted]")

    async def test_profile_save_keeps_facts_learned_from_older_messages(self):
        store = await _store_with({"position": "공격수"})
        self.extractor.ainvoke.return_value = graph.UserProfile(brand="나이키")
        await graph.save_user_memory({"user_id": "u", "messages": _messages(30)}, store)
        item = await store.aget(NAMESPACE, "profile")
        self.assertEqual(item.value["content"]["position"], "공격수")
        self.assertEqual(item.value["content"]["brand"], "나이키")

    async def test_answers_use_profile_saved_during_the_conversation(self):
        store = await _store_with({"position": "공격수"})
        for node in NODES:
            with self.subTest(node=node.__name__):
                system, _ = await self._sent(node, store, user_profile={})
                self.assertIn("포지션: 공격수", system)

    async def test_profile_and_different_conditions_are_both_sent(self):
        store = await _store_with({"budget": "10만원대", "position": "공격수"})
        for node in NODES:
            with self.subTest(node=node.__name__):
                system, _ = await self._sent(
                    node, store, user_conditions={"budget": "20만원대", "size": "265"}
                )
                self.assertIn("[사용자 프로필] 예산: 10만원대; 포지션: 공격수", system)
                self.assertIn("[이번 대화의 조건] 예산: 20만원대; 사이즈: 265", system)

    async def test_condition_equal_to_profile_is_sent_once(self):
        store = await _store_with({"position": "공격수"})
        system, _ = await self._sent(
            graph.chitchat_node, store, user_conditions={"position": "공격수"}
        )
        self.assertEqual(system.count("공격수"), 1)

    async def test_profile_extraction_is_told_to_skip_values_from_questions(self):
        await graph.save_user_memory(
            {"user_id": "u", "messages": _messages(1)}, InMemoryStore()
        )
        system = self.extractor.ainvoke.await_args.args[0][0].content
        self.assertIn("질문이나 비교에만 나온 브랜드·지면", system)
        self.assertIn("찾아 달라고 한 조건", system)

    async def test_seller_condition_is_sent_as_display_name(self):
        for seller in ("crazy11, soccerboom", "crazy11/soccerboom"):
            system, _ = await self._sent(
                graph.chitchat_node, user_conditions={"seller": seller}
            )
            self.assertIn("크레이지11, 사커붐", system)
            self.assertNotIn("crazy11", system)

    async def test_answers_do_not_change_saved_profile_or_conditions(self):
        store = await _store_with({"position": "공격수"})
        for node in NODES:
            state = {
                "user_id": "u",
                "messages": _messages(30),
                "user_profile": {"brand": "나이키"},
                "user_conditions": {"seller": "crazy11"},
            }
            result = await node(state, store)
            self.assertNotIn("user_profile", result)
            self.assertNotIn("user_conditions", result)
            self.assertEqual(state["user_profile"], {"brand": "나이키"})
            self.assertEqual(state["user_conditions"], {"seller": "crazy11"})

    async def test_profile_from_conversation_start_is_used_when_store_fails(self):
        store = MagicMock()
        store.aget = AsyncMock(side_effect=RuntimeError("db down"))
        for node in NODES:
            with self.subTest(node=node.__name__), self.assertLogs(graph.logger):
                system, _ = await self._sent(
                    node, store, user_profile={"position": "수비수"}
                )
                self.assertIn("수비수", system)

    async def test_slow_profile_store_does_not_block_the_answer(self):
        async def hang(*_args):
            await asyncio.sleep(60)

        store = MagicMock(aget=hang)
        with (
            patch.object(graph, "_PROFILE_LOAD_TIMEOUT_SECONDS", 0.01),
            self.assertLogs(graph.logger),
        ):
            system, _ = await asyncio.wait_for(
                self._sent(
                    graph.chitchat_node, store, user_profile={"position": "수비수"}
                ),
                timeout=5,
            )
        self.assertIn("수비수", system)

    async def test_system_prompt_is_unchanged_without_known_info(self):
        for node, expected in zip(NODES, (CHITCHAT_SYSTEM, GUIDE_SYSTEM)):
            system, _ = await self._sent(node, user_profile={}, user_conditions={})
            self.assertEqual(system, expected)

    async def test_braces_in_profile_are_sent_as_is(self):
        store = await _store_with({"name": "{홍}"})
        for node in NODES:
            system, _ = await self._sent(node, store)
            self.assertIn("{홍}", system)

    async def test_graph_keeps_every_message_and_uses_fresh_profile(self):
        extraction_llm = MagicMock()
        extraction_llm.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=condition_extraction.ExtractionResult(
                intent="product_guide",
                conditions=condition_extraction.ExtractedConditions(),
            )
        )
        store = InMemoryStore()
        app = graph._build_graph(MemorySaver(), store)
        config = {"configurable": {"thread_id": "t"}}
        with patch.object(condition_extraction, "llm", extraction_llm):
            await app.ainvoke({"user_id": "u", "messages": _messages(29)}, config)
            await store.aput(NAMESPACE, "profile", {"content": {"position": "공격수"}})
            result = await app.ainvoke(
                {"user_id": "u", "messages": [HumanMessage(content="스터드는?")]},
                config,
            )
        self.assertEqual(len(result["messages"]), 32)
        system, *sent = self.llm.ainvoke.await_args.args[0]
        self.assertEqual(len(sent), 10)
        self.assertIn("공격수", system.content)
        # 의도 분류에 쓰는 상태의 프로필은 대화 시작 때 값 그대로다
        self.assertEqual(result["user_profile"], {})

    async def test_profile_copied_at_start_does_not_hide_newer_profile(self):
        extraction_llm = MagicMock()
        extraction_llm.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=condition_extraction.ExtractionResult(
                intent="product_guide",
                conditions=condition_extraction.ExtractedConditions(brand="푸마"),
            )
        )
        store = await _store_with({"position": "수비수", "brand": "나이키"})
        app = graph._build_graph(MemorySaver(), store)
        config = {"configurable": {"thread_id": "t"}}
        turn = {"user_id": "u", "messages": [HumanMessage(content="안녕")]}
        with patch.object(condition_extraction, "llm", extraction_llm):
            await app.ainvoke(turn, config)
            first = self.llm.ainvoke.await_args.args[0][0].content
            await store.aput(
                NAMESPACE,
                "profile",
                {"content": {"position": "공격수", "brand": "나이키"}},
            )
            await app.ainvoke(turn, config)
        second = self.llm.ainvoke.await_args.args[0][0].content
        # 말하지 않은 포지션은 이번 대화의 조건이 아니라 프로필로 전달한다
        self.assertIn("[사용자 프로필] 선호 브랜드: 나이키; 포지션: 수비수", first)
        self.assertTrue(first.endswith("[이번 대화의 조건] 브랜드: 푸마"))
        self.assertIn("포지션: 공격수", second)
        self.assertNotIn("수비수", second)


if __name__ == "__main__":
    unittest.main()
