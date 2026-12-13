#!/usr/bin/env bash
# Ubuntu 24.04: gcc-mingw-w64-x86-64, build-essential, nasm, git, curl and zip.
# Run with an output directory. In the source ZIP, run this same command offline.
set -euo pipefail
script=$(realpath "$0")
materials=$(dirname "$script")
out=$(realpath -m "${1:?usage: bash build-release-ffmpeg.sh OUTPUT_DIR}")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$out/licenses" "$work/sources" "$work/prefix/lib" "$work/prefix/include"
cd "$work/sources"

ffmpeg_commit=946fcce07b6dcd0331c8cc609192aeff5e1924f8
ffmpeg=ffmpeg-9.0.2.tar.gz
lame=lame-3.100.tar.gz
zlib=zlib-1.3.1.tar.gz
if [[ -f "$materials/$ffmpeg" ]]; then
    cp "$materials/$ffmpeg" "$materials/$lame" "$materials/$zlib" "$materials/SHA256SUMS" .
    sha256sum --check SHA256SUMS
else
    git init -q "$work/upstream"
    git -C "$work/upstream" fetch --depth=1 https://github.com/FFmpeg/FFmpeg.git "$ffmpeg_commit"
    test "$(git -C "$work/upstream" rev-parse FETCH_HEAD)" = "$ffmpeg_commit"
    git -C "$work/upstream" archive --prefix=ffmpeg-9.0.2/ FETCH_HEAD | gzip -n > "$ffmpeg"
    curl -fsSL --retry 3 https://download.videolan.org/pub/contrib/lame/lame-3.100.tar.gz -o "$lame"
    curl -fsSL --retry 3 https://zlib.net/fossils/zlib-1.3.1.tar.gz -o "$zlib"
fi
echo "ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e  $lame" | sha256sum --check
echo "9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23  $zlib" | sha256sum --check
sha256sum "$ffmpeg" "$lame" "$zlib" > SHA256SUMS
for archive in "$ffmpeg" "$lame" "$zlib"; do
    tar -xf "$archive" -C "$work"
done

target=x86_64-w64-mingw32
prefix="$work/prefix"
jobs=$(nproc)
cd "$work/zlib-1.3.1"
make -j"$jobs" -f win32/Makefile.gcc PREFIX="$target-" libz.a
cp libz.a "$prefix/lib/"
cp zlib.h zconf.h "$prefix/include/"
cp LICENSE "$out/licenses/zlib.txt"

cd "$work/lame-3.100"
./configure --host="$target" --prefix="$prefix" --enable-static --disable-shared --disable-frontend
make -j"$jobs"
make install
cp COPYING "$out/licenses/LAME-COPYING.txt"
cp LICENSE "$out/licenses/LAME-LICENSE.txt"

cd "$work/ffmpeg-9.0.2"
echo '9.0.2' > VERSION
./configure --enable-cross-compile --target-os=mingw32 --arch=x86_64 --cross-prefix="$target-" \
    --disable-autodetect --disable-network --disable-doc --disable-debug --disable-ffplay --disable-ffprobe \
    --enable-gpl --enable-version3 --enable-libmp3lame --enable-zlib --enable-static --disable-shared \
    --extra-cflags="-I$prefix/include" --extra-ldflags="-L$prefix/lib -static" \
    --disable-encoders --enable-encoder=libmp3lame,aac,mpeg4,pcm_s16le,wrapped_avframe
make -j"$jobs" ffmpeg.exe
cp ffmpeg.exe "$out/"
cp "$script" "$work/sources/build-release-ffmpeg.sh"
cd "$work/sources"
zip -q "$work/FFmpeg-corresponding-source.zip" "$ffmpeg" "$lame" "$zlib" SHA256SUMS build-release-ffmpeg.sh
cp "$work/FFmpeg-corresponding-source.zip" "$out/"
