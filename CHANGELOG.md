# Changelog

All notable changes to this repository are recorded here, newest first.
The format follows Keep a Changelog; the port has no release yet.

## Unreleased

### Sixty more bundled themes (2026-12-29)

- Themes: `t h` now lists 71 bundled themes. Twenty are ports of established
  palettes, each naming its upstream and carrying its licence; forty are new.
  Every one sets all 54 syntax roles and has its own sixteen-colour pens.
- `tests/theme16/bundled.py` judges them: contrast in three colour depths, the
  upstream's colours in a port, and at least 7.36 mean CIEDE2000 between any
  two themes. `src/edit_theme_bundled_test.lu` loads and previews each one, and
  the terminal picker rows walk the list to its end.

### A pinned tree's fetch is tried again after a transport failure (2026-12-19)

- CI: a `git fetch` of a pinned tree stalled 300 seconds on "SSL connection
  timeout" and failed a job twice in one day (jobs 155512450112 and
  155610509812): once for C yew's tree in `tools/build-fakeclip`, once for
  the std tree in `tools/fetch-toolchain`. Those fetches, and the same ones
  in `tools/build-fakelsp`, `tools/oracle` and the two perf_cmdcomp jobs, now
  go through `fetch_git` in `tools/lib-fetch.sh`. As the archive downloads
  already were, a fetch that could not reach the server or got a 5xx, 408
  or 429 is tried again after 10 seconds and then 30; a commit the server
  does not hold, or another 4xx, is refused at once. Each caller still
  checks the fetched commit against its pin.

### The macOS port leg's two fuzz steps run in a job of their own (2026-12-18)

- CI: the port job's macOS leg was cut at its 286-minute limit four times
  while building the search fuzzer (runs 49347051941, 49524541441,
  49979375589 and 50173696402). Its two macOS fuzz steps, the shell context
  lexer and help parser and the search fuzzer, each build their own release
  driver, which links the whole editor and takes about 65 minutes a build on
  a hosted macOS runner; together they took 180 to 200 of the leg's 255 to
  272 green minutes. They now run in `macos-port-fuzz`, one family each with
  their commands unchanged, wherever the macOS leg runs. The leg's limit is
  125 minutes (its slowest without them was 92.7) and the families' are 180
  and 95, each at least 30 % over the slowest measured time.

### The crash journal can be synced in the background (2026-12-17)

- A new option, `journal.sync`, says where the crash journal is synced
  when an undo step closes. `inline`, the default, keeps the sync on the
  thread that reads the keyboard, as before: nothing changes unless the
  option is set.
- With `background`, the workspace's helper process syncs the journal, one
  request at a time, when a step closes, at the next moment the editor is
  awake anyway once the oldest unsynced edit is 25 ms old (50 ms at the
  latest), or as soon as 16 edits or 64 KiB of their text wait unsynced,
  half the limit below. The editor reads the helper's answers when it next
  wakes, at most about 50 ms after each request. Every edit is still written to the journal before
  it is shown, so a crash of the editor alone loses nothing. A power loss
  can lose at most the last 32 edits and 128 KiB of their text across all
  files. At that limit the next edit is refused with "crash journal
  waiting for disk: edit not applied" until the helper answers; a single
  larger edit is synced at once on the editor's thread. A failed sync in
  the helper fails the journal as a failed sync in the editor does.
  Without a helper, the editor logs one warning and syncs as with
  `inline`.
- With `background`, typing costs the helper's requests and answers: in
  a release build about 5 to 9% more editor CPU per key, with keys drawn
  as fast as with `inline`; in a development build (`wolf build`) keys
  take about 6% longer at typing pace and 13% longer typing flat out,
  because that build copies the editor's main structure whole on every
  read along the background path (wolffe-lang/wolf-lang#1021).
- The option is yew's own; the C editor has no such option. Its row
  follows the C editor's rows in the option table and in `:set`
  completion.

### Buffers keep the names they were given, and "open as-is" sets earlier recovery data aside (2026-12-17)

- A buffer keeps the name it was opened or saved under. `:w` no longer
  renames it to the file's full path, and Save As names it as the new name
  was typed, as the C editor does. A missing file opened as `new` keeps
  that tab and buffer name. Whether two names are one file is still decided
  by the file itself (its device and inode, or its resolved name while it
  does not exist), so `./new` and the full path find the same buffer.
- Saving writes the file the buffer was loaded from or last saved to, even
  after the working directory changes. The C editor writes the name again,
  which can reach a different file after a directory change; this is a
  deliberate difference.
- The workspace state records each file's full resolved path, not the name
  shown. The C editor records the name, so a buffer saved under a relative
  name would be restored relative to wherever the editor starts next; this
  is a deliberate difference.
- Answering the recovery question at open with Escape ("open as-is") now
  counts as consent. The first edit keeps the earlier recovery data under
  another name, shows that name, logs a warning and goes through, instead of
  asking a second time. The C editor appends the edit to the earlier
  journal, which can mix two sessions' records; this is a deliberate
  difference. Where journal locks are unavailable, yew cannot tell an ended
  session from a live one, so the first edit still asks. Data that appears
  after the file was opened still offers recover, set aside or edit without
  recovery.

### Several carets move together, and Escape keeps one before it leaves (2026-12-10)

- With several carets, every motion now moves every caret: the arrows, the
  word and line motions, Home and End, `g g` and `G`, the page keys and
  Shift with an arrow. Each caret moves from its own position and keeps its
  own remembered column. A caret that cannot move stays where it is: on the
  first line for Up, the last line for Down, the start or end of the text
  for Left and Right. Carets that land on one position become one caret,
  and the view keeps the primary visible. The page keys move the view and
  the primary as before and every other caret by the same number of lines.
  With line wrapping on, a caret other than the primary aims at its current
  column on each row. Before this only the primary moved.
- Ctrl+Alt+Up and Ctrl+Alt+Down (and `:cursor-above`, `:cursor-below`) add
  a caret above the topmost caret or below the bottommost one, at the
  primary's remembered column, and make it the primary. At the first or
  last line they add nothing. They used to add beside the primary.
- With several carets, the first Escape keeps only the primary and changes
  nothing else: the mode stays, the primary stays where it is, and its
  selection, if it has one, is kept. Only an Escape with one caret does
  what Escape did before.
- These are deliberate differences from the C editor, which moves only the
  primary and keeps every caret on Escape outside Highlight. Three of its
  PTY goldens hold several carets through a motion or an Escape; they are
  recorded as approved differences with this editor's own snapshots, and
  the C goldens themselves are unchanged.

### Selections stand apart on 256-colour and truecolor terminals (2026-12-05)

- A selection is now painted in a blue that stands apart from the
  background: #34507a in the dark theme, #84b0f4 in the light one. It used
  to be #2c313a beside the #12141a background, which on many screens looked
  like no selection at all. On 16-colour terminals, the PAX console and with
  NO_COLOR, selections were already shown in reverse video, and still are,
  black on light grey on the console.
- A theme whose selection colour is too close to its background (under
  2.0:1) now has its selections shown in reverse video as well.
- This is a deliberate difference from the C editor, which keeps the old
  colour. Sixteen of the C editor's PTY goldens show a selection; they are
  recorded as approved differences with this editor's own snapshots, and the
  C goldens themselves are unchanged.

### Escape leaves H for the mode you were in; Ctrl+C, X and V use yew's register (2026-12-04)

- Escape in Highlight mode now returns to the mode Highlight was entered
  from (Insert, Word, Block or Line), however it was entered: `h`, Alt+h,
  Shift with an arrow, a command, a drag or a double click. It used to go
  to Line mode every time, so a selection made while typing ended the
  typing. Entering Highlight again while already in it keeps the first
  mode, and the command line opened from Highlight closes back into it.
- Ctrl+C, Ctrl+X and Ctrl+V, and the context menu's Cut, Copy and Paste,
  now use the editor's own register (the new commands `ed.sel.copy`,
  `ed.sel.cut` and `ed.sel.paste`), so copy and paste work with no system
  clipboard tool and over ssh. Copy and cut still also send the text to the
  system clipboard when one answers. A cut or a paste over a selection
  returns to the mode Highlight was entered from. The system clipboard
  stays available by name (`ed.clip.copy`, `ed.clip.cut`, `ed.clip.paste`),
  and the command line keeps its system clipboard keys.
