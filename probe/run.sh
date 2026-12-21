G=C1297A47-86C4-4C1F-97FA-950631F94777
for S in SUIT15.xml SUIT15-chk.xml MSOf14.xml MSOf14-chk.xml SUIT15-history.xml; do curl -sSL -o x -w "$S %{http_code}\n" "https://officecdnmac.microsoft.com/pr/$G/MacAutoupdate/0409$S"; python3 -c "
import plistlib;d=plistlib.load(open('x','rb'))
d=d if isinstance(d,list) else [d]
for i in d[:2]: print({k:i.get(k) for k in ('Title','Update Version','Location','FullUpdaterLocation')})" 2>&1 | tail -2; done
for L in 2009112 2158744 525133; do curl -sSIL -o /dev/null -w "fwlink $L %{http_code} %{url_effective}\n" "https://go.microsoft.com/fwlink/?linkid=$L"; done
curl -sSIL -o /dev/null -w "%{http_code} %{url_effective}\n" "https://res.public.onecdn.static.microsoft/mro1cdnstorage/$G/MacAutoupdate/Microsoft_365_and_Office_16.118.26121439_BusinessPro_Installer.pkg"
curl -sSIL -o /dev/null -w "%{http_code} %{url_effective}\n" "https://res.public.onecdn.static.microsoft/mro1cdnstorage/$G/MacAutoupdate/Microsoft_365_and_Office_16.118.26121439_Installer.pkg"
