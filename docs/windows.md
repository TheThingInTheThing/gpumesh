# Windows setup

Windows has the most setup friction of any platform, and almost all of it comes
down to one thing: **the Windows Firewall** silently blocking the coordinator
port. This page walks through the three gotchas in order, then tells you how to
tell a firewall block apart from a coordinator that is simply not running.

## 1. Run the coordinator as Administrator

`gpumesh serve` tries to add a firewall rule for you automatically — but on
Windows, adding a rule is a privileged operation, and `try_add_firewall_rule()`
in `gpumesh/utils.py` **silently does nothing** when you are not an
Administrator. It prints a warning and carries on, so the coordinator starts
"successfully" while workers on other machines can never reach it.

Run the coordinator from an **Administrator** terminal:

1. Press <kbd>Win</kbd>, type `Terminal` or `PowerShell`.
2. Right-click the result and choose **Run as administrator**.
3. Start the coordinator there:

   ```bash
   gpumesh serve --port 8000 --token mysecret
   ```

   You should see the firewall rule get added (no "need admin" warning).

## 2. Prefer not to run as Administrator? Add the rule manually with `netsh`

If you would rather not run as admin, add the firewall rule yourself once, then
run `gpumesh serve` from a normal terminal afterwards:

```bash
netsh advfirewall firewall add rule name=gpumesh-8000 dir=in action=allow protocol=TCP localport=8000 profile=any edge=yes
```

Adjust `localport` if you use a different `--port`. This is exactly what
`try_add_firewall_rule()` runs for you when it has the privileges.

## 3. `gpumesh` vs `python -m gpumesh`

If `gpumesh` is not on your `PATH` (very common after a `pip install --user`,
or when using a freshly-activated virtualenv), call it through the module
instead:

```bash
python -m gpumesh serve --port 8000 --token mysecret
python -m gpumesh join http://10.126.13.54:8000 --token mysecret
```

Both spellings do the same thing; `python -m gpumesh` just does not depend on
the console-script directory being on your `PATH`. If the plain `gpumesh`
command gives you a "not recognized" error, this is the fix.

## 4. Firewall block vs coordinator not running: 10060 vs 10061

When a worker cannot connect, Windows reports one of two errors, and they mean
different things:

| Windows error | What it means | Likely cause | Fix |
|---|---|---|---|
| `TimeoutError` / **10060** (connection timed out) | The connection never got through | **Windows Firewall** dropped the packet — the coordinator is up, but the port is closed to other machines | Fix the firewall rule (steps 1 or 2), or check you used the right address/IP |
| `ConnectionRefusedError` / **10061** (connection refused) | Nothing was listening | The **coordinator is not running** (or not on that `--port` / address) | Start `gpumesh serve` on machine A, check the URL and `--port` |

The worker also prints different advice for the two cases, so read its message
before guessing. A useful rule of thumb: if the coordinator's own `Join from
THIS machine` (the `127.0.0.1` one) works but the `Join from ANOTHER machine`
(LAN IP) one times out, that is a firewall block — the coordinator is fine, the
network path is not.

## In short

1. Start the coordinator as **Administrator** (or add the `netsh` rule once).
2. Use `python -m gpumesh` if `gpumesh` is not on your `PATH`.
3. **10060 = firewall**, **10061 = coordinator not running**.