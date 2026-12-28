import csv
import hashlib
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import PureWindowsPath
from zipfile import ZipFile

from openpyxl import load_workbook


CAMPOS = {
    "codigo": ("Código do produto", "codigo do produto|codigo produto|cod produto|cod prod|plu|codigo"),
    "descricao": ("Descrição", "descricao|descricao do produto|descricao produto|descritivo"),
    "departamento": ("Código do departamento", "depto|cod depto|codigo departamento|codigo do departamento"),
    "status": ("Status", "status"),
    "custo": ("Custo", "custo|custo unitario"),
    "preco_venda": ("Preço de venda", "preco venda|preco de venda"),
    "estoque_atual": ("Estoque atual", "estoque atual|saldo atual de estoque|saldo estoque|saldo em estoque|saldo de estoque|est atual saldo corrente|estoque calculado saldo na data"),
    "estoque_trocas": ("Estoque de trocas", "estoque atual troca|estoque trocas|estoque de trocas"),
    "loja": ("Código da loja", "loja|cod loja|codigo loja|codigo da loja|filial|empresa|cod empresa"),
    "referencia": ("Data do saldo", "data saldo|data do saldo|data posicao|data da posicao|data de estoque"),
}
CAMPOS_LOJA = {"custo", "preco_venda", "estoque_atual", "estoque_trocas"}
CAMPOS_ESTOQUE = {"estoque_atual", "estoque_trocas"}
CAMPOS_ALTERAVEIS = set(CAMPOS) - {"codigo", "loja", "referencia"}
MAX_ARQUIVO = 32 * 1024 * 1024
TITULOS_POSICAO_ARIUS = {
    "posicao de estoque no periodo": "periodo",
    "posicao do estoque mod2 analitico": "mod2",
}


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", texto))


def texto(valor):
    return "" if valor is None else str(valor).strip()


@dataclass
class Relatorio:
    colunas: list[str]
    linhas: list[tuple[int, list]]

    @property
    def assinatura(self):
        return hashlib.sha256(repr([normalizar(nome) for nome in self.colunas]).encode()).hexdigest()


def mapear(colunas):
    nomes = [normalizar(coluna) for coluna in colunas]
    mapeamento = {}
    ambiguas = []
    for campo, (_, sinonimos) in CAMPOS.items():
        indices = [i for i, nome in enumerate(nomes) if nome in sinonimos.split("|")]
        if campo == "codigo" and len(indices) > 1:
            especificos = [i for i in indices if nomes[i] != "codigo"]
            if len(especificos) == 1:
                indices = especificos
            elif nomes[:4] == ["codigo", "descricao", "ean", "estoque atual"]:
                indices = [0]  # Este layout Arius também repete Código para a família.
        if len(indices) == 1:
            mapeamento[campo] = indices[0]
        elif len(indices) > 1:
            ambiguas.append(CAMPOS[campo][0])
    if ("codigo" in mapeamento and nomes[mapeamento["codigo"]] == "codigo"
            and not set(mapeamento) & (CAMPOS_LOJA | {"departamento"})
            and not set(nomes) & {"descricao produto", "descricao do produto"}):
        del mapeamento["codigo"]
        ambiguas.append("Código do produto")
    if "estoque_atual" not in mapeamento and any(n in {"saldo", "estoque", "saldo atual", "estoque fisico"} for n in nomes):
        ambiguas.append("Estoque atual")
    if any(n in {"data hora", "nota fiscal", "chave nfe", "cupom", "data entrada", "data de venda"} for n in nomes):
        for campo in ("custo", "preco_venda"):
            if campo in mapeamento:
                del mapeamento[campo]
                ambiguas.append(CAMPOS[campo][0])
    return mapeamento, ambiguas


def localizar_cabecalho(linhas):
    candidatos = []
    for i, (_, linha) in enumerate(linhas[:30]):
        nomes = [texto(valor) for valor in linha]
        if sum(bool(nome) for nome in nomes) < 2:
            continue
        mapeamento, ambiguas = mapear(nomes)
        pontuacao = 3 * ("codigo" in mapeamento) + len(mapeamento) + len(ambiguas)
        if pontuacao:
            candidatos.append((pontuacao, -i))
    return -max(candidatos)[1] if candidatos else None


def cabecalho_para_mapear(linhas):
    for i, (_, linha) in enumerate(linhas[:-1]):
        nomes = [texto(valor) for valor in linha]
        if sum(bool(re.search(r"[A-Za-zÀ-ÿ]", nome)) for nome in nomes) < 2:
            continue
        if any(len(proxima) == len(linha) and any(texto(v) for v in proxima) for _, proxima in linhas[i + 1:]):
            return i
    return None


