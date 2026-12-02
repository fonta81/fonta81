import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.snake_svg_crop import constrain_snake, crop_file, crop_svg


def snake_svg(snake_color="purple"):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="-16 -32 64 112" width="64" height="112">
    <style>:root{{--cs:{snake_color};--ce:#eee}}
    .c{{width:12px;height:12px;animation:none 1000ms linear infinite}}
    @keyframes c0{{50%{{fill:#fff}}}}
    .c.c0{{fill:#fff;animation-name:c0}}
    .s{{fill:var(--cs);animation:none linear 1000ms infinite}}
    @keyframes s0{{0%{{transform:translate(-16px,0px)}}25%{{transform:translate(0px,0px)}}50%{{transform:translate(32px,0px)}}75%{{transform:translate(16px,16px)}}100%{{transform:translate(16px,16px)}}}}
    .s.s0{{transform:translate(-16px,0px);animation-name:s0}}
    @keyframes s1{{0%{{transform:translate(0px,0px)}}100%{{transform:translate(16px,0px)}}}}
    .s.s1{{transform:translate(0px,0px);animation-name:s1}}
    @keyframes s2{{0%{{transform:translate(0px,0px)}}100%{{transform:translate(16px,0px)}}}}
    .s.s2{{transform:translate(0px,0px);animation-name:s2}}
    @keyframes s3{{0%{{transform:translate(0px,0px)}}100%{{transform:translate(16px,0px)}}}}
    .s.s3{{transform:translate(0px,0px);animation-name:s3}}</style>
    <rect class="c c0" x="2" y="2"/>
    <rect class="c" x="18" y="2"/>
    <rect class="c" x="2" y="18"/>
    <rect class="c" x="18" y="18"/>
    <rect class="s s0" x="0.8" y="0.8" width="14.4" height="14.4" rx="4.5" ry="4.5"/>
    <rect class="s s1" x="1.8" y="1.8" width="12.3" height="12.3" rx="4.1" ry="4.1"/>
    <rect class="s s2" x="2.6" y="2.6" width="10.8" height="10.8" rx="3.6" ry="3.6"/>
    <rect class="s s3" x="3" y="3" width="9.9" height="9.9" rx="3.3" ry="3.3"/>
    </svg>"""


class CropSnakeSvgTests(unittest.TestCase):
    def test_constrain_snake_clamps_keyframes_to_nearest_cells(self):
        source = snake_svg()
        result = ET.fromstring(constrain_snake(source))
        style = result.find("{http://www.w3.org/2000/svg}style").text
        keyframes = re.search(r"@keyframes s0\{(.*?)}\s*\.s\.s0", style, re.S).group(1)
        frames = re.findall(
            r"([\d.]+)%\{transform:translate\(([-\d.]+)px,([-\d.]+)px\)\}",
            keyframes,
        )

        self.assertEqual(
            [(float(x), float(y)) for _, x, y in frames],
            [(0, 0), (0, 0), (16, 0), (16, 16), (16, 16)],
        )
        self.assertEqual([percent for percent, _, _ in frames], ["0", "25", "50", "75", "100"])
        for (_, x0, y0), (_, x1, y1) in zip(frames, frames[1:]):
            dx = abs(float(x1) - float(x0))
            dy = abs(float(y1) - float(y0))
            self.assertTrue((dx == 0 and dy in (0, 16)) or (dy == 0 and dx in (0, 16)))

    def test_constrain_snake_keeps_segments_within_dot_bounds(self):
        result = ET.fromstring(constrain_snake(snake_svg()))
        segments = [
            element
            for element in result.iter("{http://www.w3.org/2000/svg}rect")
            if "s" in element.get("class", "").split()
        ]

        self.assertEqual(len(segments), 4)
        for segment in segments:
            width = float(segment.attrib["width"])
            height = float(segment.attrib["height"])
            x = float(segment.attrib["x"])
            y = float(segment.attrib["y"])
            self.assertLessEqual(width, 12)
            self.assertLessEqual(height, 12)
            self.assertAlmostEqual(x + width / 2, 8)
            self.assertAlmostEqual(y + height / 2, 8)

    def test_constrain_snake_preserves_contribution_markup_and_animation(self):
        for snake_color in ("purple", "#ff00ff"):
            with self.subTest(snake_color=snake_color):
                source = snake_svg(snake_color)
                result = constrain_snake(source)
                original_root = ET.fromstring(source)
                result_root = ET.fromstring(result)
                original_cells = [
                    dict(element.attrib)
                    for element in original_root.iter("{http://www.w3.org/2000/svg}rect")
                    if "c" in element.get("class", "").split()
                ]
                result_cells = [
                    dict(element.attrib)
                    for element in result_root.iter("{http://www.w3.org/2000/svg}rect")
                    if "c" in element.get("class", "").split()
                ]

                self.assertEqual(result_cells, original_cells)
                result_style = result_root.find(
                    "{http://www.w3.org/2000/svg}style"
                ).text
                self.assertIn(".c{width:12px;height:12px;animation:none 1000ms linear infinite}", result_style)
                self.assertIn("@keyframes c0{50%{fill:#fff}}", result_style)
                self.assertIn(f":root{{--cs:{snake_color};--ce:#eee}}", result_style)

    def test_crop_file_replaces_read_only_svg(self):
        source = snake_svg()

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "snake.svg"
            path.write_text(source)
            path.chmod(0o444)

            crop_file(path)

            result = ET.parse(path).getroot()
            self.assertEqual(result.attrib["viewBox"], "0 0 32 32")
            self.assertEqual(result.attrib["width"], "32")
            self.assertEqual(result.attrib["height"], "32")
            style = result.find("{http://www.w3.org/2000/svg}style").text
            self.assertNotIn("translate(-16px", style)
            self.assertNotIn("translate(32px", style)

    def test_crop_file_leaves_original_unchanged_on_invalid_svg(self):
        source = "<svg"

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "snake.svg"
            path.write_text(source)

            with self.assertRaises(ET.ParseError):
                crop_file(path)

            self.assertEqual(path.read_text(), source)
            self.assertEqual(list(path.parent.iterdir()), [path])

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
