import { useCallback, useEffect, useState } from "react";
import {
  Alert, Autocomplete, Box, Button, Checkbox, Chip, Dialog, DialogActions, DialogContent,
  DialogTitle, Divider, FormControlLabel, MenuItem, Paper, Stack, TextField, Typography,
} from "@mui/material";
import api from "../../services/api";

const base = "/recebimento";
const titulos = { fiscal: "Análise de notas", comprador: "Minhas aprovações", notas: "Recebimento da loja" };
const acoes = {
  liberar: "Liberar com orientação", aguardar: "Aguardar correção", recusar: "Autorizar recusa total",
  executar: "Registrar execução", reabrir: "Solicitar revisão", entrada: "Confirmar entrada no Arius",
  recusa: "Confirmar recusa total", vincular: "Vincular produto", reatribuir: "Alterar comprador",
};
const linhaNova = () => ({ produto: null, novo: false, descricao: "", identificacao: "", comprador_id: "", divergencia: "" });
const falha = e => typeof e.response?.data?.detail === "string" ? e.response.data.detail : "Confira os dados e tente novamente.";

function Busca({ tipo, label, value, onChange }) {
  const [q, setQ] = useState("");
  const [opcoes, setOpcoes] = useState([]);
  const [erro, setErro] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setOpcoes([]);
    setErro("");
    const timer = setTimeout(async () => {
      if (!q.trim()) return;
      try {
        const r = await api.get(base + "/buscar/" + tipo, { params: { q }, signal: controller.signal });
        if (!controller.signal.aborted) setOpcoes(r.data);
      } catch (e) { if (!controller.signal.aborted) setErro(falha(e)); }
    }, 200);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [tipo, q]);
  return <Autocomplete options={opcoes} value={value} filterOptions={x => x}
    onInputChange={(_, v) => setQ(v)} onChange={(_, v) => onChange(v)}
    getOptionLabel={o => o.nome} isOptionEqualToValue={(a,b) => a.id === b.id}
    noOptionsText={q ? "Nenhum resultado" : "Digite para pesquisar"}
    renderInput={p => <TextField {...p} label={label} required error={Boolean(erro)} helperText={erro} />} />;
}

function Seletor({ label, value, opcoes, mudar }) {
  return <TextField select label={label} value={value} required onChange={e => mudar(e.target.value)}>
    {opcoes.map(o => <MenuItem key={o.id} value={o.id}>{o.nome}</MenuItem>)}
  </TextField>;
}

function NovaNota({ opcoes, fechar, atualizar }) {
  const [nota, setNota] = useState({ numero: "", serie: "", pedido: "", loja_id: "", fornecedor: null });
  const [itens, setItens] = useState([linhaNova()]);
  const [erro, setErro] = useState("");
  const [salvando, salvar] = useState(false);
  const campo = (k,v) => setNota(n => ({...n, [k]:v}));
  const item = (i,k,v) => setItens(xs => xs.map((x,j) => i === j ? {...x,[k]:v} : x));
  async function enviar(e) {
    e.preventDefault();
    if (!nota.fornecedor || itens.some(x => !x.novo && !x.produto)) {
      setErro("Selecione o fornecedor e os produtos nos resultados da busca."); return;
    }
    salvar(true);
    try {
      await api.post(base, {...nota, fornecedor_id: nota.fornecedor.id,
        itens: itens.map(x => ({produto_id: x.novo ? null : x.produto.id, comprador_id: x.comprador_id,
          descricao: x.descricao, identificacao: x.identificacao, divergencia: x.divergencia}))});
      fechar(); atualizar();
    } catch(e) { setErro(falha(e)); } finally { salvar(false); }
  }
  return <Dialog open fullWidth maxWidth="sm" onClose={salvando ? undefined : fechar}>
    <Box component="form" onSubmit={enviar}><DialogTitle>Registrar divergências</DialogTitle>
    <DialogContent dividers><Stack spacing={2}>
      {erro && <Alert severity="error">{erro}</Alert>}
      <Seletor label="Loja" value={nota.loja_id} mudar={v => campo("loja_id",v)} opcoes={opcoes.lojas}/>
      <Busca tipo="fornecedores" label="Fornecedor · nome, código ou CNPJ" value={nota.fornecedor} onChange={v => campo("fornecedor",v)}/>
      <Stack direction="row" spacing={1}>{[["numero","Número da NF"],["serie","Série"],["pedido","Pedido"]].map(([k,label]) =>
        <TextField key={k} label={label} required={k === "numero"} value={nota[k]} onChange={e => campo(k,e.target.value)}/>)}</Stack>
      {itens.map((x,i) => <Stack key={i} spacing={1.5}><Divider>Divergência {i+1}</Divider>
        <FormControlLabel label="Produto não cadastrado" control={<Checkbox checked={x.novo} onChange={e => item(i,"novo",e.target.checked)}/>}/>
        {x.novo ? <><TextField required label="Descrição na nota fiscal" value={x.descricao} onChange={e => item(i,"descricao",e.target.value)}/>
          <TextField label="Código, EAN ou embalagem (opcional)" value={x.identificacao} onChange={e => item(i,"identificacao",e.target.value)}/></> :
          <Busca label="Produto · código ou descrição" tipo="produtos" value={x.produto} onChange={v => item(i,"produto",v)}/>}
        <TextField multiline required label="Diferença entre pedido e NF" value={x.divergencia} onChange={e => item(i,"divergencia",e.target.value)}/>
        <Seletor label="Comprador responsável" opcoes={opcoes.compradores} value={x.comprador_id} mudar={v => item(i,"comprador_id",v)}/>
        {itens.length > 1 && <Button onClick={() => setItens(itens.filter((_,j) => j !== i))}>Remover item</Button>}
      </Stack>)}
      <Button onClick={() => setItens([...itens,linhaNova()])}>Adicionar divergência</Button>
    </Stack></DialogContent><DialogActions><Button disabled={salvando} onClick={fechar}>Cancelar</Button>
      <Button type="submit" disabled={salvando} variant="contained">Enviar aos compradores</Button></DialogActions></Box>
  </Dialog>;
}

