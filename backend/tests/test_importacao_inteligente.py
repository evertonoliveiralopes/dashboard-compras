from datetime import date
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from openpyxl import Workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import HistoricoImportacao, Loja, Produto, ProdutoLoja, Usuario
from app.modules.importacoes.router import FiltrosHistorico, Opcoes, confirmar, historico, previsualizar
from app.modules.importacoes.arquivo import ler_relatorio, mapear


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            Loja(id=1, codigo="001", nome="Loja 1", unidade="Matriz"),
            Loja(id=2, codigo="004", nome="Loja 3", unidade="Filial"),
            Usuario(id=1, nome="Comprador", email="comprador@example.test", senha_hash="x"),
            Produto(id=1, codigo="45", descricao="Feijão", departamento="7", status=2),
            Produto(id=2, codigo="99", descricao="Arroz"),
            ProdutoLoja(produto_id=1, loja_id=1, custo=8, preco_venda=12, estoque_atual=13, estoque_trocas=3),
            ProdutoLoja(produto_id=1, loja_id=2, custo=15, estoque_atual=25),
            ProdutoLoja(produto_id=2, loja_id=1, custo=10, estoque_atual=30),
        ])
        db.commit()
        yield db
    engine.dispose()


def csv_upload(linhas, nome="exportacao.csv"):
    return UploadFile(BytesIO(linhas.encode("utf-8-sig")), filename=nome)


def previa(db, dados, **opcoes):
    return previsualizar(csv_upload(dados), Opcoes(**opcoes).model_dump_json(), db, db.get(Usuario, 1))


def fase_final(db, dados, ticket, memorizar=False):
    return confirmar(csv_upload(dados), ticket, memorizar, db, db.get(Usuario, 1))


def saldo(db, produto=1, loja=1):
    return db.scalar(select(ProdutoLoja).where(ProdutoLoja.produto_id == produto, ProdutoLoja.loja_id == loja))


def test_relatorio_parcial_atualiza_zero_sem_afetar_outras_lojas_ou_campos(db):
    dados = "Posição do estoque\nPLU;Saldo em estoque;Custo;Filial\n00045;0;;001"
    resultado = previa(db, dados, loja_id=1, referencia="2025-11-27")
    assert saldo(db).estoque_atual == 13
    assert resultado["resumo"]["atualizados"] == 1
    fase_final(db, dados, resultado["ticket"])
    assert saldo(db).estoque_atual == 0
    assert saldo(db).estoque_atual_em == date(2025, 11, 27)
    assert (saldo(db).custo, saldo(db).preco_venda, saldo(db).estoque_trocas) == (8, 12, 3)
    assert saldo(db, loja=2).estoque_atual == 25
    assert saldo(db, produto=2).estoque_atual == 30
    assert db.get(Produto, 1).departamento == "7"
    antigos = previa(db, dados, loja_id=1, referencia="2025-11-26")
    assert "ticket" not in antigos
    assert antigos["resumo"]["erros"] == 1
    assert "anterior" in antigos["resumo"]["rejeitadas"][0]["motivo"]


def test_mapeamento_ambiguo_aprendido_e_loja_validada(db):
    dados = "Código;Saldo;Loja\n45;3,500;001"
    pendente = previa(db, dados, loja_id=1, referencia="2025-12-01")
    assert "ticket" not in pendente and "Estoque atual" in pendente["ambiguas"]
    mapa = {"codigo": 0, "estoque_atual": 1}
    outra_loja = previa(db, dados, loja_id=2, referencia="2025-12-01", mapa=mapa)
    assert "difere" in outra_loja["pendencia"] and "ticket" not in outra_loja
    resolvida = previa(db, dados, loja_id=1, referencia="2025-12-01", mapa=mapa)
    fase_final(db, dados, resolvida["ticket"], memorizar=True)
    assert saldo(db).estoque_atual == 3.5
    assert previa(db, dados, loja_id=1, referencia="2025-12-01")["mapa"]["estoque_atual"] == 1
    assert historico(FiltrosHistorico(busca="export", tipo="Estoque", loja_id=1), db)["itens"][0]["usuario"] == "Comprador"


