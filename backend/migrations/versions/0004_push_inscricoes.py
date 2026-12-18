"""inscrições de notificação (Web Push) das telas da diretoria

Tabela nova, não mexe em nenhum dado existente.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-18
"""
import sqlalchemy as sa
from alembic import op


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('push_inscricoes',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('endpoint', sa.Text(), nullable=False),
    sa.Column('p256dh', sa.String(length=200), nullable=False),
    sa.Column('auth', sa.String(length=100), nullable=False),
    sa.Column('criado_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('endpoint')
    )
    op.create_index(op.f('ix_push_inscricoes_usuario_id'), 'push_inscricoes', ['usuario_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_push_inscricoes_usuario_id'), table_name='push_inscricoes')
    op.drop_table('push_inscricoes')
