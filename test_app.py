"""Exercise the real Streamlit UI with synthetic inputs and no external services."""

from pathlib import Path
import unittest
from streamlit.testing.v1 import AppTest


def launch():
    return AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=60).run()


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()


class DashboardTests(unittest.TestCase):
    def test_filters_charts_and_scenario(self):
        app = launch()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[1].value, "$35,306.75")
        app.multiselect(key="sectors").select("Technology").run()
        self.assertIn("$15,404.00", "".join(x.value for x in app.html))
        app.segmented_control[0].set_value("Sector").run()
        app.segmented_control[1].set_value("Gain / loss").run()
        self.assertFalse(app.exception)
        self.assertIn("Technology", "".join(x.value for x in app.html))
        app.slider(key="move").set_value(-100).run()
        self.assertEqual(app.metric[1].value, "$6,904.00")
        self.assertEqual(app.session_state["book"].stocks[0].price, 425)
        app.multiselect(key="tickers").select("V").run()
        self.assertTrue(app.info)
        click(app, "Clear filters")
        self.assertFalse(app.exception)
        self.assertIn("$34,456.75", "".join(x.value for x in app.html))

    def test_import_dialog(self):
        app = launch()
        click(app, "Import CSV")
        app.file_uploader[0].upload("bad.csv", b"Ticker\nZ", "text/csv").run()
        self.assertTrue(app.error)
        self.assertEqual(len(app.session_state["book"].stocks), 7)
        data = b"Ticker,Shares,AvgCost,Price\nABC,2,10,11.5"
        app.file_uploader[0].upload("one.csv", data, "text/csv").run()
        click(app, "Use this CSV")
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state["book"].stocks), 1)
        self.assertIn("$23.00", "".join(x.value for x in app.html))


if __name__ == "__main__":
    unittest.main()
