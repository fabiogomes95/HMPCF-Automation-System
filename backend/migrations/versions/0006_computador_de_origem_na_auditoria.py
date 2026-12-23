"""endereco do computador de origem na auditoria

So ACRESCENTA uma coluna (vazia nos registros antigos).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-23
"""
import sqlalchemy as sa
from alembic import op


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('logs_auditoria', sa.Column('ip', sa.String(length=45), nullable=True))


def downgrade() -> None:
    op.drop_column('logs_auditoria', 'ip')
