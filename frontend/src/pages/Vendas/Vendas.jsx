import { useEffect, useMemo, useState } from "react";
import {
  Alert, Autocomplete, Box, Button, Chip, LinearProgress, MenuItem, Paper, Stack,
  Tab, Table, TableBody, TableCell, TableContainer, TableHead, TablePagination,
  TableRow, Tabs, TextField, Typography,
} from "@mui/material";
import SearchOutlinedIcon from "@mui/icons-material/SearchOutlined";

import { moedaBR, numeroBR } from "../../components/dashboard/formatacao";
import api from "../../services/api";
import { buscarDepartamentos } from "../../services/departamentoService";
import { buscarLojas } from "../../services/lojaService";

const tamanhoPagina = 25;
const camposVazios = { produto: "", fornecedor: "", departamento_id: "", data_inicio: "", data_fim: "" };
const margemBR = new Intl.NumberFormat("pt-BR", { style: "percent", maximumFractionDigits: 2 }).format;
const colunasComparativo = [
  { campo: "quantidade_comprada", titulo: "Qtd. comprada", formatar: numeroBR },
  { campo: "custo_comprado", titulo: "Custo total", formatar: moedaBR, quantidade: "quantidade_comprada", media: "Custo médio" },
  { campo: "quantidade_vendida", titulo: "Qtd. vendida", formatar: numeroBR },
  { campo: "valor_vendido", titulo: "Valor líquido", formatar: moedaBR, quantidade: "quantidade_vendida", media: "Preço médio" },
];
const gruposComparativo = [
  { titulo: "Compras", cor: "#edf3fc" },
  { titulo: "Vendas", cor: "#eaf5ef" },
];
const abas = [
  { id: "produtos", nome: "Produtos", coluna: "Produto", rotulo: (linha) => linha.produto || "Produto sem descrição" },
  { id: "lojas", nome: "Lojas", coluna: "Loja", rotulo: (linha) => nomeLoja(linha) },
  { id: "fornecedores", nome: "Fornecedores", coluna: "Fornecedor", rotulo: (linha) => linha.fornecedor || "Sem fornecedor identificado" },
  { id: "departamentos", nome: "Departamentos", coluna: "Departamento", rotulo: (linha) => linha.departamento || "Sem departamento" },
  { id: "periodo", nome: "Por dia", coluna: "Data", rotulo: (linha) => dataBR(linha.data) },
];

function nomeLoja(loja) {
  return [loja.nome || loja.loja, loja.unidade].filter(Boolean).join(" · ") || loja.loja_origem || "Loja não identificada";
}

function dataBR(data) {
  return data?.split("-").reverse().join("/") || "—";
}

function nomePeriodo({ inicio, fim }) {
  if (inicio && fim) return inicio === fim ? dataBR(inicio) : `${dataBR(inicio)} a ${dataBR(fim)}`;
  if (inicio) return `A partir de ${dataBR(inicio)}`;
  if (fim) return `Até ${dataBR(fim)}`;
  return "Sem período disponível";
}

function exibirValor(valor, formatar) {
  return valor == null ? "—" : formatar(valor);
}

function Margem({ dados }) {
  return (
    <>
      <Typography component="span" variant="body2" fontWeight={700}
        color={dados.margem < 0 ? "error.dark" : dados.margem > 0 ? "success.dark" : "text.primary"}>
        {exibirValor(dados.margem, margemBR)}
      </Typography>
      {dados.margem_estimada && <Typography display="block" variant="caption" color="text.secondary">Estimada</Typography>}
      {dados.margem_sem_base && <Typography display="block" variant="caption" color="text.secondary">Dados incompletos</Typography>}
    </>
  );
}

