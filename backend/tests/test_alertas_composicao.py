from datetime import date, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import ConfigAlerta, ConfigTipoAlerta, Departamento, Entrada, ItemEntrada, Loja, Produto, ProdutoLoja, Usuario, Venda
from app.modules.dashboard.router import alertas, alertas_com_exclusoes


def test_composicoes_sao_excluidas_de_cada_categoria_antes_do_limite():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        usuario = Usuario(id=1, nome="Comprador", email="teste@exemplo.com", senha_hash="teste")
        db.add_all([
            usuario,
            Departamento(id=1, codigo="A", descricao="Açougue"),
            Loja(id=1, codigo="1", nome="Loja 1", unidade="Matriz"),
            Loja(id=2, codigo="2", nome="Loja 2", unidade="Filial"),
            ConfigAlerta(usuario_id=1, departamento_id=1, ativo=True),
            ConfigTipoAlerta(usuario_id=1, estoque_minimo=True, sem_movimentacao=True, dias_sem_venda=7),
        ])
        for id in range(1, 27):
            db.add(Produto(id=id, codigo=str(id), descricao=f"Produto {id}", departamento="B" if id == 26 else "A"))
            db.add(ProdutoLoja(produto_id=id, loja_id=2 if id == 25 else 1, estoque_atual=0, custo=0))

        ultimo_dia = date(2026, 11, 18)
        db.add(Entrada(id=1, loja_id=1, data_entrada=ultimo_dia))
        db.add_all(ItemEntrada(entrada_id=1, produto_id=id, quantidade=1) for id in range(1, 13))
        db.add_all([
            Venda(empresa="1", loja_id=1, codigo_produto="99", quantidade=1, data=ultimo_dia - timedelta(days=7)),
            Venda(empresa="1", loja_id=1, codigo_produto="99", quantidade=1, data=ultimo_dia),
        ])
        db.commit()

        originais = alertas(loja_id=1, usuario=usuario, db=db)
        categorias = {"SEM_ESTOQUE", "SEM_CUSTO", "SEM_COMPRA", "SEM_VENDA"}
        assert {item["tipo"] for item in originais} == categorias
        marcados = set()
        for categoria in ("SEM_CUSTO", "SEM_COMPRA"):
            codigos = [item["codigo_produto"] for item in originais if item["tipo"] == categoria]
            assert len(codigos) == 10
            marcados.update(codigos[:2])
        assert len(marcados) == 4

        filtrados = alertas_com_exclusoes(list(marcados), loja_id=1, usuario=usuario, db=db)
        com_compra = {str(id) for id in range(1, 13)}
        sem_compra = {str(id) for id in range(13, 25)}
        elegiveis = {"SEM_CUSTO": com_compra, "SEM_COMPRA": sem_compra}
        for categoria in categorias:
            codigos = {item["codigo_produto"] for item in filtrados if item["tipo"] == categoria}
            assert len(codigos) == 10
            assert codigos <= elegiveis.get(categoria, com_compra | sem_compra) - marcados

        restaurados = alertas_com_exclusoes([], loja_id=1, usuario=usuario, db=db)
        assert restaurados == originais
    engine.dispose()


def test_sem_custo_exige_entrada_da_mesma_loja():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        usuario = Usuario(id=1, nome="Comprador", email="teste@exemplo.com", senha_hash="teste")
        db.add_all([
            usuario,
            Loja(id=1, codigo="1", nome="Loja 1", unidade="Matriz"),
            Loja(id=3, codigo="4", nome="Loja 3", unidade="Filial"),
            Produto(id=1, codigo="825771", descricao="Entrada só na Loja 3"),
            Produto(id=2, codigo="100", descricao="Entrada na Loja 1 sem custo"),
            Produto(id=3, codigo="200", descricao="Entrada na Loja 1 com custo"),
            Produto(id=4, codigo="300", descricao="Nenhuma entrada"),
            ProdutoLoja(produto_id=1, loja_id=1, custo=0),
            ProdutoLoja(produto_id=1, loja_id=3, custo=0),
            ProdutoLoja(produto_id=2, loja_id=1, custo=0),
            ProdutoLoja(produto_id=3, loja_id=1, custo=4),
            ProdutoLoja(produto_id=4, loja_id=1, custo=0),
            Entrada(id=1, loja_id=1, data_entrada=date(2026, 11, 15)),
            Entrada(id=2, loja_id=3, data_entrada=date(2026, 11, 15)),
            ItemEntrada(entrada_id=2, produto_id=1, quantidade=1),
            ItemEntrada(entrada_id=1, produto_id=2, quantidade=1),
            ItemEntrada(entrada_id=1, produto_id=3, quantidade=1),
        ])
        db.commit()

        loja_1 = alertas(loja_id=1, usuario=usuario, db=db)
        assert {item["codigo_produto"] for item in loja_1 if item["tipo"] == "SEM_CUSTO"} == {"100"}
        assert {item["codigo_produto"] for item in loja_1 if item["tipo"] == "SEM_COMPRA"} == {"825771", "300"}
        loja_3 = alertas(loja_id=3, usuario=usuario, db=db)
        assert {item["codigo_produto"] for item in loja_3 if item["tipo"] == "SEM_CUSTO"} == {"825771"}
    engine.dispose()
