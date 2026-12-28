"""Registra a origem das importações e a referência dos saldos."""

from alembic import op
import sqlalchemy as sa


revision = "c36025120101"
down_revision = "ba2411202601"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("historico_importacao", sa.Column("usuario_id", sa.Integer()))
    op.create_foreign_key("fk_historico_importacao_usuario", "historico_importacao", "usuarios", ["usuario_id"], ["id"])
    op.add_column("historico_importacao", sa.Column("detalhes", sa.JSON()))
    op.add_column("produtos_lojas", sa.Column("estoque_atual_em", sa.Date()))
    op.add_column("produtos_lojas", sa.Column("estoque_trocas_em", sa.Date()))


def downgrade():
    op.drop_column("produtos_lojas", "estoque_trocas_em")
    op.drop_column("produtos_lojas", "estoque_atual_em")
    op.drop_column("historico_importacao", "detalhes")
    op.drop_constraint("fk_historico_importacao_usuario", "historico_importacao", type_="foreignkey")
    op.drop_column("historico_importacao", "usuario_id")
