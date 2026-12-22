"""tipo de login (pc/pessoa) e atendimentos da Psicologia

Só ACRESCENTA: duas colunas em usuarios (com padrão, nenhum login muda de
senha, perfil ou sessão) e uma tabela nova. Os logins de estação que já
existem viram tipo "pc" -- inclusive `recepcao`, que segue igual.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('usuarios', sa.Column('tipo', sa.String(length=10), server_default='pessoa', nullable=False))
    op.add_column('usuarios', sa.Column('nome_exibicao', sa.String(length=80), nullable=True))
    op.execute("UPDATE usuarios SET tipo = 'pc' WHERE username IN ('recepcao', 'direcao', 'pcdirecao')")

    op.create_table('atendimentos_psicologia',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('paciente_id', sa.Integer(), nullable=False),
    sa.Column('data_atendimento', sa.DateTime(timezone=True), nullable=False),
    sa.Column('tipo', sa.String(length=60), nullable=True),
    sa.Column('observacao', sa.String(length=300), nullable=True),
    sa.Column('usuario_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['paciente_id'], ['pacientes.id'], onupdate='CASCADE', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_atendimentos_psicologia_paciente_id'), 'atendimentos_psicologia', ['paciente_id'], unique=False)
    op.create_index(op.f('ix_atendimentos_psicologia_data_atendimento'), 'atendimentos_psicologia', ['data_atendimento'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_atendimentos_psicologia_data_atendimento'), table_name='atendimentos_psicologia')
    op.drop_index(op.f('ix_atendimentos_psicologia_paciente_id'), table_name='atendimentos_psicologia')
    op.drop_table('atendimentos_psicologia')
    op.drop_column('usuarios', 'nome_exibicao')
    op.drop_column('usuarios', 'tipo')
