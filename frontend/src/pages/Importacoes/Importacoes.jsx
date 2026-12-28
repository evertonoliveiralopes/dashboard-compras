import { useEffect, useState } from "react";

import {
  Alert,
  Box,
  Button,
  Checkbox,
  CircularProgress,
  Divider,
  FormControl,
  FormControlLabel,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Stack,
  Tab,
  Tabs,
  Typography,
} from "@mui/material";

import UploadFileIcon from "@mui/icons-material/UploadFile";
import CloseIcon from "@mui/icons-material/Close";

import { buscarLojas } from "../../services/lojaService";
import ImportacaoInteligente from "./ImportacaoInteligente";
import HistoricoImportacoes from "./HistoricoImportacoes";

import {
  importarDepartamentos,
  importarFornecedores,
  importarEntradas,
  importarVendas,
} from "../../services/importacaoService";


const TIPOS_IMPORTACAO = {
  departamentos: {
    titulo: "Departamentos",
    descricao:
      "Importe os departamentos exportados pelo sistema Arius.",
    requerLoja: false,
  },
  fornecedores: {
    titulo: "Fornecedores",
    descricao:
      "Importe os fornecedores exportados pelo sistema Arius.",
    requerLoja: false,
  },
  entradas: {
    titulo: "Entradas",
    descricao:
      "Importe as entradas de mercadorias exportadas pelo sistema Arius.",
    requerLoja: true,
  },
  vendas: {
    titulo: "Vendas",
    descricao:
      "Importe o relatório de vendas exportado pelo sistema Arius.",
    requerLoja: true,
  },
};


