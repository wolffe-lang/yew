# lib-fetch.sh — the toolchain fetch's download, one place (sourced).
#
# fetch_download <url> <out>: the archive at <url> into <out>, tried at most
# three times. GitHub's release download has answered HTTP 618, a status no
# list names, for an archive that answered 200 minutes before and after, and
# curl's own --retry does not count it, so one answer failed a CI job. Here a
# 4xx answer (but 408 and 429) is a refusal and is not tried again; any other
# failure (a 5xx, a status no list names, a timeout, a dropped connection) is
# the host's passing trouble and is tried again after 10 s, then 30 s. Each
# failure says why on stderr; a refusal or the last failure ends with a
# FETCH-FAILURE line and leaves no file. tools/fetch-toolchain checks the
# digest after the download, so a retried archive is staged only if it is the
# pinned one. $YEW_FETCH_SLEEP stands in for sleep (tools/check-fetch-retry).
fetch_download() {
    fetch_n=1
    for fetch_wait in 10 30 last; do
        rm -f "$2"
        curl -sSfL --connect-timeout 30 --max-time 600 -o "$2" "$1" 2>"$2.err" && {
            rm -f "$2.err"
            return 0
        }
        fetch_rc=$?
        cat "$2.err" >&2
        fetch_status=$(sed -n 's/.*returned error: \([0-9][0-9]*\).*/\1/p' "$2.err" | tail -n 1)
        rm -f "$2" "$2.err"
        case "$fetch_rc:$fetch_status" in
        22:408 | 22:429) fetch_class=server fetch_why="HTTP $fetch_status" ;;
        22:4[0-9][0-9])
            echo "fetch-toolchain: FETCH-FAILURE $1: HTTP $fetch_status, a refusal, not retried" >&2
            return 1
            ;;
        22:?*) fetch_class=server fetch_why="HTTP $fetch_status" ;;
        *) fetch_class=network fetch_why="curl exit $fetch_rc" ;;
        esac
        if [ "$fetch_wait" = last ]; then
            echo "fetch-toolchain: FETCH-FAILURE $1: gave up after $fetch_n attempts, the last one $fetch_class ($fetch_why)" >&2
            return 1
        fi
        echo "fetch-toolchain: attempt $fetch_n of 3 failed ($fetch_class, $fetch_why); again in $fetch_wait s" >&2
        ${YEW_FETCH_SLEEP:-sleep} "$fetch_wait"
        fetch_n=$((fetch_n + 1))
    done
}

# fetch_git <dir> <repo> <rev>: the commit <rev> of <repo> into the git
# repository <dir> as FETCH_HEAD, by `git -C <dir> fetch -q --depth 1 <repo>
# <rev>`, tried at most three times. A pinned tree's fetch stalled 300 s on
# "SSL connection timeout" and failed a CI job twice in one day. Here a fetch
# that could not reach the server or lost it (git's "unable to access", an
# RPC failure, an early EOF, a hang-up, a reset, a timeout, a name that does
# not resolve) or that the server answered with a 5xx, 408 or 429 is the
# host's passing trouble and is tried again after 10 s, then 30 s. Anything
# else, a commit the server does not hold or another 4xx among them, is a
# refusal and is not tried again. git's own lines go to stderr, each failure
# says why, and a refusal or the last failure ends with a FETCH-FAILURE line.
# The caller still checks the fetched commit against its pin.
# $YEW_FETCH_GIT stands in for git and $YEW_FETCH_SLEEP for sleep
# (tools/check-fetch-retry).
fetch_git() {
    fetch_n=1
    fetch_err=$(mktemp "${TMPDIR:-/tmp}/yew-fetch-git.XXXXXX")
    for fetch_wait in 10 30 last; do
        ${YEW_FETCH_GIT:-git} -C "$1" fetch -q --depth 1 "$2" "$3" 2>"$fetch_err" && {
            rm -f "$fetch_err"
            return 0
        }
        fetch_rc=$?
        cat "$fetch_err" >&2
        fetch_status=$(sed -n 's/.*returned error: \([0-9][0-9]*\).*/\1/p' "$fetch_err" | tail -n 1)
        case "$fetch_status" in
        408 | 429) fetch_class=server fetch_why="HTTP $fetch_status" ;;
        4[0-9][0-9]) fetch_class=refusal fetch_why="HTTP $fetch_status" ;;
        ?*) fetch_class=server fetch_why="HTTP $fetch_status" ;;
        *)
            fetch_why="git exit $fetch_rc"
            if grep -q -i -E 'unable to access|RPC failed|early EOF|hung up unexpectedly|connection (reset|timed out|refused)|could not resolve|timed out' "$fetch_err"; then
                fetch_class=network
            else
                fetch_class=refusal
            fi
            ;;
        esac
        if [ "$fetch_class" = refusal ]; then
            rm -f "$fetch_err"
            echo "fetch-git: FETCH-FAILURE $2 at $3: $fetch_why, a refusal, not retried" >&2
            return 1
        fi
        if [ "$fetch_wait" = last ]; then
            rm -f "$fetch_err"
            echo "fetch-git: FETCH-FAILURE $2 at $3: gave up after $fetch_n attempts, the last one $fetch_class ($fetch_why)" >&2
            return 1
        fi
        echo "fetch-git: attempt $fetch_n of 3 failed ($fetch_class, $fetch_why); again in $fetch_wait s" >&2
        ${YEW_FETCH_SLEEP:-sleep} "$fetch_wait"
        fetch_n=$((fetch_n + 1))
    done
}
