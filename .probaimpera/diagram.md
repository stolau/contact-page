# Architecture diagram

Declares the architecture diagram the API tab draws: groups, parts over `app/` files, and the
edges between them. The server reads the first `json` block below from the pushed code index. A
part's `paths` are globs over repository paths (`*` crosses `/`), and every glob must match a
tracked file. A route added in a file no part covers shows as an unplaced endpoint.

```json
{
  "groups": [
    {"id": "visitor", "label": "Visitor", "kind": "actor"},
    {"id": "owner", "label": "Owner", "kind": "actor"},
    {"id": "browser", "label": "Browser", "kind": "client"},
    {"id": "server", "label": "Flask app", "kind": "server"},
    {"id": "storage", "label": "SQLite", "kind": "storage"}
  ],
  "parts": [
    {
      "id": "pages",
      "label": "Templates and static assets",
      "group": "browser",
      "paths": ["app/templates/*", "app/static/*"]
    },
    {
      "id": "shell",
      "label": "App shell and sign-in",
      "group": "server",
      "paths": [
        "app/__init__.py",
        "app/auth.py",
        "app/totp.py",
        "app/passwords.py",
        "app/security.py"
      ],
      "note": "Public page, owner sign-in, two-factor code and sign-out routes."
    },
    {
      "id": "editors",
      "label": "Page and section editors",
      "group": "server",
      "paths": [
        "app/edit.py",
        "app/direct_edit.py",
        "app/sectionlist.py",
        "app/sections.py",
        "app/sanitize.py",
        "app/fields.py",
        "app/summary.py",
        "app/palette.py",
        "app/styles.py",
        "app/shapes.py",
        "app/notice.py",
        "app/telephone.py"
      ]
    },
    {
      "id": "images",
      "label": "Images",
      "group": "server",
      "paths": ["app/images.py", "app/imagecheck.py"]
    },
    {
      "id": "messages",
      "label": "Contact messages",
      "group": "server",
      "paths": ["app/messages.py"]
    },
    {
      "id": "wizard",
      "label": "Setup wizard",
      "group": "server",
      "paths": ["app/wizard.py", "app/seed.py"]
    },
    {
      "id": "db",
      "label": "Database",
      "group": "storage",
      "paths": ["app/db.py"]
    }
  ],
  "edges": [
    {"from": "visitor", "to": "browser", "label": "views the page, sends a message"},
    {"from": "owner", "to": "browser", "label": "signs in, edits"},
    {"from": "browser", "to": "shell"},
    {"from": "browser", "to": "editors"},
    {"from": "browser", "to": "images"},
    {"from": "browser", "to": "messages"},
    {"from": "browser", "to": "wizard"},
    {"from": "shell", "to": "db"},
    {"from": "editors", "to": "db"},
    {"from": "images", "to": "db"},
    {"from": "messages", "to": "db"},
    {"from": "wizard", "to": "db"}
  ]
}
```
