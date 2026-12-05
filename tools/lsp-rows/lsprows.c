/*
 * #111: the LSP client's oracle rows. PTY sessions in which C yew (at
 * sagitta.pin) and the port each open the same `.lu` files against the
 * same language server, written over sagitta's own PTY harness at
 * 9ace98c2 (tests/pty/harness.c and the helpers of tests/pty/registry.c,
 * included whole as tools/trials/trials.c includes it). Never a golden:
 * the runner is this file's own main (tests/pty/runner.c's would hold
 * each case to a golden), each case runs twice, and every screen it
 * keeps (snapshot_write's format, the goldens' own) lands under
 * $YEW_LSPROW_OUT/run1 and run2; tools/run-lsp-rows holds the two runs
 * to each other and the C run's screens to the port's. Each case also
 * checks what it is about on the screen itself, so a binary without the
 * client fails by name.
 *
 * The real server: `wolf lsp` at yew's pin, found on the child's PATH
 * ($YEW_LSPROW_PATH) through C's compiled default row (client.c:89):
 *
 *   lspw_open_diag     a type error: the gutter sign, the underline and
 *                      the E:1 badge; ed.lsp.diag_next puts the cursor on
 *                      it and the hint on the statusline; ed.lsp.
 *                      diagnostics lists it
 *   lspw_edit_undo     an edit that breaks the file brings the error,
 *                      undo takes it away (the server's view follows)
 *   lspw_multicursor   one insert at two cursors breaks two lines (E:2,
 *                      read in Insert); undo mends both
 *   lspw_open_diag_lategit  lspw_open_diag with C yew's repository
 *                      discovery (two git calls) held by tools/lsp-rows/
 *                      lategit/git: answered before the badge in run 2 and
 *                      only once the list is open in run 1, as a fast host
 *                      and a slow one order them (#123)
 *
 * The error paths: tools/lsp-rows/fakeserver.py ($YEW_LSPROW_PYTHON,
 * $YEW_LSPROW_FAKE), configured as the `wolf` server by --config:
 *
 *   lspf_mirror_sync   incremental sync in UTF-16 over edits, a non-BMP
 *                      line, undo and two cursors; on save the server
 *                      compares its view with the file and says so
 *   lspf_crash         the server dies on save; at the editor's next
 *                      turn the client restarts it and the second
 *                      server's diagnostic arrives
 *   lspf_malformed     on save, a frame whose header is not a length: the
 *                      transport is dropped and the server restarted
 *   lspf_slow          initialize answered 1.5 s late: the editor takes
 *                      keys meanwhile, then syncs what was typed
 *   lspf_hang          initialize never answered: the deadline fires and
 *                      the editor quits without waiting on the server
 *   lspf_deaf_quit     shutdown and exit never answered: quitting is
 *                      bounded (client.c:1366-1410: 500 ms, then KILL)
 *
 * #112's rows, over `wolf lsp`:
 *
 *   lspw_goto_def      ed.lsp.goto_def from a call to its definition
 *   lspw_goto_def_file the definition in the package's other file, opened
 *   lspw_goto_unsupported  ed.lsp.goto_decl: wolf lsp has no declaration
 *   lspw_references    the two-row references picker, then closed
 *   lspw_symbols       the document symbol picker
 *   lspw_hover         the hover panel below the definition's name, then
 *                      esc
 *   lspw_rename        g R: the prompt, the summary panel, applied
 *
 * and over the fake server's feature modes:
 *
 *   lspf_null          null definition, hover and symbols: the sentences
 *   lspf_error         error replies dropped silently
 *   lspf_stale         a hover answered after the document changed
 *   lspf_deadline      a definition answered past its deadline: ignored
 *   lspf_partial       one capability: the others refused by name
 *   lspf_highlight     read and write highlights after the idle wait
 *   lspf_signature     "(" typed: the signature panel above the cursor
 *   lspf_rename_files  a rename over the open file and one not open: the
 *                      summary, then applied to both buffers
 *
 * and C's own rename sessions (tests/pty/registry.c's sagitta 47 cases), whose
 * goldens also hold the document's syntax colouring (the highlighting port's):
 *
 *   lspg_rename_summary      the summary panel over a dirty file
 *   lspg_rename_apply        Enter: applied, the sentence
 *   lspg_rename_unknown_key  another key closes the confirmation
 *
 * #114's rows: wolf lsp with no setup at all (no --config: the harness's
 * own XDG_CONFIG_HOME holds no init.fl), through the default keys, and
 * the keys help:
 *
 *   lspw_keys_default  K over add's definition: the hover panel; g d from
 *                      the call: the definition's line
 *   lspw_keys_bare     the same over a lone notes/bare.lu, no wolf.pkg and
 *                      no .git in the workspace
 *   lspf_bare_root     the fake server as the wolf row: the root the
 *                      client gives a lone notes/bare.lu is the workspace
 *                      root (the startup cwd), not the file's directory
 *   lspw_keys_help     the port: ESC ? (Alt-? as a legacy terminal sends
 *                      it, the dumb profile, PAX's console) opens the keys
 *                      help; typing lsp.goto leaves the four gotos; esc
 *                      closes it; :ed.keys opens it again. C has neither:
 *                      its half holds that ESC ? opens nothing and that
 *                      :ed.keys is an unknown command
 *
 * Build and run: tools/run-lsp-rows.
 */
#define yew_pty_cases yew_pty_cases_registry
#include "registry.c"
#undef yew_pty_cases

#include <sys/stat.h>
#include <ftw.h>

/* Which of a case's two runs is executing (1 or 2): its screens go to
 * $YEW_LSPROW_OUT/run<N>/. */
static unsigned lsprow_run = 1U;

/* Quiet after a semantic wait: the frame that follows the server's
 * message is complete and nothing else is pending. */
#define LSPROW_QUIET_MS 300

static void lsprow_dump(PtyCtx *c, const char *label)
{
    const char *out = getenv("YEW_LSPROW_OUT");
    char path[PATH_MAX];
    Bytebuf screen;
    int n;

    if (c->failed || out == NULL || out[0] == '\0')
        return;
    n = snprintf(path, sizeof(path), "%s/run%u/%s.%s.snap", out,
                 lsprow_run, c->test->name, label);
    if (n <= 0 || (size_t)n >= sizeof(path)) {
        ptc_check(c, false, "lsp row screen path overflow");
        return;
    }
    bytebuf_init(&screen);
    snapshot_write(&c->vt, &screen);
    if (!write_bytes(path, screen.data, screen.len))
        ptc_check(c, false, "could not keep the lsp row screen");
    bytebuf_free(&screen);
    if (getenv("YEW_LSPROW_RAW") != NULL) {
        n = snprintf(path, sizeof(path), "%s/run%u/%s.%s.raw", out,
                     lsprow_run, c->test->name, label);
        if (n > 0 && (size_t)n < sizeof(path))
            (void)write_bytes(path, c->raw.data, c->raw.len);
    }
}

/* Preserve the actual saved file for an independent editing-intent oracle.
 * A server whose own view matches its own disk is not that oracle. */
static void lsprow_keep_saved(PtyCtx *c)
{
    const char *out = getenv("YEW_LSPROW_OUT");
    char input[PATH_MAX], output[PATH_MAX];
    Bytebuf bytes;
    FILE *f;
    int n, m, ch;
    bool ok;

    if (c->failed || out == NULL || out[0] == '\0')
        return;
    n = snprintf(input, sizeof(input), "%s/src/main.lu", c->workspace_dir);
    m = snprintf(output, sizeof(output), "%s/run%u/%s.saved", out,
                 lsprow_run, c->test->name);
    if (n <= 0 || (size_t)n >= sizeof(input) ||
        m <= 0 || (size_t)m >= sizeof(output)) {
        ptc_check(c, false, "saved-byte receipt path overflow");
        return;
    }
    f = fopen(input, "rb");
    if (f == NULL) {
        ptc_check(c, false, "could not read saved document for intent check");
        return;
    }
    bytebuf_init(&bytes);
    while ((ch = fgetc(f)) != EOF)
        bytebuf_push_u8(&bytes, (u8)ch);
    ok = !ferror(f);
    if (fclose(f) != 0)
        ok = false;
    if (ok)
        ok = write_bytes(output, bytes.data, bytes.len);
    ptc_check(c, ok, "could not retain actual saved document bytes");
    bytebuf_free(&bytes);
}

