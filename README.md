# yew

yew — a modal terminal editor ("tmux and vim had a baby":
C11 + POSIX, zero dependencies, 218 KLOC at
[tenseleyFlow/sagitta](https://github.com/tenseleyFlow/sagitta), with
its scripting language Fletch) — ported to wolf, **oracle-tested with
explicit interaction improvements**, so
that [PAX](https://github.com/wolffe-lang/pax)'s console has an editor
built in its own language and wolf has its largest real program.

## The oracle

C yew built from the commit in `sagitta.pin` is the oracle. The wolf
binary is held to C yew's own suites with their original expected results: its PTY goldens
(`tests/pty/runner --yew <binary>`), script, Fletch, syntax and torture
suites. `tools/oracle` fetches and builds it; `tools/goldens --yew
<binary>` runs its suites against any binary and prints one
`pass/fail/skip` line per suite with a diff per failure. A golden that
disagrees with the port requires an explicit decision, never an edit to the
original golden or C editor. The copied test VT alone has a
[digest-pinned non-visual protocol extension](tests/oracle-vt/README.md) for
Shift mouse capture. Explicitly approved visual differences are listed in
`tools/goldens-divergences.txt`: each names the port's expected snapshot and
pins the unchanged C golden's SHA-256. The harness prints each divergence
by name; a changed C golden requires re-evaluation. Fletch's shared language
and data formats remain compatible. Recordings that depend on yew-specific
interaction behavior, including resolved cursor additions and primary-frontier
growth, require yew; the cross-editor corpus does not claim those additions
on C yew.

C yew's numeric quality gates (keypress to paint p99 <= 5 ms, cold start
<= 20 ms, a 100 MB file <= 150 ms, binary <= 2,310,144 B, memory <= 1.6x
the file) are the port's targets: every change records the wolf/C ratio
for the gates its subsystem touches, measured on one host beside C yew's
number from the same run, and a 2x gate holds from the first paint.

## Status

Campaigns 00 to 07 of sagitta's fifteen (#1 to #91), campaign 09's
language server client (the LSP port) and campaign 11's git layer and F mode
(#120), at wolf
0.2.42 (lupin 0.1.63): `util` and `unicode` (tables generated from `ucd/16.0.0/`,
identical to sagitta's); the terminal (raw mode, the input decoder, the
cell grid and damage renderer, the restore on every exit path); the text
engine (piece tree, byte-exact load, the atomic and synced save, the
crash journal, undo); the modal core (modes, keymaps, dispatch,
selection, multi-cursor); the `:` prompt with its completion engine, the
regex engine, search and replace, and shell jobs (`:!`, the stream, the
region filter, `:r !`, the persistent session); and the workspace: the
pane tree, tabs with the strip and its overflow, tab groups, the
workspace key and its saved session (resumed on the next launch,
byte-identical to C yew's state file), the startup plan, the fuzzy
finder over the workspace walk and `.gitignore` with the buffer, undo
and command pickers, and the mouse: click, wheel, drag and drop with
the strip's previews, drag-to-spawn and the context menus; and Fletch,
the editor's scripting language, as `yew fl`: the lexer, parser,
compiler and VM with its collector and standard modules, the
interactive prompt, and the structured report a broken VM invariant
exits with (campaign 06's 39 conformance units, its coverage ledger and
three fuzzers against C's drivers). Fletch also runs inside the editor:
origin-owned bindings and hooks, live `init.fl`, recording and replay with
the recorder/Fletch round-trip, the macro browser and library, workspace
config trust, and headless `--batch` editing (campaign 07). The language
server client's first half (campaign 09): a server started for each
language and workspace root as a job on pipes, its handshake, shutdown,
crash restart and deadlines, document sync (incremental when the server
asks for it), and diagnostics in the gutter, under the text, on the
statusline, as the cursor's hint and in a list with jumps, so `wolf lsp`
works in the editor; and its features: hover and signature help in a
floating panel, the four gotos, references, document symbols, document
highlight and rename. Completion follows. FUSS, the git layer and F mode
(campaign 11, sagitta 51 and sagitta 52): git as a subprocess through a fixed verb
table, its environment pinned and its `status --porcelain=v2` grammar
parsed byte for byte, a status cache on the wall clock; F mode's tree and
drawer, depth navigation, type-to-jump, the verbs with their typed
confirmations, the commit editor, the pickers, the actions palette and the
diff viewer; sagitta 53's hunks, blame and diff view are the git editor port's.
Highlighting's engine (campaign 08, first stage): syntax definitions are
compiled as data into the same tables C builds (each first-stage
definition's `yew syn dump FILE --tables` is byte for byte C's), and an
incremental line-state engine interprets them: one interned state per line
start, re-highlighting from an edited line only until the old states agree
again, settling on a time budget, and embedded languages such as fenced code
and command substitutions; languages are detected by name, extension,
shebang and first line, and user definitions are discovered. `yew syn list`,
`compile`, `check` and `dump` work as C's do; the syntax goldens of the seven first modes (wolf, Markdown, C,
Python, shell, TOML and JSON: 132 of the 432) pass through `yew syn dump`,
and the other 300 are listed by name for the full language pack. The seven
definitions ship in `runtime/syntax/` and inside the binary, and the editor
draws buffers in their languages in the theme's syntax colours, as C does:
edits re-highlight only from the edited line, settling runs on the event
loop's frame budget, and the statusline shows `syn…` while a buffer settles
past 250 ms and `syn!` when it degrades; `ed.syn.status` and `ed.syn.set`
work. There is no on-disk definition cache (`yew syn cache` refuses by name)
and no structural block provider yet.
Each campaign's reachable PTY goldens are gated by name against C yew's,
those drawn in syntax colours included. CI records the theme-switch repaint
case and the cases that need the sign column, structural block provider or
on-disk definition cache without gating on them. Every path
not yet ported hard-errors naming its sagitta document and the port lane
that lands it. The map of every sagitta
directory and design document to a part of the port, and of every wolf gap the port has
met, is [`docs/MAP.md`](docs/MAP.md); `CHANGELOG.md` has each lane.

The 0.2.35 adoption restores read-only callbacks and shared stable sorting,
uses the standard terminal wrappers and non-blocking clipboard writes, and
reuses menu and tab-frame storage. Mutable callbacks and some
allocation/filesystem work remain open in the map. The start-up and tab-switch
rows meet the 2× gate again (yew#55); first Backspace stays named under
yew#53. Eleven of Fletch's thirteen release
bench rows are over 2× and named under yew#77, and its native tier is a
named backend MISS. Of the five gated editor rows, four are named under
yew#89 and `macrolib_scan_200`, which sits on the 2× line, under yew#77;
every row is also held to its own regression baseline, re-measured at trunk
on the current record host. Other host/metric rows keep the 2× gate.

## Build and test

```sh
tools/fetch-toolchain            # wolf, lupin and std by digest, into .wolf-bin/
tools/build                      # target/native/yew and target/release/yew
tools/check-test                 # output/refusals visible; native fallback counted
tools/check-test --native        # all unit files built and run natively
tools/check-test --no-native-fallback # strict checked-only run (refusals fail)
tools/check-test-cases           # the checked machine one case at a time (files past its budget)
tools/build-fakeclip             # C's fake clipboard tool alone, for the clipboard rows
tools/check-test --fakeclip-ran  # after both lanes: no clipboard row skipped for want of it
tools/check-tables               # tables.lu is the generator's, and sagitta's
tools/oracle --unit              # C yew at the pin, gcc and clang, its unit suite
tools/goldens --yew target/release/yew
tools/check-fletch-goldens target/release/yew   # Fletch: 39 units, stressed and twice
python3 -I tools/editing-row target/native/yew # byte-exact editing regressions through a PTY
python3 -I tests/journal/terminal.py . target/native/yew target/journal-fresh fixed
                                 # PTY checks in a new directory, including crash recovery
python3 -I tools/terminal-ui-row --self-test
python3 -I tools/terminal-ui-row --binary target/native/yew --out target/ui-fresh --term xterm-ghostty
                                 # source-free install, syntax cells, menu hover/click and strip motion
                                 # also replay with --term linux; destination must be new
python3 -I tests/theme16/matrix.py --binary target/native/yew --out target/theme16-fresh
                                 # theme startup, overrides and suppression; destination must be new
tools/check-fletch-coverage target/release/yew  # the coverage gate and its ledger
python3 -I tools/check-syntax-cohort --yew target/release/yew --oracle target/oracle/sagitta --work NEW_DIR
                                 # the first 132 syntax goldens, each dumped twice
python3 -I tools/check-syntax-cohort --yew target/release/yew --oracle target/oracle/sagitta --work NEW_DIR --tables target/oracle/sagitta/build/yew
                                 # the seven definitions' compiled tables against C's
```

Builds and tests run on linux x86-64 and macOS arm64; on linux aarch64
wolf builds no tier at the pin (wolf-lang#614) and CI asserts the refusal
by name, as pelt does. The oracle builds everywhere.

An ordinary pull request runs both Linux ports and oracles, the Linux
command-completion build and test, and shard 1 of the unit and checked-case
suites. One macOS smoke also builds the native editor and demo and runs four
sampled oracle campaigns. This smoke result is not the full gate. The
`full-matrix` label runs all Linux shards and fuzz families and the full
macOS matrix instead of the Mac smoke.

Trunk pushes keep the full Linux set and the existing same-tree checks for
macOS jobs. A running trunk push finishes; only the newest pending push is
kept. Scheduled runs at 09:37 UTC run the full Linux set Monday through
Saturday; Sunday also runs the full macOS matrix. The schedule expression,
not delivery time, selects the profile. Either scheduled profile reports
failures through the nightly issue path. Scheduled and manual runs are never
superseded. Manual `ci` dispatch defaults to `profile=full`;
`profile=nightly` rehearses the weekday Linux sweep. The `legs` log and
summary name the selected profile and workload.

CI reports the largest explicit wolf build's peak RSS, its native-tier
maximum, the runner's total memory and the remaining nominal margin in each
compiler job's log and summary. These are compiler-memory observations,
not editor runtime-memory measurements or simultaneous process-tree totals.
Each build also keeps its major page-fault count, since on a runner short of
memory paging can hold a build's resident peak below what it needs.
With wolf pinned at 0.2.42 they describe today's builds. On an arm64 Mac
with 48 GiB of memory, the editor's native build at 0.2.42 peaked at
6,438,305,792 bytes (6.0 GiB, 12.5 % of the host's memory) and its release
build at 4,994,662,400 bytes (4.7 GiB). The next pin change will show its
memory cost on the first run. No extra builds are added.
The row reports and does not gate: `YEW_BUILD_MEMORY_ENFORCE=0` keeps the
memory-share policy off while baselines accumulate. Each job retains its
`report.json` and invocation records for 30 days in a stable
`build-memory-<job>-<matrix>` artifact. An incomplete observation never claims
a certified safe margin; a lost runner cannot produce its final summary.

## Files changed outside yew

Yew checks the focused file when you switch to it and about once a second
while the editor is idle. It reloads a clean buffer in place and reports
`reloaded from disk`. With unsaved edits, yew warns and leaves them alone.
Keep editing to retain your work, or use `:reload!` to discard it and read
from disk. `:reload` reads from disk only if the buffer is clean. If the
file was deleted or replaced by a directory, yew keeps the buffer and
reports what happened. Saving still checks the disk before overwriting it.

The check uses file identity, size, and modification time. For files up to
1 MiB it also compares the saved bytes when those fields match, so an
in-place rewrite on a filesystem with coarse timestamps is still detected.
Larger files rely on metadata alone.

Entering Insert also checks the file’s identity, size and modification time.
If the file changed, yew reloads a clean buffer and asks before replacing
unsaved edits. If it changed between entering Insert and your first edit,
yew asks whether to reload or keep the buffer. Press `r` to reload or `k`
to keep your version. Type the refused key again after you choose. Keeping
your version does not overwrite the file. Saving still asks first.

## Crash recovery

If yew cannot record an edit, it names the file and the reason. Escape
clears the notice, not the problem. Fix the cause and run `:journal-retry`
to resume editing without reloading. Yew checks that the journal recovers
the text in the buffer before it resumes. You can still save the buffer or
write it to another name with `:w path`. A failed edit does not prevent
normal quit when there are no unsaved changes.

If another session’s recovery data appears after opening a file, press `r`
to recover it, `s` to set it aside, or `e` to edit without crash recovery
until you save. The log records where yew put the old journal. Choose `e`
only if you accept that a crash can lose your new edits.

If yew asks about recovery data when you open a file and you press Escape
to open it as it is, your first edit keeps that data under another name in
the journal directory. Yew shows the name, logs it, and accepts the edit
without asking again. Where journal locks are unavailable, the first edit
asks instead, since yew cannot tell whether that data's session has ended.

If another yew already holds the journal, the first edit asks you to choose
`r` for read-only or `e` to edit without recovery. Escape chooses read-only.
After the other editor finishes, use `:journal-retry`. The number in the
message is a hint about the other process, not proof it is still running.
Suspending the editor keeps its lock. The system releases the lock on exit
or a crash, so you can reopen and recover without deleting a lock file.

This protects cooperating versions of yew using the same state directory
on a filesystem that supports `flock`. Older versions and C yew do not
share this lock. If locks are unavailable, yew logs a warning once and
continues with the existing recovery checks. Avoid concurrent edits there.

By default yew syncs the journal to the disk each time it closes an undo
step, such as at Enter, Escape or a motion, and a slow disk can hold the
editor there. `:set journal.sync background` hands those syncs to the
workspace's helper process instead. Yew still writes every edit to the
journal before showing it, so a crash of yew alone loses nothing. A power
loss or system crash can lose the edits the helper has not synced yet: at
most the last 32, and at most 128 KiB of their text, across all open
files. With a healthy disk that is about the last fraction of a second of
typing. If the disk falls that far behind, yew refuses the next edit and
shows "crash journal waiting for disk: edit not applied" until the helper
catches up; Escape hides the notice, but edits stay refused until then. A
single edit larger than 128 KiB is synced at once, as by default. Without
a helper, for example with `--clean`, yew logs this once and syncs as by
default. To keep the setting, add `set({ "journal.sync": "background" })`
to your `init.fl`. The option is yew's own; C yew does not have it.

Syncing in the background costs some work while you type. In a release
build, which is what yew ships, keys appear as fast as by default and
the editor uses about 5 to 9% more CPU per key for the helper's requests
and answers. In a development build (`wolf build`), keys take about 6%
longer to appear at typing pace and about 13% longer when typing as fast
as the screen keeps up, with 8 to 15% more CPU per key.

## Runtime and completion

`YEW_RUNTIME_DIR` explicitly selects a runtime directory. Otherwise the
install prefix `/usr/local/share/yew/runtime` is used only when its
`init.fl` is byte-identical to this build's embedded copy. A mismatched
install warns once and uses the built-in runtime, not the current
working directory. With no installed runtime, `./runtime` precedes the
embedded fallback.

A refused built-in binding reports the command and its source location,
skips that row, and keeps the other bindings. A failing user or workspace
config stops at its raise and removes that source's registrations; the
built-in bindings remain. Once Tab enters a completion table, Up moves to
the row above and wraps at the top to the true last row, beyond the visible
page if necessary. Up before entering the table still walks history.
Down at the bottom still returns focus to the command line, keeping the
last candidate.

Tab completes short and `ed.` command names and the `macro` and `prof`
action names. Convenience aliases such as `source` and `cursor-above` are
offered once you type their start, so menus for other names are unchanged.
`buf.open` completes file paths and names of open file buffers. An open
buffer in another directory inserts its path, not just its name.
`group.from_dir` and `gnew` complete
directories; `gadd` completes existing group labels. Named marks, macro
registers and replayable library macros also have their own completion
domains. Git commands that take a path complete workspace-relative paths,
not paths outside the workspace.
`:set NAME VALUE` completes that setting's boolean or enum values rather
than values belonging to other settings. Theme names come from the selected
runtime and your themes directory. `shadow.providers` completes `index`,
`lsp` and `ai` inside one quoted value, preserving their order and omitting
names already present. Syntax names, split directions, selection-kind words
and line-number styles also complete from the prompt.

The named `shell.run`, `shell.run_bg`, `shell.read`, `shell.filter` and
`shell.term_run` commands complete inside their single command-string
argument too. The prompt decodes its own quoting first, then completes the
shell word with shell quoting. Accepted insertions remain one quoted prompt
argument, with the caret inside it for the next shell word; existing suffix
text is retained. This does not execute the command during completion or
change the commands' execution rules.

`:!yew FILE` completes file paths and opens the file in this editor.
Absolute paths and `../` paths may leave the workspace: those files remain
editable and save normally, but do not become entries in the FUSS tree.

## Syntax themes

`theme` defaults to `"auto"`: it selects `quiver-16` for the active sixteen-colour
rendition and `quiver-dark` otherwise. The requested option stays `"auto"`;
capability probing can change the active theme once at startup. `YEW_COLORS`
still overrides the probe, which overrides the TERM-derived colour tier.
`NO_COLOR`, including an empty value, and `TERM=dumb` still suppress colour.

`quiver-16` uses explicit ANSI indices for all 54 syntax styles, with a black
(index 0) document and light-grey (index 7) ordinary text. Bright colours are
explicit indices, not normal hues made bright by bold. Existing emphasis,
monochrome styles and other UI roles remain unchanged; the global RGB
quantizer is unchanged. The sample in `tests/theme16/sample.lu` emits 27 Wolf
classes; the remaining registered styles belong to other grammars or surfaces.

In Line mode, press `t h` (or run `:ed.theme.pick`) to list themes from the
runtime and your configuration. Move through the list to preview each theme.
Enter, Space or a click applies it for the current session; Escape restores
the original. Use `:theme NAME` to select by name, with Tab completion, or
`:ed.theme.toggle` to switch between the last dark and light themes.

The bundle holds 71 themes. Three are the editor's own defaults:
`quiver-16`, `quiver-dark` and `quiver-light`. Twenty-eight carry established
palettes: Ayu, Catppuccin, Cobalt2, Dracula, Everforest, GitHub Dark, Gruvbox,
Horizon, Kanagawa, Monokai, Moonlight, Night Owl, Nightfox, Nord, One Light,
Palenight, Rosé Pine, Snazzy, Solarized, Synthwave, Tokyo Night and Tomorrow
Night, some of them in a dark and a light form. The other forty were drawn for
yew. A theme's file in `runtime/themes/` names where its colours come from,
with the licence of the palettes added since the first eleven. The picker lists
up to 256 bundled and user themes. Only the theme in use, or the one being
previewed, is read and compiled.

Choose a fixed theme in `init.fl` with `set({ theme: "quiver-dark" })` or
another name. `yew --theme NAME FILE` takes precedence over `YEW_THEME`;
both override configuration. `$XDG_CONFIG_HOME/yew/themes/NAME.fl` overrides
the bundled theme of the same name.
Setting a theme explicitly reloads its source; an unchanged probe result does
not. The separate `theme_auto` background dark/light policy is unchanged.
The full `tools/editing-row` run checks the theme picker, every bundled theme,
and the sixteen-colour matrix through a PTY. `tests/theme16/bundled.py` holds
the sixty newest themes to contrast floors in truecolor, 256 and 16 colours,
and refuses a theme that is nearly a copy of another. Some ports keep an
upstream comment colour that is fainter than the floor; the file lists each.

## Selection display

Selections use the theme's `sel` role, with reverse video as the 16-color and
monochrome floor. An equal text/selection style receives additional emphasis.
Selection is painted after search and diagnostic backgrounds and styles both
cells of a wide glyph. An armed empty selection marks its insertion boundary
without adding any bytes to the selected range.

When mouse reporting starts, yew requests Shift-modified reports with
XTSHIFTESCAPE (`CSI > 1 s`) and restores the default handling (`CSI > 0 s`)
when leaving the terminal, including suspend and fatal restoration. A terminal
can forbid that request; right-click and keyboard commands remain available.
`YEW_MOUSE=0` disables the request along with mouse reporting.

The broader selection-mode redesign has held contracts in
[`tests/selection/README.md`](tests/selection/README.md). Collapsed-caret
additions in L/W/B/I are available as described below. H mixed-selection
additions, strict-overlap geometry, internal paste, and their associated
undo/session behavior remain held; the existing H commands keep their
legacy behavior. Ctrl+V still uses the system clipboard.

## Keys

**Unit motions from the prompt.** In W and H borrowing W, the ten
`move.unit.next`, `prev`, `home`, `end`, their four `_alt` forms and
`up_alt`/`down_alt` commands use the document's unit when accepted from `:`.
The prompt closes and the original mode returns; H retains its anchor and
extends the selection to the same endpoint as key delivery. This is an
intentional improvement over the pinned C editor, which rejects these
prompt invocations. Existing recording words are unchanged. Other prompt
origins and direct E/F invocations retain their existing rules; plain
`move.unit.up`/`down` are separate line motions.

`A-?` (Alt and `?`; a kitty-protocol terminal reports the same keys as
`A-S-/`, and both are bound) opens the keys help, `:ed.keys`: every
mode's bindings in one list, each row the mode, the keys, the command
and its one-line help, and `(unsupported: sagitta Sprint N, ywNN)` on a
binding the port still refuses, naming the sagitta sprint and the lane
that land it. Type to filter; Enter shows the row whole on the message
line; Esc closes. The keys help is yew's own (sagitta's nearest is
`ed.map`, the current mode's configured bindings), and an `init.fl`
binding of the same key wins over it.

Default editing keys, independently of the command prompt:

- **Insert:** Ctrl+Z undoes; Ctrl+Shift+Z redoes with the kitty keyboard
  protocol, or Alt+/ on a legacy terminal. Ctrl+Y still yanks; Ctrl+_
  and Ctrl+/ still undo. Ctrl+Z in L mode still suspends.
- **Insert and selections:** Shift+Tab removes one indent unit from the
  current or selected lines, retaining the caret or selection.
- **Insert only:** Alt+Up moves the line up, as one undo step. Alt+Down
  moves it down when no shadow suggestion is visible; otherwise it
  dispatches to shadow-line acceptance. L/W/B keep their git-hunk keys,
  and H keeps its unit-specific vertical Alt motions.

- **L/W/B/Insert, collapsed carets only:** Ctrl+Alt+Up and Ctrl+Alt+Down
  add a caret on the logical line above the topmost caret or below the
  bottommost one, at the primary's desired display column. The new caret
  becomes primary, so repeats grow a column; short lines clamp without
  padding. At the first/last line there is no addition.
- **Alt+left-click in document text:** in L/W/B/Insert, append a caret at the
  clicked grapheme and make it primary. An independent click on an existing
  caret promotes it, never toggles it away. A second Alt press in the same
  cell and view within the double-click interval keeps the existing
  whitespace-word selection gesture: it supersedes the first click's
  speculative addition and restores the previous primary, without blanket
  collapse of earlier secondary carets. Existing coincident-point
  normalization is unchanged, and stamps are not rewound. Mixed modifier clicks
  do not add carets; existing context menus and pane/tab controls retain
  their actions. H additions that mix carets and selections are not
  implemented by this change.

When Ctrl+Alt arrows are not delivered, `:cursor-above` and `:cursor-below`
are the equivalent fallback in L/W/B/Insert. Both aliases and keys add
beyond the outermost caret and make the new caret primary, so repeats grow
the frontier. They share the same recordable
operations, preserving that behavior during macro replay. H selections stay
outside this collapsed-only scope.
`:cursor-drop` removes the latest secondary caret, preserving the primary;
`:cursor-only` keeps only the primary. The existing dotted command names
(`:cursor.add.above`, `:cursor.add.below`, `:cursor.drop`, `:cursor.collapse`)
still work. Unlike the promoting keys and above/below aliases, the long-form
dotted add commands retain the previous primary, matching C yew.
There are no additional fallback
key bindings. The cap is 10,000: a new caret past the cap is refused without
changing the set; promoting an existing caret remains possible at the cap.

Cursor additions can be recorded in macros. A mouse addition records the
resolved document offset, not its screen coordinates, so replay does not
follow a changed viewport. When a double-click becomes word selection, its
speculative addition is removed from the recording too; the word selection
itself retains its legacy recording behavior. While recording, an Alt-click in another view is
refused before changing focus; select the view before starting the recording. Without recording,
the clicked view owns its own cursor set. Ordinary clicks retain noncoincident
secondary carets and normalize matching points; `:cursor-only` keeps one
caret, and so does Escape (below).
Injected-byte tests establish application behavior;
physical terminal forwarding is separate. During a physical byte capture,
a missing chord is recorded as not received; injected bytes do not establish
whether a desktop intercepted it.

**Go to Definition.** Ctrl+left-click on document text jumps to the
clicked symbol's definition when the language server can find it. `g d`
in Line mode searches at the caret. Ctrl+Shift+left-click and right-click
open the context menu, which also offers Go to Definition. Ctrl+left-click
outside a document still opens the context menu. If a terminal on macOS
reports a physical Ctrl+click as a right-click, yew opens the context menu;
use `g d` to jump to the definition. These gestures act on the mouse
report that reaches yew.

**Several carets move together.** While more than one caret is active, every
motion moves every caret: the arrows, the word and line motions, Home and
End, `g g` and `G`, PgUp and PgDn, and Shift with an arrow (each caret
extends its own selection). Each caret moves from its own position as the
same key would move it alone, and keeps its own remembered column. A caret
that cannot move stays where it is: on the first line for Up, the last line
for Down (in L too, where one caret would go to the start or end of the
text), the start or end of the text for Left and Right. Carets that land on
one position become one caret, and the primary survives; the view keeps the
primary visible. PgUp and PgDn move the view and the primary as they move
one caret, then every other caret the same number of lines, stopping at the
first or last line. With `wrap` on, the primary keeps its column as before,
and every other caret aims at its current column on each display row, so it
does not return to a longer column after passing a shorter row. Searches,
marks, jumps, goto, mouse clicks and view scrolls still move the primary
alone. A motion over several carets is recorded once and replays the same
way.

With several carets, the first Escape keeps only the primary and changes
nothing else: the mode stays, the primary stays where it is, and in H its
selection is kept. An Escape with one caret does what Escape always did. A
recorded Escape, and the `)` that closes a Fletch `H( … )` group, are that
same Escape, so a replay collapses and leaves the way the recording did.

Shadow suggestions are not implemented at this pin, so Insert Alt+Down
currently always moves the line. Probe rows verify both routing branches;
actual visible-shadow acceptance is **unmeasured until the shadow/AI port**.
The existing named acceptance command still reports its deferred status.

Backticks pair in code and prose. Quotes close literally when their
matching opener is unbalanced earlier on the line, including with text
between. Openers do not add a closer directly before text (a dot is the
exception), or when a corresponding closer to the right is unmatched
across the **whole line**. A closer that already belongs to an opener on
the left does not block a nested pair: `(|)` + `(` becomes `((|))`.
Balanced quoted terms on the right also remain balanced. A remembered
automatic closer still skips when typed, and Backspace still removes an
empty pair.

These are intentional differences from C yew. The default-runtime delta
in `tests/runtime-defaults.delta.json` names each changed binding and
its reason. The independent `tests/runtime-theme-default.delta.json` names
only the exact `quiver-dark` to `auto` default change; `tools/check-runtime`
verifies the entire file against the oracle plus exactly these deltas.

The language-server keys: in L mode `K` hover, `g d` definition, `g D`
declaration, `g y` type definition, `g i` implementation, `g r`
references, `g R` rename and `g s` document symbols; in I mode `A-k`
signature help. For a `.lu` file yew starts `wolf lsp` from `PATH` with
no configuration (sagitta's default server table), rooted at the
nearest directory up to the workspace that holds `wolf.pkg` or `.git`,
else at the workspace root: the startup directory, or `--workspace DIR`.
A server that cannot be started (its program is not installed) is
reported once on the message line and stays off until `:lsp.restart`,
which tries again; `:lsp.info` says why it is off.

## The rules in brief

Reading sagitta is allowed and expected (it is the same author's
work); every wolf unit cites what it ports. Clean-room for
everything else: never another editor's source, never fackr's crates,
never a regex, JSON, HTTP or VT library's source. No dependencies but
wolf-std. Unicode tables are generated from `ucd/` by a wolf program,
checked in, with a drift check. Every wolf, std or lupin gap is filed
upstream with a witness and listed in the map; the port never works
around a compiler bug silently. `CONTRIBUTING.md` has the rest.

The work notes and evidence records once kept under `notes/` are in the
history at 5018e29e; a comment that cites one reads it with
`git show 5018e29e:<path>`. The few a workflow, test or tool runs are
still under `notes/`.

## Licence

GPL-3.0-only (`LICENSE`), with the wolf Training Data Permission
(`LICENSE-TRAINING-DATA`), as pax and boreutils. `ucd/` is Unicode,
Inc.'s data under the Unicode licence (`ucd/LICENSE`).
