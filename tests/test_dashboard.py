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
        self.page.locator(f"#view-{name}").wait_for(state="visible", timeout=5000)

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

    def test_layer_filters_show_sorted_rows_and_all_labels(self):
        for key, count in [("ODS", 2), ("DWD", 7), ("DWS", 12), ("ADS", 17), ("all", 6)]:
            self.page.locator(f'[data-layer="{key}"]').click()
            chart = self.page.locator("#chartLayers").evaluate("""el => {
                const plot = echarts.getInstanceByDom(el);
                const o = plot.getOption();
                return [o.yAxis[0].data, o.yAxis[0].axisLabel.interval,
                        o.series[0].data.map(d => d.value), plot.getHeight()];
            }""")
            labels, interval, values, height = chart
            self.assertEqual(len(labels), count)
            self.assertEqual(interval, 0)
            self.assertEqual(values, sorted(values, reverse=True))
            self.assertGreaterEqual(height, count * 32)
            if key != "all":
                self.assertTrue(all(label.startswith(key + " · ") for label in labels))
                self.assertIn(key, self.page.locator("#insightLayers").inner_text())

    def test_buyer_ring_tracks_selected_period(self):
        self.view("user")
        for total in [10000, 7720]:
            if total == 7720:
                self.select_range("2014-12-12", "2014-12-12")
            self.page.wait_for_function("""expected => {
                const el = document.getElementById("chartBuyerLevel");
                return echarts.getInstanceByDom(el).getOption().title[0].text === expected;
            }""", arg=f"{total:,}", timeout=3000)
            ring = self.page.locator("#chartBuyerLevel").evaluate("""el => {
                const s = echarts.getInstanceByDom(el).getOption().series[0];
                return [s.radius, s.roseType, s.data.map(d => d.value)];
            }""")
            self.assertNotEqual(ring[0][0], "0%")
            self.assertFalse(ring[1])
            self.assertEqual(sum(ring[2]), total)
            self.assertEqual(self.page.locator("#buyerLegend b").all_text_contents(),
                             [f"{n:,}" for n in ring[2]])

    def test_cross_theme_uses_full_period_and_preserves_date_selection(self):
        self.view("dashboard")
        self.select_range("2014-12-12", "2014-12-12")
        self.view("cross")
        rows = self.page.locator("#crossSegments tbody tr")
        rows.first.wait_for()
        self.assertFalse(self.page.locator("#dateFrom").is_visible())
        self.assertIn("2014-11-18 至 2014-12-18", self.page.locator("#crossPeriod").inner_text())
        self.assertEqual(self.page.locator("#segmentFilters button").count(), 5)
        self.assertIn("#1863", rows.first.inner_text())
        self.page.locator("#segmentFilters button", has_text="浏览未购").click()
        self.assertEqual(rows.count(), 3)
        self.assertIn("#5894", rows.first.inner_text())
        self.assertEqual(self.page.locator("#crossSegments td:last-child").all_text_contents(), ["0"] * 3)
        categories = self.page.locator("#crossCategories tbody tr")
        self.assertEqual(categories.count(), 10)
        self.assertIn("#10533", categories.first.inner_text())
        self.assertIn("3.70%", categories.first.inner_text())
        self.assertIn("37.65%", self.page.locator("#crossHoursSummary").inner_text())
        self.view("dashboard")
        for name in ("dateFrom", "dateTo"):
            field = self.page.locator("#" + name)
            self.assertTrue(field.is_visible())
            self.assertEqual(field.input_value(), "2014-12-12")

    def test_cross_theme_recovers_from_cached_bundle_on_direct_navigation(self):
        root = ROOT / "dashboard"

        def serve(route):
            name = route.request.url.split("dashboard.test/")[1].split("?")[0] or "index.html"
            if name == "data/bundle.js":
                script = (root / name).read_text("utf8")
                route.fulfill(content_type="application/javascript",
                              body=script + "\ndelete window.DW_DATA.cross_theme;")
            else:
                route.fulfill(path=root / name)

        self.page.route("http://dashboard.test/**", serve)
        self.page.goto("http://dashboard.test/#cross")
        self.page.locator("#crossSegments tbody tr").first.wait_for(timeout=5000)
        self.assertEqual(self.page.locator("#segmentFilters button").count(), 5)
        self.assertEqual(self.page.locator("#crossCategories tbody tr").count(), 10)
        self.assertIn("37.65%", self.page.locator("#crossHoursSummary").inner_text())
        self.page.route("**/cross_theme.json", lambda route: route.fulfill(status=404))
        self.page.reload()
        self.page.locator("#crossError").wait_for(timeout=5000)
        self.view("dashboard")
        self.page.locator("#view-dashboard canvas").first.wait_for(timeout=5000)

    def test_all_seven_pages_render(self):
        for view in ["overview", "dashboard", "funnel", "retention", "product", "user", "cross"]:
            with self.subTest(view=view):
                self.view(view)
                self.page.locator(f"#view-{view} canvas").first.wait_for(timeout=5000)


if __name__ == "__main__":
    unittest.main()
