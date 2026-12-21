set -x
curl -sSL https://edgeupdates.microsoft.com/api/products | jq -c '.[] | {Product, Releases: [.Releases[] | select(.Platform == "MacOS") | del(.CVEs)][:1]}'
for P in EDGE01 EDBT01 EDDV01 EDCN01; do for G in C1297A47-86C4-4C1F-97FA-950631F94777 03adf619-38c6-4249-95ff-4a01c0ffc962; do curl -sS -o /dev/null -w "$P $G %{http_code}\n" "https://officecdnmac.microsoft.com/pr/$G/MacAutoupdate/0409$P.xml"; done; done
for C in FL QA WRS IIE PCE MPS IIC PCC; do echo "== $C"; curl -sSL "https://data.services.jetbrains.com/products/releases?code=$C&latest=true&type=release" | jq -c '.[][0] | {date, version, build, mac: .downloads.mac.link}'; done
