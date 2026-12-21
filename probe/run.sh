G=C1297A47-86C4-4C1F-97FA-950631F94777
for P in OPIM2019 IMCP01 TEAMS21 MSRD10; do
  curl -sSL "https://officecdnmac.microsoft.com/pr/$G/MacAutoupdate/0409$P.xml" -o x.xml
  python3 -c "
import plistlib
d=plistlib.load(open('x.xml','rb'))
for i in d[:3]: print('$P', i.get('Title'), i.get('Location'), i.get('FullUpdaterLocation'), [k for k in i.keys()][:30])
" 2>&1 | head -4
done
for U in https://officecdn.microsoft.com/pr/$G/MacAutoupdate/Microsoft_Outlook_16.118.26121439_Updater.pkg https://officecdnmac.microsoft.com/pr/$G/MacAutoupdate/Microsoft_Outlook_16.118.26121439_Updater.pkg https://officecdn.microsoft.com/pr/$G/MacAutoupdate/Microsoft_Outlook_16.93.25011212_Updater.pkg; do curl -sSIL -o /dev/null -w "%{http_code} %{url_effective}\n" "$U"; done
curl -sSL https://statics.teams.cdn.office.net/production-osx/26334.2006.5488.1498/MicrosoftTeams.pkg -o t.pkg -w "teams %{http_code} %{size_download}\n"; sha256sum t.pkg
curl -sSL "https://officecdnmac.microsoft.com/pr/$G/MacAutoupdate/0409TEAMS21.cat" -o t.cat; curl -sSL https://api.github.com/repos/t0rr3sp3dr0/cat2sha/releases/latest | jq -r '.assets[].browser_download_url' | grep linux_amd64 | xargs curl -sSLo c2s; chmod +x c2s; ./c2s < t.cat | head -20
