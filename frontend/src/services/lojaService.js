import api from "./api";

export async function buscarLojas({ incluirInativas = false } = {}) {
  const { data } = await api.get("/vendas/lojas", {
    params: incluirInativas ? { incluir_inativas: true } : undefined,
  });
  return data;
}
