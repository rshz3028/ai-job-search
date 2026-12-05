# Portal plugins

A job board the blanket search (`tools/search_all.py`) can query without a browser. One file per board:

- `tools/portals/<name>.py`: shipped with the engine (generic boards anyone can use).
- `user/portals/<name>.py`: your own (gitignored with the rest of `user/`).

Contract (the whole of it):

```python
LANG = "de"          # optional: send this board only queries in this language
def search(query: str, page: int, cfg: dict) -> list[dict]:
    # cfg = the track config (location, jobage_days, any key you add for this board)
    return [{"company": ..., "title": ..., "url": ..., "location": ..., "posted": ...}]
    # optional "description": run raw HTML/text through tracks.common.guarded() first (untrusted input)
```

Rules: public pages or a documented API only, no login, no CAPTCHA solving, respect the site's terms and
`python tools/robots_check.py <url>`; keep volume low (search_all pauses between requests). A file whose name
matches a built-in portal is ignored, and a plugin that fails to import is reported and skipped.

Use it: add `<name>` to the track's `"portals"` list, or test with
`python tools/search_all.py --portals <name> --top 1 --track <track>`. `/add-portal` writes and tests one.
