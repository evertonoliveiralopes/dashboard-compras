import { useEffect, useRef, useState } from "react";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Checkbox, Chip,
  FormControlLabel, LinearProgress, MenuItem, Paper, Stack, TextField, Typography,
} from "@mui/material";
import UploadFileOutlinedIcon from "@mui/icons-material/UploadFileOutlined";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import {
  analisarImportacao, confirmarImportacao, mensagemImportacao,
} from "../../services/importacaoService";

const hoje = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Sao_Paulo" }).format(new Date());
const numero = new Intl.NumberFormat("pt-BR");

export function Rejeicoes({ resumo }) {
  if (!resumo?.rejeitadas?.length) return null;
  return (
    <Accordion disableGutters elevation={0} variant="outlined">
      <AccordionSummary expandIcon={<ExpandMoreIcon />}>{numero.format(resumo.erros)} linhas rejeitadas</AccordionSummary>
      <AccordionDetails sx={{ maxHeight: 280, overflow: "auto" }}>
        {resumo.erros > resumo.rejeitadas.length && (
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Exibindo as primeiras {resumo.rejeitadas.length} ocorrências.
          </Typography>
        )}
        {resumo.rejeitadas.map(({ linha, codigo, motivo }) => (
          <Typography key={linha} variant="body2">Linha {linha}{codigo ? ` · ${codigo}` : ""} — {motivo}</Typography>
        ))}
      </AccordionDetails>
    </Accordion>
  );
}

function ResumoArquivo({ resumo, campos }) {
  return (
    <Stack spacing={1.25}>
      <Stack direction="row" flexWrap="wrap" gap={1}>
        <Chip size="small" label={`${numero.format(resumo.registros)} linhas`} />
        <Chip size="small" label={`${numero.format(resumo.inseridos)} novos`} />
        <Chip size="small" label={`${numero.format(resumo.atualizados)} atualizados`} />
        <Chip size="small" label={`${numero.format(resumo.sem_alteracao)} sem alteração`} />
      </Stack>
      {Object.keys(resumo.campos).length > 0 && (
        <Typography variant="body2" color="text.secondary">
          {Object.entries(resumo.campos).map(([campo, total]) => `${campos[campo] || campo} (${numero.format(total)})`).join(" · ")}
        </Typography>
      )}
      {!!resumo.amostra?.length && (
        <Accordion disableGutters elevation={0} variant="outlined">
          <AccordionSummary expandIcon={<ExpandMoreIcon />}>Amostra das alterações</AccordionSummary>
          <AccordionDetails>
            {resumo.amostra.map(({ linha, codigo, descricao, campos: mudancas }) => (
              <Box key={linha} sx={{ mb: 1 }}>
                <Typography fontWeight={600} variant="body2">{codigo} · {descricao}</Typography>
                {Object.entries(mudancas).map(([campo, { antes, depois }]) => (
                  <Typography key={campo} variant="body2" sx={{ overflowWrap: "anywhere" }}>
                    {campos[campo] || campo} · {antes ?? "sem valor"} → {depois}
                  </Typography>
                ))}
              </Box>
            ))}
          </AccordionDetails>
        </Accordion>
      )}
      <Rejeicoes resumo={resumo} />
    </Stack>
  );
}