function ImportacaoManual({ lojaSelecionada, onImportado }) {
  const [tipoImportacao, setTipoImportacao] = useState("departamentos");

  const [arquivo, setArquivo] = useState(null);
  const [carregando, setCarregando] = useState(false);
  const [resultado, setResultado] = useState(null);
  const [erro, setErro] = useState("");
  const [vendasCompletas, setVendasCompletas] = useState(false);


  const configuracao =
    TIPOS_IMPORTACAO[tipoImportacao];


  function alterarTipo(evento) {
    setTipoImportacao(evento.target.value);
    setArquivo(null);
    setResultado(null);
    setErro("");
    setVendasCompletas(false);
  }


  function selecionarArquivo(evento) {
    const arquivoSelecionado =
      evento.target.files?.[0];

    if (!arquivoSelecionado) {
      return;
    }

    setArquivo(arquivoSelecionado);
    setVendasCompletas(false);
    setResultado(null);
    setErro("");
  }


  function removerArquivo() {
    setArquivo(null);
    setResultado(null);
    setErro("");
  }


  async function executarImportacao() {
    switch (tipoImportacao) {
      case "departamentos":
        return importarDepartamentos(
          arquivo
        );

      case "fornecedores":
        return importarFornecedores(
          arquivo
        );

      case "entradas":
        return importarEntradas(
          arquivo,
          lojaSelecionada.id
        );

      case "vendas":
        return importarVendas(
          arquivo,
          lojaSelecionada.id
        );

      default:
        throw new Error(
          "Tipo de importação inválido."
        );
    }
  }


  async function handleImportar() {
    if (tipoImportacao === "vendas" && !vendasCompletas) return;
    if (
      configuracao.requerLoja &&
      !lojaSelecionada
    ) {
      setErro(
        `Selecione uma loja antes de importar ${configuracao.titulo.toLowerCase()}.`
      );
      return;
    }

    if (!arquivo) {
      setErro(
        "Selecione um arquivo para importar."
      );
      return;
    }

    try {
      setCarregando(true);
      setErro("");
      setResultado(null);

      const dados = await executarImportacao();

      setResultado(dados);
      setArquivo(null);
      onImportado();
    } catch (error) {
      console.error(
        `Erro ao importar ${tipoImportacao}:`,
        error
      );

      setErro(
        error.response?.data?.detail ||
          error.message ||
          "Não foi possível realizar a importação."
      );
    } finally {
      setCarregando(false);
    }
  }


  function renderizarResultado() {
    if (!resultado) {
      return null;
    }

    if (
      tipoImportacao === "departamentos" ||
      tipoImportacao === "fornecedores"
    ) {
      return (
        <>
          <Typography variant="body2">
            Inseridos: {resultado.inseridos ?? 0}
          </Typography>

          <Typography variant="body2">
            Atualizados: {resultado.atualizados ?? 0}
          </Typography>
        </>
      );
    }

    if (tipoImportacao === "entradas") {
      return (
        <>
          <Typography variant="body2">
            Entradas criadas:{" "}
            {resultado.entradas_criadas ?? 0}
          </Typography>

          <Typography variant="body2">
            Itens criados:{" "}
            {resultado.itens_criados ?? 0}
          </Typography>

          <Typography variant="body2">
            Fornecedores encontrados:{" "}
            {resultado.fornecedores_encontrados ?? 0}
          </Typography>

          <Typography variant="body2">
            Fornecedores não encontrados:{" "}
            {resultado.fornecedores_nao_encontrados ?? 0}
          </Typography>

          <Typography variant="body2">
            Produtos encontrados:{" "}
            {resultado.produtos_encontrados ?? 0}
          </Typography>

          <Typography variant="body2">
            Produtos não encontrados:{" "}
            {resultado.produtos_nao_encontrados ?? 0}
          </Typography>
        </>
      );
    }

    if (tipoImportacao === "vendas") {
      return (
        <>
          <Typography variant="body2">
            Registros importados:{" "}
            {resultado.registros_importados ?? 0}
          </Typography>

          {resultado.partes_processadas != null && (
            <Typography variant="body2">
              Partes processadas:{" "}
              {resultado.partes_processadas}
            </Typography>
          )}

          {resultado.erros != null &&
            resultado.erros > 0 && (
              <Typography variant="body2">
                Erros: {resultado.erros}
              </Typography>
            )}
        </>
      );
    }

    return null;
  }


  return (
    <Box>
      <Paper
        variant="outlined"
        sx={{
          p: 3,
        }}
      >
        <Typography
          variant="h6"
          fontWeight="600"
        >
          Outros relatórios
        </Typography>

        <Typography
          color="text.secondary"
          sx={{ mt: 1, mb: 3 }}
        >
          Selecione o tipo de informação que deseja
          importar e envie o arquivo correspondente.
        </Typography>

        <FormControl
          fullWidth
          size="small"
          sx={{ mb: 3 }}
        >
          <InputLabel id="tipo-importacao-label">
            Tipo da importação
          </InputLabel>

          <Select
            labelId="tipo-importacao-label"
            value={tipoImportacao}
            label="Tipo da importação"
            onChange={alterarTipo}
            disabled={carregando}
          >
            {Object.entries(
              TIPOS_IMPORTACAO
            ).map(([valor, item]) => (
              <MenuItem
                key={valor}
                value={valor}
              >
                {item.titulo}
              </MenuItem>
            ))}
          </Select>
        </FormControl>

        <Typography
          color="text.secondary"
          sx={{ mb: 3 }}
        >
          {configuracao.descricao}
        </Typography>

        <Divider sx={{ mb: 3 }} />

        <Box
          sx={{
            border: "2px dashed",
            borderColor: "divider",
            borderRadius: 2,
            p: 4,
            textAlign: "center",
          }}
        >
          <UploadFileIcon
            sx={{
              fontSize: 48,
              color: "text.secondary",
              mb: 1,
            }}
          />

          <Typography sx={{ mb: 2 }}>
            Selecione o arquivo de{" "}
            {configuracao.titulo.toLowerCase()}
          </Typography>

          <Button
            variant="outlined"
            component="label"
            disabled={carregando}
          >
            Selecionar arquivo

            <input
              type="file"
              hidden
              accept=".csv,.xlsx,.xls"
              onChange={selecionarArquivo}
            />
          </Button>
        </Box>

        {arquivo && (
          <Paper
            variant="outlined"
            sx={{
              mt: 2,
              p: 2,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 2,
            }}
          >
            <Box
              sx={{
                minWidth: 0,
              }}
            >
              <Typography
                fontWeight="600"
                noWrap
              >
                Arquivo selecionado
              </Typography>

              <Typography
                variant="body2"
                color="text.secondary"
                noWrap
              >
                {arquivo.name}
              </Typography>
            </Box>

            <Button
              color="error"
              startIcon={<CloseIcon />}
              onClick={removerArquivo}
              disabled={carregando}
            >
              Remover
            </Button>
          </Paper>
        )}

        {tipoImportacao === "vendas" && arquivo && (
          <Alert severity="warning" sx={{ mt: 2 }}>
            Vendas substitui os registros da loja para cada dia do arquivo.
            <FormControlLabel sx={{ display: "flex", mt: 0.5 }}
              control={<Checkbox checked={vendasCompletas} disabled={carregando}
                onChange={(_, marcado) => setVendasCompletas(marcado)} />}
              label="O relatório contém todos os produtos da loja nos dias incluídos." />
          </Alert>
        )}

        <Box
          sx={{
            display: "flex",
            justifyContent: "flex-end",
            mt: 3,
          }}
        >
          <Button
            variant="contained"
            startIcon={
              carregando ? (
                <CircularProgress
                  size={20}
                  color="inherit"
                />
              ) : (
                <UploadFileIcon />
              )
            }
            disabled={
              !arquivo ||
              carregando ||
              (tipoImportacao === "vendas" && !vendasCompletas)
            }
            onClick={handleImportar}
          >
            {carregando
              ? "Importando..."
              : `Importar ${configuracao.titulo}`}
          </Button>
        </Box>

        {erro && (
          <Alert
            severity="error"
            sx={{ mt: 3 }}
          >
            {erro}
          </Alert>
        )}

        {resultado && (
          <Alert
            severity="success"
            sx={{ mt: 3 }}
          >
            <Typography
              fontWeight="600"
              sx={{ mb: 1 }}
            >
              Importação concluída com sucesso.
            </Typography>

            {renderizarResultado()}
          </Alert>
        )}
      </Paper>

    </Box>
  );
}