def colunas_posicao_arius(linha, modelo):
    nomes = [normalizar(valor) for valor in linha]
    campo_saldo = "est atual" if modelo == "mod2" else "estoque calculado"
    if nomes[:1] != ["produto"] or any(nomes.count(nome) != 1 for nome in ("descritivo", campo_saldo)):
        raise ValueError("Cabeçalho da posição de estoque do Arius inválido.")
    indices = [0, nomes.index("descritivo"), nomes.index(campo_saldo)]
    if modelo == "mod2":
        saldo = indices[2]
        if nomes[saldo + 1:saldo + 3] != ["preco", "custo"] or "est calc" not in nomes:
            raise ValueError("As colunas de valores atuais do Modelo 2 mudaram. Revise o arquivo.")
        indices.extend((saldo + 1, saldo + 2))
    return indices


def dados_posicao_arius(leitor, modelo):
    saldo = "Est Atual (saldo corrente)" if modelo == "mod2" else "Estoque Calculado (saldo na data)"
    cabecalho = ["Código do produto", "Descritivo", saldo]
    if modelo == "mod2":
        # As colunas da posição corrente podem ser escolhidas no mapeamento.
        cabecalho.extend(("Preço dos Valores Atuais", "Custo dos Valores Atuais"))
    cabecalho.extend(("Código da loja", "Data do saldo"))

    registros = [(0, cabecalho)]
    empresas_filtro, empresas_cabecalho, datas_filtro, datas_emissao = set(), set(), set(), set()
    indices = None
    largura = 0
    for linha in leitor:
        primeiro = texto(linha[0]) if linha else ""
        if primeiro.isascii() and primeiro.isdigit():
            if indices is None:
                continue
            if not any(texto(linha[i]) for i in indices[1:] if i < len(linha)):
                continue  # a posição no período também inclui o código do agrupamento
            if len(linha) != largura:
                registros.append((leitor.line_num, [primeiro]))
                continue
            registros.append((leitor.line_num, [linha[i] for i in indices]))
            continue

        preenchidos = [texto(valor) for valor in linha if texto(valor)]
        if primeiro.casefold() == "produto":
            indices = colunas_posicao_arius(linha, modelo)
            largura = len(linha)
        elif primeiro.casefold() == "filtros" or primeiro.casefold().startswith("lj "):
            indices = None
        for i, celula in enumerate(preenchidos):
            if i + 1 < len(preenchidos) and celula.casefold() == "empresa:":
                identificador = preenchidos[i + 1]
                if not re.fullmatch(r"\d+", identificador):
                    raise ValueError("O código de empresa do relatório é inválido.")
                empresas_cabecalho.add(str(int(identificador)))
            elif i + 1 < len(preenchidos) and modelo == "mod2" and celula.casefold() == "data / hora:":
                datas_emissao.add(data_saldo(preenchidos[i + 1]))
            elif celula.casefold().startswith("empresa: ["):
                empresa = re.search(r"Empresa:\s*\[(\d+)\]", celula, re.I)
                data = re.search(r"Data:\s*\[([^\]]+)\]", celula, re.I)
                if not empresa or not data:
                    raise ValueError("Os filtros do Arius precisam indicar uma empresa e uma data da posição.")
                empresas_filtro.add(str(int(empresa[1])))
                datas_filtro.add(data_saldo(data[1]))

    if len(empresas_filtro) != 1 or len(empresas_filtro | empresas_cabecalho) != 1:
        raise ValueError("A posição do Arius deve conter uma única empresa.")
    datas_saldo = datas_emissao if modelo == "mod2" else datas_filtro
    if len(datas_filtro) != 1 or len(datas_saldo) != 1:
        raise ValueError("A posição do Arius deve identificar uma única data de saldo.")
    origem = [next(iter(empresas_filtro)), next(iter(datas_saldo)).isoformat()]
    for _, valores in registros[1:]:
        if len(valores) == len(cabecalho) - 2:
            valores.extend(origem)
    return registros


