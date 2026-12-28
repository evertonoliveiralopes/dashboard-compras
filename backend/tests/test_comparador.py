from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Departamento, Entrada, ItemEntrada, Loja, Produto, Venda
from app.modules.comparador.router import ConsultaComparador, ConsultaPromocao, consultar_comparador, consultar_promocao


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
            Departamento(id=2, codigo="20", descricao="Hortifruti"),
            Produto(id=1, codigo="101", descricao="Arroz", departamento="10"),
            Produto(id=2, codigo="202", descricao="Banana", departamento="20"),
            Entrada(id=1, loja_id=1, data_entrada=dia(1)),
            Entrada(id=2, loja_id=1, data_entrada=dia(8)),
            Entrada(id=3, loja_id=2, data_entrada=dia(8)),
            ItemEntrada(id=1, entrada_id=1, produto_id=1, quantidade=10, custo=5),
            ItemEntrada(id=2, entrada_id=2, produto_id=1, quantidade=10, custo=7),
            ItemEntrada(id=3, entrada_id=3, produto_id=2, quantidade=10, custo=4),
            Venda(loja_id=1, empresa="LOJA 1", data=dia(1), codigo_produto="101", valor_liquido=100, valor_total=150),
            Venda(loja_id=1, empresa="LOJA 1", data=dia(8), codigo_produto="101", valor_total=85),
            Venda(loja_id=2, empresa="LOJA 2", data=dia(8), codigo_produto="202", valor_liquido=35),
            Venda(loja_id=1, empresa="LOJA 1", data=dia(15), codigo_produto="999"),
        ])
        db.commit()
        yield db
    engine.dispose()


def consultar(db, **filtros):
    parametros = {"base_inicio": dia(1), "base_fim": dia(1), "comparado_inicio": dia(8), "comparado_fim": dia(8)}
    return consultar_comparador(ConsultaComparador(**(parametros | filtros)), db)


def consultar_lista(db, codigos, **filtros):
    parametros = {"base_inicio": dia(1), "base_fim": dia(1), "comparado_inicio": dia(8), "comparado_fim": dia(8)}
    return consultar_promocao(ConsultaPromocao(produto_codigos=codigos, **(parametros | filtros)), db)


def test_compara_valor_liquido_e_departamento_sem_base(db):
    dados = consultar(db)
    assert dados["total"]["diferenca"] == 20
    assert dados["total"]["variacao"] == Decimal("0.2")
    departamentos = {linha["nome"]: linha for linha in dados["departamentos"]}
    assert departamentos["Mercearia"]["variacao"] == Decimal("-0.15")
    assert departamentos["Hortifruti"]["base"]["valor"] == 0
    assert departamentos["Hortifruti"]["diferenca"] == 35
    assert departamentos["Hortifruti"]["variacao"] is None
    assert consultar(db, loja_ids=[1])["total"]["variacao"] == Decimal("-0.15")


def test_compara_custos_na_data_e_suporta_periodos_sobrepostos(db):
    dados = consultar(db, tipo="entradas", base_fim=dia(8), comparado_inicio=dia(8), comparado_fim=dia(10))
    assert dados["total"]["base"]["valor"] == 160
    assert dados["total"]["comparado"]["valor"] == 110
    assert dados["total"]["variacao"] == Decimal("-0.3125")
    assert dados["departamentos"][0]["variacao"] == 0


def test_nao_trata_falta_de_registro_ou_valor_como_queda(db):
    resultado = consultar(db, comparado_inicio=dia(9), comparado_fim=dia(10))
    assert resultado["total"]["comparado"]["estado"] == "sem_dados"
    assert resultado["total"]["variacao"] is None
    assert resultado["departamentos"][0]["diferenca"] is None
    incompleto = consultar(db, comparado_fim=dia(15))
    assert incompleto["total"]["comparado"]["estado"] == "incompleto"
    assert incompleto["total"]["variacao"] is None
    with pytest.raises(HTTPException) as intervalo_invalido:
        consultar(db, base_inicio=dia(8))
    assert intervalo_invalido.value.status_code == 422


def test_promocao_exclui_produtos_fora_da_lista_e_colapsa_repetidos(db):
    resultado = consultar_lista(db, ["101", "101"])
    assert resultado["total"]["base"]["valor"] == 100
    assert resultado["total"]["comparado"]["valor"] == 85
    assert resultado["total"]["variacao"] == Decimal("-0.15")
    assert [linha["nome"] for linha in resultado["departamentos"]] == ["Mercearia"]
    assert [linha["id"] for linha in resultado["produtos"]] == ["101"]
    assert resultado["produtos"][0]["variacao"] == resultado["total"]["variacao"]
    assert consultar_lista(db, ["101"], tipo="entradas")["total"]["variacao"] == Decimal("0.4")


def test_promocao_diferencia_produto_sem_movimento_de_periodo_sem_dados(db):
    apenas_banana = consultar_lista(db, ["202"])
    assert apenas_banana["total"]["base"] == {"valor": 0, "estado": "ok"}
    assert apenas_banana["total"]["comparado"]["valor"] == 35
    assert apenas_banana["total"]["variacao"] is None
    sem_registros_na_loja = consultar_lista(db, ["202"], loja_ids=[2])
    assert sem_registros_na_loja["total"]["base"]["estado"] == "sem_dados"
    sem_banana_na_loja = consultar_lista(db, ["202"], loja_ids=[1])
    assert sem_banana_na_loja["total"]["comparado"] == {"valor": 0, "estado": "ok"}
    assert sem_banana_na_loja["produtos"][0]["variacao"] == 0
    assert sem_banana_na_loja["produtos"][0]["nome"] == "Banana"
    with pytest.raises(ValidationError):
        consultar_lista(db, [])
