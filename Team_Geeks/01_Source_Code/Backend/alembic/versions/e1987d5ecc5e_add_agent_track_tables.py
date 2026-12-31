"""add agent track tables

Revision ID: e1987d5ecc5e
Revises: e097870440d7
Create Date: 2026-12-24 11:06:17.965631
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'e1987d5ecc5e'
down_revision: Union[str, Sequence[str], None] = 'e097870440d7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database that already ran the app has these tables (create_all made them at startup): leave those alone.
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if 'ag_assessments' not in existing:
        op.create_table('ag_assessments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('reference_no', sa.String(length=50), nullable=False),
        sa.Column('input_id', sa.String(length=40), nullable=False),
        sa.Column('factors_json', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('reference_no', 'input_id')
        )
        with op.batch_alter_table('ag_assessments', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_ag_assessments_reference_no'), ['reference_no'], unique=False)

    if 'ag_cm_state' not in existing:
        op.create_table('ag_cm_state',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('reference_no', sa.String(length=40), nullable=False),
        sa.Column('action', sa.String(length=60), nullable=False),
        sa.Column('last_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('reference_no', 'action')
        )
        with op.batch_alter_table('ag_cm_state', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_ag_cm_state_reference_no'), ['reference_no'], unique=False)

    if 'ag_duplicate_pairs' not in existing:
        op.create_table('ag_duplicate_pairs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('ref_a', sa.String(length=50), nullable=False),
        sa.Column('ref_b', sa.String(length=50), nullable=False),
        sa.Column('verdict', sa.String(length=10), nullable=False),
        sa.Column('judged_by', sa.String(length=8), nullable=False),
        sa.Column('quote_a', sa.Text(), nullable=False),
        sa.Column('quote_b', sa.Text(), nullable=False),
        sa.Column('incident_id', sa.Integer(), nullable=True),
        sa.Column('joiner_ref', sa.String(length=50), nullable=True),
        sa.Column('raise_pending', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('ref_a', 'ref_b')
        )
        with op.batch_alter_table('ag_duplicate_pairs', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_ag_duplicate_pairs_incident_id'), ['incident_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_ag_duplicate_pairs_ref_a'), ['ref_a'], unique=False)
            batch_op.create_index(batch_op.f('ix_ag_duplicate_pairs_ref_b'), ['ref_b'], unique=False)

    if 'ag_questions' not in existing:
        op.create_table('ag_questions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('reference_no', sa.String(length=50), nullable=False),
        sa.Column('factors_json', sa.Text(), nullable=False),
        sa.Column('answers_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
        )
        with op.batch_alter_table('ag_questions', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_ag_questions_reference_no'), ['reference_no'], unique=True)

    if 'ag_reviews' not in existing:
        op.create_table('ag_reviews',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('reference_no', sa.String(length=50), nullable=False),
        sa.Column('input_id', sa.String(length=60), nullable=False),
        sa.Column('kind', sa.String(length=8), nullable=False),
        sa.Column('codes', sa.String(length=80), nullable=False),
        sa.Column('decision', sa.String(length=12), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('reference_no', 'input_id', 'kind')
        )
        with op.batch_alter_table('ag_reviews', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_ag_reviews_reference_no'), ['reference_no'], unique=False)

    if 'ag_verify_results' not in existing:
        op.create_table('ag_verify_results',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('reference_no', sa.String(length=40), nullable=False),
        sa.Column('verdict', sa.String(length=20), nullable=False),
        sa.Column('reasons', sa.String(length=200), nullable=False),
        sa.Column('explanation', sa.String(length=300), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
        )
        with op.batch_alter_table('ag_verify_results', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_ag_verify_results_reference_no'), ['reference_no'], unique=False)


def downgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    with op.batch_alter_table('ag_verify_results', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_ag_verify_results_reference_no'))

    op.drop_table('ag_verify_results')
    with op.batch_alter_table('ag_reviews', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_ag_reviews_reference_no'))

    op.drop_table('ag_reviews')
    with op.batch_alter_table('ag_questions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_ag_questions_reference_no'))

    op.drop_table('ag_questions')
    with op.batch_alter_table('ag_duplicate_pairs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_ag_duplicate_pairs_ref_b'))
        batch_op.drop_index(batch_op.f('ix_ag_duplicate_pairs_ref_a'))
        batch_op.drop_index(batch_op.f('ix_ag_duplicate_pairs_incident_id'))

    op.drop_table('ag_duplicate_pairs')
    with op.batch_alter_table('ag_cm_state', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_ag_cm_state_reference_no'))

    op.drop_table('ag_cm_state')
    with op.batch_alter_table('ag_assessments', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_ag_assessments_reference_no'))

    op.drop_table('ag_assessments')
    # ### end Alembic commands ###
