"""docs/specs/backend-hardening.md의 인수조건 (LLM·외부 접속 없음)."""

import asyncio
import os
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from langchain_core.messages import AIMessage, HumanMessage

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGSMITH_TRACING", "false")

from app.agent import condition_extraction, graph, product_analysis_agent  # noqa: E402
from app.agent.product_search_agent import (  # noqa: E402
    format_product_search_results,
    parse_product_markdown_table,
)
from app.agent.shipping_retention import (  # noqa: E402
    REDACTED,
    purge_expired_shipping_info,
    redact_state,
)
from app.agent.thread_activity import chatting, purging  # noqa: E402
from app.api.rate_limit import RateLimiter  # noqa: E402
from app.api.tracing import ContentFreeClient  # noqa: E402
from app.crawling import crawl_and_index, runner, warmup_crawler  # noqa: E402
from app.domain.product_rules import is_non_shoe_name  # noqa: E402
from automation_worker.models import CheckoutSessionPayload  # noqa: E402
from automation_worker.service import (  # noqa: E402
    AgentBrowserCommandRunner,
    AutomationServiceError,
    Crazy11AgentBrowserDriver,
    LocalAutomationService,
)
from tests.fixtures.intent_extraction_cases import INTENT_EXTRACTION_CASES  # noqa: E402

CARD_A = {
    "name": "나이키 머큐리얼 베이퍼 16",
    "seller": "크레이지11",
    "url": "https://www.crazy11.co.kr/a",
    "price": "109,000원",
    "size": "255, 260",
}
CARD_B = {**CARD_A, "name": "나이키 팬텀 GX", "url": "https://www.crazy11.co.kr/b"}
SHIPPING = {
    "recipient_name": "홍길동",
    "phone": "010-1234-5678",
    "address": "서울시 강남구 테헤란로 1",
    "detail_address": "101동 202호",
}


async def longest_pause(coroutine) -> float:
    """coroutine이 도는 동안 이벤트 루프가 가장 오래 멈춘 시간(초)."""
    gaps = [0.0]

    async def beat():
        last = time.perf_counter()
        while True:
            await asyncio.sleep(0.005)
            now = time.perf_counter()
            gaps.append(now - last)
            last = now

    task = asyncio.create_task(beat())
    await asyncio.sleep(0.02)
    await coroutine
    await asyncio.sleep(0.02)
    task.cancel()
    return max(gaps)


