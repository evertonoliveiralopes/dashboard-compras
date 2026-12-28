import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Fornecedor, Loja, Produto, Usuario
from app.models.recebimento import NotaRecebimento
from app.modules.recebimento.router import Cadastro, Acao, agir, cadastrar, listar
from app.modules.configuracoes.router import definir_funcao
from app.modules.configuracoes.schemas import UsuarioEdicao


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for i, role in enumerate(["fiscal", "comprador", "comprador", "notas", "notas"], 1):
            db.add(Usuario(id=i, nome=str(i), email=f"u{i}@example.net", senha_hash="x",
                           funcao=role, loja_notas_id={4: 1, 5: 2}.get(i)))
        db.add_all([Loja(id=i, nome=str(i), codigo=str(i), unidade=str(i)) for i in [1, 2]])
        db.add_all([Fornecedor(id=1, codigo="20", razao_social="Fornecedor"),
                    Produto(id=1, codigo="23", descricao="Café")])
        db.commit()
        yield db


def registrar(db):
    dados = Cadastro(loja_id=1, fornecedor_id=1, numero="321", itens=[
        dict(produto_id=1, comprador_id=2, divergencia="Preço"),
        dict(descricao="Produto novo", comprador_id=3, divergencia="Cadastro"),
    ])
    return cadastrar(dados, db, db.get(Usuario, 1))["id"]


def acao(db, usuario, tipo, item=None, **campos):
    versao = campos.pop("versao", db.get(NotaRecebimento, 1).versao)
    return agir(1, Acao(versao=versao, tipo=tipo, item=item, texto="Orientação registrada", **campos),
                db, db.get(Usuario, usuario))["situacao"]


def test_fluxo_com_dois_compradores(db):
    registrar(db)
    assert len(listar(db, db.get(Usuario, 2))[0]["itens"]) == 1
    assert listar(db, db.get(Usuario, 5)) == []
    with pytest.raises(HTTPException):
        acao(db, 2, "liberar", 1)
    assert acao(db, 2, "liberar", 0) == "Recebimento bloqueado"
    with pytest.raises(HTTPException):
        acao(db, 4, "executar", 0)
    assert acao(db, 3, "aguardar", 1) == "Recebimento bloqueado"
    acao(db, 1, "vincular", 1, produto_id=1)
    assert acao(db, 3, "liberar", 1) == "Liberada para coletagem"
    with pytest.raises(HTTPException):
        acao(db, 4, "entrada")
    with pytest.raises(HTTPException):
        acao(db, 5, "executar", 0)
    acao(db, 4, "executar", 0)
    acao(db, 4, "reabrir", 1)
    acao(db, 3, "liberar", 1)
    assert acao(db, 4, "executar", 1) == "Aguardando entrada"
    assert acao(db, 4, "entrada") == "Entrada confirmada"
    assert listar(db, db.get(Usuario, 4)) == []
    hist = listar(db, db.get(Usuario, 4), True)[0]
    assert hist["itens"][1]["descricao"] == "Produto novo"
    assert hist["historico"][-1]["usuario_id"] == 4


def test_recusa_duplicidade_e_concorrencia(db):
    registrar(db)
    with pytest.raises(HTTPException) as erro:
        registrar(db)
    assert erro.value.status_code == 409
    acao(db, 2, "recusar", 0)
    with pytest.raises(HTTPException) as erro:
        acao(db, 3, "liberar", 1, versao=1)
    assert erro.value.status_code == 409
    assert acao(db, 4, "recusa") == "Recusa confirmada"


def test_funcao_notas_exige_loja(db):
    usuario = db.get(Usuario, 2)
    dados = UsuarioEdicao(nome="Comprador", email="user@example.net", funcao="notas")
    with pytest.raises(HTTPException):
        definir_funcao(db, usuario, dados)
    dados.loja_notas_id = 2
    definir_funcao(db, usuario, dados)
    assert usuario.funcao == "notas" and usuario.loja_notas_id == 2


@pytest.mark.parametrize("funcao", ["notas", "fiscal"])
def test_perfil_exclusivo_bloqueia_modulos_gerais(funcao):
    from app.modules.auth.security import exigir_acesso_geral
    pessoa = Usuario(id=9, nome="Teste", funcao=funcao, administrador=True)
    with pytest.raises(HTTPException) as erro:
        exigir_acesso_geral(pessoa)
    assert erro.value.status_code == 403


def test_modulos_gerais_exigem_autenticacao():
    from app.main import app
    from app.modules.auth.security import exigir_acesso_geral
    for caminho, operacoes in app.openapi()["paths"].items():
        if caminho == "/" or caminho.startswith(("/auth/", "/recebimento")):
            continue
        for operacao in operacoes.values():
            assert operacao["security"], caminho
    comprador = Usuario(funcao="comprador")
    assert exigir_acesso_geral(comprador) is comprador
