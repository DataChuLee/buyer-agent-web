"""
warmup_crawler.py
=================
서버 시작 때와 이후 1시간마다 인기 키워드 × 셀러 × 가격대 조합을 사전에 크롤·인덱싱한다.
사용자 요청이 도착했을 때 ChromaDB 에 이미 데이터가 있으면 Playwright 크롤(5~30s/셀러)을
건너뛰고 RAG + LLM 응답만 실행되어 콜드 스타트 latency 가 5초 미만으로 줄어든다.

- 키워드 정의: `backend/warmup_keywords.yaml`
- 이미 레지스트리 TTL(24h) 내 인덱싱된 조합은 `crawl_and_index` 가 자동 스킵.
"""

from __future__ import annotations

import asyncio
import os
import time
import traceback
from typing import Any

import yaml

from app.crawling.crawl_and_index import crawl_and_index
from app.crawling.crawl_registry import is_already_indexed, recently_failed

_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_YAML_PATH = os.path.join(_BACKEND_DIR, "warmup_keywords.yaml")

CHECK_INTERVAL_SECONDS = 60 * 60
_ATTEMPT_TTL_SECONDS = 24 * 60 * 60
_attempted_at: dict[tuple[str, str, tuple[int, int]], float] = {}


def _load_yaml(path: str) -> dict[str, Any]:
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as fp:
        data = yaml.safe_load(fp) or {}
    if not isinstance(data, dict):
        return {}
    return data


async def _warm_seller(seller: str, keyword: str, band: tuple[int, int]) -> None:
    key = (seller, keyword, band)
    if await asyncio.to_thread(is_already_indexed, [seller], keyword, *band):
        return
    # 결과가 0건인 조합은 레지스트리에 남지 않으므로, 매시간 다시 크롤하지 않게 여기서 기억한다
    done_at = _attempted_at.get(key)
    if done_at is not None and time.monotonic() - done_at < _ATTEMPT_TTL_SECONDS:
        return
    try:
        result = await crawl_and_index.ainvoke(
            {
                "sellers": [seller],
                "product_keyword": keyword,
                "min_price": band[0],
                "max_price": band[1],
            }
        )
        print(f"[warmup] {seller} {keyword} {band[0]}~{band[1]} → {result[:120]}")
    except Exception as exc:
        print(f"[warmup] 실패: {seller} {keyword} {band[0]}~{band[1]} — {exc}")
        traceback.print_exc()
        return
    # 접속에 실패한 판매처는 다음 주기에 다시 시도한다
    if not recently_failed(seller):
        _attempted_at[key] = time.monotonic()


async def warmup(yaml_path: str | None = None) -> None:
    """YAML 의 keyword × price_band 조합을 차례로, 판매처는 동시에 크롤한다.

    판매처별로 나눠 부르므로 한 곳이 실패해도 나머지의 24시간 기록이 유지된다.
    예외가 나도 다음 조합을 계속 진행 — 워밍업은 best-effort.
    """
    path = yaml_path or DEFAULT_YAML_PATH
    config = _load_yaml(path)
    keywords: list[str] = list(config.get("keywords") or [])
    sellers: list[str] = list(config.get("sellers") or [])
    price_bands: list[list[int]] = list(config.get("price_bands") or [])

    if not (keywords and sellers and price_bands):
        print(f"[warmup] 설정이 비어 있음 — 스킵 (path={path})")
        return

    for keyword in keywords:
        for band in price_bands:
            if not (isinstance(band, list) and len(band) == 2):
                continue
            prices = (int(band[0]), int(band[1]))
            await asyncio.gather(
                *(_warm_seller(seller, keyword, prices) for seller in sellers)
            )

    print("[warmup] 완료")


async def run_periodic_warmup() -> None:
    """1시간마다 만료된 조합만 다시 크롤한다. 24시간 주기로 돌면 만료 직전인 조합을 하루 더 건너뛴다."""
    while True:
        try:
            await warmup()
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    asyncio.run(warmup())
