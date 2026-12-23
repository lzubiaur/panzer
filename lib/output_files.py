"""Checks done before writing any output file."""
import os

from lib.errors import UserError


def check_new_file(path):
    """Refuse to overwrite a file, and refuse a folder that does not exist."""
    if os.path.exists(path):
        raise UserError("%s already exists. Delete it or choose another output name." % path)
    folder = os.path.dirname(path) or "."
    if not os.path.isdir(folder):
        raise UserError("the output folder %s does not exist. Create it first." % folder)
