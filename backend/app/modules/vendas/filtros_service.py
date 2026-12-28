from app.models.loja import Loja


def listar_lojas(db, incluir_inativas=False):
    consulta = db.query(Loja)
    if not incluir_inativas:
        consulta = consulta.filter(Loja.ativo.is_(True))
    return consulta.order_by(Loja.id).all()
