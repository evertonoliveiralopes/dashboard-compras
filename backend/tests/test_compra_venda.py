from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Departamento, Entrada, Fornecedor, ItemEntrada, Loja, Produto, Venda
from app.modules.compra_venda.router import consultar_compra_venda
from app.modules.vendas.schemas import ConsultaVendas


def dia(numero):
    return date(2026, 11, numero)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            Loja(id=1, codigo="1", nome="Loja A", unidade="Matriz"),
            Loja(id=2, codigo="2", nome="Loja B", unidade="Filial"),
            Departamento(id=1, codigo="10", descricao="Mercearia"),
            Produto(id=1, codigo="101", descricao="Arroz", departamento="10"),
            Produto(id=2, codigo="202", descricao="Feijão", departamento="10"),
            Fornecedor(id=1, codigo="F01", razao_social="Alfa"),
            Fornecedor(id=2, codigo="F02", razao_social="Beta"),
            Entrada(id=1, loja_id=1, data_entrada=dia(1), fornecedor_id=1),
            Entrada(id=2, loja_id=1, data_entrada=dia(8), fornecedor_id=2),
            Entrada(id=3, loja_id=2, data_entrada=dia(2), fornecedor_id=1),
            ItemEntrada(id=1, entrada_id=1, produto_id=1, quantidade=10, custo=5),
            ItemEntrada(id=2, entrada_id=2, produto_id=1, quantidade=10, custo=7),
            ItemEntrada(id=3, entrada_id=3, produto_id=1, quantidade=12, custo=10),
            ItemEntrada(id=4, entrada_id=2, produto_id=2, quantidade=5, custo=9),
            Venda(loja_id=1, empresa="LOJA 1", data=dia(4), codigo_produto="101", quantidade=2, valor_liquido=40),
            Venda(loja_id=1, empresa="LOJA 1", data=dia(8), codigo_produto="101", quantidade=1, valor_liquido=20),
            Venda(loja_id=2, empresa="LOJA 2", data=dia(9), codigo_produto="101", quantidade=2, valor_liquido=40, custo_total=32),
            Venda(loja_id=2, empresa="LOJA 2", data=dia(9), codigo_produto="999", descricao="Produto avulso", quantidade=3, valor_liquido=12),
        ])
        db.commit()
        yield db
    engine.dispose()


def consultar(db, **filtros):
    return consultar_compra_venda(ConsultaVendas(**filtros), db)


def test_comparativo_consolida_sem_duplicar_e_calcula_margem_ponderada(db):
    resultado = consultar(db, loja_ids=[1, 2], produto="101", departamento_id=1)
    assert resultado["total"] == 1
    linha = resultado["registros"][0]
    assert linha["quantidade_comprada"] == 32
    assert linha["custo_comprado"] == 240
    assert linha["quantidade_vendida"] == 5
    assert linha["valor_vendido"] == 100
    assert linha["margem"] == Decimal("0.51")
    assert linha["margem_estimada"]
    assert resultado["resumo"]["margem"] == linha["margem"]
    exato = consultar(db, loja_ids=[2], produto="101")["resumo"]
    assert exato["margem"] == Decimal("0.20")
    assert not exato["margem_estimada"]


def test_periodo_preserva_so_compra_so_venda_e_custo_anterior(db):
    resultado = consultar(db, loja_ids=[1], data_inicio=dia(4), data_fim=dia(4), visao="periodo")
    assert resultado["registros"][0]["data"] == dia(4)
    assert resultado["resumo"]["custo_comprado"] is None
    assert resultado["resumo"]["margem"] == Decimal("0.75")
    todos = consultar(db)
    linhas = {linha["codigo"]: linha for linha in todos["registros"]}
    assert linhas["202"]["quantidade_comprada"] == 5 and linhas["202"]["valor_vendido"] is None
    assert linhas["999"]["quantidade_comprada"] is None and linhas["999"]["valor_vendido"] == 12
    assert linhas["999"]["margem_sem_base"]
    assert todos["resumo"]["margem"] is None
    assert todos["resumo"]["margem_sem_base"]


def test_fornecedores_e_todas_as_visoes_usam_o_mesmo_recorte(db):
    for visao in ("produtos", "lojas", "periodo", "departamentos", "fornecedores"):
        dados = consultar(db, loja_ids=[1], fornecedor="F01", visao=visao)
        assert dados["resumo"]["custo_comprado"] == 50
        assert dados["resumo"]["valor_vendido"] == 40
        assert dados["resumo"]["margem"] == Decimal("0.75")
    dados = consultar(db, loja_ids=[1], fornecedor="Beta", visao="fornecedores", pagina=2, por_pagina=1)
    assert dados["total"] == 1 and dados["registros"] == []
    assert dados["resumo"]["valor_vendido"] == 20
    assert dados["resumo"]["custo_comprado"] == 115
    vazio = consultar(db, loja_ids=[77])
    assert vazio["registros"] == [] and vazio["total"] == 0
