import { useEffect, useState } from "react";
import {
  Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle,
  MenuItem, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TablePagination,
  TableRow, TextField, Typography,
} from "@mui/material";
import { consultarDetalhesImportacao, consultarHistorico, mensagemImportacao } from "../../services/importacaoService";
import { Rejeicoes } from "./ImportacaoInteligente";

const vazios = { busca: "", loja_id: "", tipo: "", status: "", inicio: "", fim: "" };
const tipos = ["Produtos", "Estoque", "Departamentos", "Fornecedores", "Entradas", "Vendas"];
const status = { SUCESSO: "Sucesso", PARCIAL: "Parcial", ERRO: "Erro" };
const campos = { descricao: "Descrição", departamento: "Departamento", status: "Status", custo: "Custo",
  preco_venda: "Preço de venda", estoque_atual: "Estoque atual", estoque_trocas: "Estoque de trocas" };
const dataHora = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short", timeZone: "America/Sao_Paulo" });
const numero = new Intl.NumberFormat("pt-BR");

function Detalhes({ item, fechar }) {
  const [retorno, setRetorno] = useState(null);
  useEffect(() => {
    const controle = new AbortController();
    consultarDetalhesImportacao(item.id, controle.signal)
      .then((detalhes) => { if (!controle.signal.aborted) setRetorno({ detalhes }); })
      .catch((falha) => {
        if (!controle.signal.aborted) setRetorno({ erro: mensagemImportacao(falha, "Não foi possível abrir os detalhes.") });
      });
    return () => controle.abort();
  }, [item.id]);

  const detalhes = retorno?.detalhes;
  return (
    <Dialog open onClose={fechar} fullWidth maxWidth="sm">
      <DialogTitle sx={{ overflowWrap: "anywhere" }}>{item.arquivo}</DialogTitle>
      <DialogContent dividers>
        <Stack spacing={1.5}>
          <Typography variant="body2">{item.tipo} · {status[item.status] || item.status}</Typography>
          <Typography variant="body2">
            {numero.format(item.inseridos ?? 0)} novos · {numero.format(item.atualizados ?? 0)} atualizados · {numero.format(item.erros ?? 0)} erros
          </Typography>
          {item.usuario && <Typography variant="body2">Importado por {item.usuario}</Typography>}
          {!retorno && <CircularProgress size={22} aria-label="Carregando detalhes" />}
          {retorno?.erro && <Alert severity="error">{retorno.erro}</Alert>}
          {retorno && !retorno.erro && !detalhes && <Typography variant="body2" color="text.secondary">
            O histórico desta importação contém o resumo exibido acima.
          </Typography>}
          {detalhes && (
            <>
              {detalhes.referencia && <Typography variant="body2">
                Posição de estoque de {detalhes.referencia.split("-").reverse().join("/")}
              </Typography>}
              {Object.entries(detalhes.campos || {}).map(([campo, quantidade]) => (
                <Typography key={campo} variant="body2">{campos[campo] || campo} · {numero.format(quantidade)} alterações</Typography>
              ))}
              <Rejeicoes resumo={{ ...detalhes, erros: item.erros }} />
            </>
          )}
        </Stack>
      </DialogContent>
      <DialogActions><Button onClick={fechar}>Fechar</Button></DialogActions>
    </Dialog>
  );
}