function ArquivoImportacao({ arquivo, lojaInicial, lojas, onRemover, onImportado }) {
  const [loja, setLoja] = useState(lojaInicial || "");
  const [referencia, setReferencia] = useState("");
  const [mapa, setMapa] = useState(null);
  const [analise, setAnalise] = useState(null);
  const [valida, setValida] = useState(false);
  const [ocupado, setOcupado] = useState("analisando");
  const [erro, setErro] = useState("");
  const [resultado, setResultado] = useState(null);
  const [memorizar, setMemorizar] = useState(false);

  useEffect(() => {
    const controle = new AbortController();
    analisarImportacao(arquivo, { loja_id: lojaInicial || null }, controle.signal).then((dados) => {
      if (controle.signal.aborted) return;
      setAnalise(dados);
      setMapa(dados.mapa ?? null);
      setValida(true);
    }).catch((falha) => {
      if (!controle.signal.aborted) setErro(mensagemImportacao(falha, "Não foi possível ler o arquivo."));
    }).finally(() => { if (!controle.signal.aborted) setOcupado(""); });
    return () => controle.abort();
  }, [arquivo, lojaInicial]);

  const precisaData = mapa && ("estoque_atual" in mapa || "estoque_trocas" in mapa) && !("referencia" in mapa);
  const resumo = resultado || (valida && analise?.resumo);
  const podeConfirmar = valida && analise?.ticket && !ocupado;
  const temLojaArquivo = mapa?.loja != null;

  function mudarCampo(campo, indice) {
    const novo = { ...mapa };
    if (indice === "") delete novo[campo];
    else novo[campo] = Number(indice);
    setMapa(novo);
    setValida(false);
  }

  async function revisar() {
    setOcupado("analisando");
    setErro("");
    setValida(false);
    try {
      const dados = await analisarImportacao(arquivo, { loja_id: loja || null, referencia: referencia || null, mapa });
      setAnalise(dados);
      if (dados.mapa) setMapa(dados.mapa);
      setValida(true);
    } catch (falha) {
      setErro(mensagemImportacao(falha, "Não foi possível gerar a prévia."));
    } finally {
      setOcupado("");
    }
  }

  async function confirmar() {
    setOcupado("importando");
    setErro("");
    try {
      setResultado(await confirmarImportacao(arquivo, analise.ticket, memorizar));
      onImportado();
    } catch (falha) {
      setValida(false);
      setErro(mensagemImportacao(falha, "A importação não pôde ser concluída. Revise a prévia antes de tentar novamente."));
    } finally {
      setOcupado("");
    }
  }

  return (
    <Paper variant="outlined" sx={{ p: { xs: 1.5, sm: 2.5 }, borderRadius: 2 }}>
      <Stack spacing={1.5}>
        <Stack direction="row" gap={1} justifyContent="space-between" alignItems="flex-start">
          <Typography fontWeight={700} sx={{ overflowWrap: "anywhere" }}>{arquivo.name}</Typography>
          <Button size="small" disabled={ocupado === "importando"} onClick={onRemover}>Remover</Button>
        </Stack>
        {ocupado && <LinearProgress aria-label={ocupado === "importando" ? "Importando" : "Analisando arquivo"} />}
        {erro && <Alert severity="error">{erro}</Alert>}
        {resultado && (
          <Alert severity={resultado.erros ? "warning" : "success"}>
            {resultado.erros ? "Importação concluída com linhas rejeitadas." : "Importação concluída."}
          </Alert>
        )}
        {resumo && <ResumoArquivo resumo={resumo} campos={analise.campos_disponiveis} />}
        {analise?.colunas && !resultado && (
          <>
            <Stack direction={{ xs: "column", sm: "row" }} gap={1.5}>
              <TextField select size="small" label="Loja de destino" value={loja} sx={{ minWidth: 210 }} disabled={Boolean(ocupado)}
                onChange={(e) => { setLoja(e.target.value); setValida(false); }}>
                <MenuItem value="">Selecione</MenuItem>
                {loja && !lojas.some((item) => item.id === loja) && <MenuItem value={loja} disabled>Loja do menu lateral</MenuItem>}
                {lojas.map((item) => <MenuItem key={item.id} value={item.id}>{item.nome} · {item.unidade}</MenuItem>)}
              </TextField>
              {precisaData && <TextField size="small" label="Data da posição de estoque" type="date" value={referencia}
                disabled={Boolean(ocupado)} slotProps={{ inputLabel: { shrink: true }, htmlInput: { max: hoje() } }}
                onChange={(e) => { setReferencia(e.target.value); setValida(false); }} />}
            </Stack>
            {!temLojaArquivo && <Typography variant="body2" color="text.secondary">
              Confirme a loja de destino. O arquivo não informa uma loja reconhecida.
            </Typography>}
            {valida && analise.pendencia && <Alert severity="info">{analise.pendencia}</Alert>}
            {valida && analise.resumo && !analise.ticket && <Alert severity="info">A prévia não tem alterações elegíveis para importar.</Alert>}
            <Accordion disableGutters elevation={0} variant="outlined">
              <AccordionSummary expandIcon={<ExpandMoreIcon />}>Colunas reconhecidas e mapeamento</AccordionSummary>
              <AccordionDetails>
                {analise.ambiguas?.length > 0 && <Alert severity="warning" sx={{ mb: 1.5 }}>
                  Confira as colunas ambíguas · {analise.ambiguas.join(", ")}.
                </Alert>}
                <Box sx={{ display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", sm: "repeat(2, minmax(0, 1fr))" } }}>
                  {Object.entries(analise.campos_disponiveis).map(([campo, rotulo]) => (
                    <TextField select label={rotulo} key={campo} size="small" value={mapa?.[campo] ?? ""}
                      disabled={Boolean(ocupado) || (campo === "loja" && analise.loja_automatica)
                        || (campo === "referencia" && analise.referencia_automatica)}
                      onChange={(e) => mudarCampo(campo, e.target.value)}>
                      <MenuItem value="">Ignorar coluna</MenuItem>
                      {analise.colunas.map((coluna, i) => coluna && <MenuItem key={i} value={i}>{coluna} (coluna {i + 1})</MenuItem>)}
                    </TextField>
                  ))}
                </Box>
                <FormControlLabel sx={{ mt: 1 }} control={<Checkbox checked={memorizar} disabled={Boolean(ocupado)}
                  onChange={(_, marcado) => setMemorizar(marcado)} />} label="Salvar este mapeamento para arquivos com as mesmas colunas" />
              </AccordionDetails>
            </Accordion>
            <Stack direction="row" gap={1} flexWrap="wrap">
              <Button variant={podeConfirmar ? "outlined" : "contained"} onClick={revisar}
                disabled={Boolean(ocupado) || !loja || Boolean(precisaData && !referencia)}>Gerar prévia</Button>
              <Button variant="contained" onClick={confirmar} disabled={!podeConfirmar}>Confirmar importação</Button>
            </Stack>
          </>
        )}
      </Stack>
    </Paper>
  );
}

export default function ImportacaoInteligente({ lojaSelecionada, lojas, onImportado }) {
  const [arquivos, setArquivos] = useState([]);
  const [sobre, setSobre] = useState(false);
  const proximo = useRef(0);

  function adicionar(selecao) {
    const lote = Array.from(selecao, (arquivo) => ({ arquivo, id: ++proximo.current, lojaInicial: lojaSelecionada?.id }));
    setArquivos((atuais) => [...atuais, ...lote]);
  }

  return (
    <Stack spacing={2}>
      <Paper variant="outlined" onDragOver={(e) => { e.preventDefault(); setSobre(true); }}
        onDragLeave={() => setSobre(false)}
        onDrop={(e) => { e.preventDefault(); setSobre(false); adicionar(e.dataTransfer.files); }}
        sx={{ p: { xs: 2.5, sm: 4 }, textAlign: "center", borderStyle: "dashed", borderRadius: 3,
          bgcolor: sobre ? "#e8f2ff" : "#f8faff" }}>
        <UploadFileOutlinedIcon color="primary" sx={{ fontSize: 34 }} />
        <Typography component="h2" variant="h6">Envie relatórios do Arius</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5, mb: 2 }}>
          Arraste um ou mais arquivos CSV ou XLSX de Produtos e Estoque. Confira a prévia antes de gravar.
        </Typography>
        <Button variant="contained" component="label" tabIndex={0}>
          Selecionar arquivos
          <input hidden type="file" accept=".csv,.xlsx" multiple onChange={(e) => { adicionar(e.target.files); e.target.value = ""; }} />
        </Button>
      </Paper>
      {arquivos.map(({ arquivo, id, lojaInicial }) => <ArquivoImportacao key={id} arquivo={arquivo} lojaInicial={lojaInicial}
        lojas={lojas} onImportado={onImportado} onRemover={() => setArquivos((atuais) => atuais.filter((item) => item.id !== id))} />)}
    </Stack>
  );
}
