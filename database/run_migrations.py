"""
Database migration runner.

Applies all SQL migration files in database/migrations/ to Supabase
in alphabetical (sequential) order. Each migration is run via the
Supabase management SQL execution endpoint using the service role key.

Usage (from the project root):
    python database/run_migrations.py

Requirements:
    - backend/.env must be populated with SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY
    - pip install supabase python-dotenv (in the backend venv)

IMPORTANT: This runner uses the Supabase REST API to execute SQL. For
complex migrations (e.g., PL/pgSQL functions, DO blocks), use the
Supabase Dashboard SQL Editor instead and paste the migration content.
The migration files remain the source of truth regardless of which
method is used to apply them.
"""

import os
import sys
from pathlib import Path

# ── Load backend .env ────────────────────────────────────────────────────────
# Look for .env relative to this script's location (project root → backend/)
project_root = Path(__file__).parent.parent
backend_env = project_root / "backend" / ".env"

try:
    from dotenv import load_dotenv
    load_dotenv(backend_env)
    print(f"✓ Loaded environment from {backend_env}")
except ImportError:
    print("⚠ python-dotenv not installed. Install it in the backend venv:")
    print("  .venv\\Scripts\\pip install python-dotenv")
    sys.exit(1)

supabase_url = os.getenv("SUPABASE_URL")
service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

if not supabase_url or not service_role_key:
    print("❌ Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY in backend/.env")
    print("   Fill in these values before running migrations.")
    sys.exit(1)

# ── Initialize Supabase client ───────────────────────────────────────────────
try:
    from supabase import create_client
except ImportError:
    print("❌ supabase package not installed. Run:")
    print("   cd backend && .venv\\Scripts\\pip install supabase")
    sys.exit(1)

client = create_client(supabase_url, service_role_key)

# ── Find and sort migration files ────────────────────────────────────────────
migrations_dir = Path(__file__).parent / "migrations"
migration_files = sorted(
    [f for f in migrations_dir.glob("*.sql") if f.stem != ".gitkeep"],
    key=lambda f: f.name
)

if not migration_files:
    print("⚠ No migration files found in database/migrations/")
    sys.exit(0)

print(f"\nFound {len(migration_files)} migration(s) to run:\n")
for f in migration_files:
    print(f"  • {f.name}")
print()

# ── Apply migrations ─────────────────────────────────────────────────────────
failed = []
for migration_file in migration_files:
    sql = migration_file.read_text(encoding="utf-8")
    print(f"▶ Running: {migration_file.name} ...", end=" ", flush=True)

    try:
        # Supabase Python client does not expose a raw SQL execution method
        # directly. We use the PostgREST RPC endpoint with a server-side
        # function, or the Supabase Management API.
        #
        # ALTERNATIVE (recommended for complex migrations with DO blocks):
        #   1. Open Supabase Dashboard → SQL Editor
        #   2. Paste the contents of each .sql file
        #   3. Click Run
        #
        # For a direct psql connection, use:
        #   psql "postgresql://postgres:[password]@[host]:5432/postgres" -f migration_file.sql

        # Attempt via rpc — works if you have a server-side exec_sql function.
        # Most Supabase projects do NOT have this by default.
        # See README for alternative application methods.
        result = client.rpc("exec_sql", {"sql": sql}).execute()
        print("✓ Done")

    except Exception as exc:
        error_msg = str(exc)
        if "exec_sql" in error_msg or "Could not find the function" in error_msg:
            # exec_sql RPC function not found — guide user to manual method
            print("⚠ exec_sql function not available")
            print()
            print("  ╔══════════════════════════════════════════════════════════╗")
            print("  ║  Manual application required for this migration.         ║")
            print("  ║  1. Open: https://app.supabase.com → SQL Editor          ║")
            print(f"  ║  2. Paste the contents of: {migration_file.name:<28}║")
            print("  ║  3. Click Run                                            ║")
            print("  ╚══════════════════════════════════════════════════════════╝")
            print()
        else:
            print(f"❌ Failed: {error_msg}")
            failed.append((migration_file.name, error_msg))

# ── Summary ──────────────────────────────────────────────────────────────────
if failed:
    print(f"\n❌ {len(failed)} migration(s) failed:")
    for name, err in failed:
        print(f"  • {name}: {err}")
    sys.exit(1)
else:
    print("\n✓ Migration run complete.")
    print("\nNext steps:")
    print("  • Verify tables exist: Supabase Dashboard → Table Editor")
    print("  • Verify RLS: Authentication → Policies")
