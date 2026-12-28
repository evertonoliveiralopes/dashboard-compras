from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, PositiveInt


class ConsultaVendas(BaseModel):
    visao: Literal["produtos", "lojas", "fornecedores", "departamentos", "periodo"] = "produtos"
    loja_ids: list[PositiveInt] = Field(default_factory=list)
    departamento_id: int | None = Field(default=None, ge=0)
    produto: str = Field(default="", max_length=120)
    fornecedor: str = Field(default="", max_length=120)
    data_inicio: date | None = None
    data_fim: date | None = None
    pagina: int = Field(default=1, ge=1)
    por_pagina: int = Field(default=25, ge=1, le=100)
