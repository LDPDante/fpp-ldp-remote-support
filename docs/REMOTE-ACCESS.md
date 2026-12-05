# Remote Access Procedure — session handoff

For an AI coding session (or a technician) picking up LDP remote support work from the
LDP bench PC. Read this first; the [RUNBOOK](RUNBOOK.md) has the known issues and fixes,
the [README](../README.md) has provisioning. State below is as of **2026-10-17**.

---

## 1. Ground rules (learned the hard way)

- **Read-only first.** Probe with the HTTP API / read-only SSH before changing anything,
  and say what you found. Ask before anything that changes how a unit behaves at a
  customer site (network, schedule, FPP version, reboot during a show).
- **Never change a unit's WiFi** unless the user explicitly asks — LDP101's WiFi is set
  for the Riardos site on purpose, even when it sits on the bench with no internet.
- **Secrets stay put.** The Tailscale auth key lives in `tailscale.txt` in the repo root
  (gitignored). Don't read or print it — this environment's permission checks block it.
  If a unit needs the key, give the user a command that pipes it straight to the unit
  (see §6).
- **Customer data never goes in git:** `exports/`, `*-portmap*.html`, `*-card*.png`,
  `fleetmap/units.json`, `fleetmap/cache.json` are gitignored. Keep it that way.
- **Some remote writes get blocked** by this environment's permission checks (e.g.
  changing a unit's network config over SSH, deleting files). When that happens, stop
  and give the user the exact FPP-UI steps instead; don't route around it.
- Commits end with the `Co-Authored-By` line the session's instructions give; push to
  `main` only when the user asks or it's an established pattern for the change.

---

## 2. The tools on the bench PC

