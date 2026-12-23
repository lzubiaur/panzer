# Movie subtitles: Azel: Panzer Dragoon RPG (Japanese, disc 1)

A small proof of concept that lists the movie subtitles of the game and writes
a copy of the disc image with one line replaced, for testing in the
Yabasanshiro emulator. Python 3.8+, standard library only.

## The idea
- The disc image is a list of 2352-byte sectors. Each holds 2048 bytes of file
  data, plus a header and checksums.
- The file `MOVIE.DAT`, found through the disc's directory, holds the
  subtitles of 47 movies. For each movie it has the texts, then a timing table:
  one 8-byte record per line (start frame, end frame, pointer to the text).
- Text uses 2 bytes per character: `80 xx` comes from the shared font (kana,
  A-Z, 0-9), and `81 xx` from the movie's own font (kanji, shown as `[81xx]`).
- To replace a line, we copy the image, write the new text over the old one,
  fill the rest with `00`, recompute the checksums of the changed sectors,
  read the text back to check it, and write a matching `.cue`.

## Folders
| Folder | Contents |
|---|---|
| `data/game/` | original game data, read-only, never committed |
| `data/deliverable/` | images made for people to use |
| `data/intermediate/` | test images and `run.log`, for inspection, never committed |

## Commands
```
python3 subtitles.py movies  data/game/02082.img
python3 subtitles.py list    data/game/02082.img [--movie N]
python3 subtitles.py replace data/game/02082.img 1 "WIZCORP" data/deliverable/manual.img [--movie N]
```
- `movies`: each movie number, its number of lines and its first line.
- `list`: the lines of one movie (default 0): line number, start and end
  frame, max characters, text.
- `replace`: writes `manual.img` and `manual.cue`. Load the `.cue` in the
  emulator. The original image is never changed.

Each command logs its steps and ends with a summary. To also save the output
to `data/intermediate/run.log` (replaced on each run), use `run.sh` with the
same arguments:
```
bash run.sh list data/game/02082.img
```

## Code
| File | Job |
|---|---|
| `subtitles.py` | the command line |
| `lib/disc_image.py` | reads sectors and files from the raw image |
| `lib/movie_subtitles.py` | finds the movies and lines in `MOVIE.DAT` |
| `lib/text_codec.py` | converts text bytes to readable text and back |
| `lib/patcher.py` | writes the new line into a copy of the image |
| `lib/checksum.py` | CD sector checksums: treat as a black box |

## Current limits
- Japanese disc 1 only.
- The new text can't be longer than the original line (`list` shows the max).
  Shorter text is filled with `00`.
- Uppercase A-Z, 0-9, space, kana and the punctuation of the shared font only.
- Kanji can't be written. Existing kanji show as codes such as `[8100]`.
- Movies are shown by number, not by name.
- Only tested in an emulator, not on real hardware.
- An existing output file is never overwritten: delete it or choose another name.

## TODO
- Lowercase letters (the game's font has none).
- Longer text: move the text and rewrite the pointers.
- Change the timing (start and end frames).
- Name each movie (the old script lists 47 names in `MOVIE.DAT` order).
- Find out whether Yabasanshiro needs the sector checksums at all.