export default function HistoricoImportacoes({ ativo, lojas, versao }) {
  const [entrada, setEntrada] = useState(vazios);
  const [filtros, setFiltros] = useState(vazios);
  const [pagina, setPagina] = useState(0);
  const [tamanho, setTamanho] = useState(25);
  const [resposta, setResposta] = useState(null);
  const [detalhes, setDetalhes] = useState(null);

  useEffect(() => {
    if (!ativo) return;
    const controle = new AbortController();
    const params = Object.fromEntries(Object.entries(filtros).filter(([, valor]) => valor !== ""));
    consultarHistorico({ ...params, pagina: pagina + 1, por_pagina: tamanho }, controle.signal)
      .then((dados) => {
        if (!controle.signal.aborted) setResposta({ filtros, pagina, tamanho, versao, dados });
      }).catch((falha) => {
        if (!controle.signal.aborted) setResposta({ filtros, pagina, tamanho, versao,
          erro: mensagemImportacao(falha, "Não foi possível carregar o histórico.") });
      });
    return () => controle.abort();
  }, [ativo, filtros, pagina, tamanho, versao]);

  const atual = resposta?.filtros === filtros && resposta.pagina === pagina && resposta.tamanho === tamanho
    && resposta.versao === versao ? resposta : null;
  const invalido = entrada.inicio && entrada.fim && entrada.inicio > entrada.fim;
  const mudar = (campo) => (e) => setEntrada((dados) => ({ ...dados, [campo]: e.target.value }));

  return (
    <Stack spacing={2}>
      <Paper component="form" variant="outlined" sx={{ p: 2, borderRadius: 2 }}
        onSubmit={(e) => { e.preventDefault(); if (!invalido) { setPagina(0); setFiltros({ ...entrada }); } }}>
        <Box sx={{ display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", sm: "repeat(2, 1fr)", xl: "2fr repeat(5, 1fr)" } }}>
          <TextField size="small" label="Nome do arquivo" value={entrada.busca} onChange={mudar("busca")} />
          <TextField size="small" select label="Loja" value={entrada.loja_id} onChange={mudar("loja_id")}>
            <MenuItem value="">Todas</MenuItem>
            {lojas.map((loja) => <MenuItem key={loja.id} value={loja.id}>{loja.nome} · {loja.unidade}</MenuItem>)}
          </TextField>
          <TextField size="small" select label="Tipo" value={entrada.tipo} onChange={mudar("tipo")}>
            <MenuItem value="">Todos</MenuItem>
            {tipos.map((item) => <MenuItem key={item} value={item}>{item}</MenuItem>)}
          </TextField>
          <TextField size="small" select label="Status" value={entrada.status} onChange={mudar("status")}>
            <MenuItem value="">Todos</MenuItem>
            {Object.entries(status).map(([item, nome]) => <MenuItem key={item} value={item}>{nome}</MenuItem>)}
          </TextField>
          <TextField size="small" type="date" label="De" value={entrada.inicio} onChange={mudar("inicio")}
            slotProps={{ inputLabel: { shrink: true } }} />
          <TextField size="small" type="date" label="Até" value={entrada.fim} onChange={mudar("fim")}
            error={Boolean(invalido)} slotProps={{ inputLabel: { shrink: true } }} />
        </Box>
        <Stack direction="row" gap={1} sx={{ mt: 1.5 }}>
          <Button type="submit" variant="contained" size="small" disabled={Boolean(invalido)}>Filtrar</Button>
          <Button size="small" onClick={() => { setEntrada(vazios); setFiltros(vazios); setPagina(0); }}>Limpar</Button>
        </Stack>
      </Paper>
      {!atual && ativo && <CircularProgress size={24} aria-label="Carregando histórico" />}
      {atual?.erro && <Alert severity="error" action={<Button color="inherit" onClick={() => setFiltros({ ...filtros })}>Tentar novamente</Button>}>{atual.erro}</Alert>}
      {atual?.dados && (
        <Paper variant="outlined" sx={{ borderRadius: 2 }}>
          <TableContainer>
            <Table size="small" aria-label="Histórico de importações" sx={{ minWidth: 760 }}>
              <TableHead><TableRow>
                <TableCell>Data e hora</TableCell><TableCell>Arquivo</TableCell><TableCell>Tipo</TableCell>
                <TableCell>Loja</TableCell><TableCell>Usuário</TableCell><TableCell align="right">Registros</TableCell>
                <TableCell>Status</TableCell><TableCell />
              </TableRow></TableHead>
              <TableBody>
                {atual.dados.itens.map((item) => (
                  <TableRow hover key={item.id}>
                    <TableCell sx={{ whiteSpace: "nowrap" }}>{item.criado_em ? dataHora.format(new Date(item.criado_em)) : "—"}</TableCell>
                    <TableCell sx={{ maxWidth: 290, overflowWrap: "anywhere" }}>{item.arquivo}</TableCell>
                    <TableCell>{item.tipo}</TableCell>
                    <TableCell>{[item.loja, item.unidade].filter(Boolean).join(" · ") || "—"}</TableCell>
                    <TableCell>{item.usuario || "—"}</TableCell>
                    <TableCell align="right">{numero.format(item.registros ?? 0)}</TableCell>
                    <TableCell><Chip size="small" label={status[item.status] || item.status}
                      color={item.status === "SUCESSO" ? "success" : item.status === "ERRO" ? "error" : "warning"} /></TableCell>
                    <TableCell><Button onClick={() => setDetalhes(item)} size="small">Detalhes</Button></TableCell>
                  </TableRow>
                ))}
                {!atual.dados.itens.length && <TableRow><TableCell colSpan={8}>Nenhuma importação encontrada.</TableCell></TableRow>}
              </TableBody>
            </Table>
          </TableContainer>
          <TablePagination component="div" count={atual.dados.total} page={Math.min(pagina, Math.max(0, Math.ceil(atual.dados.total / tamanho) - 1))}
            rowsPerPage={tamanho} rowsPerPageOptions={[25, 50, 100]} labelRowsPerPage="Registros por página"
            labelDisplayedRows={({ from, to, count }) => `${from}–${to} de ${count}`}
            onPageChange={(_, nova) => setPagina(nova)}
            onRowsPerPageChange={(e) => { setPagina(0); setTamanho(Number(e.target.value)); }} />
        </Paper>
      )}
      {detalhes && ativo && <Detalhes key={detalhes.id} item={detalhes} fechar={() => setDetalhes(null)} />}
    </Stack>
  );
}
