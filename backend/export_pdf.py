"""Pure-Python PDF 1.4 generator for Air Quality Pollution Analytics MIS.

Generates downloadable PDF reports using only the Python standard library
(built-in Helvetica / Helvetica-Bold fonts), so no extra pip packages are needed.
"""


_CHAR_MAP = {
    '\u00b5': 'u',    # µ
    '\u03bc': 'u',    # μ
    '\u00b3': '3',    # ³
    '\u00b2': '2',    # ²
    '\u2013': '-',    # –
    '\u2014': '-',    # —
    '\u2212': '-',    # −
    '\u2192': '->',   # →
    '\u2264': '<=',   # ≤
    '\u2265': '>=',   # ≥
    '\u00d7': 'x',    # ×
    '\u00f7': '/',    # ÷
    '\u00b7': '-',    # ·
    '\u2018': "'",
    '\u2019': "'",
    '\u201c': '"',
    '\u201d': '"',
    '\u2026': '...',
}


def _pdf_text(text):
    """Sanitize text for standard PDF WinAnsi/ASCII Helvetica strings."""
    raw = str(text if text is not None else '')
    cleaned = ''.join(_CHAR_MAP.get(ch, ch) for ch in raw)
    cleaned = cleaned.encode('ascii', 'replace').decode('ascii')
    return cleaned.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def _hex_to_rgb(hex_color):
    """Convert '#rrggbb' to (r, g, b) floats in 0..1."""
    value = (hex_color or '#0b4f6c').lstrip('#')
    if len(value) != 6:
        return (0.043, 0.310, 0.424)
    return (
        int(value[0:2], 16) / 255.0,
        int(value[2:4], 16) / 255.0,
        int(value[4:6], 16) / 255.0,
    )


def _wrap_text(text, max_chars=82):
    """Simple word wrapper so long advice lines stay inside the page margins."""
    words = str(text or '').split()
    lines, current = [], []
    length = 0
    for word in words:
        extra = len(word) + (1 if current else 0)
        if current and length + extra > max_chars:
            lines.append(' '.join(current))
            current = [word]
            length = len(word)
        else:
            current.append(word)
            length += extra
    if current:
        lines.append(' '.join(current))
    return lines or ['']


