from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Integer, Numeric, String, and_, case, cast, false, func, literal, or_, select, true
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.departamento import Departamento
from app.models.entrada import Entrada
from app.models.fornecedor import Fornecedor
from app.models.item_entrada import ItemEntrada
from app.models.loja import Loja
from app.models.produto import Produto
from app.models.venda import Venda
from app.modules.vendas.repository import (
    filtrar_lojas, filtro_fornecedor, linhas_vendas, paginar_grupos, referencia_entrada,
)
from app.modules.vendas.schemas import ConsultaVendas

router = APIRouter(prefix="/compra-venda", tags=["Compra e Venda"])


def periodo_consulta(db, filtros):
    inicio, fim = filtros.data_inicio, filtros.data_fim
    if inicio and fim and inicio > fim:
        raise HTTPException(status_code=422, detail="A data inicial deve ser anterior ou igual à final.")
    if inicio is None and fim is None:
        ultimas_compras = select(func.max(Entrada.data_entrada).label("data")).where(
            select(ItemEntrada.id).where(ItemEntrada.entrada_id == Entrada.id).exists()
        )
        if filtros.loja_ids:
            ultimas_compras = ultimas_compras.where(Entrada.loja_id.in_(filtros.loja_ids))
        ultimas_vendas = filtrar_lojas(select(func.max(Venda.data).label("data")), filtros.loja_ids)
        ultimas_datas = ultimas_compras.union_all(ultimas_vendas).subquery()
        fim = db.scalar(select(func.max(ultimas_datas.c.data)))
        if fim:
            inicio = fim - timedelta(days=29)
    return inicio, fim


def compras_do_recorte(filtros, inicio, fim):
    produto = func.coalesce(func.nullif(Produto.descricao, ""), func.nullif(ItemEntrada.descricao_produto, ""))
    fornecedor = func.coalesce(func.nullif(Fornecedor.nome_fantasia, ""), Fornecedor.razao_social)
    loja_origem = case((Loja.id.is_(None) & Entrada.empresa.is_not(None), literal("LOJA ") + cast(Entrada.empresa, String)))
    quantidade = cast(ItemEntrada.quantidade, Numeric)
    custo_total = quantidade * cast(ItemEntrada.custo, Numeric)
    consulta = select(
        Produto.codigo.label("codigo"), produto.label("produto"), Entrada.data_entrada.label("data"),
        Entrada.loja_id, Loja.nome.label("loja"), Loja.unidade, loja_origem.label("loja_origem"),
        Departamento.id.label("departamento_id"), Departamento.descricao.label("departamento"),
        Entrada.fornecedor_id, fornecedor.label("fornecedor"),
        quantidade, custo_total.label("valor"), true().label("compra"),
        cast(literal(None), Numeric).label("custo_vendido"),
        false().label("venda_sem_base"), false().label("custo_estimado"),
    ).select_from(ItemEntrada).join(
        Entrada, Entrada.id == ItemEntrada.entrada_id
    ).outerjoin(
        Loja, Loja.id == Entrada.loja_id
    ).outerjoin(
        Produto, Produto.id == ItemEntrada.produto_id
    ).outerjoin(
        Departamento, Departamento.codigo == Produto.departamento
    ).outerjoin(
        Fornecedor, Fornecedor.id == Entrada.fornecedor_id
    )
    if filtros.loja_ids:
        consulta = consulta.where(Entrada.loja_id.in_(filtros.loja_ids))
    if inicio is not None:
        consulta = consulta.where(Entrada.data_entrada >= inicio)
    if fim is not None:
        consulta = consulta.where(Entrada.data_entrada <= fim)
    if filtros.departamento_id == 0:
        consulta = consulta.where(Departamento.id.is_(None))
    elif filtros.departamento_id is not None:
        consulta = consulta.where(Departamento.id == filtros.departamento_id)
    if busca := filtros.produto.strip():
        consulta = consulta.where(or_(
            Produto.codigo.icontains(busca, autoescape=True),
            produto.icontains(busca, autoescape=True),
            ItemEntrada.descricao_produto.icontains(busca, autoescape=True),
        ))
    if busca := filtros.fornecedor.strip():
        consulta = consulta.where(filtro_fornecedor(busca))
    return consulta


