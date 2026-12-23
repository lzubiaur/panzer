#!/usr/bin/env python3
"""List, export and replace movie subtitles in "Azel: Panzer Dragoon RPG" (Japanese, disc 1).

    python3 subtitles.py movies  ../game/02082.img
    python3 subtitles.py list    ../game/02082.img [--movie N]
    python3 subtitles.py export  ../game/02082.img [--movie N] [--out FILE]
    python3 subtitles.py replace ../game/02082.img data/deliverable/movie0.csv data/deliverable/movie0.img

The original image is never changed: `replace` writes a new image and .cue.
See README.md for the idea and the current limits.
"""
import argparse
import logging
import sys

from lib import html_page, patcher
from lib.batch_file import read_changes
from lib.disc_image import DiscImage
from lib.errors import UserError
from lib.movie_font import movie_name, read_movie_font
from lib.movie_subtitles import MOVIE_FILE_NAME, MovieFile
from lib.output_files import check_new_file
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


def export_command(args):
    check_new_file(args.out)
    disc, _, movie_file = open_movie_file(args.image)
    if args.movie is None:
        movies = list(range(movie_file.movie_count()))
    else:
        movie_file.lines(args.movie)              # refuses a movie that does not exist
        movies = [args.movie]

    sections = []
    total_lines = 0
    movies_without_font = []
    for movie in movies:
        lines = movie_file.lines(movie)
        pictures = read_movie_font(disc, movie)
        if pictures is None:
            movies_without_font.append(str(movie))
        sections.append(html_page.movie_section(movie, movie_name(movie), lines, pictures))
        total_lines += len(lines)
    log.warning("The shared font (kana) is not read by this tool: kana are drawn as "
                "empty boxes, the text column shows them")

    with open(args.out, "w", encoding="utf-8") as page:
        page.write(html_page.build_page(sections))
    log.info("Wrote %s", args.out)

    print_summary([("Image", args.image),
                   ("Movies", ", ".join(str(m) for m in movies) if len(movies) < 5
                    else "%d (0 to %d)" % (len(movies), movies[-1])),
                   ("Lines", total_lines),
                   ("Without font", ", ".join(movies_without_font) or "none"),
                   ("Page", args.out)])


def replace_command(args):
    # Prepare every line before the slow copy, so a mistake fails fast.
    patcher.check_output_is_free(args.output)
    disc, start_sector, movie_file = open_movie_file(args.image)
    changes = []
    for movie, line_number, text in read_changes(args.csv):
        line = movie_file.lines(movie)[line_number]
        new_bytes = patcher.padded_text(line, encode_text(text))
        log.info("Movie %d line %d (room for %d): %s -> %s",
                 movie, line_number, line.max_characters, line.text, text)
        changes.append((line, new_bytes))

    patcher.copy_image(args.image, args.output)
    changed_sectors = set()
    for line, new_bytes in changes:
        changed_sectors.update(patcher.write_line(args.output, start_sector, line, new_bytes))
    new_cue = patcher.write_cue(args.image, args.output)

    print_summary([("Original image", "%s (not changed)" % args.image),
                   ("CSV file", args.csv),
                   ("Lines changed", len(changes)),
                   ("Sectors changed", ", ".join(str(s) for s in sorted(changed_sectors))),
                   ("New image", args.output),
                   ("New cue", new_cue or "not written (see warning above)")])


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    movies = commands.add_parser("movies", help="list the movies that have subtitles")
    movies.add_argument("image", help="raw disc image, e.g. ../game/02082.img")
    movies.set_defaults(run=movies_command)

    listing = commands.add_parser("list", help="list the subtitle lines of one movie")
    listing.add_argument("image", help="raw disc image, e.g. ../game/02082.img")
    listing.add_argument("--movie", type=int, default=0, help="movie number (default 0)")
    listing.set_defaults(run=list_command)

    export = commands.add_parser("export", help="write an HTML page with the lines drawn")
    export.add_argument("image", help="raw disc image, e.g. ../game/02082.img")
    export.add_argument("--movie", type=int, default=None,
                        help="movie number (default: all movies)")
    export.add_argument("--out", default="data/intermediate/subtitles.html",
                        help="HTML file to write (default data/intermediate/subtitles.html)")
    export.set_defaults(run=export_command)

    replace = commands.add_parser("replace", help="write a copy of the image with the lines of a CSV file changed")
    replace.add_argument("image", help="raw disc image, e.g. ../game/02082.img")
    replace.add_argument("csv", help="CSV file with the columns movie,line,text")
    replace.add_argument("output", help="new image, e.g. data/deliverable/movie0.img")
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
