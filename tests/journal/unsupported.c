/* Test-only Linux interposer. Never affect the workspace lease. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <unistd.h>

int flock(int fd, int op) {
    int (*real_lock)(int, int) = dlsym(RTLD_NEXT, "flock");
    if (!real_lock) _exit(83);
    const char *path = getenv("JOURNAL_LOCK_FAULT");
    if (path && (op & LOCK_EX)) {
        char link[64], name[4096];
        snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
        ssize_t n = readlink(link, name, sizeof(name) - 1);
        if (n > 0) {
            name[n] = 0;
            if (strstr(name, "/yew/journal/") && strstr(name, ".yewj.owner")) {
                int trace = open(path, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0600);
                if (trace < 0) _exit(84);
                dprintf(trace, "%s %s\n", op & LOCK_NB ? "try" : "blocking", name);
                close(trace);
                errno = getenv("JOURNAL_LOCK_IO") ? EIO : EOPNOTSUPP;
                return -1;
            }
        }
    }
    return real_lock(fd, op);
}
