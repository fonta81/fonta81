import argparse
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def _number(value):
    return f"{value:g}"


def _grid_metrics(root):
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
    x_origins = [x - inset_x for x in x_values]
    y_origins = [y - inset_y for y in y_values]
    return (
        dot_width,
        dot_height,
        cell_pitch,
        x_origins,
        y_origins,
        left,
        top,
        width,
        height,
    )


def _matching_brace(text, opening_brace):
    depth = 0
    for index in range(opening_brace, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return index
    raise ValueError("SVG contains an incomplete snake CSS rule")


def _nearest_origin(value, origins):
    return min(origins, key=lambda origin: abs(value - origin))


def _constrain_snake_css(css, x_origins, y_origins):
    rule_pattern = re.compile(r"@keyframes\s+s\d+\s*\{|\.s\.s\d+\s*\{")
    translation_pattern = re.compile(
        r"translate\(\s*(-?(?:\d+(?:\.\d*)?|\.\d+))px\s*,\s*"
        r"(-?(?:\d+(?:\.\d*)?|\.\d+))px\s*\)"
    )
    chunks = []
    cursor = 0
    for match in rule_pattern.finditer(css):
        opening_brace = match.end() - 1
        closing_brace = _matching_brace(css, opening_brace)
        chunks.append(css[cursor : match.start()])
        rule = css[match.start() : closing_brace + 1]

        def constrain_translation(translation):
            x = _nearest_origin(float(translation.group(1)), x_origins)
            y = _nearest_origin(float(translation.group(2)), y_origins)
            return f"translate({_number(x)}px,{_number(y)}px)"

        constrained_rule, replacements = translation_pattern.subn(
            constrain_translation, rule
        )
        if rule.count("translate(") != replacements:
            raise ValueError("SVG contains an unsupported snake translation")
        chunks.append(constrained_rule)
        cursor = closing_brace + 1
    chunks.append(css[cursor:])
    return "".join(chunks)


def constrain_snake(svg_text):
    root = ET.fromstring(svg_text)
    (
        dot_width,
        dot_height,
        cell_pitch,
        x_origins,
        y_origins,
        _,
        _,
        _,
        _,
    ) = _grid_metrics(root)
    snake_rectangles = [
        element
        for element in root.iter()
        if element.tag.rsplit("}", 1)[-1] == "rect"
        and "s" in element.get("class", "").split()
    ]
    if not snake_rectangles:
        return svg_text

    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] != "style" or element.text is None:
            continue
        element.text = _constrain_snake_css(element.text, x_origins, y_origins)

    for rectangle in snake_rectangles:
        try:
            width = float(rectangle.attrib["width"])
            height = float(rectangle.attrib["height"])
        except (KeyError, ValueError) as error:
            raise ValueError("SVG snake segments must define valid dimensions") from error
        if width <= 0 or height <= 0:
            raise ValueError("SVG snake segments must have positive dimensions")

        scale = min(1, dot_width / width, dot_height / height)
        width *= scale
        height *= scale
        rectangle.set("x", _number((cell_pitch - width) / 2))
        rectangle.set("y", _number((cell_pitch - height) / 2))
        rectangle.set("width", _number(width))
        rectangle.set("height", _number(height))
        for radius in ("rx", "ry"):
            if radius in rectangle.attrib:
                try:
                    value = float(rectangle.attrib[radius]) * scale
                except ValueError as error:
                    raise ValueError(
                        "SVG snake segments must define valid corner radii"
                    ) from error
                max_radius = width / 2 if radius == "rx" else height / 2
                rectangle.set(radius, _number(min(value, max_radius)))

    ET.register_namespace("", "http://www.w3.org/2000/svg")
    return ET.tostring(root, encoding="unicode")


def crop_svg(svg_text):
    root = ET.fromstring(svg_text)
    (
        _,
        _,
        _,
        _,
        _,
        left,
        top,
        width,
        height,
    ) = _grid_metrics(root)

    root.set("viewBox", " ".join(map(_number, (left, top, width, height))))
    root.set("width", _number(width))
    root.set("height", _number(height))

    ET.register_namespace("", "http://www.w3.org/2000/svg")
    return ET.tostring(root, encoding="unicode")


def crop_file(path: Path) -> None:
    cropped = crop_svg(constrain_snake(path.read_text()))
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
