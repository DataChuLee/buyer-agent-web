"""상품 규칙: 브랜드·시리즈·지면·가격 표와, 상품명·사용자 질의에서 그 값을 읽는 함수."""

from __future__ import annotations

import re
from typing import Any

BOOT_SURFACE_KEYWORDS = (
    "AG-PRO",
    "FG/MG",
    "FG/AG",
    "HG/AG",
    "AG PRO",
    "MG",
    "HG",
    "FG",
    "AG",
    "TF",
    "IC",
)


BOOT_TEXT_KEYWORDS = (
    "축구화",
    "풋살화",
    "터프",
    "인조잔디",
    "천연잔디",
)


NON_BOOT_KEYWORDS = (
    "타월",
    "저지",
    "유니폼",
    "양말",
    "스타킹",
    "볼",
    "공",
    "가방",
    "슬리퍼",
    "장갑",
    "트레이닝",
    "반팔",
    "쇼츠",
    "팬츠",
    "자켓",
    "후디",
    "모자",
    "ACG",
)


BRAND_RULES = {
    "나이키": ("나이키", "nike"),
    "아디다스": ("아디다스", "adidas"),
    "푸마": ("푸마", "puma"),
    "미즈노": ("미즈노", "mizuno"),
    "뉴발란스": ("뉴발란스", "new balance", "newbalance"),
}


SERIES_PATTERNS = (
    (
        "머큐리얼 수퍼플라이",
        (
            "머큐리얼 수퍼플라이",
            "머큐리얼 슈퍼플라이",
            "mercurial superfly",
            "superfly",
        ),
    ),
    ("머큐리얼 베이퍼", ("머큐리얼 베이퍼", "mercurial vapor", "vapor")),
    ("머큐리얼", ("머큐리얼", "mercurial")),
    ("팬텀", ("팬텀", "phantom")),
    ("티엠포 레전드", ("티엠포 레전드", "tiempo legend")),
    ("티엠포 마에스트로", ("티엠포 마에스트로", "tiempo maestro")),
    ("티엠포", ("티엠포", "tiempo")),
    ("프레데터", ("프레데터", "predator")),
    ("F50", ("f50",)),
    ("코파", ("코파", "copa")),
    ("퓨쳐", ("퓨쳐", "퓨처", "future")),  # 사용자·판매처 상품명은 대부분 "퓨처" 표기
    ("울트라", ("울트라", "ultra")),
    ("모렐리아", ("모렐리아", "morelia")),
)


# 이 카탈로그 도메인에서는 시리즈명이 브랜드 전용(exclusive)이므로, raw_name에 브랜드 텍스트가
# 없는 캐시 상품(브랜드 필드 자체가 없음)도 시리즈명만으로 브랜드를 안전하게 추론할 수 있다.
SERIES_BRAND: dict[str, str] = {
    "머큐리얼 수퍼플라이": "나이키",
    "머큐리얼 베이퍼": "나이키",
    "머큐리얼": "나이키",
    "팬텀": "나이키",
    "티엠포 레전드": "나이키",
    "티엠포 마에스트로": "나이키",
    "티엠포": "나이키",
    "프레데터": "아디다스",
    "F50": "아디다스",
    "코파": "아디다스",
    "퓨쳐": "푸마",
    "울트라": "푸마",
    "모렐리아": "미즈노",
}


# 브랜드가 정해졌을 때 물어볼 수 있는 큐레이션 시리즈 목록 (SERIES_BRAND의 역인덱스).
# 뉴발란스처럼 큐레이션 시리즈가 없는 브랜드는 키 자체가 없다 — 호출측이 빈 리스트로 받고
# 자유검색으로 폴백한다.
SERIES_OPTIONS_BY_BRAND: dict[str, list[str]] = {}
for _series, _brand in SERIES_BRAND.items():
    SERIES_OPTIONS_BY_BRAND.setdefault(_brand, []).append(_series)
del _series, _brand


def series_options_for_brand(brand: str | None) -> list[str]:
    return SERIES_OPTIONS_BY_BRAND.get(str(brand or ""), [])