/* A wait that failed prints the screen it gave up on (the snapshot's text
 * section, the cursor first), so a red row says what it saw. */
static void lsprow_show_failure(PtyCtx *c)
{
    static const PtyCase *shown_test;
    static unsigned shown_run;
    Bytebuf screen;
    const char *text;
    const char *style;

    /* Once a run: the waits after the first failure fail at once. */
    if (!c->failed || (shown_test == c->test && shown_run == lsprow_run))
        return;
    shown_test = c->test;
    shown_run = lsprow_run;
    bytebuf_init(&screen);
    snapshot_write(&c->vt, &screen);
    bytebuf_push_u8(&screen, 0U);
    text = strstr((const char *)screen.data, "--- text\n");
    style = text != NULL ? strstr(text, "--- style") : NULL;
    (void)fprintf(stderr, "lsp-row: %s: the screen (cursor row %d, column %d):\n",
                  c->test->name, c->vt.cur_r, c->vt.cur_c);
    if (text != NULL && style != NULL)
        (void)fprintf(stderr, "%.*s", (int)(style - text), text);
    bytebuf_free(&screen);
}

static void lsprow_wait(PtyCtx *c, const char *text, const char *failure)
{
    s47_wait_screen(c, text, failure);
    lsprow_show_failure(c);
    ptc_settle(c, LSPROW_QUIET_MS);
}

static bool lsprow_screen_lacks(const PtyCtx *c, const void *arg)
{
    return !s43_screen_contains(&c->vt, (const char *)arg);
}

static void lsprow_wait_gone(PtyCtx *c, const char *text, const char *failure)
{
    ptc_wait_until(c, lsprow_screen_lacks, text, failure);
    lsprow_show_failure(c);
    ptc_settle(c, LSPROW_QUIET_MS);
}

static void lsprow_command(PtyCtx *c, const char *command)
{
    ptc_keys(c, ":");
    ptc_settle(c, 0);
    ptc_bytes(c, command);
    ptc_keys(c, "enter");
}

static bool lsprow_write(PtyCtx *c, const char *rel, const char *text)
{
    char path[PATH_MAX];
    int n = snprintf(path, sizeof(path), "%s/%s", c->workspace_dir, rel);

    if (n <= 0 || (size_t)n >= sizeof(path) ||
        !write_bytes(path, (const u8 *)text, strlen(text))) {
        ptc_check(c, false, "could not write an lsp row fixture");
        return false;
    }
    return true;
}

/* A wolf package in the case's workspace: wolf.pkg and src/main.lu. */
static bool lsprow_package(PtyCtx *c, const char *main_lu)
{
    char src[PATH_MAX];
    int n;

    if (c->workspace_dir == NULL) {
        ptc_check(c, false, "lsp row lacks a workspace");
        return false;
    }
    n = snprintf(src, sizeof(src), "%s/src", c->workspace_dir);
    if (n <= 0 || (size_t)n >= sizeof(src) ||
        (mkdir(src, 0700) != 0 && errno != EEXIST)) {
        ptc_check(c, false, "could not create the lsp row package");
        return false;
    }
    c->exec_path = getenv("YEW_LSPROW_PATH");
    return lsprow_write(c, "wolf.pkg",
                        "[package]\nname = \"rows\"\nversion = \"0.1.0\"\n") &&
           lsprow_write(c, "src/main.lu", main_lu);
}

/* Every row's config turns the shadow (ghost text, runtime/init.fl:37)
 * off: its LSP provider is #112's, and C's repaints for it once the
 * server is ready (ed.c:2690-2691). */
static const char lsprow_shadow_off[] = "set({\"shadow.enable\": false})\n";

static bool lsprow_config(PtyCtx *c, const char *extra, char *config,
                          size_t cap)
{
    char source[PATH_MAX * 4U];
    int n = snprintf(config, cap, "%s/rows.fl", c->state_dir);
    int m = snprintf(source, sizeof(source), "%s%s", lsprow_shadow_off,
                     extra);

    if (n <= 0 || (size_t)n >= cap || m <= 0 || (size_t)m >= sizeof(source) ||
        !write_bytes(config, (const u8 *)source, (size_t)m)) {
        ptc_check(c, false, "could not write the lsp row config");
        return false;
    }
    return true;
}

/* No `lsp` binding: the table is C's compiled default (client.c:76-98),
 * `wolf lsp` for the `wolf` language. */
static void lsprow_open(PtyCtx *c)
{
    char config[PATH_MAX];

    if (!lsprow_config(c, "", config, sizeof(config)))
        return;
    ptc_spawn(c, ptc_yew_bin(c), "--config", config, "src/main.lu", NULL);
    ptc_wait_kitty_push(c, 21U);
}

/* No --config at all: the editor as a user starts it, `FILE` opened. The
 * harness's XDG_CONFIG_HOME is the state directory, which holds no
 * init.fl. */
static void lsprow_open_plain(PtyCtx *c, const char *file, bool kitty)
{
    ptc_spawn(c, ptc_yew_bin(c), file, NULL);
    if (kitty)
        ptc_wait_kitty_push(c, 21U);
}

static void lsprow_open_fake_file(PtyCtx *c, const char *mode, int timeout_ms,
                                  const char *file);

/* The fake server as the `wolf` row of init.fl's table, opened. */
static void lsprow_open_fake(PtyCtx *c, const char *mode, int timeout_ms)
{
    lsprow_open_fake_file(c, mode, timeout_ms, "src/main.lu");
}

/* The same, over FILE. */
static void lsprow_open_fake_file(PtyCtx *c, const char *mode, int timeout_ms,
                                  const char *file)
{
    const char *python = getenv("YEW_LSPROW_PYTHON");
    const char *fake = getenv("YEW_LSPROW_FAKE");
    char config[PATH_MAX];
    char source[PATH_MAX * 4U];
    int n;

    if (python == NULL || fake == NULL) {
        ptc_check(c, false, "YEW_LSPROW_PYTHON and YEW_LSPROW_FAKE unset");
        return;
    }
    n = snprintf(source, sizeof(source),
                 "let lsp = {servers: {wolf: {id: \"fake\", cmd: \"%s\", "
                 "args: [\"%s\", \"%s\", \"%s/fake.marker\"], "
                 "roots: [\"wolf.pkg\"], init_options: nil, "
                 "init_timeout_ms: %d}}}\n",
                 python, fake, mode, c->state_dir, timeout_ms);
    if (n <= 0 || (size_t)n >= sizeof(source)) {
        ptc_check(c, false, "lsp row config overflow");
        return;
    }
    if (!lsprow_config(c, source, config, sizeof(config)))
        return;
    ptc_spawn(c, ptc_yew_bin(c), "--config", config, file, NULL);
    ptc_wait_kitty_push(c, 21U);
}

static const char lsprow_typed_error[] =
    "fn main() -> int {\n"
    "    let x: int = \"three\"\n"
    "    x\n"
    "}\n";

static const char lsprow_clean[] =
    "fn main() -> int {\n"
    "    let x: int = 3\n"
    "    x\n"
    "}\n";

static const char lsprow_two_lets[] =
    "fn main() -> int {\n"
    "    let a: int = 1\n"
    "    let b: int = 2\n"
    "    a + b\n"
    "}\n";

/* The footer's command line: `:` at the start of the screen's last row. */
static bool lsprow_footer_is_cmdline(const PtyCtx *c, const void *arg)
{
    const VtCell *cell;

    (void)arg;
    if (c->vt.cells == NULL || c->vt.rows < 1 || c->vt.cols < 1)
        return false;
    cell = &c->vt.cells[(size_t)(c->vt.rows - 1) * (size_t)c->vt.cols];
    return cell->nb == 1U && cell->g[0] == (u8)':';
}