function DialogoAcao({ alvo, opcoes, fechar, atualizar }) {
  const [texto, setTexto] = useState("");
  const [produto, setProduto] = useState(null);
  const [comprador, setComprador] = useState("");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const {nota, item, tipo} = alvo;
  const observacao = !["entrada","recusa","vincular","reatribuir"].includes(tipo);
  async function confirmar(e) {
    e.preventDefault();
    setOcupado(true);
    try {
      await api.post(base + "/" + nota.id + "/acoes", {tipo, versao:nota.versao, item:item?.indice, texto,
        produto_id:produto?.id, comprador_id:comprador || null});
      fechar(); atualizar();
    } catch(e) { setErro(falha(e)); atualizar(); } finally { setOcupado(false); }
  }
  return <Dialog open fullWidth onClose={ocupado ? undefined : fechar}><Box component="form" onSubmit={confirmar}>
    <DialogTitle>{acoes[tipo]}</DialogTitle><DialogContent dividers><Stack spacing={2}>
      <Typography>NF {nota.numero} · {nota.loja} · {nota.fornecedor}</Typography>
      {item && <Typography>{item.descricao}</Typography>}
      {tipo === "recusar" && <Alert severity="warning">A autorização abrange toda a nota fiscal.</Alert>}
      {erro && <Alert severity="error">{erro}</Alert>}
      {observacao && <TextField required multiline minRows={2} label={tipo === "executar" ? "O que foi feito na entrega?" : "Orientação ou motivo"} value={texto} onChange={e => setTexto(e.target.value)}/>}
      {tipo === "vincular" && <Busca tipo="produtos" label="Produto definitivo" value={produto} onChange={setProduto}/>}
      {tipo === "reatribuir" && <Seletor label="Comprador" opcoes={opcoes.compradores} value={comprador} mudar={setComprador}/>}
    </Stack></DialogContent><DialogActions><Button disabled={ocupado} onClick={fechar}>Cancelar</Button>
      <Button variant="contained" type="submit" disabled={ocupado || (tipo === "vincular" && !produto)}>Confirmar</Button></DialogActions></Box></Dialog>;
}

