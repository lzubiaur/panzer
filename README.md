# Movie subtitles: Azel: Panzer Dragoon RPG (Japanese, disc 1)

A small proof of concept that lists the movie subtitles of the game, exports
them to an HTML page with the kanji drawn, and writes a copy of the disc image
with one line replaced, for testing in the Yabasanshiro emulator. Python 3.8+, standard library only.

## The idea
- The disc image is a list of 2352-byte sectors. Each holds 2048 bytes of file
  data, plus a header and checksums.
- The file `MOVIE.DAT`, found through the disc's directory, holds the
  subtitles of 47 movies. For each movie it has the texts, then a timing table:
  one 8-byte record per line (start frame, end frame, pointer to the text).
- Text uses 2 bytes per character: `80 xx` comes from the shared font (kana,
  A-Z, 0-9), and `81 xx` from the movie's own font (kanji, shown as `[81xx]`).
- To replace lines, we copy the image once, write each new text over the old
  one, fill the rest with `00`, recompute the checksums of the changed
  sectors, and write a matching `.cue`.

## Folders
| Folder | Contents |
|---|---|
| `../game/` | original game data, outside the project, read-only, never committed |
| `data/deliverable/` | images made for people to use |
| `data/intermediate/` | test images, `run.log`, exported pages, for inspection, never committed |

## Commands
```
python3 subtitles.py movies  ../game/02082.img
python3 subtitles.py list    ../game/02082.img [--movie N]
python3 subtitles.py export  ../game/02082.img [--movie N] [--out FILE]
python3 subtitles.py replace ../game/02082.img data/deliverable/movie0.csv data/deliverable/movie0.img
```
- `movies`: each movie number, its number of lines and its first line.
- `list`: the lines of one movie (default 0): line number, start and end
  frame, max characters, text.
- `export`: an HTML page (default `data/intermediate/subtitles.html`) with each
  line drawn using the movie's font, next to its text. All movies, or one
  with `--movie`. Use it to read the kanji, shown as `[81xx]` elsewhere.
- `replace`: writes `movie0.img` and `movie0.cue` with every line of the CSV
  file changed. Load the `.cue` in the emulator. The original image is never
  changed. The CSV file has a header row, then one row per line to change
  (other columns are ignored):
  ```
  movie,line,text
  0,0,THIS IT?
  0,1,ALL CLEAR
  ```

Each command logs its steps and ends with a summary. To also save the output
to `data/intermediate/run.log` (replaced on each run), use `run.sh` with the
same arguments:
```
bash run.sh list ../game/02082.img
```

## Code
| File | Job |
|---|---|
| `subtitles.py` | the command line |
| `lib/disc_image.py` | reads sectors and files from the raw image |
| `lib/movie_subtitles.py` | finds the movies and lines in `MOVIE.DAT` |
| `lib/text_codec.py` | converts text bytes to readable text and back |
| `lib/batch_file.py` | reads the CSV file of new lines |
| `lib/patcher.py` | writes the new lines into a copy of the image |
| `lib/movie_font.py` | movie names, and the kanji pictures of each movie's font |
| `lib/html_page.py` | draws the lines as PNG pictures and builds the page |
| `lib/output_files.py` | refuses to overwrite an output file |
| `lib/checksum.py` | CD sector checksums: treat as a black box |

## Current limits
- Japanese disc 1 only.
- The new text can't be longer than the original line (`list` shows the max).
  Shorter text is filled with `00`.
- Uppercase A-Z, 0-9, space, kana and the punctuation of the shared font only.
- Kanji can't be written. Existing kanji show as codes such as `[8100]`.
- Movies are shown by number; `export` also shows the name (from the old
  script's list, checked against the fonts of movies 0-11).
- `export`: kana are drawn as empty boxes (the shared font is not found yet;
  the text column shows them). Only movies 0-11 have their font on disc 1:
  for the others, kanji are boxes too.
- Only tested in an emulator, not on real hardware.
- An existing output file is never overwritten: delete it or choose another name.
- The CSV file is barely checked: it fails only when malformed, when a text is
  too long or has lowercase letters (or characters outside the font). A wrong
  movie or line number stops with a Python error. If a line is listed twice,
  the last row wins.

## TODO
- Lowercase letters (the game's font has none).
- Longer text: move the text and rewrite the pointers.
- Change the timing (start and end frames).
- Find the shared font, so `export` can draw kana too.
- Find out whether Yabasanshiro needs the sector checksums at all.
