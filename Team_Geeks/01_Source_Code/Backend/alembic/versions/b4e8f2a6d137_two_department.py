"""PRD v6 Track 8: proof photos belong to a task; existing two-department complaints get both tasks."""
from alembic import op
import sqlalchemy as sa

revision = "b4e8f2a6d137"
down_revision = "a3d7e1f4c926"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("attachments", sa.Column("task_id", sa.Integer(), nullable=True))
    # field jobs made before task mode: link them to the complaint's first task, one job per task
    op.execute("""
        UPDATE field_tasks SET task_id = (
            SELECT MIN(t.id) FROM grievance_tasks t WHERE t.reference_no = field_tasks.reference_no)
        WHERE task_id IS NULL
          AND id IN (SELECT MIN(id) FROM field_tasks WHERE task_id IS NULL GROUP BY reference_no)
          AND NOT EXISTS (SELECT 1 FROM field_tasks f JOIN grievance_tasks t ON t.id = f.task_id
                          WHERE t.reference_no = field_tasks.reference_no)
    """)
    # open complaints that already name a second department but have no task for it
    op.execute("""
        INSERT INTO grievance_tasks (reference_no, category_id, department_id, status, due_date,
                                     transfer_locked, deadline_overridden, deadline_override_flagged,
                                     created_at, updated_at)
        SELECT g.reference_no, COALESCE(g.category_id, ''), g.secondary_department_id, 'TRIAGED', g.due_date,
               FALSE, FALSE, FALSE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
        FROM grievances g
        WHERE g.secondary_department_id IS NOT NULL
          AND COALESCE(g.status, '') NOT IN ('RESOLVED', 'CITIZEN_SATISFIED', 'CLOSED', 'SENSITIVE_HOLD')
          AND NOT EXISTS (SELECT 1 FROM grievance_tasks t WHERE t.reference_no = g.reference_no
                          AND t.department_id = g.secondary_department_id)
    """)


def downgrade():
    op.drop_column("attachments", "task_id")
