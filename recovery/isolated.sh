#!/usr/bin/env bash
# Run one copied client in a fresh namespace. No user profile or desktop socket is shared.
set -euo pipefail
umask 077
jar=${1:?supply a client JAR}
label=${2:?supply a fresh run label}
[[ $label =~ ^[a-z][a-z0-9-]+$ && $(id -u) != 0 ]]
out="$PWD/.ai/tmp/deob468/$label"
mkdir -p .ai/tmp/deob468
mkdir "$out"
cp -- "$jar" "$out/client.jar"
sha256sum "$out/client.jar"
jdk=${JAVA_HOME:?select a JDK 21}
# Arch packages install the JDK configuration separately.
conf=()
if [[ -L $jdk/conf ]]; then
    conf=(--ro-bind "$(realpath "$jdk/conf")" /etc/java21-openjdk)
fi
timeout -k 2 25 bwrap --unshare-all --hostname client-test --die-with-parent --new-session --clearenv \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --dev /dev --proc /proc --tmpfs /tmp --dir /tmp/home --ro-bind /etc/fonts /etc/fonts \
    --ro-bind "$jdk" /jdk "${conf[@]}" --ro-bind "$(command -v Xvfb)" /tools/Xvfb \
    --ro-bind "$PWD/recovery/Samples.java" /tests/Samples.java \
    --bind "$out" /run --ro-bind "$out/client.jar" /run/client.jar --chdir /run \
    --setenv HOME /tmp/home --setenv LC_ALL C.UTF-8 \
    --setenv PATH /tools:/jdk/bin:/usr/bin --setenv DISPLAY :48 -- bash -euc '
    test "$(id -u)" != 0
    test "$(wc -l < /proc/net/route)" = 1
    test "$(wc -l < /proc/net/dev)" = 3
    grep -q "lo:" /proc/net/dev
    cat /proc/net/{dev,route} > network.txt
    ulimit -c 0
    mkdir -m 1777 /tmp/.X11-unix
    # Keep the default pointer at x=800, outside the 765-pixel client. AWT mouse entry
    # during listener registration can otherwise trigger an extra lazy class load.
    Xvfb :48 -extension GLX -nolisten tcp -noreset -nocursor -fbdir /tmp \
        -screen 0 1600x600x24 > display.log 2>&1 &
    for i in {1..50}; do
        if xdpyinfo >/dev/null 2>&1; then break; fi
        sleep 0.1
    done
    xdpyinfo >/dev/null
    previous=/tmp/empty.xwd
    cp /tmp/Xvfb_screen0 "$previous"
    java -Duser.home=/tmp/home -Xverify:all -Xlog:class+load=info:file=classes.log \
        -Xlog:exceptions=info:file=exceptions.log -cp client.jar client 1 local live lowmem free english game0 \
        > client.log 2>&1 &
    pid=$!
    # The loading bar can disappear while a PNG is being encoded. Take a bounded
    # series of raw snapshots of changed frames first, then inspect them in order.
    shots=()
    for i in {1..250}; do
        if ! cmp -s /tmp/Xvfb_screen0 "$previous"; then
            previous=/tmp/draw-$i.xwd
            cp /tmp/Xvfb_screen0 "$previous"
            shots+=("$previous")
            if [[ ${#shots[@]} -ge 10 ]]; then break; fi
        fi
        if grep -q error_game_js5connect client.log; then break; fi
        sleep 0.005
    done
    for shot in "${shots[@]}"; do
        magick "$shot" -crop 800x600+0+0 +repage -strip /tmp/screen.png
        if [[ $(magick identify -format %k /tmp/screen.png) -gt 2 ]]; then
            cp /tmp/screen.png loading.png
            break
        fi
    done
    sleep 2
    kill -QUIT "$pid"
    magick import -window root -crop 800x600+0+0 -strip frame.png
    sleep 2
    kill -QUIT "$pid"
    magick import -window root -crop 800x600+0+0 -strip repeat.png
    kill -TERM "$pid"
    wait "$pid" || test "$?" = 143
    mkdir /tmp/test /tmp/sample-home
    javac -proc:none -cp client.jar -d /tmp/test /tests/Samples.java
    java -Duser.home=/tmp/sample-home -Xverify:all -cp client.jar:/tmp/test Samples > samples.txt
'
grep -F 'client source: file:/run/client.jar' "$out/classes.log"
grep -F 'error_game_js5connect' "$out/client.log"
if grep -E 'error_game_crash|Exception in thread|VerifyError|LinkageError' "$out/client.log"; then exit 1; fi
test "$(grep -c 'at lf.run(' "$out/client.log")" -ge 2
grep -E 'at (lf\.run|pd\.a|he\.a|kd\.a)\(' "$out/client.log"
test "$(grep -c 'java.net.ConnectException" in method "run"' "$out/exceptions.log")" -eq 4
awk '/source: file:\/run\/client.jar$/ {print $(NF-2)}' "$out/classes.log" | LC_ALL=C sort > "$out/loaded.txt"
tail -1 "$out/samples.txt"
sha256sum "$out"/*.png
