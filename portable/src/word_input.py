# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the main body of a Word document, including paragraphs in table cells."""
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
STRICT = "{http://purl.oclc.org/ooxml/wordprocessingml/main}"
END = re.compile(r"""[。！？!?]+[”’」』】）》"']*""")
IGNORED = {"del", "moveFrom", "txbxContent", "drawing", "pict", "object"}


def word_sentences(path):
    try:
        with ZipFile(path) as doc:
            root = ET.fromstring(doc.read("word/document.xml"))
    except (KeyError, BadZipFile, ET.ParseError) as exc:
        raise ValueError("This file could not be read as a Word .docx document.") from exc
    ns = STRICT if root.tag.startswith(STRICT) else W
    body = root.find(ns + "body")
    if body is None:
        raise ValueError("This Word document has no readable main body.")

    def paragraphs(node):
        if node.tag == ns + "p":
            yield node
        elif node.tag not in excluded:
            for child in node:
                yield from paragraphs(child)

    def plain(node):
        if node.tag in excluded:
            return
        if node.tag == ns + "t":
            yield node.text or ""
        elif node.tag in (ns+"br", ns+"cr"):
            yield "\n"
        elif node.tag == ns+"tab":
            yield "\t"
        else:
            for child in node:
                yield from plain(child)

    excluded = {ns+name for name in IGNORED}
    result = []
    for par, node in enumerate(paragraphs(body), 1):
        ordinal = 0
        for line in "".join(plain(node)).splitlines():
            start = 0
            for end in [m.end() for m in END.finditer(line)] + [len(line)]:
                text = line[start:end].strip()
                start = end
                if text:
                    ordinal += 1
                    result.append((f"p{par}-s{ordinal}", text))
    if not result:
        raise ValueError("No text was found in the Word body or its tables. Scanned images need text first.")
    return result
