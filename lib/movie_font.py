"""Read the kanji pictures of a movie's own font.

Each movie has a font file named after it (movie 0 -> EVT000_1.FNT). It holds
only the kanji that movie uses, in order: code 81 00 is the first picture,
81 01 the second, and so on. That is why the same code means a different
kanji in each movie.

File layout:
    16-byte header (number of kanji, ...)
    then 32 bytes per kanji: a 16x16 picture, 2 bytes per row, 1 bit per pixel
"""
import logging

log = logging.getLogger(__name__)

FONT_HEADER_SIZE = 16
PICTURE_SIZE = 32          # 16 rows x 2 bytes
FONT_EXTENSION = ".FNT"

# Movie names in MOVIE.DAT order, from the old script: the k-th timing table
# belongs to the k-th name. Checked on disc 1: for movies 0-11 (the ones whose
# font is on this disc), each font has exactly as many kanji as the movie uses.
MOVIE_NAMES = """
EVT000_1 EVT000_2 EVT000_3 EVT000_4 EVT000_5 EVT002 EVT004_2 EVT008 EVT016_1
EVT016_2 EVT016_3 EVT029 EVT040 EVT041 EVT043 EVT054 EVT060_1 EVT060_2 EVT067
EVT068_1 EVT068_2 EVT068_3 EVT072 EVT089 EVT117 EVT122_1 EVT122_2 EVT122_3
EVT122_4 EVT127_1 EVT127_2 EVT134_1 EVT134_2 EVT134_3 EVT135 EVT137 EVT144
EVT152 EVT155_1 EVT155_2 EVT155_3 EVT155_4 EVT155_5 EVT160_1 EVT160_2 EVT161_1
EVT161_2
""".split()


def movie_name(movie):
    """The name of a movie, for example 0 -> "EVT000_1". "unknown" past the list."""
    if 0 <= movie < len(MOVIE_NAMES):
        return MOVIE_NAMES[movie]
    return "unknown"


def read_movie_font(disc, movie):
    """The kanji pictures of a movie (a list of 32-byte pictures), or None if its
    font is not on this disc (most movies of discs 2-4)."""
    font_name = movie_name(movie) + FONT_EXTENSION
    if font_name not in disc.files:
        log.warning("Movie %d: %s is not on this disc, its kanji are drawn as empty boxes",
                    movie, font_name)
        return None
    data = disc.read_file(font_name)
    pictures = []
    for start in range(FONT_HEADER_SIZE, len(data) - PICTURE_SIZE + 1, PICTURE_SIZE):
        pictures.append(data[start:start + PICTURE_SIZE])
    log.info("Movie %d: read %d kanji pictures from %s", movie, len(pictures), font_name)
    return pictures
