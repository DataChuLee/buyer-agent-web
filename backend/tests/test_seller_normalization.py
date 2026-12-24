import os
import sys
import unittest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.domain.seller_normalization import (  # noqa: E402
    find_seller_crawlers_in_query,
    find_seller_displays_in_query,
    normalize_seller_crawler,
    normalize_seller_display,
    remove_seller_names,
)


class SellerNormalizationTest(unittest.TestCase):
    def test_display_name_collapses_space_variant(self):
        self.assertEqual(normalize_seller_display("크레이지 11"), "크레이지11")

    def test_crawler_key_collapses_space_variant(self):
        self.assertEqual(normalize_seller_crawler("크레이지 11"), "crazy11")

    def test_query_seller_detection_uses_canonical_display(self):
        sellers = find_seller_displays_in_query(
            "크레이지 11과 사커붐에서 머큐리얼 베이퍼 비교해줘"
        )
        self.assertEqual(sellers, ["크레이지11", "사커붐"])

    def test_query_seller_crawlers_accept_space_variants_in_table_order(self):
        self.assertEqual(
            find_seller_crawlers_in_query("사커붐이랑 크레이지 11, crazy11"),
            ["crazy11", "soccerboom"],
        )
        self.assertEqual(find_seller_crawlers_in_query(""), [])

    def test_remove_seller_names_treats_space_variant_as_same_name(self):
        for name in ("크레이지11", "크레이지 11", "CRAZY11", "사커붐"):
            with self.subTest(name=name):
                self.assertEqual(
                    remove_seller_names(f"{name} 나이키 팬텀").split(),
                    ["나이키", "팬텀"],
                )


if __name__ == "__main__":
    unittest.main()
