# Local disc-image workspace

Place your own *Bloody Roar II* disc images in this folder for local analysis
and code generation. Supported source formats:

- `.cue` + every file referenced by the CUE (recommended; preserves track layout)
- `.bin` (raw PlayStation CD image)
- `.iso` (cooked 2048-byte-sector image)
- `.chd` (MAME-compatible compressed disc image)

Keep the regional dumps identifiable in their filenames, for example:

- `Bloody Roar II (USA).chd`
- `Bloody Roar 2 - Bringer of the New Age (Japan).iso`

## Important

The actual disc images are intentionally ignored by Git. **Do not force-add or
push ISO, CHD, BIN or CUE files to this public repository.** They contain
copyrighted game data and are only needed locally.

For direct analysis in ChatGPT, attach the image in the conversation rather
than committing it to GitHub. If the image is too large to attach, tell me and
I can provide a local diagnostic script to extract the disc identity, boot
executable metadata, hashes and relevant file inventory without uploading the
full image.

See the repository's `baserom.md` for regional serials and supported formats.
