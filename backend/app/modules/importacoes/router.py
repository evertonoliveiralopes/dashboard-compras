import csv
import hashlib
from datetime import date, datetime, time, timedelta, timezone
from pathlib import PureWindowsPath
from typing import Annotated
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from jose import JWTError, jwt
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, Field, PositiveInt, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.models.historico_importacao import HistoricoImportacao
from app.models.loja import Loja
from app.models.usuario import Usuario
from app.modules.auth.security import exigir_acesso_geral

from .arquivo import CAMPOS, CAMPOS_ALTERAVEIS, CAMPOS_ESTOQUE, MAX_ARQUIVO, ler_relatorio, mapear
from .service import aplicar, preparar, resolver_mapeamento, salvar_perfil

router = APIRouter(prefix="/importacoes", tags=["Importações"])
FUSO = ZoneInfo("America/Sao_Paulo")
TIPO_TICKET = "compra360_importacao"


class Opcoes(BaseModel):
    loja_id: PositiveInt | None = None
    referencia: date | None = None
    mapa: dict[str, int] | None = None


class FiltrosHistorico(BaseModel):
    loja_id: PositiveInt | None = None
    tipo: str = Field("", max_length=50)
    status: str = Field("", max_length=30)
    busca: str = Field("", max_length=200)
    inicio: date | None = None
    fim: date | None = None
    pagina: int = Field(1, ge=1)
    por_pagina: int = Field(25, ge=1, le=100)


def ler_upload(arquivo):
    caminho = PureWindowsPath(arquivo.filename or "")
    nome = caminho.stem[:200 - len(caminho.suffix)] + caminho.suffix if len(caminho.name) > 200 else caminho.name
    dados = arquivo.file.read(MAX_ARQUIVO + 1)
    try:
        return nome, ler_relatorio(nome, dados), hashlib.sha256(dados).hexdigest()
    except (ValueError, csv.Error, UnicodeError, BadZipFile, InvalidFileException, ParseError, KeyError, OSError) as erro:
        detalhe = str(erro) if type(erro) is ValueError else "Arquivo corrompido ou com estrutura inválida."
        raise HTTPException(422, detalhe) from erro


def obter_loja(db, loja_id):
    loja = db.get(Loja, loja_id) if loja_id else None
    if loja is None or not loja.ativo:
        raise ValueError("Selecione uma loja ativa para esta importação.")
    return loja


@router.post("/previsualizar")
def previsualizar(
    arquivo: UploadFile = File(...),
    opcoes: str = Form("{}"),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(exigir_acesso_geral),
):
    try:
        dados = Opcoes.model_validate_json(opcoes)
    except ValidationError as erro:
        raise HTTPException(422, "Revise a loja, a data e o mapeamento.") from erro
    nome, relatorio, hash_arquivo = ler_upload(arquivo)
    campos = {id: label for id, (label, _) in CAMPOS.items()}
    sugerido, _ = mapear(relatorio.colunas)
    resposta = {"arquivo": nome, "colunas": relatorio.colunas, "campos_disponiveis": campos,
               "loja_automatica": "loja" in sugerido, "referencia_automatica": "referencia" in sugerido}
    try:
        mapa, ambiguas = resolver_mapeamento(db, relatorio, dados.mapa)
        resposta.update(mapa=mapa, ambiguas=ambiguas)
        if "codigo" not in mapa or not set(mapa) & CAMPOS_ALTERAVEIS:
            raise ValueError("Associe o código do produto e pelo menos um campo para atualizar.")
        loja = obter_loja(db, dados.loja_id)
        hoje = datetime.now(FUSO).date()
        if set(mapa) & CAMPOS_ESTOQUE and "referencia" not in mapa and not dados.referencia:
            raise ValueError("Informe a data da posição de estoque para gerar a prévia.")
        if dados.referencia and dados.referencia > hoje:
            raise ValueError("A data da posição de estoque deve ser igual ou anterior a hoje.")
        preparado = preparar(db, relatorio, mapa, loja, dados.referencia, hoje)
    except ValueError as erro:
        return resposta | {"pendencia": str(erro)}

    resumo, digest = preparado[:2]
    resposta["resumo"] = resumo
    if resumo["inseridos"] or resumo["atualizados"]:
        resposta["ticket"] = jwt.encode(
            {
                "tipo": TIPO_TICKET, "usuario": usuario.id, "loja": loja.id, "mapa": mapa,
                "nome": nome, "hash": hash_arquivo, "previsao": digest,
                "referencia": dados.referencia.isoformat() if dados.referencia else None,
                "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
            },
            settings.SECRET_KEY, algorithm=settings.ALGORITHM,
        )
    return resposta


