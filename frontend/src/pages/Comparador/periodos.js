const fusoBrasil = new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Sao_Paulo" });
const dataBR = new Intl.DateTimeFormat("pt-BR", { timeZone: "UTC" });

function dataIso(data) {
  return data.toISOString().slice(0, 10);
}

export function periodosIniciais(modo, agora = new Date()) {
  const [ano, mes, dia] = fusoBrasil.format(agora).split("-").map(Number);
  if (modo === "ano") {
    return { base: { inicio: String(ano - 2) }, comparado: { inicio: String(ano - 1) } };
  }
  if (modo === "mes") {
    return {
      base: { inicio: dataIso(new Date(Date.UTC(ano, mes - 3, 1))).slice(0, 7) },
      comparado: { inicio: dataIso(new Date(Date.UTC(ano, mes - 2, 1))).slice(0, 7) },
    };
  }
  const ateOntem = (dias) => dataIso(new Date(Date.UTC(ano, mes - 1, dia - dias)));
  if (modo === "dia") {
    return { base: { inicio: ateOntem(2) }, comparado: { inicio: ateOntem(1) } };
  }
  return {
    base: { inicio: ateOntem(60), fim: ateOntem(31) },
    comparado: { inicio: ateOntem(30), fim: ateOntem(1) },
  };
}

function dataValida(valor) {
  return Boolean(/^[1-9]\d{3}-\d{2}-\d{2}$/.test(valor) && Number.isFinite(Date.parse(valor)) && dataIso(new Date(valor)) === valor);
}

export function intervaloDoPeriodo(modo, { inicio, fim }) {
  if (modo === "ano" && /^[1-9]\d{3}$/.test(inicio)) return { inicio: inicio + "-01-01", fim: inicio + "-12-31" };
  if (modo === "mes" && dataValida(inicio + "-01")) {
    const [ano, mes] = inicio.split("-").map(Number);
    return { inicio: inicio + "-01", fim: dataIso(new Date(Date.UTC(ano, mes, 0))) };
  }
  if (modo === "dia" && dataValida(inicio)) return { inicio, fim: inicio };
  if (modo === "personalizado" && dataValida(inicio) && dataValida(fim) && inicio <= fim) return { inicio, fim };
  return null;
}

export function legendaPeriodo({ inicio, fim }) {
  const primeiro = dataBR.format(new Date(inicio));
  return inicio === fim ? primeiro : primeiro + " a " + dataBR.format(new Date(fim));
}

export function diasNoPeriodo({ inicio, fim }) {
  return (Date.parse(fim) - Date.parse(inicio)) / 86400000 + 1;
}
