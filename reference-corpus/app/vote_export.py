"""Write an OOXML audit from actual voter predictions without loading model packages."""
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZipFile, ZIP_DEFLATED
import os

from extra_voters import LABELS

SS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"


def write_xlsx(folder, stem, sentences):
    names = [name for name in LABELS.values() if name in sentences[0].systems]
    if not names:
        raise ValueError("No voter predictions available.")
    sheets = names + ["Original", "Vote"]
    folder = Path(folder)
    with NamedTemporaryFile(dir=folder, suffix=".tmp", delete=False) as handle:
        temp = Path(handle.name)
    try:
        with ZipFile(temp, "w", ZIP_DEFLATED) as out:
            types = ['<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
                     '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>']
            rels, tabs = [], []
            for n, name in enumerate(sheets, 1):
                file = f"worksheets/sheet{n}.xml"
                types.append(f'<Override PartName="/xl/{file}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
                rels.append(f'<Relationship Id="rId{n}" Type="{OFFICE}/worksheet" Target="{file}"/>')
                tabs.append(f'<sheet name={quoteattr(name)} sheetId="{n}" r:id="rId{n}"/>')
                with out.open("xl/"+file, "w") as stream:
                    stream.write(f'<worksheet xmlns="{SS}"><cols><col min="1" max="1" width="25" customWidth="1"/><col min="2" max="3" width="75" customWidth="1"/></cols><sheetData>'.encode())
                    def row(i, values):
                        cells = []
                        for col, value in zip("ABC", values):
                            if len(value.encode("utf-16-le")) > 65534 or any(ord(c)<32 and c not in '\t\r\n' for c in value):
                                raise ValueError(f"{name}, row {i}: text exceeds Excel cell limits or contains a control character.")
                            cells.append(f'<c r="{col}{i}" t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>')
                        stream.write((f'<row r="{i}">'+''.join(cells)+'</row>').encode())
                    row(1, ["sent_id", "text", "segmentation"])
                    for i, sentence in enumerate(sentences, 2):
                        tokens = sentence.original if name == "Original" else sentence.systems[name]
                        row(i, [sentence.sid, sentence.text, " ｜ ".join(tokens)])
                    stream.write(b'</sheetData></worksheet>')
            out.writestr("[Content_Types].xml", f'<Types xmlns="{TYPES}">'+''.join(types)+'</Types>')
            out.writestr("_rels/.rels", f'<Relationships xmlns="{PACKAGE}"><Relationship Id="rId1" Type="{OFFICE}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            out.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{PACKAGE}">'+''.join(rels)+'</Relationships>')
            out.writestr("xl/workbook.xml", f'<workbook xmlns="{SS}" xmlns:r="{OFFICE}"><sheets>'+''.join(tabs)+'</sheets></workbook>')
        i = 1
        while True:
            result = folder / (f"{stem}_voting" + (f"_{i}" if i > 1 else "") + ".xlsx")
            try:
                result.touch(exist_ok=False)
                break
            except FileExistsError:
                i += 1
        try:
            os.replace(temp, result)
        except OSError:
            result.unlink(missing_ok=True)
            raise
        return result
    finally:
        temp.unlink(missing_ok=True)