/* A picker the command line opened, waited for as any repaint draws it.
 * The frame that opens it draws the footer before the picker opens its
 * filter line, the editor's one command line (ed.c:2728-2748, picker.c:
 * 204-210 and 963-965; the port's draw.lu:1299-1313): there the footer is
 * still the message row, and the next frame that redraws the footer draws
 * the command line in it too (draw.c:1071-1072). C yew redraws the footer
 * by itself whenever a job starts or ends (loop.c:615-621), its repository
 * discovery's git calls among them, which a slow runner's git can finish
 * after the picker opened (#123). So the step waits for the count, presses
 * HOME (on row 0, where the picker opens, it moves nothing and repaints the
 * whole screen in both editors: picker.c:790-793, picker.lu:1081-1085) and
 * waits for the footer's command line. Any later repaint draws the same
 * frame. */
static void lsprow_wait_list(PtyCtx *c, const char *count, const char *failure)
{
    s47_wait_screen(c, count, failure);
    lsprow_show_failure(c);
    ptc_keys(c, "home");
    ptc_wait_until(c, lsprow_footer_is_cmdline, NULL,
                   "the list's repaint never drew the footer's command line");
    lsprow_show_failure(c);
    ptc_settle(c, LSPROW_QUIET_MS);
}

static bool lsprow_is_port(void);
static void lsprow_wait_ready(PtyCtx *c, const char *id);

/* #123: the late-git row's PATH, tools/lsp-rows/lategit first
 * ($YEW_LSPROW_LATEGIT), so its git holds each call until the case opens
 * the gate. */
static bool lsprow_lategit_path(PtyCtx *c)
{
    static char path[PATH_MAX * 2U];
    const char *shim = getenv("YEW_LSPROW_LATEGIT");
    const char *rest = getenv("YEW_LSPROW_PATH");
    int n;

    if (shim == NULL || rest == NULL) {
        ptc_check(c, false, "YEW_LSPROW_LATEGIT and YEW_LSPROW_PATH unset");
        return false;
    }
    n = snprintf(path, sizeof(path), "%s:%s", shim, rest);
    if (n <= 0 || (size_t)n >= sizeof(path)) {
        ptc_check(c, false, "the late-git row's PATH overflows");
        return false;
    }
    c->exec_path = path;
    return true;
}

/* The shim's receipt names the discovery's last call, `rev-parse`
 * (git.c:1572-1576), once the real git has answered it. */
static bool lsprow_git_answered(const PtyCtx *c, const void *arg)
{
    char path[PATH_MAX];
    Bytebuf got;
    bool found;
    int n = snprintf(path, sizeof(path), "%s/git.receipt", c->state_dir);

    (void)arg;
    if (n <= 0 || (size_t)n >= sizeof(path))
        return false;
    bytebuf_init(&got);
    found = read_path_bytes(path, &got);
    if (found) {
        bytebuf_push_u8(&got, 0U);
        found = strstr((const char *)got.data, " rev-parse ") != NULL;
    }
    bytebuf_free(&got);
    return found;
}

/* The shim's gate, opened on every path so that no call outlives the
 * case. */
static bool lsprow_git_gate(PtyCtx *c)
{
    char path[PATH_MAX];
    int n = snprintf(path, sizeof(path), "%s/git.gate", c->state_dir);

    return n > 0 && (size_t)n < sizeof(path) &&
           write_bytes(path, (const u8 *)"open\n", 5U);
}

/* Open the gate; in C, wait until the discovery has answered. The port
 * has no git module yet (src/mod/git/ is #120's): nothing of it calls the
 * shim. */
static void lsprow_git_release(PtyCtx *c)
{
    if (!lsprow_git_gate(c)) {
        ptc_check(c, false, "could not open the late git's gate");
        return;
    }
    if (!lsprow_is_port())
        ptc_wait_until(c, lsprow_git_answered, NULL,
                       "C yew's repository discovery never answered");
    lsprow_show_failure(c);
}

/* lspw_open_diag, and with LATEGIT its late-git twin. C yew's repository
 * discovery (git.c:1481-1483, :1572-1576) starts at its first idle turn,
 * and its jobs redraw the footer (loop.c:615-621). Run 2 lets it answer
 * before the badge, as a fast host does; run 1 holds it until the list is
 * open, as a slow runner's git can: the list's screen must not depend on
 * which. */
static void lsprow_open_diag(PtyCtx *c, bool lategit)
{
    if (!lsprow_package(c, lsprow_typed_error) ||
        (lategit && !lsprow_lategit_path(c)))
        return;
    lsprow_open(c);
    if (lategit && lsprow_run == 2U)
        lsprow_git_release(c);
    lsprow_wait(c, "E:1", "wolf lsp's diagnostic never reached the badge");
    lsprow_dump(c, "1-open");
    lsprow_command(c, "ed.lsp.diag_next");
    /* The hint is the message's first line (message.c:108-138). */
    lsprow_wait(c, "this is `str`", "diag_next did not show the hint");
    /* Screen row 0 is the tab strip. */
    ptc_check(c, c->vt.cur_r == 2U, "diag_next did not reach line 2");
    lsprow_dump(c, "2-next");
    lsprow_command(c, "ed.lsp.diagnostics");
    if (lategit && lsprow_run == 1U) {
        s47_wait_screen(c, "1/1", "the diagnostic list never showed its one row");
        lsprow_git_release(c);
    }
    lsprow_wait_list(c, "1/1", "the diagnostic list never showed its one row");
    lsprow_dump(c, "3-list");
    /* The picker's footer: the alias hint for the long command name
     * covers its title row in both editors. */
    ptc_check(c, s43_screen_contains(&c->vt, "tab scope"),
              "the diagnostic list did not open");
    if (lategit)
        (void)lsprow_git_gate(c);
    ptc_keys(c, "esc");
    ptc_settle(c, LSPROW_QUIET_MS);
    force_quit(c);
}

static void case_lspw_open_diag(PtyCtx *c)
{
    lsprow_open_diag(c, false);
}

static void case_lspw_open_diag_lategit(PtyCtx *c)
{
    lsprow_open_diag(c, true);
}

static void case_lspw_edit_undo(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_clean))
        return;
    lsprow_open(c);
    /* Kept once the server is ready: `wolf` alone is also the initializing
     * badge's (`wolf…`), whose ellipsis stays until a repaint. */
    lsprow_wait_ready(c, "wolf");
    lsprow_dump(c, "1-open");
    ptc_keys(c, "down down end i y esc");
    lsprow_wait(c, "E:1", "the edit's error never came back from wolf lsp");
    lsprow_dump(c, "2-edit");
    ptc_keys(c, "u");
    lsprow_wait_gone(c, "E:1", "undo did not clear wolf lsp's error");
    lsprow_dump(c, "3-undo");
    force_quit(c);
}

static void case_lspw_multicursor(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_two_lets))
        return;
    lsprow_open(c);
    lsprow_wait(c, "wolf", "the wolf server never showed on the statusline");
    ptc_keys(c, "down");
    ptc_settle(c, 0);
    lsprow_command(c, "ed.cursor.add.below");
    ptc_settle(c, LSPROW_QUIET_MS);
    /* The two errors are read while Insert still holds both carets: in
     * this port the first Escape over several carets keeps only the
     * primary and stays in Insert, and the second leaves it. Both editors
     * pass through the same screens with these keys. */
    ptc_keys(c, "i z");
    lsprow_wait(c, "E:2", "two cursors' insert did not bring two errors");
    lsprow_dump(c, "1-two");
    ptc_keys(c, "esc esc u");
    lsprow_wait_gone(c, "E:2", "undo did not mend both lines");
    lsprow_dump(c, "2-undo");
    force_quit(c);
}

static const char lsprow_mirror_text[] =
    "fn main() -> int {\n"
    "    // \xf0\x9d\x84\x9e clef\n"
    "    let a: int = 1\n"
    "    let b: int = 2\n"
    "    a + b\n"
    "}\n";