- These are deliberate differences from the C editor, which always leaves
  Highlight for Line mode and binds these keys to the system clipboard. A
  macro that records one of the new commands writes its word (`sel_copy`,
  `sel_cut`, `sel_paste`), which the C editor and older builds refuse to
  load, as with `Hw`.
- One of the C editor's PTY goldens, `s17_h_c_extends_by_character`, ends in
  Highlight entered from Insert, and its quit helper sends one Escape before
  `:`. Its frame is unchanged; it is now the one approved exit divergence
  (`tools/goldens-exit-divergences.txt`): an extra Escape is sent before the
  helper through a pinned edit of the copied test harness, inert for every
  other case, and the case must still match C's golden and exit cleanly.
- `src/edit_hmode_test.lu` and `src/edit_sel_actions_test.lu` hold each
  entry path and each command; `tools/editing-row` now runs six of the
  selection contracts in `tests/selection/run.py` (Escape back to Insert,
  Word and Block, a cut that stays in Insert, and a copy or cut pasted back
  with no system clipboard).

### A recording begun in H keeps H (2026-11-30)

- A macro recorded while H was selecting over a unit (word, block, line, or
  the character unit insert mode lends it) replayed in L: the selection was
  lost and the motions ran as L's. The recorder now writes the new motion
  word `Hw`, `Hb`, `Hl` or `Hc` ("H over this unit") at the start of such a
  recording, so replaying it from the same place ends in H over the same
  unit, at the same end, with the same anchor. Recordings made before this
  are unchanged: they still replay in L.
- This is a deliberate difference from the C editor, which writes `l` and
  does not know the new word. The C editor and older builds of this port
  refuse to load a macro file that contains it, and they refuse the whole
  file: macros promoted into the library are kept together in `user.fl`,
  so one recording begun in H means those editors skip every macro in
  `user.fl`. They report the refusal when loading; they never replay the
  recording wrongly.
- `src/edit_h_recording_test.lu` records each motion in H over W, B, L and
  insert mode, replays it, and compares mode, unit, end, anchor and the file
  saved after deleting the selection; `tools/check-macro-crossing` checks
  that the C editor refuses the new word and the port runs it.

### Insert's Alt+Right, openers in comments and strings, Ghostty over ssh (2026-12-02)

- In Insert, Alt+Right moves one word right when no shadow suggestion
  shows, as the C editor's accept-or-word does. Its handler was not
  ported, so the key refused itself; at a console that sends CSI 1;3C for
  Alt+Right it did nothing while Alt+Left worked. The dispatch keeps the
  accepting half for when shadows are ported, as Alt+Down's does.