class _PdfCanvas:
    """Minimal multi-page A4 PDF canvas (595 x 842 pt)."""
    PAGE_W = 595
    PAGE_H = 842

    def __init__(self):
        self.pages = []
        self.commands = []

    def new_page(self):
        if self.commands:
            self.pages.append('\n'.join(self.commands))
        self.commands = []

    def rect(self, x, y, w, h, fill=None, stroke=None, line_width=0.8):
        self.commands.append('q')
        if fill is not None:
            self.commands.append(f'{fill[0]:.3f} {fill[1]:.3f} {fill[2]:.3f} rg')
        if stroke is not None:
            self.commands.append(f'{line_width:.2f} w {stroke[0]:.3f} {stroke[1]:.3f} {stroke[2]:.3f} RG')
        op = 'B' if (fill and stroke) else ('f' if fill else 'S')
        self.commands.append(f'{x:.2f} {y:.2f} {w:.2f} {h:.2f} re {op}')
        self.commands.append('Q')

    def line(self, x1, y1, x2, y2, stroke=(0.82, 0.88, 0.90), line_width=0.6):
        self.commands.append(
            f'q {line_width:.2f} w {stroke[0]:.3f} {stroke[1]:.3f} {stroke[2]:.3f} RG '
            f'{x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S Q'
        )

    def text(self, x, y, content, size=10, bold=False, color=(0.06, 0.15, 0.18)):
        font = '/F2' if bold else '/F1'
        self.commands.append(
            f'q {color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg '
            f'BT {font} {size} Tf {x:.2f} {y:.2f} Td ({_pdf_text(content)}) Tj ET Q'
        )

    def footer(self, page_num, total_pages):
        self.line(40, 42, self.PAGE_W - 40, 42)
        self.text(40, 28, 'Air Quality Pollution Analytics MIS - CPCB Method', size=8, color=(0.35, 0.45, 0.49))
        self.text(self.PAGE_W - 95, 28, f'Page {page_num} of {total_pages}', size=8, color=(0.35, 0.45, 0.49))

    def finish(self):
        if self.commands:
            self.pages.append('\n'.join(self.commands))
            self.commands = []
        if not self.pages:
            self.pages.append('')

        total_pages = len(self.pages)
        for p_idx in range(total_pages):
            self.commands = self.pages[p_idx].splitlines()
            self.footer(p_idx + 1, total_pages)
            self.pages[p_idx] = '\n'.join(self.commands)
        self.commands = []

        objects = []

        def add_obj(body):
            objects.append(body)
            return len(objects)

        catalog_id = add_obj('')
        pages_id = add_obj('')
        font_regular = add_obj('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
        font_bold = add_obj('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>')

        page_ids = []
        for stream_text in self.pages:
            stream_bytes = stream_text.encode('latin-1', 'replace')
            content_id = add_obj(
                f'<< /Length {len(stream_bytes)} >>\nstream\n'.encode('ascii')
                + stream_bytes
                + b'\nendstream'
            )
            page_id = add_obj(
                f'<< /Type /Page /Parent {pages_id} 0 R '
                f'/MediaBox [0 0 {self.PAGE_W} {self.PAGE_H}] '
                f'/Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> >> '
                f'/Contents {content_id} 0 R >>'
            )
            page_ids.append(page_id)

        kids = ' '.join(f'{pid} 0 R' for pid in page_ids)
        objects[pages_id - 1] = f'<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>'
        objects[catalog_id - 1] = f'<< /Type /Catalog /Pages {pages_id} 0 R >>'

        out = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
        offsets = [0]
        for idx, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f'{idx} 0 obj\n'.encode('ascii'))
            out.extend(body if isinstance(body, (bytes, bytearray)) else body.encode('ascii'))
            out.extend(b'\nendobj\n')

        xref_pos = len(out)
        out.extend(f'xref\n0 {len(objects) + 1}\n'.encode('ascii'))
        out.extend(b'0000000000 65535 f \n')
        for offset in offsets[1:]:
            out.extend(f'{offset:010d} 00000 n \n'.encode('ascii'))

        out.extend(
            f'trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n'
            f'startxref\n{xref_pos}\n%%EOF\n'.encode('ascii')
        )
        return bytes(out)


def _draw_header(pdf, title, subtitle):
    brand = (0.043, 0.310, 0.424)
    pdf.rect(0, pdf.PAGE_H - 86, pdf.PAGE_W, 86, fill=brand)
    pdf.text(40, pdf.PAGE_H - 38, 'Air Quality Pollution Analytics MIS', size=17, bold=True, color=(1, 1, 1))
    pdf.text(40, pdf.PAGE_H - 58, f'{title}  |  {subtitle}', size=10, color=(0.86, 0.94, 0.96))