static void case_lspf_mirror_sync(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_mirror_text))
        return;
    lsprow_open_fake(c, "mirror", 30000);
    lsprow_wait(c, "fake", "the fake server never showed on the statusline");
    /* After the clef (a surrogate pair in UTF-16), an insert. */
    ptc_keys(c, "down end i ! esc");
    ptc_settle(c, LSPROW_QUIET_MS);
    /* A deletion across a line join. */
    ptc_keys(c, "down end i delete esc");
    ptc_settle(c, LSPROW_QUIET_MS);
    /* Two cursors. */
    lsprow_command(c, "ed.cursor.add.below");
    ptc_settle(c, LSPROW_QUIET_MS);
    /* Two Escapes: one caret, then out of Insert in this port; out of
     * Insert, then nothing, in C. Either way the next key is the undo. */
    ptc_keys(c, "i q esc esc");
    ptc_settle(c, LSPROW_QUIET_MS);
    ptc_keys(c, "u");
    ptc_settle(c, LSPROW_QUIET_MS);
    lsprow_command(c, "ed.cursor.collapse");
    ptc_settle(c, LSPROW_QUIET_MS);
    ptc_keys(c, "i w esc s g g");
    lsprow_wait(c, "view ", "the fake server never answered the save");
    ptc_check(c, s43_screen_contains(&c->vt, "view matches disk"),
              "the server's view differs from the saved buffer");
    lsprow_dump(c, "1-saved");
    lsprow_keep_saved(c);
    force_quit(c);
}

static bool lsprow_fake_marked(const PtyCtx *c, const void *arg);

/* Save (the fake's trigger: it writes its marker, then dies or breaks its
 * transport), then turns until the second server's diagnostic shows. C
 * restarts a dead server at the editor's first turn once the restart's
 * 250 ms delay has passed (client.c:766-797), and its loop wakes for a
 * running job's deadline only (job.c:1879-1915), so the row gives it
 * turns: an ESC (nothing in N mode) each, after 250 ms of quiet, as
 * lsprow_wait_ready nudges the badge. Not one key after a fixed 600 ms,
 * which a slow host's late crash could beat. */
static void lsprow_after_trigger(PtyCtx *c)
{
    int tries;

    ptc_keys(c, "s");
    ptc_wait_until(c, lsprow_fake_marked, NULL,
                   "the save never reached the fake server");
    for (tries = 0; tries < 40 && !c->failed &&
                    !s43_screen_contains(&c->vt, "after the restart");
         tries++) {
        ptc_keys(c, "esc");
        ptc_settle(c, 250);
    }
    lsprow_wait(c, "after the restart",
                "the restarted server's diagnostic never arrived");
}

static void case_lspf_crash(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_clean))
        return;
    lsprow_open_fake(c, "crash", 30000);
    lsprow_wait(c, "before the crash",
                "the first server's diagnostic never arrived");
    lsprow_dump(c, "1-before");
    lsprow_after_trigger(c);
    lsprow_dump(c, "2-after");
    force_quit(c);
}

static void case_lspf_malformed(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_clean))
        return;
    lsprow_open_fake(c, "malformed", 30000);
    lsprow_wait(c, "before the crash",
                "the first server's diagnostic never arrived");
    lsprow_dump(c, "1-before");
    lsprow_after_trigger(c);
    lsprow_dump(c, "2-after");
    force_quit(c);
}

static void case_lspf_slow(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_clean))
        return;
    lsprow_open_fake(c, "slow", 30000);
    ptc_keys(c, "i a b c esc");
    s47_wait_screen(c, "abcfn main", "the editor did not take keys while "
                                      "initialize was pending");
    lsprow_dump(c, "1-pending");
    /* The 1.5 s reply, waited for as the feature rows wait for theirs:
     * the badge without its ellipsis, which keeps it until the next
     * repaint (registry.c:9886-9888 says as much of C), so an ESC (nothing
     * in N mode) is the repaint asked for. Then the save. */
    lsprow_wait_ready(c, "fake");
    ptc_keys(c, "s g g");
    lsprow_wait(c, "view ", "the late server never answered the save");
    ptc_check(c, s43_screen_contains(&c->vt, "view matches disk"),
              "the late server's view differs from the saved buffer");
    lsprow_dump(c, "2-saved");
    force_quit(c);
}

/* Past the initialize deadline: the server is still the buffer's (its
 * badge), no longer initializing (no ellipsis) and no longer a job (no
 * <1> badge): killed, and nothing said (client.c:833-844). */
static bool lsprow_hang_ended(const PtyCtx *c, const void *arg)
{
    (void)arg;
    return s43_screen_contains(&c->vt, "fake") &&
           !s43_screen_contains(&c->vt, "fake\xe2\x80\xa6") &&
           !s43_screen_contains(&c->vt, "\xe2\x9f\xa8" "1\xe2\x9f\xa9");
}

static void case_lspf_hang(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_clean))
        return;
    lsprow_open_fake(c, "hang", 1000);
    /* The deadline fires on the editor's clock and the kill's job exit
     * redraws the footer (loop.c:615-621): the row waits for that screen,
     * not for 2 s of quiet. */
    ptc_wait_until(c, lsprow_hang_ended, NULL,
                   "the initialize deadline did not end the server");
    lsprow_show_failure(c);
    ptc_settle(c, LSPROW_QUIET_MS);
    lsprow_dump(c, "1-deadline");
    force_quit(c);
}

static void case_lspf_deaf_quit(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_clean))
        return;
    lsprow_open_fake(c, "deaf", 30000);
    /* Ready (initialize answered), not 500 ms after the badge showed. */
    lsprow_wait_ready(c, "fake");
    ptc_keys(c, "s");
    lsprow_wait(c, "view matches disk", "the deaf server never answered the save");
    lsprow_dump(c, "1-ready");
    force_quit(c);
}

/* ---- #112: the features ------------------------------------------- */

/* The server's badge without its ellipsis: initialize answered. The badge
 * can lag a completed handshake until another event repaints it
 * (registry.c:9886-9888 says so of C), so a quiet ESC (nothing in N mode)
 * is the repaint the wait asks for. */
static bool lsprow_badge_ready(const PtyCtx *c, const void *arg)
{
    char busy[64];

    (void)snprintf(busy, sizeof(busy), "%s\xe2\x80\xa6", (const char *)arg);
    return s43_screen_contains(&c->vt, (const char *)arg) &&
           !s43_screen_contains(&c->vt, busy);
}

static void lsprow_wait_ready(PtyCtx *c, const char *id)
{
    int tries;

    s47_wait_screen(c, id, "the server never showed on the statusline");
    for (tries = 0; tries < 40 && !c->failed && !lsprow_badge_ready(c, id);
         tries++) {
        ptc_keys(c, "esc");
        ptc_settle(c, 250);
    }
    ptc_check(c, lsprow_badge_ready(c, id), "the server never became ready");
    lsprow_show_failure(c);
    ptc_settle(c, LSPROW_QUIET_MS);
}


static const char lsprow_calls[] =
    "fn add(a: int, b: int) -> int {\n"
    "    a + b\n"
    "}\n"
    "\n"
    "fn main() -> int {\n"
    "    add(1, 2)\n"
    "}\n";

static const char lsprow_twice_main[] =
    "fn main() -> int {\n"
    "    twice(4)\n"
    "}\n";

static const char lsprow_twice_util[] =
    "fn twice(x: int) -> int {\n"
    "    x * 2\n"
    "}\n";

static bool lsprow_cursor_on_row(const PtyCtx *c, const void *arg)
{
    return c->vt.cur_r == *(const int *)arg;
}

/* The cursor on screen row ROW (row 0 is the tab strip). */
static void lsprow_wait_row(PtyCtx *c, int row, const char *failure)
{
    ptc_wait_until(c, lsprow_cursor_on_row, &row, failure);
    lsprow_show_failure(c);
    ptc_settle(c, LSPROW_QUIET_MS);
}

