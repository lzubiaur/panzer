#!/usr/bin/env python3
"""List and replace movie subtitles in "Azel: Panzer Dragoon RPG" (Japanese, disc 1).

    python3 subtitles.py movies  data/game/02082.img
    python3 subtitles.py list    data/game/02082.img [--movie N]
    python3 subtitles.py replace data/game/02082.img 1 "WIZCORP" data/deliverable/manual.img [--movie N]

The original image is never changed: `replace` writes a new image and .cue.
See README.md for the idea and the current limits.
"""
import argparse
import logging
import sys

from lib.disc_image import DiscImage, image_position
from lib.errors import UserError
from lib.movie_subtitles import MOVIE_FILE_NAME, MovieFile
from lib import patcher
from lib.text_codec import encode_text

log = logging.getLogger("subtitles")


def open_movie_file(image_path):
    """Read MOVIE.DAT from the image. Returns (disc, its start sector, MovieFile)."""
    disc = DiscImage(image_path)
    start_sector, size = disc.find_file(MOVIE_FILE_NAME)
    log.info("Found %s at sector %d, %d bytes", MOVIE_FILE_NAME, start_sector, size)
    return disc, start_sector, MovieFile(disc.read_file(MOVIE_FILE_NAME))


def print_summary(rows):
    """Print the final summary: a list of (label, value)."""
    print()
    print("=== Summary ===")
    for label, value in rows:
        print("%-16s %s" % (label + ":", value))


def movies_command(args):
    _, _, movie_file = open_movie_file(args.image)
    print()
    print("%5s %6s  %s" % ("movie", "lines", "first line"))
    total_lines = 0
    for movie in range(movie_file.movie_count()):
        lines = movie_file.lines(movie)
        total_lines += len(lines)
        print("%5d %6d  %s" % (movie, len(lines), lines[0].text))
    print_summary([("Image", args.image),
                   ("Movies", movie_file.movie_count()),
                   ("Subtitle lines", total_lines)])


def list_command(args):
    _, _, movie_file = open_movie_file(args.image)
    lines = movie_file.lines(args.movie)
    print()
    print("Movie %d. [81xx] = kanji from the movie's own font, {xx} = 1-byte code." % args.movie)
    print("%4s %6s %6s %5s  %s" % ("line", "start", "end", "max", "text"))
    for line in lines:
        print("%4d %6d %6d %5d  %s" % (line.number, line.start_frame, line.end_frame,
                                       line.max_characters, line.text))
    print_summary([("Image", args.image),
                   ("Movie", "%d (movies go from 0 to %d)" % (args.movie,
                                                              movie_file.movie_count() - 1)),
                   ("Lines", len(lines))])


def replace_command(args):
    # Check everything we can before the slow copy, so a mistake fails fast.
    patcher.check_output_is_free(args.output)
    disc, start_sector, movie_file = open_movie_file(args.image)
    lines = movie_file.lines(args.movie)
    if not 0 <= args.line < len(lines):
        raise UserError("movie %d has lines 0 to %d, not %d. Run 'list' to see them."
                        % (args.movie, len(lines) - 1, args.line))
    line = lines[args.line]
    new_raw = encode_text(args.text)
    new_bytes = patcher.padded_text(line, new_raw)
    log.info("Line %d of movie %d: frames %d-%d, room for %d characters, at 0x%X in %s",
             line.number, line.movie, line.start_frame, line.end_frame,
             line.max_characters, line.text_offset, MOVIE_FILE_NAME)
    log.info("Old text: %s  (%s)", line.text, line.raw_text.hex(" "))
    log.info("New text: %s  (%s)", args.text, new_bytes.hex(" "))

    patcher.copy_image(args.image, args.output)
    changed_sectors = patcher.write_line(args.output, start_sector, line, new_bytes)
    patcher.check_line(args.output, line, new_raw)
    new_cue = patcher.write_cue(args.image, args.output)

    print_summary([("Original image", "%s (not changed)" % args.image),
                   ("Movie / line", "%d / %d" % (line.movie, line.number)),
                   ("Old text", line.text),
                   ("New text", "%s (%d of %d characters)" % (args.text, len(new_raw) // 2,
                                                              line.max_characters)),
                   ("Image position", "0x%X" % image_position(start_sector, line.text_offset)),
                   ("Sectors changed", ", ".join(str(s) for s in changed_sectors)),
                   ("Read-back", "OK"),
                   ("New image", args.output),
                   ("New cue", new_cue or "not written (see warning above)")])


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    movies = commands.add_parser("movies", help="list the movies that have subtitles")
    movies.add_argument("image", help="raw disc image, e.g. data/game/02082.img")
    movies.set_defaults(run=movies_command)

    listing = commands.add_parser("list", help="list the subtitle lines of one movie")
    listing.add_argument("image", help="raw disc image, e.g. data/game/02082.img")
    listing.add_argument("--movie", type=int, default=0, help="movie number (default 0)")
    listing.set_defaults(run=list_command)

    replace = commands.add_parser("replace", help="write a copy of the image with one line changed")
    replace.add_argument("image", help="raw disc image, e.g. data/game/02082.img")
    replace.add_argument("line", type=int, help="line number, as shown by 'list'")
    replace.add_argument("text", help='new text, uppercase, e.g. "WIZCORP"')
    replace.add_argument("output", help="new image, e.g. data/deliverable/manual.img")
    replace.add_argument("--movie", type=int, default=0, help="movie number (default 0)")
    replace.set_defaults(run=replace_command)
    return parser.parse_args()


def main():
    # Messages and results both go to the console; run.sh also saves them to a log file.
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s",
                        stream=sys.stdout)
    args = parse_arguments()
    try:
        args.run(args)
    except UserError as error:
        log.error("%s", error)
        print_summary([("Command", args.command),
                       ("Result", "FAILED (see the error above)")])
        sys.exit(1)


if __name__ == "__main__":
    main()
