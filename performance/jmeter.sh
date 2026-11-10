#!/usr/bin/env bash
# 버전을 고정한 Apache JMeter를 처음 한 번 performance/.jmeter/에 받아(SHA-512 확인) 인자를 그대로 넘겨 실행한다.
# 전역 설치하지 않는다. 받은 파일은 .gitignore 대상이다. Java 8 이상이 필요하다.
set -euo pipefail

VERSION=5.6.3
SHA512=5978a1a35edb5a7d428e270564ff49d2b1b257a65e17a759d259a9283fc17093e522fe46f474a043864aea6910683486340706d745fcdf3db1505fd71e689083
DIR="$(cd "$(dirname "$0")" && pwd)/.jmeter"
HOME_DIR="$DIR/apache-jmeter-$VERSION"

if [ ! -x "$HOME_DIR/bin/jmeter" ]; then
  mkdir -p "$DIR"
  TGZ="$DIR/apache-jmeter-$VERSION.tgz"
  # CDN이 빠르지만 새 버전이 나오면 옛 버전을 내린다. 그때는 archive(느림, 수 분)에서 받는다.
  curl -fsSL -o "$TGZ" "https://dlcdn.apache.org/jmeter/binaries/apache-jmeter-$VERSION.tgz" ||
    curl -fsSL -o "$TGZ" "https://archive.apache.org/dist/jmeter/binaries/apache-jmeter-$VERSION.tgz"
  echo "$SHA512  $TGZ" | shasum -a 512 -c - >&2
  tar -xzf "$TGZ" -C "$DIR"
  rm "$TGZ"
fi

exec "$HOME_DIR/bin/jmeter" "$@"
