# Module template

The layout every module follows. Copy this folder, do not edit it in place:

```
cp -r modules/_template modules/<name>      # then rename imports from modules._template to modules.<name>
```

| File | Role |
|---|---|
| `manifest.yaml` | name, kind, version, `contract_version`, capabilities; served at `GET /manifest` |
| `app.py` | `create_app()` FastAPI factory, routes, error handlers (`{code, message, retryable}`) |
| `service.py` | pure logic, no HTTP; unit-testable on its own |
| `schemas.py` | pydantic request and response models |
| `requirements.txt` | pinned dependencies of this module only |
| `tests/` | the module's own unit and route tests |
| `README.md` | what the module does, its config, how it differs from the contract (nothing should) |

This example implements only `/health` and `/manifest`. A real module adds its kind's endpoint
(see `contracts/<kind>.yaml`) and must pass `pytest contracts/tests --base-url <url> --kind <kind>`.

Run (from `backend/`): `uvicorn --factory modules._template.app:create_app --host 127.0.0.1 --port 8190`
Test (from `backend/`): `pytest modules/_template/tests`
