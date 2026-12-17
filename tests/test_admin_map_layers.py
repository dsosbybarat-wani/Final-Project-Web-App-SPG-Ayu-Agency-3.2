import unittest
from types import SimpleNamespace

import reportspg


class AdminMapLayerTests(unittest.TestCase):
    def test_map_modes_select_layers_by_stable_ids(self):
        layers = [
            SimpleNamespace(id="layer_poligon_kecamatan", data={"type": "FeatureCollection"}),
            SimpleNamespace(id="layer_rute_spg", data={"route": True}),
            SimpleNamespace(id="layer_titik_spg", data={"sales": True}),
            SimpleNamespace(id="layer_titik_warkop", data={"warkop": True}),
            SimpleNamespace(id="layer_titik_supervisi", data={"supervisi": True}),
        ]

        self.assertEqual(
            {layer.id for layer in reportspg._map_layers_for_mode(layers, "Gabungan")},
            {layer.id for layer in layers},
        )
        self.assertEqual(
            {layer.id for layer in reportspg._map_layers_for_mode(layers, "Kunjungan SPG")},
            {"layer_poligon_kecamatan", "layer_rute_spg", "layer_titik_spg"},
        )
        self.assertEqual(
            {layer.id for layer in reportspg._map_layers_for_mode(layers, "Titik Warkop")},
            {"layer_poligon_kecamatan", "layer_titik_warkop"},
        )
        self.assertEqual(
            {layer.id for layer in reportspg._map_layers_for_mode(layers, "Titik Supervisi")},
            {"layer_poligon_kecamatan", "layer_titik_supervisi"},
        )


if __name__ == "__main__":
    unittest.main()
