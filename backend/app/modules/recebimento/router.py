from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.database import get_db
from app.models.fornecedor import Fornecedor
from app.models.loja import Loja
from app.models.produto import Produto
from app.models.recebimento import NotaRecebimento as Nota
from app.models.usuario import Usuario
from app.modules.auth.security import get_current_user

router = APIRouter(prefix="/recebimento", tags=["Recebimento"])
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
DB = Annotated[Session, Depends(get_db)]
Pessoa = Annotated[Usuario, Depends(get_current_user)]


class Item(BaseModel):
    produto_id: int | None = None
    descricao: str = Field(default="", max_length=250)
    identificacao: str = Field(default="", max_length=200)
    comprador_id: int
    divergencia: Texto


class Cadastro(BaseModel):
    loja_id: int
    fornecedor_id: int
    numero: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    serie: str = Field(default="", max_length=10)
    pedido: str = Field(default="", max_length=80)
    itens: list[Item] = Field(min_length=1, max_length=300)


class Acao(BaseModel):
    versao: int
    tipo: Literal["liberar", "aguardar", "recusar", "executar", "reabrir", "entrada", "recusa", "vincular", "reatribuir"]
    item: int | None = Field(default=None, ge=0)
    texto: str = Field(default="", max_length=2000)
    produto_id: int | None = None
    comprador_id: int | None = None


def exigir(pessoa, *funcoes):
    if pessoa.funcao not in funcoes:
        raise HTTPException(403, "Função sem permissão para esta ação.")


def evento(pessoa, acao, texto="", item=None):
    return dict(pessoa=pessoa.nome, usuario_id=pessoa.id, acao=acao, texto=texto, item=item,
                data=datetime.now(timezone.utc).isoformat())


def situacao(nota):
    if nota.encerramento:
        return nota.encerramento
    decisoes = [item["decisao"] for item in nota.itens]
    if "recusar" in decisoes:
        return "Recusa total autorizada"
    if any(d in (None, "aguardar") for d in decisoes):
        return "Recebimento bloqueado"
    if all(item["resultado"] for item in nota.itens):
        return "Aguardando entrada"
    return "Liberada para coletagem"


def comprador_ativo(db, codigo):
    pessoa = db.get(Usuario, codigo) if codigo else None
    if not pessoa or not pessoa.ativo or pessoa.funcao != "comprador":
        raise HTTPException(422, "Selecione um comprador ativo.")
    return pessoa


@router.get("/opcoes")
def opcoes(db: DB, pessoa: Pessoa):
    exigir(pessoa, "fiscal", "comprador", "notas")
    lojas = select(Loja).where(Loja.ativo)
    if pessoa.funcao == "notas":
        lojas = lojas.where(Loja.id == pessoa.loja_notas_id)
    compradores = db.scalars(select(Usuario).where(Usuario.ativo, Usuario.funcao == "comprador").order_by(Usuario.nome))
    return dict(funcao=pessoa.funcao, usuario_id=pessoa.id,
                lojas=[dict(id=l.id, nome=l.unidade or l.nome) for l in db.scalars(lojas.order_by(Loja.id))],
                compradores=[dict(id=c.id, nome=c.nome) for c in compradores])


@router.get("/buscar/{tipo}")
def buscar(tipo: Literal["produtos", "fornecedores"], q: str, db: DB, pessoa: Pessoa):
    exigir(pessoa, "fiscal")
    if not q.strip():
        return []
    termo = "%" + q.strip() + "%"
    if tipo == "produtos":
        dados = db.scalars(select(Produto).where(or_(Produto.codigo.ilike(termo), Produto.descricao.ilike(termo)))
                           .order_by(Produto.descricao, Produto.id).limit(40))
        return [dict(id=p.id, nome=f"{p.codigo} · {p.descricao}") for p in dados]
    dados = db.scalars(select(Fornecedor).where(or_(*[c.ilike(termo) for c in
        (Fornecedor.codigo, Fornecedor.cnpj, Fornecedor.razao_social, Fornecedor.nome_fantasia)]))
        .order_by(Fornecedor.razao_social, Fornecedor.id).limit(40))
    return [dict(id=f.id, nome=f"{f.codigo} · {f.razao_social}") for f in dados]


@router.post("", status_code=201)
def cadastrar(dados: Cadastro, db: DB, pessoa: Pessoa):
    exigir(pessoa, "fiscal")
    loja = db.get(Loja, dados.loja_id)
    if not loja or not loja.ativo or not db.get(Fornecedor, dados.fornecedor_id):
        raise HTTPException(422, "Confira a loja e o fornecedor.")
    itens = []
    for linha in dados.itens:
        comprador = comprador_ativo(db, linha.comprador_id)
        descricao = linha.descricao.strip()
        if linha.produto_id is not None:
            produto = db.get(Produto, linha.produto_id)
            if not produto:
                raise HTTPException(422, "Produto não encontrado.")
            descricao = f"{produto.codigo} · {produto.descricao}"
        if not descricao:
            raise HTTPException(422, "Informe a descrição do produto na NF.")
        itens.append(dict(**linha.model_dump(exclude={"descricao"}), descricao=descricao, comprador=comprador.nome,
                          novo=linha.produto_id is None, decisao=None, orientacao="", resultado=""))
    nota = Nota(**dados.model_dump(exclude={"itens", "serie"}), serie=dados.serie.strip(),
                itens=itens, historico=[evento(pessoa, "Registro da NF")])
    db.add(nota)
    try:
        db.commit()
    except IntegrityError as erro:
        db.rollback()
        raise HTTPException(409, "Confira os cadastros. Esta NF pode já estar registrada.") from erro
    return {"id": nota.id}


