from sqlalchemy import Date, String, and_, case, cast, func, literal, or_, select, true

from app.models.departamento import Departamento
from app.models.entrada import Entrada
from app.models.fornecedor import Fornecedor
from app.models.item_entrada import ItemEntrada
from app.models.loja import Loja
from app.models.produto import Produto
from app.models.venda import Venda


def filtrar_lojas(consulta, loja_ids):
    if loja_ids:
        return consulta.where(Venda.loja_id.in_(loja_ids))
    return consulta


def vendas_do_recorte(filtros, inicio, fim, *, com_custo=False):
    produto = func.coalesce(func.nullif(Produto.descricao, ""), func.nullif(Venda.descricao, ""))
    loja_origem = case((Loja.id.is_(None), Venda.empresa))
    loja_chave = func.coalesce(cast(Loja.id, String), literal("origem:") + Venda.empresa)
    consulta = select(
        Venda.codigo_produto.label("codigo"),
        Venda.data.label("data"),
        Venda.loja_id,
        Loja.nome.label("loja"),
        Loja.unidade,
        loja_origem.label("loja_origem"),
        loja_chave.label("loja_chave"),
        Produto.id.label("produto_id"),
        produto.label("produto"),
        Departamento.id.label("departamento_id"),
        Departamento.descricao.label("departamento"),
        Venda.quantidade,
        func.coalesce(Venda.valor_liquido, Venda.valor_total).label("valor"),
    ).select_from(Venda).outerjoin(
        Loja, Loja.id == Venda.loja_id
    ).outerjoin(
        Produto, Produto.codigo == Venda.codigo_produto
    ).outerjoin(
        Departamento, Departamento.codigo == Produto.departamento
    )
    if com_custo:
        consulta = consulta.add_columns(
            func.coalesce(Venda.custo_total, Venda.custo_unitario * Venda.quantidade).label("custo_registrado")
        )
    consulta = filtrar_lojas(consulta, filtros.loja_ids)
    if inicio is not None:
        consulta = consulta.where(Venda.data >= inicio)
    if fim is not None:
        consulta = consulta.where(Venda.data <= fim)
    if filtros.departamento_id == 0:
        consulta = consulta.where(Departamento.id.is_(None))
    elif filtros.departamento_id is not None:
        consulta = consulta.where(Departamento.id == filtros.departamento_id)
    if busca := filtros.produto.strip():
        consulta = consulta.where(or_(
            Venda.codigo_produto.icontains(busca, autoescape=True),
            produto.icontains(busca, autoescape=True),
            Venda.descricao.icontains(busca, autoescape=True),
        ))
    return consulta.cte("vendas_recorte")


def referencia_entrada(vendas, *, por_custo=False):
    # Para cada loja/produto/dia, associa a última entrada conhecida até o dia da venda.
    # Os pares e dias são únicos para que a junção não multiplique as vendas originais.
    v = vendas.c
    dias_venda = select(v.loja_id, v.produto_id, v.data).where(
        v.loja_id.is_not(None), v.produto_id.is_not(None)
    )
    if por_custo:
        dias_venda = dias_venda.where(v.custo_registrado.is_(None), v.quantidade != 0)
    sufixo = "custo" if por_custo else "fornecedor"
    dias_venda = dias_venda.distinct().cte(f"dias_venda_{sufixo}")
    d = dias_venda.c
    pares = select(d.loja_id, d.produto_id, func.max(d.data).label("ultima_venda")).group_by(
        d.loja_id, d.produto_id
    ).subquery()
    p = pares.c
    modelo = ItemEntrada if por_custo else Entrada
    valor = ItemEntrada.custo if por_custo else Entrada.fornecedor_id
    possui_referencia = ItemEntrada.custo > 0 if por_custo else Entrada.fornecedor_id.is_not(None)
    entradas = select(
        p.loja_id, p.produto_id, Entrada.data_entrada.label("data"),
        func.max(modelo.id).label("referencia_id"),
    ).select_from(pares).join(
        ItemEntrada, ItemEntrada.produto_id == p.produto_id
    ).join(
        Entrada, and_(Entrada.id == ItemEntrada.entrada_id, Entrada.loja_id == p.loja_id)
    ).where(
        possui_referencia, Entrada.data_entrada <= p.ultima_venda
    ).group_by(p.loja_id, p.produto_id, Entrada.data_entrada).cte(f"entradas_por_dia_{sufixo}")
    e = entradas.c
    movimentos = select(
        d.loja_id, d.produto_id, d.data, cast(literal(None), Date).label("data_entrada"),
    ).union_all(
        select(e.loja_id, e.produto_id, e.data, e.data)
    ).subquery()
    m = movimentos.c
    historico = select(
        m.loja_id, m.produto_id, m.data, m.data_entrada,
        func.max(m.data_entrada).over(partition_by=(m.loja_id, m.produto_id), order_by=m.data)
        .label("ultima_entrada"),
    ).subquery()
    h = historico.c
    return select(
        h.loja_id, h.produto_id, h.data, valor,
    ).select_from(historico).join(
        entradas, and_(e.loja_id == h.loja_id, e.produto_id == h.produto_id, e.data == h.ultima_entrada)
    ).join(
        modelo, modelo.id == e.referencia_id
    ).where(h.data_entrada.is_(None)).subquery()


