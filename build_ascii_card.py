#!/usr/bin/env python3
"""
build_ascii_card.py
Converts a personal photo (e.g. me.jpg or avatar.jpg) into high-resolution,
edge-enhanced ASCII art and injects it directly into profile-card.svg.

Requirements:
    pip install pillow

Usage:
    python build_ascii_card.py
    python build_ascii_card.py --input me.jpg --output profile-card.svg
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

# Dense-to-sparse character ramp optimized for dark terminal backgrounds
ASCII_RAMP = " .'`^\",:;Il!i><~+_-?][}{1)(|\\/*tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"

START_MARKER = "<!-- ASCII_ART_START -->"
END_MARKER = "<!-- ASCII_ART_END -->"


def resolve_input_path(requested: str | None) -> Path:
    """Resolve the input image path, defaulting to me.jpg or avatar.jpg."""
    if requested:
        path = Path(requested)
        if not path.exists():
            raise FileNotFoundError(f"Input image not found: {path}")
        return path

    for candidate in ("me.jpg", "me.png", "avatar.jpg", "avatar.png"):
        path = Path(candidate)
        if path.exists():
            return path

    raise FileNotFoundError(
        "No default photo found (tried me.jpg, me.png, avatar.jpg, avatar.png). "
        "Pass one explicitly with --input <path>."
    )


def image_to_ascii_lines(
    image_path: Path,
    cols: int = 56,
    contrast: float = 1.45,
    sharpness: float = 1.6,
    edge_weight: float = 0.28,
    invert: bool = False,
) -> list[str]:
    """Convert an image into contrast- and edge-enhanced ASCII art lines."""
    with Image.open(image_path) as img:
        img = ImageOps.exif_transpose(img).convert("L")

        # Calculate target height compensating for monospace character aspect ratio
        orig_w, orig_h = img.size
        char_aspect = 0.52
        rows = max(12, min(31, int((orig_h / orig_w) * cols * char_aspect)))

        resized = img.resize((cols, rows), Image.Resampling.LANCZOS)

        # Enhance local contrast & sharpness for crisp portrait features
        enhanced = ImageEnhance.Contrast(resized).enhance(contrast)
        enhanced = ImageEnhance.Sharpness(enhanced).enhance(sharpness)

        # Blend edge detection so facial contours and hair stay sharp
        edges = enhanced.filter(ImageFilter.FIND_EDGES)
        blended = Image.blend(enhanced, edges, alpha=max(0.0, min(1.0, edge_weight)))

        if invert:
            blended = ImageOps.invert(blended)

        pixels = list(blended.getdata())
        ramp_len = len(ASCII_RAMP) - 1

        lines: list[str] = []
        for r in range(rows):
            row_pixels = pixels[r * cols : (r + 1) * cols]
            chars = [ASCII_RAMP[int((px / 255.0) * ramp_len)] for px in row_pixels]
            lines.append("".join(chars))
        return lines


def build_tspan_block(lines: list[str], x_pos: int = 44, line_height: float = 11.2) -> str:
    """Format ASCII lines as SVG <tspan> elements preserving leading spaces."""
    tspans: list[str] = []
    for idx, line in enumerate(lines):
        dy = "0" if idx == 0 else f"{line_height:.1f}"
        safe_line = escape(line).replace(" ", "\u00a0")
        tspans.append(f'      <tspan x="{x_pos}" dy="{dy}">{safe_line}</tspan>')
    return "\n".join(tspans)


def inject_into_svg(
    svg_path: Path,
    tspan_block: str,
    image_name: str,
    cols: int,
    rows: int,
) -> None:
    """Inject the generated ASCII <tspan> block into profile-card.svg."""
    if not svg_path.exists():
        raise FileNotFoundError(f"SVG template not found: {svg_path}")

    svg_content = svg_path.read_text(encoding="utf-8")

    pattern = re.compile(
        rf"({re.escape(START_MARKER)})(.*?)(\s*{re.escape(END_MARKER)})",
        re.DOTALL,
    )
    if not pattern.search(svg_content):
        raise ValueError(
            f"Could not find {START_MARKER} ... {END_MARKER} markers in {svg_path}"
        )

    updated = pattern.sub(
        lambda m: f"{m.group(1)}\n{tspan_block}\n      {END_MARKER}",
        svg_content,
        count=1,
    )

    # Update the terminal header metadata strip
    updated = re.sub(
        r"\[img2ascii\]\s+[^\s]+\s+::\s+\d+×\d+\s+::\s+edge-enhanced",
        f"[img2ascii] {escape(image_name)} :: {cols}×{rows} :: edge-enhanced",
        updated,
        count=1,
    )

    svg_path.write_text(updated, encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate high-resolution edge-enhanced ASCII art into profile-card.svg."
    )
    parser.add_argument(
        "-i",
        "--input",
        default=None,
        help="Path to input portrait photo (default: me.jpg or avatar.jpg).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="profile-card.svg",
        help="Path to target SVG file (default: profile-card.svg).",
    )
    parser.add_argument(
        "-w",
        "--width",
        type=int,
        default=56,
        help="ASCII character width (default: 56).",
    )
    parser.add_argument(
        "--contrast",
        type=float,
        default=1.45,
        help="Contrast multiplier (default: 1.45).",
    )
    parser.add_argument(
        "--edge-weight",
        type=float,
        default=0.28,
        help="Edge detection blend weight 0.0-1.0 (default: 0.28).",
    )
    parser.add_argument(
        "--invert",
        action="store_true",
        help="Invert brightness mapping.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        input_path = resolve_input_path(args.input)
        svg_path = Path(args.output)
        lines = image_to_ascii_lines(
            image_path=input_path,
            cols=args.width,
            contrast=args.contrast,
            edge_weight=args.edge_weight,
            invert=args.invert,
        )
        tspan_block = build_tspan_block(lines)
        inject_into_svg(
            svg_path=svg_path,
            tspan_block=tspan_block,
            image_name=input_path.name,
            cols=args.width,
            rows=len(lines),
        )
        print(
            f"[OK] Injected {args.width}x{len(lines)} ASCII portrait from "
            f"'{input_path.name}' into '{svg_path}'."
        )
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

