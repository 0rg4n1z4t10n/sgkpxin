# Backfill result

Built on `56408a57e5c53947774972e906ef5445625f9438`. Each package is on its own `bump/backfill/<pkg>` branch.

- `jetbrains-mps` → `bump/backfill/jetbrains-mps` (57 commits)
  - 28 versions added (2024.3.1@aarch64,x86_64 … 2026.1.3@aarch64,x86_64); 2 already recorded or shadowed by a newer release
  - note: 2026.2.1 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2026.2/MPS-2026.2.1-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2026.2.1/MPS-2026.2.1-macos-aarch64.dmg)
  - note: 2026.1.3 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2026.1/MPS-2026.1.3-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2026.1.3/MPS-2026.1.3-macos-aarch64.dmg)
  - note: 2026.1.2 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2026.1/MPS-2026.1.2-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2026.1.2/MPS-2026.1.2-macos-aarch64.dmg)
  - note: 2026.1.1 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2026.1/MPS-2026.1.1-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2026.1.1/MPS-2026.1.1-macos-aarch64.dmg)
  - note: 2025.3.4 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.3/MPS-2025.3.4-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.3.4/MPS-2025.3.4-macos-aarch64.dmg)
  - note: 2025.3.3 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.3/MPS-2025.3.3-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.3.3/MPS-2025.3.3-macos-aarch64.dmg)
  - note: 2025.3.2 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.3/MPS-2025.3.2-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.3.2/MPS-2025.3.2-macos-aarch64.dmg)
  - note: 2025.3.1 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.3/MPS-2025.3.1-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.3.1/MPS-2025.3.1-macos-aarch64.dmg)
  - note: 2025.2.6 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.2/MPS-2025.2.6-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.2.6/MPS-2025.2.6-macos-aarch64.dmg)
  - note: 2025.2.5 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.2/MPS-2025.2.5-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.2.5/MPS-2025.2.5-macos-aarch64.dmg)
  - note: 2025.2.4 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.2/MPS-2025.2.4-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.2.4/MPS-2025.2.4-macos-aarch64.dmg)
  - note: 2025.2.3 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.2/MPS-2025.2.3-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.2.3/MPS-2025.2.3-macos-aarch64.dmg)
  - note: 2025.2.2 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.2/MPS-2025.2.2-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.2.2/MPS-2025.2.2-macos-aarch64.dmg)
  - note: 2025.2.1 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.2/MPS-2025.2.1-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.2.1/MPS-2025.2.1-macos-aarch64.dmg)
  - note: 2025.1.6 aarch64-darwin: file name changed: https://download.jetbrains.com/mps/2025.1/MPS-2025.1.6-macos-aarch64.dmg (template gives https://download.jetbrains.com/mps/2025.1.6/MPS-2025.1.6-macos-aarch64.dmg)
  - … 36 more notes in the data file
- `macfuse` → `bump/backfill/macfuse` (43 commits)
  - converted to vars.json at 4.5.0@aarch64,x86_64
  - fixed: unpack with 7-Zip (macFUSE 5 ships an APFS disk image); OSXFUSE.framework is optional
  - 20 versions added (4.6.0@aarch64,x86_64 … 5.5.0@aarch64,x86_64)
- `microsoft-365` → `bump/backfill/microsoft-365` (103 commits)
  - converted to vars.json at 16.70.23021201@aarch64,x86_64
  - fixed: allow vars.url (new installers are only on Microsoft's onecdn host); Teams is optional
  - 50 versions added (16.71.23031200@aarch64,x86_64 … 16.109.26053122@aarch64,x86_64)
  - note: 16.110.26061317 universal-darwin: no downloadable file
  - note: 16.110.26062112 universal-darwin: no downloadable file
  - note: 16.110.26062818 universal-darwin: no downloadable file
  - note: 16.111.26071325 universal-darwin: no downloadable file
  - note: 16.111.26071913 universal-darwin: no downloadable file
  - note: 16.111.26072617 universal-darwin: no downloadable file
  - note: 16.111.26080215 universal-darwin: no downloadable file
  - note: 16.112.26081010 universal-darwin: no downloadable file
  - note: 16.112.26081720 universal-darwin: no downloadable file
  - note: 16.112.26082125 universal-darwin: no downloadable file
  - note: 16.112.26083020 universal-darwin: no downloadable file
  - note: 16.112.26090911 universal-darwin: no downloadable file
  - note: 16.113.26091433 universal-darwin: no downloadable file
  - note: 16.113.26091740 universal-darwin: no downloadable file
  - note: 16.113.26092012 universal-darwin: no downloadable file
  - … 11 more notes in the data file
- `microsoft-visual-studio-code` → `bump/backfill/microsoft-visual-studio-code` (343 commits)
  - converted to vars.json at 1.76.2@aarch64,x86_64
  - fixed: wrap Code (the main binary is no longer Electron), and only executables from app/bin
  - 170 versions added (1.77.0@aarch64,x86_64 … 1.151.1@aarch64,x86_64)

**268 versions added on 4 branches.**

## Frozen (no new versions expected)


## Collector errors

- none
