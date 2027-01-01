#!/bin/sh
# Installs bmap on Linux, macOS and Termux, without root.
#
#   sh install.sh                    latest release
#   sh install.sh --version 0.1.0
#   sh install.sh --from DIR         from archives already downloaded, with their SHA256SUMS
#   ... | sh -s -- --version 0.1.0   the same, when it comes through a pipe
#
# BMAP_INSTALL_DIR says where (default: ~/.local/bin, or $PREFIX/bin in Termux).
set -eu

repo=jesusprubio/bmap
version=latest
from=

die() { echo "install.sh: $*" >&2; exit 1; }

# All the work is in a function that the last line calls. Through a pipe, that makes the shell read
# the whole script first: a download cut short runs nothing, and no command can eat the rest.
main() {
    while [ $# -gt 0 ]; do
        case "$1" in
            --version) [ $# -ge 2 ] || die "--version needs a value"; version=${2#v}; shift 2 ;;
            --from) [ $# -ge 2 ] || die "--from needs a directory"; from=$2; shift 2 ;;
            *) die "unknown option $1" ;;
        esac
    done

    dir=${BMAP_INSTALL_DIR:-}
    if [ -n "${TERMUX_VERSION:-}" ] || [ "$(uname -o 2>/dev/null)" = Android ]; then
        [ "$(uname -m)" = aarch64 ] || die "Termux needs a 64-bit ARM device"
        name=android-arm64
        [ -n "$dir" ] || dir=${PREFIX:?set BMAP_INSTALL_DIR outside Termux}/bin
    else
        case "$(uname -s) $(uname -m)" in
            "Linux x86_64") name=linux-x86_64 ;;
            "Linux aarch64") name=linux-arm64 ;;
            "Darwin arm64") name=macos-arm64 ;;
            "Darwin x86_64") name=macos-x86_64 ;;
            *) die "no binary for $(uname -s) $(uname -m)" ;;
        esac
        [ -n "$dir" ] || dir=$HOME/.local/bin
    fi
    archive=bmap-$name.tar.gz

    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT

    base=https://github.com/$repo/releases
    if [ "$version" = latest ]; then base=$base/latest/download; else base=$base/download/v$version; fi

    for file in "$archive" SHA256SUMS; do
        if [ -n "$from" ]; then cp "$from/$file" "$tmp/$file"; else curl -fsSL "$base/$file" -o "$tmp/$file" || die "cannot download $file (version $version)"; fi
    done

    want=$(awk -v f="$archive" '$2 == f { print $1 }' "$tmp/SHA256SUMS")
    [ -n "$want" ] || die "SHA256SUMS does not list $archive"
    if command -v sha256sum >/dev/null 2>&1; then got=$(sha256sum "$tmp/$archive"); else got=$(shasum -a 256 "$tmp/$archive"); fi
    [ "${got%% *}" = "$want" ] || die "wrong checksum for $archive: nothing was installed"

    tar -xzf "$tmp/$archive" -C "$tmp" bmap
    "$tmp/bmap" version >/dev/null || die "the binary does not run on this machine: nothing was installed"
    mkdir -p "$dir"
    # A rename, so that a running bmap is never half replaced.
    cp "$tmp/bmap" "$dir/.bmap.new"
    chmod 755 "$dir/.bmap.new"
    mv "$dir/.bmap.new" "$dir/bmap"
    echo "installed $("$dir/bmap" version) in $dir"
    case ":$PATH:" in *":$dir:"*) ;; *) echo "add $dir to your PATH" ;; esac
}

main "$@"
