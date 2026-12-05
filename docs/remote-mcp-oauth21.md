# Remote VM MCP Server with OAuth 2.1 PKCE

Architecture for exposing Linux workstation tools and async coding-agent control to remote AI clients over Streamable HTTP without weakening box security.

## Why build a zero-dependency Node server

Commercial connectors often require opening inbound ports, sharing static bearer tokens, or running heavy frameworks. A single-file Node 24 stdlib server bound to `127.0.0.1` behind a reverse proxy keeps the attack surface minimal and auditable.

## Security architecture

1. **OAuth 2.1 with PKCE + RFC 7591 Dynamic Client Registration:** Exposes `/.well-known/oauth-authorization-server` and `/oauth/authorize` behind the host's primary login session, presenting an explicit Approve/Deny consent page before issuing scoped tokens.
2. **Hardcoded credential denylist after `realpath`:** Every file tool (`read_file`, `write_file`, `edit_file`, `list_dir`, `grep_search`) resolves symlinks with `fs.realpathSync` before checking against a denylist covering `/etc/agent/secrets`, `.env*`, SSH private keys, OAuth tokens, and tunnel credentials.
3. **Structured audit log:** Every tool invocation appends caller ID, timestamp, tool name, and sanitized arguments to a `0600` NDJSON audit file.

## Tool surface (14 tools)

- **Inspection:** `search_docs` (queries local hybrid RAG), `read_file`, `list_dir`, `find_files`, `grep_search`, `vm_status`.
- **Mutation and execution:** `write_file`, `edit_file`, `run_command`.
- **Async agent orchestration:** `agy_start`, `agy_reply`, `agy_status`, `agy_list`, `agy_cancel`, allowing a mobile or web client to kick off long-running coding sessions and check results asynchronously.
