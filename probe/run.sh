for P in microsoft-365 parallels-desktop; do
  echo "=== $P"
  REF=origin/bump/backfill/$P; git fetch -q origin '+refs/heads/*:refs/remotes/origin/*'; git rev-parse -q --verify $REF >/dev/null || REF=origin/master
  git show $REF:pkgs/$P/vars.json > /tmp/orig.json
  jq 'with_entries(if (.value|type)=="object" and (.value|has("version")) then .value.version="16.0.0" else . end)' /tmp/orig.json > /tmp/t.json
  [ $P = parallels-desktop ] && jq '.["universal-darwin"].version="27.0.0-1"' /tmp/orig.json > /tmp/t.json
  timeout 2000 python3 probe/vars.py $P /tmp/t.json 2>&1 | tail -4
  jq -c . /tmp/t.json
done