@router.get("")
def listar(db: DB, pessoa: Pessoa, historico: bool = False):
    exigir(pessoa, "fiscal", "comprador", "notas")
    consulta = select(Nota, Loja.unidade, Fornecedor.razao_social).join(Loja, Loja.id == Nota.loja_id).join(
        Fornecedor, Fornecedor.id == Nota.fornecedor_id)
    consulta = consulta.where(Nota.encerramento.is_not(None) if historico else Nota.encerramento.is_(None))
    if pessoa.funcao == "notas":
        consulta = consulta.where(Nota.loja_id == pessoa.loja_notas_id)
    retorno = []
    for nota, loja, fornecedor in db.execute(consulta.order_by(Nota.id.desc())):
        itens = [dict(i, indice=n) for n, i in enumerate(nota.itens)
                 if pessoa.funcao != "comprador" or i["comprador_id"] == pessoa.id]
        if itens:
            retorno.append(dict(id=nota.id, numero=nota.numero, serie=nota.serie, pedido=nota.pedido,
                                loja=loja, fornecedor=fornecedor, versao=nota.versao, situacao=situacao(nota),
                                itens=itens, historico=[h for h in nota.historico if pessoa.funcao != "comprador"
                                    or h["item"] is None or h["item"] in {i["indice"] for i in itens}]))
    return retorno


@router.post("/{codigo}/acoes")
def agir(codigo: int, dados: Acao, db: DB, pessoa: Pessoa):
    nota = db.scalar(select(Nota).where(Nota.id == codigo).with_for_update())
    if not nota:
        raise HTTPException(404, "NF não encontrada.")
    exigir(pessoa, "fiscal", "comprador", "notas")
    if pessoa.funcao == "notas" and pessoa.loja_notas_id != nota.loja_id:
        raise HTTPException(403, "Esta NF pertence a outra loja.")
    if nota.versao != dados.versao:
        raise HTTPException(409, "A NF mudou. Confira os dados atualizados antes de continuar.")
    tipo = dados.tipo
    if nota.encerramento and tipo != "vincular":
        raise HTTPException(409, "NF encerrada.")
    estado = situacao(nota)
    texto = dados.texto.strip()
    if tipo in ("entrada", "recusa"):
        exigir(pessoa, "notas")
        esperado = "Aguardando entrada" if tipo == "entrada" else "Recusa total autorizada"
        if estado != esperado:
            raise HTTPException(409, "A NF ainda não permite esta confirmação.")
        nota.encerramento = "Entrada confirmada" if tipo == "entrada" else "Recusa confirmada"
    else:
        if dados.item is None or dados.item >= len(nota.itens):
            raise HTTPException(422, "Selecione um item válido.")
        linhas = [dict(i) for i in nota.itens]
        item = linhas[dados.item]
        if tipo in ("vincular", "reatribuir"):
            exigir(pessoa, "fiscal")
            if tipo == "vincular":
                produto = db.get(Produto, dados.produto_id) if dados.produto_id else None
                if not produto or item["produto_id"] is not None:
                    raise HTTPException(422, "Confira o cadastro a vincular.")
                item["produto_id"] = produto.id
                texto = f"{produto.codigo} · {produto.descricao}"
            else:
                if item["resultado"] or item["decisao"] not in (None, "aguardar"):
                    raise HTTPException(409, "Somente pendências podem mudar de comprador.")
                comprador = comprador_ativo(db, dados.comprador_id)
                item.update(comprador_id=comprador.id, comprador=comprador.nome, decisao=None, orientacao="")
                texto = comprador.nome
        else:
            if not texto:
                raise HTTPException(422, "Registre a orientação ou o resultado.")
            if tipo in ("liberar", "aguardar", "recusar"):
                exigir(pessoa, "comprador")
                if item["comprador_id"] != pessoa.id:
                    raise HTTPException(403, "Item atribuído a outro comprador.")
                if item["resultado"] or (item["decisao"] == "liberar" and any(i["resultado"] for i in linhas)):
                    raise HTTPException(409, "A portaria já iniciou a execução. Solicite revisão pela portaria.")
                item.update(decisao=tipo, orientacao=texto)
            else:
                exigir(pessoa, "notas")
                if tipo == "executar":
                    if estado != "Liberada para coletagem" or item["resultado"]:
                        raise HTTPException(409, "Execução indisponível.")
                    item["resultado"] = texto
                else:
                    item.update(decisao=None, orientacao="", resultado="")
        nota.itens = linhas
    nota.historico = [*nota.historico, evento(pessoa, tipo, texto, dados.item)]
    try:
        db.commit()
    except StaleDataError as erro:
        db.rollback()
        raise HTTPException(409, "Atualize a NF antes de continuar.") from erro
    return {"situacao": situacao(nota)}
