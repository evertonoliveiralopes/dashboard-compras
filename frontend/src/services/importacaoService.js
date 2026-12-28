import api from "./api";

function formularioComArquivo(arquivo, campos) {
  const formulario = new FormData();
  formulario.append("arquivo", arquivo);
  for (const [chave, valor] of Object.entries(campos)) formulario.append(chave, valor);
  return formulario;
}

export async function analisarImportacao(arquivo, opcoes, signal) {
  const { data } = await api.post("/importacoes/previsualizar",
    formularioComArquivo(arquivo, { opcoes: JSON.stringify(opcoes) }), { signal, timeout: 600000 });
  return data;
}

export async function confirmarImportacao(arquivo, ticket, memorizar) {
  const { data } = await api.post("/importacoes/confirmar",
    formularioComArquivo(arquivo, { ticket, memorizar }), { timeout: 600000 });
  return data;
}

export async function consultarHistorico(params, signal) {
  const { data } = await api.get("/importacoes/historico", { params, signal });
  return data;
}

export async function consultarDetalhesImportacao(id, signal) {
  const { data } = await api.get(`/importacoes/historico/${id}/detalhes`, { signal });
  return data.detalhes;
}

export function mensagemImportacao(erro, alternativa) {
  const detalhe = erro.response?.data?.detail;
  return typeof detalhe === "string" ? detalhe : alternativa;
}

export async function importarProdutos(arquivo, lojaId) {
  const formData = new FormData();

  formData.append("arquivo", arquivo);

  const response = await api.post(
    "/produtos/importar",
    formData,
    {
      params: {
        loja_id: lojaId,
      },
    }
  );

  return response.data;
}

export async function importarDepartamentos(arquivo) {
  const formData = new FormData();

  formData.append("arquivo", arquivo);

  const response = await api.post(
    "/departamentos/importar",
    formData
  );

  return response.data;
}

export async function importarFornecedores(arquivo) {
  const formData = new FormData();

  formData.append("arquivo", arquivo);

  const response = await api.post(
    "/fornecedores/importar",
    formData
  );

  return response.data;
}

export async function importarEntradas(arquivo, lojaId) {
  const formData = new FormData();

  formData.append("arquivo", arquivo);

  const response = await api.post(
    "/entradas/importar",
    formData,
    {
      params: {
        loja_id: lojaId,
      },
    }
  );

  return response.data;
}

export async function importarVendas(arquivo, lojaId) {
  const formData = new FormData();

  formData.append("arquivo", arquivo);

  const response = await api.post(
    "/vendas/importar",
    formData,
    {
      params: {
        loja_id: lojaId,
      },
      timeout: 600000,
    }
  );

  return response.data;
}
