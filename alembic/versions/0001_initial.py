"""Initial schema: five application tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def timestamp(name):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade():
    op.create_table(
        "users", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="operator"),
        timestamp("created_at"),
        sa.CheckConstraint("role IN ('operator','admin')", name="ck_users_role"),
    )
    op.create_table(
        "projects", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False), sa.Column("description", sa.Text),
        timestamp("created_at"),
    )
    op.create_table(
        "labels", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(64), nullable=False, unique=True),
        sa.Column("color", sa.String(7), nullable=False, server_default="#6b7280"),
        sa.CheckConstraint("length(color) = 7 AND substr(color, 1, 1) = '#'", name="ck_labels_color"),
    )
    if op.get_context().dialect.name == "postgresql":
        op.create_check_constraint("ck_labels_hex", "labels", "color ~ '^#[0-9a-fA-F]{6}$'")
    op.create_table(
        "tasks", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assignee_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("label_id", sa.Integer, sa.ForeignKey("labels.id", ondelete="SET NULL")),
        sa.Column("title", sa.String(200), nullable=False), sa.Column("description", sa.Text),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
        sa.Column("priority", sa.String(16), nullable=False, server_default="medium"),
        timestamp("created_at"), timestamp("updated_at"),
        sa.CheckConstraint("status IN ('open','in_progress','done')", name="ck_tasks_status"),
        sa.CheckConstraint("priority IN ('low','medium','high')", name="ck_tasks_priority"),
    )
    op.create_table(
        "comments", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("task_id", sa.Integer, sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Integer, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("body", sa.Text, nullable=False), timestamp("created_at"),
        sa.CheckConstraint("length(trim(body)) > 0", name="ck_comments_body"),
    )


def downgrade():
    for table in ("comments", "tasks", "labels", "projects", "users"):
        op.drop_table(table)