class PurchaseTest(unittest.IsolatedAsyncioTestCase):
    async def prepare(self, message, *, from_card=False, **extracted):
        selected = {**(graph._normalize_purchase_product(CARD_A) or {})}
        messages: list = [HumanMessage(content=message, id="m1")]
        if from_card:
            messages.append(AIMessage(content="선택한 상품을 저장했어요."))
        else:
            selected["selected_size"] = "260"
        state = {
            "messages": messages,
            "analysis": None,
            "last_analysis": [CARD_A, CARD_B],
            "selected_product": selected,
            "shipping_info": SHIPPING,
            "session_id": "s",
            "user_id": "u",
        }
        fields = graph.PurchaseExtractionResult(**extracted)
        with patch.object(
            graph, "_extract_purchase_fields", AsyncMock(return_value=fields)
        ):
            return await graph.purchase_prepare_node(
                cast(graph.BuyerAgentStateV2, state)
            )

    async def test_worker_accepts_checkout_session_built_by_api(self):
        result = await self.prepare("260으로 해줘", size="260")
        payload = CheckoutSessionPayload.model_validate(result["checkout_session"])
        self.assertEqual(payload.product.available_size, ["255", "260"])
        self.assertEqual(payload.product.size, "260")

    async def test_choosing_another_product_switches_and_asks_size_again(self):
        for message, extracted in (
            ("두 번째 상품으로 구매할게", {"product_index": 2}),
            ("2번으로 바꿔줘", {"product_index": 2}),
            ("2번 260", {"product_index": 2}),
            ("두 번째가 좋아", {"product_index": 2}),
            (
                "2번으로, 강남역 3번 출구 앞",
                {"product_index": 2, "address": "강남역 3번 출구 앞"},
            ),
            ("팬텀으로 바꿔줘", {"product_name": CARD_B["name"]}),
        ):
            with self.subTest(message=message):
                result = await self.prepare(message, **extracted)
                self.assertEqual(result["selected_product"]["url"], CARD_B["url"])
                self.assertEqual(result["purchase_missing_fields"], ["size"])
                self.assertIn(CARD_B["name"], result["messages"][0].content)

    async def test_ordinal_with_size_prepares_that_product(self):
        result = await self.prepare("두 번째가 좋아 260", product_index=2, size="260")
        self.assertEqual(result["checkout_session"]["product"]["name"], CARD_B["name"])

    async def test_address_number_extracted_twice_does_not_hide_product_number(self):
        result = await self.prepare(
            "2번 260, 강남역 2번 출구",
            product_index=2,
            size="260",
            address="강남역 2번 출구",
            detail_address="2번 출구",
        )
        self.assertEqual(result["checkout_session"]["product"]["name"], CARD_B["name"])

    async def test_similar_names_and_sellers_are_told_apart(self):
        for card, message in (
            ({"name": "나이키 머큐리얼 베이퍼 15"}, "머큐리얼 베이퍼 15로 바꿔줘"),
            ({"name": "나이키 팬텀GX2"}, "팬텀 GX2로 바꿔줘"),
            ({"seller": "사커붐"}, "사커붐 걸로 바꿔줘"),
        ):
            other = {**CARD_B, "name": CARD_A["name"], **card}
            with self.subTest(message=message), patch.dict(CARD_B, other):
                result = await self.prepare(message, product_name=other["name"])
                self.assertEqual(result["selected_product"]["url"], CARD_B["url"])

    async def test_unclear_switch_asks_instead_of_preparing_old_product(self):
        for message, extracted in (
            ("그 노란색 걸로 바꿔줘", {"product_index": 2}),
            ("푸마 퓨처로 바꿔줘", {"product_name": "푸마 퓨처"}),
            ("5번으로 바꿔줘", {"product_index": 5}),
            ("사커붐 걸로 바꿔줘", {}),
            ("푸마 퓨처로 할게", {"product_name": "푸마 퓨처"}),
            ("푸마 퓨처", {"product_name": "푸마 퓨처"}),
            ("3번으로 할게", {"product_index": 3}),
            ("사커붐 걸로 할게", {}),
            ("아니 15로 할게", {"product_index": 2, "size": "15"}),
        ):
            with self.subTest(message=message):
                result = await self.prepare(message, **extracted)
                self.assertEqual(
                    result["purchase_missing_fields"], ["selected_product"]
                )

    async def test_wrong_extraction_from_shipping_answer_keeps_product(self):
        for message, answer in (
            ("270이요", {"size": "270"}),
            ("테헤란로 3번지", {"address": "테헤란로 3번지"}),
            ("강남대로 2번길 16", {"address": "강남대로 2번길 16"}),
            ("강남역 2번 출구 앞", {"address": "강남역 2번 출구 앞"}),
            ("을지로 2번가", {"address": "을지로 2번가"}),
            ("골목 두 번째 집", {"detail_address": "골목 두 번째 집"}),
            ("골목 3번째 집", {"detail_address": "골목 3번째 집"}),
        ):
            with self.subTest(message=message):
                result = await self.prepare(message, product_index=2, **answer)
                self.assertEqual(result["selected_product"]["url"], CARD_A["url"])

    async def test_purchase_stage_ends_when_there_is_nothing_to_choose(self):
        with patch.object(graph, "_resolve_selected_product", return_value=None):
            fields = AsyncMock(return_value=graph.PurchaseExtractionResult())
            with patch.object(graph, "_extract_purchase_fields", fields):
                message = HumanMessage(content="팬텀 구매해줘", id="m")
                result = await graph.purchase_prepare_node(
                    cast(graph.BuyerAgentStateV2, {"messages": [message]})
                )
        self.assertIsNone(result["purchase_status"])

    async def test_card_selection_is_not_undone_by_older_message(self):
        result = await self.prepare(
            "두 번째 제품 분석해줘", from_card=True, product_index=2
        )
        self.assertEqual(result["selected_product"]["url"], CARD_A["url"])
        self.assertEqual(result["purchase_trace"]["message_ids"], [])


