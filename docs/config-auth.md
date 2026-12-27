# Configuration and authentication

Profiles are stored in `~/.taiq/config.json` (or `$TAIQ_CONFIG_DIR/config.json`). First use creates `cloud` and `local`; `cloud` is the default. `config init` is safe to repeat and does not replace existing settings.

```bash
taiq config -P local set -u http://127.0.0.1:8280 -g http://127.0.0.1:8281 -d http://127.0.0.1:8282
taiq config -P local set -D
taiq config show
taiq config show -o yaml
taiq config show -o json
```

`-u` sets the TaIQ URL, `-g` the Gateway URL, `-d` the Datalab URL, and `-D` selects the default profile. Set `--profile|-P` before a command or after `config`. `config show` defaults to readable text; `-o` accepts `text`, `table`, `yaml`, `yml`, `json`, or `md`. The default cloud URLs are `https://taiq.einnovator.org`, `https://taiq-gw.einnovator.org` and `https://taiq-datalab.einnovator.org`.

```bash
taiq -P local auth login
taiq -P local auth login -s gw
taiq -P local auth login -s datalab
taiq -P local auth add -s datalab -t TOKEN
taiq -P local auth add -s gw -f token.txt
taiq -P local auth status -s datalab
```

`auth login` opens the service's real login page in a temporary Chrome, Edge, or Chromium profile. This keeps OAuth callbacks on the service origin. The CLI reads only the resulting session cookie and verifies it against the service before saving it. The browser window closes after sign-in. Pass `-b PATH` or set `TAIQ_BROWSER` to choose a browser. The login URL includes `?headless=1`; an updated TaIQ service shows a CLI success page instead of the dashboard. Each service has its own cookie. `auth add` stores a bearer token for one service; a value beginning `session=` is stored as a session cookie instead. Whether bearer authentication works for a route is controlled by that server's authentication middleware. `config show` and `auth status` do not print credentials. On Unix, configuration files are written with owner only permissions.
