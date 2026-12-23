"""Convert subtitle bytes to readable text and back.

Almost every character takes 2 bytes:
    80 xx = character xx of the SHARED font (kana, A-Z, 0-9, punctuation)
    81 xx = character xx of the movie's own font (its kanji), shown as [81xx]
A single 00 byte ends the text.

Examples:
    80 BE 80 BF 00   -> "AB"
    81 00 80 2E 00   -> "[8100]も"     (81 00 is a character, not the end!)

A few lines also contain a 1-byte code (a byte below 80), shown as {01}.
"""
from lib.errors import UserError

SHARED_FONT = 0x80
MOVIE_FONT = 0x81
END_OF_TEXT = 0x00
TWO_BYTE_LIMIT = 0x80     # a first byte from 80 up starts a 2-byte character

# Characters of the shared font, in code order: SHARED[0x01] is the space,
# SHARED[0xBE] is "A". Codes 0xFD-0xFF ("BP", "EXP", unused) are left out.
SHARED = (
    "※ 0123456789あいうえ" "おかきくけこさしすせそたちつてと"
    "なにぬねのはひふへほまみむめもや" "ゆよらりるれろわをん…()『』!"
    "?ー+。「」、・ヲァィゥェォャュ" "ョッ－アイウエオカキクケコサシス"
    "セソタチツテトナニヌネノハヒフヘ" "ホマミムメモヤユヨラリルレロワン"
    "ヴ×/ガギグゲゴザジズゼゾダヂヅ" "デドパピプペポバビブベボがぎぐげ"
    "ござじずぜぞだぢづでどぱぴぷぺぽ" "ばびぶべぼぁぃぅぇぉゃゅょっAB"
    "CDEFGHIJKLMNOPQR" "STUVWXYZ%威覚機技却究極"
    "型形撃御攻更国示銃準心性生素装体" "態着帝動売備標表物変防無力")
SHARED_SIZE = 0xFD
if len(SHARED) != SHARED_SIZE:
    raise RuntimeError("the SHARED table must have %d characters" % SHARED_SIZE)


def character_size(first_byte):
    """2 for a normal character, 1 for a 1-byte code."""
    if first_byte >= TWO_BYTE_LIMIT:
        return 2
    return 1


def read_text(data, offset):
    """The raw bytes of the text starting at `offset`, without the final 00.

    We step one character at a time instead of searching for the first 00 byte,
    because the second byte of a character can be 00 (81 00 = 何).
    """
    end = offset
    while end < len(data) and data[end] != END_OF_TEXT:
        end += character_size(data[end])
    return data[offset:end]


def split_characters(raw):
    """Cut text bytes into characters, for example 81 00 80 2E -> [81 00, 80 2E]."""
    characters = []
    position = 0
    while position < len(raw):
        size = character_size(raw[position])
        characters.append(raw[position:position + size])
        position += size
    return characters


def decode_character(character):
    """One character as readable text: 80 2E -> "も", 81 00 -> "[8100]", 01 -> "{01}"."""
    if len(character) == 1:
        return "{%02X}" % character[0]
    first_byte, code = character[0], character[1]
    if first_byte == SHARED_FONT and code < SHARED_SIZE:
        return SHARED[code]
    return "[%02X%02X]" % (first_byte, code)


def decode_text(raw):
    """Readable text, for example b"\\x81\\x00\\x80\\x2e" -> "[8100]も"."""
    text = ""
    for character in split_characters(raw):
        text += decode_character(character)
    return text


def encode_text(text):
    """Bytes for new text, for example "AB" -> 80 BE 80 BF. Refuses what we cannot write."""
    if not text:
        raise UserError("the new text is empty. Give at least one character.")
    raw = b""
    for character in text:
        if character.islower():
            raise UserError("lowercase letters are not supported yet (%r). The game's "
                            "font has none: write %r instead." % (character, text.upper()))
        if character not in SHARED:
            raise UserError("character %r is not in the game's shared font. Use A-Z, "
                            "0-9, space, kana or ! ? % ( ) / + ー 、 。" % character)
        raw += bytes([SHARED_FONT, SHARED.index(character)])
    return raw
