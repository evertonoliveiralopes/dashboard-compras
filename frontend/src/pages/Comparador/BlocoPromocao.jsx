import { useEffect, useState } from "react";
import { Autocomplete, FormControlLabel, Paper, Stack, Switch, TextField, Typography } from "@mui/material";

import { buscarProdutos } from "../../services/produtoService";

const limiteItens = 500;

function SeletorProdutos({ produtos, onChange }) {
  const [texto, setTexto] = useState("");
  const [resultado, setResultado] = useState(null);
  const busca = texto.trim();

  useEffect(() => {
    if (!busca) return;
    const controle = new AbortController();
    const timer = setTimeout(() => {
      buscarProdutos({ busca, limit: 25, signal: controle.signal }).then(({ items }) => {
        if (!controle.signal.aborted) setResultado({ busca, items });
      }).catch(() => {
        if (!controle.signal.aborted) setResultado({ busca, items: [], erro: true });
      });
    }, 250);
    return () => {
      clearTimeout(timer);
      controle.abort();
    };
  }, [busca]);

  const resposta = busca && resultado?.busca === busca ? resultado : null;
  return (
    <Autocomplete multiple size="small" limitTags={4} filterSelectedOptions
      options={resposta?.items ?? []} filterOptions={(opcoes) => opcoes} value={produtos}
      inputValue={texto} onInputChange={(_, valor) => setTexto(valor)} onChange={(_, selecionados) => onChange(selecionados)}
      getOptionLabel={(produto) => `${produto.codigo} — ${produto.descricao}`}
      getOptionKey={(produto) => produto.codigo} isOptionEqualToValue={(a, b) => a.codigo === b.codigo}
      getOptionDisabled={() => produtos.length >= limiteItens}
      loading={Boolean(busca && !resposta)} loadingText="Buscando produtos…"
      noOptionsText={resposta?.erro ? "Não foi possível buscar produtos." : busca ? "Nenhum produto encontrado" : "Digite um código ou uma descrição"}
      renderInput={(params) => (
        <TextField {...params} label="Produtos da promoção" placeholder="Buscar por código ou descrição"
          helperText={produtos.length >= limiteItens ? `Limite de ${limiteItens} produtos atingido.`
            : produtos.length ? `${produtos.length} ${produtos.length === 1 ? "produto selecionado" : "produtos selecionados"}`
              : "Adicione pelo menos um produto para comparar."} />
      )} />
  );
}

export default function BlocoPromocao({ ativo, produtos, onAtivar, onProdutos }) {
  return (
    <Paper component="section" aria-label="Promoção" variant="outlined"
      sx={{ p: 1.5, borderRadius: 2, bgcolor: ativo ? "#f4f8ff" : "background.paper" }}>
      <Stack spacing={ativo ? 1 : 0}>
        <Typography variant="body2" component="h2" fontWeight={700}>Promoção</Typography>
        <FormControlLabel control={<Switch size="small" checked={ativo} onChange={(_, marcado) => onAtivar(marcado)} />}
          label={<Typography variant="body2">Comparar somente os produtos da promoção</Typography>} />
        {ativo && <SeletorProdutos produtos={produtos} onChange={onProdutos} />}
      </Stack>
    </Paper>
  );
}
