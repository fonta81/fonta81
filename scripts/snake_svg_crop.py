import argparse
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def _number(value):
    return f"{value:g}"


def crop_svg(svg_text):
    root = ET.fromstring(svg_text)
    styles = "\n".join(
        element.text or ""
        for element in root.iter()
        if element.tag.rsplit("}", 1)[-1] == "style"
    )
    cell_rule = re.search(r"\.c\s*\{([^}]*)\}", styles)
    if not cell_rule:
        raise ValueError("SVG does not define contribution cell dimensions")
    cell_styles = {}
    for declaration in cell_rule.group(1).split(";"):
        if ":" in declaration:
            name, value = declaration.split(":", 1)
            cell_styles[name.strip()] = value.strip()
    try:
        dot_width = float(cell_styles["width"].strip().removesuffix("px"))
        dot_height = float(cell_styles["height"].strip().removesuffix("px"))
    except (KeyError, ValueError) as error:
        raise ValueError("SVG does not define contribution cell dimensions") from error

    cells = [
        element
        for element in root.iter()
        if element.tag.rsplit("}", 1)[-1] == "rect"
        and "c" in element.get("class", "").split()
    ]
    if not cells:
        raise ValueError("SVG does not contain contribution cells")

    x_values = sorted({float(cell.attrib["x"]) for cell in cells})
    y_values = sorted({float(cell.attrib["y"]) for cell in cells})
    x_steps = [b - a for a, b in zip(x_values, x_values[1:])]
    y_steps = [b - a for a, b in zip(y_values, y_values[1:])]
    if not x_steps or not y_steps:
        raise ValueError("SVG contribution grid must have multiple rows and columns")

    cell_pitch = min(*x_steps, *y_steps)
    if cell_pitch < max(dot_width, dot_height):
        raise ValueError("SVG contribution cell spacing is smaller than its dots")

    inset_x = (cell_pitch - dot_width) / 2
    inset_y = (cell_pitch - dot_height) / 2
    left = min(x_values) - inset_x
    top = min(y_values) - inset_y
    width = max(x_values) + dot_width + inset_x - left
    height = max(y_values) + dot_height + inset_y - top

    root.set("viewBox", " ".join(map(_number, (left, top, width, height))))
    root.set("width", _number(width))
    root.set("height", _number(height))

    ET.register_namespace("", "http://www.w3.org/2000/svg")
    return ET.tostring(root, encoding="unicode")


def crop_file(path: Path) -> None:
    cropped = crop_svg(path.read_text())
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(cropped)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description="Crop generated contribution snake SVGs to the grid bounds."
    )
    parser.add_argument("svg_files", nargs="+", type=Path)
    for path in parser.parse_args().svg_files:
        crop_file(path)


if __name__ == "__main__":
    main()