def test_duplicatas_sao_rejeitadas_e_ticket_exige_arquivo_e_estado_da_previa(db):
    dados = "PLU;Estoque Atual\n45;2\n45;3\n99;8"
    resultado = previa(db, dados, loja_id=1, referencia="2025-12-01")
    assert resultado["resumo"]["erros"] == 2
    with pytest.raises(HTTPException) as alterado:
        fase_final(db, dados.replace("99;8", "99;9"), resultado["ticket"])
    assert alterado.value.status_code == 409
    saldo(db, produto=2).estoque_atual = 123
    db.commit()
    with pytest.raises(HTTPException) as desatualizado:
        fase_final(db, dados, resultado["ticket"])
    assert desatualizado.value.status_code == 409
    assert db.query(HistoricoImportacao).count() == 0
    nova = previa(db, dados, loja_id=1, referencia="2025-12-01")
    assert fase_final(db, dados, nova["ticket"])["status"] == "PARCIAL"
    assert saldo(db).estoque_atual == 13
    assert saldo(db, produto=2).estoque_atual == 8
    assert len(db.query(HistoricoImportacao).one().detalhes["rejeitadas"]) == 2


def test_planilha_e_historico_paginado_com_registros_antigos(db):
    planilha = Workbook()
    planilha.active.append(["Código do produto", "Descrição", "Data da posição", "Estoque atual"])
    planilha.active.append([80, "Trigo", date(2025, 11, 2), 13.5])
    bytes_planilha = BytesIO()
    planilha.save(bytes_planilha)
    arquivo = UploadFile(bytes_planilha, filename="saldo.xlsx")
    arquivo.file.seek(0)
    usuario = db.get(Usuario, 1)
    resultado = previsualizar(arquivo, Opcoes(loja_id=1).model_dump_json(), db, usuario)
    arquivo.file.seek(0)
    assert confirmar(arquivo, resultado["ticket"], False, db, usuario)["inseridos"] == 1
    db.add_all(HistoricoImportacao(tipo="Vendas", arquivo=f"antigo-{i}.csv", loja_id=1) for i in range(6))
    db.commit()
    segunda = historico(FiltrosHistorico(tipo="Vendas", pagina=2, por_pagina=5), db)
    assert segunda["total"] == 6
    assert len(segunda["itens"]) == 1 and segunda["itens"][0]["usuario"] is None


def test_custo_sem_posicao_de_estoque_na_loja_nao_cria_saldo_zero(db):
    dados = "PLU;Custo\n99;4,50"
    resultado = previa(db, dados, loja_id=2)
    assert "ticket" not in resultado
    assert resultado["resumo"]["erros"] == 1
    assert saldo(db, produto=2, loja=2) is None


def test_mapeamento_manual_em_layout_sem_aliases(db):
    dados = "Posição por mercadoria\nIdentificador;Posição disponível\n45;6"
    analise = previa(db, dados, loja_id=1)
    assert analise["colunas"] == ["Identificador", "Posição disponível"]
    assert "ticket" not in analise
    revisao = previa(db, dados, loja_id=1, referencia="2025-11-27", mapa={"codigo": 0, "estoque_atual": 1})
    fase_final(db, dados, revisao["ticket"])
    assert saldo(db).estoque_atual == 6