def build_reading_pdf(row, result, user_name=''):
    """Return PDF bytes for a single manual reading report."""
    pdf = _PdfCanvas()
    brand = (0.043, 0.310, 0.424)
    muted = (0.32, 0.42, 0.45)
    soft_bg = (0.95, 0.975, 0.98)
    border = (0.82, 0.88, 0.90)
    cat_rgb = _hex_to_rgb(result['colour'])

    _draw_header(pdf, 'Manual Reading Report', f"Reading #{row['id']}")

    y = pdf.PAGE_H - 114
    pdf.text(40, y, f"City: {row['city']}", size=13, bold=True)
    pdf.text(300, y, f"Date: {row['reading_date']}", size=12, bold=True)
    y -= 18
    if user_name:
        pdf.text(40, y, f"Recorded by: {user_name}", size=9.5, color=muted)
    pdf.text(300, y, f"Main pollutant: {result['main']}", size=9.5, color=muted)
    y -= 18

    # Summary highlight card
    card_h = 84
    pdf.rect(40, y - card_h, pdf.PAGE_W - 80, card_h, fill=soft_bg, stroke=border)
    pdf.rect(40, y - card_h, 7, card_h, fill=cat_rgb)
    pdf.text(60, y - 22, 'AIR QUALITY INDEX (CPCB)', size=8.5, bold=True, color=muted)
    pdf.text(60, y - 50, f"{result['aqi']}  {result['category']}", size=24, bold=True, color=cat_rgb)
    advice_lines = _wrap_text(f"Health advice: {result['advice']}", max_chars=78)
    ay = y - 66
    for line in advice_lines[:2]:
        pdf.text(60, ay, line, size=8.8, color=(0.14, 0.23, 0.27))
        ay -= 12

    y -= (card_h + 26)

    # Pollutant breakdown table
    pdf.text(40, y, 'Pollutant Sub-Index Breakdown', size=12, bold=True, color=brand)
    y -= 12
    cols = [
        (40, 'Pollutant'),
        (115, 'Entered'),
        (195, 'Cp (rounded)'),
        (275, 'Band (Blow-Bhigh)'),
        (385, 'Sub-Index'),
        (455, 'Category'),
    ]
    pdf.rect(40, y - 20, pdf.PAGE_W - 80, 20, fill=(0.91, 0.95, 0.96), stroke=border)
    for cx, label in cols:
        pdf.text(cx + 5, y - 13, label, size=8.5, bold=True)
    y -= 20

    for item in result['rows']:
        row_h = 22
        is_main = item['pollutant'] == result['main']
        bg = (0.94, 0.98, 0.97) if is_main else (1, 1, 1)
        pdf.rect(40, y - row_h, pdf.PAGE_W - 80, row_h, fill=bg, stroke=border, line_width=0.4)
        pdf.text(cols[0][0] + 5, y - 14, item['pollutant'] + (' *' if is_main else ''), size=9, bold=is_main)
        pdf.text(cols[1][0] + 5, y - 14, f"{item['value']} {item['unit']}", size=9)
        pdf.text(cols[2][0] + 5, y - 14, f"{item['used']}", size=9, bold=True)
        pdf.text(cols[3][0] + 5, y - 14, f"{item['b_low']} - {item['b_high']}", size=9)
        idx_label = f"{item['index']}" + (' (cap)' if item['capped'] else '')
        pdf.text(cols[4][0] + 5, y - 14, idx_label, size=9, bold=True)
        pdf.text(cols[5][0] + 5, y - 14, item['category'], size=9, color=_hex_to_rgb(item['colour']))
        y -= row_h

    pdf.text(40, y - 12, '* Highest sub-index decides the overall AQI.', size=8, color=muted)
    y -= 34

    # Formula & calculation working
    pdf.text(40, y, 'Calculation Formula & Working', size=12, bold=True, color=brand)
    y -= 20
    pdf.rect(40, y - 24, pdf.PAGE_W - 80, 26, fill=soft_bg, stroke=border)
    pdf.text(54, y - 14, 'Ip = ((Ihigh - Ilow) / (Bhigh - Blow)) * (Cp - Blow) + Ilow', size=10, bold=True, color=brand)
    y -= 40

    for item in result['rows']:
        if y < 95:
            pdf.new_page()
            _draw_header(pdf, 'Manual Reading Report (cont.)', f"Reading #{row['id']}")
            y = pdf.PAGE_H - 114
        eq = (
            f"{item['pollutant']}: ({item['i_high']} - {item['i_low']}) / "
            f"({item['b_high']} - {item['b_low']}) * ({item['used']} - {item['b_low']}) + {item['i_low']} "
            f"= {item['raw_index']} -> {item['index']} ({item['category']})"
        )
        pdf.rect(40, y - 24, pdf.PAGE_W - 80, 26, fill=(0.975, 0.988, 0.99), stroke=border, line_width=0.5)
        pdf.text(50, y - 14, eq, size=8.8)
        y -= 32

    y -= 4
    pdf.text(
        40, max(y, 66),
        f"Final AQI = max(sub-indices) = {result['aqi']} ({result['main']})",
        size=10, bold=True, color=brand,
    )

    return pdf.finish()


