"""Read the CSV file of new subtitles given to `replace`.

The file has a header row, then one row per line to change:

    movie,line,text
    0,0,THIS IT?
    0,1,ALL CLEAR

Other columns are ignored, so the original text can stay next to the new one.
"""
import csv
import logging

from lib.errors import UserError

log = logging.getLogger(__name__)

COLUMNS = ("movie", "line", "text")


def read_changes(csv_path):
    """A list of (movie, line, text), in file order."""
    # utf-8-sig also reads files saved by Excel, which start with a hidden marker.
    with open(csv_path, encoding="utf-8-sig", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))
    changes = []
    for row_number, row in enumerate(rows, start=2):     # row 1 is the header
        try:
            if row["text"] is None:              # the row has fewer columns than the header
                raise ValueError
            changes.append((int(row["movie"]), int(row["line"]), row["text"]))
        except (KeyError, TypeError, ValueError):
            raise UserError("%s, row %d is malformed: %s. Each row needs the columns "
                            "%s, with numbers for movie and line."
                            % (csv_path, row_number, row, ", ".join(COLUMNS)))
    log.info("Read %d rows from %s", len(changes), csv_path)
    return changes