def csv_componentes(conteudo):
    try:
        dados = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            dados = conteudo.decode("cp1252")
        except UnicodeDecodeError:
            dados = conteudo.decode("latin1")
    candidatos = []
    for separador in (";", "\t", ","):
        leitor = csv.reader(io.StringIO(dados, newline=""), delimiter=separador, strict=True)
        amostra = []
        try:
            for _ in range(30):
                amostra.append((leitor.line_num + 1, next(leitor)))
        except StopIteration:
            pass
        except csv.Error:
            continue
        modelo = next((TITULOS_POSICAO_ARIUS[normal] for _, linha in amostra for valor in linha
                       if (normal := normalizar(valor)) in TITULOS_POSICAO_ARIUS), None)
        if modelo and any(linha and normalizar(linha[0]) == "produto" for _, linha in amostra):
            return dados_posicao_arius(csv.reader(io.StringIO(dados, newline=""), delimiter=separador, strict=True), modelo)
        if (inicio := localizar_cabecalho(amostra)) is not None:
            mapeamento, ambiguas = mapear(amostra[inicio][1])
            candidatos.append((3 * ("codigo" in mapeamento) + len(mapeamento) + len(ambiguas), inicio, separador))
        elif (inicio := cabecalho_para_mapear(amostra)) is not None:
            candidatos.append((0, inicio, separador))
    if not candidatos:
        raise ValueError("Cabeçalho não reconhecido. Exporte o CSV com os nomes das colunas.")
    _, inicio, separador = max(candidatos, key=lambda item: item[0])
    leitor = csv.reader(io.StringIO(dados, newline=""), delimiter=separador, strict=True)
    enumerado = []
    for linha in leitor:
        enumerado.append((leitor.line_num, linha))
    return enumerado[inicio:]


def ler_relatorio(nome, conteudo):
    if len(conteudo) > MAX_ARQUIVO:
        raise ValueError("O arquivo ultrapassa 32 MB. Exporte em partes pelo Arius.")
    extensao = PureWindowsPath(nome or "").suffix.lower()
    if extensao == ".csv":
        linhas = csv_componentes(conteudo)
    elif extensao == ".xlsx":
        with ZipFile(io.BytesIO(conteudo)) as pacote:
            if sum(info.file_size for info in pacote.infolist()) > 128 * 1024 * 1024:
                raise ValueError("Planilha muito grande para análise. Exporte em partes pelo Arius.")
        planilha = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
        try:
            abas = []
            for aba in planilha.worksheets:
                dados = enumerate(aba.values, 1)
                amostra = []
                for _ in range(30):
                    item = next(dados, None)
                    if item is None:
                        break
                    amostra.append(item)
                inicio = localizar_cabecalho(amostra)
                reconhecida = inicio is not None
                if not reconhecida:
                    inicio = cabecalho_para_mapear(amostra)
                if inicio is not None:
                    abas.append((reconhecida, amostra[inicio:], dados))
            abas = [aba for aba in abas if aba[0]] or abas
            if len(abas) != 1:
                raise ValueError("Envie uma planilha com uma única aba de dados reconhecível.")
            _, amostra, dados = abas[0]
            linhas = amostra + list(dados)
        finally:
            planilha.close()
    else:
        raise ValueError("Envie um relatório .csv ou .xlsx.")

    colunas = [texto(valor) for valor in linhas[0][1]]
    registros = []
    for numero, valores in linhas[1:]:
        if not any(texto(valor) for valor in valores):
            continue
        if any(normalizar(texto(valor)).startswith("quantidade de registros") for valor in valores[:2]):
            continue
        valores = list(valores)
        excedente = len(valores) - len(colunas)
        if (excedente > 0 and [normalizar(v) for v in colunas[:4]] == ["codigo", "descricao", "ean", "estoque atual"]
                and not re.fullmatch(r"[0-9]{8,14}", texto(valores[2]))
                and re.fullmatch(r"[0-9]{8,14}", texto(valores[2 + excedente]))):
            valores = valores[:1] + [";".join(map(texto, valores[1:2 + excedente]))] + valores[2 + excedente:]
        registros.append((numero, valores))
    return Relatorio(colunas, registros)


def data_saldo(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(texto(valor), formato).date()
        except ValueError:
            continue
    raise ValueError("Data do saldo inválida.")


def decimal_campo(valor, casas, virgula):
    bruto = texto(valor)
    if "," in bruto:
        if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+),\d+", bruto):
            raise ValueError("número inválido")
        bruto = bruto.replace(".", "").replace(",", ".")
    elif virgula and isinstance(valor, str) and re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+", bruto):
        bruto = bruto.replace(".", "")
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", bruto):
        raise ValueError("número inválido")
    numero = Decimal(bruto)
    if abs(numero) >= 10 ** (10 - casas) or numero != numero.quantize(Decimal(1).scaleb(-casas)):
        raise ValueError("número fora da precisão admitida")
    return numero
