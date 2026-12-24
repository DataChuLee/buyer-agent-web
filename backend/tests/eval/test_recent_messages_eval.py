"""오래전에 말한 정보를 기억하는지 실제 LLM으로 평가한다 (docs/specs/recent-messages.md).

실행: cd backend && python -m pytest tests/eval -m eval -s
비용이 들고 OPENAI_API_KEY가 필요하다. 바꾸기 전 점수는 app/agent/graph.py만 이전 커밋
버전으로 되돌려 실행하면 잴 수 있다 (저장된 그래프 이름만 사용한다).
"""

import asyncio
import json
import os
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

CASES = [
    json.loads(line)
    for line in Path(__file__)
    .with_name("recent_messages.jsonl")
    .read_text(encoding="utf-8")
    .splitlines()
]
PASS_LINE = 11
# 잊은 채 여러 값을 나열한 답을 거르려고, 답변에 처음 나온 값만 정답과 비교한다
FIRST_VALUE = {
    "포지션": r"공격수|윙어|미드필더|수비수|골키퍼",
    "브랜드": r"나이키|아디다스|푸마|미즈노",
    "예산": r"\d[\d,]*\s*만|\d[\d,]{3,}",
    "지면": r"FG|AG|TF|HG|IC|SG|MG|천연\s*잔디|인조\s*잔디|맨땅|풋살",
}
# 정보를 말한 뒤 나누는 다른 대화. 질문과 답변을 합쳐 14개라 최근 메시지 10개 밖으로 밀려난다.
# 포지션·예산·지면을 말하지 않는다. 다른 값을 언급하는 질문은 문항의 extra로 넣는다.
FILLERS = [
    "안녕, 오늘 날씨 좋다",
    "축구화 끈은 어떻게 묶는 게 좋아?",
    "축구화 세척은 어떻게 해?",
    "요즘 재미있는 취미 있어?",
    "가죽 축구화 관리법 알려줘",
    "축구화는 얼마나 오래 신을 수 있어?",
    "고마워, 도움이 됐어",
]


async def _no_search(state) -> Command:
    """잘못 분류돼도 실제 검색·크롤링을 하지 않고 턴을 끝낸다."""
    return Command(goto="queue_user_memory_save")


async def _ask_after_long_chat(case: dict) -> str:
    from app.agent import graph as buyer_graph

    with patch.object(buyer_graph, "supervisor_node", _no_search):
        app = buyer_graph._build_graph(MemorySaver(), InMemoryStore())
    config = {"configurable": {"thread_id": "eval"}}
    result: dict = {}
    extra = [case["extra"]] if "extra" in case else []
    for message in [case["fact"], *extra, *FILLERS, case["question"]]:
        result = await app.ainvoke(
            {"user_id": "eval", "messages": [HumanMessage(content=message)]}, config
        )
        await asyncio.gather(*list(buyer_graph._pending_memory_saves))
    return str(result["messages"][-1].content)


def _remembered(case: dict, answer: str) -> bool:
    first = re.search(FIRST_VALUE[case["source"]], answer)
    return first is not None and re.sub(r"\s", "", first.group()) in case["expected"]


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("수비수시니 안정적인 신발이 좋아요. 공격수와 달리...", True),
        ("공격수, 미드필더, 수비수마다 다릅니다.", False),
        ("포지션을 알려주세요.", False),
    ],
)
def test_grader_checks_the_first_value(answer, expected):
    case = {"source": "포지션", "expected": ["수비수"]}
    assert _remembered(case, answer) is expected


@pytest.mark.eval
def test_facts_from_old_messages_are_remembered():
    if os.environ.get("OPENAI_API_KEY", "test-key") == "test-key":
        pytest.skip("실제 OPENAI_API_KEY가 필요합니다")

    async def run_all() -> list[str]:
        return await asyncio.gather(*map(_ask_after_long_chat, CASES))

    score = 0
    for case, answer in zip(CASES, asyncio.run(run_all())):
        passed = _remembered(case, answer)
        score += passed
        print(f"[{'PASS' if passed else 'FAIL'}] {case['question']} -> {answer[:120]}")
    print(f"{score}/{len(CASES)}")
    assert score >= PASS_LINE