/* The rows' gutter (compare.py's GUTTER): text column 0 is screen column
 * 6, and screen row 0 is the tab strip, so line N is screen row N. */
#define LSPROW_GUTTER 6

static bool lsprow_color_eq(YewColor a, YewColor b)
{
    return a.tag == b.tag &&
           (a.tag == YEW_COLOR_DEFAULT ||
            (a.r == b.r && a.g == b.g && a.b == b.b));
}

/* The cell at ROW, COL carries a mark the cell at ROW, PLAIN lacks: a
 * background or an underline, which on these rows' text only an overlay
 * sets (draw.c:606-639). */
static bool lsprow_cell_marked(const VtScreen *vt, int row, int col,
                               int plain)
{
    const VtCell *a;
    const VtCell *b;

    if (row < 0 || row >= vt->rows || col < 0 || col >= vt->cols ||
        plain < 0 || plain >= vt->cols || vt->cells == NULL)
        return false;
    a = &vt->cells[(size_t)row * (size_t)vt->cols + (size_t)col];
    b = &vt->cells[(size_t)row * (size_t)vt->cols + (size_t)plain];
    return !lsprow_color_eq(a->bg, b->bg) ||
           ((a->attrs ^ b->attrs) & YEW_ATTR_UNDERLINE) != 0;
}

/* Both of the fake's highlights drawn (fakeserver.py's `highlight`: line
 * 1's characters 0-2 and line 2's 4-5), each against a cell of its own
 * line outside it. Which span is the read and which the write is the
 * comparison's to hold, cell for cell: this waits on the frame only. */
static bool lsprow_highlit(const PtyCtx *c, const void *arg)
{
    (void)arg;
    return lsprow_cell_marked(&c->vt, 1, LSPROW_GUTTER + 0,
                              LSPROW_GUTTER + 3) &&
           lsprow_cell_marked(&c->vt, 2, LSPROW_GUTTER + 4,
                              LSPROW_GUTTER + 6);
}

static void lsprow_wait_highlit(PtyCtx *c, const char *failure)
{
    ptc_wait_until(c, lsprow_highlit, NULL, failure);
    lsprow_show_failure(c);
    ptc_settle(c, LSPROW_QUIET_MS);
}

/* The cursor at LINE:COL (1-based) by the statusline's position field:
 * each step of a row's walk is waited for, so a busy host cannot fold the
 * next command line into the last one. */
static void lsprow_wait_pos(PtyCtx *c, int line, int col)
{
    char pos[32];

    (void)snprintf(pos, sizeof(pos), "lf  %d:%d  ", line, col);
    lsprow_wait(c, pos, "the cursor did not reach its position");
}

/* N graphemes right from LINE:COL, one command each: the arrows move by
 * the mode's unit (L, a line: `<right>` is its end, runtime/init.fl:53),
 * and the rows need a column. */
static void lsprow_char_right(PtyCtx *c, int line, int col, int n)
{
    int i;

    for (i = 1; i <= n; i++) {
        lsprow_command(c, "ed.move.char.right");
        lsprow_wait_pos(c, line, col + i);
    }
}

/* On the call `add(1, 2)`: line 6, column 5 (1-based). */
static void lsprow_to_call(PtyCtx *c)
{
    ptc_keys(c, "down down down down down");
    lsprow_wait_pos(c, 6, 1);
    lsprow_char_right(c, 6, 1, 4);
}

static void case_lspw_goto_def(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open(c);
    lsprow_wait_ready(c, "wolf");
    lsprow_to_call(c);
    lsprow_dump(c, "1-call");
    lsprow_command(c, "ed.lsp.goto_def");
    lsprow_wait_row(c, 1, "goto_def did not reach add's definition");
    lsprow_dump(c, "2-def");
    force_quit(c);
}

static void case_lspw_goto_def_file(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_twice_main) ||
        !lsprow_write(c, "src/util.lu", lsprow_twice_util))
        return;
    lsprow_open(c);
    lsprow_wait_ready(c, "wolf");
    ptc_keys(c, "down");
    lsprow_wait_pos(c, 2, 1);
    lsprow_char_right(c, 2, 1, 4);
    lsprow_command(c, "ed.lsp.goto_def");
    lsprow_wait(c, "x * 2", "goto_def did not open the other file");
    lsprow_dump(c, "1-util");
    force_quit(c);
}

static void case_lspw_goto_unsupported(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open(c);
    lsprow_wait_ready(c, "wolf");
    lsprow_to_call(c);
    lsprow_command(c, "ed.lsp.goto_decl");
    lsprow_wait(c, "wolf does not support declaration",
                "goto_decl did not say the capability is missing");
    lsprow_dump(c, "1-decl");
    force_quit(c);
}

static void case_lspw_references(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open(c);
    lsprow_wait_ready(c, "wolf");
    lsprow_char_right(c, 1, 1, 3);
    lsprow_command(c, "ed.lsp.references");
    lsprow_wait_list(c, "2/2", "the references picker never showed two rows");
    lsprow_dump(c, "1-picker");
    ptc_keys(c, "esc");
    lsprow_wait_gone(c, "up/down move", "esc did not close the references picker");
    lsprow_dump(c, "2-closed");
    force_quit(c);
}

static void case_lspw_symbols(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open(c);
    lsprow_wait_ready(c, "wolf");
    lsprow_command(c, "ed.lsp.symbols");
    lsprow_wait_list(c, "2/2", "the symbol picker never showed two rows");
    lsprow_dump(c, "1-picker");
    ptc_keys(c, "esc");
    lsprow_wait_gone(c, "up/down move", "esc did not close the symbol picker");
    force_quit(c);
}

static void case_lspw_hover(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open(c);
    lsprow_wait_ready(c, "wolf");
    /* On the definition's name: wolf lsp answers `fn add` there (on the
     * call it answers the call's type). The document holds that text
     * too, so the wait is on the panel's title with its corner: the typed
     * command line (`:ed.lsp.hover`) holds the bare word, and a wait on it
     * could pass before the command ran. */
    lsprow_char_right(c, 1, 1, 3);
    lsprow_command(c, "ed.lsp.hover");
    lsprow_wait(c, "\xe2\x94\x8c hover", "the hover panel never opened");
    lsprow_dump(c, "1-panel");
    ptc_keys(c, "esc");
    lsprow_wait_gone(c, "\xe2\x94\x8c hover", "esc did not close the hover panel");
    lsprow_dump(c, "2-closed");
    force_quit(c);
}

static void case_lspw_rename(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open(c);
    lsprow_wait_ready(c, "wolf");
    lsprow_char_right(c, 1, 1, 3);
    ptc_keys(c, "g R");
    lsprow_wait(c, ":add", "the rename prompt never showed the old name");
    ptc_keys(c, "ctrl+u");
    ptc_bytes(c, "plus");
    lsprow_wait(c, ":plus", "the new name was not typed");
    ptc_keys(c, "enter");
    lsprow_wait(c, "rename 'add' \xE2\x86\x92 'plus'",
                "the rename summary never showed");
    lsprow_dump(c, "1-summary");
    ptc_keys(c, "enter");
    lsprow_wait(c, "renamed ", "the rename was not applied");
    ptc_check(c, s43_screen_contains(&c->vt, "plus(1, 2)"),
              "the call was not renamed");
    lsprow_dump(c, "2-applied");
    force_quit(c);
}

static void case_lspf_null(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open_fake(c, "null", 30000);
    lsprow_wait_ready(c, "fake");
    lsprow_to_call(c);
    lsprow_command(c, "ed.lsp.goto_def");
    lsprow_wait(c, "fake: no definition found",
                "a null definition did not say so");
    lsprow_dump(c, "1-def");
    lsprow_command(c, "ed.lsp.hover");
    lsprow_wait(c, "no hover information here", "a null hover did not say so");
    lsprow_dump(c, "2-hover");
    lsprow_command(c, "ed.lsp.symbols");
    lsprow_wait(c, "fake: no document symbols found",
                "null symbols did not say so");
    lsprow_dump(c, "3-symbols");
    force_quit(c);
}