def build_all_readings_pdf(user_name, rows, colour_lookup):
    """Return PDF bytes containing all manual readings added by the user."""
    pdf = _PdfCanvas()
    brand = (0.043, 0.310, 0.424)
    muted = (0.32, 0.42, 0.45)
    soft_bg = (0.95, 0.975, 0.98)
    border = (0.82, 0.88, 0.90)

    count = len(rows)
    avg_aqi = round(sum(r['aqi'] for r in rows) / count, 1) if count else 0
    max_aqi = max((r['aqi'] for r in rows), default=0)

    def draw_table_header(y_top):
        cols = [
            (40, 'Date'),
            (105, 'City'),
            (190, 'AQI'),
            (230, 'Category'),
            (310, 'Main'),
            (355, 'PM2.5'),
            (400, 'PM10'),
            (445, 'NO2'),
            (485, 'SO2'),
            (522, 'CO/O3'),
        ]
        pdf.rect(40, y_top - 20, pdf.PAGE_W - 80, 20, fill=(0.91, 0.95, 0.96), stroke=border)
        for cx, label in cols:
            pdf.text(cx + 4, y_top - 13, label, size=7.8, bold=True)
        return cols, y_top - 20

    _draw_header(pdf, 'All Manual Readings Summary', f'{count} reading(s)')
    y = pdf.PAGE_H - 114
    pdf.text(40, y, f"User: {user_name or 'Registered User'}", size=11, bold=True)
    y -= 20

    # Summary boxes
    box_w = (pdf.PAGE_W - 100) / 3
    stats = [
        ('Total Manual Readings', str(count)),
        ('Average AQI', str(avg_aqi) if count else '-'),
        ('Highest AQI', str(max_aqi) if count else '-'),
    ]
    for idx, (label, val) in enumerate(stats):
        bx = 40 + idx * (box_w + 10)
        pdf.rect(bx, y - 46, box_w, 46, fill=soft_bg, stroke=border)
        pdf.text(bx + 10, y - 16, label, size=8, color=muted)
        pdf.text(bx + 10, y - 36, val, size=15, bold=True, color=brand)
    y -= 66

    if not rows:
        pdf.text(40, y, 'No manual readings have been added yet.', size=10.5, color=muted)
    else:
        cols, y = draw_table_header(y)
        for idx, r in enumerate(rows):
            if y < 74:
                pdf.new_page()
                _draw_header(pdf, 'All Manual Readings Summary (cont.)', f'{count} reading(s)')
                cols, y = draw_table_header(pdf.PAGE_H - 108)
            row_h = 20
            bg = (1, 1, 1) if idx % 2 == 0 else (0.975, 0.988, 0.99)
            pdf.rect(40, y - row_h, pdf.PAGE_W - 80, row_h, fill=bg, stroke=border, line_width=0.4)
            cat_rgb = _hex_to_rgb(colour_lookup(r['aqi'])[1])
            co_o3 = f"{r['co'] if r.get('co') is not None else '-'}/{r['o3'] if r.get('o3') is not None else '-'}"
            pdf.text(cols[0][0] + 4, y - 13, str(r['reading_date']), size=7.6)
            pdf.text(cols[1][0] + 4, y - 13, str(r['city'])[:15], size=7.6)
            pdf.text(cols[2][0] + 4, y - 13, str(r['aqi']), size=8, bold=True)
            pdf.text(cols[3][0] + 4, y - 13, str(r['category']), size=7.6, color=cat_rgb)
            pdf.text(cols[4][0] + 4, y - 13, str(r['main_pollutant']), size=7.6)
            pdf.text(cols[5][0] + 4, y - 13, '-' if r.get('pm25') is None else str(r['pm25']), size=7.4)
            pdf.text(cols[6][0] + 4, y - 13, '-' if r.get('pm10') is None else str(r['pm10']), size=7.4)
            pdf.text(cols[7][0] + 4, y - 13, '-' if r.get('no2') is None else str(r['no2']), size=7.4)
            pdf.text(cols[8][0] + 4, y - 13, '-' if r.get('so2') is None else str(r['so2']), size=7.4)
            pdf.text(cols[9][0] + 4, y - 13, co_o3[:10], size=7.0)
            y -= row_h

    return pdf.finish()
