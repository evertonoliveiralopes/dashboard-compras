from sqlalchemy import Column, ForeignKey, Integer, JSON, String, UniqueConstraint

from app.database import Base


class NotaRecebimento(Base):
    __tablename__ = "notas_recebimento"
    __table_args__ = (UniqueConstraint("loja_id", "fornecedor_id", "serie", "numero", name="uq_recebimento_nf"),)

    id = Column(Integer, primary_key=True)
    loja_id = Column(Integer, ForeignKey("lojas.id"), nullable=False)
    fornecedor_id = Column(Integer, ForeignKey("fornecedores.id"), nullable=False)
    numero = Column(String(30), nullable=False)
    serie = Column(String(10), nullable=False)
    pedido = Column(String(80), nullable=False)
    versao = Column(Integer, nullable=False, default=1)
    encerramento = Column(String(20), index=True)
    itens = Column(JSON, nullable=False)
    historico = Column(JSON, nullable=False)
    __mapper_args__ = {"version_id_col": versao}
