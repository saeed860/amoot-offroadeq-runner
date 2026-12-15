import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "parse_offroadeq_results.py"
SPEC = importlib.util.spec_from_file_location("offroadeq_parser", MODULE_PATH)
PARSER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PARSER)


class ParseOffroadEqTests(unittest.TestCase):
    def test_main_sku_keeps_each_warehouse_offer_and_oem_separate(self):
        page = {
            "sku": "0S1585",
            "url": "https://www.offroadeq.com/search?q=0S1585",
            "pageText": """0S1585, BOLT-PC
Weight Per Unit: 0.1 lbs
OEM List Price:$1.30
Location
Miami, FL (32)
Condition
New Aftermarket
Unit Price
$0.47
Inventory
15,433 available
Location
Visalia, CA (13)
Condition
New Aftermarket
Unit Price
$0.42
Inventory
497 available
"""
        }
        rows = PARSER.parse_page(page)
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["partNumber"] for r in rows}, {"0S1585"})
        self.assertEqual({r["unitPriceUSD"] for r in rows}, {0.47, 0.42})
        self.assertEqual(rows[0]["oemListPriceUSD"], 1.30)
        self.assertEqual(sum(r["quantity"] for r in rows), 15930)

    def test_variant_is_not_relabelled_as_main_sku(self):
        page = {
            "sku": "5P1948",
            "url": "https://www.offroadeq.com/search?q=5P1948",
            "pageText": """5P1948, CONE
OEM List Price:$2,557.93
Location
Miami, FL (32)
Condition
New Aftermarket
Unit Price
$2,175.00
Inventory
4 available
Part Variant: 5P2566, CONE
OEM List Price:$2,100.00
Location
Dallas, TX (33)
Condition
Used
Unit Price
$900.00
Inventory
2 available
"""
        }
        rows = PARSER.parse_page(page)
        self.assertEqual([r["partNumber"] for r in rows], ["5P1948", "5P2566"])
        self.assertEqual(rows[1]["oemListPriceUSD"], 2100.00)
        self.assertEqual(rows[1]["condition"], "Used")

    def test_zero_stock_and_oem_only_are_not_offers(self):
        page = {
            "sku": "ABC123",
            "pageText": """ABC123, TEST PART
OEM List Price:$500.00
Location
Miami, FL (32)
Condition
New Aftermarket
Unit Price
$100.00
Inventory
0 available
"""
        }
        self.assertEqual(PARSER.parse_page(page), [])

    def test_empty_capture_returns_no_offers(self):
        self.assertEqual(PARSER.parse_page({"sku": "195-0329", "pageText": ""}), [])


if __name__ == "__main__":
    unittest.main()
