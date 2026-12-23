"""Build the HTML page of the `export` command.

Each subtitle line is drawn as a small black-and-white PNG picture, 16 pixels
per character, next to its text. Kanji come from the movie's font. Kana come
from the shared font, which this tool cannot find on the disc yet, so they are
drawn as empty boxes (the text column shows them).

The PNG files are written by hand with the standard library (zlib) so that
no image library is needed. They are put inside the page, so it is one file.
"""
import base64
import html
import struct
import zlib

from lib.text_codec import MOVIE_FONT, decode_text, split_characters

CHARACTER_PIXELS = 16      # characters are 16 x 16 pixels
WHITE = 255
BLACK = 0

PAGE_START = """<!doctype html>
<meta charset="utf-8">
<title>Movie subtitles</title>
<style>
body { background: #111; color: #ccc; font: 14px sans-serif; margin: 24px }
td, th { padding: 4px 12px 4px 0; vertical-align: middle; text-align: left }
img { height: 32px; image-rendering: pixelated; display: block }
h2 { color: #fff; margin: 28px 0 6px }
</style>
<p>Bracketed codes such as [8100] are kanji from the movie's own font: the
picture shows them. Kana are drawn as boxes: read them in the text column.
Use the movie and line numbers in the CSV file given to: replace IMAGE CSV OUTPUT</p>
"""


def picture_rows(picture):
    """The 16 rows of a 32-byte character picture, each as a 16-bit number."""
    rows = []
    for y in range(CHARACTER_PIXELS):
        rows.append(struct.unpack_from(">H", picture, y * 2)[0])
    return rows


def empty_box_rows():
    """A hollow square, for a character we have no picture for."""
    full_line = 0xFFFF
    sides_only = 0x8001
    return [full_line] + [sides_only] * (CHARACTER_PIXELS - 2) + [full_line]


def character_rows(character, movie_pictures):
    """The 16 rows to draw for one character (1 or 2 bytes)."""
    if len(character) == 1:                    # 1-byte code: nothing to draw
        return [0] * CHARACTER_PIXELS
    first_byte, code = character[0], character[1]
    if first_byte == MOVIE_FONT and movie_pictures and code < len(movie_pictures):
        return picture_rows(movie_pictures[code])
    return empty_box_rows()


def draw_line(raw_text, movie_pictures):
    """Pixels of a whole line: 16 rows, each a list of WHITE/BLACK values."""
    characters = split_characters(raw_text)
    width = max(1, len(characters)) * CHARACTER_PIXELS
    pixels = []
    for _ in range(CHARACTER_PIXELS):
        pixels.append([BLACK] * width)
    for n, character in enumerate(characters):
        rows = character_rows(character, movie_pictures)
        for y in range(CHARACTER_PIXELS):
            for x in range(CHARACTER_PIXELS):
                bit = (rows[y] >> (CHARACTER_PIXELS - 1 - x)) & 1
                if bit:
                    pixels[y][n * CHARACTER_PIXELS + x] = WHITE
    return pixels


def png_chunk(kind, data):
    """One PNG block: length, kind, data, checksum."""
    checksum = zlib.crc32(kind + data)
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def png_bytes(pixels):
    """A grayscale PNG file from rows of WHITE/BLACK values."""
    height, width = len(pixels), len(pixels[0])
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)   # 8-bit grayscale
    image_data = b""
    for row in pixels:
        image_data += b"\x00" + bytes(row)       # each row starts with filter type 0
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header)
            + png_chunk(b"IDAT", zlib.compress(image_data)) + png_chunk(b"IEND", b""))


def line_row(line, movie_pictures):
    """The HTML table row of one subtitle line."""
    picture = base64.b64encode(png_bytes(draw_line(line.raw_text, movie_pictures))).decode()
    return ("<tr><td>%d<td>%d<td>%d<td>%d<td><img src='data:image/png;base64,%s'><td>%s"
            % (line.number, line.start_frame, line.end_frame, line.max_characters,
               picture, html.escape(decode_text(line.raw_text))))


def movie_section(movie, name, lines, movie_pictures):
    """The heading and table of one movie."""
    parts = ["<h2>Movie %d (%s)</h2>" % (movie, name)]
    if movie_pictures is None:
        parts.append("<p>(%s.FNT is not on this disc: kanji are drawn as boxes)</p>" % name)
    parts.append("<table><tr><th>line<th>start<th>end<th>max<th>picture<th>text")
    for line in lines:
        parts.append(line_row(line, movie_pictures))
    parts.append("</table>")
    return "\n".join(parts)


def build_page(sections):
    """The whole page from the movie sections."""
    return PAGE_START + "\n".join(sections) + "\n"