def test_posicao_arius_usa_data_dos_filtros_e_ignora_cabecalhos_repetidos(db):
    pagina = (
        "LJ 1 - SUPERMERCADO,,,,,,,,\n"
        ",,,,,DATA / HORA:,01/12/2025 11:27:37,,\n"
        ",,,,,EMPRESA:,0001,,\n"
        "FILTROS,,,,,,,,\n"
        ",Empresa: [1] Estoque: [1] Data: [27/11/2025] ,,,,,,,\n"
        "POSIÇÃO DE ESTOQUE NO PERÍODO,,,,,,,,\n"
        "7,,MERCEARIA,,,,,,\n"
        "Produto,,,Descritivo,Estoque Calculado,,,,\n"
    )
    dados = pagina + '45,,,Feijão,"0,00",,,,\n,,,,,,,Página:,1\n' + pagina + '99,,,Arroz,"12,50",,,,\n'
    resultado = previa(db, dados, loja_id=1)
    assert resultado["referencia_automatica"]
    assert resultado["resumo"]["registros"] == 2
    assert resultado["resumo"]["erros"] == 0
    fase_final(db, dados, resultado["ticket"])
    assert saldo(db).estoque_atual == 0
    assert saldo(db, produto=2).estoque_atual == 12.5
    assert saldo(db).estoque_atual_em == date(2025, 11, 27)
    assert (saldo(db).custo, saldo(db).preco_venda) == (8, 12)
    assert db.get(Produto, 1).departamento == "7"


def test_posicao_mod2_prioriza_o_saldo_corrente_e_le_cada_layout_de_pagina(db):
    pagina = (
        "LJ 1 - SUPERMERCADO,,,,,,,,\n"
        ",,,,,DATA / HORA:,01/12/2025 15:31:16,,\n"
        ",,,,,EMPRESA:,0001,,\n"
        ",POSIÇÃO DO ESTOQUE (MOD2) - ANALÍTICO,,,,,,,\n"
        "FILTROS,,,,,,,,\n"
        "Empresa: [1] | Estoque: [1] | Data: [27/11/2025] |,,,,,,,,\n"
    )
    dados = (
        pagina
        + "Produto,,Descritivo,,Ean,Est Atual,Preço,Custo,Venda Total,,Custo Total,,Est Calc.,,Custo,Preço\n"
          '45,,Feijão,,7891234567890,"3,50","14,99","6,00","52,46",,"21,00",,"90,00",,"7,00","17,00"\n'
          'Totalização Depto.:,,,007,,,,,"52,46"\n'
        + pagina
        + "Produto,,Descritivo,Ean,Est Atual,Preço,Custo,Venda Total,Custo Total,,Est Calc.,,Custo,Preço\n"
          '99,,Arroz,7891234567891,"11,25","11,99","8,00","120,00","90,00",,"0,00",,"5,00","10,00"\n'
    )
    resultado = previa(db, dados, loja_id=1)
    assert resultado["resumo"]["registros"] == 2
    assert resultado["resumo"]["erros"] == 0
    assert "custo" not in resultado["mapa"] and "preco_venda" not in resultado["mapa"]
    fase_final(db, dados, resultado["ticket"])
    assert saldo(db).estoque_atual == 3.5
    assert saldo(db, produto=2).estoque_atual == 11.25
    assert saldo(db).estoque_atual_em == date(2025, 12, 1)
    assert saldo(db, loja=2).estoque_atual == 25
    assert saldo(db).custo == 8


def test_posicao_arius_rejeita_filtros_incompativeis_com_a_empresa_do_cabecalho():
    dados = (
        "POSIÇÃO DE ESTOQUE NO PERÍODO,,,,\n"
        ",EMPRESA:,4,,\n"
        'Empresa: [1] Data: [27/11/2025],,,,\n'
        "Produto,,,Descritivo,Estoque Calculado\n"
        '45,,,Feijão,"0,00"\n'
    )
    with pytest.raises(ValueError, match="uma única empresa"):
        ler_relatorio("exportacao.csv", dados.encode("utf-8"))


def test_mapeamento_generico_reconhece_coluna_de_saldo_sem_inferir_data():
    mapa, _ = mapear(["Código", "Descrição", "Estoque Atual"])
    assert mapa == {"codigo": 0, "descricao": 1, "estoque_atual": 2}
