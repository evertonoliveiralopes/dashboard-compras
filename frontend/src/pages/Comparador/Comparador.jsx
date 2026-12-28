import { useEffect, useMemo, useState } from "react";
import {
  Alert, Autocomplete, Box, Button, Chip, LinearProgress, MenuItem, Paper, Stack, Tab, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, TableSortLabel, Tabs, TextField, Typography,
} from "@mui/material";
import TrendingUpRoundedIcon from "@mui/icons-material/TrendingUpRounded";
import TrendingDownRoundedIcon from "@mui/icons-material/TrendingDownRounded";
import RemoveRoundedIcon from "@mui/icons-material/RemoveRounded";
import QueryStatsRoundedIcon from "@mui/icons-material/QueryStatsRounded";
import PrintOutlinedIcon from "@mui/icons-material/PrintOutlined";

import { moedaBR } from "../../components/dashboard/formatacao";
import api from "../../services/api";
import { buscarLojas } from "../../services/lojaService";
import BlocoPromocao from "./BlocoPromocao";
import { diasNoPeriodo, intervaloDoPeriodo, legendaPeriodo, periodosIniciais } from "./periodos";
import "./Comparador.css";

const rotulos = {
  entradas: { seletor: "Entradas de mercadoria", total: "Custo total das entradas" },
  vendas: { seletor: "Vendas", total: "Valor líquido das vendas" },
};
const corBase = "#8596c9";
const corComparado = "#68a696";
const ordenarNome = new Intl.Collator("pt-BR", { sensitivity: "base" }).compare;
const percentual = new Intl.NumberFormat("pt-BR", {
  style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero",
}).format;

function nomeLoja(loja) {
  return [loja.nome, loja.unidade].filter(Boolean).join(" · ");
}

function EntradaPeriodo({ rotulo, modo, valor, onChange }) {
  const tipo = { dia: "date", mes: "month", ano: "number", personalizado: "date" }[modo];
  const nome = { dia: "Data", mes: "Mês", ano: "Ano", personalizado: "Data inicial" }[modo];
  return (
    <Box component="fieldset" sx={{ m: 0, minWidth: 0, border: 1, borderColor: "divider", p: 1.5, borderRadius: 2 }}>
      <Typography component="legend" variant="body2" fontWeight={700} sx={{ px: 0.5 }}>{rotulo}</Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
        <TextField label={nome} type={tipo} size="small" required fullWidth value={valor.inicio}
          onChange={(e) => onChange({ ...valor, inicio: e.target.value })}
          slotProps={{ inputLabel: { shrink: true }, htmlInput: modo === "ano" ? { min: 1000, max: 9999, step: 1 } : undefined }} />
        {modo === "personalizado" && (
          <TextField label="Data final" type="date" size="small" required fullWidth value={valor.fim}
            onChange={(e) => onChange({ ...valor, fim: e.target.value })}
            slotProps={{ inputLabel: { shrink: true } }} />
        )}
      </Stack>
    </Box>
  );
}

function ValorPeriodo({ dados }) {
  if (dados.estado === "sem_dados") return <Typography variant="body2" color="text.secondary">Sem registros</Typography>;
  if (dados.estado === "incompleto") return <Typography variant="body2" color="text.secondary">Dados incompletos</Typography>;
  return moedaBR(dados.valor);
}

function Variacao({ dados, detalhada = false }) {
  if (dados.variacao == null) {
    return (
      <>
        <Typography variant="body2" color="text.secondary">
          {dados.diferenca == null ? "Sem comparação" : "Base zerada"}
        </Typography>
        {dados.diferenca != null && (
          <Typography variant="caption" color="text.secondary">Diferença de {moedaBR(dados.diferenca)}</Typography>
        )}
      </>
    );
  }
  const variacao = Number(dados.variacao);
  const [Icone, estado, fundo, cor] = variacao > 0
    ? [TrendingUpRoundedIcon, "Alta", "#e7f4ec", "#236244"]
    : variacao < 0 ? [TrendingDownRoundedIcon, "Queda", "#faeceb", "#9a403f"]
      : [RemoveRoundedIcon, "Estável", "#edf0f5", "#45536a"];
  const valor = variacao !== 0 && Math.abs(variacao) < 0.0001 ? "<0,01%" : percentual(variacao);
  return (
    <>
      <Chip size="small" icon={<Icone />} label={`${estado} ${valor}`}
        sx={{ bgcolor: fundo, color: cor, fontWeight: 700, "& .MuiChip-icon": { color: "inherit" } }} />
      {detalhada && (
        <Typography display="block" variant="caption" color="text.secondary" sx={{ mt: 0.75 }}>
          Diferença de {moedaBR(dados.diferenca)}
        </Typography>
      )}
    </>
  );
}