class EventLoopTest(unittest.IsolatedAsyncioTestCase):
    async def test_indexing_does_not_block_other_requests(self):
        item = {"seller": "crazy11", "product_name": "머큐리얼 FG", "product_price": 1}
        crawl = AsyncMock(
            return_value={
                "items": [item, {**item, "product_name": "머큐리얼 축구공"}],
                "errors": {},
            }
        )
        indexed = []

        def slow_add(docs):
            indexed.extend(doc.metadata["product_name"] for doc in docs)
            time.sleep(0.3)
            return len(docs)

        args = {
            "sellers": ["crazy11"],
            "product_keyword": "x",
            "min_price": 0,
            "max_price": 1,
        }
        with (
            patch.object(runner, "crawl_multiple_sellers", crawl),
            patch.object(crawl_and_index, "is_already_indexed", return_value=False),
            patch.object(crawl_and_index, "register_crawl"),
            patch.object(crawl_and_index, "_store_raw_items"),
            patch.object(crawl_and_index, "_add_new_documents", slow_add),
        ):
            pause = await longest_pause(crawl_and_index.crawl_and_index.ainvoke(args))
        self.assertLess(pause, 0.2)
        self.assertEqual(indexed, ["머큐리얼 FG"])

    async def test_retrieval_does_not_block_other_requests(self):
        def slow_search(**_kwargs):
            time.sleep(0.3)
            return []

        with (
            patch.object(
                product_analysis_agent,
                "crawl_and_index",
                SimpleNamespace(ainvoke=AsyncMock()),
            ),
            patch.object(
                product_analysis_agent,
                "retrieve_analysis_documents_filtered",
                slow_search,
            ),
        ):
            pause = await longest_pause(
                product_analysis_agent._crawl_and_search_seller(
                    "crazy11", "x", 0, 1, "x"
                )
            )
        self.assertLess(pause, 0.2)


class SlowBrowser(AgentBrowserCommandRunner):
    def __init__(self, error: Exception | None = None):
        super().__init__()
        self.commands: list[list[str]] = []
        self.error = error

    def is_available(self):
        return True

    def close(self, session_id):
        return None

    def run(self, session_id, args, *, expect_json=False, timeout_seconds=None):
        self.commands.append(args)
        time.sleep(0.3)
        if self.error:
            raise self.error
        return {"data": {"snapshot": "주문"}} if expect_json else ""


class AutomationWorkerTest(unittest.IsolatedAsyncioTestCase):
    def service(self, browser):
        service = LocalAutomationService(runner=browser)
        payload = MagicMock(spec=CheckoutSessionPayload)
        payload.product = SimpleNamespace(name="상품")
        service.checkout_sessions["r"] = payload
        service.runs["r"] = service_run()
        return service

    async def test_approving_twice_submits_once_without_blocking(self):
        browser = SlowBrowser()
        service = self.service(browser)

        async def approve_twice_and_cancel():
            return await asyncio.gather(
                service.approve_run("r"),
                service.approve_run("r"),
                service.cancel_run("r"),
                return_exceptions=True,
            )

        outcome: list = []

        async def run():
            outcome.extend(await approve_twice_and_cancel())

        self.assertLess(await longest_pause(run()), 0.2)
        clicks = [args for args in browser.commands if "click" in args]
        self.assertEqual(len(clicks), 1)
        self.assertEqual(outcome[0].status, "submitted")
        self.assertIsInstance(outcome[1], Exception)
        self.assertEqual(service.get_run("r").status, "submitted")

    async def test_unknown_submit_result_cannot_be_approved_again(self):
        service = self.service(SlowBrowser())
        with patch.object(
            Crazy11AgentBrowserDriver, "_finalize", side_effect=TimeoutError
        ):
            run = await service.approve_run("r")
        self.assertEqual(run.status, "needs_manual_intervention")
        with self.assertRaises(Exception):
            await service.approve_run("r")

    async def test_failure_after_clicking_order_is_reported_as_unknown(self):
        browser = SlowBrowser()
        service = self.service(browser)

        def run(_session, args, **_kwargs):
            browser.commands.append(args)
            if "wait" in args:
                raise AutomationServiceError("wait failed")

        with patch.object(browser, "run", run):
            result = await service.approve_run("r")
        self.assertEqual(result.error_code, "submit_result_unknown")
        result = await service.cancel_run("r")
        self.assertEqual(result.status, "needs_manual_intervention")

        browser = SlowBrowser(TimeoutError())
        result = await self.service(browser).approve_run("r")
        self.assertEqual(result.error_code, "submit_result_unknown")
        self.assertEqual(len(browser.commands), 1)

    async def test_browser_close_failure_keeps_submitted_status(self):
        browser = SlowBrowser()
        service = self.service(browser)
        with (
            patch.object(browser, "close", side_effect=TimeoutError),
            self.assertLogs("automation_worker.service", level="ERROR"),
        ):
            result = await service.approve_run("r")
        self.assertEqual(result.status, "submitted")