| What | Where / how |
|---|---|
| Bench PC | Windows 10, Tailscale name `desktop-6tim3g6`, **100.69.208.54**; LAN `192.168.0.63` (Ethernet, bench network, no internet) + `172.20.6.x` (WiFi, internet) |
| Shells | PowerShell (primary) and Git Bash |
| SSH | PowerShell module **Posh-SSH** (no `sshpass`). Units: user `fpp`, password `falcon`; root via `echo falcon \| sudo -S …` |
| Tailscale CLI | `C:\Program Files\Tailscale\tailscale.exe` (not on PATH) |
| Python | 3.14 on PATH (repo tools are stdlib-only, except `make_connect_card.py`: `qrcode`, `pillow`) |
| PHP | `C:\Users\PC3\tools\php83\php.exe` (lint/test plugin pages locally) |
| Screenshots | headless Edge: `msedge.exe --headless=new --screenshot=… <url>` (min window width ~500 px — wrap pages in a fixed-width `<iframe>` to check phone layout) |
| xLights shows | NAS `Z:\` = `\\nas\L Designs Plus`. Riardos: **`E:\RiardosXlights`** (local drive; `Z:\Halloween` is gone). Chilutti: `Z:\Chilutti-1285\Chiliutti26` |

Standard SSH call (multi-line scripts: here-string; avoid `rm` of `/tmp/...` paths in
the command text — a local safety check misreads them as local deletions):

```powershell
Import-Module Posh-SSH
$c = New-Object PSCredential('fpp',(ConvertTo-SecureString 'falcon' -AsPlainText -Force))
$s = New-SSHSession -ComputerName 100.80.226.33 -Credential $c -AcceptKey -Force -WarningAction SilentlyContinue -ConnectionTimeout 15
(Invoke-SSHCommand -SSHSession $s -Command 'uptime -p; vcgencmd get_throttled' -TimeOut 60).Output
Remove-SSHSession $s | Out-Null
```

Copy a file to a unit: `Set-SCPItem -ComputerName <ip> -Credential $c -AcceptKey -Force -Path <local> -Destination /tmp`.

---

## 3. How to reach a unit — decision tree

1. **Is it online in Tailscale?**
   `& 'C:\Program Files\Tailscale\tailscale.exe' status` → look for the unit's name.
   - **online / active** → use its `100.x` address for everything below.
   - **offline, last seen …** → it has no internet, is powered off, or remote support
     is switched off. Nothing to do remotely; tell the user and wait.
2. **On the bench instead?** Try its LAN IP (LDP101: `192.168.0.201`) from this PC's
   Ethernet side. Works with no internet on the unit — but then the unit can't reach
   GitHub/NTP either (see §5 "updating without internet").
3. **Then pick the channel:**

| Need | Use |
|---|---|
| FPP web UI | `http://<100.x>/` |
| Quick status, no login | HTTP API: `/api/fppd/status`, `/api/system/info`, `/api/configfile/<file>.json`, `/api/proxies`, `/api/fppd/schedule` |
| Shell | SSH as `fpp` (port 22 is allowed by the `tag:fpp` ACL); password login works over Tailscale |
| A controller behind the Pi (Falcon, Kulp) | FPP proxy: `http://<100.x>/proxy/<controller-ip>/` (keep the trailing `/`; add the IP under Content Setup → Proxy Settings first). Falcon V4 needs `Accept-Encoding: gzip` from scripts |
| Which prop is on which port | Plugin **Port Map**: `http://<100.x>/plugin.php?plugin=fpp-ldp-remote-support&page=portmap.php` (`&nopage=1` = phone view; `&format=json` = live data; `&view=saved` = map pushed from xLights) |
| xLights | Tools → FPP Connect → Add FPP → the `100.x` IP (mDNS doesn't cross Tailscale) |

**First look at any unit** (read-only, one SSH call):

```bash
uptime -p; date; timedatectl | grep -E 'zone|synchron'
ip -4 -br addr | grep -v '^lo'; ip -4 route | grep default
vcgencmd get_throttled; vcgencmd measure_temp
tailscale status --self --peers=false | head -1
cd /home/fpp/media/plugins/fpp-ldp-remote-support && git log --oneline -1 && git status -s
curl -s localhost/api/fppd/status | head -c 400
```

Read `throttled`: `0x0` clean · `0x50000` under-voltage happened earlier (check
`dmesg | grep -i voltage` for when) · `0x50005` under-voltage **now**.

---

## 4. Unit inventory (Tailscale `tag:fpp` = controllers)

| Unit | Tailscale | What / where | Notes |
|---|---|---|---|
| **ldp101** | 100.80.226.33 | LDP-owned (not for sale). Riardos Halloween show. Pi 3B+, FPP 10.2, host `LDP101` | eth0 **static 192.168.0.201, no gateway** → Falcon **F16V4 192.168.0.106** (static, fw Bld 38, proxied). Internet only via WiFi **"Riardos"** (don't change). Auto-connect on (`/etc/ldp/default_enabled=True`). TZ America/New_York. Schedule: *Riardos Halloween*, every day 00:00–24:00, repeat. Brief under-voltage dips in the first minute after boot only (LRS-350 + buck; suggest buck 5.15–5.2 V at the Pi / heavier leads). Plugin updated 2026-10-17 to `main` (has the **live Port Map**, `614717a`); its Port Map page reads the F16 directly. Ports 7/8 show a red "names look older" note until models are re-uploaded from xLights FPP Connect. Saved map from `Z:\Halloween` (old). Over the `nyc` relay, **SSH (Posh-SSH) times out** while HTTP works fine — use the HTTP API |
| **chilutti-1285** | 100.114.172.12 | Customer Chilutti. Pi 3B+ + PiCap v2, FPP 10 master | Offline since ~2026-09-29. No RTC battery → `FPPD_STARTED` preset starts *Chilutti Christmas* at power-up; ldp-clock service installed 2026-09-29 but **never verified on the unit**. TZ America/Chicago. **Pending when it's back:** check `ldp-clock` service + saved time, preset, TZ, last boot's `fppd.log`; then fix the update block once: `git checkout -- scripts/ldp_clock.sh && git pull` (and `sudo chown fpp:fpp .git/FETCH_HEAD` if needed). Customer says he sent a "designer show file" — not found on the PC or NAS as of 2026-10-09 |
| **schupp-1287** | 100.115.135.68 | Customer Schupp. Pi 3B+ + PiCap v2, FPP **10.4** (32-bit, updated 2026-11-12 from 10.2; PHP 8.4.27 = PHP2Shell fix), host `FPPSchupp1287` | Added 2026-11-11 on the bench (WiFi `SN-INT` 172.20.6.23, eth0 192.168.0.16). Image came up with **SSH disabled** — enabled from Shell In A Box (`http://<ip>:4200`, `sudo systemctl enable --now ssh`). Plugin installed from a git bundle (GitHub clone failed via the dead eth0 gateway). Device approved in Tailscale. `RemoteSupportEnabled=True` (auto-connect on power-up, by request). **No RTC battery** (`oscillator failed`) → set the `FPPD_STARTED` power-up playlist once the show is loaded. Customer in **Aurora, Ohio**: TZ America/New_York, FPP location set to 41.3176, -81.3454. The 10.2→10.4 update failed 3× with `pathspec 'v10.4' did not match` — its `git fetch` went out the dead eth0 gateway (the plugin's metric-50 WiFi route had disappeared); worked after unplugging eth0 + a manual `sudo git fetch origin` in `/opt/fpp` |
| **roemer-1289** | 100.107.222.32 | Customer Roemer. Pi 4 + PiCap v2, FPP **10.4** (32-bit, updated 2026-12-02 from 10.2; PHP 8.4.27 = PHP2Shell fix), host `FPPRoemer1289` | Added 2026-12-02 on the bench (eth0 192.168.0.64 first, then WiFi `SN-INT` 172.20.6.106). SSH was on. Clock came up at Jan 9 2026 (RTC ds1307 unreadable) → fixed with the WiFi route pin + `chronyc burst`/`makestep`. Key on before install; enrolled with no approval wait. `/etc/ldp/name`=Roemer-1289, `RemoteSupportEnabled=True` (auto-connect, by request). 10.4 update: manual fetch first, worked first time (~11 min on the Pi 4). First unit to show the **LDP OLED boot logo** (confirmed after fixing its polarity, `44a40b5`). Customer in **Shenango Township, New Castle, PA**: TZ America/New_York, FPP location 40.9726, -80.3006. Plugin `.git` ended up partly root-owned → `git pull` as fpp fails; update via `POST /api/plugin/fpp-ldp-remote-support/upgrade`. **No RTC** → set the `FPPD_STARTED` power-up playlist once the show is loaded |
| **sottileup-1288** | 100.79.90.75 | Customer Sottile — **replaces sottile-1288** (Pi 3B+). BeagleBone Black + **Kulp K8-B** cape (v4.2, serial D220503151020), host `FPPSottileUP1288` (user-set), description `K8-B` | Added 2026-12-05 on the bench (eth0 192.168.0.13 = dead bench gateway; WiFi via **USB WiFi dongle** — BBB has none built in — `SN-INT` 172.20.6.31; a USB RTL8153 gigabit adapter is eth1). SSH was on. **RTC works** (pcf85363 on the K8-B), clock right from the start. **Has an OLED** — the plugin's boot hook puts the LDP logo on it the same as the PiCap units. WiFi route pinned, key on before install, install ~6 min, enrolled with no approval wait. `/etc/ldp/name`=SottileUP-1288, `RemoteSupportEnabled=True` (auto-connect). TZ America/New_York. FPP **10.4** (updated 2026-12-05 from 10.2: manual `sudo git fetch origin`, then `upgrade_FPP v10.4` in the background — rc=0 in ~10 min; PHP 8.4.28). Rebooted clean: Tailscale back, route pinned, OLED image = LDP logo |
| sottile-1288 | 100.80.90.32 | **Off Sottile's show 2026-12-05** — replaced by sottileup-1288; **to be repurposed (keep it in Tailscale — don't delete)**. Was: Customer Sottile. Pi 3B+, FPP **10.4** (32-bit, updated 2026-11-28 from 10.2; PHP 8.4.27 = PHP2Shell fix), host `FPPSottile1288` (renamed from `FPPSottile` via `/api/settings/HostName`) | Added 2026-11-28 on the bench (WiFi `SN-INT` 172.20.6.113, eth0 192.168.0.64 = dead bench gateway). SSH was on. Came up with the clock at **Jan 9 2026** (NTP unsynced, eth0 route first, RTC ds1307 unreadable) → TLS to GitHub failed `certificate is not yet valid`; fixed by pinning the WiFi route + `chronyc burst`/`makestep`. Key put on **before** install; install then waited for Tailscale device approval and finished on its own. `/etc/ldp/name`=Sottile-1288, `RemoteSupportEnabled=True` (auto-connect, by request). 10.4 update: manual `sudo git fetch origin` first, then `upgrade_FPP v10.4` from SSH — worked first time (~2 min). Customer in **Pennsylvania** (town not given): TZ America/New_York, FPP location not set. **No RTC** → set the `FPPD_STARTED` power-up playlist once the show is loaded |
| **ldp-k40** | 100.124.206.116 | LDP-owned **rental**. PocketBeagle ("K40 Original"), FPP **10.4** (32-bit, updated 2026-11-18 from 10.2; PHP 8.4.27 = PHP2Shell fix), host `FPPK40` | Added 2026-11-17 on the bench (WiFi `SN-INT` 172.20.6.69, eth0 192.168.0.28 = dead bench gateway). SSH was on. GitHub reached only 1/3 until the WiFi route was pinned; plugin then cloned from GitHub (`acf0b71`). `/etc/ldp/name`=LDP-K40, `default_enabled`=True → `RemoteSupportEnabled=True` (auto-connect on power-up). Tailscale 1.104.7 install is slow on the PocketBeagle (~10 min). Without a key the installer's last step (`tailscale up`) waits forever for a browser login — put the key in **before** `fpp_install.sh`. RTC pcf8523 present but unreadable at boot (no battery / never set) → ldp-clock handles it; set the `FPPD_STARTED` power-up playlist once the show is loaded. 10.2→10.4: first try failed `pathspec 'v10.4' did not match` with a *good* WiFi route — the 10.2 updater's fetch gets nothing; fixed by `cd /opt/fpp && sudo git fetch origin`, then `sudo /opt/fpp/scripts/upgrade_FPP v10.4` from SSH (the 10.2 About page greys out the FPP-update row and pushes Upgrade OS). Rebuild on the PocketBeagle took over an hour. TZ America/New_York |
| ldp-pi4-3 | 100.79.59.83 | LDP controller (Pi 4) | Offline since ~2026-09-20; role unknown |
| ldp-f0c1a59e… | 100.73.4.26 | LDP controller, unnamed | Offline since ~2026-09-13; role unknown |

Admin devices (not controllers): `desktop-6tim3g6` (this bench PC), `x99screamer`,
`buffer`, `riardos` (Windows), `pixel-8` (phone).

---

## 5. Common jobs

**Install remote support on a new unit** — README "Provisioning" + "Install". Needs
internet on the unit. Before running `scripts/fpp_install.sh`, make sure the clock is
real (it now waits for NTP itself) and the default route goes out the interface with
internet (it fixes that itself too). **Put the key in `/etc/ldp/tailscale.authkey` (§6) BEFORE running the installer** —
without it the installer's last step (`tailscale up`) waits forever for a browser login.
The plugin deletes the key after enrolling. Verify with `tailscale status --json`
(`BackendState: Running`).

**Standard build checklist (every new unit)** — what the 2026-11 units needed:
1. Find it on the bench WiFi (`172.20.6.x`, scan for `/api/system/info`); SSH `fpp`/`falcon`. No SSH → Shell In A Box `:4200`, `sudo systemctl enable --now ssh`.
2. Internet over WiFi: copy `scripts/ldp_route.sh` to the unit and run it with sudo (pins the WiFi route); clock wrong → `sudo chronyc -a burst 4/4; sudo chronyc -a makestep`. GitHub must answer 200.
3. `/etc/ldp/name` (e.g. `Sottile-1288`), `default_enabled=True` if auto-connect (rentals, or on request); user puts the key on (§6).
4. Clone the plugin into `/home/fpp/media/plugins`, run `scripts/fpp_install.sh` as root (in the background on slow boards); approve the device in Tailscale.
5. FPP 10.2 → 10.4: `cd /opt/fpp && sudo git fetch origin`, then `sudo /opt/fpp/scripts/upgrade_FPP v10.4`; reboot. Check PHP ≥ 8.4.27.
6. Hostname: `PUT /api/settings/HostName` (e.g. `FPPSottile1288`), applies at reboot.
7. **Branding** (automatic with the plugin): header logo + "L Designs Plus", OLED boot logo after the reboot.
8. Timezone/location for the customer; startup (`FPPD_STARTED`) playlist once the show is loaded if there's no RTC battery.
9. Add the unit to the inventory table (§4).

**Update the plugin on a unit**
- Online: FPP Plugin Manager → Update; from the bench PC: `curl -X POST http://<100.x>/api/plugin/fpp-ldp-remote-support/upgrade` (same thing, works when SSH won't connect; returns `{"Status":"OK"}`); or as `fpp` in the plugin dir: `git pull`.
  Check it took: `...&page=portmap.php&nopage=1&format=json` returns JSON (`"live":true`) on the new version, a web page on the old one.
- **No internet (e.g. on the bench):** from the repo on this PC
  `git bundle create <scratch>\ldp.bundle <unit's commit>..main` → `Set-SCPItem` to
  `/tmp` → on the unit, in the plugin dir: `git fetch -q /tmp/ldp.bundle main && git merge --ff-only -q FETCH_HEAD`.

**Push a port map** — `python tools/make_port_map.py <show folder> -c <controller> --title "<name>" --push <100.x or LAN IP>`
(needs plugin with `portmap.php` on the unit). QR card: `python tools/make_connect_card.py --portmap "<unit name>"`.

**Show not playing** — `fppd.log`: a `Stop Now` means someone stopped it and it holds
until the next schedule slot (RUNBOOK "Field gotchas"); otherwise check the clock /
scheduler hold (RUNBOOK "show doesn't start offline").

**Low-voltage warning** — `vcgencmd get_throttled` + `dmesg | grep -i voltage` with
timestamps; boot-only dips vs continuous tell you supply sag vs a bad supply.

**Fleet map** (all Tailscale devices on a map) — `python fleetmap\fleetmap.py`, serves
`http://100.69.208.54:8080/` to the tailnet only. Locations/roles in
`fleetmap/units.json` (gitignored). **Open items:** it isn't auto-started (a session
background task gets killed — needs a Startup-folder launcher with `pythonw`, user
hasn't approved yet); Windows Firewall needs an inbound rule for TCP 8080 from
`100.64.0.0/10` (admin, user runs it); no addresses filled in yet.

---

## 6. Getting the Tailscale key onto a unit (without reading it)

Give the user this to run in their own PowerShell (they type the `fpp` password):

```powershell
$k = (Select-String -Path C:\Users\PC3\fpp-ldp-remote-support\tailscale.txt -Pattern 'tskey-auth-[A-Za-z0-9-]+').Matches[0].Value
ssh fpp@<unit-ip> "echo falcon | sudo -S sh -c 'install -d -m 0700 /etc/ldp && echo $k > /etc/ldp/tailscale.authkey && chmod 600 /etc/ldp/tailscale.authkey && wc -c /etc/ldp/tailscale.authkey'"
```

~62 bytes back = key in place. The current key is reusable, `tag:fpp`, expires
**2026-12-10** — a new one is needed for units provisioned after that.

---

## 7. Where things are

- Plugin code: repo root (`ldp_remote.php`, `portmap.php`, `portmap/`, `scripts/`, `commands/`)
- Bench tools: `tools/` (`make_connect_card.py`, `make_port_map.py`)
- Fleet map: `fleetmap/`
- On a unit: plugin `/home/fpp/media/plugins/fpp-ldp-remote-support`, provisioning
  `/etc/ldp/`, plugin log `/home/fpp/media/logs/plugin-fpp-ldp-remote-support.log`,
  saved port map `/home/fpp/media/config/ldp-portmap.json`, FPP log
  `/home/fpp/media/logs/fppd.log`
