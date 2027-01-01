/* Test-only Linux latch for crash journal syncs (yew#261).
 *
 * Every fsync of a file under $XDG_STATE_HOME/yew/journal (the journal, its
 * base, the directory itself) is logged to YEW_JSYNC_EVENTS as
 *   begin|end ROLE PID KIND MONOTONIC_NS TARGET
 * where ROLE is helper (the workspace helper, started with
 * --yew-state-worker) or editor, and KIND is journal, base or dir.
 * While the file YEW_JSYNC_ARM exists, a journal fsync of the role it names
 * (its first line: editor, helper or any) waits for YEW_JSYNC_RELEASE, at
 * most 30 s, writing YEW_JSYNC_HELD first. While YEW_JSYNC_FAIL exists, a
 * journal fsync by the helper answers EIO without syncing.
 * A role of ROLE-after (editor-after, helper-after) holds the same way once
 * the real fsync has returned, before the caller learns it did.
 *
 * Every successful fsync of any file is also recorded to YEW_JSYNC_DURABLE as
 *   SIZE<tab>TARGET
 * with the size the file had when the sync began: what a power loss after it
 * is sure to keep. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static const char *role_of_self(void)
{
    static int known = 0;
    static const char *role = "editor";
    if (known) return role;
    known = 1;
    char buf[4096];
    int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return role;
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) return role;
    buf[n] = '\0';
    for (ssize_t i = 0; i < n; i += (ssize_t)strlen(buf + i) + 1) {
        if (strcmp(buf + i, "--yew-state-worker") == 0) role = "helper";
    }
    return role;
}

static long long mono_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (long long)t.tv_sec * 1000000000LL + t.tv_nsec;
}

static void event(const char *what, const char *role, const char *kind, const char *target)
{
    const char *events = getenv("YEW_JSYNC_EVENTS");
    if (!events) return;
    int log = open(events, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0600);
    if (log < 0) _exit(85);
    dprintf(log, "%s %s %ld %s %lld %s\n", what, role, (long)getpid(), kind, mono_ns(), target);
    close(log);
}

static int armed_for(const char *role, const char *suffix)
{
    const char *arm = getenv("YEW_JSYNC_ARM");
    if (!arm) return 0;
    char want[16] = {0};
    char full[16];
    snprintf(full, sizeof(full), "%s%s", role, suffix);
    int fd = open(arm, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    ssize_t n = read(fd, want, sizeof(want) - 1);
    close(fd);
    if (n <= 0) return 0;
    want[strcspn(want, "\n")] = '\0';
    if (suffix[0] == '\0' && strcmp(want, "any") == 0) return 1;
    return strcmp(want, full) == 0;
}

static void hold(const char *role, const char *target)
{
    const char *held = getenv("YEW_JSYNC_HELD");
    const char *release = getenv("YEW_JSYNC_RELEASE");
    if (!held || !release) return;
    int mark = open(held, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
    if (mark >= 0) {
        dprintf(mark, "%s %ld %s\n", role, (long)getpid(), target);
        close(mark);
    }
    struct timespec pause = {0, 5000000};
    for (int i = 0; access(release, F_OK) != 0; ++i) {
        if (i == 6000) {
            event("timeout", role, "journal", target);
            return;
        }
        nanosleep(&pause, NULL);
    }
}

static void durable(long long size, const char *target)
{
    const char *path = getenv("YEW_JSYNC_DURABLE");
    if (!path || size < 0) return;
    int log = open(path, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0600);
    if (log < 0) _exit(86);
    dprintf(log, "%lld\t%s\n", size, target);
    close(log);
}

int fsync(int fd)
{
    int (*real_sync)(int) = dlsym(RTLD_NEXT, "fsync");
    if (!real_sync) _exit(83);
    const char *state = getenv("XDG_STATE_HOME");
    char link[64], target[4096], dir[4096];
    snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
    ssize_t n = readlink(link, target, sizeof(target) - 1);
    if (!state || n <= 0) return real_sync(fd);
    target[n] = '\0';
    struct stat st;
    long long size = fstat(fd, &st) == 0 ? (long long)st.st_size : -1;
    snprintf(dir, sizeof(dir), "%s/yew/journal", state);
    size_t d = strlen(dir);
    if (strncmp(target, dir, d) != 0 || (target[d] != '\0' && target[d] != '/')) {
        int other = real_sync(fd);
        int kept = errno;
        if (other == 0) durable(size, target);
        errno = kept;
        return other;
    }
    size_t t = strlen(target);
    const char *kind = target[d] == '\0' ? "dir"
        : (t > 5 && strcmp(target + t - 5, ".yewj") == 0) ? "journal"
        : (t > 10 && strcmp(target + t - 10, ".yewj.base") == 0) ? "base" : "other";
    const char *role = role_of_self();
    event("begin", role, kind, target);
    int journal = strcmp(kind, "journal") == 0;
    if (journal && armed_for(role, "")) hold(role, target);
    const char *fail = getenv("YEW_JSYNC_FAIL");
    if (journal && fail && strcmp(role, "helper") == 0 && access(fail, F_OK) == 0) {
        event("end", role, "failed", target);
        errno = EIO;
        return -1;
    }
    int rc = real_sync(fd);
    int saved = errno;
    if (rc == 0) durable(size, target);
    if (journal && rc == 0 && armed_for(role, "-after")) hold(role, target);
    event("end", role, kind, target);
    errno = saved;
    return rc;
}
