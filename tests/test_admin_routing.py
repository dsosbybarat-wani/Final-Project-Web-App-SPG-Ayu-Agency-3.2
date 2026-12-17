import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest


class AdminRoutingTests(unittest.TestCase):
    def test_sidebar_admin_entry_opens_admin_login(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "reportspg.py"))

        app.run()
        admin_button = next(
            button for button in app.button if button.label == "🔐 Masuk Panel Admin"
        )
        admin_button.click()
        app.run()

        self.assertEqual(app.query_params["page"], "admin")
        input_labels = [widget.label for widget in app.text_input]
        self.assertIn("Kata Sandi Admin", input_labels)
        self.assertFalse(app.exception)

    def test_admin_url_shows_admin_login_even_with_active_spg_session(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "reportspg.py"))
        app.query_params["page"] = "admin"
        app.session_state["logged_in"] = True
        app.session_state["admin_logged_in"] = False

        app.run()

        input_labels = [widget.label for widget in app.text_input]
        self.assertIn("Kata Sandi Admin", input_labels)
        self.assertFalse(app.exception)

    def test_admin_logout_returns_to_main_spg_supervisi_login(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "reportspg.py"))
        app.query_params["page"] = "admin"
        app.session_state["logged_in"] = True
        app.session_state["admin_logged_in"] = True
        app.session_state["admin_view"] = "Dashboard"

        app.run(timeout=30)
        logout_button = next(
            button for button in app.button if button.label == "🔒 Keluar Mode Admin"
        )
        logout_button.click()
        app.run(timeout=30)

        button_labels = [button.label for button in app.button]
        input_labels = [widget.label for widget in app.text_input]
        self.assertNotIn("page", app.query_params)
        self.assertFalse(app.session_state["logged_in"])
        self.assertFalse(app.session_state["admin_logged_in"])
        self.assertIn("📝 Masuk sebagai SPG", button_labels)
        self.assertIn("👀 Masuk sebagai Supervisi", button_labels)
        self.assertNotIn("Kata Sandi Admin", input_labels)
        self.assertFalse(app.exception)

    def test_today_schedule_menu_shows_today_assignments_page(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "reportspg.py"))
        app.query_params["page"] = "admin"
        app.session_state["admin_logged_in"] = True
        app.session_state["admin_view"] = "Dashboard"

        app.run()
        today_button = next(button for button in app.button if button.label == "📅 Hari Ini")
        today_button.click()
        app.run()

        self.assertIn("Jadwal Hari Ini", [element.value for element in app.markdown])
        self.assertFalse(app.exception)

    def test_spg_leaderboard_menu_opens_leaderboard_page(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "reportspg.py"))
        app.query_params["page"] = "admin"
        app.session_state["admin_logged_in"] = True
        app.session_state["admin_view"] = "Dashboard"

        app.run()
        leaderboard_button = next(
            button for button in app.button if button.label == "🏆 Leaderboard SPG"
        )
        leaderboard_button.click()
        app.run()

        self.assertIn("Leaderboard SPG", [element.value for element in app.markdown])
        self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()