function Resumo({ total, base, comparado }) {
  const periodos = [
    { nome: "Período base", datas: base, dados: total.base, cor: corBase },
    { nome: "Período comparado", datas: comparado, dados: total.comparado, cor: corComparado },
  ];
  const valores = periodos.map(({ dados }) => dados.valor == null ? null : Number(dados.valor));
  const maior = Math.max(...valores);
  const mostrarBarras = valores.every((valor) => valor != null && valor >= 0) && maior > 0;
  return (
    <Box className="comparador-resumo"
      sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "repeat(3, minmax(0, 1fr))" } }}>
      {periodos.map(({ nome, datas, dados, cor }, indice) => (
        <Box key={nome} sx={{ px: 2, py: 1.5, minWidth: 0, borderRadius: 2, bgcolor: "grey.50", borderTop: "3px solid " + cor }}>
          <Typography variant="body2" fontWeight={700}>{nome}</Typography>
          <Typography variant="caption" color="text.secondary">{legendaPeriodo(datas)}</Typography>
          <Typography component="div" variant="h6" sx={{ mt: 0.5, overflowWrap: "anywhere" }}>
            <ValorPeriodo dados={dados} />
          </Typography>
          {mostrarBarras && (
            <Box aria-hidden="true" sx={{ mt: 1, height: 5, bgcolor: "grey.200", borderRadius: 5 }}>
              <Box sx={{ width: `${valores[indice] / maior * 100}%`, height: "100%", bgcolor: cor, borderRadius: 5 }} />
            </Box>
          )}
        </Box>
      ))}
      <Box sx={{ px: 2, py: 1.5, borderRadius: 2, bgcolor: "grey.50", borderTop: "3px solid #a1adbe" }}>
        <Typography variant="body2" fontWeight={700} sx={{ mb: 1 }}>Variação em relação à base</Typography>
        <Variacao dados={total} detalhada />
      </Box>
    </Box>
  );
}

const colunas = [
  { id: "nome", titulo: "Departamento", valor: (item) => item.nome },
  { id: "base", titulo: "Período base", valor: (item) => item.base.valor },
  { id: "comparado", titulo: "Período comparado", valor: (item) => item.comparado.valor },
  { id: "variacao", titulo: "Variação", valor: (item) => item.variacao },
];

