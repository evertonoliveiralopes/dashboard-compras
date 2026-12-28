import hashlib
import json
import re
from collections import Counter
from datetime import date

from sqlalchemy import select

from app.models.historico_importacao import HistoricoImportacao
from app.models.loja import Loja
from app.models.mapeamento_importacao import MapeamentoImportacao
from app.models.perfil_importacao import PerfilImportacao
from app.models.produto import Produto
from app.models.produto_loja import ProdutoLoja
from app.utils.codigo_produto import normalizar_codigo_produto
from app.utils.normalizar_codigo import normalizar_codigo

from .arquivo import (
    CAMPOS, CAMPOS_ALTERAVEIS, CAMPOS_ESTOQUE, CAMPOS_LOJA,
    data_saldo, decimal_campo, mapear, normalizar, texto,
)

TIPO_PERFIL = "produtos_estoque_inteligente"


def perfil_relatorio(db, relatorio):
    return db.scalar(select(PerfilImportacao).where(
        PerfilImportacao.tipo == TIPO_PERFIL, PerfilImportacao.nome == relatorio.assinatura,
        PerfilImportacao.ativo.is_(True),
    ).order_by(PerfilImportacao.id.desc()).limit(1))


def resolver_mapeamento(db, relatorio, manual):
    sugerido, ambiguas = mapear(relatorio.colunas)
    perfil = perfil_relatorio(db, relatorio) if manual is None else None
    if perfil:
        manual = {item.campo: int(item.coluna) for item in db.scalars(select(MapeamentoImportacao)
                  .where(MapeamentoImportacao.perfil_id == perfil.id))}
    mapa = sugerido.copy() if manual is None else dict(manual)
    for campo in ("loja", "referencia"):
        if campo in sugerido:
            mapa[campo] = sugerido[campo]
    if not set(mapa) <= set(CAMPOS) or len(set(mapa.values())) != len(mapa) or any(
        index < 0 or index >= len(relatorio.colunas) or not relatorio.colunas[index] for index in mapa.values()
    ):
        raise ValueError("Use uma coluna diferente para cada campo.")
    resolvidas = {CAMPOS[campo][0] for campo in mapa}
    return mapa, [campo for campo in ambiguas if campo not in resolvidas]


def salvar_perfil(db, relatorio, mapa):
    perfil = perfil_relatorio(db, relatorio)
    if perfil is None:
        perfil = PerfilImportacao(nome=relatorio.assinatura, tipo=TIPO_PERFIL, descricao="Produtos e Estoque")
        db.add(perfil)
        db.flush()
    db.query(MapeamentoImportacao).filter(MapeamentoImportacao.perfil_id == perfil.id).delete()
    db.add_all(MapeamentoImportacao(perfil_id=perfil.id, campo=campo, coluna=str(indice)) for campo, indice in mapa.items())


def alias_loja(loja):
    codigo = normalizar(loja.codigo)
    return {codigo, f"loja {codigo}", f"filial {codigo}", normalizar(loja.nome),
            normalizar(loja.unidade), normalizar(f"{loja.nome} {loja.unidade}")}


def normalizar_loja(valor):
    nome = normalizar(texto(valor))
    digitos = re.fullmatch(r"(?:(loja|filial|empresa) )?(\d+)(?: 0)?", nome)
    if digitos:
        return str(int(digitos[2]))
    return nome


