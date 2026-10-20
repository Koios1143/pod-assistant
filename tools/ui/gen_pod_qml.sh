#!/bin/sh
# Regenerate ui/pod3d/ (QML, meshes, keyframes) from assets/pod/pod.glb. Rerun after build_pod.py.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
out="$root/ui/pod3d"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

/usr/lib/qt6/bin/balsam --manualAnimations -o "$tmp" "$root/assets/pod/pod.glb" >/dev/null
python3 "$root/tools/ui/patch_pod_qml.py" "$tmp/Pod.qml" "$root/assets/pod/pod.glb" "$root/assets/pod/pod-clips.json"
rm -rf "$out"
mkdir -p "$out"
cp -r "$tmp"/. "$out"
echo "wrote $out ($(du -sh "$out" | cut -f1))"
