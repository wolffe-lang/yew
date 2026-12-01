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
