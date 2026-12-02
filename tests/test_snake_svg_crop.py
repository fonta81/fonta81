import unittest
import xml.etree.ElementTree as ET

from scripts.snake_svg_crop import crop_svg


class CropSnakeSvgTests(unittest.TestCase):
    def test_crops_canvas_to_contribution_grid_and_keeps_grid_sized_aspect(self):
        source = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-16 -32 64 112" width="64" height="112">
        <style>.c{stroke-width:1px;width:12px;height:12px}</style>
        <rect class="c c0" x="2" y="2"/>
        <rect class="c" x="18" y="2"/>
        <rect class="c" x="2" y="18"/>
        <rect class="c" x="18" y="18"/>
        <rect class="s s0" x="2" y="-14"/>
        </svg>"""

        result = ET.fromstring(crop_svg(source))

        self.assertEqual(result.attrib["viewBox"], "0 0 32 32")
        self.assertEqual(result.attrib["width"], "32")
        self.assertEqual(result.attrib["height"], "32")


if __name__ == "__main__":
    unittest.main()
