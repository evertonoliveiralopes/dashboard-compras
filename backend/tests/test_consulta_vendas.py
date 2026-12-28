from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Departamento, Entrada, Fornecedor, ItemEntrada, Loja, Produto, Usuario, Venda
from app.modules.auth.security import exigir_acesso_geral
from app.modules.vendas.router import obter_lojas, obter_vendas
from app.modules.vendas.schemas import ConsultaVendas


def dia(numero):
    return date(2026, 11, numero)


@pytest.fixture
def sessao():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            Loja(id=1, codigo="1", nome="Loja A", unidade="Matriz"),
            Loja(id=2, codigo="2", nome="Loja B", unidade="Filial"),
            Loja(id=3, codigo="4", nome="Loja C", unidade="Filial", ativo=False),
            Departamento(id=1, codigo="20", descricao="Mercearia"),
            Produto(id=5, codigo="101", descricao="Arroz", departamento="20"),
            Fornecedor(id=10, codigo="X10", razao_social="Alimentos Alfa"),
            Fornecedor(id=20, codigo="X20", razao_social="Distribuidora Beta", nome_fantasia="Beta"),
        ])
        db.add_all([
            Entrada(id=1, loja_id=1, data_entrada=dia(3), fornecedor_id=10),
            Entrada(id=2, loja_id=1, data_entrada=dia(9), fornecedor_id=20),
            Entrada(id=3, loja_id=2, data_entrada=dia(2), fornecedor_id=10),
        ])
        db.add_all([ItemEntrada(entrada_id=entrada, produto_id=5) for entrada in (1, 1, 2, 3)])
        db.add_all([
            Venda(loja_id=1, empresa="LOJA 1", data=dia(1), codigo_produto="101", quantidade=1, valor_liquido=5),
            Venda(loja_id=1, empresa="LOJA 1", data=dia(5), codigo_produto="101", quantidade=2.5, valor_liquido=20, valor_total=50),
            Venda(loja_id=1, empresa="LOJA 1", data=dia(9), codigo_produto="101", quantidade=1, valor_liquido=10),
            Venda(loja_id=2, empresa="LOJA 2", data=dia(10), codigo_produto="101", quantidade=4, valor_total=30),
            Venda(loja_id=2, empresa="LOJA 2", data=dia(11), codigo_produto="777", descricao="Produto avulso", quantidade=3, valor_liquido=12),
            Venda(loja_id=3, empresa="LOJA 4", data=dia(10), codigo_produto="101", quantidade=1, valor_liquido=2),
            Venda(empresa="IMPORTAÇÃO ANTIGA", data=dia(12), codigo_produto="999", descricao="Histórico", valor_liquido=3),
        ])
        db.commit()
        yield db
    engine.dispose()


def consulta(db, **filtros):
    return obter_vendas(ConsultaVendas(**filtros), db)


def test_lojas_periodo_e_faturamento_liquido(sessao):
    dados = consulta(sessao, loja_ids=[1, 2], visao="lojas", data_inicio="2026-11-05", data_fim="2026-11-10")
    assert {linha["loja_id"]: linha["valor"] for linha in dados["registros"]} == {1: 30, 2: 30}
    assert dados["resumo"]["valor"] == 60
    assert dados["resumo"]["quantidade"] == Decimal("7.5")
    assert dados["resumo"]["produtos"] == 1
    assert dados["periodo"] == {"inicio": dia(5), "fim": dia(10)}
    todas = consulta(sessao, visao="lojas")
    assert todas["resumo"]["lojas"] == 4
    assert todas["resumo"]["valor"] == 82
    assert [loja["id"] for loja in obter_lojas(sessao)] == [1, 2]
    assert [loja["id"] for loja in obter_lojas(sessao, incluir_inativas=True)] == [1, 2, 3]


def test_fornecedor_por_data_e_loja_sem_duplicar_vendas(sessao):
    dados = consulta(sessao, loja_ids=[1, 2], visao="fornecedores")
    assert {linha["fornecedor"]: linha["valor"] for linha in dados["registros"]} == {
        "Alimentos Alfa": 50, "Beta": 10, None: 17,
    }
    por_dia = consulta(sessao, loja_ids=[1, 2], fornecedor="X10", visao="periodo")
    assert [linha["data"] for linha in por_dia["registros"]] == [dia(10), dia(5)]
    assert por_dia["resumo"]["movimentos"] == 2


def test_filtros_paginacao_e_acesso(sessao):
    dados = consulta(sessao, departamento_id=1, produto="arr", visao="departamentos")
    assert [linha["departamento"] for linha in dados["registros"]] == ["Mercearia"]
    assert dados["periodo"] == {"inicio": date(2026, 10, 14), "fim": dia(12)}
    sem_departamento = consulta(sessao, departamento_id=0, por_pagina=1, pagina=2)
    assert sem_departamento["total"] == 2
    assert [linha["codigo"] for linha in sem_departamento["registros"]] == ["999"]
    sem_pagina = consulta(sessao, departamento_id=0, por_pagina=1, pagina=3)
    assert sem_pagina["total"] == 2 and not sem_pagina["registros"]
    with pytest.raises(HTTPException) as data_invalida:
        consulta(sessao, data_inicio=dia(10), data_fim=dia(1))
    assert data_invalida.value.status_code == 422
    for funcao in ("notas", "fiscal"):
        with pytest.raises(HTTPException) as sem_acesso:
            exigir_acesso_geral(Usuario(funcao=funcao))
        assert sem_acesso.value.status_code == 403