def ler_itens(relatorio, mapa, referencia, hoje, loja, lojas):
    campos = CAMPOS_ALTERAVEIS & mapa.keys()
    virgulas = {campo for campo in campos & CAMPOS_LOJA if any(
        len(valores) == len(relatorio.colunas) and "," in texto(valores[mapa[campo]])
        for _, valores in relatorio.linhas
    )}
    aliases = {item.id: {normalizar_loja(nome) for nome in alias_loja(item) if nome} for item in lojas}
    itens, rejeitadas = [], []
    codigos = Counter()
    for linha, valores in relatorio.linhas:
        if len(valores) != len(relatorio.colunas):
            rejeitadas.append({"linha": linha, "motivo": "Colunas desalinhadas."})
            continue
        codigo = normalizar_codigo_produto(valores[mapa["codigo"]])
        if codigo:
            codigos[codigo] += 1
        if "loja" in mapa:
            identificador = normalizar_loja(valores[mapa["loja"]])
            candidatas = [id for id, nomes in aliases.items() if identificador and identificador in nomes]
            if candidatas != [loja.id]:
                raise ValueError(f"A loja da linha {linha} está vazia, é ambígua ou difere da loja de destino.")
        try:
            if not codigo or not re.fullmatch(r"[A-Za-z0-9]{1,30}", codigo):
                raise ValueError("Código de produto inválido.")
            dados = {}
            for campo in sorted(campos):
                original = valores[mapa[campo]]
                if not (valor := texto(original)):
                    continue
                try:
                    if campo in CAMPOS_LOJA:
                        valor = decimal_campo(original, 3 if campo in CAMPOS_ESTOQUE else 2, campo in virgulas)
                        if campo not in CAMPOS_ESTOQUE and valor < 0:
                            raise ValueError
                    elif campo == "status":
                        if not re.fullmatch(r"\d{1,8}(?:\s*-.*)?", valor):
                            raise ValueError
                        valor = int(valor.split("-")[0])
                    elif campo == "departamento":
                        valor = normalizar_codigo(valor)
                        if not valor or len(valor) > 20:
                            raise ValueError
                    elif len(valor) > 200:
                        raise ValueError
                except ValueError as erro:
                    raise ValueError(f"{CAMPOS[campo][0]} inválido.") from erro
                dados[campo] = valor
            if CAMPOS_ESTOQUE & dados.keys():
                data = data_saldo(valores[mapa["referencia"]]) if "referencia" in mapa else referencia
                if data is None or data > hoje:
                    raise ValueError("Data do saldo ausente ou futura.")
                for campo in CAMPOS_ESTOQUE & dados.keys():
                    dados[campo + "_em"] = data
            itens.append((linha, codigo, dados))
        except ValueError as erro:
            rejeitadas.append({"linha": linha, "codigo": codigo, "motivo": str(erro)})
    repetidos = {codigo for codigo, vezes in codigos.items() if vezes > 1}
    validos = []
    for linha, codigo, dados in itens:
        if codigo in repetidos:
            rejeitadas.append({"linha": linha, "codigo": codigo, "motivo": "Código repetido no arquivo."})
        else:
            validos.append((linha, codigo, dados))
    return validos, rejeitadas


def carregar_produtos(db, codigos, loja_id, bloquear):
    produtos, saldos = {}, {}
    for inicio in range(0, len(codigos), 1000):
        consulta = select(Produto).where(Produto.codigo.in_(codigos[inicio:inicio + 1000])).order_by(Produto.id)
        lote = {produto.codigo: produto for produto in db.scalars(consulta.with_for_update() if bloquear else consulta)}
        produtos.update(lote)
        c_saldos = select(ProdutoLoja).where(
            ProdutoLoja.loja_id == loja_id, ProdutoLoja.produto_id.in_([item.id for item in lote.values()])
        ).order_by(ProdutoLoja.produto_id)
        saldos.update({saldo.produto_id: saldo for saldo in db.scalars(c_saldos.with_for_update() if bloquear else c_saldos)})
    return produtos, saldos