@router.post("/confirmar")
def confirmar(
    arquivo: UploadFile = File(...),
    ticket: str = Form(...),
    memorizar: bool = Form(False),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(exigir_acesso_geral),
):
    try:
        dados = jwt.decode(ticket, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if dados.get("tipo") != TIPO_TICKET or dados.get("usuario") != usuario.id:
            raise JWTError
    except JWTError as erro:
        raise HTTPException(409, "Prévia expirada ou inválida. Gere uma nova prévia antes de confirmar.") from erro

    nome, relatorio, hash_arquivo = ler_upload(arquivo)
    if dados["hash"] != hash_arquivo or dados["nome"] != nome:
        raise HTTPException(409, "O arquivo mudou depois da prévia. Analise-o novamente.")
    mapa = dados["mapa"]
    referencia = date.fromisoformat(dados["referencia"]) if dados["referencia"] else None
    try:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(select(func.pg_advisory_xact_lock(360251201)))
        loja = obter_loja(db, dados["loja"])
        preparado = preparar(db, relatorio, mapa, loja, referencia, datetime.now(FUSO).date(), bloquear=True)
        if preparado[1] != dados["previsao"]:
            raise HTTPException(409, "Os dados mudaram depois da prévia. Revise o arquivo novamente.")
        historico = aplicar(db, preparado, loja, nome, usuario.id, mapa, referencia)
        if memorizar:
            salvar_perfil(db, relatorio, mapa)
        resultado = {"id": historico.id, "status": historico.status} | preparado[0]
        db.commit()
        return resultado
    except ValueError as erro:
        db.rollback()
        raise HTTPException(422, str(erro)) from erro
    except Exception:
        db.rollback()
        raise


@router.get("/historico")
def historico(filtros: Annotated[FiltrosHistorico, Query()], db: Session = Depends(get_db)):
    if filtros.inicio and filtros.fim and filtros.inicio > filtros.fim:
        raise HTTPException(422, "A data inicial deve ser anterior ou igual à final.")
    campos = HistoricoImportacao
    condicoes = []
    if filtros.loja_id:
        condicoes.append(campos.loja_id == filtros.loja_id)
    if filtros.tipo:
        condicoes.append(campos.tipo == filtros.tipo)
    if filtros.status:
        condicoes.append(campos.status == filtros.status)
    if filtros.busca.strip():
        condicoes.append(campos.arquivo.icontains(filtros.busca.strip(), autoescape=True))
    if filtros.inicio:
        condicoes.append(campos.criado_em >= datetime.combine(filtros.inicio, time.min, FUSO))
    if filtros.fim:
        condicoes.append(campos.criado_em <= datetime.combine(filtros.fim, time.max, FUSO))
    total = db.scalar(select(func.count()).select_from(campos).where(*condicoes))
    itens = db.execute(select(
        campos.id, campos.tipo, campos.arquivo, campos.criado_em, campos.status, campos.registros,
        campos.inseridos, campos.atualizados, campos.erros,
        Loja.nome.label("loja"), Loja.unidade, Usuario.nome.label("usuario"),
    ).select_from(campos).outerjoin(Loja, Loja.id == campos.loja_id)
      .outerjoin(Usuario, Usuario.id == campos.usuario_id).where(*condicoes)
      .order_by(campos.criado_em.desc().nulls_last(), campos.id.desc())
      .offset((filtros.pagina - 1) * filtros.por_pagina).limit(filtros.por_pagina)).mappings().all()
    return {"total": total, "itens": [dict(item) for item in itens]}


@router.get("/historico/{id}/detalhes")
def detalhes_historico(id: PositiveInt, db: Session = Depends(get_db)):
    registro = db.get(HistoricoImportacao, id)
    if registro is None:
        raise HTTPException(404, "Importação não encontrada.")
    return {"detalhes": registro.detalhes}
