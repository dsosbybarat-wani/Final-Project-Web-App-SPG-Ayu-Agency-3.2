import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reportspg import (
    GEO_TAG_ALLOW_OUTSIDE,
    GEO_TAG_REQUIRE_POLYGON,
    can_submit_spg_sale,
    load_geo_tag_mode,
    save_geo_tag_mode,
)


class GeoTagSettingsTests(unittest.TestCase):
    def test_missing_setting_defaults_to_polygon_required(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "reportspg.GEO_TAG_SETTINGS_FILE",
                str(Path(temporary_directory) / "geotag.json"),
            ):
                self.assertEqual(load_geo_tag_mode(), GEO_TAG_REQUIRE_POLYGON)

    def test_saved_setting_is_loaded(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "geotag.json"
            with patch("reportspg.GEO_TAG_SETTINGS_FILE", str(path)):
                save_geo_tag_mode(GEO_TAG_ALLOW_OUTSIDE)
                self.assertEqual(json.loads(path.read_text())["mode"], GEO_TAG_ALLOW_OUTSIDE)
                self.assertEqual(load_geo_tag_mode(), GEO_TAG_ALLOW_OUTSIDE)

    def test_submission_obeys_selected_geofence_mode(self):
        self.assertTrue(can_submit_spg_sale(GEO_TAG_REQUIRE_POLYGON, True, True))
        self.assertFalse(can_submit_spg_sale(GEO_TAG_REQUIRE_POLYGON, True, False))
        self.assertFalse(can_submit_spg_sale(GEO_TAG_REQUIRE_POLYGON, False, True))
        self.assertTrue(can_submit_spg_sale(GEO_TAG_ALLOW_OUTSIDE, True, False))
        self.assertFalse(can_submit_spg_sale(GEO_TAG_ALLOW_OUTSIDE, False, False))

    def test_invalid_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            save_geo_tag_mode("invalid")


if __name__ == "__main__":
    unittest.main()