- An opener typed in a comment or in an unfinished string is inserted
  alone, as the C editor does (yew#186). The pairs guard now asks the
  buffer's syntax state, settled for the caret's line, whether the caret
  is in a string or comment span; with no syntax state it pairs as
  before. The block units' own syntax questions are unchanged.
- `TERM=xterm-ghostty` takes 24-bit colour. Ghostty sets that TERM, and
  over ssh it is all that arrives (COLORTERM and TERM_PROGRAM stay on the
  client), so the editor drew at the sixteen-colour tier there. This is a
  stated difference from the C editor, whose TERM list names `ghostty`
  alone.
- Rows: `tools/editing-row` cases `alt-word-right-csi`, `alt-word-left-csi`,
  `alt-word-right-meta-f`, `pair-in-comment-py`, `-lu`, `-sh`,
  `pair-in-string-py`, `-lu` and `pair-in-code-py`;
  `src/edit_editing_ergonomics_test.lu` cases 16 to 18;
  `src/term_tty_test.lu`'s `t_port_tty_truecolor_ghostty`; and the theme
  matrix's `ghostty-truecolor` case.

### `:!yew` completes files and opens `~/` paths (2026-12-02)

- A command learned from its --help that lists subcommands now offers
  paths at its subcommand slot too, after the subcommands. A tool that
  takes a file or a command at one place (clap's "[FILE] [COMMAND]") then
  completes both. The paths rank after the subcommands. This is a
  deliberate difference from the C editor, which offers the subcommands
  alone: its golden `s57_25_help_subcommands` is stated as a divergence
  with the port's snapshot. The port of its `test_comphelp.c` now
  expects the paths after the two subcommands in its §4 menu, and
  `sub+path` as the 57.32 §3 plan.
- yew ships a completion spec for itself, `runtime/completions/yew.fl`:
  its flags, its subcommands and a file operand. `:!yew sr<Tab>`
  completes `src/` and `:!yew sy<Tab>` completes `syn`, and no
  `yew --help` runs.
- `:!yew ~/notes.md`, `:!yew $HOME/notes.md` and `:!yew ${HOME}/notes.md`
  open the file in this editor. They were refused with "the shell would
  expand". `~user`, other variables and a quoted "$HOME" are still
  refused by name.
- Rows: the comphelp test's two port cases, the nested-open test's
  case 10 and its pty row's `home` case, and editing-row's four `comp-*`
  cases.

### The pin to wolf 0.2.42 / lupin 0.1.63 (2026-11-30)

- The pin moves to wolf 0.2.42 / lupin 0.1.63 and the bundled wolf-std
  `d58f9e1c`, every archive by its published digest. It spans 0.2.37 to
  0.2.42: the native ABI is `wolf-abi-3`, and a very large program builds in
  about the memory 0.2.37 needed (wolf-lang#1216). The build-memory row
  reports the new pin's cost on its first run.
- One test moves with it. Since 0.2.37 an `==` written as `assert`'s
  condition keeps both operands to print on failure, and an `f32` does not
  print, so `wolf test` refused `f32_test` as unsupported. Its three `f32`
  comparisons now go through `f32_eq`, the same `==`, and the file runs
  natively under `wolf test` as before.
- The checked-cases job runs in sixteen shards instead of four. Under
  0.2.42 the checked machine takes 1.57 to 2.05 times as long per case in two
  hosted runs measured against a 0.2.36 run, and two of the four shards hit the
  90-minute cap. In the first sixteen-shard run the slowest shard took 28
  minutes.

### A restored tab is named as an opened one; the restore prompt keeps its answers (2026-11-30)

- A tab restored from workspace state was named by its full path, so the
  restore prompt, the write messages and the tab picker showed the full
  path where the C editor shows the name relative to the workspace root.
  A restored tab is now named as the same file opened directly is. The
  state file still holds each tab's full path.
- When the restore prompt's row is too narrow, the file's name now gives
  way from the left behind a leading ellipsis and "[r]ecover [d]iscard
  [esc] open as-is" stays whole, down to 69 columns in L mode; below that
  the row is clipped at its end as any message is. This is a deliberate
  difference from the C editor, which clips the end first.
- `src/edit_restore_name_test.lu` applies one editor's state to another,
  stages a real crash journal through the text layer, and reads the footer
  row at 80, 69 and 68 columns, with and without the drawer.

### The toolchain fetch tries a server's passing error again (2026-12-01)

- `tools/fetch-toolchain` downloads each archive through `fetch_download`
  (`tools/lib-fetch.sh`), at most three times, waiting 10 s and then 30 s.
  GitHub's release download answered HTTP 618, a status curl's own retry
  does not count, and one such answer failed a CI job at the fetch. A 4xx
  answer (but 408 and 429) is still a refusal and is not tried again; any
  other failure is. A refusal or the last failure ends with a FETCH-FAILURE
  line naming the URL and why, and leaves no file. The digest check after
  the download is unchanged, so a retried archive is staged only if it is
  the pinned one. `tools/check-fetch-retry` runs the download against a
  loopback server (618 then the archive, 503 then the archive, 618 every
  time, 404), and the legs job runs it.

### The macOS perf_cmdcomp harness build gets 150 minutes (2026-11-30)

- The oracle's macOS leg gives `build perf_cmdcomp harnesses (hard gate)`
  150 minutes instead of 90. On the hosted runner the build took 62.5 and
  68.6 minutes under wolf 0.2.36 and was cut at 90 under 0.2.42; on a Mac
  it took 44.3 and 42.1 minutes, so the newer compiler is not the slower
  one. The gate and what it builds are unchanged. `ci/macos-split-test.py`
  holds the cap 30 % over the cut 90, and its control puts it back at 90.

### Preserve snapshot ownership when saving to a new name (2026-11-29)

- Save As keeps the destination's temporary disk baseline with its own text
  buffer, then installs a baseline owned by the live document. Successful
  replacement releases the old baseline; a refused write retains the
  original metadata and buffer state. The snapshot ownership checks remain.
- Add real-PTY cases for clean and modified documents, macro export, another
  unsaved buffer, overwriting an existing file, unwritable destinations and
  external changes to the new path. A correct copy alone is not success:
  the editor must remain usable, preserve the other buffer and finish cleanly.
- Retain C's macro distinction: a bare write stores the register even after
  an explicit export; naming the destination again updates the exported file.

### Accept the ten word-unit motions from the command prompt (2026-11-29)

- In W and H borrowing W, the ten shared unit-motion commands accepted from
  `:` use their document origin instead of E's unit. H keeps its anchor and
  selection semantics while the prompt owner restores the mode. Key paths,
  recording words, other origins and unrelated E/F dispatch are unchanged.
- This is a deliberate difference from the pinned C editor, which leaves
  these prompts open with a state error. Separate exact-command PTY rows
  retain that reference observation and require the port's caret, returned
  mode, selection and byte-exact saved witness to match key delivery.

### Keep dotted cursor commands compatible with C (2026-11-28)

- The existing dotted add-above/below commands retain the previous primary
  like C yew. The new Ctrl+Alt keys and `:cursor-above`/`:cursor-below` aliases
  share separate recordable operations that promote the destination and
  advance the same frontier, including during macro replay. The aliases
  are the matching fallback when a terminal does not deliver the chords.
- The common LSP fixture sequences and strict C/port snapshot comparison are
  unchanged. Independent checks now pin edited/restored text, two carets and
  exact saved bytes instead of relying only on each server matching its disk.

### Explicit sixteen-colour syntax and automatic selection (2026-11-27)

- The requested `theme` now defaults to `auto`, resolving to the new
  `quiver-16` only for the active sixteen-colour rendition and `quiver-dark`
  otherwise. The option retains the request; a late capability result can
  change the active identity without repeatedly reloading the theme.
- `quiver-16` gives all 54 syntax styles explicit ANSI indices against a
  black document, preserving emphasis and monochrome behavior. Other UI
  roles, the global quantizer, the original themes and the syntax definitions
  are unchanged. Existing explicit names, XDG overrides, `--theme` and
  `YEW_THEME` precedence remain, as do NO_COLOR and dumb-terminal suppression.
- Exact runtime checks keep the theme-default change separate from the
  binding ledger, conserve every original payload and verify the new
  embedded asset. The actual Wolf sample covers 27 classes; the style legend
  covers all 54. PAX console acceptance follows with the next editor pin
  update; a rendering of captured terminal bytes is not a framebuffer take.

### Add collapsed carets with Ctrl+Alt arrows and Alt-click (2026-11-26)

- In L/W/B/Insert, Ctrl+Alt+Up/Down adds one caret above or below the
  primary at its desired display column. The target becomes primary, so
  repeated presses keep growing a column; reversing onto an existing caret
  promotes it without duplication. Short lines clamp and edges do nothing.
- Alt-only left clicks in document text append or promote a caret without
  moving the previous one. Retain Alt-double-click whitespace-word selection:
  a qualifying second press supersedes its first speculative caret addition,
  restores the prior primary and preserves earlier secondary carets without
  rewinding stamps. Its speculative recording entry is removed as well.
  Mixed modifiers, context menus and chrome keep their existing routing.
  New additions beyond 10,000 refuse atomically; promotion at the cap still works.
- Add `:cursor-above`, `:cursor-below`, `:cursor-drop` and `:cursor-only`
  alongside the dotted command names, with no additional key bindings.
  Drop preserves the primary and removes the latest secondary. Resolved
  click additions are recordable and replay by document offset.
- The keys help and README describe this collapsed-only scope. H mixed
  selections, strict-overlap geometry, internal paste and their undo/session
  integration remain held. Ctrl-click definition is not part of this change.
  Byte-injection rows cover the application; physical terminal forwarding
  remains separate.

### A stalled runner no longer fails the gitignore fuzz (2026-11-26)

- The port's `fuzz_gitignore` driver bounds each check at 250 ms (the
  32-rule set at 1,000 ms), as C's driver does. A hosted macOS runner can
  stall longer than that while the matcher does microseconds of work, which
  turned two trunk pushes red (yew#171). A check or a rule set over its
  bound is now read again, up to three readings, and fails only if every
  reading is over, naming each one. The answers are folded from the first
  reading, so the report line and its hash stay C's. The growth row
  (`--scale`) takes each size's least of three interleaved rounds. C's driver
  is the pinned oracle and keeps its single reading. CI now runs
  `tools/check-fuzz-gitignore-timing` after each gitignore campaign, on the
  driver that campaign built. It runs the growth row and holds the verdict
  against a stall injected through a test hook: one stalled reading passes,
  a check stalled on every reading fails.
- C's driver is the pinned oracle and keeps its single reading. So
  `tools/run-fuzz-gitignore` runs C's campaign once more when, and only
  when, C failed on its own timing bound: exit 1, with exactly one FAIL line
  whose reason is one of C's two timing messages. Any other C failure, a
  second failure or a report mismatch still fails at once. The same script's
  oracle rows run the runner against stand-in drivers to hold this.

### A pull request leaves the macOS fuzz job to trunk pushes (2026-11-26)

- The `legs` job no longer plans `macos-fuzz` (the four macOS fuzz
  families against C, about an hour of a macOS slot each) for a pull
  request. A push to trunk, the nightly and a dispatch still run it: the
  one red only a macOS fuzz family caught, yew#100, came on a trunk push,
  and a pull request's Linux `fuzz` job runs the same campaigns. Because a
  pull request's run no longer has the job, a trunk push finds it green
  only in a dispatch run at its commit and otherwise runs it.
  `ci/legs-test.py` L1, L2 and L8 check the plan by event.

### A trunk push skips macOS jobs already green at its commit (2026-11-25)

- Merges are fast-forwards, so a push to trunk runs the commit its pull
  request's run has just passed. On a push the `legs` job now reads this
  workflow's runs at the pushed commit and skips a macOS job (the oracle's
  macOS leg, `macos-fuzz`, `macos-perf`) when a completed, successful pull
  request or dispatch run there tested the same tree and ran every job of
  that kind green on macOS. Each run names the tree it tests in a step of
  its `legs` job, because a pull request's run tests its merge with the
  base. A lookup that fails, a missing or extra job, or any other doubt runs
  the job. Where `macos-perf` runs, the oracle's macOS leg runs too, since
  it reads that leg's artifact. The `legs` job's log and step summary name
  each skipped job and the run it relied on. The job's token gains
  `actions: read`. `ci/legs-test.py` L8 checks the lookup against a stand-in
  API, and L4 checks the wiring.

### The version is 0.1.0, from one source (2026-11-22)

- `yew --version` prints `yew 0.1.0`, no longer C yew's `yew 1.0.0-dev`.
  `wolf.pkg` names the number, `src/util/base.lu` holds it once for the
  program, and `tools/check-version` (a CI step) fails if they differ, if the
  built editor prints another number, or if a second copy of the number
  appears in the sources, the rows or the workflows. The goldens' `version`
  suite names this one difference from C, pins C's output by digest
  (`tests/divergences/version.c-sha256`), and still holds the modules line
  byte for byte. The macro loader warned about a recorded-with major other
  than 1, so a macro this build recorded would have warned on every load;
  it now accepts C yew's major (1) and this build's own, and still warns on
  any other. A macro file crosses between the port and C yew both ways: C yew
  loads a macro the port records and warns that it was recorded with a
  different major version; the port loads macros recorded by C yew or by
  itself silently. A row (`tools/check-macro-crossing`) holds both. The size
  `s35_macro_record_stop_message` shows after recording (96 bytes, C yew's
  100) is a named difference, because the recorded text names the port's own
  version.

### Highlighting, stage one: syntax colours in the editor (2026-11-20)

- The seven first-stage definitions (wolf, Markdown, C, Python, shell, TOML
  and JSON) ship in `runtime/syntax/`, the reference's bytes
  (`tools/check-runtime` compares them), and in the embedded runtime the
  editor falls back to.
- The editor attaches a syntax state to each buffer by its detected language
  (open, reload, tab hydration, save-as; scratch buffers have none), tells it
  which lines every edit, undo and redo changed (a multi-cursor batch is one
  notice), settles it on the event loop's budget (1 ms on input, 4 ms idle,
  waking every 16 ms while work remains) and draws each span through the
  theme's slots, at every colour tier, as C does. The statusline shows
  `syn…` after 250 ms of settling and `syn!` when highlighting degrades;
  `ed.syn.status` and `ed.syn.set` work. A guest language that does not ship
  (say a JavaScript fence) keeps its fallback style and is not waited for.
- `src/edit_syntax_test.lu` holds the editor's rows, among them the per-key
  row: after settling, a typed key in a 10,000-line file costs at most two
  line evaluations, and an unchanged redraw none.
- CI gates by name the PTY goldens drawn in syntax colours: campaign 08's
  C, shell and Markdown kitchens in both themes at every tier, the
  5,000-line deferred wave and its badge, a Markdown fence's guest, wide
  text and colour turned off, and campaigns 05, 09 and 11's cases that draw
  a coloured document; eight that need unported features are recorded.
  `tools/run-perf-syntax` measures keypress to paint with highlighting on a
  10,000-line C file against C (an advisory on the hosted runner).
- With highlighting the port compiles the file's definition at every start,
  and the four startup rows of `tools/run-perf-editor` (first paint default,
  `--clean` and `TERM=dumb`, and cold open) exceed the 2x gate: they are MISS
  rows on Linux x86-64 under yew#158 until they pass, and every keystroke row
  stays gated. A listed row that passes now prints `PASS stale-miss`, and the
  ledger refuses a keystroke row under a startup-only issue.

### The prompt-keys test makes its clipboard fixtures' directory (2026-11-21)

- `src/edit_prompt_keys_test.lu` wrote its fake clipboard's fixture files
  under `target/tests` without creating it, so it passed only when an
  earlier test in the same run had made the directory; a test file added on
  2026-11-18 moved it into a macOS unit shard where none does, and the
  scheduled run's shard 4 trapped on "clipboard fixture". Both fixture
  helpers now create the directory, and a new case runs them from a scratch
  directory with no `target/tests`, as the file run alone from a clean
  checkout finds it (yew#156).

### CI runs the editing row on Linux and macOS (2026-11-21)

- `tools/editing-row` types real key and mouse bytes into the editor through
  a pty, each key-sensitive case in the legacy encoding and the kitty
  keyboard protocol's. It ran only in local records, on Linux. The oracle
  job's port legs now run its selftest and every case against the release
  editor, on Linux and macOS, so a red case fails the pull request's run by
  name.

### A prompt beside the file-tree drawer is written across the whole width (2026-11-21)

- While F mode's drawer is open the footer starts at the drawer's edge, so a
  prompt raised then (the restore prompt a directory launch can raise for a
  journaled file, the quit and overwrite prompts) was cut. While a prompt is
  open the footer now spans the whole width and the drawer ends above it;
  once the prompt is answered the footer starts at the drawer's edge again.
  Without the drawer, and with a drawer that fills the screen, nothing
  changes.
- `src/edit_recover_prompt_width_test.lu` raises the restore prompt under
  the drawer, raises a prompt while the drawer is already open, repaints the
  drawer alone, and answers the prompt, reading the footer row from the grid.

### The first Esc under the file-tree drawer keeps the restore prompt (2026-11-21)

- Opening a directory whose active file has a crash journal raises the
  restore prompt while F mode's drawer is open, and the drawer narrows the
  footer the prompt is written in. The first Esc now goes to F mode, which
  closes the drawer, and leaves the prompt open; the next Esc answers it as
  before ("open as-is"), and `r` and `d` work as before. Without the drawer
  nothing changes.
- `src/edit_recover_prompt_drawer_test.lu` stages a real crash journal
  through the text layer, opens the editor as a directory launch does, and
  feeds Esc as raw terminal bytes in the legacy and kitty encodings.

### The workspace state keeps three previous generations (2026-11-21)

- A writing session copies the state file it finds when it opens to
  `state.fl.prev`, after moving the older copies down to `state.fl.prev.2`
  and `state.fl.prev.3`. A save that lost tabs (#129) can then be undone by
  hand from a copy, for three sessions after it. Each copy is written with the
  same atomic save as the state; the state file itself is never moved. A
  reader session, a clean session and a workspace with no state yet keep
  nothing.
- `src/edit_ws_state_prev_test.lu` holds the copy taken at open and kept
  across later saves, the three generations, and the reader and first-session
  cases.

### Insert's undo group stays on its buffer across a click (2026-11-21)

- A plain click on another tab or pane moves focus without leaving Insert.
  The typing run's undo group stayed open on the first buffer, the next keys
  landed outside any group, and Esc ended a group the clicked buffer never
  opened: `internal error at text.undo: undo: unbalanced end`, exit 4 (#128).
  The run now records the buffer it began on, is closed there before a
  command edits another buffer, and is ended on that buffer at every barrier,
  so each buffer's typing is one undo step on that buffer.
- `src/edit_insert_txn_focus_test.lu` feeds raw terminal bytes, legacy and
  kitty, through the editor's own decoder for a click on a tab label and on
  another pane, with keyed tab moves as controls. `tools/editing-row` types
  the same moves into a pty, and a case there can now stage extra files and
  run command lines.

### #137 — a diagnostics publication repaints its rows (2026-11-17)

- Every publication set a full repaint. It now damages the rows the old
  and the new diagnostics touch (gutter sign and underline) and the
  footer. A wrapped view, a split, a panel, or another buffer in the
  window keeps the full repaint.
- Rows: `src/edit_lsp_diag_damage_test.lu`.

### #137 — a whole-text server's didChange waits for a pause (2026-11-17)

- `wolf lsp` takes the whole text on every change, so each key sent 42 KB
  of a 40 KB file and started one analysis, about five a second while
  typing. A server that syncs the whole text is now sent the document at
  once for the first edit after a pause (500 ms), then when the typing
  has been quiet for 500 ms, and at the latest a second after the first
  held edit. Requests, saves and closes still send first; a server that
  takes incremental changes keeps its per-turn flush. The loop's wait ends
  by the held edit's deadline.
- Rows: `src/lsp_sync_debounce_test.lu` (the clocks, simulated) and
  `tools/lsp-typing-row` (didChange per second and bytes per key).

### #137 — whole-text didChange keeps nothing (2026-11-17)

- yew#137: with a language server on, yew's resident memory grew about
  730 KB a key on a 40 KB file. The whole text of a full-sync server is
  built, escaped into JSON, framed and copied out for the write on every
  edit, and each of those buffers was kept to the session's end. The
  didChange now builds its text and frame in a region freed when the call
  ends, and the framed write stages its chunk in one buffer the job table
  owns. A per-turn region around the loop is still refused at wolf 0.2.36
  (E1010: `loop_turn` stores non-scalar values into the editor); what a
  diagnostics publication's parse and store keep is the remaining growth.
- Rows: `src/lsp_sync_alloc_test.lu` (the ledger of twenty whole-text
  flushes, native lane) and `tools/lsp-typing-row` (yew in a pty typing
  with `wolf lsp` behind a logging proxy: resident memory per key,
  didChange per second and bytes per key).

### Selection visibility and Shift mouse reports (2026-11-15)

- Preserve visible selection on 16-color and monochrome terminals, including
  themes whose text and selection colors coincide. Paint selection after
  search and diagnostic backgrounds, without splitting wide glyphs.
- Mark an armed empty selection's insertion boundary without changing its
  byte range or copy/cut semantics.
- Request Shift mouse reports with XTSHIFTESCAPE when enabling the mouse,
  and reset that request in normal, suspended and fatal terminal restoration.
  Terminal settings may still reserve Shift for local selection.
- Add literal held selection contracts and a free, live mouse census with
  raw event output, optional Shift-capture negotiation and tty restoration
  tests. Other selection redesign behaviors remain held, not implemented.

### Highlighting, stage one: the syntax engine, its compiler and `yew syn` (2026-11-20)

- `src/syn/` ports sagitta's `src/syn/` engine and definition compiler. A
  syntax definition is literal Fletch data, parsed without running Fletch and
  compiled to ordered context and rule tables with first-byte masks, capture
  overlays, aux matchers (heredoc delimiters, fence runs, indentation) and
  embedding bridges. For the seven first-stage definitions the compiled tables
  are byte for byte C's (`yew syn dump FILE --tables`, compared in CI).
- The line interpreter keeps one interned 84-byte state per line start (ids in
  four bytes each), caps a line at 64 KiB, 4,096 spans and a bounded number of
  rule attempts, and degrades to plain text by name when a cap is reached. An
  edit re-highlights from the edited line only until the retained states agree
  again; settling runs on a time budget, and a span cache serves an unchanged
  screen without re-highlighting.
- The registry detects a file's language as C does (exact name, glob, the
  longest extension without case, the shebang's interpreter through `env`,
  then a first-line pattern; priority, then name, breaks ties) and discovers
  user definitions under the configuration directory's `syntax/`, which
  `--clean` bypasses. The matcher tries C's exact fast paths (identifiers,
  word and finite literal sets, JSON keys) before the regex machine, each
  held equal to it by a test.
- `src/syncli/` ports `src/syncli.c`: `yew syn list`, `compile`, `check` (with
  its report of embed selectors that name no definition and of embedding
  chains past the 16-frame cap) and `dump FILE --tables|--spans INPUT`. Every
  such command line prints and exits as C yew's does. The on-disk cache
  (`yew syn cache`) and the `--coverage` and `--embed` reports refuse by name
  until the full language pack.
- sagitta's syn unit tests are ported one for one where they need only the
  first-stage definitions; the cache, the structural provider, the
  48-definition pack and the stage-two modes' tests are named for later.
- `tools/check-syntax-cohort` runs the first cohort: 132 of the pin's 432
  syntax goldens (the seven modes' base fixtures, the eight shell embeddings
  and the nine Markdown fences whose guests are in the cohort), each dumped
  twice and compared byte for byte; the other 300 are named in
  `tools/syntax-cohorts.tsv`. The oracle job runs it and the tables check.
- `tools/gen-syn-registry` generates the 48-language registry and detection
  indexes from the pinned `langs_gen.c`.

### goldens: a script case the runner never started is run once more (2026-11-19)

- The oracle's script suite went red on macOS with `FAIL 07_functions (exit
  126)` (run 44441894655, green on its rerun). The script runner and its child
  both call `setpgid` for the child; on macOS the two calls race and one is
  refused with `EPERM`, about once in 700 children on a hosted runner. The
  child's refusal is a wordless `exit 126`, the runner's is `runner setup
  failed`. The editor is never executed in either.
- `tools/goldens` runs such a case once more, by name: at most three in a suite
  run, once each, every one named in a `RERUN` line (a warning on a hosted
  run). A 126 with any output, and a case red twice, stay red.
- `tools/goldens` prints the first five red script cases with the block the
  runner wrote under each (the child's stdout and stderr, the sandbox kept).
  Before, only the `FAIL` line outlived a hosted job.
- `tools/goldens-selftest` holds all three with plants
  (`notes/yw26-the-script-suite-keeps-its-evidence.md`).

### macOS oracle leg: a longer harness build cap and a slower pty quiet window (2026-11-18)

- The macOS oracle leg's `build perf_cmdcomp harnesses` step has a 90-minute cap,
  up from 60: twelve runs took 39 to 58 minutes and a trunk run was cut at 60
  (#144).
- The #52 pty cases step sets `YEW_PTY_QUIET_SCALE=4`, as the goldens selftest
  does, so `startup_multiple_files` waits longer for its picker on a slow runner
  (#145). `ci/macos-split-test.py` holds both settings.

### CI runs on ubuntu-24.04, not ubuntu-latest (2026-11-18)

- Every workflow job and the leg planner name `ubuntu-24.04`. `ubuntu-latest`
  moved to 26.04 (glibc 2.43), where the oracle job's host-built trials runner
  failed inside its `ubuntu:24.04` container with `GLIBC_2.42` not found
  (#142). `ci/legs-test.py` L7 now fails on any floating `ubuntu-latest`.

### #131 — `:!yew PATH` opens in the running editor (2026-11-15)

- `:!yew PATH` with a relative PATH is read where the shell would read it:
  in the directory the persistent session last reported (after `:!cd
  sub`, `:!yew x.lu` is `sub/x.lu`), and from the workspace root while the
  session has reported none, as before.
- A `:!yew` line that would start an editor is never handed to the shell,
  which has no terminal to give one. Several plain files open here, the
  last one active, as `yew A B` starts; a directory, a word the shell would
  expand (`$F`, `*.lu`, `~/x`) and an editor option are refused on the
  message line by name, and nothing runs. A `yew` that starts no editor
  (`--version`, `--help`, `--batch`, `fl`, a usage error), a compound line
  and any other first word still run in the session.
- The workspace's owner holds an advisory lock (`lock.owner`, beside the
  pid lease) for its whole session. A second editor in the workspace is a
  reader while the lock is held, whatever its pid says, and a lease left
  behind by a session that ended without removing it (a power-off, `kill
  -9`) no longer makes every later editor a reader when a later boot gave
  its pid to another program. A lease written before the lock existed is
  still honoured by its pid.
- The untitled tab a resume keeps is written with no path and skipped at
  restore, as before, and no longer logged as a dropped tab record; a
  record that names no file still is.
- `active_tab` always names a tab record the state wrote, also past the
  record cap.
- `tools/nested-open-row` (a pty row over a 26-file workspace),
  `tools/nested-open-pax` (the same on a PAX image under QEMU, the image
  made by yew#127's `tools/execfail-pax-image`) and
  `src/edit_nested_open_test.lu` hold it. The self-open reads yew's words
  itself, as `args_parse` does, so `edit` still builds without the
  command-line module (`tools/build-demo`).

### Editing comfort (2026-11-15)

- Backticks auto-pair in every filetype. An unbalanced quote before the
  caret closes literally, even with text between; openers do not create
  a second closer before text or an unmatched closer on the same line.
  A dot before text still permits a pair. Closers are balanced across the
  whole line, preserving nested pairs such as `((|))` and `[(|)]` and
  balanced quoted groups to the right. Remembered closers still skip.
- Shift+Tab dedents the current or selected lines by one indent unit,
  retaining the caret or selection.
- Insert mode gains Ctrl+Z undo, Ctrl+Shift+Z redo with the kitty
  keyboard protocol, and Alt+/ legacy redo. Existing undo and yank
  bindings remain.
- Alt+Up/Down moves lines as one undo step in Insert mode only, preserving
  final newlines and CRLF. L/W/B retain hunk jumps; H retains its motions.
  Alt+Down dispatches to shadow-line acceptance when a shadow is visible,
  otherwise moving the line. Shadows are not implemented at this pin:
  both routes are probe-tested, but visible acceptance is unmeasured
  until the shadow/AI port; its existing named handler remains deferred.
- Multi-line dedent invalidates pre-edit selection-render coordinates,
  avoiding an out-of-buffer lookup after a partial redraw. PTY crashes
  and startup failures are named and no longer hide subsequent rows.
- A click past an unterminated final line lands after its last grapheme,
  as it already did on terminated lines, rather than before it.
- These intentional differences from C yew have unit and PTY regression
  rows. Every default-runtime binding difference is declared by key,
  old/new row and reason, and checked exactly against the pinned oracle.


### #130 — a language server that cannot start is reported once (2026-11-15)

- yew#127: with a file open whose language server is not installed (a
  `.sh` file and no `bash-language-server`), the failure was reported
  again on every turn of the main loop. Each turn set the message again,
  redrew the footer, replaced any message raised after it, rang the bell
  under `errorbells`, and kept the strings it built, so memory grew with
  every key, click or report the editor read; `:lsp.restart` never
  started the server again. The failure is now reported once, its job is
  released, and the server stays off until `:lsp.restart`, which tries
  again. C yew does the same at the pin; this is a divergence (docs/MAP.md
  §9).
- `:lsp.info` ends with `; off until :lsp.restart: <why>` for a server
  that gave up: the exec failure's reason, or "crashed 5 times in 5
  minutes". The five-crash give-up was already reported once.
- Rows: `src/edit_lsp_execfail_test.lu` (the client pumped in-process),
  `tools/execfail-row` (yew in a pty, a `.sh` session against a `.txt`
  control: bytes, bells, CPU and resident memory over idle, mouse
  motion, keys and a message) and `tools/execfail-pax` with
  `tools/execfail-pax-image` (the same question on a PAX live image under
  QEMU, COM1 a slow UART, reading `/proc/pax-boot`'s dropped count).

### #123 — the LSP rows wait for what they capture (2026-11-08)

- A picker the LSP rows open from the command line (the diagnostic list,
  references, symbols) is kept as any repaint draws it: HOME, then the
  footer's command line. Its first frame still has the message row in the
  footer, and C yew's repository discovery repaints it on its own clock,
  which made `lspw_open_diag`'s list unstable on hosted macOS runners.
- `lspw_open_diag_lategit` holds that discovery with a git of the rows'
  own (`tools/lsp-rows/lategit/git`) until the list is open in one run
  and answers it before the badge in the other.
- The hang, slow, deaf, crash and edit-and-undo rows and C's half of the
  keys help row wait on what they check instead of fixed delays.

### #120 — FUSS: the git layer and F mode (2026-10-29 to 11-09)

- Built on #101's pin (wolf 0.2.36 / lupin 0.1.58, trunk `1218169e`),
  then rebased onto trunk `3a9983e` (#120) with the LSP client, the
  sweep and the keys help in. The diff viewer opens #112's floating
  panel, so #120's own copy of it and of `test_panel` are gone; F mode's
  prompt answers as input kind 3 (LSP rename has 2); the document menu
  shows the LSP section, then the git section, as C does; the keys help
  lists F mode as entered, and a git command still refused names Sprint
  53 and the git editor port.
- The Fletch perf gate's regression baseline is re-measured at trunk on
  the record host that replaced the old one: five quiet sessions on one
  P-core block, each row the maximum over its sessions within 5 % of the
  row's median (10 % for the two shortest), so a host blip drops a row of
  one session, not the set. The record's perf steps wait for a quiet host
  before they measure.
- On APFS, which refuses a name that is not UTF-8: the filename matrix
  keeps C's fifth name in the index only, indexing it again after each
  stage as C does, and `mkxy.sh` leaves out its two non-UTF-8 records,
  whose checks SKIP by name with the shell's reason. On Linux both run in
  full.
- sagitta 51, the git layer (`edit.git`, the pure `git` module): the
  availability probe, the verb table as the only argv path, the pinned
  environment, repository detection, the `status --porcelain=v2
  --branch -z` grammar byte for byte (held to sagitta's own parser over
  40 real-repository streams and every one of 2,461 truncations), the
  status cache on the wall clock, the taxonomy and `ed.git.info`;
  `test_gitcache`'s 30 sagitta 51 cases, `git_layer.c`'s six checks and two
  port rows over `tests/fixtures/git/` (sagitta's `mkrepo.sh` verbatim,
  and `mkxy.sh`: every unmerged XY, copies, intent-to-add, a submodule,
  non-UTF-8 names).
- sagitta 52, F mode: entry and exit, the fuss tree and its items, the glyph
  table, depth navigation, type-to-jump (C's W4 clear), the verb keymap,
  refresh keeping the collapsed state and the selection, untracked
  directories on demand, the drawer, the typed confirmations, the
  commit editor, the pickers, the actions palette and the diff viewer
  over the floating panel; the three FUSS context-menu builders
  (done); `test_fussdrawer` 27, `test_fussjump` 13,
  `test_ctxrows`' FUSS cases, `test_fusstheme`, `fuss_commands.c`'s 24
  over real git.
- Goldens: ten FUSS cases gated by name; the 26 that wait on the highlighting port's
  highlighting recorded, 24 of them matched cell for cell against C with
  highlighting off. G59–G62 met by name.
- The five harnesses that stage their own source tree copy the `git`
  module, held by `tools/check-staged-modules` (CI and the gauntlet).
  `ed.git` and `ed.fuss` are one-element lists, so `Ed` keeps trunk's
  leaf count: the native tier loads all of `Ed` for a field read through
  `mut ed` (G62), and inline the two had made a native edit build 1.5×
  slower (the Linux build host: 238 s, boxed 171 s, trunk 161 s).
- `tools/check-perf-cmdcomp-build`'s fixture tree makes `src/git`, and
  `tools/check-staged-modules` holds every harness fixture to the modules
  its harness stages; `red.sh` runs the checkout that holds it.
- The git layer's first poll takes the start-up turn C's buffer index
  gives it, so the probe and detection settle before the first key
  (`startup_multiple_files` was unstable on a slow macOS runner).
- CI: the linux oracle leg's perf_cmdcomp harness build and its 2x gate
  run as `oracle-cmdcomp`, so the leg's three release builds of the editor
  fit its cap again; every row is kept on both legs.

### #114 — the keys help, and wolf lsp by default (2026-11-07)

- `ed.keys` (`A-?`, or `A-S-/` from a kitty-protocol terminal), yew's own:
  every mode's bindings in the list picker, each row the mode, the keys,
  the command, its help and, on a binding the port still refuses,
  `(unsupported: sagitta Sprint N, ywNN)`, read from the same functions
  the refusals are written from. Type to filter; Enter shows the row whole
  on the message line. The key lives in the user layer (C builds it
  empty), so `runtime/init.fl` stays sagitta's and an `init.fl` binding of
  it wins; the command is yew's first registry row, after C's.
- The refusal of F mode and of a plugin command name their owners
  through `mode_unported_owner` and `cmd_plugin_owner`, which the keys help
  reads too; their messages are unchanged.
- `wolf lsp` for `.lu` files was already the default (sagitta's server
  table, `src/lsp/client.lu`); new rows drive it with no configuration
  through `K` and `g d`, over a package and over a lone file with no
  `wolf.pkg` or `.git`, whose root is the workspace root (the fake
  server's `root` mode reads it).
- `tools/check-cmd-dispatch` reads yew's rows file beside the pin's.

### yw11b2 — the LSP client's features (2026-11-06)

- sagitta's `src/mod/lsp/` features, pickers, highlight and rename and
  `src/ui/panel.c` (sagitta 47): `lsp.features` (the location, symbol,
  highlight, hover and signature parsers), `edit.panel` (the floating
  panel), `edit.lsp_features`, `edit.lsp_pickers`, `edit.lsp_highlight`
  and `edit.lsp_rename`; hover and signature help with its auto-trigger,
  definition, declaration, type definition, implementation, references,
  document symbols, document highlight and rename, each gated on the
  server's capability by name; the document menu's LSP section.
- Unit files for the parsers, the panel, navigation, rename, the
  capability gate, and C's transport and lifecycle files through a real
  server (`fakelsp`, `tools/build-fakelsp`, `tools/check-test
  --fakelsp-ran`); C's `lsp_feat_rename_diff` and `_refusal` PTY goldens
  by name, and `_summary`, `_apply` and `_unknown_key` recorded (their
  style rows hold the C buffer's syntax colouring, the highlighting port's) with the rest
  of each screen held to C's by the `lspg_*` rows.
- The oracle rows grow by the features over `wolf lsp` (definition in
  this file and another, a missing capability, references, symbols,
  hover, rename) and the fake server's error paths (null and error
  replies, a reply after the document changed, a reply past its
  deadline, a partial capability set, highlights, signature help, a
  rename across a file not yet open), each silent answer waited for by
  the fake's receipt rather than a quiet gap.
- Completion and the shadow are yw11b1's, a change of their own; the
  symbol index waits for the highlighting port's syntax and refuses by name until then.

### #111 — the LSP client core and diagnostics (2026-11-05)

- sagitta's `src/mod/lsp/` json, jsonrpc, client, sync and diag, and
  lsp.c's boundary as far as diagnostics need (sagitta 45, sagitta 46): `lsp.json`,
  `lsp.jsonrpc`, `lsp.client`, `lsp.sync`, `edit.lsp_client`,
  `edit.lsp_diag` and `edit.lsp`; the language by path from the pin's
  builtin detection table (`edit.syn_paths`, `tools/gen-syn-paths`,
  `tools/check-syn-paths`) until highlighting lands.
- Unit files for the JSON parser and writer, the JSON-RPC framing and
  table, URIs, capabilities, the lifecycle, sync, diagnostics and the
  config table; the eight `lsp_diag_*` PTY goldens over the demo's sagitta 46
  scenes and `tests/script/lsp_sync.fl`, by name.
- The oracle rows (`tools/run-lsp-rows`): C yew and the port against
  the same `wolf lsp` and the same fake server (`tools/lsp-rows/`),
  screen by screen, for open, jump, list, edit, undo, two cursors,
  incremental sync, a crash, a malformed frame, a slow and a silent
  initialize, and a server that never shuts down.

### #110 — the sweep: the red nightly and the correctness backlog (2026-11-04)

- The pin kept at wolf 0.2.36 / lupin 0.1.58 (still the latest releases).
- The nightly (yew#49, yew#90): the macOS port leg was red every night
  from 10-22 and then cut at its 240 minutes. Two deterministic macOS
  reds are fixed in the tests: the comphelp fixture names itself by
  `argv[0]` as C's does (`os_exe()` keeps `/tmp`'s symlink on macOS), and
  runtime_skew expects the workspace refusal's canonical path (a TMPDIR
  under `/var/folders`). The macOS unit lanes move to `macos-unit`, eight
  shards at 180 minutes each beside the port job, which keeps its fuzzers.
- The fake clipboard tool (yew#42): `tools/build-fakeclip` builds C's
  `fakeclip` alone; every unit job builds it and `tools/check-test
  --fakeclip-ran` proves no clipboard row skipped for want of it.
- The `.gitignore` matcher (yew#100): an unanchored pattern with a
  crossing star rescanned the path's tail from every component
  (quadratic: 1.64 s at 48,100 bytes); the walk now memoises the star
  states it has proven false, linear, its answers C's matcher's.
  `fuzz-gitignore --scale` is the row.
- `fl/gc.lu` pushes `copy fl_empty_slot()` (yew#98): the G50 witness
  exits 139 natively without it at the pin, and wolf-lang#998 refuses the
  old form (E1010).
- A job's group SIGKILL is sent again until the job drains (port-only).
  On macOS a kill that lands while the job's shell is forking can miss
  the child being forked, and that child held the job's pipes until it
  exited: the torture case's red on one macOS unit shard. After a
  SIGKILL to the group, from `job_signal` or the timeout's escalation,
  the port sends it again every 50 ms while the job is pending, at most
  20 times, and the loop's deadline wakes for it.
  `t_port_job_group_kill_reaches_children_forked_during_it` is the row.
- Rows for the answered issues: `edit_paste_bytes_test` (yew#18, fixed at
  `a7be446`), witness B's inner refusal (yew#93), `final-newline-pty.py`
  (yew#33: C yew saves the same bytes), `runtime-pty.py` clears its root
  (yew#99).

### #101 — the pin to wolf 0.2.36 / lupin 0.1.58 (2026-11-01)

- The pin moves to wolf 0.2.36 / lupin 0.1.58 and the bundled wolf-std
  `78b9d3cb` (the release API read twice, every archive hashed twice); no
  source moves. Available and left to yew's own changes: wolf-lang#931's start-up fix
  (wolf-lang#918, yew#55's rows by R12) and wolf-lang#904's `env_arg0` /
  `env_args_bytes`. wolf-lang#948's E1010 at `fl/gc.lu` (yew#98) comes
  after this tag.

### #88 — the Fletch prompt, its bug report, the ledger and the perf gates (2026-10-26)

- The pin kept at wolf 0.2.35 / lupin 0.1.56 (the latest releases, read
  at launch and at the takeover).
- `yew fl` with a terminal (sagitta 32 §2–§5): the prompt over the shared
  TextBuf/Cursor primitives (sagitta 32 C1), `fl` history, multiline
  continuation, the `:`-commands, result printing shared with `flcli`,
  the terminal restored on every exit; `test_fl_repl`'s 10 cases and the
  `s32_repl_session` / `s33_hello_world_repl` goldens by name.
- The structured exit-4 report (sagitta 32 §9): `fl_chunk_check`, the report
  from a reserved 4 KiB buffer, `--selftest-fl-bug`,
  `YEW_FL_DUMP_BAD_CHUNK`, the thirteen guards; `test_fl_chunkcheck`'s 5
  cases, `s32_bug_restores_the_terminal`, fourteen `yew fl` smoke rows.
- `fuzz_fl_vm` (sagitta 32 §8): its report line C's driver's at 200,000 inputs,
  a per-input watchdog, and a tally floor so a driver that skips its body
  cannot pass.
- The coverage gate and ledger (sagitta 33 §3–§4) through sagitta's own script
  against the port; the Fletch bench gate (sagitta 33 §5): C's two-condition
  regression rule, the budgets policy, a the Linux build host baseline and a
  named-MISS ledger (eleven release rows over 2×, yew#77), in CI with
  timing advisory and sanity hard.
- yew#12 retired (integer `!` for every mask clear); the yew#55
  start-up and tab-switch rows back on the editor's 2× gate; `tools/check-test` prints
  a checked trap's conform-run record (yew#78); `tools/check-fmt` names
  every non-canonical file.

### #52 — workspace, finder and mouse (2026-10-23)

- #46 first (PR #46); the pin kept at wolf 0.2.34 / lupin 0.1.55 /
  wolf-std `e036bec` (0.2.35 tagged after the pin commit: #65's bump).
  The oracle tools run C yew with fresh scratch homes (yew#11,
  `tools/lib-test-env.sh`, `tools/check-test-env`) and a perf harness that
  does not compile is a hard step (yew#44).
- Workspace identity and the session state (sagitta 25): the workspace key, `:`
  history scoped by it, the frozen v1 schema over the hand codec
  (`ws.state_lit` and `fl_emit`/`fl_parse`, bytes throughout),
  restore, the commands, recovery and the debounced atomic save; the
  corpus 22/4/20, the C↔port differential byte-identical both ways;
  `fuzz_state` equal to C's driver at 100,000 cases × 4 seeds; G20's
  closure twin routed around by two local sorts until 0.2.35.
- The startup plan (sagitta 56.5 §1, §6): resume, files, `--workspace`, a
  directory launch, restore before the files.
- The finder (sagitta 26): the walk (an explicit stack, C's measured
  `.gitignore` disk quirks), the matcher, the incremental
  filter with its bounded top-k and sliced rescan, the one picker and
  its file, buffer, undo-branch and command instances, type-to-jump;
  `fuzz_gitignore` equal to C's; `perf_finder` within 1.35× C.
- The mouse (sagitta 27, sagitta 57.13–57.15, sagitta 57.22): one router at the pin's state,
  the context menus and their rows, drag with its previews, the strip's
  scroll and drag-to-spawn; `fuzz_mouse` equal to C's at 400,000 events.
- `:!yew FILE` inside yew (sagitta 57.11); sagitta 57.12's goldens gated.
- The gates: the 81 reachable campaign-05 goldens by name, M-YW5's
  trials (`tools/run-trials`: twenty resume cycles, the restore after
  SIGKILL, SIGSEGV and a closed terminal, the state differential both
  ways), the checked machine one case at a time as a CI job
  (`tools/check-test-cases`), the walk's listings against C's
  (`tools/check-walk-listings`); the fuzzy fuzzer's staging fixed for
  `ws`'s new imports; #65's contract drafted.

### #34 — panes, tabs and groups, and the 0.2.34 bump (2026-10-22)

- The toolchain to wolf 0.2.34 / lupin 0.1.55 / wolf-std `e036bec`, every
  gap #6–#19 met adopted: one `os_signal_wait_fds` over the terminal,
  the jobs' descriptors and the signals (the `VTIME` interim, the drain,
  the fine wait and the deadline-first turn gone; the burst pair gated on
  macOS again); `RAW_CR | RAW_OUTPUT` in the raw mode (the LF-as-Enter
  interim gone); `os_term_restore_at_exit` registered and `ABORT`
  listened; `fs_sync`/`fs_sync_dir` at C's sites (every acceptance
  deleted); `fs_realpath`; the clipboard writer and reader forked as C's.
- #19's job half over the wait: `job.c`'s table, the stream, the footers
  and badge, the region filter both ways (its stdin through a forked
  writer), `:r !`, the `*jobs*` table, the persistent session, the
  generator, `--help` and fish jobs. Campaign 04: 104 of 104 gated by name.
- Campaign 05's first half: the pane tree in cells (`edit.layout`, its
  ratio C's float bits through `util.f32`, the checked machine having no
  `f32`), the region registry in full, glyphs, `pane_cmds`, borders and
  dim-inactive, click-to-focus and the border drag; tabs in full with the
  strip engine, its overflow and sagitta 57.8's modern strip; tab groups
  (facsimile's model: membership on the tab, deferred tabs, groupnav, the
  New/Edit picker, from-dir as far as campaign 05 reaches); every startup
  file its own tab. The sagitta 22, sagitta 23, sagitta 24 and sagitta 57.8 goldens gated by name;
  `startup_multiple_files` recorded on the `:buffers` picker (sagitta 26, #52).
- Allocation-free hot paths: the document rows, gutter,
  statusline, prompt row, overlay and strip controls drawn into storage
  the editor owns (`edit.drawbufs`), byte-identical: a `:` key keeps
  ~21 KB where it kept ~208 KB, a line move ~0.5 KB where it kept ~74-121 KB.
- Fuzzers against C's own drivers (`tools/fuzz-{panes,tabs,groups}`), the
  2× tools `tools/run-perf-panes-tabs` (two panes, fifty buffers, the tab
  switch) and `tools/run-perf-jobstream`; #52's contract drafted.

### #19 — execute and search (2026-10-21)

- Campaign 04 ported at wolf 0.2.33: the full `:` prompt replacing
  #16's narrow one (`edit.cmdline` with its history, grammar and ranges,
  completion engine, ranked menu, ghost, hint, pager, selection and the
  readline set; `edit.cmdparse`, `edit.cmdhist`, `edit.cmdcomp`,
  `edit.menu`, `edit.region`, `edit.cmdedit`, `edit.readline_cmds`,
  `ws.fuzzy`); the regex engine (`search`: Thompson NFA, Pike VM, lazy DFA,
  the literal prefilter, pack; `unicode.category` from the generator's
  `--category`); search, replace and the jump lists (`search.replace`,
  `edit.overlay`, `edit.searchui`, `edit.search_cmds`, `edit.jumplist`,
  `text.jumpring`); the shell completion engine and the synchronous job
  route (`edit.shctx`, `compspec` over the 24 runtime specs, `compgen`,
  `comphelp`, `compfish`, `shell`, `shell_cmds`, `job`, `shsession`), the
  job half refusing by name until `os_signal_wait_fds`.
- 83 of campaign 04's 104 PTY goldens gated by name (M-YW4), the 21 others
  recorded by owner; campaign 03's 62 unchanged. The live-editor kill9 lane
  over the port's editor (`tools/torture-live`, the replica's `--live` and
  `--state-per-run`), G3's determinism order known-red by name.
- The `VTIME` interim no longer reorders events: a deadline's turn runs
  before bytes a tick read returns after it, and a deadline under the tick
  waits finely (`edit.loop`, `term.tty`); a history append opens once.
- Fuzzers (`tools/fuzz-{cmdparse,fuzzy,re,shctx,comphelp,search}`, C's
  generator bit for bit, hashes equal to C's drivers) and perf harnesses
  (`tools/run-perf-{cmdcomp,re,search,search-session}`); the regex golden
  table and the shell corpora drift-checked against the pin.

### #7 — the text engine (2026-10-20)

- Campaign 02 ported into `text`: the piece tree with its snapshots,
  iterators, checker and grapheme index (`text.piece`); byte-exact load
  and the save decision table (`text.file`); the crash journal and the
  edit choke point (`text.journal`, `text.edit`); typed coordinates, the
  cursor, UTF-16 columns and the cursor set's core (`text.coords`,
  `text.cursor`, `text.u16`, `text.cset` — in `text`, a module cycle
  otherwise); the undo tree with transactions, trimming and the `.yewu`
  sidecar, marks with gravity (`text.undo`, `text.mark`); registers, the
  kill ring and the OSC 52 clipboard (`text.register`, `text.yankstack`,
  `text.clipboard`); sagitta's unit tests one for one (20 files).
- The save has no fsync at wolf 0.2.33 (G3, wolf-lang#796): every sync
  is a named call that syncs nothing, and the fault shim's log of one
  save is the witness. `realpath` is a component walk (G4).
- The torture gate: sagitta's `kill9` driver and fault shim over the
  port's torture child (`tools/yew-torture`, `tools/build-torture`),
  green through every sweep and red only at G3's line, accepted by
  name; kill9.c's later lanes in a container through the port's replica
  (`tools/torture-replica.py`); journals cross between C and the port
  both ways. `osc52_frame` gated against the demo's new `osc52` scene.
- The ratios beside C's own harnesses (`tools/run-perf-text`,
  `tools/perf-text`): piece inserts 1.15–1.24×, the 100 MB load
  1.34–1.83×; `tools/oracle` builds `perf_piece`, `perf_textbuf` and
  `gen-bigfile` too.
- The differential fuzz (`tools/fuzz-textbuf`, `tools/run-fuzz-textbuf`):
  `fuzz_textbuf.c` ported whole, the same trace and final hashes as C's
  in all twelve cells of sagitta's matrix; CI runs two seeds.
- Two `.yewu` reader fixes (a negative offset refused as C's unsigned
  compare does; the end-of-line goal as C's UINT64_MAX); the grapheme
  index rebuilds into a spare pair instead of leaking a list per edit
  (G33), `undo_dump` into one buffer; the tests and tools keep their log
  and state off the host's.

### #6 — the terminal and the first paint (2026-10-19)

- The toolchain pin moved to wolf 0.2.33 / wolf-std `cceda63`.
- Campaign 01 ported: `term.tty` (raw mode through `os_term_set_mode`,
  the capability probe, the restore guarantee as the guard sibling (the
  interim restore), suspend/resume, the `VTIME` polling wait),
  `term.input` (the escape state machine, kitty, paste, mouse, focus),
  `term.grid` and `term.render` (the double buffer, damage, wide glyphs,
  the diff, the colour tiers, the frame envelope), `osc52`,
  `util.base64`, `util.log`, `util.xdg`, `args`, the driver (`--help`
  byte for byte, the not-a-terminal diagnostic) and `tools/demo-paint`
  with `tools/build-demo`; sagitta's unit tests one for one.
- The gates: every campaign-01 PTY case green by name against the
  port's demo (CI, `tools/goldens --demo`), `version` and `help` rows;
  the 2× gate (`tools/run-perf-latency`, `tools/perf-demo/measure.py`)
  as an announced advisory on the hosted runner, 1.51 / 1.03 on the Linux build host.
- The idiom: the environment is a value (`term.Env`), no function value
  crosses a module boundary (the release tier's ledger); a test that
  imports a sibling module lives at the package root
  (`src/<dir>_<unit>_test.lu`, `//! member: false`); self-spawning tests
  hand-shake `os_exe()` first and skip loudly on the checked machine.
- The two terminal gaps witnessed and listed: the mode bits the mode int
  cannot clear (`ICRNL`/`OPOST`, not a campaign-01 blocker) and the
  timed multi-descriptor wait (wolf-lang#795).

### #1 — the map, the harness, the repo (2026-10-19)

- The repository: GPL-3.0-only with the wolf Training Data Permission;
  `sagitta.pin` naming the oracle (tenseleyFlow/sagitta `9ace98c2`);
  `wolf-toolchain.toml` pinning wolf 0.2.32 / lupin 0.1.54 by archive
  digest and wolf-std `d37c911`; `wolf.pkg`; CI on linux x86-64, macOS
  arm64 and linux aarch64 with an oracle job that builds C yew from the
  pin and runs its unit suite.
- The harness: `tools/oracle` (fetch, build with gcc and clang, run),
  `tools/goldens` (sagitta's pty, script, fletch, syn and torture
  suites against any binary, one `pass/fail/skip` line per suite, a
  diff per failure), `tools/goldens-selftest` (a planted wrong binary
  is red).
- Campaign 00 ported: `util` (strmap, intern, buf, sort; arena and vec
  are the language's regions and `List`) and `unicode` (UTF-8 with the
  lossless escape policy, grapheme segmentation, widths) with a wolf
  generator over `ucd/16.0.0/` and sagitta's unit tests one for one;
  `tools/run-fuzz-unicode`, the bounded seeded fuzzer (wolf has no
  `fuzz` verb) holding sagitta 02's nine invariants over 200,000 mutations and
  the exhaustive three-byte space; `tools/run-perf-unicode`, the
  campaign's gates measured beside C yew.
- `src/yew.lu`: `--version` as C yew prints it; every other path
  hard-errors naming its sagitta document and port lane.
- `docs/MAP.md`: every sagitta directory and design documents mapped to a
  port lane, and every wolf gap the port has met, with witnesses.