/* The fake's answers that the editor shows nothing for are each followed
 * by a receipt (fakeserver.py): one more warning on line 1, read after
 * the answer on the same pipe. A row that holds such an answer silent
 * waits for the badge, W:N after the Nth, never for a quiet gap. */
static void lsprow_wait_receipt(PtyCtx *c, int n, const char *failure)
{
    char badge[16];

    (void)snprintf(badge, sizeof(badge), "W:%d", n);
    lsprow_wait(c, badge, failure);
}

static void case_lspf_error(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open_fake(c, "error", 30000);
    lsprow_wait_ready(c, "fake");
    lsprow_to_call(c);
    /* An error reply other than -32601 is dropped silently, its
     * capability kept (features.c:1630-1634, :1804-1808). */
    lsprow_command(c, "ed.lsp.hover");
    lsprow_wait_receipt(c, 1, "the hover's error reply never came");
    ptc_check(c, !s43_screen_contains(&c->vt, "boom") &&
                     !s43_screen_contains(&c->vt, "\xe2\x94\x8c hover"),
              "an error reply to hover was shown");
    lsprow_dump(c, "1-hover");
    lsprow_command(c, "ed.lsp.references");
    lsprow_wait_receipt(c, 2, "the references' error reply never came");
    ptc_check(c, !s43_screen_contains(&c->vt, "boom") &&
                     !s43_screen_contains(&c->vt, "up/down move"),
              "an error reply opened a picker");
    lsprow_dump(c, "2-references");
    force_quit(c);
}

static void case_lspf_stale(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open_fake(c, "stale", 30000);
    lsprow_wait_ready(c, "fake");
    lsprow_to_call(c);
    lsprow_command(c, "ed.lsp.hover");
    /* The fake answers only once the document has changed, so the reply
     * answers an older generation and is dropped before its callback
     * (client.c:857-877). */
    ptc_keys(c, "i z esc");
    lsprow_wait(c, "zadd(1, 2)", "the edit did not land");
    lsprow_wait_receipt(c, 1, "the late hover reply never came");
    ptc_check(c, !s43_screen_contains(&c->vt, "late"),
              "a reply for a changed document was shown");
    lsprow_dump(c, "1-dropped");
    force_quit(c);
}

static bool lsprow_fake_marked(const PtyCtx *c, const void *arg)
{
    char path[PATH_MAX];
    int n = snprintf(path, sizeof(path), "%s/fake.marker", c->state_dir);

    (void)arg;
    return n > 0 && (size_t)n < sizeof(path) && access(path, F_OK) == 0;
}

/* A request's deadline (jsonrpc.h:20: YEW_RPC_TIMEOUT_MS). */
#define LSPROW_RPC_TIMEOUT_MS 10000

static bool lsprow_clock_past(const PtyCtx *c, const void *arg)
{
    (void)c;
    return ptc_now_ms() >= *(const i64 *)arg;
}

static void case_lspf_deadline(PtyCtx *c)
{
    i64 expired;

    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open_fake(c, "deadline", 30000);
    lsprow_wait_ready(c, "fake");
    lsprow_to_call(c);
    lsprow_command(c, "ed.lsp.goto_def");
    /* The request at the fake (its marker), the command line closed. The
     * editor stamped the request before sending it (jsonrpc.c:519-524),
     * so its deadline is at most 10 s after the marker was seen, on the
     * same monotonic clock. */
    ptc_wait_until(c, lsprow_fake_marked, NULL,
                   "the definition request never reached the fake");
    expired = ptc_now_ms() + LSPROW_RPC_TIMEOUT_MS;
    lsprow_wait_gone(c, ":ed.lsp.goto_def", "the command line stayed open");
    lsprow_dump(c, "1-pending");
    /* Then a save: the fake holds its answer until the didSave. The save's
     * key is read in a turn past the deadline, and that turn's tick sweeps
     * the request with the timeout error (loop.c:602-605, jsonrpc.c:
     * 682-718) before the answer can arrive, so the answer's id is no
     * longer pending and it is ignored: the cursor stays on the call. */
    ptc_wait_until(c, lsprow_clock_past, &expired,
                   "the request's deadline never passed");
    ptc_keys(c, "s");
    lsprow_wait_receipt(c, 1, "the late definition reply never came");
    ptc_check(c, c->vt.cur_r == 6U,
              "a definition answered past its deadline moved the cursor");
    lsprow_dump(c, "2-expired");
    force_quit(c);
}

static void case_lspf_partial(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open_fake(c, "partial", 30000);
    lsprow_wait_ready(c, "fake");
    lsprow_to_call(c);
    lsprow_command(c, "ed.lsp.hover");
    lsprow_wait(c, "fake does not support hover",
                "an absent hover did not say so");
    lsprow_dump(c, "1-hover");
    /* A refused command keeps its line open for an edit: ESC closes it. */
    ptc_keys(c, "esc");
    lsprow_wait_gone(c, ":ed.lsp.hover", "esc did not close the refused command");
    lsprow_command(c, "ed.lsp.goto_def");
    lsprow_wait_row(c, 1, "the one capability did not answer");
    lsprow_dump(c, "2-def");
    force_quit(c);
}

static void case_lspf_highlight(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open_fake(c, "highlight", 30000);
    lsprow_wait_ready(c, "fake");
    lsprow_char_right(c, 1, 1, 1);
    /* The idle 300 ms (highlight.c:17), the reply, the frame. */
    lsprow_wait_highlit(c, "the highlights never showed after the idle");
    lsprow_dump(c, "1-highlit");
    ptc_keys(c, "i z esc");
    /* The edit moves the buffer's generation, which drops both spans
     * (draw.c:646-648); the cursor then stops again, and after the idle
     * the server's answer for the edited text is drawn. The kept screen
     * is that one, waited for: a quiet gap after the edit would race the
     * idle timer. */
    lsprow_wait(c, "fzn add", "the edit did not land");
    lsprow_wait_highlit(c, "the highlights never came back after the edit");
    lsprow_dump(c, "2-edited");
    force_quit(c);
}

static void case_lspf_signature(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open_fake(c, "signature", 30000);
    lsprow_wait_ready(c, "fake");
    ptc_keys(c, "down down down down down end i");
    ptc_settle(c, 0);
    ptc_bytes(c, " add(");
    lsprow_wait(c, "plus(x: int, y: int)", "the signature panel never showed");
    lsprow_dump(c, "1-panel");
    ptc_keys(c, "esc");
    lsprow_wait_gone(c, "plus(x: int, y: int)", "esc did not close the signature panel");
    lsprow_dump(c, "2-closed");
    force_quit(c);
}

static const char lsprow_other[] =
    "fn add_one(x: int) -> int {\n"
    "    add(x, 1)\n"
    "}\n";

static void case_lspf_rename_files(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls) ||
        !lsprow_write(c, "src/other.lu", lsprow_other))
        return;
    lsprow_open_fake(c, "renamefiles", 30000);
    lsprow_wait_ready(c, "fake");
    lsprow_char_right(c, 1, 1, 3);
    ptc_keys(c, "g R");
    lsprow_wait(c, ":add", "the rename prompt never showed the old name");
    ptc_keys(c, "ctrl+u");
    ptc_bytes(c, "sum");
    lsprow_wait(c, ":sum", "the new name was not typed");
    ptc_keys(c, "enter");
    lsprow_wait(c, "rename 'add' \xE2\x86\x92 'sum'",
                "the rename summary never showed");
    lsprow_dump(c, "1-summary");
    ptc_keys(c, "enter");
    lsprow_wait(c, "renamed ", "the rename was not applied");
    ptc_check(c, s43_screen_contains(&c->vt, "sum(1, 2)"),
              "the open file's call was not renamed");
    lsprow_dump(c, "2-applied");
    force_quit(c);
}

