"""Read files from a raw CD image (.img/.bin with 2352-byte sectors).

A CD is a list of sectors. In a raw image each sector takes 2352 bytes:

    16 bytes header | 2048 bytes of file data | 288 bytes of checksums

The files themselves are found through the ISO 9660 file system, the
standard directory format of data CDs.
"""
import logging
import os
import struct

from lib.errors import UserError

log = logging.getLogger(__name__)

SECTOR_SIZE = 2352     # bytes per sector in a raw image
HEADER_SIZE = 16       # sync pattern, address and mode, before the data
DATA_SIZE = 2048       # file data bytes per sector

# Every raw sector starts with this sync pattern: 00, ten FF, 00.
SYNC_PATTERN = b"\x00" + b"\xff" * 10 + b"\x00"
MODE_BYTE_POSITION = 15        # last byte of the header
MODE_1 = 1                     # data sectors with 2048 bytes of data

# ISO 9660: the volume description is at sector 16; it holds the root directory.
VOLUME_INFO_SECTOR = 16
VOLUME_ID = b"CD001"
ROOT_RECORD_POSITION = 156     # root directory record inside the volume description

# Positions inside a directory record (numbers are little-endian).
RECORD_LENGTH = 0
RECORD_START_SECTOR = 2
RECORD_FILE_SIZE = 10
RECORD_FLAGS = 25
RECORD_NAME_LENGTH = 32
RECORD_NAME = 33
FLAG_DIRECTORY = 0x02
SELF_AND_PARENT = (b"\x00", b"\x01")   # the "." and ".." entries


def image_position(start_sector, offset):
    """Byte position in the image of byte `offset` of a file starting at `start_sector`.

    Example: offset 0x11 of a file at sector 186820 is at
    186820 * 2352 + 16 + 0x11 = 0x1A30B8E1.
    """
    sector = start_sector + offset // DATA_SIZE
    return sector * SECTOR_SIZE + HEADER_SIZE + offset % DATA_SIZE


def sectors_needed(size):
    """How many sectors a file of `size` bytes uses (the last one may be partly filled)."""
    return (size + DATA_SIZE - 1) // DATA_SIZE


class DiscImage:
    """A raw CD image opened read-only, with the list of its files."""

    def __init__(self, path):
        self.path = path
        self.files = {}    # file name -> (start sector, size in bytes)
        log.info("Opening disc image %s", path)
        if not os.path.isfile(path):
            raise UserError("the image %s does not exist. Check the path." % path)
        self._check_format()
        root_sector, root_size = self._root_directory()
        self._read_directory(root_sector, root_size, visited=set())
        log.info("Found %d files on the disc", len(self.files))

    def read_raw_sector(self, sector):
        """The full 2352 bytes of a sector."""
        with open(self.path, "rb") as image:
            image.seek(sector * SECTOR_SIZE)
            raw = image.read(SECTOR_SIZE)
        if len(raw) != SECTOR_SIZE:
            raise UserError("the image ends before sector %d. The file may be "
                            "incomplete: extract or copy it again." % sector)
        return raw

    def read_sector(self, sector):
        """Only the 2048 data bytes of a sector."""
        return self.read_raw_sector(sector)[HEADER_SIZE:HEADER_SIZE + DATA_SIZE]

    def find_file(self, name):
        """(start sector, size) of a file, for example find_file("MOVIE.DAT")."""
        if name not in self.files:
            raise UserError("%s is not on this disc. Check that the image is "
                            "disc 1 of the Japanese release." % name)
        return self.files[name]

    def read_file(self, name):
        """The bytes of a file."""
        start_sector, size = self.find_file(name)
        data = b""
        for i in range(sectors_needed(size)):
            data += self.read_sector(start_sector + i)
        return data[:size]

    def _check_format(self):
        volume_sector = self.read_raw_sector(VOLUME_INFO_SECTOR)
        if volume_sector[:len(SYNC_PATTERN)] != SYNC_PATTERN:
            raise UserError("%s is not a raw image with 2352-byte sectors. Use the "
                            ".img/.bin file, not an .iso." % self.path)
        if volume_sector[MODE_BYTE_POSITION] != MODE_1:
            raise UserError("the data track is not Mode 1, which this tool does not handle.")

    def _root_directory(self):
        volume = self.read_sector(VOLUME_INFO_SECTOR)
        if volume[1:1 + len(VOLUME_ID)] != VOLUME_ID:
            raise UserError("no ISO 9660 file system found at sector %d." % VOLUME_INFO_SECTOR)
        record = volume[ROOT_RECORD_POSITION:]
        start_sector = struct.unpack_from("<I", record, RECORD_START_SECTOR)[0]
        size = struct.unpack_from("<I", record, RECORD_FILE_SIZE)[0]
        return start_sector, size

    def _read_directory(self, start_sector, size, visited):
        """Add the files of a directory, and of its subdirectories, to self.files."""
        if start_sector in visited:     # protects against loops in a damaged image
            return
        visited.add(start_sector)
        for i in range(sectors_needed(size)):
            sector = self.read_sector(start_sector + i)
            position = 0
            # Records never cross a sector; a zero length means "no more records here".
            while position < DATA_SIZE and sector[position + RECORD_LENGTH] != 0:
                self._read_record(sector, position, visited)
                position += sector[position + RECORD_LENGTH]

    def _read_record(self, sector, position, visited):
        record = sector[position:]
        name_length = record[RECORD_NAME_LENGTH]
        name = record[RECORD_NAME:RECORD_NAME + name_length]
        start_sector = struct.unpack_from("<I", record, RECORD_START_SECTOR)[0]
        size = struct.unpack_from("<I", record, RECORD_FILE_SIZE)[0]
        if record[RECORD_FLAGS] & FLAG_DIRECTORY:
            if name not in SELF_AND_PARENT:
                self._read_directory(start_sector, size, visited)
            return
        # Names end with a version number: "MOVIE.DAT;1" -> "MOVIE.DAT"
        clean_name = name.decode("latin1").split(";")[0].upper()
        self.files.setdefault(clean_name, (start_sector, size))
