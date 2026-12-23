"""Write a new subtitle into a copy of the disc image.

The original image is never opened for writing: we copy it first, then change
only the sectors that hold the line, in the copy.
"""
import logging
import os
import shutil

from lib.checksum import seal
from lib.disc_image import DATA_SIZE, HEADER_SIZE, SECTOR_SIZE, DiscImage, image_position
from lib.errors import UserError
from lib.movie_subtitles import MOVIE_FILE_NAME, MovieFile
from lib.text_codec import END_OF_TEXT

log = logging.getLogger(__name__)


def cue_path_for(image_path):
    """The .cue file that goes with an image: data/game/02082.img -> data/game/02082.cue"""
    return os.path.splitext(image_path)[0] + ".cue"


def check_output_is_free(output_path):
    """Refuse to overwrite anything, and refuse a folder that does not exist."""
    for path in (output_path, cue_path_for(output_path)):
        if os.path.exists(path):
            raise UserError("%s already exists. Delete it or choose another output name." % path)
    folder = os.path.dirname(output_path) or "."
    if not os.path.isdir(folder):
        raise UserError("the output folder %s does not exist. Create it first." % folder)


def padded_text(line, new_raw):
    """The new bytes, filled with 00 up to the size of the original text.

    Example: "WIZCORP" (14 bytes) in a 20-byte line -> 14 bytes + six 00.
    The text cannot grow: the next line starts right after it, and moving it
    would mean rewriting the pointers (not supported yet).
    """
    if len(new_raw) > len(line.raw_text):
        raise UserError("the new text has %d characters but line %d of movie %d holds "
                        "at most %d. Shorten it." % (len(new_raw) // 2, line.number,
                                                    line.movie, line.max_characters))
    return new_raw + bytes([END_OF_TEXT]) * (len(line.raw_text) - len(new_raw))


def copy_image(original_path, output_path):
    log.info("Copying %s to %s (this takes a few seconds)", original_path, output_path)
    shutil.copyfile(original_path, output_path)


def write_line(image_path, file_start_sector, line, new_bytes):
    """Write `new_bytes` over the line's text in the image, fixing each changed sector.

    The text can cross a sector boundary, so we work sector by sector:
    read the raw sector, change its data bytes, recompute its checksums, write it back.
    Returns the list of changed sector numbers.
    """
    changed_sectors = []
    with open(image_path, "r+b") as image:
        written = 0
        while written < len(new_bytes):
            file_offset = line.text_offset + written
            sector = file_start_sector + file_offset // DATA_SIZE
            position_in_data = file_offset % DATA_SIZE
            count = min(len(new_bytes) - written, DATA_SIZE - position_in_data)

            image.seek(sector * SECTOR_SIZE)
            raw_sector = bytearray(image.read(SECTOR_SIZE))
            start = HEADER_SIZE + position_in_data
            raw_sector[start:start + count] = new_bytes[written:written + count]
            seal(raw_sector)
            image.seek(sector * SECTOR_SIZE)
            image.write(raw_sector)

            log.info("Wrote %d bytes in sector %d at image position 0x%X, checksums updated",
                     count, sector, image_position(file_start_sector, file_offset))
            changed_sectors.append(sector)
            written += count
    return changed_sectors


def check_line(image_path, line, expected_raw):
    """Read the line back from the new image and compare it with what we meant to write."""
    log.info("Reading the line back from %s", image_path)
    movie_file = MovieFile(DiscImage(image_path).read_file(MOVIE_FILE_NAME))
    read_back = movie_file.lines(line.movie)[line.number].raw_text
    if read_back != expected_raw:
        raise UserError("read-back check failed: %s contains %s instead of %s. Do not "
                        "use this image." % (image_path, read_back.hex(" "), expected_raw.hex(" ")))
    log.info("Read-back OK")


def write_cue(original_image, new_image):
    """Write a .cue for the new image: a copy of the original .cue pointing at the new file.

    The .cue is the track list the emulator loads. Its FILE line names the image:
        FILE "02082.img" BINARY  ->  FILE "manual.img" BINARY
    Returns the path of the new .cue, or None if there was no .cue to copy.
    """
    original_cue = cue_path_for(original_image)
    if not os.path.exists(original_cue):
        log.warning("No %s found, so no .cue was written. Create one by hand.", original_cue)
        return None
    with open(original_cue, encoding="latin1") as cue:
        lines = cue.read().splitlines()
    file_lines = [n for n, text in enumerate(lines) if text.strip().upper().startswith("FILE ")]
    if len(file_lines) != 1:
        log.warning("%s lists %d files, so no .cue was written. Copy it and change "
                    "the FILE line by hand.", original_cue, len(file_lines))
        return None
    lines[file_lines[0]] = 'FILE "%s" BINARY' % os.path.basename(new_image)
    new_cue = cue_path_for(new_image)
    with open(new_cue, "w", encoding="latin1") as cue:
        cue.write("\n".join(lines) + "\n")
    log.info("Wrote %s", new_cue)
    return new_cue
