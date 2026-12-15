# Setup & Workspace Recovery

## Current Workspace Health

The project cannot currently be built, served, or tested because core source and manifest files are either empty directories or zero-byte (`0x00`) corrupted files.

### Verified Intact Files
- [timetable.db](../timetable.db) — SQLite database (`303,104` bytes; 8 tables populated with `Fall 2026` sample data)
- [next.config.js](../frontend/next.config.js) — Next.js configuration and `/api/:path*` proxy rewrite to `http://127.0.0.1:8000/api/:path*`
- [tailwind.config.js](../frontend/tailwind.config.js) — Tailwind CSS configuration
- `frontend/node_modules/` — Partially intact (`next` `14.2.35`, `typescript` `5.9.3`, `lucide-react` `0.395.0` readable; some package manifests such as `react`, `tailwindcss`, and `@dnd-kit/core` are missing `package.json`)

### Missing / Corrupted Items Requiring Restoration
1. **`backend/`** — Directory is empty (`0` files).
2. **`frontend/src/`** — Directory is empty (`0` files).
3. **`frontend/.next/`** — Directory is empty (`0` files).
4. **Zero-filled (`0x00`) files in `frontend/`:**
   - `frontend/package.json` (696 bytes, all null)
   - `frontend/package-lock.json` (57,431 bytes, all null)
   - `frontend/tsconfig.json` (579 bytes, all null)
   - `frontend/postcss.config.js` (82 bytes, all null)
   - `frontend/next-env.d.ts` (228 bytes, all null)
5. **Zero-filled (`0x00`) test files at repository root:**
   - `test_full_suite.py` (5,899 bytes, all null)
   - `test_phase2_verification.py` (3,647 bytes, all null)
   - `test_phase3_verification.py` (3,952 bytes, all null)

## Restoration Checklist

Before attempting to install dependencies or start the servers:

1. **Restore from source/backup:** Re-copy `backend/`, `frontend/`, and the `test_*.py` scripts cleanly from the original machine or repository backup (avoiding interrupted transfers that leave zeroed files or macOS `._*` AppleDouble artifacts).
2. **Backend setup:** Install Python dependencies from the restored `backend/` manifest (not yet present) and start the API server on `127.0.0.1:8000` (matching the rewrite target in [next.config.js](../frontend/next.config.js)).
3. **Frontend setup:** Once `frontend/package.json` and `frontend/src/` are restored, run `npm install` inside `frontend/` to repair `node_modules/` cleanly, then run the Next.js dev server.
4. **Verification:** Run the restored `test_full_suite.py`, `test_phase2_verification.py`, and `test_phase3_verification.py` scripts.

## Inspecting the Existing Database

You can inspect `timetable.db` immediately using Python's built-in `sqlite3` module:

```powershell
@'
import sqlite3
conn = sqlite3.connect("timetable.db")
for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
    count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
    print(f"{name}: {count} rows")
'@ | python -
```
