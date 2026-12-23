"""Find the movie subtitles inside MOVIE.DAT.

MOVIE.DAT holds the subtitles of 47 movies. For each movie the file contains
its texts, then its timing table:

    texts:  "エッジ、どうだ?" 00 "[8100]もない、..." 00 ...
    table:  one 8-byte record per line, then an end record

A timing record is 8 bytes, big-endian:

    start frame (signed 16-bit) | end frame (signed 16-bit) | pointer (32-bit)

The pointer is where the text is in memory when the game runs: the game loads
MOVIE.DAT at address 0x00250000, so pointer = 0x00250000 + position of the
text in the file. A negative start frame marks the end of a table.

Example (movie 0, line 1): 03 DE 04 4C 00 25 00 11
    start frame 990, end frame 1100, text at 0x00250011 - 0x00250000 = 0x11
"""
import logging
import struct
from dataclasses import dataclass

from lib.errors import UserError
from lib.text_codec import decode_text, read_text

log = logging.getLogger(__name__)

MOVIE_FILE_NAME = "MOVIE.DAT"
POINTER_BASE = 0x00250000        # memory address where the game loads MOVIE.DAT
RECORD_SIZE = 8
RECORD_FORMAT = ">hhI"           # big-endian: signed 16, signed 16, unsigned 32
# The Saturn's processor reads a 32-bit pointer only from an address that is a
# multiple of 4, so the tables always start at a multiple of 4.
TABLE_ALIGNMENT = 4
BYTES_PER_CHARACTER = 2


@dataclass
class SubtitleLine:
    """One subtitle line of a movie."""
    movie: int          # movie number, in MOVIE.DAT order
    number: int         # line number inside the movie
    start_frame: int    # when the line appears
    end_frame: int      # when it disappears
    text_offset: int    # position of the text in MOVIE.DAT
    raw_text: bytes     # the text bytes, without the final 00

    @property
    def max_characters(self):
        """How many characters fit in the space of the original text."""
        return len(self.raw_text) // BYTES_PER_CHARACTER

    @property
    def text(self):
        return decode_text(self.raw_text)


class MovieFile:
    """The contents of MOVIE.DAT, split into movies and lines."""

    def __init__(self, data):
        self.data = data
        self.movies = self._find_movies()     # one list of SubtitleLine per movie
        if not self.movies:
            raise UserError("no timing table found in %s. Check that the image is "
                            "disc 1 of the Japanese release." % MOVIE_FILE_NAME)
        log.info("Found %d movies with subtitles in %s", len(self.movies), MOVIE_FILE_NAME)

    def movie_count(self):
        return len(self.movies)

    def lines(self, movie):
        """The lines of one movie, refusing a movie number that does not exist."""
        if not 0 <= movie < len(self.movies):
            raise UserError("there is no movie %d. Movies go from 0 to %d: run the "
                            "'movies' command to see them." % (movie, len(self.movies) - 1))
        return self.movies[movie]

    def _find_movies(self):
        """Scan the file for timing tables. Each table found is one movie.

        We cannot simply walk the texts to find where a table starts, because
        some lines are empty and the texts are not cleanly split per movie. Instead
        we look for records whose pointer points inside MOVIE.DAT: text bytes
        never look like that (see _is_timing_record).
        """
        movies = []
        offset = 0
        while offset + RECORD_SIZE <= len(self.data):
            if self._is_timing_record(offset):
                log.info("Movie %d: timing table at 0x%X", len(movies), offset)
                lines, offset = self._read_table(len(movies), offset)
                movies.append(lines)
            else:
                offset += TABLE_ALIGNMENT
        return movies

    def _read_record(self, offset):
        """(start frame, end frame, pointer) of the record at `offset`."""
        return struct.unpack_from(RECORD_FORMAT, self.data, offset)

    def _is_timing_record(self, offset):
        """True if the 8 bytes at `offset` look like a timing record.

        Example: 03 DE 04 4C 00 25 00 11 -> frames 990 to 1100, pointer 0x00250011.
        Text bytes can't pass this test: characters start with 80 or 81, which
        would make the start frame negative, and the pointer must begin with 00 25.
        """
        start_frame, end_frame, pointer = self._read_record(offset)
        text_offset = pointer - POINTER_BASE
        frames_ok = 0 <= start_frame <= end_frame
        pointer_ok = 0 <= text_offset < len(self.data)
        return frames_ok and pointer_ok

    def _read_table(self, movie, offset):
        """Read records from `offset` until the end record. Returns (lines, offset after it)."""
        lines = []
        while offset + RECORD_SIZE <= len(self.data) and self._is_timing_record(offset):
            start_frame, end_frame, pointer = self._read_record(offset)
            text_offset = pointer - POINTER_BASE
            line = SubtitleLine(movie=movie, number=len(lines),
                                start_frame=start_frame, end_frame=end_frame,
                                text_offset=text_offset,
                                raw_text=read_text(self.data, text_offset))
            lines.append(line)
            offset += RECORD_SIZE
        if offset + RECORD_SIZE > len(self.data) or self._read_record(offset)[0] >= 0:
            raise UserError("the timing table of movie %d does not end with an end "
                            "record (at 0x%X). %s has an unexpected layout: this "
                            "tool only knows disc 1 of the Japanese release."
                            % (movie, offset, MOVIE_FILE_NAME))
        return lines, offset + RECORD_SIZE