def preparar(db, relatorio, mapa, loja, referencia, hoje, bloquear=False):
    _, ambiguas = mapear(relatorio.colunas)
    if CAMPOS["loja"][0] in ambiguas and "loja" not in mapa:
        raise ValueError("Há mais de uma coluna de loja. Identifique a coluna que informa a loja do arquivo.")
    for campo in CAMPOS_LOJA & mapa.keys():
        identificador = re.search(r"\b(?:loja|filial|empresa) (\d+)\b", normalizar(relatorio.colunas[mapa[campo]]))
        if identificador and normalizar_loja(identificador[1]) != normalizar_loja(loja.codigo):
            raise ValueError(f"A coluna de {CAMPOS[campo][0].lower()} pertence a outra loja.")
    lojas = db.scalars(select(Loja)).all() if "loja" in mapa else []
    itens, rejeitadas = ler_itens(relatorio, mapa, referencia, hoje, loja, lojas)
    produtos, saldos = carregar_produtos(db, sorted(codigo for _, codigo, _ in itens), loja.id, bloquear)
    plano, amostra = [], []
    campos = Counter()
    novos = atualizados = iguais = 0
    for linha, codigo, valores in itens:
        produto = produtos.get(codigo)
        saldo = saldos.get(produto.id) if produto else None
        if not valores:
            iguais += 1
            continue
        if not produto and not valores.get("descricao"):
            rejeitadas.append({"linha": linha, "codigo": codigo, "motivo": "Produto novo precisa de descrição."})
            continue
        if saldo is None and CAMPOS_LOJA & valores.keys() and "estoque_atual" not in valores:
            rejeitadas.append({"linha": linha, "codigo": codigo,
                               "motivo": "Informe o estoque atual para criar a primeira posição nesta loja."})
            continue
        if saldo and any(
            (nome := campo + "_em") in valores and getattr(saldo, nome) and getattr(saldo, nome) > valores[nome]
            for campo in CAMPOS_ESTOQUE
        ):
            rejeitadas.append({"linha": linha, "codigo": codigo, "motivo": "Saldo anterior à posição já registrada."})
            continue
        alteracoes = {}
        for campo, valor in valores.items():
            origem = saldo if campo in CAMPOS_LOJA or campo.endswith("_em") else produto
            antes = getattr(origem, campo) if origem else None
            if antes != valor:
                alteracoes[campo] = {"antes": antes, "depois": valor}
                if not campo.endswith("_em"):
                    campos[campo] += 1
        if not alteracoes:
            iguais += 1
            continue
        novo = not produto
        novos += int(novo)
        atualizados += int(not novo)
        plano.append((linha, codigo, novo, alteracoes))
        if len(amostra) < 8:
            amostra.append({
                "linha": linha, "codigo": codigo, "descricao": valores.get("descricao") or produto.descricao,
                "campos": {campo: valores for campo, valores in alteracoes.items() if not campo.endswith("_em")},
            })
    rejeitadas.sort(key=lambda item: item["linha"])
    digest = hashlib.sha256(json.dumps([plano, rejeitadas], sort_keys=True, default=str).encode()).hexdigest()
    resumo = {
        "registros": len(relatorio.linhas), "inseridos": novos, "atualizados": atualizados, "sem_alteracao": iguais,
        "erros": len(rejeitadas), "rejeitadas": rejeitadas[:100], "amostra": amostra, "campos": dict(campos),
    }
    return resumo, digest, plano, produtos, saldos


def aplicar(db, preparado, loja, arquivo, usuario_id, mapa, referencia):
    resumo, _, plano, produtos, saldos = preparado
    novos = {}
    for _, codigo, _, mudancas in plano:
        produto = produtos.get(codigo)
        if produto is None:
            produto = novos[codigo] = Produto(codigo=codigo)
        for campo, alteracao in mudancas.items():
            if campo not in CAMPOS_LOJA and not campo.endswith("_em"):
                setattr(produto, campo, alteracao["depois"])
    db.add_all(novos.values())
    db.flush()
    for _, codigo, _, mudancas in plano:
        alteracoes = {campo: valor["depois"] for campo, valor in mudancas.items() if campo in CAMPOS_LOJA or campo.endswith("_em")}
        if alteracoes:
            produto = produtos.get(codigo) or novos[codigo]
            saldo = saldos.get(produto.id)
            if saldo is None:
                saldo = ProdutoLoja(loja_id=loja.id, produto_id=produto.id)
                db.add(saldo)
            for campo, valor in alteracoes.items():
                setattr(saldo, campo, valor)
    tipo = "Produtos" if set(mapa) & (CAMPOS_ALTERAVEIS - CAMPOS_ESTOQUE) else "Estoque"
    historico = HistoricoImportacao(
        tipo=tipo, loja_id=loja.id, arquivo=arquivo, usuario_id=usuario_id,
        registros=resumo["registros"], inseridos=resumo["inseridos"], atualizados=resumo["atualizados"],
        erros=resumo["erros"], status="PARCIAL" if resumo["erros"] else "SUCESSO",
        detalhes={chave: resumo[chave] for chave in ("sem_alteracao", "campos", "rejeitadas")}
        | {"referencia": referencia.isoformat() if referencia else None},
    )
    db.add(historico)
    db.flush()
    return historico
