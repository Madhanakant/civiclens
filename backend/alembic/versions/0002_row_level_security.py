"""Enable row level security on every table.

Hosts such as Supabase expose the public schema through their own web API. With RLS on and no
policies, that API can read nothing. The application connects as the table owner, which RLS does not restrict.
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = ["users", "departments", "reports", "issue_clusters", "ai_analyses", "assignments", "status_history",
          "duplicate_suggestions", "notifications", "feedback", "audit_logs", "alembic_version"]


def upgrade():
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade():
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
