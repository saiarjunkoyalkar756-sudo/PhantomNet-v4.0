# Support — PhantomNet

Thanks for using PhantomNet. Here is how to get help efficiently.

## Before Opening an Issue

Please check:
- [README.md](README.md) — quick start, validation commands, and honest scope
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — component boundaries
- [docs/OPEN_SOURCE_SELF_HOSTING.md](docs/OPEN_SOURCE_SELF_HOSTING.md) — PostgreSQL-first community compose setup
- [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) — API reference
- Existing closed issues

## Where to Ask

| Need | Channel |
|---|---|
| Bug report | Open an issue using the **Bug Report** template (include sanitized diagnostic output) |
| Feature request | Open an issue using the **Feature Request** template |
| Questions & self-hosting help | GitHub Discussions (when enabled) |
| Security vulnerability | **Private only** — see [SECURITY.md](SECURITY.md) |

## Diagnostic Information

When reporting deployment or runtime bugs, attach sanitized output (never secrets or `.env` values) from:

```bash
docker compose -f deploy/community/docker-compose.yml ps
./phantomnet-cli health || true
```