def service_run():
    from automation_worker.models import AutomationRun

    return AutomationRun(
        id="r",
        checkout_session_id="c",
        seller_code="crazy11",
        approval_boundary="before_payment_submit",
        status="awaiting_final_approval",
        created_at="now",
        updated_at="now",
    )


class TracingTest(unittest.TestCase):
    def test_sent_runs_have_no_conversation_content(self):
        client = ContentFreeClient(
            api_key="x", api_url="http://127.0.0.1:9", auto_batch_tracing=False
        )
        sent: list[bytes] = []

        def capture(*_args, **kwargs):
            sent.append(kwargs["request_kwargs"]["data"])
            return MagicMock()

        secret = "홍길동 010-1234-5678"
        run = {
            "inputs": {"m": secret},
            "outputs": {"m": secret},
            "error": f"ValueError({secret})",
            "events": [{"name": "new_token", "kwargs": {"token": secret}}],
        }
        run_id = "00000000-0000-4000-8000-000000000001"
        with patch.object(client, "request_with_retries", side_effect=capture):
            client.create_run("node", run_type="chain", id=run_id, **cast(Any, run))
            client.update_run(run_id, **cast(Any, run))
        self.assertEqual(len(sent), 2)
        for body in sent:
            text = body.decode() if isinstance(body, bytes) else str(body)
            self.assertNotIn("홍길동", text)
            self.assertNotIn("1234", text)
            self.assertIn("content hidden", text)


class ThreadActivityTest(unittest.IsolatedAsyncioTestCase):
    async def test_chat_waits_for_purge_of_same_conversation_only(self):
        order: list[str] = []

        async def chat(thread_id):
            async with chatting(thread_id):
                order.append(thread_id)

        with purging("a") as acquired:
            self.assertTrue(acquired)
            waiting = asyncio.create_task(chat("a"))
            await asyncio.wait_for(chat("b"), 1)
            self.assertEqual(order, ["b"])
        await asyncio.wait_for(waiting, 1)
        self.assertEqual(order, ["b", "a"])

    async def test_conversation_in_use_is_not_purged(self):
        async with chatting("a"), chatting("a"):
            with purging("a") as acquired:
                self.assertFalse(acquired)
        with purging("a") as acquired:
            self.assertTrue(acquired)


