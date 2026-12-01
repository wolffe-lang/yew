# lib-fetch.sh — the toolchain fetch's download, one place (sourced).
#
# fetch_download <url> <out>: the archive at <url> into <out>.
fetch_download() {
    curl -sSfL --retry 3 --retry-delay 5 -o "$2" "$1"
}
