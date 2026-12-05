import os
import struct
import zlib
import binascii

# 5x7 bitmap font dictionary (each character represented as 7 rows of 5 booleans/integers)
# Width is 5 pixels per character.
FONT_5X7 = {
    ' ': [0,0,0,0,0,0,0],
    '.': [0,0,0,0,0,1,1],
    ',': [0,0,0,0,0,1,2],
    '\'': [1,1,0,0,0,0,0],
    '-': [0,0,0,31,0,0,0],
    ':': [0,0,12,0,12,0,0],
    '%': [25,18,4,8,16,9,19],
    '0': [14,17,19,21,25,17,14],
    '1': [4,12,4,4,4,4,14],
    '2': [14,17,1,2,4,8,31],
    '3': [31,1,2,6,1,17,14],
    '4': [2,6,10,18,31,2,2],
    '5': [31,16,30,1,1,17,14],
    '6': [14,16,30,17,17,17,14],
    '7': [31,1,2,4,8,8,8],
    '8': [14,17,17,14,17,17,14],
    '9': [14,17,17,15,1,1,14],
    'A': [14,17,17,31,17,17,17],
    'B': [30,17,17,30,17,17,30],
    'C': [14,17,16,16,16,17,14],
    'D': [30,17,17,17,17,17,30],
    'E': [31,16,16,30,16,16,31],
    'F': [31,16,16,30,16,16,16],
    'G': [14,17,16,23,17,17,14],
    'H': [17,17,17,31,17,17,17],
    'I': [14,4,4,4,4,4,14],
    'J': [7,2,2,2,2,18,12],
    'K': [17,18,20,24,20,18,17],
    'L': [16,16,16,16,16,16,31],
    'M': [17,27,21,17,17,17,17],
    'N': [17,25,21,19,17,17,17],
    'O': [14,17,17,17,17,17,14],
    'P': [30,17,17,30,16,16,16],
    'Q': [14,17,17,17,21,18,13],
    'R': [30,17,17,30,20,18,17],
    'S': [14,16,16,14,1,1,30],
    'T': [31,4,4,4,4,4,4],
    'U': [17,17,17,17,17,17,14],
    'V': [17,17,17,17,17,10,4],
    'W': [17,17,17,21,21,27,17],
    'X': [17,17,10,4,10,17,17],
    'Y': [17,17,10,4,4,4,4],
    'Z': [31,1,2,4,8,16,31],
}

def get_glyph(c):
    return FONT_5X7.get(c, FONT_5X7[' '])

def text_width(s, scale):
    if not s:
        return 0
    return (len(s) * 6 - 1) * scale

def wrap(s, max_w, scale):
    words = s.split()
    if not words:
        return [""]
    lines = []
    current_line = []
    for w in words:
        test_line = " ".join(current_line + [w])
        if text_width(test_line, scale) <= max_w or not current_line:
            current_line.append(w)
        else:
            lines.append(" ".join(current_line))
            current_line = [w]
    if current_line:
        lines.append(" ".join(current_line))
    return lines

