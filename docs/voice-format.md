# The Voice Format

This page describes the files of a saved voice, and the `.ccvoice` file that takes one to another PC, for programs that read or write them. It is format **1**.

[Back to the README](../readme.md)

## Where Voices Are

Each voice has a folder of its own, named by the voice's id:

- Windows: `%LOCALAPPDATA%\CC-Gen-Ultimate\my-voices\<id>\`
- Linux: `~/.local/share/CC-Gen-Ultimate/my-voices/<id>/`

| File | What it holds |
|---|---|
| `voice.json` | What the voice is called and what is said in its recording (below) |
| `sample.wav` | The recording that voice cloning copies: 16-bit PCM, mono, 48000 Hz, 3 to 15 seconds of one person |
| `reading.wav` | Everything that was read in a guided recording, in the same kind of file. Voices made another way have none |

A folder whose name ends in `.new` is a voice that is still being written. Leave it alone.

## voice.json

UTF-8 JSON, one object:

```json
{
 "format": 1,
 "id": "3f9a1c07be24",
 "name": "My voice",
 "language": "en",
 "text": "Good morning, and welcome to the city library.",
 "seconds": 4.2,
 "source": "microphone",
 "permission": "2026-12-31T09:15:00+00:00",
 "created": "2026-12-31T09:15:00+00:00",
 "words": [{"word": " Good", "start": 0.12, "end": 0.38}],
 "sentences": [{"text": "Good morning, and welcome to the city library.", "start": 0.0, "end": 4.2}]
}
```

| Field | Type | Meaning |
|---|---|---|
| `format` | integer | The number of this format. A file without it is format 1 |
| `id` | text | 12 hexadecimal digits, lower case; the same as the folder's name. Projects and settings name the voice `library:<id>` |
| `name` | text | What the user called it, at most 60 characters. No two voices share a name, whatever its case |
| `language` | text | The language of the recording, such as `en` or `ur` |
| `text` | text | What is said in `sample.wav`, word for word |
| `seconds` | number | The length of `sample.wav` |
| `source` | text | Where it came from: `microphone`, `file`, or `project` |
| `permission` | text | When the user confirmed that this person agreed to their voice being used (ISO 8601, UTC). Never empty |
| `created` | text | When it was saved (ISO 8601, UTC) |
| `words` | list | The words of `sample.wav`, each with `word`, `start`, and `end` in seconds. A word that starts after a space begins with one |
| `sentences` | list | The sentences of `reading.wav`, each with `text`, `start`, and `end` in seconds; empty without that file |

## The .ccvoice File

**Voices > My voices > Export** and `ccgen voices export` write one voice to one file: a ZIP that holds `voice.json`, `sample.wav`, and `reading.wav` when the voice has one, without a folder around them. Whoever has the file can speak with the voice, so give it only to people who may.

A file is added to a library with **Import** or `ccgen voices import`:

- The voice keeps its `id`, so projects that name it find it again. A voice whose id is already there isn't added.
- A name that is taken gets a number: `My voice (2)`.
- `seconds` is measured from the recording. Other entries in the ZIP are ignored.
- A file is refused when an entry is damaged, `sample.wav` or `reading.wav` isn't the kind of sound described above, an entry is larger than 4 MB (`voice.json`), 18 MB (`sample.wav`), or 180 MB (`reading.wav`), or an entry is packed with something other than Stored or Deflate.

## Reading and Changing It

- Ignore fields you don't know. Keep them when you write the file again.
- New fields can be added without a new number. The number rises only when a program made for the old one would read a voice wrongly, so refuse a number higher than the one you know. CC-Gen-Ultimate leaves such a voice out of its list and says so in its log.
- Only use a voice for what the person agreed to. `permission` says that they were asked, not what for.
