import { AuthContext } from "../context/AuthContext";
import { buscarUsuarioAtual, encerrarSessao } from "../services/authService";

import { useEffect, useState, useSyncExternalStore } from "react";
import { Navigate, useLocation } from "react-router-dom";

function observarToken(notificar) {
  function verificar(evento) {
    if (evento.key === "token" || evento.key === null) notificar();
  }

  window.addEventListener("storage", verificar);
  return () => window.removeEventListener("storage", verificar);
}

function lerToken() {
  return localStorage.getItem("token");
}

export default function PrivateRoute({ children }) {
  const token = useSyncExternalStore(observarToken, lerToken);

  if (!token) {
    return <Navigate to="/" replace />;
  }

  return <SessaoVerificada key={token}>{children}</SessaoVerificada>;
}

function SessaoVerificada({ children }) {
  const { pathname } = useLocation();
  const [sessao, setSessao] = useState(null);
  const [tentativa, setTentativa] = useState(0);
  useEffect(() => {
    let ativo = true;
    buscarUsuarioAtual().then(usuario => {
      if (ativo) setSessao({ usuario });
    }).catch(erro => {
      if (ativo) setSessao({ erro: erro.response?.status || 503 });
    });
    return () => { ativo = false; };
  }, [tentativa]);
  if (!sessao) return <p role="status">Verificando acesso…</p>;
  if (sessao.erro === 401) return <Navigate to="/" replace />;
  if (sessao.erro) return <div role="alert">Não foi possível verificar seu acesso.
    <button onClick={() => setTentativa(n => n + 1)}>Tentar novamente</button>
    <button onClick={() => { encerrarSessao(); window.location.assign("/"); }}>Sair</button>
  </div>;
  const exclusivo = ["notas", "fiscal"].includes(sessao.usuario.funcao);
  if (exclusivo && pathname !== "/recebimento") return <Navigate to="/recebimento" replace />;
  return <AuthContext.Provider value={{...sessao, exclusivo}}>{children}</AuthContext.Provider>;
}