function TabelaComparacao({ registros, porProduto = false }) {
  const [ordem, setOrdem] = useState({ campo: "nome", direcao: "asc" });
  const coluna = colunas.find(({ id }) => ordem.campo === id);
  const linhas = [...registros].sort((a, b) => {
    const primeiro = coluna.valor(a);
    const segundo = coluna.valor(b);
    if (primeiro == null || segundo == null) return Number(primeiro == null) - Number(segundo == null);
    const comparacao = ordem.campo === "nome" ? ordenarNome(primeiro, segundo) : Number(primeiro) - Number(segundo);
    return (ordem.direcao === "asc" ? comparacao : -comparacao) || ordenarNome(a.nome, b.nome);
  });
  return (
    <TableContainer component={Paper} variant="outlined" className="comparador-tabela" sx={{ mt: 2, borderRadius: 2 }}>
      <Table size="small" aria-label={porProduto ? "Comparação por produto da promoção" : "Comparação por departamento"} sx={{ minWidth: 585 }}>
        <TableHead sx={{ bgcolor: "grey.50" }}>
          <TableRow>
            {colunas.map(({ id, titulo }) => (
              <TableCell key={id} align={id === "nome" ? "left" : "right"} sortDirection={ordem.campo === id && ordem.direcao}>
                <TableSortLabel active={ordem.campo === id} direction={ordem.campo === id ? ordem.direcao : "desc"}
                  onClick={() => setOrdem({ campo: id, direcao: ordem.campo === id && ordem.direcao === "desc" ? "asc" : "desc" })}>
                  {porProduto && id === "nome" ? "Produto" : titulo}
                </TableSortLabel>
              </TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {linhas.map((linha) => (
            <TableRow key={linha.id ?? "sem-departamento"} hover>
              <TableCell component="th" scope="row">
                {linha.nome}
                {porProduto && <Typography display="block" variant="caption" color="text.secondary">Cód. {linha.id}</Typography>}
              </TableCell>
              <TableCell align="right" sx={{ whiteSpace: "nowrap" }}><ValorPeriodo dados={linha.base} /></TableCell>
              <TableCell align="right" sx={{ whiteSpace: "nowrap" }}><ValorPeriodo dados={linha.comparado} /></TableCell>
              <TableCell align="right" sx={{ whiteSpace: "nowrap" }}><Variacao dados={linha} /></TableCell>
            </TableRow>
          ))}
          {!linhas.length && <TableRow><TableCell colSpan={4}>Nenhum movimento nos períodos selecionados.</TableCell></TableRow>}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export default function Comparador() {
  const [lojaAtual, setLojaAtual] = useState(() => JSON.parse(localStorage.getItem("lojaSelecionada")));
  const [lojas, setLojas] = useState(null);
  const [formulario, setFormulario] = useState(() => ({
    modo: "mes", tipo: "vendas", ...periodosIniciais("mes"), escopo: lojaAtual ? "atual" : "todas", lojas: [],
    promocao: false, produtos: [],
  }));
  const [filtros, setFiltros] = useState(formulario);
  const [visao, setVisao] = useState("total");
  const [retorno, setRetorno] = useState(null);
  const lojaId = filtros.escopo === "atual" ? lojaAtual?.id : undefined;

  useEffect(() => {
    function atualizar(evento) { setLojaAtual(evento.detail); }
    window.addEventListener("lojaSelecionadaAlterada", atualizar);
    return () => window.removeEventListener("lojaSelecionadaAlterada", atualizar);
  }, []);

  useEffect(() => {
    let ativa = true;
    buscarLojas({ incluirInativas: true })
      .then((dados) => { if (ativa) setLojas(dados); })
      .catch(() => { if (ativa) setLojas(false); });
    return () => { ativa = false; };
  }, []);

  const consulta = useMemo(() => {
    const base = intervaloDoPeriodo(filtros.modo, filtros.base);
    const comparado = intervaloDoPeriodo(filtros.modo, filtros.comparado);
    if (filtros.escopo === "atual" && !lojaId) return null;
    const recorte = {
      tipo: filtros.tipo, base_inicio: base.inicio, base_fim: base.fim,
      comparado_inicio: comparado.inicio, comparado_fim: comparado.fim,
    };
    const ids = lojaId ? [lojaId] : filtros.escopo === "selecionadas" ? filtros.lojas.map((loja) => loja.id) : [];
    if (filtros.promocao) {
      return { base, comparado, corpo: { ...recorte, loja_ids: ids, produto_codigos: filtros.produtos.map((produto) => produto.codigo) } };
    }
    const parametros = new URLSearchParams(recorte);
    for (const id of ids) parametros.append("loja_ids", id);
    return { base, comparado, parametros };
  }, [filtros, lojaId]);

  useEffect(() => {
    if (!consulta) return;
    const controle = new AbortController();
    const requisicao = consulta.corpo
      ? api.post("/comparador/promocao", consulta.corpo, { signal: controle.signal })
      : api.get("/comparador", { params: consulta.parametros, signal: controle.signal });
    requisicao.then(({ data }) => {
      if (!controle.signal.aborted) setRetorno({ consulta, dados: data });
    }).catch((erro) => {
      if (controle.signal.aborted) return;
      const detalhe = erro.response?.data?.detail;
      setRetorno({ consulta, erro: typeof detalhe === "string" ? detalhe : "Não foi possível carregar a comparação." });
    });
    return () => controle.abort();
  }, [consulta]);

  const resultado = retorno?.consulta === consulta ? retorno : null;
  const lojasDoRelatorio = filtros.escopo === "todas" ? "Todas as lojas"
    : filtros.escopo === "atual" && lojaAtual ? nomeLoja(lojaAtual)
      : filtros.lojas.map(nomeLoja).join(" / ");
  const baseValida = intervaloDoPeriodo(formulario.modo, formulario.base);
  const comparadoValido = intervaloDoPeriodo(formulario.modo, formulario.comparado);
  const semLojas = formulario.escopo === "selecionadas" && !formulario.lojas.length;
  const podeComparar = baseValida && comparadoValido && !semLojas && (formulario.escopo !== "atual" || lojaAtual)
    && (!formulario.promocao || formulario.produtos.length > 0);

  function mudar(campo, valor) {
    setFormulario((anterior) => ({ ...anterior, [campo]: valor }));
  }

  return (
    <Stack className="comparador-pagina" spacing={2.5} sx={{ maxWidth: 1400, mx: "auto" }}>
      <Paper component="form" variant="outlined" className="comparador-nao-imprimir" sx={{ p: { xs: 1.5, sm: 2.5 }, borderRadius: 3 }}
        onSubmit={(evento) => {
          evento.preventDefault();
          if (podeComparar) {
            setFiltros({ ...formulario });
            if (formulario.promocao && !filtros.promocao) setVisao("produtos");
            if (!formulario.promocao && visao === "produtos") setVisao("total");
          }
        }}>
        <Stack spacing={2}>
          <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "repeat(3, minmax(0, 1fr))" } }}>
            <TextField label="O que comparar" select size="small" value={formulario.tipo} onChange={(e) => mudar("tipo", e.target.value)}>
              {Object.entries(rotulos).map(([tipo, { seletor }]) => <MenuItem key={tipo} value={tipo}>{seletor}</MenuItem>)}
            </TextField>
            <TextField label="Períodos por" select size="small" value={formulario.modo}
              onChange={(e) => {
                const modo = e.target.value;
                setFormulario((anterior) => ({ ...anterior, modo, ...periodosIniciais(modo) }));
              }}>
              <MenuItem value="dia">Dia</MenuItem>
              <MenuItem value="mes">Mês</MenuItem>
              <MenuItem value="ano">Ano</MenuItem>
              <MenuItem value="personalizado">Datas personalizadas</MenuItem>
            </TextField>
            <TextField label="Lojas" select size="small" value={formulario.escopo} onChange={(e) => mudar("escopo", e.target.value)}>
              <MenuItem value="atual" disabled={!lojaAtual}>{lojaAtual ? nomeLoja(lojaAtual) : "Loja do menu lateral"}</MenuItem>
              <MenuItem value="todas">Todas as lojas</MenuItem>
              <MenuItem value="selecionadas" disabled={lojas === false}>Selecionar lojas</MenuItem>
            </TextField>
          </Box>
          {formulario.escopo === "selecionadas" && (
            <Autocomplete multiple disableCloseOnSelect size="small" options={lojas || []} value={formulario.lojas} loading={lojas == null}
              getOptionLabel={nomeLoja} getOptionKey={(loja) => loja.id} isOptionEqualToValue={(a, b) => a.id === b.id}
              onChange={(_, selecionadas) => mudar("lojas", selecionadas)} loadingText="Carregando lojas…" noOptionsText="Nenhuma loja encontrada"
              renderInput={(params) => <TextField {...params} label="Lojas selecionadas" error={semLojas}
                helperText={semLojas ? "Escolha pelo menos uma loja." : undefined} />} />
          )}
          {lojas === false && <Alert severity="warning">Não foi possível carregar a lista de lojas para seleção múltipla.</Alert>}
          <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "repeat(2, minmax(0, 1fr))" } }}>
            <EntradaPeriodo rotulo="Período base" modo={formulario.modo} valor={formulario.base} onChange={(valor) => mudar("base", valor)} />
            <EntradaPeriodo rotulo="Período comparado" modo={formulario.modo} valor={formulario.comparado}
              onChange={(valor) => mudar("comparado", valor)} />
          </Box>
          {(!baseValida || !comparadoValido) && <Typography variant="body2" color="error.main">Preencha duas datas ou intervalos válidos.</Typography>}
          <BlocoPromocao ativo={formulario.promocao} produtos={formulario.produtos}
            onAtivar={(valor) => mudar("promocao", valor)} onProdutos={(valor) => mudar("produtos", valor)} />
          <Box>
            <Button type="submit" variant="contained" startIcon={<QueryStatsRoundedIcon />}
              disabled={!podeComparar}>
              Comparar
            </Button>
          </Box>
        </Stack>
      </Paper>

      <Paper component="section" variant="outlined" className="comparador-resultado" sx={{ p: { xs: 1.5, sm: 2.5 }, borderRadius: 3 }}
        aria-label="Resultado da comparação" aria-busy={Boolean(consulta && !resultado)}>
        {resultado?.dados && (
          <Box component="header" className="comparador-so-impressao">
            <Typography component="div" variant="overline" color="text.secondary">Compra360 · Comparador</Typography>
            <Typography variant="body2">{lojasDoRelatorio}</Typography>
          </Box>
        )}
        <Stack direction={{ xs: "column", sm: "row" }} className="comparador-titulo"
          sx={{ gap: 1, alignItems: { xs: "flex-start", sm: "center" }, justifyContent: "space-between" }}>
          <Box>
            <Typography component="h2" variant="h6">
              {filtros.promocao && "Promoção · "}{rotulos[filtros.tipo].total}
            </Typography>
            {filtros.promocao && <Typography variant="body2" color="text.secondary">
              {filtros.produtos.length} {filtros.produtos.length === 1 ? "produto da promoção" : "produtos da promoção"}
            </Typography>}
          </Box>
          {resultado?.dados && (
            <Button className="comparador-nao-imprimir" size="small" variant="outlined"
              startIcon={<PrintOutlinedIcon />} onClick={() => window.print()}>
              Imprimir relatório
            </Button>
          )}
        </Stack>
        <Tabs className="comparador-nao-imprimir" value={visao} onChange={(_, aba) => setVisao(aba)}
          aria-label="Detalhamento da comparação" variant="scrollable" allowScrollButtonsMobile sx={{ mb: 2 }}>
          <Tab value="total" label="Total" id="comparador-total" aria-controls="comparador-resultados" />
          {filtros.promocao && <Tab value="produtos" label="Por produto" id="comparador-produtos" aria-controls="comparador-resultados" />}
          <Tab value="departamentos" label="Por departamento" id="comparador-departamentos" aria-controls="comparador-resultados" />
        </Tabs>
        <Box role="tabpanel" id="comparador-resultados" aria-labelledby={`comparador-${visao}`}>
          {!consulta && <Alert severity="info">Escolha as lojas da comparação.</Alert>}
          {consulta && !resultado && <LinearProgress aria-label="Calculando comparação" />}
          {resultado?.erro && <Alert severity="error" action={<Button color="inherit" onClick={() => setFiltros({ ...filtros })}>Tentar novamente</Button>}>{resultado.erro}</Alert>}
          {resultado?.dados && (
            <>
              <Resumo total={resultado.dados.total} base={consulta.base} comparado={consulta.comparado} />
              {filtros.modo === "personalizado" && diasNoPeriodo(consulta.base) !== diasNoPeriodo(consulta.comparado) && (
                <Typography variant="body2" color="text.secondary" sx={{ mt: 1.5 }}>
                  Os períodos têm durações diferentes ({diasNoPeriodo(consulta.base)} e {diasNoPeriodo(consulta.comparado)} dias).
                  A comparação usa os totais de cada intervalo.
                </Typography>
              )}
              {visao === "departamentos" && <TabelaComparacao key="departamentos" registros={resultado.dados.departamentos} />}
              {visao === "produtos" && <TabelaComparacao key="produtos" registros={resultado.dados.produtos} porProduto />}
            </>
          )}
        </Box>
      </Paper>
    </Stack>
  );
}
