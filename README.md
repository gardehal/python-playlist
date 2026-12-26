# Python Playlist

Program for queueing and playing videos from list or from sources like channels on YouTube, Odysee, Rumble. Data stored locally in JSON files.

- Using [grdUtil](https://github.com/grdall/python-packages)
- Using [Python with pip and VS Code](https://github.com/grdall/shared-documentation/blob/main/python-pip-vscode.md)
     
## Installation

1. Download and install Python and PIP
1. Download [grdUtil](https://github.com/grdall/python-packages), navigate to its base directory and run commands:
    - $ `pip install -r requirements.txt`
    - $ `pip install .`
1. Navigate to the base directory of this project and download PIP packages needed to run:
    - $ `pip install -r requirements.txt`
1. Confirm install by entering the help command:
    - $ `python Main.py -help` (it is advised you get an alias for "absolute-installation-path/Main.py")
    - Verify that the program prints an overview of commands, arguments, flags, and a description of what they do.
    - This will also create the .env file for settings.
1. Optional: Update the file .env with setting and secrets:
    - Change the values to your liking:
      - Boolean values must be exactly `True` or `False` (case-sensitive, quotes optional). Any other value, such as `true`, `1` or `0`, is treated as `False`.
      - Paths should be absolute, otherwise they will only work from that relative folder.
      - LOG_LEVEL sets the logging level: `DEBUG`, `INFO` (default), `WARNING` or `ERROR`. Any other value falls back to `INFO` with a warning.
      - LOG_DIR_PATH is where a monthly `<YYYY-MM>.log` file is written. Leave blank to log to the console only.
      - DEBUG is a separate on/off switch for extra debug details (stack traces, grdUtil debug output). It does not control logging.
      - BROWSER_NAME is just a short hand name for your browser, compatible with the start Windows CLI command, "chrome", "firefox", "msedge", "vivaldi" etc.

## Help

> The CLI is being sunset. The web UI is the main interface, and the CLI will be reduced to a minimal set (fetch, play, list data). Commands for adding, exporting, resetting, deleting and purging are being removed in stages. See the [CLI sunset plan](docs/plans/2026-12-26-0707-cli-sunset.md).

- All commands can be seen by entering the command "-help".
- Web UI: run `python server.py`, then open `http://localhost:8888`. The server listens on all interfaces (`0.0.0.0:8888`), so other devices on your network can reach it at `http://<your-ip>:8888`.
- Sources currently supported for fetch: YouTube and Odysee (channels).
- All data is stored locally in human readable JSON files in the path specified in the .env setting LOCAL_STORAGE_PATH. This defaults to "C:/python/playlists". To edit data, it's easier to change these text files directly, as long as you adhere to the JSON format.
- 2022-04-30: An update in the StreamSource model requires a refactoring of the data.
    - Refactor available under the command `refactor`, eg. $ `python Main.py -refactor`
    - Example of a changed entity: `... "lastFetchedId": "abc123def", ...` -> `... "lastFetchedIds": ["abc123def"], ...`

## CLI Examples

#### Add a playlist, stream to the playlist, and play it

1. Add a playlist, named "YouTube favourites" which will not play streams already watched and not allow duplicates (streams are matched by content ID, or by URL when there is no content ID):
    - $ `python main -ap "YouTube favourites" False False`
1. See an overview of playlists:
    - $ `python main -lp`
    - Will return something like this, where the ID is a randomly generated UUID:
      - `0 - Name: YouTube favourites, ID: 12345678-1234-1234-1234-123456789012, Streams: 0, Sources: 0`
1. Using the index (index + 0 = "i0") from the overview, add [this](https://youtu.be/jNQXAC9IVRw) video from youtube to this playlist:
    - $ `python main -a i0 https://youtu.be/jNQXAC9IVRw`
1. Check result in overview of playlists:
    - $ `python main -lp`
    - Will return something like this:
      - `0 - Name: YouTube favourites, ID: 12345678-1234-1234-1234-123456789012, Streams: 1, Sources: 0`
1. Play all videos in our playlist:
    - $ `python main -p i0`
    - Will return some info for playback:
      - `Playing playlist YouTube feed.`
      - `Starting at stream number: 1, shuffle is off, repeat playlist is off, played videos set to watched is on.`
      - `Now playing "Me at the zoo". This is the last stream, press enter to finish.`
      - `Press enter to play next, "skip" to skip video, or "quit" to quit playback.`
    - Pressing enter would continue the playback and play the next stream, but since this is the last one, pressing enter will finish the playback:
      - `Playlist "YouTube feed" finished.` 
1. Since the option to re-watch streams in playlist is turned off, we can prune our playlist to remove watched streams:
    - $ `python main -prune i0`
    - This will bring up a summary:
      - `Prune summary, the following data will be DELETED:`
      - `QueueStream(s)`
      - `abcdefgh-12ab-12ab-12ab-abcdefghijkl - Me at the zoo`
      - ` `
      - `QueueStream ID(s)`
      - `abcdefgh-12ab-12ab-12ab-abcdefghijkl`
      - ` `
      - `(y/n):`
      - `Removing 1 watched QueueStream(s) and 1 IDs in Playlist "YouTube favourites".`
      - `Do you want to DELETE this data?`
      - `(y/n):`
    - Enter "yes" or just "y":
      - `(y/n):yes`
      - `Prune finished, deleted 1 QueueStream(s), 1 ID(s) from Playlist "YouTube favourites".`

#### Add a source to a playlist and fetch streams

1. To our existing playlist, add [this](https://www.youtube.com/c/smartereveryday) YouTube channel and enable fetch:
    - $ `python main -as i0 https://www.youtube.com/c/smartereveryday True`
1. Instruct the program to fetch all videos from this channel uploaded after 31st of december, 2021:
    - $ `python main -f i0 2021-12-31`
    - This may take some time, depending on the videos available on the channel since given date. Updates will be given when available. This message will be given when finished:
      - `Fetched 3 for playlist "YouTube favourites" successfully.`
1. Check the detailed print of the playlist, here including ALL information available:
    - $ `python main -dp i0 True True True True`
1. Or less verbose details, which has most of the information a user needs:
    - $ `python main -dp i0`
    - The print would look something like this:
      - `name: YouTube favourites, lastWatchedIndex: 1, playWatchedStreams: False, allowDuplicates: False, description: `
      - `   StreamSources`
      - `   0 - name: SmarterEveryDay - YouTube, isWeb: True, streamSourceTypeId: 2, enableFetch: True`
      - `   `
      - `   QueueStreams`
      - `   1 - name: Video name, isWeb: True`

## Known issues

- YouTube downloads use yt-dlp and may require Node.js for YouTube JavaScript challenges. Make sure `node` is available on `PATH`; the app prints the Node.js path it detects. Without it, some downloads may fail.
- On install/first use:
  - Some packages may not load imported classes, e.g. pytube, try: 
    - $ pip uninstall package_name
    - $ pip install package_name
- Fetch loads indefinitely:
  - Check if any other streaming services are currently loading, close them and retry fetch. Unsure why it happens.
- Fetch fails with error message - urllib.error.URLError: <urlopen error [WinError 10054] An existing connection was forcibly closed by the remote host>
  - Retry fetch later. Not sure why it happens.
- Other issues, see: [grdUtil](https://github.com/grdall/python-packages)

## TODO

### Planned

- [Readable stream source IDs](docs/plans/2026-12-22-1152-readable-stream-source-ids.md): `<source>_<channel>_<short-hex>` instead of GUIDs
- [Background playback, stream length and upload time](docs/plans/2026-12-22-1248-playback-length-upload-time.md)
- [Fetch sources upgrade](docs/plans/2026-12-23-0328-fetch-sources-upgrade.md): detect web URLs and local directories, use titles for names
- [CLI sunset](docs/plans/2026-12-26-0707-cli-sunset.md): stage 1 removes add, export, reset and unwatch; stage 2 removes delete, purge and other mutators
- [General bug roundup](docs/plans/2026-12-26-0900-bug-roundup.md): members-only check, restore on deleted items, `BROWSE_NAME` spelling, watched log not writing

### Needs Plans

**Sources and fetch**
- more fetch sources (Twitter/X, Instagram, Rumble, Facebook): see [research](docs/research/2026-12-22-1437-fetch-sources-research.md). Rumble 403 is deferred; no login or cookies, as the app is accountless

**CLI**
- with argumentor, can still use i0 (castFunc)? if not, rewrite docs and remove functions that expect/use this. May overlap with the [CLI sunset](docs/plans/2026-12-26-0707-cli-sunset.md)

**Testing**
- end-to-end web workflow tests against temp JSON storage (route → use case → real repositories → reload). Needs a plan; see [test gaps](docs/plans/2026-12-23-0348-dead-code-test-gaps-bug-fixes.md) notes for what is not covered yet

**Web UI**
- maybe create/edit form stuff can be put in helper methods in the form class itself, removing clutter from server.py
- implement all button functionality
- editing playlist, get option to remove steams and sources, reorder, same with other list elements in streamsource
- more links around, can be useful to open streamsource or queuestream details from play for example, for editing or changing url if some problem?
- uniform layouts (confirms, modals, any popups etc)

**Auditing and metadata**
- implement where most create/deletes are done, fetches, startups
