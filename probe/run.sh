curl -sSL "https://data.services.jetbrains.com/products/releases?code=MPS&latest=true&type=release" | jq -c '.[][0].downloads | to_entries | map({k: .key, l: .value.link, c: .value.checksumLink})'
curl -sSL https://edgeupdates.microsoft.com/api/products > e.json
jq -c '.[] | {Product, n: ([.Releases[] | select(.Platform == "MacOS")] | length), top: ([.Releases[] | select(.Platform == "MacOS") | {v: .ProductVersion, t: .PublishedTime, a: (.Artifacts | length)}] | sort_by(.t) | reverse | .[:3])}' e.json
jq -c '.[] | {Product, top: ([.Releases[] | select(.Platform == "Windows" and .Architecture == "x64") | {v: .ProductVersion, t: .PublishedTime}] | sort_by(.t) | reverse | .[:1])}' e.json
for P in EDGE01 EDBT01 EDDV01 EDCN01; do curl -sSL "https://officecdnmac.microsoft.com/pr/C1297A47-86C4-4C1F-97FA-950631F94777/MacAutoupdate/0409$P.xml" -o x.xml -w "$P %{http_code} %{url_effective}\n"; python3 -c "import plistlib;d=plistlib.load(open('x.xml','rb'));print([(i.get('Title'),i.get('Location')) for i in d][:1])" 2>&1 | tail -1; done
for V in 143.0.3650.96 152.0.4191.53; do curl -sSIL -o /dev/null -w "$V %{http_code} %{size_download}\n" "https://officecdnmac.microsoft.com/pr/C1297A47-86C4-4C1F-97FA-950631F94777/MacAutoupdate/MicrosoftEdge-$V.pkg"; done
curl -sSIL -o /dev/null -w "fwlink %{http_code} %{url_effective}\n" "https://go.microsoft.com/fwlink/?linkid=2093504"
curl -sSIL -o /dev/null -w "fwlink-beta %{http_code} %{url_effective}\n" "https://go.microsoft.com/fwlink/?linkid=2099618"
curl -sSIL -o /dev/null -w "fwlink-dev %{http_code} %{url_effective}\n" "https://go.microsoft.com/fwlink/?linkid=2099619"
curl -sSIL -o /dev/null -w "fwlink-canary %{http_code} %{url_effective}\n" "https://go.microsoft.com/fwlink/?linkid=2093293"
