from alembic import op
import sqlalchemy as sa

revision = "ba2411202601"
down_revision = "191127f58bc6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("usuarios", sa.Column("funcao", sa.String(20)))
    op.add_column("usuarios", sa.Column("loja_notas_id", sa.Integer(), sa.ForeignKey("lojas.id")))
    op.create_table(
        "notas_recebimento",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("loja_id", sa.Integer(), sa.ForeignKey("lojas.id"), nullable=False),
        sa.Column("fornecedor_id", sa.Integer(), sa.ForeignKey("fornecedores.id"), nullable=False),
        sa.Column("numero", sa.String(30), nullable=False),
        sa.Column("serie", sa.String(10), nullable=False),
        sa.Column("pedido", sa.String(80), nullable=False),
        sa.Column("versao", sa.Integer(), nullable=False),
        sa.Column("encerramento", sa.String(20)),
        sa.Column("itens", sa.JSON(), nullable=False),
        sa.Column("historico", sa.JSON(), nullable=False),
        sa.UniqueConstraint("loja_id", "fornecedor_id", "serie", "numero", name="uq_recebimento_nf"),
    )
    op.create_index("ix_notas_recebimento_encerramento", "notas_recebimento", ["encerramento"])


def downgrade():
    op.drop_table("notas_recebimento")
    op.drop_column("usuarios", "loja_notas_id")
    op.drop_column("usuarios", "funcao")
