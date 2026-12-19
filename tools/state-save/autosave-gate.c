/* Test-only Linux latch: delay the first workspace state-file sync to a named release. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

int fsync(int fd)
{
    int (*real_sync)(int) = dlsym(RTLD_NEXT, "fsync");
    if (!real_sync) _exit(83);
    const char *state = getenv("XDG_STATE_HOME");
    const char *hold = getenv("YEW_AUTOSAVE_GATE_HELD");
    const char *release = getenv("YEW_AUTOSAVE_GATE_RELEASE");
    const char *events = getenv("YEW_AUTOSAVE_GATE_EVENTS");
    const char *enospc = getenv("YEW_AUTOSAVE_GATE_ENOSPC");
    if (state && hold && release) {
        char link[64], target[4096];
        snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
        ssize_t n = readlink(link, target, sizeof(target) - 1);
        if (n > 0) {
            target[n] = '\0';
            size_t root = strlen(state);
            const char *base = strrchr(target, '/');
            if (strncmp(target, state, root) == 0 &&
                strncmp(target + root, "/yew/workspaces/", 16) == 0 &&
                base && strncmp(base, "/.yew-state.fl-", 15) == 0) {
                if (events) {
                    int log = open(events, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0600);
                    if (log < 0) _exit(85);
                    dprintf(log, "%ld %s\n", (long)getpid(), target);
                    close(log);
                }
                int mark = open(hold, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
                if (mark >= 0) {
                    dprintf(mark, "%ld %s\n", (long)getpid(), target);
                    close(mark);
                    struct timespec pause = {0, 5000000};
                    for (int i = 0; access(release, F_OK) != 0; ++i) {
                        if (i == 3000) _exit(84);
                        nanosleep(&pause, NULL);
                    }
                }
                if (enospc && access(enospc, F_OK) == 0) {
                    errno = ENOSPC;
                    return -1;
                }
            }
        }
    }
    return real_sync(fd);
}