export default function Importacoes() {
  const [lojaSelecionada, setLojaSelecionada] = useState(() => JSON.parse(localStorage.getItem("lojaSelecionada")));
  const [lojas, setLojas] = useState([]);
  const [falhaLojas, setFalhaLojas] = useState(false);
  const [aba, setAba] = useState("inteligente");
  const [versao, setVersao] = useState(0);

  useEffect(() => {
    let ativo = true;
    function atualizar(evento) { setLojaSelecionada(evento.detail); }
    window.addEventListener("lojaSelecionadaAlterada", atualizar);
    buscarLojas({ incluirInativas: true }).then((dados) => { if (ativo) setLojas(dados); })
      .catch(() => { if (ativo) setFalhaLojas(true); });
    return () => { ativo = false; window.removeEventListener("lojaSelecionadaAlterada", atualizar); };
  }, []);

  const onImportado = () => setVersao((anterior) => anterior + 1);
  return (
    <Stack spacing={2} sx={{ maxWidth: 1400, mx: "auto" }}>
      <Typography component="h1" variant="h5" fontWeight={700}>Central de Importações</Typography>
      <Paper variant="outlined" sx={{ px: 1, borderRadius: 2 }}>
        <Tabs value={aba} onChange={(_, valor) => setAba(valor)} variant="scrollable" allowScrollButtonsMobile
          aria-label="Central de Importações">
          <Tab id="importacoes-inteligente" aria-controls="importacoes-painel-inteligente" value="inteligente" label="Produtos e Estoque" />
          <Tab id="importacoes-historico" aria-controls="importacoes-painel-historico" value="historico" label="Histórico completo" />
          <Tab id="importacoes-manual" aria-controls="importacoes-painel-manual" value="manual" label="Outros relatórios" />
        </Tabs>
      </Paper>
      {falhaLojas && <Alert severity="warning">Não foi possível carregar a lista de lojas.</Alert>}
      <Box id="importacoes-painel-inteligente" role="tabpanel" aria-labelledby="importacoes-inteligente" hidden={aba !== "inteligente"}>
        <ImportacaoInteligente lojaSelecionada={lojaSelecionada} lojas={lojas.filter((item) => item.ativo !== false)} onImportado={onImportado} />
      </Box>
      <Box id="importacoes-painel-historico" role="tabpanel" aria-labelledby="importacoes-historico" hidden={aba !== "historico"}>
        <HistoricoImportacoes ativo={aba === "historico"} lojas={lojas} versao={versao} />
      </Box>
      <Box id="importacoes-painel-manual" role="tabpanel" aria-labelledby="importacoes-manual" hidden={aba !== "manual"}>
        <ImportacaoManual lojaSelecionada={lojaSelecionada} onImportado={onImportado} />
      </Box>
    </Stack>
  );
}