def compact_spaces(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def parse_krw_price(value: str) -> int | None:
    match = re.search(r"(\d{1,3}(?:,\d{3})+|\d{4,7})", str(value or ""))
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def coerce_verified_price(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    price: int | None
    if isinstance(value, (int, float)):
        price = int(value)
    else:
        price = parse_krw_price(str(value))
    return price if price is not None and price > 0 else None


def extract_price_values(text: str) -> list[int]:
    values: set[int] = set()
    normalized = str(text or "")
    for match in re.finditer(r"(?<!\d)(\d{1,3}(?:,\d{3})+|\d{5,7})\s*원", normalized):
        values.add(int(match.group(1).replace(",", "")))
    for match in re.finditer(r"(\d+)\s*만\s*(\d+)\s*천\s*원?", normalized):
        values.add(int(match.group(1)) * 10000 + int(match.group(2)) * 1000)
    for match in re.finditer(r"(\d+(?:\.\d+)?)\s*만\s*원?", normalized):
        values.add(int(float(match.group(1)) * 10000))
    return sorted(value for value in values if value > 0)


def extract_requested_price_range(query: str) -> tuple[int, int] | None:
    normalized = str(query or "").replace(",", "")
    if match := re.search(r"(\d+)\s*만\s*원?\s*이하", normalized):
        return 0, int(match.group(1)) * 10000
    if match := re.search(r"(\d+)\s*만\s*원?\s*이상", normalized):
        return int(match.group(1)) * 10000, 9_999_999
    if match := re.search(r"(\d+)\s*만\s*원?\s*대", normalized):
        amount = int(match.group(1))
        upper_man = amount + 10 if amount % 10 == 0 else amount + 1
        return amount * 10000, upper_man * 10000 - 1
    if match := re.search(r"(\d{5,7})\s*원?\s*대", normalized):
        amount = int(match.group(1))
        return amount, amount + 99_999
    return None


def requested_brand_aliases(query: str) -> tuple[str, ...]:
    lowered = str(query or "").lower()
    for aliases in BRAND_RULES.values():
        if any(alias.lower() in lowered for alias in aliases):
            return aliases
    return ()


def requested_series_name(query: str) -> str | None:
    """쿼리에서 요청된 시리즈의 canonical 이름만 반환한다(모델 번호 없이).

    `extract_series_name()`은 상품명(raw_name) 파싱용으로 별칭 뒤에 오는 숫자를
    모델 번호로 붙이는데, 쿼리 문장에는 "10만원대"처럼 시리즈와 무관한 숫자가
    바로 뒤에 올 수 있어 그대로 재사용하면 오탐(예: "머큐리얼 10")이 발생한다.
    """
    lowered = str(query or "").lower()
    for canonical, aliases in SERIES_PATTERNS:
        if any(alias.lower() in lowered for alias in aliases):
            return canonical
    return None


def upper_name(value: str) -> str:
    return str(value or "").upper().replace("AG PRO", "AG-PRO")


def surface_matches_query(product_surface: str | None, query: str) -> bool:
    requested = [
        surface for surface in BOOT_SURFACE_KEYWORDS if surface in upper_name(query)
    ]
    if not requested:
        return True
    if not product_surface:
        return False
    product_surface = product_surface.upper()
    for surface in requested:
        surface = surface.replace("AG PRO", "AG-PRO")
        if (
            surface == product_surface
            or surface in product_surface
            or product_surface.startswith(surface)
        ):
            return True
    return False


def has_non_boot_keyword(raw_name: str) -> bool:
    lowered = str(raw_name or "").lower()
    return any(keyword.lower() in lowered for keyword in NON_BOOT_KEYWORDS)


def detect_brand(item: dict[str, Any]) -> str | None:
    text = f"{item.get('brand') or ''} {item.get('raw_name') or ''}".lower()
    for brand, aliases in BRAND_RULES.items():
        if any(alias.lower() in text for alias in aliases):
            return brand
    return item.get("brand") or None


def extract_surface(raw_name: str) -> str | None:
    upper = upper_name(raw_name)
    for surface in BOOT_SURFACE_KEYWORDS:
        normalized = surface.replace("AG PRO", "AG-PRO")
        if normalized in upper:
            return "AG-PRO" if normalized == "AG-PRO" else normalized
    return None


def extract_category(raw_name: str, surface: str | None) -> str | None:
    lowered = str(raw_name or "").lower()
    if "풋살" in lowered or surface in {"TF", "IC"}:
        return "풋살화"
    if "축구" in lowered or surface in {
        "FG",
        "AG",
        "AG-PRO",
        "MG",
        "FG/MG",
        "FG/AG",
        "HG/AG",
    }:
        return "축구화"
    return None


def is_boot_product(item: dict[str, Any]) -> bool:
    raw_name = str(item.get("raw_name") or "")
    if has_non_boot_keyword(raw_name):
        return False
    upper = upper_name(raw_name)
    lowered = raw_name.lower()
    return any(
        surface.replace("AG PRO", "AG-PRO") in upper
        for surface in BOOT_SURFACE_KEYWORDS
    ) or any(keyword.lower() in lowered for keyword in BOOT_TEXT_KEYWORDS)


def extract_series_name(raw_name: str) -> str | None:
    """상품명에서 시리즈명(예: "머큐리얼 베이퍼")을 판별한다.

    세대 번호(예: "16")는 일부러 붙이지 않는다 — "시리즈" 추천은 제품(SKU) 단위가 아니라
    라인업 단위여야 하므로, 세대가 달라도 같은 시리즈로 묶여 dedupe되게 한다.
    """
    lowered = str(raw_name or "").lower()
    for canonical, aliases in SERIES_PATTERNS:
        if any(alias.lower() in lowered for alias in aliases):
            return canonical
    return None


_EXCLUDE_CLAUSE_RE = re.compile(r"\s*exclude\s*:.*$", re.IGNORECASE)


def strip_exclude_clause(query: str) -> str:
    """workers.py가 재시도 시 붙이는 "exclude: A, B" 절을 제거한다.

    제거하지 않으면 거절된 시리즈명이 그 절 안에 그대로 남아있어, 뒤이은 substring
    매칭(requested_series_name 등)이 "제외해달라"는 이름을 오히려 검색 키워드로
    골라버려 방금 거절한 시리즈가 캐시에서 다시 나오는 문제가 생긴다.
    """
    return _EXCLUDE_CLAUSE_RE.sub("", str(query or ""))


def excluded_series_names(query: str) -> set[str]:
    """ "exclude: A, B" 절에서 제외 대상 시리즈명 집합을 뽑아 classify_product_item()이
    해당 시리즈를 명시적으로 걸러내는 데 쓴다(그동안은 Tavily 쿼리 문구로만 힌트를 줬을 뿐,
    실제로 걸러내는 필터가 없었다).

    콤마로 분리하지 않고 SERIES_PATTERNS 별칭의 substring 매칭으로 찾는다 — workers.py가
    "exclude: A, B" 뒤에 항상 " 축구화 추천"을 덧붙이므로, 콤마 분리 방식은 마지막 이름에
    그 접미사가 붙어버려(예: "머큐리얼 베이퍼 축구화 추천") 정확히 일치하지 않는다.
    """
    match = re.search(r"exclude\s*:\s*(.*)$", str(query or ""), re.IGNORECASE)
    if not match:
        return set()
    segment = match.group(1).lower()
    matched = {
        canonical
        for canonical, aliases in SERIES_PATTERNS
        if any(alias.lower() in segment for alias in aliases)
    }
    # "머큐리얼 베이퍼"가 명시됐을 때 일반 "머큐리얼"까지 함께 매칭되어 수퍼플라이까지
    # 과잉 제외되지 않도록, 더 구체적인 하위 시리즈가 있으면 상위 canonical만 제거한다.
    return {
        canonical
        for canonical in matched
        if not any(
            other != canonical and other.startswith(canonical) for other in matched
        )
    }


def requested_brand_name(query: str) -> str | None:
    """쿼리에 언급된 브랜드의 canonical 이름만 반환한다(별칭 튜플이 아니라)."""
    lowered = str(query or "").lower()
    for brand, aliases in BRAND_RULES.items():
        if any(alias.lower() in lowered for alias in aliases):
            return brand
    return None


def query_requests_surface(query: str) -> bool:
    upper = upper_name(query)
    return any(
        surface.replace("AG PRO", "AG-PRO") in upper
        for surface in BOOT_SURFACE_KEYWORDS
    )


# 벡터DB에 넣지 않고, 이미 들어간 것은 검색에서 빼는 비축구화 상품.
# '양말/주걱/인솔/쌕'은 축구화 사은품 표기("전용쌕/주걱/양말")로 상품명에 흔해 넣지 않는다.
NON_SHOE_NAME_KEYWORDS = (
    "장갑",
    "글러브",
    "축구공",
    "풋살공",
    "볼백",
    "신가드",
    "보호대",
    "스타킹",
    "유니폼",
    "저지",
    "쇼츠",
    "반바지",
    "트레이닝복",
    "자켓",
    "재킷",
    "바람막이",
    "셔츠",
    "타이즈",
    "워머",
    "백팩",
    "가방",
    "토트백",
    "더플백",
    "슬리퍼",
    "매트",
    "반팔",
    "긴팔",
    "팬츠",
)


def is_non_shoe_name(name: Any) -> bool:
    text = str(name or "")
    # "티"는 티엠포 같은 이름에도 들어 있어 따로 떨어진 단어일 때만 의류로 본다
    return any(k in text for k in NON_SHOE_NAME_KEYWORDS) or bool(
        re.search(r"(?<!\S)티(?!\S)", text)
    )
