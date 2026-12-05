#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../environment/octave-debs"
breakdown=$(LC_ALL=C apt-get --print-uris --yes --no-install-recommends install octave octave-statistics)
while read -r quoted file size digest; do
    uri=${quoted:1:${#quoted}-2}
    uri=${uri/http:/https:}
    if ! test -s "$file"; then
        curl -fsS --retry 2 --connect-timeout 10 --max-time 40 "$uri" -o "$file.part" ||
            curl -fsS --retry 2 --connect-timeout 10 --max-time 40 \
                "https://archive.ubuntu.com/ubuntu/${uri#*/ubuntu/}" -o "$file.part"
        mv "$file.part" "$file"
    fi
    test "$(stat -c %s "$file")" = "$size"
    case "$digest" in
        MD5Sum:*) printf '%s  %s\n' "${digest#*:}" "$file" | md5sum -c ;;
        *) exit 2 ;;
    esac
    dpkg-deb -x "$file" root
done < <(printf '%s\n' "$breakdown" | awk '/^\047http/')
here="$PWD/root/usr"
export LD_LIBRARY_PATH="$here/lib:$here/lib/x86_64-linux-gnu:$here/lib/x86_64-linux-gnu/octave/5.2.0:$here/lib/x86_64-linux-gnu/lapack"
export OCTAVE_HOME="$here"
"$here/bin/octave-cli" --no-init-file --no-site-file --quiet --eval 'disp(version); disp(2+2);'
