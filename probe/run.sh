curl -sSL https://edgeupdates.microsoft.com/api/products > e.json
jq -c '.[] | select(.Product=="Stable") | [.Releases[] | select(.Platform == "MacOS" and (.Artifacts|length) > 0) | del(.CVEs)]' e.json