export default function Vendas({ comparar = false }) {
  const [lojaAtual, setLojaAtual] = useState(() => JSON.parse(localStorage.getItem("lojaSelecionada")));
  const [campos, setCampos] = useState(() => ({
    ...camposVazios, escopo: lojaAtual ? "atual" : "todas", lojas: lojaAtual ? [lojaAtual] : [],
  }));
  const [filtros, setFiltros] = useState(campos);
  const [lojas, setLojas] = useState([]);
  const [departamentos, setDepartamentos] = useState([]);
  const [falhaFiltros, setFalhaFiltros] = useState(null);
  const [visao, setVisao] = useState("produtos");
  const [pagina, setPagina] = useState(0);
  const [consulta, setConsulta] = useState(null);
  const [tentativa, setTentativa] = useState(0);
  const lojaAtualId = filtros.escopo === "atual" ? lojaAtual?.id : undefined;
  const endpoint = comparar ? "/compra-venda" : "/vendas/consulta";

  useEffect(() => {
    function atualizarLoja(evento) {
      setLojaAtual(evento.detail);
      if (filtros.escopo === "atual") setPagina(0);
    }
    window.addEventListener("lojaSelecionadaAlterada", atualizarLoja);
    return () => window.removeEventListener("lojaSelecionadaAlterada", atualizarLoja);
  }, [filtros.escopo]);

  useEffect(() => {
    let ativa = true;
    Promise.allSettled([buscarLojas({ incluirInativas: true }), buscarDepartamentos()]).then(([empresas, setores]) => {
      if (!ativa) return;
      if (empresas.status === "fulfilled") setLojas(empresas.value);
      if (setores.status === "fulfilled") setDepartamentos(setores.value);
      if (empresas.status === "rejected" || setores.status === "rejected") {
        setFalhaFiltros("Não foi possível carregar toda a lista de lojas e departamentos.");
      }
    });
    return () => { ativa = false; };
  }, []);

  const requisicao = useMemo(() => {
    if (filtros.escopo === "atual" && !lojaAtualId) return null;
    const params = new URLSearchParams({ visao, pagina: pagina + 1, por_pagina: tamanhoPagina });
    const ids = filtros.escopo === "selecionadas" ? filtros.lojas.map((loja) => loja.id) : lojaAtualId ? [lojaAtualId] : [];
    for (const id of ids) params.append("loja_ids", id);
    for (const campo of Object.keys(camposVazios)) {
      if (filtros[campo].trim()) params.set(campo, filtros[campo].trim());
    }
    return { params };
  }, [filtros, lojaAtualId, pagina, visao]);

  useEffect(() => {
    if (!requisicao) return;
    const controle = new AbortController();
    api.get(endpoint, { params: requisicao.params, signal: controle.signal })
      .then(({ data }) => {
        if (!controle.signal.aborted) setConsulta({ requisicao, tentativa, data });
      })
      .catch((falha) => {
        if (controle.signal.aborted) return;
        const detalhe = falha.response?.data?.detail;
        setConsulta({ requisicao, tentativa, erro: typeof detalhe === "string" ? detalhe : "Não foi possível carregar a consulta." });
      });
    return () => controle.abort();
  }, [requisicao, tentativa, endpoint]);

  const resposta = consulta?.requisicao === requisicao && consulta?.tentativa === tentativa ? consulta : null;
  const dados = resposta?.data;
  const resumo = dados?.resumo;
  const aba = abas.find(({ id }) => id === visao);
  const datasInvalidas = Boolean(campos.data_inicio && campos.data_fim && campos.data_inicio > campos.data_fim);
  const semLojas = campos.escopo === "selecionadas" && !campos.lojas.length;
  const podeAplicar = !datasInvalidas && !semLojas && (campos.escopo !== "atual" || lojaAtual);

  function alterarCampo(campo, valor) {
    setCampos((anteriores) => ({ ...anteriores, [campo]: valor }));
  }

  function aplicar(evento) {
    evento.preventDefault();
    if (!podeAplicar) return;
    setFiltros(campos);
    setPagina(0);
  }

  function limpar() {
    const novosCampos = { ...camposVazios, escopo: lojaAtual ? "atual" : "todas", lojas: lojaAtual ? [lojaAtual] : [] };
    setCampos(novosCampos);
    setFiltros(novosCampos);
    setPagina(0);
  }

  return (
    <Stack spacing={2.5}>
      <Paper variant="outlined" sx={{ p: { xs: 2, md: 3 }, borderRadius: 3 }}>
        <Stack component="form" spacing={2} onSubmit={aplicar}>
          <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "minmax(200px, 250px) minmax(0, 1fr)" } }}>
            <TextField select size="small" label="Lojas da consulta" value={campos.escopo} onChange={(evento) => alterarCampo("escopo", evento.target.value)}>
              <MenuItem value="atual" disabled={!lojaAtual}>Loja do menu lateral</MenuItem>
              <MenuItem value="todas">Todas as lojas</MenuItem>
              <MenuItem value="selecionadas">Selecionar lojas</MenuItem>
            </TextField>
            {campos.escopo === "atual" && lojaAtual && (
              <Typography variant="body2" color="text.secondary" sx={{ alignSelf: "center" }}>{nomeLoja(lojaAtual)}</Typography>
            )}
            {campos.escopo === "selecionadas" && (
              <Autocomplete multiple disableCloseOnSelect size="small" options={lojas} value={campos.lojas}
                getOptionLabel={nomeLoja} getOptionKey={(loja) => loja.id}
                isOptionEqualToValue={(opcao, valor) => opcao.id === valor.id}
                onChange={(_, selecionadas) => alterarCampo("lojas", selecionadas)}
                noOptionsText="Nenhuma loja encontrada"
                renderInput={(params) => <TextField {...params} label="Quais lojas?" placeholder="Adicionar loja" error={semLojas}
                  helperText={semLojas ? "Escolha pelo menos uma loja." : undefined} />} />
            )}
          </Box>
          <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: {
            xs: "minmax(0, 1fr)", sm: "repeat(2, minmax(0, 1fr))", xl: "1.35fr 1.2fr 1.15fr 1fr 1fr",
          } }}>
            <TextField size="small" label="Produto" placeholder="Código ou descrição" value={campos.produto} slotProps={{ htmlInput: { maxLength: 120 } }}
              onChange={(evento) => alterarCampo("produto", evento.target.value)} />
            <TextField size="small" label="Fornecedor" placeholder="Código ou nome" value={campos.fornecedor} slotProps={{ htmlInput: { maxLength: 120 } }}
              onChange={(evento) => alterarCampo("fornecedor", evento.target.value)} />
            <TextField select size="small" label="Departamento" value={campos.departamento_id}
              onChange={(evento) => alterarCampo("departamento_id", evento.target.value)}>
              <MenuItem value="">Todos os departamentos</MenuItem>
              {departamentos.map(({ id, descricao }) => <MenuItem key={id} value={String(id)}>{descricao}</MenuItem>)}
              <MenuItem value="0">Sem departamento</MenuItem>
            </TextField>
            <TextField size="small" type="date" label="Data inicial" value={campos.data_inicio} error={datasInvalidas}
              onChange={(evento) => alterarCampo("data_inicio", evento.target.value)}
              slotProps={{ inputLabel: { shrink: true }, htmlInput: { max: campos.data_fim || undefined } }} />
            <TextField size="small" type="date" label="Data final" value={campos.data_fim} error={datasInvalidas}
              onChange={(evento) => alterarCampo("data_fim", evento.target.value)}
              slotProps={{ inputLabel: { shrink: true }, htmlInput: { min: campos.data_inicio || undefined } }} />
          </Box>
          {datasInvalidas && <Alert severity="warning">A data final precisa ser igual ou posterior à inicial.</Alert>}
          {falhaFiltros && <Alert severity="warning">{falhaFiltros}</Alert>}
          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
            <Button type="submit" variant="contained" disabled={!podeAplicar} startIcon={<SearchOutlinedIcon />}>Aplicar filtros</Button>
            <Button onClick={limpar}>Limpar filtros</Button>
          </Stack>
        </Stack>
      </Paper>

      {resumo && comparar && (
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap aria-label="Resumo de compra e venda">
          {colunasComparativo.map(({ campo, titulo, formatar }) => (
            <Chip key={campo} variant={campo === "valor_vendido" ? "filled" : "outlined"}
              color={campo === "valor_vendido" ? "primary" : "default"}
              label={`${titulo} ${exibirValor(resumo[campo], formatar)}`} />
          ))}
          <Chip variant="outlined" label={<Stack direction="row" alignItems="center" spacing={0.5}>
            <span>Margem</span>
            <Margem dados={resumo} />
          </Stack>} />
          <Chip variant="outlined" label={nomePeriodo(dados.periodo)} />
        </Stack>
      )}
      {resumo && !comparar && (
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap aria-label="Resumo das vendas">
          <Chip color="primary" label={`Valor líquido ${resumo.valor == null ? "—" : moedaBR(resumo.valor)}`} />
          <Chip variant="outlined" label={`Qtd. vendida ${resumo.quantidade == null ? "—" : numeroBR(resumo.quantidade)}`} />
          <Chip variant="outlined" label={`${numeroBR(resumo.produtos)} produtos`} />
          <Chip variant="outlined" label={`${numeroBR(resumo.lojas)} ${resumo.lojas === 1 ? "loja com vendas" : "lojas com vendas"}`} />
          <Chip variant="outlined" label={nomePeriodo(dados.periodo)} />
        </Stack>
      )}

      <Paper variant="outlined" sx={{ borderRadius: 3, overflow: "hidden" }}>
        <Tabs value={visao} onChange={(_, novaVisao) => { setVisao(novaVisao); setPagina(0); }} variant="scrollable"
          allowScrollButtonsMobile aria-label={comparar ? "Agrupar compras e vendas por" : "Agrupar vendas por"}
          sx={{ px: 1, borderBottom: 1, borderColor: "divider" }}>
          {abas.map(({ id, nome }) => <Tab key={id} id={`vendas-aba-${id}`} aria-controls="vendas-resultados" value={id} label={nome} />)}
        </Tabs>
        <Box id="vendas-resultados" role="tabpanel" aria-labelledby={`vendas-aba-${visao}`} aria-busy={Boolean(requisicao && !resposta)}>
          {(comparar || visao === "fornecedores" || filtros.fornecedor.trim()) && (
            <Stack spacing={0.5} sx={{ p: 2, color: "text.secondary" }}>
              {comparar && (
                <Typography variant="body2">
                  Margem = (valor líquido − custo da mercadoria vendida) ÷ valor líquido. Quando o custo da venda não foi importado,
                  a estimativa usa o último custo de entrada do produto na mesma loja até a data da venda.
                </Typography>
              )}
              {(visao === "fornecedores" || filtros.fornecedor.trim()) && (
                <Typography variant="body2">Nas vendas, o fornecedor é estimado pela última entrada do produto na mesma loja até a data da venda.</Typography>
              )}
            </Stack>
          )}
          {!requisicao && <Alert severity="info">Selecione uma loja no menu lateral ou ajuste o filtro de lojas.</Alert>}
          {requisicao && !resposta && <LinearProgress aria-label={comparar ? "Carregando compras e vendas" : "Carregando vendas"} />}
          {resposta?.erro && <Alert severity="error" action={<Button color="inherit" onClick={() => setTentativa((n) => n + 1)}>Tentar novamente</Button>}>
            {resposta.erro}
          </Alert>}
          {dados && (
            <>
              <TableContainer>
                <Table size="small" aria-label={`${comparar ? "Compra e venda" : "Vendas"} por ${aba.coluna.toLowerCase()}`}
                  sx={{ minWidth: comparar ? 760 : 490 }}>
                  <TableHead sx={{ bgcolor: "action.hover" }}>
                    {comparar && (
                      <TableRow>
                        <TableCell colSpan={visao === "produtos" ? 2 : 1} />
                        {gruposComparativo.map(({ titulo, cor }) => (
                          <TableCell key={titulo} colSpan={2} scope="colgroup" align="center"
                            sx={{ bgcolor: cor, color: "#142742", fontWeight: 700 }}>{titulo}</TableCell>
                        ))}
                        <TableCell />
                      </TableRow>
                    )}
                    <TableRow>
                      {visao === "produtos" && <TableCell>Código</TableCell>}
                      <TableCell>{aba.coluna}</TableCell>
                      {comparar ? (
                        <>
                          {colunasComparativo.map(({ campo, titulo }) => <TableCell key={campo} align="right">{titulo}</TableCell>)}
                          <TableCell align="right">Margem %</TableCell>
                        </>
                      ) : (
                        <>
                          {visao !== "produtos" && <TableCell align="right">Produtos</TableCell>}
                          <TableCell align="right">Qtd. vendida</TableCell>
                          <TableCell align="right">Valor líquido</TableCell>
                        </>
                      )}
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {dados.registros.map((linha) => (
                      <TableRow hover key={linha.codigo ?? linha.loja_chave ?? linha.loja_id ?? linha.loja_origem ?? linha.fornecedor_id ?? linha.departamento_id ?? linha.data ?? linha.produto ?? "sem-cadastro"}>
                        {visao === "produtos" && <TableCell>{linha.codigo || "—"}</TableCell>}
                        <TableCell component="th" scope="row">{aba.rotulo(linha)}</TableCell>
                        {comparar ? (
                          <>
                            {colunasComparativo.map(({ campo, formatar, quantidade, media }) => (
                              <TableCell key={campo} align="right" sx={{ whiteSpace: "nowrap" }}>
                                {exibirValor(linha[campo], formatar)}
                                {visao === "produtos" && quantidade && linha[campo] != null && linha[quantidade] > 0 && (
                                  <Typography display="block" variant="caption" color="text.secondary">
                                    {media} {moedaBR(linha[campo] / linha[quantidade])}
                                  </Typography>
                                )}
                              </TableCell>
                            ))}
                            <TableCell align="right"><Margem dados={linha} /></TableCell>
                          </>
                        ) : (
                          <>
                            {visao !== "produtos" && <TableCell align="right">{numeroBR(linha.produtos)}</TableCell>}
                            <TableCell align="right">{exibirValor(linha.quantidade, numeroBR)}</TableCell>
                            <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>{exibirValor(linha.valor, moedaBR)}</TableCell>
                          </>
                        )}
                      </TableRow>
                    ))}
                    {!dados.registros.length && <TableRow><TableCell colSpan={comparar ? (visao === "produtos" ? 7 : 6) : 4}>
                      {dados.total ? "O resultado mudou. Volte à primeira página." : (
                        comparar ? "Nenhuma compra ou venda encontrada para os filtros selecionados." : "Nenhuma venda encontrada para os filtros selecionados."
                      )}
                    </TableCell></TableRow>}
                  </TableBody>
                </Table>
              </TableContainer>
              {dados.total > tamanhoPagina && (
                <TablePagination component="div" count={dados.total} page={Math.min(pagina, Math.ceil(dados.total / tamanhoPagina) - 1)}
                  rowsPerPage={tamanhoPagina} rowsPerPageOptions={[]} showFirstButton
                  labelDisplayedRows={({ from, to, count }) => `${from}–${to} de ${count}`}
                  getItemAriaLabel={(tipo) => ({ first: "Primeira página", previous: "Página anterior", next: "Próxima página" }[tipo])}
                  onPageChange={(_, novaPagina) => setPagina(novaPagina)} />
              )}
              {dados.total > 0 && !dados.registros.length && <Button onClick={() => setPagina(0)} sx={{ m: 1 }}>Voltar à primeira página</Button>}
            </>
          )}
        </Box>
      </Paper>
    </Stack>
  );
}
