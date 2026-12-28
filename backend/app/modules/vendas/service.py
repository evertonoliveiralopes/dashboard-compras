from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from app.models.venda import Venda
from .repository import agrupar_vendas, filtrar_lojas, linhas_vendas, paginar_grupos


def consultar_vendas(db, filtros):
    inicio, fim = filtros.data_inicio, filtros.data_fim
    if inicio and fim and inicio > fim:
        raise HTTPException(status_code=422, detail="A data inicial deve ser anterior ou igual à final.")
    if inicio is None and fim is None:
        fim = db.scalar(filtrar_lojas(select(func.max(Venda.data)), filtros.loja_ids))
        if fim:
            inicio = fim - timedelta(days=29)

    linhas = linhas_vendas(filtros, inicio, fim)
    grupos = agrupar_vendas(linhas, filtros.visao)
    c = linhas.c
    resumo = select(
        func.sum(c.valor).label("valor_total"),
        func.sum(c.quantidade).label("quantidade_total"),
        func.count(func.distinct(c.codigo)).label("produtos_total"),
        func.count(func.distinct(c.loja_chave)).label("lojas_total"),
        func.count().label("movimentos_total"),
    )
    totais, registros = paginar_grupos(db, grupos, resumo, filtros)
    return {
        "periodo": {"inicio": inicio, "fim": fim},
        "resumo": {
            "valor": totais["valor_total"],
            "quantidade": totais["quantidade_total"],
            "produtos": totais["produtos_total"],
            "lojas": totais["lojas_total"],
            "movimentos": totais["movimentos_total"],
        },
        "total": totais["total_grupos"],
        "registros": registros,
    }


def faturamento_produtos(
    db,
    loja_id=None,
    data_inicio=None,
    data_fim=None,
    limit=50,
):

    query = db.query(
        Venda.codigo_produto,
        Venda.descricao,
        func.sum(Venda.valor_total).label("faturamento"),
        func.sum(Venda.quantidade).label("quantidade"),
    )

    if loja_id:
        query = query.filter(
            Venda.loja_id == loja_id
        )

    if data_inicio:
        query = query.filter(Venda.data >= data_inicio)

    if data_fim:
        query = query.filter(Venda.data <= data_fim)

    return (
        query.group_by(
            Venda.codigo_produto,
            Venda.descricao,
        )
        .order_by(
            func.sum(Venda.valor_total).desc()
        )
        .limit(limit)
        .all()
    )
