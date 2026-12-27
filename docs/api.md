# REST coverage and development

The named commands use the route definitions in `src/taiq_cli/resources.py`. These paths were checked against the live OpenAPI documents on ports 8280, 8281 and 8282, and against the source in ForgeIQ, `taiq-gw-py` and `taiq-datalab-py`. Run `taiq RESOURCE --help` or `taiq SERVICE RESOURCE --help` for each action's description and arguments.

The generic command reaches REST routes exposed by a service, including newly added UI actions:

```bash
taiq -P local api get /api/agents/template
taiq -P local api get /api/endpoints/catalog -s datalab
taiq -P local api post /api/files/table/query -s datalab -f query.json
taiq -P local api patch /api/sessions/SESSION_ID/state -d '{"key":"value"}'
taiq -P local api get /api/files/download -s datalab -q kind=aws -q path=Data/example.csv -S example.csv
taiq -P local api post /api/files/upload -s datalab -U example.csv -m source=store -m kind=aws -m folder=Data
```

Use `-q KEY=VALUE` repeatedly for query parameters and `-F KEY=JSON_VALUE` repeatedly to build a JSON body. `-d` reads JSON from the command line; `-f` reads a JSON file. `-U` attaches a multipart file, `-m` adds form fields, and `-S` saves response bytes. `-o` selects `text`, `table`, `yaml`, `yml`, `json`, or `md` for printed output. REST errors produce a nonzero exit status and the HTTP status code.

From Python, `TaiqClient` is an async context manager. Its `request`, `list`, `get`, `create`, `update`, `delete` and `openapi` methods can be used without importing Click.

```bash
python -m pytest -q tests
```