def linhas_vendas(filtros, inicio, fim, *, com_custo=False):
    vendas = vendas_do_recorte(filtros, inicio, fim, com_custo=com_custo)
    busca = filtros.fornecedor.strip()
    if filtros.visao != "fornecedores" and not busca:
        return vendas

    atribuicao = referencia_entrada(vendas)
    a, v = atribuicao.c, vendas.c
    fornecedor = func.coalesce(func.nullif(Fornecedor.nome_fantasia, ""), Fornecedor.razao_social)
    consulta = select(
        *v, a.fornecedor_id, fornecedor.label("fornecedor")
    ).select_from(vendas).outerjoin(
        atribuicao, and_(a.loja_id == v.loja_id, a.produto_id == v.produto_id, a.data == v.data)
    ).outerjoin(
        Fornecedor, Fornecedor.id == a.fornecedor_id
    )
    if busca:
        consulta = consulta.where(filtro_fornecedor(busca))
    return consulta.cte("vendas_com_fornecedor")


def filtro_fornecedor(busca):
    return or_(
        Fornecedor.nome_fantasia.icontains(busca, autoescape=True),
        Fornecedor.razao_social.icontains(busca, autoescape=True),
        Fornecedor.codigo.icontains(busca, autoescape=True),
    )


def agrupar_vendas(linhas, visao):
    c = linhas.c
    quantidade = func.sum(c.quantidade).label("quantidade")
    valor = func.sum(c.valor).label("valor")
    produtos = func.count(func.distinct(c.codigo)).label("produtos")
    metricas = (produtos, quantidade, valor)
    if visao == "produtos":
        grupo = (c.codigo,)
        metricas = (func.max(c.produto).label("produto"), quantidade, valor)
    elif visao == "periodo":
        grupo = (c.data,)
    elif visao == "lojas":
        grupo = (c.loja_chave, c.loja_id, c.loja, c.unidade, c.loja_origem)
    elif visao == "departamentos":
        grupo = (c.departamento_id, c.departamento)
    else:
        grupo = (c.fornecedor_id, c.fornecedor)
    ordem = (c.data.desc(),) if visao == "periodo" else (valor.desc().nulls_last(), *grupo)
    posicao = func.row_number().over(order_by=ordem).label("posicao")
    return select(*grupo, *metricas, posicao).group_by(*grupo).cte("vendas_agrupadas")


def paginar_grupos(db, grupos, resumo, filtros):
    total = select(func.count()).select_from(grupos).scalar_subquery().label("total_grupos")
    totais = resumo.add_columns(total).subquery()
    inicio = (filtros.pagina - 1) * filtros.por_pagina
    pagina = select(grupos).where(
        grupos.c.posicao > inicio, grupos.c.posicao <= inicio + filtros.por_pagina
    ).subquery()
    resultado = db.execute(
        select(*totais.c, *pagina.c).select_from(totais).outerjoin(pagina, true()).order_by(pagina.c.posicao)
    ).mappings().all()
    campos = [campo.key for campo in pagina.c if campo.key != "posicao"]
    registros = [{campo: linha[campo] for campo in campos} for linha in resultado if linha["posicao"] is not None]
    return resultado[0], registros
