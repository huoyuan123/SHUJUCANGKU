"""Browser regressions pinned to independently checked historical data."""
from pathlib import Path
import unittest

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1440, "height": 1000})
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto((ROOT / "dashboard/index.html").as_uri(), wait_until="load")
        self.page.wait_for_selector("#qualityList .q-item")

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.page.close()

    def select_range(self, start, end):
        self.page.locator("#dateFrom").fill(start)
        self.page.locator("#dateTo").fill(end)
        self.page.locator("#dateTo").dispatch_event("change")

    def view(self, name):
        self.page.locator(f'[data-view="{name}"]').click()

    def test_single_day_funnel_uses_selected_day(self):
        self.view("funnel")
        self.select_range("2014-12-12", "2014-12-12")
        counts = self.page.locator("#funnelSteps .fstep-users").all_text_contents()
        self.assertEqual(counts, ["7,718 人", "5,477 人", "4,970 人", "3,896 人"])

    def test_activity_bucket_does_not_include_ten_or_more_days(self):
        self.view("retention")
        self.select_range("2014-11-18", "2014-12-17")
        result = self.page.evaluate("""() => {
            const o = echarts.getInstanceByDom(document.getElementById('chartActivity')).getOption();
            return Object.fromEntries(o.xAxis[0].data.map((label,i)=>[label,o.series[0].data[i].value]));
        }""")
        self.assertEqual(result["8-9 天"], 433)
        self.assertEqual(result["10-19 天"] + result["20 天及以上"], 8576)
        self.assertEqual(sum(result.values()), 9988)

    def test_overview_reports_all_warehouse_tables(self):
        text = self.page.locator("#layerCards").inner_text()
        self.assertIn("2 张表", text)
        self.assertIn("7 张表", text)
        self.assertIn("12 张表", text)
        self.assertIn("17 张", text)

    def test_all_six_pages_render(self):
        for view in ["overview", "dashboard", "funnel", "retention", "product", "user"]:
            with self.subTest(view=view):
                self.view(view)
                self.assertGreater(self.page.locator(f"#view-{view} canvas").count(), 0)


if __name__ == "__main__":
    unittest.main()
