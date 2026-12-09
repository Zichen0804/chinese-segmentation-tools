"""Generate offline guide excerpts and vendor OpenCC for the bundled Python runtime."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import fitz
from PIL import Image, ImageChops

APP = Path(__file__).parent / "app"
GUIDE_SHA = "30e70402488f494fdcf56587f34a2859b134b81c1ed5c4b748c8df0fbea3b820"
OPENCC_SHA = "41b3b92943c7bed291f448e9c7fad4b577c8c2eae30fcfe5a74edf8818493aa6"


def verify(path, expected):
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Unexpected source digest: {path.name}")


def render_sections(source):
    verify(source, GUIDE_SHA)
    target = APP / "ctb_sections"
    target.mkdir(exist_ok=True)
    with fitz.open(source) as pdf:
        pages = {}
        for item in json.loads((APP / "guide.json").read_text(encoding="utf-8")):
            pieces = []
            for page, top, bottom in item["clips"]:
                if page not in pages:
                    pix = pdf[page-1].get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY)
                    pages[page] = Image.frombytes("L", (pix.width, pix.height), pix.samples)
                crop = pages[page].crop((2*62, round(2*top), 2*550, round(2*bottom)))
                bounds = ImageChops.invert(crop).getbbox()
                if bounds:
                    pieces.append(crop.crop((0, max(0,bounds[1]-3), crop.width, min(crop.height,bounds[3]+3))))
            if not pieces:
                raise ValueError(f"Empty source excerpt: {item['title']}")
            sheet = Image.new("L", (pieces[0].width, sum(piece.height + 8 for piece in pieces)), 255)
            y = 0
            for piece in pieces:
                sheet.paste(piece, (0,y))
                y += piece.height + 8
            for width in (320, 440, 640, 880):
                height = max(1, round(sheet.height * width / sheet.width))
                sheet.resize((width,height), Image.Resampling.LANCZOS).save(target / f"{item['id']}-{width}.png")


def vendor_converter(wheel):
    verify(wheel, OPENCC_SHA)
    with ZipFile(wheel) as archive:
        for name in archive.namelist():
            if name.startswith("opencc/") and not name.endswith("/"):
                destination = APP / name
            elif name.endswith(".dist-info/LICENSE.txt"):
                destination = APP / "opencc/LICENSE.txt"
            else:
                continue
            destination.parent.mkdir(exist_ok=True, parents=True)
            destination.write_bytes(archive.read(name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("wheel", type=Path)
    args = parser.parse_args()
    render_sections(args.pdf)
    vendor_converter(args.wheel)
