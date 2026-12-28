from app.modules.recebimento.router import router as recebimento_router
from fastapi import APIRouter, Depends, FastAPI
from app.modules.auth.security import exigir_acesso_geral
from fastapi.middleware.cors import CORSMiddleware
from app.modules.produtos.router import router as produtos_router
from app.modules.fornecedores.router import router as fornecedores_router
from app.modules.vendas.router import router as vendas_router
from app.modules.entradas.router import router as entradas_router
from app.modules.auth.router import router as auth_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.departamentos.router import router as departamentos_router
from app.modules.config_alertas.router import router as config_alertas_router
from app.modules.ia.router import router as ia_router
from app.modules.compras.router import router as compras_router
from app.modules.compra_venda.router import router as compra_venda_router
from app.modules.comparador.router import router as comparador_router
from app.modules.importacoes.router import router as importacoes_router
from app.modules.radar.router import router as radar_router
from app.modules.configuracoes.router import router as configuracoes_router



app = FastAPI(
    title="Dashboard de Compras",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "https://compra360-frontend-56786735553.southamerica-east1.run.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
geral = APIRouter(dependencies=[Depends(exigir_acesso_geral)])
for modulo in (
    produtos_router, fornecedores_router, vendas_router, entradas_router, dashboard_router,
    departamentos_router, config_alertas_router, ia_router, compras_router, compra_venda_router,
    comparador_router, radar_router, configuracoes_router, importacoes_router,
):
    geral.include_router(modulo)

app.include_router(geral)
app.include_router(auth_router)
app.include_router(recebimento_router)


@app.get("/")
def home():
    return {
        "status": "Banco conectado com sucesso!"
    }