/* C's own sagitta 47 rename sessions (registry.c:9820-10042: fakelsp beside the
 * editor binary, `alpha.c` made dirty first), kept as screens instead of
 * held to a golden: the goldens also hold the document's syntax colouring
 * (the typed `!` is C's operator colour), which is the highlighting port's, and these rows
 * compare everything else. After KEYS the row waits for WAIT to show or
 * for GONE to leave (the panel's key hint: C's own unknown-key check,
 * registry.c:10014-10016). */
static void lsprow_s47(PtyCtx *c, const char *keys, const char *wait,
                       const char *gone, const char *label)
{
    S47RenameFix f;

    if (!s47_rename_open(c, "session-rename", &f))
        return;
    s47_rename_begin(c, true, "rename 'alpha' \xE2\x86\x92 'beta'");
    if (keys != NULL)
        ptc_keys(c, keys);
    if (wait != NULL)
        lsprow_wait(c, wait, "the rename answer did not show");
    else
        lsprow_wait_gone(c, gone, "the rename confirmation stayed open");
    lsprow_dump(c, label);
    s47_rename_finish(c, &f);
}

/* s47_rename_begin waited for the summary's title; the summary's last
 * line is the key hint. */
static void case_lspg_rename_summary(PtyCtx *c)
{
    lsprow_s47(c, NULL, "enter apply", NULL, "1-summary");
}

static void case_lspg_rename_apply(PtyCtx *c)
{
    lsprow_s47(c, "enter", "renamed ", NULL, "1-applied");
}

static void case_lspg_rename_unknown_key(PtyCtx *c)
{
    lsprow_s47(c, "left", NULL, "enter apply", "1-left");
}

/* #114: a lone file, no wolf.pkg and no .git in the workspace (the
 * harness's GIT_CEILING_DIRECTORIES stops git at the state directory, and
 * the client's root walk stops at the workspace root, client.c:391-433). */
static bool lsprow_bare(PtyCtx *c)
{
    char dir[PATH_MAX];
    int n;

    if (c->workspace_dir == NULL) {
        ptc_check(c, false, "lsp row lacks a workspace");
        return false;
    }
    n = snprintf(dir, sizeof(dir), "%s/notes", c->workspace_dir);
    if (n <= 0 || (size_t)n >= sizeof(dir) ||
        (mkdir(dir, 0700) != 0 && errno != EEXIST)) {
        ptc_check(c, false, "could not create the bare row's directory");
        return false;
    }
    c->exec_path = getenv("YEW_LSPROW_PATH");
    return lsprow_write(c, "notes/bare.lu", lsprow_calls);
}

/* K over add's name, then g d from the call: the real keys, no command
 * line. */
static void lsprow_default_keys(PtyCtx *c)
{
    lsprow_wait_ready(c, "wolf");
    lsprow_char_right(c, 1, 1, 3);
    ptc_keys(c, "K");
    lsprow_wait(c, "\xe2\x94\x8c hover", "K did not open the hover panel");
    ptc_check(c, s43_screen_contains(&c->vt, "fn add"),
              "the hover panel does not hold add's signature");
    ptc_keys(c, "esc");
    lsprow_wait_gone(c, "\xe2\x94\x8c hover", "esc did not close the hover panel");
    ptc_keys(c, "g g");
    lsprow_wait_pos(c, 1, 1);
    lsprow_to_call(c);
    ptc_keys(c, "g d");
    lsprow_wait_row(c, 1, "g d did not reach add's definition");
}

static void case_lspw_keys_default(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open_plain(c, "src/main.lu", true);
    lsprow_default_keys(c);
    force_quit(c);
}

static void case_lspw_keys_bare(PtyCtx *c)
{
    if (!lsprow_bare(c))
        return;
    lsprow_open_plain(c, "notes/bare.lu", true);
    lsprow_default_keys(c);
    force_quit(c);
}

static void case_lspf_bare_root(PtyCtx *c)
{
    char marker[PATH_MAX];
    char want[PATH_MAX + 16];
    char *root;
    Bytebuf got;
    int n;

    if (!lsprow_bare(c))
        return;
    lsprow_open_fake_file(c, "root", 30000, "notes/bare.lu");
    lsprow_wait_ready(c, "fake");
    ptc_wait_until(c, lsprow_fake_marked, NULL,
                   "the fake never saw initialize");
    root = realpath(c->workspace_dir, NULL);
    n = snprintf(marker, sizeof(marker), "%s/fake.marker", c->state_dir);
    bytebuf_init(&got);
    if (root == NULL || n <= 0 || (size_t)n >= sizeof(marker) ||
        !read_path_bytes(marker, &got)) {
        ptc_check(c, false, "could not read the fake's marker");
    } else {
        n = snprintf(want, sizeof(want), "file://%s\n", root);
        ptc_check(c, n > 0 && (size_t)n < sizeof(want) && got.len >= (size_t)n &&
                         memcmp(got.data, want, (size_t)n) == 0,
                  "the root is not the workspace root");
        if (c->failed)
            (void)fprintf(stderr, "lsp-row: lspf_bare_root: want %s got %.*s",
                          want, (int)got.len, (const char *)got.data);
    }
    bytebuf_free(&got);
    free(root);
    force_quit(c);
}

/* Which editor this run drives: run-lsp-rows names the output directory
 * after it (`.../c` or `.../port`). */
static bool lsprow_is_port(void)
{
    const char *out = getenv("YEW_LSPROW_OUT");
    const char *tag = out != NULL ? strrchr(out, '/') : NULL;

    return tag != NULL && strcmp(tag + 1, "port") == 0;
}

/* The keys help's footer: its own words (keyshelp.lu's spec.footer), on
 * the picker's last row. The title row is not a detector: opened from the
 * command line, the line's hint for the typed name (`ed.keys \xe2\x86\x92
 * keys`, cmdline.c:810-857) is drawn over it, as the diagnostic list's
 * title is in lspw_open_diag. */
#define LSPROW_KEYS_FOOTER "enter show the row"

static void case_lspw_keys_help(PtyCtx *c)
{
    if (!lsprow_package(c, lsprow_calls))
        return;
    lsprow_open_plain(c, "src/main.lu", false);
    lsprow_wait_ready(c, "wolf");
    /* Alt-? as a legacy terminal sends it. */
    ptc_bytes(c, "\x1b?");
    if (!lsprow_is_port()) {
        /* C has neither the key nor the command: nothing opens, and the
         * command line does not know the name. The editor reads its input
         * in order, so once `:ed.keys` is answered ESC ? has been read too:
         * the check is made then, not after 500 ms. */
        lsprow_command(c, "ed.keys");
        lsprow_wait(c, "unknown command", "C yew knows ed.keys");
        ptc_check(c, !s43_screen_contains(&c->vt, LSPROW_KEYS_FOOTER) &&
                         !s43_screen_contains(&c->vt, " Keys "),
                  "C yew opened a keys help");
        force_quit(c);
        return;
    }
    lsprow_wait(c, LSPROW_KEYS_FOOTER, "ESC ? did not open the keys help");
    ptc_check(c, s43_screen_contains(&c->vt, " Keys "),
              "the keys help opened by its key has no title");
    ptc_bytes(c, "lsp.goto");
    lsprow_wait(c, " 4/", "the filter did not leave the four gotos");
    ptc_check(c, s43_screen_contains(&c->vt, "ed.lsp.goto_def"),
              "the gotos are not listed");
    ptc_keys(c, "esc");
    lsprow_wait_gone(c, LSPROW_KEYS_FOOTER, "esc did not close the keys help");
    /* The command line names it too. */
    lsprow_command(c, "ed.keys");
    lsprow_wait(c, LSPROW_KEYS_FOOTER, ":ed.keys did not open the keys help");
    ptc_keys(c, "esc");
    lsprow_wait_gone(c, LSPROW_KEYS_FOOTER, "esc did not close the keys help");
    force_quit(c);
}

/* registry.c #undefs its C() macro at its end, so the rows are spelled
 * out: {name, profile, rows, cols, fn, xfail_id}. */
