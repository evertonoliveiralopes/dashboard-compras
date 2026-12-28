from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, PositiveInt, StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entrada import Entrada
from app.models.item_entrada import ItemEntrada
from app.models.produto import Produto
from app.models.venda import Venda
from app.modules.compra_venda.router import compras_do_recorte
from app.modules.vendas.repository import filtrar_lojas, vendas_do_recorte
from app.modules.vendas.schemas import ConsultaVendas

router = APIRouter(prefix="/comparador", tags=["Comparador"])


class ConsultaComparador(BaseModel):
    tipo: Literal["entradas", "vendas"] = "vendas"
    base_inicio: date
    base_fim: date
    comparado_inicio: date
    comparado_fim: date
    loja_ids: list[PositiveInt] = Field(default_factory=list)


CodigoProduto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class ConsultaPromocao(ConsultaComparador):
    produto_codigos: list[CodigoProduto] = Field(min_length=1, max_length=500)


def valor_periodo(total, registros, incompletos, periodo_tem_dados):
    if not periodo_tem_dados:
        return {"valor": None, "estado": "sem_dados"}
    if incompletos:
        return {"valor": None, "estado": "incompleto"}
    return {"valor": total if registros else Decimal(0), "estado": "ok"}


def comparar(base, comparado):
    anterior, atual = base["valor"], comparado["valor"]
    diferenca = atual - anterior if anterior is not None and atual is not None else None
    variacao = None
    if diferenca is not None:
        if anterior != 0:
            variacao = diferenca / abs(anterior)
        elif diferenca == 0:
            variacao = Decimal(0)
    return {"base": base, "comparado": comparado, "diferenca": diferenca, "variacao": variacao}


def disponibilidade(filtros, db):
    # Uma loja com registros no período pode ter vendido zero dos produtos selecionados.
    if filtros.tipo == "entradas":
        data = Entrada.data_entrada
        movimentos = select(1).select_from(ItemEntrada).join(Entrada, Entrada.id == ItemEntrada.entrada_id)
        if filtros.loja_ids:
            movimentos = movimentos.where(Entrada.loja_id.in_(filtros.loja_ids))
    else:
        data = Venda.data
        movimentos = filtrar_lojas(select(1).select_from(Venda), filtros.loja_ids)
    return db.execute(select(
        movimentos.where(data.between(filtros.base_inicio, filtros.base_fim)).exists(),
        movimentos.where(data.between(filtros.comparado_inicio, filtros.comparado_fim)).exists(),
    )).one()


def consolidar(linhas, tem_base, tem_comparado):
    return comparar(
        valor_periodo(sum(linha.valor_base or 0 for linha in linhas), sum(linha.registros_base for linha in linhas),
                      sum(linha.incompletos_base for linha in linhas), tem_base),
        valor_periodo(sum(linha.valor_comparado or 0 for linha in linhas), sum(linha.registros_comparado for linha in linhas),
                      sum(linha.incompletos_comparado for linha in linhas), tem_comparado),
    )


def comparar_recorte(filtros, db, codigos=()):
    if filtros.base_inicio > filtros.base_fim or filtros.comparado_inicio > filtros.comparado_fim:
        raise HTTPException(status_code=422, detail="A data inicial deve ser anterior ou igual à final em cada período.")

    inicio = min(filtros.base_inicio, filtros.comparado_inicio)
    fim = max(filtros.base_fim, filtros.comparado_fim)
    escopo = ConsultaVendas(loja_ids=filtros.loja_ids)
    if filtros.tipo == "entradas":
        movimentos = compras_do_recorte(escopo, inicio, fim).subquery()
    else:
        movimentos = vendas_do_recorte(escopo, inicio, fim)

    c = movimentos.c
    base = c.data.between(filtros.base_inicio, filtros.base_fim)
    comparado = c.data.between(filtros.comparado_inicio, filtros.comparado_fim)
    colunas = [c.departamento_id, c.departamento]
    if codigos:
        colunas.append(c.codigo)
    consulta = select(
        *colunas,
        func.sum(c.valor).filter(base).label("valor_base"),
        func.count().filter(base).label("registros_base"),
        func.count().filter(base & c.valor.is_(None)).label("incompletos_base"),
        func.sum(c.valor).filter(comparado).label("valor_comparado"),
        func.count().filter(comparado).label("registros_comparado"),
        func.count().filter(comparado & c.valor.is_(None)).label("incompletos_comparado"),
    ).where(or_(base, comparado)).group_by(*colunas)
    if codigos:
        consulta = consulta.where(c.codigo.in_(codigos))
    grupos = db.execute(consulta).all()

    tem_base = any(linha.registros_base for linha in grupos)
    tem_comparado = any(linha.registros_comparado for linha in grupos)
    if codigos and not (tem_base and tem_comparado):
        tem_base, tem_comparado = disponibilidade(filtros, db)

    por_departamento = defaultdict(list)
    for linha in grupos:
        por_departamento[(linha.departamento_id, linha.departamento)].append(linha)
    departamentos = [
        {
            "id": departamento_id,
            "nome": nome or "Sem departamento",
            **consolidar(linhas, tem_base, tem_comparado),
        }
        for (departamento_id, nome), linhas in por_departamento.items()
    ]
    departamentos.sort(key=lambda linha: linha["nome"].casefold())
    resultado = {"total": consolidar(grupos, tem_base, tem_comparado), "departamentos": departamentos}
    if codigos:
        por_produto = defaultdict(list)
        for linha in grupos:
            por_produto[linha.codigo].append(linha)
        nomes = dict(db.execute(select(Produto.codigo, Produto.descricao).where(Produto.codigo.in_(codigos))).tuples().all())
        resultado["produtos"] = [
            {
                "id": codigo,
                "nome": nomes.get(codigo) or "Produto sem descrição",
                **consolidar(por_produto[codigo], tem_base, tem_comparado),
            }
            for codigo in codigos
        ]
    return resultado


@router.get("")
def consultar_comparador(filtros: Annotated[ConsultaComparador, Query()], db: Session = Depends(get_db)):
    return comparar_recorte(filtros, db)


@router.post("/promocao")
def consultar_promocao(filtros: ConsultaPromocao, db: Session = Depends(get_db)):
    return comparar_recorte(filtros, db, tuple(dict.fromkeys(filtros.produto_codigos)))