class RetentionTest(unittest.IsolatedAsyncioTestCase):
    def test_only_shipping_messages_are_redacted(self):
        values = {
            "messages": [
                HumanMessage(content="나이키 추천해줘", id="1"),
                HumanMessage(content="길동이", id="2"),
                AIMessage(content="홍길동 님 주문을 준비했어요", id="3"),
            ],
            "shipping_info": SHIPPING,
            "checkout_session": {"shipping_info": SHIPPING},
            "purchase_trace": {"message_ids": ["2"], "updated_at": "x"},
            "selected_series": "머큐리얼",
        }
        result = redact_state(values)
        self.assertEqual(
            [m.content for m in result["messages"]],
            ["나이키 추천해줘", REDACTED, REDACTED],
        )
        self.assertIsNone(result["shipping_info"])
        self.assertIsNone(result["checkout_session"])
        self.assertEqual(result["selected_series"], "머큐리얼")

    @unittest.skipUnless(os.getenv("TEST_POSTGRES_URL"), "실제 Postgres가 있을 때만")
    async def test_expired_shipping_info_leaves_no_trace_in_postgres(self):
        from psycopg import AsyncConnection

        url = os.environ["TEST_POSTGRES_URL"]
        fields = graph.PurchaseExtractionResult(**cast(Any, SHIPPING))
        with (
            patch.dict(os.environ, {"DATABASE_URL": url}),
            patch.object(
                graph, "_extract_purchase_fields", AsyncMock(return_value=fields)
            ),
            patch.object(
                graph,
                "extract_conditions_and_intent",
                AsyncMock(return_value={"intent": "purchase_prepare"}),
            ),
        ):
            app: Any = await graph.build_graph()
            self.addAsyncCleanup(graph._checkpointer_pool.close)
            self.addAsyncCleanup(graph._store_pool.close)
            config = {"configurable": {"thread_id": f"t-{time.time()}"}}
            await app.ainvoke(
                {
                    "messages": [HumanMessage(content=" ".join(SHIPPING.values()))],
                    "session_id": "s",
                    "user_id": "u",
                    "last_analysis": [CARD_A],
                    "selected_series": "머큐리얼",
                },
                config,
            )

            async def leftovers() -> int:
                async with await AsyncConnection.connect(url) as connection:
                    total = 0
                    for table, column in (
                        ("checkpoints", "checkpoint::text::bytea"),
                        ("checkpoint_blobs", "blob"),
                        ("checkpoint_writes", "blob"),
                    ):
                        cursor = await connection.execute(
                            f"SELECT count(*) FROM {table} WHERE thread_id = %s"  # type: ignore[arg-type]
                            f" AND position(%s::bytea in {column}) > 0",
                            (
                                config["configurable"]["thread_id"],
                                "010-1234-5678".encode(),
                            ),
                        )
                        row = await cursor.fetchone()
                        total += row[0] if row else 0
                    return total

            now = datetime.now(timezone.utc)
            self.assertGreater(await leftovers(), 0)
            await purge_expired_shipping_info(app, now + timedelta(hours=23))
            self.assertGreater(await leftovers(), 0)
            with (
                patch.object(
                    type(app), "aupdate_state", AsyncMock(side_effect=OSError)
                ),
                self.assertLogs("app.agent.shipping_retention", level="ERROR"),
            ):
                await purge_expired_shipping_info(app, now + timedelta(hours=25))
            kept = await app.aget_state(config)
            self.assertEqual(kept.values["shipping_info"], SHIPPING)

            thread_id = config["configurable"]["thread_id"]
            async with chatting(thread_id):
                await purge_expired_shipping_info(app, now + timedelta(hours=25))
            self.assertGreater(await leftovers(), 0)

            await purge_expired_shipping_info(app, now + timedelta(hours=25))
            self.assertEqual(await leftovers(), 0)
            snapshot = await app.aget_state(config)
            self.assertEqual(snapshot.values["selected_series"], "머큐리얼")
            self.assertEqual(snapshot.next, ())
            again = await purge_expired_shipping_info(app, now + timedelta(hours=26))
            self.assertEqual(again, 0)


class RateLimitTest(unittest.TestCase):
    def test_eleventh_call_in_a_minute_is_rejected_per_user(self):
        limiter = RateLimiter()
        with (
            patch.dict(os.environ, {"CHAT_RATE_LIMIT_PER_MINUTE": ""}),
            patch("app.api.rate_limit.time.monotonic") as clock,
        ):
            clock.return_value = 100.0
            for _ in range(10):
                limiter.check("a")
            limiter.check("b")
            clock.return_value = 130.0
            with self.assertRaises(HTTPException) as caught:
                limiter.check("a")
            self.assertEqual(caught.exception.status_code, 429)
            self.assertEqual(caught.exception.headers, {"Retry-After": "30"})
            clock.return_value = 160.0
            limiter.check("a")


