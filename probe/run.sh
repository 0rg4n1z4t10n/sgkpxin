git fetch -q origin '+refs/heads/*:refs/remotes/origin/*'
for P in adguard bitwarden gpg-suite macfuse microsoft-365 microsoft-visual-studio-code mozilla-firefox parallels-desktop slack sublime-text; do
  echo "=== $P"
  REF=origin/bump/backfill/$P; git rev-parse -q --verify $REF >/dev/null || REF=origin/master
  git show $REF:pkgs/$P/vars.json > /tmp/orig.json 2>/dev/null || { echo "no vars.json on $REF"; continue; }
  jq 'with_entries(if (.value|type)=="object" and (.value|has("version")) then .value.version="0" else . end)' /tmp/orig.json > /tmp/t.json
  timeout 1500 python3 probe/vars.py $P /tmp/t.json 2>&1 | grep -v '^hashed' | tail -5
  jq -c 'with_entries(.value |= {version, hash})' /tmp/orig.json
  jq -c 'with_entries(.value |= {version, hash, url})' /tmp/t.json
done