export default function Recebimento() {
  const [opcoes, setOpcoes] = useState(null);
  const [notas, setNotas] = useState([]);
  const [historico, setHistorico] = useState(false);
  const [erro, setErro] = useState("");
  const [novo, setNovo] = useState(false);
  const [alvo, setAlvo] = useState(null);
  const [ciclo, setCiclo] = useState(0);
  const atualizar = useCallback(() => setCiclo(n => n + 1), []);
  useEffect(() => {
    const controller = new AbortController();
    async function carregar() {
      try {
        const cfg = {signal:controller.signal};
        const [o,n] = await Promise.all([api.get(base + "/opcoes",cfg),api.get(base,{...cfg,params:{historico}})]);
        if (!controller.signal.aborted) { setOpcoes(o.data); setNotas(n.data); setErro(""); }
      } catch(e) { if (!controller.signal.aborted) setErro(falha(e)); }
    }
    carregar();
    const timer = setInterval(carregar,15000);
    return () => { clearInterval(timer); controller.abort(); };
  }, [historico,ciclo]);
  const funcao = opcoes?.funcao;
  function botao(nota,item,tipo) {
    return <Button key={tipo} size="small" onClick={() => setAlvo({nota,item,tipo})}>{acoes[tipo]}</Button>;
  }
  return <Stack spacing={2}>
    <Stack direction="row" flexWrap="wrap" alignItems="center" gap={2}>
      <Typography variant="h5">{titulos[funcao] || "Recebimento"} {funcao === "notas" && opcoes.lojas[0]?.nome}</Typography>
      {funcao === "fiscal" && <Button variant="contained" onClick={() => setNovo(true)}>Registrar divergências</Button>}
      <Button variant="outlined" onClick={() => {setNotas([]); setHistorico(!historico);}}>{historico ? "Ver painel ativo" : "Ver histórico"}</Button>
    </Stack>
    {erro && <Alert severity="error">{erro}</Alert>}
    {historico && <Typography variant="h6">Histórico de notas encerradas</Typography>}
    {!erro && opcoes && !notas.length && <Alert severity="info">{historico ? "Nenhuma nota encerrada." : "Nenhuma nota em aberto."}</Alert>}
    {notas.map(n => <Paper key={n.id} variant="outlined" sx={{p:2.5}}><Stack spacing={1.5}>
      <Typography variant="h6">NF {n.numero}{n.serie && " / " + n.serie} · {n.fornecedor}</Typography>
      <Typography>{n.loja}{n.pedido && " · Pedido " + n.pedido}</Typography>
      <Chip sx={{alignSelf:"start"}} label={n.situacao} color={n.situacao.includes("bloqueado") ? "warning" : "default"}/>
      {n.itens.map(i => <Stack key={i.indice} spacing={0.6}><Divider/>
        <Typography fontWeight={700}>{i.descricao} {i.novo && (i.produto_id ? "· Cadastro vinculado" : "· Produto não cadastrado")}</Typography>
        {i.identificacao && <Typography>{i.identificacao}</Typography>}
        <Typography>{i.divergencia}</Typography>
        <Typography>Comprador: {i.comprador} · {acoes[i.decisao] || "Aguardando decisão"}</Typography>
        {i.orientacao && <Typography><strong>Orientação:</strong> {i.orientacao}</Typography>}
        {i.resultado && <Typography><strong>Executado:</strong> {i.resultado}</Typography>}
        <Box>
          {funcao === "fiscal" && i.novo && !i.produto_id && botao(n,i,"vincular")}
          {funcao === "fiscal" && !historico && (!i.decisao || i.decisao === "aguardar") && botao(n,i,"reatribuir")}
          {funcao === "comprador" && !historico && !i.resultado && ["liberar","aguardar","recusar"].map(t => botao(n,i,t))}
          {funcao === "notas" && !historico && n.situacao === "Liberada para coletagem" && !i.resultado && botao(n,i,"executar")}
          {funcao === "notas" && !historico && i.decisao && botao(n,i,"reabrir")}
        </Box>
      </Stack>)}
      {funcao === "notas" && n.situacao === "Aguardando entrada" && botao(n,null,"entrada")}
      {funcao === "notas" && n.situacao === "Recusa total autorizada" && botao(n,null,"recusa")}
      <details><summary>Movimentações</summary>{n.historico.map((h,i) => <Typography variant="body2" key={i}>
        {new Date(h.data).toLocaleString("pt-BR")} · {h.pessoa} · {acoes[h.acao] || h.acao}
        {h.item != null && " · Item " + (h.item+1)} {h.texto}</Typography>)}</details>
    </Stack></Paper>)}
    {novo && <NovaNota opcoes={opcoes} fechar={() => setNovo(false)} atualizar={atualizar}/>}
    {alvo && <DialogoAcao alvo={alvo} opcoes={opcoes} fechar={() => setAlvo(null)} atualizar={atualizar}/>}
  </Stack>;
}