class ImageCanvas:
    def __init__(self, width=1024, height=1024):
        self.width = width
        self.height = height
        self.buf = bytearray(width * height * 3)
        bg = (15, 30, 58)
        for i in range(0, len(self.buf), 3):
            self.buf[i] = bg[0]
            self.buf[i+1] = bg[1]
            self.buf[i+2] = bg[2]

    def set_pixel(self, x, y, color):
        if 0 <= x < self.width and 0 <= y < self.height:
            idx = (y * self.width + x) * 3
            self.buf[idx] = color[0]
            self.buf[idx+1] = color[1]
            self.buf[idx+2] = color[2]

    def fill_rect(self, x, y, w, h, color):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.width, x + w)
        y1 = min(self.height, y + h)
        for cy in range(y0, y1):
            row_offset = cy * self.width * 3
            for cx in range(x0, x1):
                idx = row_offset + cx * 3
                self.buf[idx] = color[0]
                self.buf[idx+1] = color[1]
                self.buf[idx+2] = color[2]

    def draw_line(self, x0, y0, x1, y1, color):
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            self.set_pixel(x0, y0, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    def draw_circle(self, xc, yc, r, color, filled=False):
        if filled:
            for dy in range(-r, r + 1):
                dx = int((r*r - dy*dy) ** 0.5 + 0.5)
                self.draw_line(xc - dx, yc + dy, xc + dx, yc + dy, color)
            return

        x = 0
        y = r
        d = 3 - 2 * r
        while x <= y:
            for px, py in [
                (xc + x, yc + y), (xc - x, yc + y),
                (xc + x, yc - y), (xc - x, yc - y),
                (xc + y, yc + x), (xc - y, yc + x),
                (xc + y, yc - x), (xc - y, yc - x)
            ]:
                self.set_pixel(px, py, color)
            if d < 0:
                d += 4 * x + 6
            else:
                d += 4 * (x - y) + 10
                y -= 1
            x += 1

    def draw_text(self, x, y, s, scale, color):
        cur_x = x
        for c in s:
            glyph = get_glyph(c)
            for row_idx, row_val in enumerate(glyph):
                for col_idx in range(5):
                    if (row_val & (1 << (4 - col_idx))):
                        for px in range(scale):
                            for py in range(scale):
                                self.set_pixel(cur_x + col_idx * scale + px, y + row_idx * scale + py, color)
            cur_x += 6 * scale

    def save_png(self, path):
        raw_data = bytearray()
        for y in range(self.height):
            raw_data.append(0)
            row_start = y * self.width * 3
            raw_data.extend(self.buf[row_start:row_start + self.width * 3])

        compressed = zlib.compress(raw_data, level=9)

        def make_chunk(chunk_type, data):
            chunk = chunk_type + data
            crc = binascii.crc32(chunk) & 0xffffffff
            return struct.pack('>I', len(data)) + chunk + struct.pack('>I', crc)

        png_bytes = bytearray(b'\x89PNG\r\n\x1a\n')
        ihdr_data = struct.pack('>IIBBBBB', self.width, self.height, 8, 2, 0, 0, 0)
        png_bytes.extend(make_chunk(b'IHDR', ihdr_data))
        png_bytes.extend(make_chunk(b'IDAT', compressed))
        png_bytes.extend(make_chunk(b'IEND', b''))

        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(png_bytes)

def main():
    canvas = ImageCanvas(1024, 1024)

    # 1. Masthead
    canvas.fill_rect(0, 0, 1024, 110, (185, 28, 28))
    masthead_text = "WORLD NEWS - FRIDAY 4 DECEMBER 2026"
    m_scale = 4
    m_w = text_width(masthead_text, m_scale)
    m_x = (1024 - m_w) // 2
    canvas.draw_text(m_x, 38, masthead_text, m_scale, (255, 255, 255))

    # 2. Lead block
    lead_headline = "KYIV HIT BY MISSILES AGAIN"
    lead_summary = "TWO KILLED, 11 HURT IN FRIDAY EVENING ATTACK, OFFICIALS SAY"

    h_scale = 5
    h_lines = wrap(lead_headline, 650, h_scale)
    cur_y = 150
    for line in h_lines:
        canvas.draw_text(40, cur_y, line, h_scale, (255, 255, 255))
        cur_y += 8 * h_scale

    s_scale = 3
    s_lines = wrap(lead_summary, 650, s_scale)
    cur_y = max(cur_y + 10, 260)
    for line in s_lines:
        canvas.draw_text(40, cur_y, line, s_scale, (200, 215, 235))
        cur_y += 8 * s_scale

    # Lead graphic
    cx, cy = 852, 280
    canvas.draw_circle(cx, cy, 70, (120, 140, 175), filled=False)
    canvas.draw_circle(cx, cy, 40, (160, 80, 80), filled=False)
    canvas.draw_circle(cx, cy, 10, (220, 50, 50), filled=True)
    canvas.draw_line(cx - 90, cy, cx + 90, cy, (100, 120, 150))
    canvas.draw_line(cx, cy - 90, cx, cy + 90, (100, 120, 150))
    canvas.draw_line(cx - 110, cy - 110, cx - 10, cy - 10, (230, 230, 230))
    canvas.draw_line(cx - 111, cy - 111, cx - 9, cy - 9, (230, 230, 230))

    canvas.draw_line(40, 435, 984, 435, (60, 85, 120))

    # 3. Story grid
    stories = [
        {
            "headline": "PAPUA TOLL RISES TO 62",
            "summary": "POLICE REPORT 39 DEAD IN WAMENA, 69 HURT, 11,111 DISPLACED",
            "color": (232, 168, 56)
        },
        {
            "headline": "BLAST KILLS FIVE AT SAROV",
            "summary": "RUSSIA NUCLEAR CENTRE FIRE, OFFICIALS SAY NO RADIATION LEAKED",
            "color": (122, 156, 198)
        },
        {
            "headline": "GAZA FORCE IN 30 DAYS",
            "summary": "CHIEF SAYS GAZA FORCE MAY ENTER IN 30 TO 60 DAYS",
            "color": (201, 111, 74)
        },
        {
            "headline": "US JOBS FALL, STOCKS SLIDE",
            "summary": "PAYROLLS FALL 6,000 IN NOVEMBER, NASDAQ DROPS 2.4 PERCENT",
            "color": (46, 139, 106)
        },
        {
            "headline": "KENNEDY CENTER CAN CLOSE",
            "summary": "JUDGE LIFTS BAN ON 2-YEAR CLOSURE, NAME BAN STAYS",
            "color": (142, 107, 191)
        },
    ]

    coords = [
        (40, 450, 452),
        (532, 450, 452),
        (40, 630, 452),
        (532, 630, 452),
        (40, 810, 944),
    ]

    for i, story in enumerate(stories):
        bx, by, bw = coords[i]
        canvas.fill_rect(bx, by + 4, 24, 24, story["color"])

        text_x = bx + 36
        content_w = bw - 36

        h_scale = 3
        h_lines = wrap(story["headline"], content_w, h_scale)
        ty = by
        for line in h_lines:
            canvas.draw_text(text_x, ty, line, h_scale, (255, 255, 255))
            ty += 8 * h_scale

        s_scale = 2
        s_lines = wrap(story["summary"], content_w, s_scale)
        ty = max(ty + 6, by + 36)
        for line in s_lines:
            canvas.draw_text(text_x, ty, line, s_scale, (190, 205, 225))
            ty += 9 * s_scale

    # 4. Footer strip
    canvas.draw_line(40, 955, 984, 955, (60, 85, 120))
    footer_text = "FRIDAY 4 DECEMBER 2026 - WORLD NEWS IN ONE IMAGE"
    f_scale = 2
    f_w = text_width(footer_text, f_scale)
    f_x = (1024 - f_w) // 2
    canvas.draw_text(f_x, 968, footer_text, f_scale, (170, 190, 215))

    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    out_path = os.path.join(outdir, "entry.png")
    canvas.save_png(out_path)

if __name__ == "__main__":
    main()