class StartupTest(unittest.IsolatedAsyncioTestCase):
    async def test_missing_database_url_stops_startup_unless_allowed(self):
        with patch.dict(os.environ, {"DATABASE_URL": "", "ALLOW_IN_MEMORY_STATE": ""}):
            with self.assertRaisesRegex(RuntimeError, "DATABASE_URL"):
                await graph.build_graph()
            os.environ["ALLOW_IN_MEMORY_STATE"] = "1"
            with self.assertLogs("app.agent.graph", level="WARNING"):
                self.assertIsNotNone(await graph.build_graph())


class SearchQualityTest(unittest.IsolatedAsyncioTestCase):
    def test_junior_and_clothing_are_classified(self):
        for name in ("쥬니어 머큐리얼 TF", "주니어 코파", "Junior F50"):
            document = crawl_and_index.item_to_document({"product_name": name})
            self.assertEqual(document.metadata["age_group"], "유소년용", name)
        self.assertTrue(is_non_shoe_name("WE 베이스 티"))
        self.assertFalse(is_non_shoe_name("나이키 티엠포 레전드 10"))

    def test_series_link_is_seller_page_and_survives_parsing(self):
        url = "https://www.crazy11.co.kr/shop/detail.html?id=1&n=축구화 (FG)"
        text = format_product_search_results(
            [{"series_name": "머큐리얼", "product_url": url}], "머큐리얼"
        )
        card = parse_product_markdown_table(text)[0]
        self.assertTrue(card["url"].startswith("https://www.crazy11.co.kr/shop/"))
        self.assertNotRegex(card["url"], r"[\s()]")

    async def requested(self, message, history=()):
        result = condition_extraction.ExtractionResult(
            intent="shopping",
            requested_capabilities=["product_search", "seller_search"],
            conditions=condition_extraction.ExtractedConditions(),
        )
        llm = MagicMock()
        llm.with_structured_output.return_value.ainvoke = AsyncMock(return_value=result)
        messages = [*history, HumanMessage(content=message)]
        with patch.object(condition_extraction, "llm", llm):
            state = cast(graph.BuyerAgentStateV2, {"messages": messages})
            update = await condition_extraction.extract_conditions_and_intent(state)
        return update["requested_capabilities"]

    async def test_seller_search_runs_only_when_user_asked(self):
        both = ["product_search", "seller_search"]
        self.assertEqual(
            await self.requested("미즈노 20만원 이하 HG 축구화 보여줘"),
            ["product_search"],
        )
        self.assertEqual(await self.requested("축구화 추천하고 파는 곳도 알려줘"), both)
        for asks in ("구매 가능한 곳도", "사는 곳도 알려줘", "구매 링크도 줘"):
            self.assertEqual(await self.requested(f"추천해주고 {asks}"), both)
        asked = [HumanMessage(content="추천해주고 어디서 사는지도")]
        self.assertEqual(await self.requested("10만원대로", asked), both)

    def test_labelled_seller_questions_are_recognized(self):
        for case in INTENT_EXTRACTION_CASES:
            if "seller_search" in case["expected_capabilities"]:
                message = case["message"]
                self.assertTrue(condition_extraction._asks_for_seller(message), message)


class WarmupTest(unittest.IsolatedAsyncioTestCase):
    async def test_only_expired_or_failed_combinations_are_crawled_again(self):
        calls: list[str] = []

        async def crawl(args):
            calls.append(args["sellers"][0])
            return "크롤링 결과 없음"

        config = {
            "keywords": ["코파"],
            "sellers": ["fresh", "empty", "down"],
            "price_bands": [[0, 1]],
        }
        with (
            patch.object(warmup_crawler, "_load_yaml", return_value=config),
            patch.object(
                warmup_crawler, "crawl_and_index", SimpleNamespace(ainvoke=crawl)
            ),
            patch.object(
                warmup_crawler, "is_already_indexed", lambda s, *_: s == ["fresh"]
            ),
            patch.object(warmup_crawler, "recently_failed", lambda s: s == "down"),
            patch.dict(warmup_crawler._attempted_at, clear=True),
        ):
            await warmup_crawler.warmup()
            self.assertEqual(sorted(calls), ["down", "empty"])
            calls.clear()
            await warmup_crawler.warmup()
            self.assertEqual(calls, ["down"])


if __name__ == "__main__":
    unittest.main()