static const PtyCase lsprow_cases[] = {
    {"lspw_open_diag", "modern", 24U, 80U, case_lspw_open_diag, NULL},
    {"lspw_open_diag_lategit", "modern", 24U, 80U, case_lspw_open_diag_lategit, NULL},
    {"lspw_edit_undo", "modern", 24U, 80U, case_lspw_edit_undo, NULL},
    {"lspw_multicursor", "modern", 24U, 80U, case_lspw_multicursor, NULL},
    {"lspf_mirror_sync", "modern", 24U, 80U, case_lspf_mirror_sync, NULL},
    {"lspf_crash", "modern", 24U, 80U, case_lspf_crash, NULL},
    {"lspf_malformed", "modern", 24U, 80U, case_lspf_malformed, NULL},
    {"lspf_slow", "modern", 24U, 80U, case_lspf_slow, NULL},
    {"lspf_hang", "modern", 24U, 80U, case_lspf_hang, NULL},
    {"lspf_deaf_quit", "modern", 24U, 80U, case_lspf_deaf_quit, NULL},
    {"lspw_goto_def", "modern", 24U, 80U, case_lspw_goto_def, NULL},
    {"lspw_goto_def_file", "modern", 24U, 80U, case_lspw_goto_def_file, NULL},
    {"lspw_goto_unsupported", "modern", 24U, 80U, case_lspw_goto_unsupported, NULL},
    {"lspw_references", "modern", 24U, 80U, case_lspw_references, NULL},
    {"lspw_symbols", "modern", 24U, 80U, case_lspw_symbols, NULL},
    {"lspw_hover", "modern", 24U, 80U, case_lspw_hover, NULL},
    {"lspw_rename", "modern", 24U, 80U, case_lspw_rename, NULL},
    {"lspf_null", "modern", 24U, 80U, case_lspf_null, NULL},
    {"lspf_error", "modern", 24U, 80U, case_lspf_error, NULL},
    {"lspf_stale", "modern", 24U, 80U, case_lspf_stale, NULL},
    {"lspf_deadline", "modern", 24U, 80U, case_lspf_deadline, NULL},
    {"lspf_partial", "modern", 24U, 80U, case_lspf_partial, NULL},
    {"lspf_highlight", "modern", 24U, 80U, case_lspf_highlight, NULL},
    {"lspf_signature", "modern", 24U, 80U, case_lspf_signature, NULL},
    {"lspf_rename_files", "modern", 24U, 80U, case_lspf_rename_files, NULL},
    {"lspg_rename_summary", "modern", 24U, 80U, case_lspg_rename_summary, NULL},
    {"lspg_rename_apply", "modern", 24U, 80U, case_lspg_rename_apply, NULL},
    {"lspg_rename_unknown_key", "modern", 24U, 80U, case_lspg_rename_unknown_key, NULL},
    {"lspw_keys_default", "modern", 24U, 80U, case_lspw_keys_default, NULL},
    {"lspw_keys_bare", "modern", 24U, 80U, case_lspw_keys_bare, NULL},
    {"lspf_bare_root", "modern", 24U, 80U, case_lspf_bare_root, NULL},
    {"lspw_keys_help", "dumb", 24U, 80U, case_lspw_keys_help, NULL},
    {NULL, NULL, 0U, 0U, NULL, NULL}
};

static int lsprow_rm(const char *path, const struct stat *st, int flag,
                     struct FTW *ftw)
{
    (void)st;
    (void)flag;
    (void)ftw;
    return remove(path);
}

/* A failed run's state directory, moved aside under the editor's tag
 * ($YEW_LSPROW_OUT's last name, `c` or `port`): the other editor's run of
 * the same case opens the same path and would remove it. Returns the
 * kept path, or STATE if it could not be moved. */
static const char *lsprow_keep(const char *state)
{
    static char kept[PATH_MAX];
    const char *out = getenv("YEW_LSPROW_OUT");
    const char *tag = out != NULL ? strrchr(out, '/') : NULL;
    int n;

    tag = tag != NULL ? tag + 1 : (out != NULL && out[0] != '\0' ? out : "run");
    n = snprintf(kept, sizeof(kept), "%s.%s", state, tag);
    if (n <= 0 || (size_t)n >= sizeof(kept))
        return state;
    (void)nftw(kept, lsprow_rm, 16, FTW_DEPTH | FTW_PHYS);
    return rename(state, kept) == 0 ? kept : state;
}

/* One run of one case in a fresh state directory (the harness makes it
 * absolute and puts the workspace inside), removed when the run passes.
 * The pty runner's hermetic user init.fl (runner.c:204) is not written:
 * the wolf cases want the compiled table, the fake cases pass --config. */
static bool lsprow_once(const PtyCase *test, const char *demo,
                        const char *yew, i64 case_budget, i64 deadline)
{
    char state[PATH_MAX];
    char *base = realpath("build", NULL);
    PtyCtx ctx;
    bool ok;
    int n;

    /* A fixed name under the real directory `build` links to: the
     * diagnostic list labels a row by the buffer's whole path (diag.c:
     * 638-643, yew_buf_label at ed.c:333-340), so C's run and the port's
     * must open the same path, and no mkdtemp suffix may reach a screen. */
    n = base == NULL ? -1 :
        snprintf(state, sizeof(state), "%s/lsprow-%s-%u", base, test->name,
                 lsprow_run);
    free(base);
    if (n > 0 && (size_t)n < sizeof(state))
        (void)nftw(state, lsprow_rm, 16, FTW_DEPTH | FTW_PHYS);
    if (n <= 0 || (size_t)n >= sizeof(state) || mkdir(state, 0700) != 0) {
        (void)fprintf(stderr, "lsp-row: %s: cannot create state dir\n",
                      test->name);
        return false;
    }
    (void)memset(&ctx, 0, sizeof(ctx));
    ptc_init(&ctx, test, state, demo, yew, case_budget, deadline);
    test->fn(&ctx);
    ptc_cleanup(&ctx);
    ok = !ctx.failed;
    if (ok)
        (void)nftw(state, lsprow_rm, 16, FTW_DEPTH | FTW_PHYS);
    else
        (void)fprintf(stderr, "lsp-row: %s run %u: %s (state kept: %s)\n",
                      test->name, lsprow_run,
                      ctx.failure[0] == '\0' ? "failed" : ctx.failure,
                      lsprow_keep(state));
    ptc_dispose(&ctx);
    return ok;
}

int main(int argc, char **argv)
{
    const char *demo = NULL;
    const char *yew = NULL;
    const char *filter = getenv("YEW_PTY_FILTER");
    const char *budget_text = getenv("YEW_PTY_CASE_BUDGET_MS");
    i64 case_budget = budget_text != NULL ? atoll(budget_text) : 60000;
    i64 deadline;
    bool ok = true;
    size_t i;
    int a;

    for (a = 1; a + 1 < argc; a += 2) {
        if (strcmp(argv[a], "--demo") == 0)
            demo = argv[a + 1];
        else if (strcmp(argv[a], "--yew") == 0)
            yew = argv[a + 1];
    }
    if (demo == NULL || yew == NULL || a != argc) {
        (void)fprintf(stderr, "usage: lsprows_runner --demo DEMO --yew YEW\n");
        return 2;
    }
    if (signal(SIGPIPE, SIG_IGN) == SIG_ERR)
        return 1;
    deadline = ptc_now_ms() + 1350000;
    for (i = 0U; lsprow_cases[i].name != NULL; i++) {
        const PtyCase *test = &lsprow_cases[i];
        bool both = true;

        if (filter != NULL && filter[0] != '\0' &&
            strstr(test->name, filter) == NULL)
            continue;
        for (lsprow_run = 1U; lsprow_run <= 2U && both; lsprow_run++)
            both = lsprow_once(test, demo, yew, case_budget, deadline);
        if (!ptc_sweep_all()) {
            (void)fprintf(stderr, "lsp-row: %s: live children outlived the case\n",
                          test->name);
            both = false;
        }
        if (both)
            (void)printf("lsp-row: %s: ok\n", test->name);
        else
            (void)printf("FAIL %s\n", test->name);
        (void)fflush(stdout);
        ok = ok && both;
    }
    return ok ? 0 : 1;
}
