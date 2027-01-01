# The map: sagitta to wolf

**#1, 2026-10-19.** Every sagitta source directory and every one of
its 95 design documents, the part of the port each belongs to, the C it
is and the wolf it becomes; the idiom the port writes in; and every gap in wolf,
wolf-std or lupin the port has met or can see coming, with a witness
where one can be written today. Sizes are C lines at sagitta
`9ace98c2` (`wc -l` over `*.c` and `*.h`, 218,190 in all). sagitta's
design documents
(https://github.com/tenseleyFlow/sagitta/tree/trunk/.docs/sprints)
are cited by number: sagitta 22 is its document 22, sagitta 57.16 the
sub-document 57.16. The part table follows an outside index,
corrected where the source says otherwise.

## 1. The idiom: how wolf stands in for C

Settled by #1 and binding on later work (CONTRIBUTING.md), each measured
on wolf 0.2.32 (`notes/yw00-the-map.md` §4 has the probes):

| C yew | the port | why |
|---|---|---|
| `src/<dir>/` | a module directory `src/<dir>/`, the same name; the entry `src/yew.lu` (`//! member: false`) imports it | A directory is a module; a std module of the same name (`std.unicode`, `std.term`, `std.search`) is imported aliased in the file that needs both (`use std.term as std_term`) — the port's name wins |
| `yew_utf8_decode`, `yew_gb_init` | `unicode.utf8_decode`, `unicode.gb_init`: the family prefix stays, the `yew_` goes | the module name carries it |
| `(const u8 *s, size_t len)` and `s + pos` | `(s: List[byte], at: int, end: int)`, absolute offsets answered | a `List` slice copies; a `read` parameter is lent for free |
| out-parameters (`u32 *out`, a return code) | a tuple `(cp, n)`; absence or failure an error row (`-> T ! {none}`) | rows, never sentinels |
| `Arena`, `yew_xmalloc` | regions: an ordinary function allocates in its caller's region; `region scratch { }` for per-iteration scratch; a trap on failure | regions are the allocator |
| `Vec(T)`, `Bytebuf` | `List[T]`, `List[byte]` | the language's |
| `Strmap`, `Interner` | `util.Strmap[V]` (two `List`s and a `Map` index), `util.Interner` | insertion order kept explicitly (§5 of sagitta 00); wolf's `Map` promises only that its three iterators agree |
| `yew_sort_stable` | `util.sort_stable` over `std.list.sort_by` (the same bottom-up stable merge) | one name for sagitta's rule |
| `static const` tables (`u8_class[256]`, the Unicode trie) | module `let` **`str` constants** of 7-bit digits, read with `.bytes()[i]` inline | module state of a `List` is refused (`[mem.static.3]`); a `str` is `.rodata`; an inline `.bytes()[i]` is a zero-copy read at 2 ns a lookup (probe t1); a bound `let b = s.bytes()` COPIES and must never be written in a loop (probe t3 took 60 GB) |
| a process-wide option (`width_opts`) | a module `var` behind `unsafe { }` with `// # Safety:` naming invariant 8 (single-threaded core) | `[mem.static.2]`; the `unsafe` census is this table: `unicode.width`'s `ambiguous_wide`, `text.file`'s `temp_counter` and `text.undo`'s `text_hash_calls` (#7), `edit.gutter`'s warn-once mask (#16), `text.journal_owner`'s one-time warning for unsupported locks (#264) (#19 added none; three test files keep a fixture-name counter each) |
| `v & ~mask` | `v - (v & mask)` (`unicode.grapheme.without`) | wolf has no bitwise not (§5) |
| a getter returning a field of a `read` parameter | `copy m.vals[i]` | `[mem.tier0.mode.read]`, wolf-lang#366: a lent value is never handed on |
| `bytebuf_printf(b, "%s:%d", …)` | `buf_append_str(mut b, "{s}:{n}")` | interpolation; `std.fmt` for `%02x` and padding |
| `tests/unit/test_x.c`, `T(name)` in the registry | `src/<dir>/x_test.lu`, `fn t_name()` in registry order under a black-box `main` | `wolf test` runs `main` on the checked machine (the ASan/UBSan stand-in, §6) and `tools/check-test --native` the same binaries natively; a `test_*` name is discovered only in a package's first file (§5), so none is used |
| `scripts/gen-unicode-tables.c` | `tools/gen-unicode-tables/main.lu`, a wolf program; the output data-only, the lookups hand-written (`unicode.trie`) | a `{` in an emitted line is an interpolation hole; a generated file that holds code is a generated program |
| typed coordinates (`ByteOff`, `LineNo`, `CCol` as one-field structs) | `distinct int` at FUNCTION BOUNDARIES only; struct fields and locals `int`, converted once at entry (#7) | a `distinct int` is not `Copy` at 0.2.33 (`x as int` moves `x`, G24) |
| a tree of `malloc`ed nodes (`PieceNode *left`, the undo tree) | a node pool `List[Node]` with indices (-1 none), a free list through a child field, copy-on-write by a `refs` count, a snapshot as a root index and the buffer's id (#7) | no raw pointers; regions free wholesale |
| a context of pointers (`EditCtx { tb, marks, cset, jrnl, undo, meta }`) | an `EditCtx` that OWNS each with a `has_` flag; C's copy of a context with one field changed is the one context with the flag swapped (#7) | a stored lent value is E1004/E1002; ownership is the only shape |
| a process-wide registry of run-time values (the journal owner list) | a VALUE threaded through its owner (`text.JournalSet` in `EditCtx.journals`, `Ed` from #16) (#7) | module state of a run-time `str` is E1010 |
| an injected clock (`yew_undo_set_clock(ut, mono_fn, wall_fn, ctx)`) | a fake-clock value in the owner (`undo.fake_mono`, `undo.fake_wall`) (#7) | no function value across a module boundary (G19/G20) |
| `x = xs[i]` of a struct type | `let x = copy xs[i]` | binding a list element moves it (E1001) |
| `static const u64 P = 0x…` | a zero-argument function (`undo.p1()`) (#7) | a module `const` of `wrapping[u64]` is not static data (G25) |
| `fsync(fd)`, `fsync(dirfd)` at 0.2.33 | a NAMED call that syncs nothing (`text.file`'s `no_sync_g3`, `no_sync_dir_g3`), so the day the pin has the syncs two bodies change (#7) | G3: never a silent claim of a sync |
| `realpath(3)` at 0.2.33 | `text.file_realpath`, a component walk with `fs_read_link` (#7) | G4 |
| a rebuilt array swapped in and the old one freed (`free(old)`) | in a value that lives for the session, a spare `List` pair rebuilt in place and swapped (the grapheme index); per-iteration scratch in a `region` block (#7) | G33: a replaced `List` is held until its owner's region ends |
| a function-pointer table (`CmdDesc.fn`, `UnitEngine` vtables) | a handler KIND and an implementation id per row, and ONE `match` on literal ids (`edit.impl.run_impl`, each arm's `IMPL_*` name in a comment; the unit engines `edit.unit_next`'s `match` on the kind) (#16) | no function value across a module boundary (G19/G20, wolf-lang#806); a `match` arm on a const NAME is a binding that matches everything (W0801) |
| a pointer lent into another struct for one call (the window's `CursorSet` as `ec.cset`, the editor's journals) | a swap through a local (`let t = a; a = b; b = t`) out and back around the call (`edit.edit_take`/`edit_give`), every return path restoring it (#16) | a moved field must be stored back (E1001); a placeholder `List` costs 48 B an edit (G33) |
| `ed.c` calling `ui/*.c` that take `Ed *` | one module: the `ui` files campaign 03 owns are `src/edit/*.lu` with sagitta's names (#16) | a module cycle is E0303 |
| a `poll(fd, 0)` between reads (the typeahead drain) | `term.tty_drain_begin`/`tty_drain_end`: `VMIN=0, VTIME=0` for the drain, the wait's mode after (#16) | no zero-timeout readiness query on a tty at 0.2.33 (G2) |
| a field or local named `impl`, `take`, `use` or `scope` | another name (`impl_id`, `n_take`, `keep`) (#16) | keywords |
| two files of one module each with a private `push_str` | one helper per module (#16) | a module's private names are module-wide (E0302): file boundaries create no scopes |
| C's callback registries (`YewCompSource.enumerate`, a job's consumer, a generator, the menu's row source, `on_change`, `search_idle`) | an implementation id or kind per row and ONE `match` (`edit.cmdcomp`'s `comp_request`, `edit.cmdcomp_shell`'s source kinds, `INPUT_DONE_*` for a prompt's done callback, `TIMER_SEARCH_COUNT`); an arrival is a call by name (`cmdline_compgen_arrived`) (#19) | no function value across a module boundary (G19/G20) |
| a per-keystroke rebuild inside the session-long `Ed` (the completion filter's ranked rows, the menu's items) | a pure function whose body is `copy region NAME { … }`, the result copied out once (#19) | G33: a `List` replaced inside `Ed` is held to the session's end; `region { …; copy x }` is E1010, only the `copy region` form compiles (`notes/yw04-evidence/witness/region-copyout/`: 434 KB → 41 KB a rebuild) |
| per-call `malloc`/`free` of engine storage (the Pike VM's thread lists, the DFA's cache), a process-lifetime static cache | a caller-held `ReScratch`/`ReWorkspace` lent `mut`, a threaded `ReCache` (#19) | G33 at the engine: 58.8 µs a call with fresh storage against 17.5 µs held (`notes/yw04-evidence/regex/engine-storage.txt`) |
| a struct holding `const TextBuf *` (`YewReInput`) | `ReInput` (the shape) plus the backing passed at each call, `tb` or `bytes` (#19) | a stored lent value is E1004/E1002 |
| recursive descent over a parse tree (the regex AST, the Thompson construction) | explicit stacks and a pass in node-index order (#19) | a deep native recursion is a bare SIGSEGV (G41) |
| libc `memchr` in a prefilter | a stride filter over the needle's rarest byte (#19) | no vectorized byte search (G42) |
| `posix_spawn` with `envp` and a working directory | the process's own environment and cwd set around a SYNCHRONOUS spawn and restored (`edit.job_run_sync`, `:!!` and `A-h`) (#19) | G36 |
| a list of C strings dropped from the front (the history cap) | a byte pool with offsets (`edit.cmdhist`'s `CmdHist`) (#19) | G33: dropping the oldest never rebuilds the list |
| a `{` in a pattern literal | `{{` (#19) | every string literal interpolates |
| `poll(2)` with a sub-tick timeout (the 25 ms ESC, a 16 ms idle timer) | `term.tty_wait`'s fine wait — the signal set and a `VMIN=0`/`VTIME=0` read polled each ms when a deadline is under the 100 ms tick — and `edit.loop`'s deadline-first turn when a tick read outlives a deadline (#19, `3375b51`, `57f47dd`) | G2: no wait with a deadline at 0.2.33 |
| `FlValue` (a tag byte and a 64-bit union, 16 B, `value.h:50-56`) | `fl.FlValue { t, i, f }`: three scalars, 24 B, no union and no bit punning; an object reference is `i` = generation × 2^32 + physical slot (#70) | a value naming no region is storable anywhere (wolf-lang#824); NaN boxing refused for i64 ints (sagitta 30:70-79`) |
| the Fletch heap (`FlObj *` chains, `gc.c` mark-sweep) | `fl.FlGc`: paired FIXED physical slots (`FlObj`, every payload a retained `List` that is `reset`, never replaced), a compacting sweep into the spare half at an instruction boundary with every root and field remapped, C's LP64 charges for `next_gc` (#70) | G33: a `List` replaced inside a session value is held to its region's end; fixed slots and `reset` keep residency flat |
| a stale object pointer (use after a collection) | a generation per slot, checked by `fl_obj_index` on every access; a re-entrant native re-reads its references from rooted VM slots after each `fl_vm_call` (#70) | compaction moves objects; the planted stale index traps under stress |
| `vm_exec`'s `switch` (and its computed-goto twin) | ONE `match` on the opcode byte in `fl.fl_vm_exec`, literal arms with each `FL_OP_*` name in a comment; the twin not ported (#70) | no label addresses; a `match` on a const name binds (W0801) |
| `FlNativeDef` rows of function pointers (`std.h:29-51`) | `fl.FlNativeDef` rows with a global KIND id (family × 1000 + row: prelude 0, str 1, list 2, map 3, math 4, fmt 5, io 6, re 7, buf 8 … ed 13, ai 14) and ONE `fl_native_dispatch` `match` on the family (#70) | G48: a function with `mut` parameters is not a value (wolf-lang#917) |
| the diagnostic sink callback (`fl_diag_set_sink`) | `fl.DiagCtx.entries` read by the consumer, and an `echo` flag the CLI sets to write each rendered diagnostic to stderr as it is emitted (#70) | no mutable callback ABI (G48); the flag is a value |
| process-global caches (`stdre.c:69`'s `g_cache`) | a VALUE on the VM (`FlVm.re_cache`, the 64-entry LRU) (#70) | module state of a run-time value is E1010 (G27) |
| the module table's exports pointers (`FlModule.exports`) | `vm.mods` rows without a heap reference; each row's exports map rooted in `vm.modules` under the row index, read through `fl_module_exports` (#70) | a reference held outside the roots goes stale at a compaction |
| `vec_reserve(v, v->len + n)` before an append (C's `Vec` grows geometrically) | reserve once, to the final size, or not at all: `List.push` amortizes; never `reserve(len + n)` per append (#70: `fl.parse`'s `p_edges`, `ad4bf79`) | `List.reserve(n)` grows to exactly `n`, so a reserve per append reallocates and copies the whole list every time: quadratic. On `runtime/init.fl` (2,689 nodes) it cost about 745 page faults and memcpy at 41% of samples a parse; dropping it took `parse_only` from 10.15× to 1.05–1.20× of C with the interner change (`notes/yw07b-evidence/front/perf/parse-only-ab.txt`) |

## 2. Source directories

| sagitta `src/` | files | C lines | port | wolf unit(s) | what it needs beyond wolf-std |
|---|---|---|---|---|---|
| `src/*.c` (`main`, `args`, `flcli`, `syncli`, `tutor`) | 9 | 3,846 | #6 (`main`, `args`), **#70** (`flcli`'s non-interactive forms: FILE, `-e`, `-c`, `--dump-ast`, `--dump-bytecode`, `--list-natives`, `--help`, `--caps`, `--origin`, stdin as a script), **#88** (`flcli`'s prompt and `--selftest-fl-bug`: `src/flcli/repl.lu`, `repl_commands.lu`; the refusals retired), the highlighting port (`syncli`), the audits port (`tutor`) | `src/yew.lu`, `args` and `flcli` (`src/flcli/flcli.lu`, the VM's host: `fl` below `edit`), `syncli` (`src/syncli/`: list, compile, check with its embed report, and dump; the cache and the `--coverage` and `--embed` reports refuse by name) | — |
| `src/util/` | 31 | 3,572 | **#1** (arena, vec, strmap, intern, buf, sort), #6 (`log`, `xdg`, `base64`), the performance port (`prof`, `calib`, `memacct`), **#52** (`rss`: `YEW_PROF=1`'s checkpoints from `/proc/self`, which `mem.workspace50` reads), the AI port (`secret`; its name fragments pulled forward by #19 for the history suggestions), #6 (`runtime_asset`, `runtime_blob`) | `util` | `log`: `$XDG_STATE_HOME` and never fds 0–2 (fine); `memacct`: a resident-byte model wolf lacks (§5 G12; `rss` reads `/proc` on linux, and off linux answers 0 where C's macOS reads `ru_maxrss`, G12's) |
| `src/unicode/` | 21 | 12,534 | **#1** (`utf8`, `grapheme`, `width`, `tables`), **#7** (`coords`, `u16` — ported INTO `text`: `coords` reads the piece tree and the tree calls the grapheme index, a module cycle, E0303), **#16** (`wordbreak`, `tables_wb`; `case`, `tables_case` — the selection case commands, `sel_actions.c:665`, needed them first), **#19** (`category`, `tables_cat`: the generator's `--category`, byte-identical to sagitta's arrays) | `unicode` | none; the generator grew `--word-break` and `--case` (#16) and `--category` (#19) |
| `src/term/` | 10 | 4,910 | **#6** | `term` (aliasing `std.term`) | the fatal-signal restore (§5 G1); a wait over tty + signals + job pipes (G2) |
| `src/text/` | 21 | 11,688 | **#7** (with `unicode/coords`, `u16` and the cursor set's core from `edit/multicursor.c`) | `text` | `fsync` of a file and a directory (G3, met by name); `realpath` (G4, a walk); `xattr` (G5, #110); the clipboard's subprocess backends (G30, a STOP); an inherited descriptor as a handle (G26) |
| `src/edit/` | 80 | 31,689 | **#16** (`cmd`, `keymap`, `keys_default`/`keys_highlight` → `edit.keys`, `mode`, `dispatch`, `motion`, `word`, `block`, `indent`, `select`, `sel_actions`, `multicursor`'s editor half, `ed`, `loop`, `edit_cmds`, `file_cmds`, and `pairs` — sagitta 57.16's, ported here because `runtime/init.fl` sets `autopair`, `bind`/`option` only as far as `init.fl`'s `set` and `bind` rows reach, through `edit.config` and the literal reader `edit.fldata`), **#19** (`readline_cmds` — the prompt's and I mode's readline keys, sagitta has no `s57_21` design documents, `d52250b9`, `jumplist` with the change list's ring in `text.jumpring`, since the edit choke point records it, `search_cmds`, `shell`, `shell_cmds`, `job` and `shsession` as their SYNCHRONOUS half — `:!!`, `A-h`'s man, the environment table, the quoting — the async half, streaming, the filter, `:r !` and the session, refusing by name until `os_signal_wait_fds`, the named marks of `ed.c:1070-1100` as `edit.ed_marks`), **#34** (`pane_cmds`: every `ed.pane.*` command through the registry), #52 (`ws_cmds`), **#91** (`batch` with `batch_test` as `edit.batchtest` — a module file named `*_test.lu` is a test, not a member —, `flapi_cmds`, the full `bind`/`option`/`flconf`, `option_cmdline`'s interim retired; `src/fl/`'s editor half takes the `Ed` and is `edit.flapi`, `edit.flruntime`, `edit.fltxn`, `edit.flhandle`, `edit.motion_tab`, `edit.record`, `edit.flconf`, `edit.macrolib`), the LSP port (`lsp_cmds`, `shadow*`, `completion`), #114 (`prof_cmds`) | `edit` | process groups and the foreground terminal for `:!` (available since 0.2.31); `ICRNL`/`OPOST`/`ISTRIP` in the raw mode (G34) |
| `src/search/` | 16 | 7,491 | **#19** (`parse`, `compile`, `pike`, `dfa`, `literal`, `pack`, `regex`, `search` and `replace` → `search`, below `edit`; `overlay` and `searchui` take the `Ed` and are `edit.overlay`, `edit.searchui`) | `search` (aliasing `std.search`) | none; the port's regex is a `std.regex` candidate; a vectorized byte search (G42) |
| `src/ui/` | 74 | 46,140 | **#16** (`viewport`, `statusline`, `gutter`, `message`, `draw`, `win`: sagitta 15 is campaign 03's — corrected by #7 — and every one takes the `Ed` that `edit` calls them with, a cycle wolf refuses (E0303), so they are `src/edit/*.lu` with sagitta's names; plus the two interims the goldens need: `tabs`' single-tab strip, `edit.tabs`, and a narrow `:` from `cmdline`, `edit.cmdline`), **#34** (`layout` — the pane tree in cells, the ratio as C's float bits (G44) —, `region` in full, `glyphs`, `tabs` in full, `strip` — sagitta 23 §3's engine, corrected from #52 —, `groups`, `groupnav`, `grouppicker`, `groupfromdir`, the border and dim-inactive half of `draw`, and the mouse router's click-to-focus, border drag and strip press/release; every one takes the `Ed`, so `src/edit/*.lu` with sagitta's names), **#52** (`filter`, `picker`, `pickers`, `typejump`, the rest of `mouse` — one router at the pin's state —, `ctxmenu` and `ctxrows` with `mouse.c`'s `ed.ui.context_menu` as `edit.ctxcmd`; all take the `Ed`, so `src/edit/*.lu`), **#19** (`cmdline` in full as `edit.cmdline` with `cmdline_hist`, `cmdline_comp`, `cmdline_shell`, `cmdline_seams` and the interim `option_cmdline` — `:set NAME VALUE` over `Opts` until #91, `cmdhist`, `cmdparse`, `cmdedit` — `A-e`'s `*command-line*` tab over a narrow `ed.tab.close` —, `cmdcomp` with its `:!` half in `edit.cmdcomp_shell`, `compgen`, `compspec` — the 24 `runtime/completions/*.fl` copied verbatim, read by `edit.fldata` —, `comphelp`, `compfish`, `shctx`, `menu` — sagitta 18.5 §5's ranked list, `menu.h:4-13` — and a narrow `region`, the menu's rows only), yw11b1 (`complmenu`, sagitta 44's), **yw11b2** (`panel`, sagitta 47's, as `edit.panel`), **#91** (`macrobrowse` as `edit.macrobrowse` over THE picker's PICK_HOST_MACRO, and `statusline`'s REC chip) | `edit` (campaign 03's), `ui` (later) | none known |
| `src/ws/` | 28 | 10,820 | **#52** (`workspace`, `walk`, `gitignore`, the hand codec `fl_emit`/`fl_parse`/`fllit`/`state_lit` as the interim production path — its strings `List[byte]` —, and `state_emit`/`state_parse`/`state_save`, which take the `Ed` and are `edit.state_*`), **#19** (`fuzzy` with `finder.h`, pulled forward from sagitta 26 by sagitta 18.5 §1, `finder.h:5-7`: `ws.fuzzy`, the `ws` module's first file), **#91** (`state_fletch` as `edit.state_fletch`, the swap to Fletch data that retires the hand codec, and `trust*` with `flconf.c`, its only consumer, as `edit.trust` and `edit.trust_prompt`), the LSP port (`sym*`) | `ws` | `realpath` (G4); XDG dirs; non-UTF-8 entry names (G40: skipped by the walk and logged) |
| `src/fl/` | 61 | 26,269 | #65 (the 0.2.35 pin), **#70** (lex, parse, ast, compile, vm, value, gc, opcodes, diag, dump, data, module, std, stdstr, stdlist, stdmap, stdmath, stdfmt, stdio, stdre; pulled forward by #65: suggest, trace, origin's check half `origin.c:203-275`, flapi's descriptor table with its headless path, the prelude's editor natives and `stdai`'s headless `ai.backend` — `stdai.c` is sagitta 48's, campaign 10, not #91's), **#88** (repl, vmcheck, and the structured invariant report as `vmbug`), **#91** (flapi's editor-attached path, flconf, fleval, flhook, flruntime, fltxn, handle, record, macrolib, motion_tab, the rest of origin — the editor halves in `edit`, above —; the compiler's validated-globals mode `fl_compile_macro`, YEW-F-010, and the attached editor's motion-word check, `compile.c:664-745`, which the toy-VM changes had left as a named boundary) | `fl`, plus `flfix` (the shared unit fixture, `tests/unit/flfix.{h,c}`) | none: G6 closed by the toy VM; G51–G54 met |
| `src/syn/` | 14 | 13,064 | the highlighting port | `syn`, first stage: the compiler (`syn.data`, `syn.compiler*`), states and spans (`syn.state`, `syn.ids`, `syn.spans`), the matcher, its fast paths and the line interpreter (`syn.match`, `syn.fast`, `syn.engine*`, `syn.coverage`, `syn.firstbyte`), settling and the span cache (`syn.lines`, `syn.settle`, `syn.buffer_cache`), shared programs (`syn.pool`), the registry, detection and discovery (`syn.registry`, `syn.detect`, `syn.discovery`, generated `syn.builtin_data`); the editor's half (attach, splices, the tick, the draw, the badge, `ed.syn.*`) is `edit.syntax`; the definition cache (`defs.c`'s table codec), the structural provider (`synblock.c`), the Fortran scorer and the 41 other definitions are not yet ported | none known |
| `src/mod/lsp/` | 21 | 11,283 | **#111** (json, jsonrpc, client, sync, diag and lsp.c's boundary: the pure halves in `lsp` — `lsp.json`, `lsp.jsonrpc`, `lsp.client`, `lsp.sync` — and the halves that take the `Ed` in `edit` — `edit.lsp_client`, `edit.lsp_diag`, `edit.lsp`; the language by path only, `edit.syn_paths`, generated from the pin, until the syntax registry named it), **yw11b2** (features, rename, pickers, highlight: the parsers in `lsp.features`, the halves that take the `Ed` in `edit.lsp_features`, `edit.lsp_pickers`, `edit.lsp_highlight`, `edit.lsp_rename`; a request's record kept in its window, C's callbacks a kind matched in one place), yw11b1 (completion) | `lsp` | none met: sagitta's JSON is ported (its writer fixes the wire bytes), not `std.json`; incremental `didChange` is logged at the text choke point and replayed into the document |
| `src/mod/ai/` | 37 | 12,093 | the AI port | `ai` | an HTTP/1.1 client over `std.net` (the port's own; a std candidate, G9) |
| `src/mod/git/` | 19 | 15,680 | **#120** (sagitta 51's layer: `git.c`'s probe, verbs, environment, detection, cache and taxonomy as `edit.git`, `porcelain.c`'s status grammar and `fusstree.c` as the pure `git` module, sagitta 52's F mode: `fussmode.c` as `edit.fussmode`, `edit.fusscmds`, `edit.fussdraw`, pulled forward: the statusline's git badge, the editor clock anchor, `ws/symwalk.c`'s discovery notice, the diff viewer opens #112's `edit.panel`), the git editor port (sagitta 53: hunks, blame, the diff view, the cat-file batch, the editor runtime) | `git` (pure), `edit` | G59 (no byte argv: a non-UTF-8 path cannot reach git), G60 (no pty opener: the handover's terminal legs), G61 (the process-relative clock), G62 (a field read loads the whole `Ed`: `ed.git` and `ed.fuss` boxed) |
| `src/mod/plug/` | 13 | 7,030 | the plugins port | `plug` | none known |
| `src/mod/mods.c` | 2 | 81 | #6 | `util.base` (`MODULES_LINE`) | the port is always the full build: `MODULES=""` is a sagitta build shape, not a port shape (a ruling if a `minimal` wolf yew is ever wanted) |

Other trees:

| sagitta | port |
|---|---|
| `ucd/16.0.0/` (10 files), `ucd/LICENSE`, `ucd/MANIFEST` | copied verbatim (#1); the generator reads them; `ucd/MANIFEST` is checked by `shasum -c` |
| `runtime/` (`init.fl`, 48 `syntax/*.fl`, 2 themes, tutor, presets, completions) | Fletch stays Fletch: the files are copied verbatim by the change that first needs them and never edited. **#16** needed `init.fl` and the two themes first (every editor frame paints in `quiver-dark` with `init.fl`'s keys and options): copied verbatim, embedded by `tools/gen-runtime` as `edit.runtime_blob` (the last resort after `$YEW_RUNTIME_DIR`, an identical install prefix and `./runtime`, since #97 a readable prefix with different `init.fl` bytes selects only the embedded runtime), checked against the pin by `tools/check-runtime`, and read by `edit.fldata`'s literal reader until Fletch; the highlighting port syntax; the audits port tutor |
| `tests/unit/` (319 files) | ported one for one, per directory, by the change that ports the directory (`src/<dir>/<unit>_test.lu`) |
| `tests/pty/` (552 goldens, the runner, the VT, `demo_paint`) | the runner and goldens are the oracle's, run by `tools/goldens`; `demo_paint` is ported by #6 (M-YW1) |
| `tests/script/` (94 `.fl`), `tests/fletch/` (20 `.fl`), `tests/syn/` (432 `.spans`), `tests/roundtrip/`, `tests/torture/` | the oracle's, run by `tools/goldens`; the script suite's 69 owned files are #91's gate by name (`tools/scripts-yw09.txt`); roundtrip is in-process in sagitta, so the port's own runner is `src/edit_record_roundtrip.lu` (#91), its report held to C's runner by `tools/run-roundtrip` |
| `tests/fuzz/` (50 targets), `tests/perf/` (48 harnesses), `tests/size/`, `tests/audit/` | ported by the change that ports the target (wolf has no `fuzz` verb: a bounded seeded driver, as `tools/perf-unicode` is a bounded harness) |
| `scripts/` (ban greps, checkers, generators) | the port's `tools/`; the bans that matter in wolf are the compiler's (`--deny-warnings`) |
| `docs/manual/`, `docs/man/` | the audits port |

## 3. sagitta's design documents

All 95, by campaign; the port column gives the port's order (the
outside index's table, corrected: sagitta 18.5 and
the `s57_*` sequence are placed with their consumers).

| campaign | sagitta documents | port | gate |
|---|---|---|---|
| 00 scaffolding | 00, 01, 02 | **#1** | M-YW0: util and unicode unit suites green on three hosts; the tables identical to sagitta's |
| 01 terminal | 03, 04, 05, 06 | **#6** | M-YW1 first paint: `demo_paint` through the stack; every campaign-01 PTY golden green in four profiles |
| 02 text engine | 07, 08, 09, 10, 11, 12 | #7 | M-YW2: `make torture`'s save-boundary and SIGKILL campaigns against the wolf binary |
| 03 modal core | 13, 14, 15, 16, 17 | #16 | M-YW3: campaign 03's PTY and script goldens |
| 04 execute and search | 18, 18.5, 19, 20, 21; 57.17, 57.18, 57.23–57.32 (the `:` prompt, its readline keys and `:!` completion; the insert keys placed by #16) | #19 | M-YW4: the regex corpus and the `:!` goldens |
| 05 UI and workspace | 22, 23, 24, 25, 26, 27; 57.5–57.16, 57.20, 57.22, 56.5 (the field repairs) | #34 (sagitta 22–24, sagitta 57.8), **#52** (sagitta 25–27, sagitta 56.5 §1 and §6, sagitta 57.11, sagitta 57.12, and sagitta 57.13–57.15 and sagitta 57.22 after sagitta 27's router); **Decided**: #120 takes sagitta 56.5 §2–§4 and §7, sagitta 57.5, sagitta 57.6 §2–§3 and sagitta 57.7 (the FUSS drawer: `fuss_drawer_*` 6, `startup_directory_workspace`, `test_fussdrawer` 27, `test_fussexpand` 7), the LSP port sagitta 56.5 §5 (`test_shadow_layout` 10) and sagitta 57.6 §1's LSP and symbol-index halves, the highlighting port sagitta 57.6's syntax half and sagitta 57.9's two goldens (`wolf.fl`'s colours); sagitta 57.9's and sagitta 57.10's C is in files #16 and #34 ported; sagitta 57.20 has no C at the pin; sagitta 57.16's auto-pairing landed early in #16 (`edit.pairs`: `init.fl` turns it on, so every campaign-03 bracket goes through it) | M-YW5 as #52 shapes it: the 81 reachable goldens by name and the automated twins of sagitta 42 §10's boxes (#52's gate: CI's `goldens, campaign 05's workspace, finder and mouse` and `M-YW5's trials` steps; the field gate stays manual, after the highlighting port and #91); M-YW-PAX1 |
| 06 Fletch core | 28, 29, 30, 31, 32, 33 | #65 (the 0.2.35 pin), **#70** (sagitta 28–31, and from sagitta 32 §1, §6–§7 the non-interactive `yew fl`, the trace and the suggestions), #88 (sagitta 32 §2–§5 and §8–§9: the prompt, the fuzzer, the bug report; sagitta 33's ledger, bench gates and M-YW6's last two artifacts) | M-YW6: the Fletch conformance and GC-stress runs (#70: the 39 units by name, stressed and twice, and smoke.sh's two hello-world rows); the prompt's golden and the coverage gate (#88) |
| 07 Fletch in the editor | 34, 35, 36, 37, 38 | #91 | M-YW7: round-trip and batch |
| 08 highlighting | 39, 40, 41, 41.5, 42, 42.5 | the highlighting port | M-YW8: all 432 syntax goldens; M-YW-PAX2 |
| 09 completion and LSP | 43, 44, 45, 46, 47 | the LSP port | M-YW9 |
| 10 AI | 48, 49, 49.5, 50 | the AI port | M-YW10 |
| 11 FUSS / git | 51, 52, 53 | **#120** (sagitta 51, sagitta 52, sagitta 53's code only where sagitta 52 calls it), the git editor port (sagitta 53) | M-YW11: #120's ten FUSS goldens by name (CI's `goldens, campaign 11's FUSS drawer and F mode` step), the 24 that wait on the highlighting port recorded; the git editor port's 23 |
| 12 plugins | 54, 55, 55.5 | the plugins port | M-YW12 |
| 13 performance | 56, 57, 57-allocation-audit, 57-closeout | the performance port | M-YW13: every gate within 2x |
| 14 audits and release | 58, 59, 60 | the audits port | M-YW14; M-YW-PAX3 |

## 4. What #1 measured

C yew at the pin, gcc 16.2.1, the Linux build host (16 cpus, load < 1.5): `make
test-unit` 3,047 tests, 73,852,037 assertions, 0 failures, 2 skipped,
113 s; `make test-pty` 552 cases, every one `ok`, 758 s; `make
test-script` 93 tests, 951 assertions, 0 failures, 1 skipped;
`make test-fletch` green; `make test-syn-assets` 432 goldens ok;
`make torture`'s batch, live and tty-restore lanes green (32 signal/
moment trials) and its git-hunk lane red at fixture setup
(`git_hunk_kill9: fixture setup failed`, a host condition, not the
oracle's verdict). Fourteen PTY cases of sagitta's own depend on the
checkout path's length (`notes/yw00-the-map.md` §2): green in a short
tree, red under `target/oracle/`. clang 23.1.1 refuses
the tree under `-Werror` (`tests/unit/harness.c:454`
`-Wunused-but-set-global`), a sagitta issue for its owner; CI's
clang 18 and Apple clang build it.

The port on the Linux build host: `wolf test` 11 files green on the checked machine
and natively (`tools/check-test`, `--native`); the grapheme conformance
run 1093/1093; `tools/check-tables` identical to sagitta's arrays
(stage1 1,536, stage2 190 blocks, 41 palette records, 10 high ranges);
`tools/run-fuzz-unicode`: 200,000 mutations at seed 1 (and 2) hold the
nine invariants, the same seed gives the same hash, and the exhaustive
three-byte space round-trips (`notes/yw00-evidence/fuzz-unicode.txt`).

Performance, release tier, under `taskset -c 0-3`
(`tools/run-perf-unicode`, `notes/yw00-evidence/perf-unicode.txt`),
wolf/C: segment + width over 1 MiB of ASCII **1.80** (C 3,333 us,
wolf 6,000 us), CJK **1.47** (14,917 / 22,000), emoji **1.73** (8,646 /
14,968); unpinned 1.45 / 1.31 / 1.38. Cold start of `--version` over
100 runs under the pin: C 3,271 us, the port 2,739 us (**0.84**). No
2x gate crossed; the ratchet's first candidate is the ASCII fast path
(`notes/yw00-the-map.md` §3).

**#6 (the terminal, 2026-10-19; `notes/yw01-the-terminal.md` §4).**
Every campaign-01 PTY case green by name against the port's
`demo_paint` on the release tier (sixteen `probe_`/`paint_`/`restore_`/
`input_keys_` cases and `osc52_reply`; `version` and `help` against the
port's binary); the restore proven by `restore_quit`, `restore_crash`,
`restore_bus`, `restore_abrt`, `restore_suspend`. The 2× gate
(`tools/run-perf-latency --cpus 0-3`, C first, the port, C again):
cold start → first paint **1.51** (C 4,620 us, wolf 6,973 us), keypress
→ paint over the `damage` scene **1.03** (7.5 / 7.7 us); the unit ratios
`input_chunking_independence` **0.91**, `render_resize_repaint_is_
deterministic` **1.20** (whole process, release tier vs `unit_tests
--filter`). `Cell` 104 bytes against C's 20. `wolf test src` 19 files
on the checked machine, 0 failed; native every suite green.

## 5. The gaps

Each: what the port needs, which campaign, what wolf has at 0.2.32
(read from `spec/prelude.json` at `72de141f` and the probes), the
witness, and where it is filed — LISTED here, and filed
separately. Status `design`
means a decision is asked, `bug` means a defect with a witness,
`gap` means an absent surface with a proposed shape.

| # | gap | needed by | at 0.2.32 | witness | file to |
|---|---|---|---|---|---|
| G1 | **the terminal restore on a fatal signal.** sagitta restores the terminal from `SIGSEGV`/`SIGBUS`/`SIGABRT`/`SIGTERM` handlers and an `atexit` (sagitta 03 §4). wolf runs no code in a handler (`[os.signal.model]`) and the runtime restores nothing (`[os.term.mode]`). | #6, invariant 6 | `TERMINATE`/`RELOAD`/`QUIT` are listenable: the program restores itself. The fatal three are the runtime's own: a wolf program reaches `SIGABRT` only through a trap (`wolf-trap: <kind>`, exit 134), `SIGSEGV` only through the stack guard, never through its own code. No hook runs on a trap. | `notes/yw00-evidence/witness/trap-leaves-raw.lu`: raw mode, then a `bounds` trap; the shell's `stty` after is raw | wolf-lang (design; ruling R1 in §6 — **#93 R1: interim B**, realised at #6 as the guard sibling of sagitta `tty.c:243-349`: `os_exe() --guard`, a pipe at fd 3, the restore on EOF; wolf-lang#794 stands for the runtime's own restore. Its limit: sagitta's harness checks the restore at the reap, one shot, and the guard writes after the death — Linux wins that race, macOS lost it once for `restore_crash` (yew run 39346772578), so a self-raised fatal restores in-process first (`term.tty_fatal`, as C's handler); an outside SIGBUS/SIGABRT still depends on the guard's timing, and macOS lost that race for `restore_bus` (run 39350728011): CI records those two on macOS as an advisory until #794, as #6 decided); **#34, at 0.2.34**: `os_term_restore_at_exit` is registered (`3f35e72`) and restores on a trap, `os_exit`, `os_exit_signal` and a return from `main`, never on an outside signal (`notes/yw05-evidence/wait/witness/restore-at-exit/`), so the guard sibling stays for an outside `SIGSEGV`/`SIGBUS`/`SIGKILL`; the editor listens for `ABORT` and restores before that death in process, as C's handler table (`ccfddaa`), so `restore_abrt` is gated on macOS again; `restore_bus`, `notepad_restore_segv` and `notepad_restore_kill` stay macOS advisories |
| G2 | **a wait over the tty, the signal pipe and job pipes.** sagitta's loop is one `poll(2)` over the tty, a self-pipe and per-job pipes with a timer as the timeout (`01-architecture.md`). | #6 (tty + signals), #19 (jobs), the LSP port (LSP pipes) | `os_signal_wait_fd(fd, set)`: ONE descriptor and the signal set, no deadline; `net_wait` is the socket reactor and takes net handles; `os_wait_poll` polls children. No wait over N fs descriptors, no timeout on the signal wait. | the prelude's signatures (no program can be written) | wolf-lang (gap: `os_signal_wait_fds(fds: List[int], set, deadline_ms) -> (int, int)`, the ready descriptor or the meaning, `[os.signal.wait.fd]`'s shape widened; the timer is yew's own heap) — **filed as wolf-lang#795**; the `VTIME` polling interim (#93 R2) is in `term.tty`; **#19** found its 100 ms granularity reordering events — a lone ESC followed by a key 25–100 ms later decoded as Alt-key, so sagitta's live-editor kill9 lane typed `:ed.quit_force` into the buffer, and `s21_search_word_under_cursor`'s 16 ms timer fired at ~211 ms — and refined it: the deadline's turn runs before bytes a tick read returns after it (`3375b51`), and a deadline under a tick waits finely, polled each ms (`57f47dd`, `620817e`); every mode switch of the interim is a `tcsetattr(TCSADRAIN)`, which on macOS can wait on output sagitta's harness does not read while it writes a burst, so `notepad_burst_keys`/`_paste` are an announced advisory there until the bump; the job half's red goldens and SKIPs (`notes/yw04-execute-and-search.md` §4) are this gap's; **Retired by #34 at 0.2.34** (`1ebff08`): one `os_signal_wait_fds` over the tty, the jobs' descriptors and the signal set with the timer heap's deadline; the tick, the drain, the fine wait and the deadline-first turn are gone with every termios switch in the wait, the burst pair is gated on macOS again (yew#28), and the job half is green (campaign 04 104/104); **#111** (the LSP pipes) adds no wait: the framed sink's descriptors join the same `os_signal_wait_fds`, its stdin by write readiness (bit 62) while a frame is queued, and the server's RPC deadline joins the timer heap's (`job_deadline`) |
| G3 | **`fsync` of a file and of a directory; create-exclusive; rename-without-replace.** The atomic save (sagitta 08): write a temp in the same directory, `fsync`, `rename`, `fsync` the directory; the journal appends and syncs. | #7 | no `fs_sync`/`fs_fsync` in the prelude; `fs_rename` replaces (wolf-lang#706 asked for no-replace); `fs_create_private` is the one `O_EXCL` shape. | the prelude (no name); `fs_write_bytes` then a kernel crash cannot be witnessed in CI, only the absent call. **#7 met it by name**: the save and the journal call `no_sync_g3`/`no_sync_dir_g3`, which sync nothing; sagitta's fault shim logs C's save as `write, fsync-file, fchown, close, rename, fsync-dir, …` and the port's as `write, fchown, close, rename, close` (`notes/yw02-evidence/g3/`); the kill9 driver is green through every sweep and red at the one lane that needs a directory fsync to fail, and the replica's 500 SIGKILLs never corrupt | **wolf-lang#796**; wolf-lang#804's `fs_sync`/`fs_sync_dir` merged at `808ce11a`, unreleased at #7's end — the pin that has them turns `save_fault_shim_contract` and the replica's determinism order green; **Retired by #34 at 0.2.34** (`452128f`): `fs_sync`/`fs_sync_dir` at C's sites; every acceptance deleted |
| G4 | **`realpath`.** Workspace identity is the realpath's hash (`00-decisions.md`, Workspace state). | #52 | no `fs_realpath`/`fs_canonical`; boreutils walks a path a component at a time with `fs_read_link` (`src/bore/paths.lu`), which is a port-side answer for most paths but not `..` across symlinks. | the prelude (no name); **#7 needed it first** (the journal and the backup are keyed by the realpath's hash) and walks it (`text.file_realpath`) | **wolf-lang#797**; wolf-lang#804's `fs_realpath` unreleased at #7's end; **Retired by #34 at 0.2.34** (`f249cbb`): `text.file_realpath` is `fs_realpath` |
| G5 | **`xattr`** (one use, the cloud-storage save preset, sagitta 55). | the plugins port | none; `fs_stat`'s twenty words carry no attribute (wolf-lang#685). | the prelude | wolf-lang (#685 covers it; a `fs_xattr_get/set` pair) |
| G6 | **a GC for Fletch in wolf's memory model.** sagitta: a mark-sweep over tagged values with explicit roots, collections at opcode boundaries. wolf has no raw pointers and frees regions wholesale. | #65 | the shapes: (a) an arena of tagged values in one `List[FlValue]` with indices for references and a mark bit, sweep compacting into a fresh list with an index remap (regions and indices, no pointers); (b) a wolf-managed graph with `shared`/`weak` (ruled out: Fletch values are cyclic and `shared` must be acyclic, E1006). | a toy VM measured on both shapes is #65's first week; (a) is the recommendation | nothing to file: a design choice inside the port (ruling R3 asks for the shape to be fixed before #65)  **#70:** CLOSED by deliverable 2: the toy VM (`notes/yw07-evidence/toyvm/`) held memory flat over 100,000 collections, collected the cycle, kept the eight roots and trapped the planted stale index; shape (b) refused by E1006 (`toyvm/shared-cycle/`); adopted: the real heap is `fl.FlGc` (§1). |
| G7 | **the checked machine as ASan/UBSan/valgrind.** sagitta's CI has gcc, clang, ASan/UBSan, valgrind and a determinism lane. | every change | `wolf test` runs a test's `main` on the checked machine (`wolf_mem::ubcheck`): every allocation modelled, every UB row an E1401 — that is ASan + UBSan + valgrind's definite-leak check for wolf code, with a step budget. The native run (`tools/check-test --native`) is the determinism twin. What it cannot stand in for: a C library's bugs (none linked), and a budget past which a test is `unsupported`, not `ok` (`notes/yw00-the-map.md` §4: the 3 MiB arena test). | `tools/check-test` on the port: 11 files `ok` on the checked machine | nothing to file |
| G8 | **a sub-millisecond clock.** Every perf gate is nanoseconds (`budgets.txt`); the port's harness needs `CLOCK_MONOTONIC` at ns. | #6's gates, every change's ratio | `clock_ms`, `time_now_ms`, `time_unix_ms` — milliseconds. `tools/perf-unicode` batches 32 scans a round to measure. | `notes/yw00-evidence/witness/clock-ms.lu`: two `clock_ms` reads around a 100 us loop answer the same value | wolf-lang (gap: `clock_ns()`); wolf-std (`time.now` at ns) |
| G9 | **an HTTP/1.1 client** (localhost only; TLS through curl). | the AI port | `std.net` has sockets and lobo's server-side; no client. The port writes its own over `net_connect`, a std candidate. | — | wolf-std (candidate, not a gap) |
| G10 | **`wolf test` discovers `test_*` only in a package's alphabetically first file.** | every change's tests | `ubcheck::discover_tests` reads `pkg.files[0]` (`crates/wolf_mem/src/ubcheck.rs:2356-2374` at `72de141f`): `src/util/arena_test.lu` had its `test_*` run one by one, `src/util/buf_test.lu` beside it fell back to `main`. | `notes/yw00-evidence/witness/test-discovery/` (two files, one `wolf test` run) | wolf-lang (bug) |
| G11 | **no bitwise not.** `~x` is not wolf syntax (E0107). | every bit-field unit | `x - (x & m)` clears bits; `x ^ m` flips them. Grammar has `&`, `\|`, `^`, `<<`, `>>`. | `notes/yw00-evidence/witness/bitnot.lu` | wolf-lang (gap or spec note: `~`, or a `bits.not`)  **#65 adoption:** 0.2.35 / wolf-lang#824 clarifies integer `!x` (not `~x`); release adopted in `7a9ae6e`. Existing explicit mask expressions remain; no new port-wide rewrite is claimed.  **#88 correction (yew#12):** the premise was wrong: integer `!` is the complement at its own width since v0.2.26 (spec `[type.int.not]`). Every `x - (x & m)` in shipping source is now `x & !m`, as C's `x & ~m` (twenty sites in eleven files, `2a290fc`..`cda7f43`, layout `d703f73`); `src/edit_ctxrows_test.lu`'s setup line stays (no unit case edited). Nothing to file. |
| G12 | **a resident-byte model per structure** (`memacct.h`: `arena_resident_bytes`, `strmap_insert_cost`), the symbol index's memory cap. | the LSP port | `region_bytes(r)` is a region's ledger, per tier; no per-value cost. The cap can be charged by the region holding the index. | — | nothing yet; the LSP port decides |
| G13 | **`==` on a `List`** is refused (`no Eq for these this edition`). | tests, buffers | element-wise loops (`same_bytes`). The conservatism ledger, known. | the generator's `--check` needed its own compare | nothing new to file |
| G14 | **a `match` arm cannot assign** (E0208): `0 => d.x = v` | the decoder's state | if-chains (`unicode.utf8.pend_set`). | — | a spec question (grammar), not a bug |
| G15 | **module state of a `List`** is refused (`[mem.static.3]`); only integers, `byte`, `bool`, floats and `str`. | every table | `str` constants of 7-bit digits (§1). The design is sound (static data only); the port's encoding is the cost: 2 chars an entry, 113 KB of source for the trie. | probe c1 | nothing to file (design); a `const` `List[byte]` of literal bytes would be the natural ask if one is wanted |
| G16 | **Linux aarch64 builds no tier** (wolf-lang#614). | CI's third host | asserted by name in CI, as pelt. | — | wolf-lang#614 (open) |
| G19 | **a module-level function used as a function value is refused once its module has more than one file** ("cannot compile this yet — a vtable slot `@term.env_getv.fv` outside this object's subset"). | #6 | the conservatism ledger. A closure over the function (`fn(k: str) env_getv(k)`) built on the native tier; see G20 for the release tier. The port passes no function values across modules: the environment is a VALUE, `term.Env` (`env_process()`, `env_of(table)`), as every `getenv`-injected API of sagitta's. | yew `7acaa89` (red by name, green as a closure) | wolf-lang (ledger row)  **#65 adoption:** RETIRED at 0.2.35 / wolf-lang#823: environment function values `05fd414`, shared cursor sort `4c6462c`, undo clocks `f10e937`. Mutable registries are a separate OPEN gap, G48 / wolf-lang#917. |
| G20 | **the release tier refuses a closure made in one object and called in another** ("a vtable slot `@main.cls0` outside this object's subset"), and the inliner moves a closure's making across the partition (a one-line `term.render_new_env` inlined into `main`, refused as `@term.render_new_env.cls0`). | #6, every change with a callback | native tier green; single file green; a closure made and called inside one module green (witnesses d, f, g); the entry's closure into a module red (e); the inlined twin red (the demo). The port's answer is G19's: values, not function values, across modules. | the port's `cls/{a..g}` witnesses on the Linux build host, `--codegen-report` of the demo (`notes/yw01-the-terminal.md`, Issues) | wolf-lang (bug: the partition must export or not inline a closure's slot)  **#65 adoption:** RETIRED at 0.2.35 / wolf-lang#823: shared stable state/fuzz sort `c96f823`, environment `05fd414`, clocks `f10e937`; the twin prints `[1 2 3 3 11 22]` on release, while 0.2.34 refuses it (evidence `b78fd68`). G47/G48 remain separate. |
| G21 | **`clock_ms()` inside a function of a multi-module program on the release tier** is "calls outside the resolved surface" (the span is the call); `time_now_ms()` in the same place builds. | #6's demo | — | the demo at yew `4e6e65e`'s parent | wolf-lang (ledger row to name) |
| G22 | **`wolf fmt` is not a fixed point** on `src/term_render_test.lu`: the second pass changes the first's output, the third nothing. | every change's `check-fmt` | run it twice. | the file at the head, `wolf fmt` twice | wolf-lang (bug)  **#65 adoption:** Upstream fixed by wolf-lang#825, adopted in `7a9ae6e`; two test files canonicalized in `35e21b9`, closeout format check passes. No port-local second-pass workaround added. |
| G23 | **`os_exe()` under `wolf test` is `wolf`**: a self-re-executing test (sagitta's child-role tests: the exit-4 bug scenarios) spawns the compiler on the checked machine; `wolf test` takes no `--nocapture`. | every change with a child-role test | hand-shake first (`--self-check` exits 7), skip LOUDLY on both streams, cover the scenarios in the native run (`tools/check-test --native`). | `src/term_render_test.lu`, `src/util_log_test.lu` | wolf-lang (a child-role facility for `wolf test`)  **#65 adoption:** Guard workaround RETIRED in `3b519e4` and the undo fixture in `f10e937`. `wolf test` now refuses self-exec by name and runs those files natively; strict checked case 12 records unsupported, never a false checked pass. Direct conform-run does not acquire the test runner behavior.  **#110 (yew#90):** the comphelp fixture names itself by `argv[0]` (`env_arg0`, 0.2.36), as C's does: `os_exe()` keeps a symlinked directory of the exec'd path on macOS and is the physical path on Linux. |
| G18 | **a `mut` parameter inside a `region` block is E1010** ("still holds a value allocated in region … when the region is freed"), whatever the struct holds — a scalar-only RNG state too. | every per-turn scratch loop | the conservatism ledger: the analysis does not see that nothing of the region's reaches the struct. Thread the state functionally (`tools/fuzz-unicode/main.lu`: every mutator answers the next RNG state) or keep the loop's scratch out of a region. | `tools/fuzz-unicode/main.lu`'s header; the refused form is in the port's log (`notes/yw00-the-map.md` §4) | wolf-lang (precision of the region analysis; a bug if the spec says a scalar struct may be written)  **#65 adoption:** 0.2.35 / wolf-lang#824 removes the scalar-only region refusal (`7a9ae6e`); tab-frame scratch is adopted in `b581b2d`. Storage-bearing ownership is not generally cleared: G50 / wolf-lang#919 remains open. |
| G17 | **a native `wolf test` harness**: today `test_*` fns run on the checked machine only and `main`-shaped files run natively only as a fallback (`test_cmd.rs:645-665`). | every change | `tools/check-test --native` builds and runs each test file. | — | wolf-lang (known: "the native multi-test harness lands", `test_cmd.rs:61-65`) |
| G24 | **a `distinct int` is not `Copy`**: `a as int` moves `a`, a second read is E1001, and nothing opts it in (no `Copy` trait, E0301). | #7's coordinates, every typed id | `distinct` at function boundaries only, `int` fields (§1); `copy a` at a read also works | `notes/yw02-evidence/witness/distinct-copy` | wolf-lang (design: an opt-in, or `distinct` of a Copy type is Copy)  **#65 adoption:** Upstream resolved by wolf-lang#824 at `7a9ae6e`: an adapter of a Copy scalar is Copy. Existing integer fields/explicit copies are retained; wholesale coordinate-representation conversion is not part of this cut. |
| G25 | **a module `const` of `wrapping[u64]` is "not static data"** ([mem.static.3], exit 4), an integer literal included. | #7's hash primes, every hash | zero-argument functions | `witness/wrapping-const`, `wrapping-const-unreached` | wolf-lang (ledger row or bug: a literal is static data)  **#65 adoption:** Upstream resolved by wolf-lang#824 at `7a9ae6e`: wrapping module state is static data. Existing zero-argument prime functions remain; their source conversion is not claimed. |
| G26 | **an inherited descriptor ≥ 3 is not an fs handle**: `fs_write_chunk(5, …)` answers `io`. | #7's torture child (`YEW_TORTURE_READY_FD`), every inherited pipe | reopen `/dev/fd/N` (Linux, macOS) | `witness/inherited-fd` | wolf-lang (gap: adopt an inherited descriptor)  **#65 adoption:** RETIRED in `45061a5`: the torture ready descriptor is adopted with `fs_adopt`, not reopened through /dev/fd. **#91:** the script runner's result descriptor (`YEW_SCRIPT_RESULT_FD`, `batch_test.c:756-764`) is adopted the same way (`5818270`); before it every pinned script exited 2. |
| G27 | **module state of a run-time value is E1010**: a process-wide registry of strings cannot be a module `var`. | #7 (the journal owner list), #16 (`Ed`) | a value threaded through its owner (§1) | `witness/module-str` | nothing to file (design); the idiom row is the answer |
| G28 | **E1004 refuses `m.s = copy g(mut t)`** where `g` answers a struct of scalars: "a value from `t`'s region into `m`'s", the `copy` notwithstanding. | #7's file metadata snapshot | build a fresh literal of the scalar fields | `witness/region-copy` | wolf-lang (precision of the region analysis)  **#65 adoption:** Upstream scalar-only region precision shipped in wolf-lang#824 (`7a9ae6e`); descriptor metadata adoption is `5801186`. Existing fresh scalar literals are retained, not represented as a new witness of every former refusal. |
| G29 | **`wolf test` runs a refused `main` natively and says `ok`**: past the checked machine's 20M-step budget (`wolf_mem/src/ubcheck.rs:228`) a file falls back to one native run (`test_cmd.rs:648-669`), visible only as `detail: "exit(0) [native]"` in `--json`. | every change's checked-machine claim | read `--json`; run the fallback files case by case on the checked machine (#7's note §4) | `wolf test --json src` on #7's head: 10 of 20 `text_*` files `[native]`; at #19's head the per-case runs are in each fork's evidence (`notes/yw04-evidence/*/percase*`) | wolf-lang (print the fallback in the human output; count it in the summary)  **#65 adoption:** Reporting workaround RETIRED in `3b519e4`: --nocapture plus explicit --no-native-fallback support and strict JSON adapter. Closeout: 135 passing files, 73 native fallback, 0 failed; 448 individual checked cases over 24 files with named allowances. Budget exhaustion is never a SKIP. |
| G30 | **no non-blocking pipe write and no write-readiness wait**; no `os_fork` at 0.2.33. | #7's clipboard writer (C forks twice and writes non-blocking so a tool that never reads cannot block the loop) | a STOP: the port exits 4 naming the gap; OSC 52 is unaffected | `notes/yw02-evidence/witness/clip-pipe-write-blocks` (a 1 MiB write to an unread pipe never returns), `clip-no-fork` (`os_fork`: E0301); the reader: `clip-wait-no-deadline`, `clip-no-wait-fds`; #19: the prompt's Shift-selection copy reaches the writer's STOP (`s57_29_prompt_select_and_copy`, exit 4) and its paste the reader's refusal, the region filter's interleaved write (wolf-lang#818) | wolf-lang (gap: `O_NONBLOCK` on a pipe end with EAGAIN as a row, and a write-ready wait, #818); `os_fork` is 0.2.34's; **#34, at 0.2.34**: `os_fork` serves the writer and the reader as C's (`c2535bf`) and a job's stdin beyond the inline size through a forked writer child (`job_fork_writer`, the region filter's write side); the non-blocking write itself (#818) is still absent and no longer needed  **#65 adoption:** Non-blocking writer half RETIRED in `3256c7c`: parent-owned data fd, `fs_set_nonblock`, `fs_write_some`, bit-62 write readiness and deadline. C fakeclip hang regression verifies an unread pipe cannot stall the editor; CI helper coverage `2e77b34`. |
| G31 | **no host OS/arch query** (comptime or run time). | #7's clipboard (pbcopy is a macOS-arm64 compile-time choice in C) | PATH alone, said in `text.clipboard`'s header (a Linux PATH with a `pbcopy` differs from C) | `witness/host-os` (`os_name`: E0301; none in the prelude) | wolf-lang (gap)  **#65 adoption:** RETIRED in `45061a5`: automatic pbcopy requires macOS/aarch64; forced override is preserved. A private fake pbcopy on Linux verifies the distinction. |
| G33 | **a `List` that replaces a field of a long-lived value is held until the value's region ends** — no per-object free, so a rebuild-and-swap that C does with malloc/free leaks the old storage. | #7 (the grapheme index: 670 KB per edit of a 1 MiB buffer), #16 (`Ed` lives for the session) | rebuild into a spare pair and swap, or edit in place (`pop`, element writes); `std.list.clear`/`truncate` themselves allocate a new list | `src/text_coords_test.lu`'s `t_port_coords_index_edits_reuse_storage` (red at #7 `02806d4`'s parent); #16: the editor keeps ~630 B a line move and ~340 B a typed key (a turn's temporaries live in the loop's region; a per-turn `region` is E1010, `notes/yw03-evidence/witness/turn-region/`); **#19**: a `:` keystroke keeps ~210 KB to the session's end against C's 0.3–0.5 KB — ~182 KB of it the full repaint C's refilter asks for on every key (`cmdline.c:923-965`), ~30 KB the prompt's own (`notes/yw04-evidence/prompt/ptymem.txt`); the completion rebuild cut from 1.9 MB to 386 KB a key by `copy region` (`notes/yw04-evidence/comp/`) | wolf-lang (design note for the guide; a reclaiming assignment or a storage-reusing `clear`) |
| G32 | **the fs rows C yew uses and 0.2.33 lacks**: `access(2)`, `O_NOFOLLOW`, an advisory lock, a handle's dev/ino (`fs_fstat` answers three words), `mkfifo`. | #7 (save, journal, clipboard, the serial test's FIFO) | each worked around by name (mode bits against uid/gids for `access`; `lstat` before open; the `mkfifo` utility) | the prelude (no name) | wolf-lang (one gap issue listing them)  **#65 adoption:** PARTIAL: `5801186` adopts access, no-follow opens and descriptor identity; `c8446b4` creates FIFOs directly. Write-only-existing-file open semantics and POSIX record locking remain open. #264 uses a separate advisory `flock` on a journal owner file, not a POSIX record lock. It coordinates current yew processes only. On release the holder removes its name while still locked, then closes the handle. After locking, a new opener checks the named device and inode against its own handle and retries if the old name disappeared. A crash leaves at most an unlocked owner file per active journal. A PID written after locking is a hint only. |
| G34 | **the raw mode cannot clear `ICRNL`, `OPOST` or `ISTRIP`**: `[os.term.mode]` reaches five termios bits (`ICANON`, `ECHO`, `ISIG`, `IXON`, `IEXTEN`) and `VMIN`/`VTIME`; C yew's raw mode clears the `cfmakeraw(3)` set (`tty.c:521-543`). With `ICRNL` set the kernel turns the CR a legacy terminal sends for Enter into LF, so Enter reads as `C-j`; kitty's `\x1b[>21u` (`input.c:58`) leaves Enter, Tab and Backspace as legacy bytes, so this is every terminal's Enter, not only a legacy one's. | #6 (measured, not needed: campaign 01 presses no Enter), **#16** (Enter accepts `:` and is I mode's newline; sagitta's `perf_latency` quits with `:q!\r`) | the interim: while the port's raw mode is in force (`term.tty_icrnl_stuck`) the decoder reads a legacy LF as Enter (`term.input_set_lf_enter`); a raw `C-j`, unbound in every campaign-03 mode, reads as Enter too; a written LF still reaches the wire as CRLF (`OPOST`; the renderer writes none) | #6's W1 (`notes/yw01-evidence/witness/enter/`, `opost/`); #16: the port at `bcf2163`'s parent did not quit on `\x1b[27u:q!\r` under a PTY and does at `bcf2163` (`port_input_lf_is_enter_while_icrnl_stuck` in `src/term_input_test.lu`) | **wolf-lang#802** (closed 2026-10-20: wolf-lang#804's widening, wolf-lang#804, merged at `808ce11a`, unreleased at 0.2.33 — read 2026-10-20T19:52Z); the pin that has it clears the bits in `term.rawios` and retires the interim; **Retired by #34 at 0.2.34** (`21532a2`): `rawios` sets `RAW_CR | RAW_OUTPUT`, the LF-as-Enter interim is gone; the goldens cannot see the bit (modern Enter is CSI u), the live torture lane can (the RAW_CR plant is red there) |
| G35 | **a `take` parameter stored into a FIELD of a `mut` parameter's list element is E1004** ("parameter regions are independent by default"), though the same store of the whole element builds. | #16 (`finish_lift`: the lifted cursor set replacing the window's) | store in the caller, where the value was built (`edit_cmds.lu`'s three lifts) | `notes/yw03-evidence/witness/take-region/` (`main.lu`, `run.txt`: exit 2) | wolf-lang (precision of the region analysis: `take` is a hand-over; or the planned shared-region signature) |
| G36 | **a spawned process takes no environment or working directory**: `std.process` has no `set_cwd`/`set_env` for a child; only `exec` takes an environment. | #19 (`:!!`, `A-h`'s man, the `:!` environment table, sagitta 19 §7) | `edit.job_run_sync` sets the editor process's own environment and cwd around a SYNCHRONOUS spawn and restores them; an async job could not do that safely | `notes/yw04-evidence/witness/spawn-takes-no-env-or-cwd/` (E0301 ×2) | wolf-std/wolf-lang (gap: `spawn` with `env` and `cwd`, as `posix_spawn` takes them) |
| G37 | **no name-service lookup** (`getpwnam`, `getpwuid`): `std.os.users` parses passwd TEXT only. | #19 (`~user` completion, the `USER` source, the login shell) | `std.os.users` over `/etc/passwd`'s text; an NSS/LDAP user is invisible where C sees it | `notes/yw04-evidence/witness/no-user-database/` | wolf-lang (gap) |
| G38 | **a shift count is inferred as `wrapping[u64]`** from the shifted operand, so `1 << n` with an `int` `n` computed elsewhere took a type the program never wrote. | #19 (the shell fork's hash; a runaway it caused got the port's container OOM-killed twice, after which `ctr` gained a memory cap) | annotate the count | `notes/yw04-evidence/witness/shift-count-infers-wrapping/` | wolf-lang (bug or spec note) |
| G39 | **no resumable directory read**: `fs_read_dir_entries` reads a whole directory at once. | #19 (the completion engine's sliced listing, sagitta 18.5 §4's keystroke budget); #52's walk does not meet it: C reads each directory whole and sorts it before descending (`walk.c:285-311`), so the walk's slices fall between entries, never inside a read | the port slices the keep/push work, not the read; the cold key pays the whole read | the prelude (no name) | wolf-lang (gap: an opendir/readdir handle) |
| G40 | **fs paths are `str`**: a directory entry whose name is not UTF-8 cannot be stat'ed or opened. | #19 (completion over arbitrary trees); #52 (the workspace walk; a restored tab whose `path` is not UTF-8, `07-invalid-utf8-path.fl`, `08-control-bytes-path.fl`) | such an entry answers `none` (`comp_entry_path`) where C lists it; the walk skips it and logs a warning naming G40; the state codec carries such a path as bytes and re-emits it byte for byte, and its tab restores as an orphan, never dropped | the prelude's signatures | wolf-lang (gap: `List[byte]` paths, invariant 2) |
| G41 | **a native or release stack overflow is a bare SIGSEGV** (exit 139) with no `wolf-trap` line: native dies between 50k and 100k three-argument frames, release between 150k and 200k. | #19 (the regex parser and compiler, written with explicit stacks because of it) | no recursion on input-sized depth | `notes/yw04-evidence/witness/deep-recursion/` (run in the container; the first run on the host is a slip, noted) | wolf-lang (the stack guard's trap line)  **#65 adoption:** wolf-lang#869 / 0.2.35 (`7a9ae6e`) reports `wolf-trap: stack-overflow` instead of a bare SIGSEGV. Release-note adoption only here; the no-input-depth-recursion rule and explicit stacks remain unchanged. |
| G42 | **no vectorized byte search** (`memchr`): the literal prefilter is 1.60× C's on its throughput row. | #19 (`search.literal`) | a stride filter over the needle's rarest byte | `notes/yw04-evidence/regex/perf-re-1gib.txt` | wolf-std (candidate) |
| G43 | **the checked machine traps `use-after-move` binding a nested field of a `read` parameter** (`let tb = ed.bufs[b].tb`) that builds with warnings denied and runs natively. | #19 (the search fork's range resolution) | read through the path, or `copy` | `notes/yw04-evidence/witness/read-field-move/` | wolf-lang (bug: one machine refuses what the other runs) |
| G44 | **the checked machine has no `f32`** ("unsupported `f32` in checked execution (f64 is the supported float)"), and 0.2.34 casts no float to the other width on either tier ("float-width casts (`f32`↔`f64`)", exit 4). | #34 (the pane ratio: C's `float`, `layout.h:62`, rounded in single precision at `split_cells` and `yew_pane_resize`; double precision moves a border by a cell at some spans) | the ratio is C's float BITS in an `int`, rounded exactly by `util.f32` in integers; `src/util/f32_test.lu` checks it against C's twelve float-vs-double rows and against wolf's own `f32` natively | `notes/yw05-evidence/panes/f32-bits/` (an `f32` ratio: `edit_layout_test` 0 of 46 cases on the checked machine; the bits: 45 of 46) | wolf-lang (gap: `f32` on the checked machine; the width casts)  **#70:** does not bite Fletch: the spec's float is `f64` (§1.4, §4) and `src/fl/` declares no binary32 value; the float seam is G51's row. |
| G45 | **a `read` lend of a `mut`-held struct snapshots the whole struct** into the caller's frame: on native, and on release wherever the caller is too large to inline. | #52 (the router: `drag_strip_motion` holds `mut ed` and lends it read-only to `drag_target_slot` and `drag_dwell_slot`, which never write it — W1002 refuses `mut` there — so every motion report copies ~6.4 KB of `Ed` into a 20,824-byte frame, ~214 of the burst's 231 ns, 6.68× C; `ed_render` 22,008 bytes, `tab_member_strip_draw` 21,368 and `ws_cmd_save_state` 49,960 carry Ed-sized frames too) | none in source: the helpers stay `read`; the burst is a performance ratchet row behind this gap | `notes/yw06-evidence/mouse/witness/read-lend-copy/` (a 400-field struct: a 6,416-byte frame lent `read`, 32 bytes lent `mut`, native) and `notes/yw06-evidence/mouse/perf/` (the release disassembly) | wolf-lang (codegen: lend a `read` view of a `mut` binding by address) |
| G46 | **the checked machine copies a held `str` on every inline `.bytes()[i]`**: a read costs the whole string's length (10,000 reads of a 1 MiB field 1,288 ms against 32 ms for 1 KiB), where native reads in place; the builtin `repeat` is cheap. | #52 (the picker's custom search over C's 8 MiB borrowed source, `test_picker.c:402-468`: the case ran 16+ minutes at 2–4 GB and was stopped by its pid) | read through one lent view a step (`2726e35`), consume the byte before rather than the text (`ff8ff71`), and build the 8 MiB test text a byte at a time so the budget ends the case in ~5 s; native `test_picker` fell from 4.41 s to 0.31 s | `notes/yw06-evidence/pick/witness/checked-bytes/`, `checked-repeat/` | wolf-lang (bug: the checked machine's cost model, one machine's time unbounded where the other's is linear) |
| G47 | **A function-valued field called directly is refused by both compiled tiers**: `s.clock(s.ctx)` is "an indirect callee without a recorded type" (exit 4), though checked execution prints 7. | #65 (the injected undo clocks) | bind the typed function value first (`let clock = s.clock; clock(s.ctx)`), which prints 7 on checked, native and release; named at `text.undo`'s two clock calls, not a second callback representation | `notes/yw07-evidence/callback-fields/direct/`, `bound/`, `run.log` (wolf 0.2.35, warnings denied) | **wolf-lang#916** (codegen: preserve the field callee's function type) |
| G48 | **A function with `mut` or `take` parameters cannot be used as a value**: a function type carries no modes (`fn(mut Vm, int)` is not grammar); assigning the named `fn add(mut vm: Vm, n: int)` to a grammar-valid `fn(Vm, int) -> int` table field is refused at resolve on all three tiers. | #65 (command registries, Fletch natives and the host seam, an explicit STOP) | no mutable callback table is implemented; the adopted design retains kind ids plus one `match` consistently for these surfaces. wolf-lang#823 retires G19/G20's object-boundary failure, not this separate mode limitation. | `notes/yw07-evidence/callback-fields/mut-vm/`, `run.log`: checked `unsupported`, native/release build 4, exact refusal "a fn with `mut` or `take` parameters used as a value (a fn type carries no modes; call it by name)" | **wolf-lang#917** (function-value parameter modes) |
| G49 | **The 0.2.35 pin adds cold-open startup cost to unchanged editor source.** | #65's pin attribution, not a block at its rewritten head | 280012fe/0.2.34: 7.664 ms median; 7a9ae6e plus only the compile compatibility fixes/0.2.35: 11.513 ms (about +3.849 ms); C stays near 3.8–4.0 ms. 35e21b9 is 4.918 ms, paired median ratio 1.28, and remains gated. First Backspace is a separate pre-existing performance ratchet, yew#53 (2.46 at trunk, 2.53 at 35e21b9), listed by exact host/row in tools/perf-editor-misses.txt. | `notes/yw07-evidence/perf-attribution/results/rows.tsv`, `summary.tsv`, three full C→port→C trials per cell; literal pin-only is BUILD-RED, not timed | **wolf-lang#918** (release startup); **yew#53** (pre-existing first Backspace, owner: the performance port)  **#65 adoption:** Closeout at `2e77b34`: clean startup 6.90x, cold open 2.07x, and tabswitch p99 2.10x. The disposition is a named MISS at this pin, yew#55 / wolf-lang#931 / wolf-lang#918, re-measured at the re-pin; `a73df60` adds only exact Linux/x86_64 metric rows. The 2x threshold remains, including all unlisted rows and hosts. |

| G50 | **A List owned outside `region scratch`, then `reserve()`d inside it, can take a region buffer that escapes its lifetime.** The checked machine passes; native and release terminate with SIGSEGV (139). | #65 (reusable menu rows) | avoid the pop/refill/push pool idiom; retain fixed physical slots and refill directly, with a separate live prefix. The no-region and direct-in-place witness controls pass all three tiers. | `notes/yw07-evidence/reuse-row-move/main.lu`, `plain/`, `inplace/`, `run.log` (wolf 0.2.35) | **wolf-lang#919** (region-escape buffer ownership)  **#110 (yew#98):** the second shape, `fl_gc_alloc`'s plain push of a fresh slot reached from `region native_scratch` (#70's `notes/yw07b-evidence/stdlib/scratch-once/`), is `push(copy fl_empty_slot())` (`7b4679a`): at the 0.2.36 pin that witness exits 139 natively without the copy and passes with it; past wolf-lang#998 (`a246580b`) the old form is E1010 (`notes/yw14-evidence/rows/g50-newer-wolf.sh`). |


| G51 | **The public std float conversion/bit APIs canonicalize NaN sign and payload**, while C's conversion sites preserve a negative NaN spelling (`-nan`, `-nan.0`) and `strtod("nan(123)")`'s payload on Linux. | #70 | OPEN, not accepted: finite/inf/negative-zero conversions matched the generated Linux corpus; NaN identity/spellings did not. Host-C agreement is a separate pending CI gate; stop if it differs. | `notes/yw07b-evidence/floats/linux-comparison.json`: 110963 bit inputs, 221904 parses, 4771387 answer lines; signed/payload NaN witness in `probe/main.lu`; `src/fl/float.lu` names the limitation. | **wolf-std#103** (preserving binary64 bit conversion; host-C agreement remains an independent gate) |
| G52 | **A copied lent `str.bytes()` view stored into an owned struct field**: `(mut files).push(File { src: copy src })` with `src` the lent `"abc".bytes()` builds and exits 0 on the checked machine; native and release refuse it (exit 4, "a lent bytes() view in a value position" at the `copy`). | #70 (the diagnostic context's file table, `fl.diag`) | build the owned value once at its boundary (`reserve` + `push` of each byte) where the file is registered; named in `src/fl/diag.lu` | `notes/yw07b-evidence/front/lent-bytes/` (`main.lu`, `run.log`, `checked.json`) | **wolf-lang#942** (a tier disagreement: an explicit `copy` should materialise the view on every tier) |
| G53 | **The checked machine's retained-byte ledger grows on `List.reset()` + push** where native and release reuse the storage: 8 scalar pushes, then 100 × (`reset` + 8 pushes), reads 128 → 12,928 bytes checked and 240 → 240 native. | #70 (the GC's fixed slots, whose payloads are `reset` and refilled) | no workaround in source; the residency gate is native/release (`region_bytes` and RSS flat), and a checked-machine ledger reading is never quoted as residency | `notes/yw07b-evidence/core/reset-ledger/` (`main.lu`, `checked.log`, `native.log`) | **wolf-lang#943** (checked-machine accounting, or compiled tiers reusing storage the model calls retained: a tier disagreement) |
| G54 | **A tier disagreement on a region-built large value rooted into the VM**: one `region` builds a 100,000-byte Fletch string and a 64-element list, roots them in the VM's stack, and reads and collects after the region. checked exit 0; native exit 139; release exit 139. The 1,024-byte control exits 0 on all three tiers. | #70 (a native's caller-owned temporaries) | none: no scratch `region` wraps a native's allocation until the issue is answered, and caller-owned native temporaries stay allocation-pending with no boundedness claim. Only the witness program and its exit status per tier are recorded. | `notes/yw07b-evidence/stdlib/scratch-once/` (exit 0 / 139 / 139), `scratch-small/` (0 / 0 / 0), `scratch-escape/` (20 rounds: checked step budget, native 139, release 139); each `main.lu` + `run.log` | **wolf-lang#948** (native and release exit 139 where checked exits 0) |

| G55 | **The terminal mode word cannot read or set ONLCR.** `RAW_OUTPUT=0` enables OPOST only (`wolf_rt/src/term.rs:212-215` at v0.2.35). | #88's line-oriented raw REPL; C `tty.c:514-531` enables OPOST and ONLCR | Keep OPOST on. ONLCR cannot be repaired when it was initially off; no subprocess workaround and no full-flag parity claim. The ordinary-default PTY goldens pass. | `notes/yw08-evidence/onlcr/probe.py`, `run.log`, `C.bytes`, `wolf.bytes`: isolated child PTYs with ONLCR cleared before exec; both exit 0, C prints CRLF and the port bare LF | **wolf-lang, to file**: `notes/yw08-evidence/onlcr/issue.txt`; an `os_term` output-flag surface carrying ONLCR or an opaque/raw termios word, including restoration |
| G56 | **The native tier lowers a dense integer `match` as a compare chain**: 60 literal arms, each op read from a 1,000,000-entry list so the dispatch cannot be hoisted, cost 1.4 / 4.3 / 7.4 ns per op at arms 0 / 30 / 59 on native and a flat 1.5 / 1.6 / 1.6 ns on release. | #70/#88 (the Fletch VM's 57-arm dispatch; part of #70's native MISS rows, 60-194x) | none in source: the release tier dispatches by table, and the native tier is a named backend MISS | `notes/yw08-evidence/perf/witness-match/` (`main.lu`, `run.sh`, `run.log`; the Linux build host 12-15, three runs per tier) | **wolf-lang, to file** (native codegen: a jump table for a dense integer `match`) |
| G57 | **Release codegen of the 4,747-instruction dispatch loop is fragile, and its per-instruction helpers never inline at WIR level.** `fl_read8`/`fl_push`/`fl_pop`/`fl_read16` carry effect-token parameters and several blocks, so `wolf_wir`'s inliner skips them (`inline.rs:22-27`, `decide()`); the summary keeps them as call edges of `fl_vm_exec`. In a small loop the call costs 2-4% on release (15% native); in the VM, writing the 43 call sites inline by hand makes fib24/fib27 1.8x SLOWER, and moving the cold arms out moves no row beyond host drift. | #88 (yew#77) | none adopted; the rows stay named MISS (`tools/perf-fletch-misses.txt`) | `notes/yw08-evidence/perf/witness-inline/` (reduced: the small-loop half); `notes/yw08-evidence/perf/experiments/` (the VM half, not reduced: `inline-exec.py` regenerates the variant from `src/fl/vm.lu`, `summary.txt`, the logs); `perf/profile/named.txt` (counts by name) | **wolf-lang, to file** (release codegen: why the inline variant of one large function doubles its cost; whether the token-parameter rule should admit small multi-block leaves) |


| G58 | **The checked machine loses a generic receiver's concrete type when a later argument calls another function.** `call_free` sets `pending_rigids` before evaluating its arguments; the nested ordinary call consumes the pending map (`wolf_mem/src/ubcheck.rs:12364-12401` at v0.2.35). | #91's static host bridge: `re.replace_fn` calls `fl_vm_call_host` with `[fl_temp_get(vm, root)]` | bind the rooted argument before entering the generic call; named in `src/fl/stdre.lu`, and in `src/fl/flhook.lu`'s `hook_fault` notices (`2fdaedb`: `fl_hook_test` was this refusal at `flhook.lu:336` in reg-832febd) and its callers' `fl_nil()` arguments (`e1229cc`: the refusal moved to `flhook.lu:339` in fin-dc1dcc9, because a caller's nested call had already consumed the map). Native/release pass either spelling; checked refuses the nested-call spelling with `trait dispatch on a non-nominal receiver` and passes the bound control. No checked waiver. | `notes/yw09-evidence/host-seam/main.lu` (nested argument) and `control.lu` (bound argument); five real host-bridge cases in `src/fl_host_test.lu` pass all three tiers after the change | **wolf-lang#981** (checked generic frame binding must survive argument evaluation) |
| G59 | **A process's argv is `List[str]`, so a path that is not UTF-8 cannot be an argument.** sagitta hands git the path's bytes as one argv element after `--` (`fussmode.c`'s verbs through `yew_git_spawn`); a Linux file name is bytes. | #120 (F mode's verbs, the context menus' path targets), the git editor port (sagitta 53's blame and diff of such a file) | `process.from_argv(List[str])` and `os_spawn_job(str, List[str], …)`: no byte argument. The porcelain parser, the fuss tree and the commit carry the bytes (`git.git_parse_status` keeps every path a `List[byte]`, held to C's own parser in `notes/yw13-evidence/porcelain-diff/`); only the spawn cannot. | `src/edit_fusscommands_test.lu`'s filename matrix: C's fifth name `a\x80b` is parsed, built into the tree and committed by its bytes; F mode's stage, diff and blame of its row refuse with C's `select a valid workspace path` (`fusscmds.lu`'s `fuss_selected_path`) | **wolf-lang, to file** (a byte argv: `from_argv_bytes(List[List[byte]])`, or an OS-string argument) |
| G60 | **No pseudo-terminal opener.** sagitta's `test_job_handover` gives the handed-over child a pty (`posix_openpt`, `grantpt`, `unlockpt`, `ptsname`) to prove it inherits the terminal and becomes its foreground group. | #120 (sagitta 52 §11's synchronous handover) | no `openpt` in `std.term`, `std.process` or the prelude; `process.start_foreground` takes a tty the program already holds. | `src/edit_jobhandover_test.lu`: the stdio leg PASSes (the child is the test re-executed); the two terminal legs SKIP by name, naming G60 | **wolf-lang, to file** (`os_pty_open() -> (master, slave_path)`) |
| G61 | **`time_now_ms` counts from the process's start; C's `CLOCK_MONOTONIC` from the host's boot.** A stamp C derives from a field still zero (`ed->now_ms` before the loop's first turn) is already past when C's loop starts; the port's is not. | #120 (F mode's opening frame at a directory launch, `fussmode.c:1066-1070`) | `time_now_ms()` is 0 at `main`; no boot-relative clock. The port keeps wolf's origin (the tests pass `time_now_ms()` into the job ticks, so the editor's clock must share it) and ends a pre-loop opening frame at the loop's first turn (`fuss_mode_enter`). | `startup_directory_workspace` (`ptc_wait_sync_pairs(c, 1U)`): with the frame stamped 0 + 16 ms the port painted the opening frame twice (`sync_pairs=2`); ended at the first turn it passes byte for byte | nothing to file: the port answers C's observable order (a `clock_boot_ms` would let the stamp's arithmetic match too) |
| G62 | **On the native tier a field read through a `mut` place loads the whole root aggregate, and the WIR builder's LIFO delete walks the whole function on every peephole hit.** `edit.git_invalidate` (`if ed.git.refresh_inflight`, four source lines) is 3,222 WIR lines: one `ptr.off` and one load per leaf of `Ed`, 1,352 of each; `Function::truncate_to_mark` (`crates/wolf_wir/src/ir.rs` at 0.2.36) retains over every block's instruction list on each fold, identity or GVN hit (`build.rs`'s `ins`), so a function's build is quadratic in its size. | #120 (`Ed` carried git's and F mode's state inline: 1,107 leaves at trunk, 1,355 with them) | perf over a native `edit_block_test` build: `truncate_to_mark` 21 % of the samples at trunk, 25 % with the two inline, regalloc2's bundle allocation 15 % and 18 %; `--emit=wir` 185 MB and 247 MB, the sum over functions of the squared size up 65 % for 10 % more source. The port keeps `ed.git` and `ed.fuss` as one-element lists (`ed.git[0]` is `ed->git`), so `Ed` carries six leaves for them. | `edit_block_test`, native, `--no-cache`, the Linux build host 12–15: trunk 160.7 s, the two inline 238.4 s, boxed 171.0 s (codegen 80.4, 118.6 and 80.6 s); CI at `54ebe37` (run 41500851220) put `unit (shard 2/6)` past its 120 minutes and `port (ubuntu-latest)` past its 60 | **wolf-lang, to file** (read a field at its address, not by loading the root; LIFO delete without the per-block retain) |

**#70's float-host decisions:** Linux glibc C is the float-seam oracle.
The actual Linux/macOS answer streams of run `40166616917` contain 1,081
differences: **1,080 NaN-sign presentation** rows (fixed 486, exponent 486,
general 81, shortest 27), plus **one separate NaN payload grammar** row:
`nan(+1)` consumes 3 bytes on glibc and 7 on Apple libc, both returning the
same quiet NaN. These two exact classes alone are excluded from the
cross-host byte-identity claim. Every other consumption or non-NaN
difference remains fatal; macOS C continues to run as information.
`host-compare.py` reads every answer, validates the input digest and stream
length, and admits the second class only for the exact `P nan(+1)` input
and observed result/end-offset pair. Fifteen controls include the original
eleven rejection/acceptance cases and four exact-grammar boundary checks.
The full classified evidence is `notes/yw07b-evidence/floats/host-comparison.json`.
This is NOT acceptance of the port's G51 differences against Linux: those
remain open under wolf-std#103.


### #65 retirement cut

The pin is wolf 0.2.35 / lupin 0.1.56. This change ends at deliverable 1;
no Fletch implementation or toy VM is claimed. yew#20, #22 and #24's
adoptions are complete. #17/#27 retain the mutable-registry portion
under G48; #23 retains G32's two filesystem limitations; #40 retains
parser/refilter temporaries, line copying and whole-loop scratch.
The callback representation remains one kind-id/match for mutable APIs,
function values for read-only environment/sort/clock callbacks.

#40's fixed slots, interner ownership and frame scratch are `bff2188`,
`b581b2d`, `1f5d46c`. The port's RSS slopes before/after (bytes per key,
1,000 keys) are prompt-menu 21,303.3/5,521.4, lines40 725.0/659.5,
pane-lines40 1,007.6/528.4. C's after slopes are 286.7, 20.5, 69.6.
Native/release focused ledgers retain zero bytes for 200 menu refills
and 30 strip frames; this does not claim whole-loop zero allocation.
Raw closeout trials and logs are in `notes/yw07-evidence/closeout/`.
No new unsafe block or module state was added.

The next change, #70, starts from merged trunk. It owns the toy VM and
its measurement before the real Fletch VM, then deliverables 2–10
as adopted. It must carry G47/G48/G50, the explicit
retirement remainders above and the next-pin performance remeasurement.
The static-binary/PAX handoff is skipped in this cut, not marked done.

## 6.–8. Earlier planning sections

Sections 6 to 8 held planning text: the decisions asked of the port, the
next pieces of work and the corrections to an outside index. They are
in the history at 5018e29e.

## 9. yew's own additions

What the port has that sagitta does not. Each is named here, in its
command's help text and in its unit's header, and is held by rows of its
own. Any changed C golden is separately listed and pinned in
`tools/goldens-divergences.txt`, or, when only the keys that leave its last
mode differ, in `tools/goldens-exit-divergences.txt`.

- **A recording begun in H keeps H: the motion word `Hl`, `Hw`, `Hb`, `Hc`**
  (`src/fl/lex.lu`, `src/edit/motion_tab.lu`, `src/edit/record.lu`). The
  Fletch spec in `docs/fletch-spec.md` is sagitta's, kept byte for byte
  (`tools/check-fletch-spec`), so the port's one addition to its motion
  layer is stated here. Grammar (§2): `motion_word = … | HUNIT`, where
  `HUNIT` is one of `Hl`, `Hw`, `Hb` and `Hc`, read as one word (§1.6).
  Meaning (§3): H over the named unit (line, word, block, or the char unit
  insert mode lends H). When the editor is already in H over that unit the
  word does nothing, so the selection, its anchor, its kind and its
  stickiness are kept; otherwise it enters the unit's mode (insert mode for
  `c`) and then H, which borrows it, keeping the anchor the cursor has.
  The recorder (§3, invariant 10) annotates a segment begun in H over U as
  `HU` where sagitta writes `l`, so the round-trip law now holds for a
  recording begun in H: replayed from the state it was recorded in, it ends
  in H over the same unit with the recorded endpoint and the original
  anchor. An older recording keeps its meaning: one begun in H before this
  carries `l` and still replays in L, its motions L's. sagitta and older
  port builds do not know `HU`: sagitta's loader refuses a macro file that
  holds one ("no command has word 'Hw'"), and the refusal is the whole
  file's. Recordings promoted into the macro library share `user.fl`, so
  one recording begun in H makes those editors skip every macro in
  `user.fl`: a refusal at load, never a wrong replay. Rows:
  `src/edit_h_recording_test.lu`, `tools/check-macro-crossing`.

- **Editing comfort** (`src/edit/lines.lu`, `pairs.lu`, `pane_cmds.lu`):
  Shift+Tab dedents the current/selected lines without collapsing the
  caret/selection. Insert-only Alt+Up/Down transposes lines, retaining
  cursor topology and remembered pair marks, in one undo step. The named
  commands also cover selected lines when explicitly invoked.
  The new commands
  are `ed.edit.lines.dedent`, `.up` and `.down`, with recorder words
  `line_dedent`, `line_up` and `line_down`. Insert gains Ctrl+Z undo,
  Ctrl+Shift+Z kitty redo, and Alt+/ legacy redo; Ctrl+Y remains yank.
  These defaults leave L/W/B's hunk keys and H's vertical Alt motions
  unchanged. Insert Alt+Down uses `ed.shadow.accept_or_line`: the shared
  visibility seam in `shadow_context.lu` selects the existing named
  `ed.shadow.accept_line` or the line move, and records the selected child.
  There are no shadow providers at this pin, so the predicate answers no
  and the key currently always moves; both routes have probe coverage,
  while **visible-shadow acceptance is unmeasured until the shadow/AI
  port**. The acceptance handler retains its named deferred status.
  Backticks join the
  default pair set in every filetype; an unbalanced quote before the
  caret closes literally, and text or an unmatched closer to the right
  suppresses a new closer (a leading dot still permits it). The closer
  must be unmatched across the whole line: in `(|)` and `[(|)]`, existing
  right-hand closers belong to openers on the left, so normal nested
  pairing remains available. Complete quoted pairs on the right do not
  count as unmatched either. Sagitta's
  remembered-closer and empty-pair Backspace mechanics remain. The mouse
  uses the existing padded cell-to-offset conversion: beyond every
  unterminated final line, not just a one-character `}` line, the caret
  now lands at EOF. C's `src/ui/win.c:41-77` uses the non-padded form.
  Rows: `src/edit_editing_ergonomics_test.lu` and `tools/editing-row`.
  `tests/runtime-defaults.delta.json` records each key's old/new row and
  reason. `tools/check-runtime-delta` reconstructs the complete runtime
  file from the pinned oracle plus those entries and the separate exact
  theme-default delta, rejects undeclared differences, and has mutation
  selftests; `tools/check-runtime` still compares every original asset and
  regenerates the embedded copy.

- **Indexed syntax and automatic theme selection**: the requested `theme`
  defaults to `auto`; only the active sixteen-colour rendition resolves it to
  the additive `quiver-16` theme. Truecolour, 256-colour, monochrome and dumb
  retain `quiver-dark`; explicit names retain their existing loading and
  startup precedence. The requested option and active identity are separate,
  with resolution at startup and the existing late-probe seam, not a reload
  loop. All 54 attrs use explicit indices; syntax flags and mono styles are
  preserved. Only the document base becomes indexed 7/0; shared palette
  symbols and every other UI role are unchanged. The two original themes,
  seven syntax definitions and remaining runtime payloads stay byte-identical.
  Rows: `src/edit_theme16_test.lu`, `tests/theme16/run.py` and
  `tests/theme16/check.py`; the real Wolf sample emits 27 classes, not 54.
  PAX console acceptance is a separate follow-up for the next editor pin
  update, not established by a rendering of captured terminal bytes.

- **Word-unit prompt origin** (`edit_cmds.lu`): the ten shared unit motions
  use W or H(W)'s document origin when an ordinary command prompt accepts
  them. Both unit lookup and H's anchor-preserving write-back use that local
  invocation mode; actual E stays with the prompt until it closes. This is
  an explicit difference from the pinned C editor's rejection. Direct key
  paths, recording words, other origins and plain line up/down are unchanged.
  Rows: `src/edit_unit_prompt_origin_test.lu`, true checked selectors and
  `tests/alt-unit-prompt/matrix.py` through the full editing-row entry point.
  The exact-command key controls are scratch bindings, not new defaults.

- **Collapsed cursor additions** (`src/edit/cursor_add.lu`, `mouse.lu`,
  `pane_cmds.lu`): Ctrl+Alt+Up/Down and Alt-only left clicks add or promote
  collapsed carets in L/W/B/I. A vertical addition lands beyond the outermost
  caret (above the topmost, below the bottommost) at the primary's goal and
  becomes primary, so repeats grow through consecutive logical lines (issue
  211; it used to land beside the primary, and reversing onto an existing
  caret promoted it). Display-column goals survive short
  lines; new additions at the 10,000 cap refuse atomically, while promotion
  remains allowed. Alt-double-click retains whitespace-word selection: its
  second press rolls back only the first speculative addition and its record
  entry, restores the previous primary and preserves earlier secondary
  carets without rewinding stamps (`cursor_click.lu`). Timing, cell/view and
  invocation/buffer-generation guards prevent unrelated work from being
  reverted. Existing H commands keep their legacy behavior; mixed
  selections, strict-overlap geometry, internal paste and their undo/session
  integration remain held. Exact Ctrl-click in a document dispatches the
  existing definition command at the clicked offset; Ctrl+Shift-click
  and right-click keep the document menu. Outside documents, Ctrl-click
  still opens the existing menu.
  Four command aliases provide the fallback: `:cursor-above`, `:cursor-below`,
  `:cursor-drop` (latest secondary), `:cursor-only` (primary only); dotted
  names retain C's previous-primary behavior. The Ctrl+Alt keys and
  above/below aliases share the recordable `ed.cursor.key.above`/`below`
  operations: both promote the destination and advance the same frontier,
  including on replay. The fallback therefore behaves like the chord,
  without changing legacy dotted commands or their macro words. H aliases
  remain outside this collapsed-only scope; existing dotted H commands stay.
  The resolved mouse command is `ed.cursor.add.at`, recorder
  word `cursor_add_at`; macros store its document offset, not coordinates.
  Registry help supplies the same limits and aliases to the keys picker.
  Rows: `src/edit_cursor_add_test.lu`, including 1/3/12 repeated chords in
  each document mode, reversal, short/edge/cap cases, exact mouse modifiers,
  command metadata and viewport-independent macro replay; `tools/editing-row`
  exercises the shipped editor through a PTY. The default binding changes
  are declared in `tests/runtime-defaults.delta.json`. Injected bytes prove
  application behavior, not physical terminal forwarding.

- **Linux console F1–F5** (yew#118, `src/term/input.lu`): the legacy
  decoder accepts `ESC [ [ A` through `ESC [ [ E`, as documented in
  `console_codes(4)`, alongside the existing SS3 and tilde spellings.
  The second `[` is retained until its final arrives, rather than
  dropped as an unknown CSI with a literal letter left behind. The
  spelling accepts no parameters or intermediates. Rows:
  `t_input_linux_function_keys` in `src/term_input_test.lu`, every byte
  split and one-byte feeds, including modified arrows and malformed
  Linux sequences. This is an input alias, not a new binding.

- **Selection visibility and Shift mouse capture** (`src/edit/draw.lu`,
  `src/term/input.lu`, `src/term/tty.lu`): 16-color and monochrome selection
  have a reverse-video floor; equal styles receive visible emphasis; empty
  ranges mark their boundary without selecting bytes. Selection follows
  search/diagnostic backgrounds and precedes secondary cursors. The input
  setup requests XTSHIFTESCAPE and all shared restore blobs reset it.
  Rows: `src/edit_selection_visibility_test.lu` and the rendering cases in
  `tests/selection/run.py`. Selection behaviors beyond the collapsed-caret
  additions above remain held until their implementation stages; the observer and physical-census
  driver have independent tests. The protocol is documented in
  [XTerm Control Sequences](https://invisible-island.net/xterm/ctlseqs/ctlseqs.html);
  application overrides can be forbidden by terminal configuration.

- **`ed.keys`, the keys help** (#114, `src/edit/keyshelp.lu`): every
  mode's bindings in the list picker (`PICK_HOST_KEYS`), each row its
  mode, keys, command, help and, for a binding the port refuses, the
  sagitta sprint and yew lane that own it — read from the functions the
  refusals are written from (`cmd_entry_owner`, `cmd_plugin_owner`,
  `cmd_deferred_sprint`, `mode_unported_owner`), never from a list. Its
  registry row is yew's (`src/edit/cmdtab_yew.lu`, after C's 408, so every
  C command keeps C's id). Its key, `A-?` and `A-S-/`, is in the user
  layer every mode's stack shares, which C builds empty
  (`keys_default.c:107-111`): these help bindings leave `runtime/init.fl`
  alone, and an `init.fl` binding of the key wins. The editing-comfort
  defaults above are checked as an exact delta. sagitta's nearest is
  `ed.map` (`bind.c:475-522`), the current mode's configured layer as one
  message; it is unchanged. Rows: `src/edit_keys_help_test.lu`, and
  `lspw_keys_help` in `tools/run-lsp-rows`.
- **A language server that cannot start is reported once** (#130,
  yew#127, `lsp_client_pump` in `src/edit/lsp_client.lu`). C reports an
  exec failure again on every pump (`client.c:1287-1295`): the failed job
  stays in the table, so every turn of the loop sets the message again,
  redraws the footer, replaces any message raised after it, and keeps
  the strings it builds (the ambient region frees none), and
  `:lsp.restart` meets the same branch before the respawn, so a server
  installed later never starts. The port reports once, releases the
  failed job, and keeps the server off until `:lsp.restart`, which tries
  again. A server that gave up keeps why (`LspLife.off_why`: the exec
  failure's reason, or "crashed 5 times in 5 minutes"), and `:lsp.info`
  ends with `; off until :lsp.restart: <why>`; while a server may run
  the line is C's. The status badge is C's. No C golden or LSP row shows
  an exec failure. Rows: `src/edit_lsp_execfail_test.lu`,
  `tools/execfail-row` (a pty, `.sh` against a `.txt` control) and
  `tools/execfail-pax` (the same on PAX under QEMU).
- **`:!yew` past the recognizer, and the workspace's owner lock** (#131,
  yew#129). Four changes on top of C, each
  held by `src/edit_nested_open_test.lu` and `tools/nested-open-row`
  (with `tools/nested-open-pax` on a PAX image):
  - `self_open_path` (`src/edit/shell.lu`) resolves a relative operand
    from the persistent session's reported directory when it has one; C
    resolves it from the workspace root always (`shell.c:504-526`).
  - `shell_self_open_words`: a `:!yew` line C's recognizer leaves to the
    shell, and that would start an editor, opens its plain files here or
    is refused by name, where C runs it as a job whose yew stops at "not a
    terminal". C's recognizer and `test_shell_self.c`'s port are
    unchanged.
  - The owner lock, `lock.owner` beside the pid lease (`state_save.lu`):
    an advisory lock the owner holds for its session's life. C's lease
    (`state_save.c:56-140`) is kept, text and all; a lease is stale when
    the owner record names its pid and the lock is free, which C's pid
    test cannot see after a reboot gives that pid to another program.
  - The untitled tab's `path: nil` record (`state_emit.c:600-605`) is
    skipped at restore without being logged as dropped (C logs it), and
    `active_tab` names a written record past the record cap too. The
    state file stays C's byte for byte below that cap.
  - `self_word` reads a word's leading unquoted `~`, `$HOME` or
    `${HOME}` (then `/` or the word's end) as the home directory when
    HOME is absolute, so `:!yew ~/notes.md` opens here; C's reading
    (`shell.c:320-384`) refuses every expansion. `~user` and any other
    variable are still refused by name. Rows: the nested-open test's
    case 10 and the pty row's `home` case.

- **An Insert run's undo group stays on its buffer** (yew#128,
  `src/edit/ed.lu`, `invoke.lu`). A plain click on another tab or pane
  moves focus without leaving Insert (`mouse.lu`'s `click_tab` and
  `pane_click`). C keeps one editor-wide `insert_txn` flag and closes the
  group through the focused window (`ed.c:1666-1676`), so after such a
  click the next keys land outside any group and Esc ends a group the
  clicked buffer never opened: `undo: unbalanced end`, an internal error.
  The port records the buffer the run began on (`insert_txn_buf`), closes
  the run there before a command edits another buffer, and ends it on
  that buffer at every barrier; each buffer's typing is one undo step on
  that buffer. Rows: `src/edit_insert_txn_focus_test.lu` (tab and pane
  clicks in the legacy and kitty encodings, keyed tab moves as controls)
  and `tools/editing-row`'s `insert-tab-click-*` and `insert-pane-click-*`.

- **Previous generations of the workspace state** (yew#129,
  `src/edit/state_save.lu`). A writing session copies the state file it
  finds when it opens to `state.fl.prev`, after moving the older copies
  down to `.prev.2` and `.prev.3` (`STATE_PREV_KEEP`). C keeps no copy
  (`state_save.c:56-325`). Every copy goes through `text.file_write_atomic`
  and the state file is never moved, so no step leaves the workspace
  without its state; a reader, a clean session and a workspace with no
  state keep nothing. The copies are taken outside the save, so the save's
  own write order and its kill points are C's. Rows:
  `src/edit_ws_state_prev_test.lu`.

- **`journal.sync`: the crash journal's boundary syncs in the background**
  (yew#261, `src/edit/journal_sync.lu`, `src/text/journal_defer.lu`,
  `src/edit/state_worker.lu`). A global enum option, `inline` (the
  default, C's sync at every boundary, `journal.c:792-806`) or
  `background`. C has no such option: its row is the option table's last,
  after C's, and the last `:set` completion row. With `background` the
  editor still appends every record before the edit is drawn; a boundary
  (`finish_record` outside a transaction, and every outermost close, undo
  and redo) only marks its records as due, and the workspace helper, the
  one detached helper that already writes the workspace state, is asked to
  sync the journal: one request at a time (`YWS1 J` with the journal's
  generation, length, device, inode and path; answered `YWS1 S`), sent at
  a boundary, at any loop turn once the oldest unsynced record is 25 ms
  old (the loop's timer wakes it at 50 ms), or as soon as the unsynced
  records reach half the cap below (16 records or 64 KiB, over every
  file), so that a healthy disk answers before the cap. Answers are read
  lazily: the answer pipe wakes the loop only while a workspace write is
  in flight, while the unsynced records are at half the cap, or once the
  request in flight is 50 ms old (the loop's deadline until then);
  otherwise the next turn reads it, whatever causes it. Quit reads an
  answer already in the pipe before the journals close. The
  helper opens the journal read-only, checks its device, inode and length,
  syncs and closes it; it never reads a record and holds no descriptor
  between requests. At most 32 records and 128 KiB of their payload, over
  every file, wait unsynced. At that cap a document edit waits at most 50
  ms for the helper and is then refused with "crash journal waiting for
  disk: edit not applied", with one log line a stall; a record past either
  bound within one command syncs its journal on the input thread, after
  the helper's answer. A failed helper sync fails the journal as a failed
  inline sync does. With no helper (a clean session, a reader of another
  session's workspace, a helper that stopped or cannot sync a read-only
  handle) every boundary syncs inline after one log line. Turning the
  option back to `inline`, and closing a journal, sync what is pending
  first. Rows: `src/edit_journal_sync_test.lu` (a test transport for the
  helper and a fake clock), `tests/journal/sync.py` with its fsync gate
  `tests/journal/sync_gate.c`; `tests/journal/crash.py` kills the editor
  and the helper at each point of a background sync and reads what is on
  disk, both as it lies and cut back to the last synced size.

- **The first Esc under the file-tree drawer keeps the restore prompt**
  (`src/edit/input.lu`). A directory launch restores its tabs, which can
  raise the restore prompt for a journaled file, and then opens F mode's
  drawer (`driver.lu`), which narrows the footer the prompt is written in.
  C's prompt takes every key first (`ed.c:2211-2298`), so the first Esc
  answered it unread ("open as-is"). In the port, an Esc while the restore
  prompt is open and F mode's drawer is active goes to F mode
  (`ed.git.mode.leave`), which closes the drawer, and the prompt stays open;
  the next Esc, `r` and `d` answer it as C's do. Without the drawer nothing
  changes (C's `notepad_recover_*` goldens). Rows:
  `src/edit_recover_prompt_drawer_test.lu`.

- **A prompt beside the file-tree drawer is written across the whole width**
  (`src/edit/layout.lu`, `src/edit/fussdraw.lu`, `src/edit/draw.lu`).
  sagitta's footer starts at the drawer's edge whenever the drawer is open
  (`layout.c:681-700`), so a prompt raised beside it is cut. Here `ed_layout`
  lays the footer across the grid while a prompt is open, `fuss_drawer_rect`
  ends the drawer above it, and `ed_render` lays out again when the footer's
  span no longer matches the prompt state (`layout_footer_stale`), since a
  prompt opens and closes in many places and none of them asks for a layout.

- **The restore prompt keeps its three answers whole** (`src/edit/message.lu`,
  `src/edit/ed.lu`). sagitta clips a message at its end
  (`message.c:249-300`), so a restore prompt naming a long file lost
  "[r]ecover [d]iscard [esc] open as-is" first. Here, when the row is too
  narrow, the file's name gives way from the left behind a leading
  ellipsis, down to the ellipsis alone; the fixed text and the ellipsis
  take 66 cells, so in L mode 69 columns is the narrowest row that holds
  the answers, and below it the row is clipped at its end as before. The
  name is the tab's: a tab restored from workspace state is named relative
  to the workspace root, as C names it (`tabs.c:309`); until this the port
  named it by its full path. Rows: `src/edit_restore_name_test.lu`.

- **Paths at a learned subcommand slot, and yew's own completion spec**
  (`src/edit/cmdcomp_shell.lu`, `src/edit/cmdcomp.lu`,
  `runtime/completions/yew.fl`). A command with no spec is learned from
  its `--help`; where that help lists subcommands, C offers the
  subcommands alone at the slot (`cmdcomp.c:2559-2570`). A tool may take
  a file there too (clap's `[FILE] [COMMAND]`; yew beside `yew fl`), so
  the port offers the paths as well, for any stem not starting with `-`.
  They rank after the subcommands whatever their score: a port-only
  `after` flag on a completion item, compared first in `item_less`
  (`filter_item_cmp`, `cmdcomp.c:3403-3422`) and false on every row C
  has, so every other menu keeps C's order. This is a difference from C
  by decision, and it moves three of C's checks:
  - the golden `s57_25_help_subcommands`, which plants `bu-notes.txt`
    beside the learned `build`, is a stated divergence in
    `tools/goldens-divergences.txt` with the port's snapshot;
  - the port of `test_comphelp.c:892-944`
    (`t_comphelp_descends_only_into_listed_subcommands`) asserted the
    menu at `tool auth ` holds the two subcommands alone; it now asserts
    login and logout first, by name, then exactly the workspace's visible
    entries, each a path;
  - the same port's 57.32 §3 (`test_comphelp.c:1411-1459`,
    `t_comphelp_relative_word_follows_the_effective_directory`) asserted
    the plan at `cd sub && ./tool ` was `sub`; it is now `sub+path`.

  yew ships a spec for itself (C ships none), so `:!yew` completes its
  subcommands and a path operand without asking `yew --help`, whose
  layout the learner misreads. It is an additive runtime asset, embedded
  like the others. Rows: the comphelp test's two port cases, the
  shipped-spec validation and editing-row's `comp-*` cases.

- **Ghostty's TERM takes 24-bit colour** (`src/term/tty.lu`). sagitta's
  truecolor detector (`tty.c:964-1002`) knows the TERM prefixes `ghostty`
  and `xterm-kitty`, but Ghostty sets `TERM=xterm-ghostty`. Locally its
  COLORTERM and TERM_PROGRAM answer first; over ssh only TERM arrives, so
  the C editor draws at the sixteen-colour tier there. Here `xterm-ghostty`
  is a truecolor prefix too, and `YEW_TRUECOLOR=0` still forces it off.
  Rows: `src/term_tty_test.lu` (`t_port_tty_truecolor_ghostty`) and the
  theme matrix's `ghostty-truecolor` case (`tests/theme16/matrix.py`).
- **Escape in H returns to the mode H was entered from** (`src/edit/mode.lu`,
  `ed.lu`'s `h_origin`). sagitta's Esc law (`mode.c:130-175`) collapses an H
  selection and then always enters L. Here H notes its origin when it is
  entered from outside H (`h_origin_at_entry`): L, W, B or I, whichever the
  user was in, by every entry path — the `h` keys, Shift+arrows, `ed.mode.enter
  "H X"`, select all, a drag, a double or triple click. The origin is not the
  unit H borrows (`h.from`): Shift and a drag borrow the char unit from every
  mode, a double click W. Entering H again while in H, or from the prompt
  opened in H, keeps the first origin; any other mode (E, F) gives L. Escape
  in H collapses as C's does, then enters the origin. The Fletch spec's `esc`
  row (§3, "return to L mode") is sagitta's and stays byte for byte: in this
  port `esc` and the `)` closing `H( … )` are that Escape, so a replay
  leaves H the way the recorded session did. `d`, `c`, the case and indent
  actions and `ed.clip.*` still end in L. Rows: `src/edit_hmode_test.lu`
  cases 13-18, and `tests/selection/run.py`'s `escape-origin-I`, `-W`, `-B`
  through `tools/editing-row` (`selection-adopted-rows`). One C golden
  moves, at its quit and not in its frame: `s17_h_c_extends_by_character`
  enters H from Insert, and C's quit helper sends one Escape and then `:`,
  which here would land in Insert. It is the one approved exit divergence
  (`tools/goldens-exit-divergences.txt`): C's own snapshot comparison runs
  unchanged, the row's port keys (Escape) are sent before the helper by a
  pinned edit of the copied harness's `ptc_allow_restore`
  (`tests/oracle-harness/exit-keys.json`, inert unless
  `YEW_PTY_EXIT_KEYS` is set), and the case must still exit cleanly.
- **Several carets move together; the first Escape keeps the primary**
  (`src/edit/multicursor.lu`'s `mc_move`, `invoke.lu`, `motion.lu`'s
  `line_goal`, `edit_cmds.lu`'s `move_vertical`, `mode.lu`, issue 211).
  sagitta fans out buffer changes only (`ed.c:1678-1697`), so every motion
  moves the primary alone, and its Esc law touches the carets only in H.
  Here a motion over several carets (the `ed.move.*` families, the page
  keys, `ed.sel.extend.*`) runs its handler for the primary first, exactly
  as one caret, then for each other caret named by `cs.active`, then
  normalizes the set; the recorder sees one event. A vertical motion leaves a
  caret on the first or last line (display row, with wrap) where it is, where
  one caret in L goes to the start or end of the text as in C. `line_goal`
  reads the caret being moved. The page keys move every other caret by the
  primary's line delta. With wrap on, the window's one display-column goal
  stays the primary's and the others aim at their current display column
  (no per-caret wrap goal: no `Cursor` field is added). After the command
  line and a prompt, Escape over several carets keeps the primary (anchor,
  goal and selection stack included) and stops: no mode change, no job
  output put away. A recorded `esc` and a Fletch `)` are that Escape. Rows:
  `src/edit_caret_group_test.lu`, the `carets-*` rows of `tools/editing-row`
  (legacy and kitty Escape), and moved rows in `src/edit_cursor_add_test.lu`,
  `src/edit_cursor_command_primary_test.lu` and `src/edit_hmode_test.lu`
  (case 2: C's `test_hmode.c:131-165` leaves H on the first Escape). The
  LSP rows `lspw_multicursor` and `lspf_mirror_sync` read two carets' screens
  in Insert and send Escape twice, so the C editor and this port pass
  through the same screens. Three C goldens move, each with several carets
  in its frame, and are listed in `tools/goldens-divergences.txt`:
  `s17_secondary_cursors_draw_at_eol` (Right moves every lifted caret),
  `s17_multicursor_typing_is_simultaneous` (the Escape keeps Insert and one
  caret) and `s17_one_undo_reverts_multicursor_typing` (that Escape keeps
  Insert, so its `u` is typed; `carets-one-undo-after-collapse` keeps the
  golden's intent with a second Escape).
- **Ctrl+C, Ctrl+X and Ctrl+V on yew's own register: `ed.sel.copy`,
  `ed.sel.cut`, `ed.sel.paste`** (`src/edit/sel_actions.lu`,
  `cmdtab_yew.lu`, `runtime/init.fl`, `ctxrows.lu`). sagitta binds these keys,
  and its menu's Cut, Copy and Paste, to the system clipboard (`ed.clip.*`),
  so with no clipboard tool, or over ssh, a paste fails. Here the defaults
  in I and H, Ctrl+V in L, W and B, and the menu's three rows name three
  commands on the unnamed register, which always answers. `ed.sel.copy` is
  `ed.clip.copy`'s capture (the register, `0`, the ring and a queued system
  write); `ed.sel.cut` is `ed.clip.cut`'s, then the mode H was entered from;
  `ed.sel.paste` puts the register over every H selection (then the origin)
  or at every caret, a block as its rows joined by newlines, one PASTE step;
  an empty register says so and changes nothing. `ed.clip.*` keep their
  system meaning by name, and the prompt (E) keeps its system keys. The
  recorder writes `sel_copy`, `sel_cut`, `sel_paste`, which sagitta and
  older port builds refuse at load, as with `Hw`. The binding changes are
  declared in `tests/runtime-defaults.delta.json`. Rows:
  `src/edit_sel_actions_test.lu` cases 30-37, `src/edit_runtime_defaults_test.lu`,
  and `tests/selection/run.py`'s `cut-origin-I`, `copy-internal-paste` and
  `cut-internal-paste` through `tools/editing-row`.
- **A selection that stands apart** (`src/edit/draw.lu`, `src/term/render.lu`,
  `runtime/themes/quiver-*.fl`). sagitta paints a selection in its theme's
  `sel` background (`draw.c:342-356`), and quiver-dark's #2c313a beside the
  document's #12141a is 1.41:1 in truecolor and 1.42:1 at 256 colours (236
  beside 233): on a supported terminal it reads as no selection. Here
  quiver-dark selects in #34507a (2.26:1 in truecolor, 3.10:1 at 256 colours)
  and quiver-light in #84b0f4 (2.21:1 against white); the tab and menu roles
  keep #2c313a. quiver-dark and quiver-light are C's files, so each
  carries its one changed `sel` row as a declared delta
  (`tests/runtime-theme-colours.delta.json`): `tools/check-runtime` applies the
  rows to C's copy and compares the result to the port's byte for byte
  (`tools/check-theme-delta`, rows in `tools/check-theme-delta-test.py`);
  quiver-16 is this port's own. In 256 colours and truecolor `draw_sel_style` also
  has a floor: a selection background under 2.0:1 against the theme's UI
  background, as the tier shows the two (`term.render_contrast_x100`, WCAG
  relative luminance, rounded), or either one unset, turns reverse, so a theme
  cannot bring the blank back. In 16 colours a selection keeps its reverse
  floor over the theme's own background, as before. quiver-16, the 16-colour
  theme, keeps #2c313a, which is ANSI black there, so the console shows a
  selection black on light grey as before: #34507a would be ANSI cyan, sent
  back as the text's colour under reverse (about 2.5:1 on the light grey).
  `tests/theme16/check.py` states this as the one UI row quiver-16 does not
  share with quiver-dark. The prompt's selection shares the style. Rows:
  `tests/selection/run.py`'s five `selection-sgr-*` rows (Ghostty, Ghostty over
  ssh, xterm-256color, the PAX console, NO_COLOR: the SGR bytes behind each
  selected cell) through `tools/editing-row`, the stands-apart and quiver-16
  cases of `src/edit_selection_visibility_test.lu`, and `src/term_render_test.lu`.
  C's PTY goldens run the editor with C's runtime, whose selection is still
  #2c313a, so there the floor shows a selection in reverse: sixteen cases move,
  only in their selected cells. Thirteen are new approved frame divergences in
  `tools/goldens-divergences.txt` and three refresh their port snapshots; C's
  goldens stay pinned by digest. `s17_h_c_extends_by_character` is now in both
  tables: `tools/goldens-pty.py` runs a case in both once, alone in the shadow
  tree against its port snapshot with its exit keys, and prints both lines.
  The runner's `YEW_PTY_EXCLUDE` matches substrings, so a case run alone
  excludes only the other names that hold its own, and a plain case whose
  name holds a listed one (`s57_13_doc_menu_ascii` and `_nocolor` hold
  `s57_13_doc_menu`) runs once more, alone, after the plain run.