def vendas_com_custo(filtros, inicio, fim):
    vendas = linhas_vendas(filtros, inicio, fim, com_custo=True)
    custos = referencia_entrada(vendas, por_custo=True)
    v, c = vendas.c, custos.c
    custo_estimado = cast(c.custo, Numeric) * v.quantidade
    custo = func.coalesce(v.custo_registrado, custo_estimado)
    venda_zerada = and_(func.coalesce(v.quantidade == 0, false()), func.coalesce(v.valor == 0, false()))
    possui_fornecedor = "fornecedor_id" in v
    return select(
        v.codigo, v.produto, v.data, v.loja_id, v.loja, v.unidade, v.loja_origem,
        v.departamento_id, v.departamento,
        v.fornecedor_id if possui_fornecedor else cast(literal(None), Integer),
        v.fornecedor if possui_fornecedor else cast(literal(None), String),
        v.quantidade, v.valor, false(), custo,
        and_(~venda_zerada, or_(v.valor.is_(None), custo.is_(None))),
        and_(v.custo_registrado.is_(None), custo_estimado.is_not(None)),
    ).select_from(vendas).outerjoin(
        custos, and_(c.loja_id == v.loja_id, c.produto_id == v.produto_id, c.data == v.data)
    )


def metricas(c):
    return {
        "quantidade_comprada": func.sum(c.quantidade).filter(c.compra),
        "custo_comprado": func.sum(c.valor).filter(c.compra),
        "compras_sem_custo": func.count().filter(c.compra & c.valor.is_(None)),
        "quantidade_vendida": func.sum(c.quantidade).filter(~c.compra),
        "valor_vendido": func.sum(c.valor).filter(~c.compra),
        "custo_vendido": func.sum(c.custo_vendido),
        "vendas_sem_base": func.count().filter(c.venda_sem_base),
        "vendas_estimadas": func.count().filter(c.custo_estimado),
    }


def agrupar(movimentos, visao, calculos):
    c = movimentos.c
    colunas = {
        "produtos": (c.codigo, case((c.codigo.is_(None), c.produto))),
        "lojas": (c.loja_id, c.loja, c.unidade, c.loja_origem),
        "fornecedores": (c.fornecedor_id, c.fornecedor),
        "departamentos": (c.departamento_id, c.departamento),
        "periodo": (c.data,),
    }[visao]
    ordem = (c.data.desc().nulls_last(),) if visao == "periodo" else (
        calculos["valor_vendido"].desc().nulls_last(), calculos["custo_comprado"].desc().nulls_last(), *colunas
    )
    posicao = func.row_number().over(order_by=ordem).label("posicao")
    selecionadas = (c.codigo, func.max(c.produto).label("produto")) if visao == "produtos" else colunas
    return select(
        *selecionadas, *(expressao.label(campo) for campo, expressao in calculos.items()), posicao
    ).group_by(*colunas).cte("compra_venda_agrupada")


def apresentar(valores):
    receita = valores["valor_vendido"]
    custo_vendas = valores["custo_vendido"]
    margem = None
    if receita is not None and receita > 0 and custo_vendas is not None and not valores["vendas_sem_base"]:
        margem = (receita - custo_vendas) / receita
    return {
        "quantidade_comprada": valores["quantidade_comprada"],
        "custo_comprado": valores["custo_comprado"] if not valores["compras_sem_custo"] else None,
        "quantidade_vendida": valores["quantidade_vendida"],
        "valor_vendido": receita,
        "margem": margem,
        "margem_estimada": margem is not None and bool(valores["vendas_estimadas"]),
        "margem_sem_base": bool(valores["vendas_sem_base"]),
    }


@router.get("")
def consultar_compra_venda(filtros: Annotated[ConsultaVendas, Query()], db: Session = Depends(get_db)):
    inicio, fim = periodo_consulta(db, filtros)
    movimentos = compras_do_recorte(filtros, inicio, fim).union_all(
        vendas_com_custo(filtros, inicio, fim)
    ).cte("movimentos_compra_venda")
    calculos = metricas(movimentos.c)
    grupos = agrupar(movimentos, filtros.visao, calculos)
    resumo = select(*(expressao.label(f"resumo_{campo}") for campo, expressao in calculos.items()))
    totais, registros = paginar_grupos(db, grupos, resumo, filtros)
    return {
        "periodo": {"inicio": inicio, "fim": fim},
        "resumo": apresentar({campo: totais[f"resumo_{campo}"] for campo in calculos}),
        "total": totais["total_grupos"],
        "registros": [
            {**{campo: valor for campo, valor in linha.items() if campo not in calculos}, **apresentar(linha)}
            for linha in registros
        ],
    }
