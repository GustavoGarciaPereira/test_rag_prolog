from openai import OpenAI
from collections import deque
from dotenv import load_dotenv
from swiplserver import PrologMQI
import os

load_dotenv()


class PrologWrapper:
    """Wrapper que mantém a mesma interface do pyswip. Prolog usando swiplserver.

    Uso:
        prolog = PrologWrapper()
        prolog.consult("familia.pl")
        prolog.query("pai(maria, Pai)")   # → [{'Pai': 'joao'}]
        prolog.assertz("primo(X,Y) :- ...")
    """

    def __init__(self):
        self._mqi = PrologMQI()
        self._mqi.__enter__()                     # inicia o processo SWI-Prolog
        self._thread = self._mqi.create_thread()

    def consult(self, arquivo):
        """Carrega um arquivo Prolog."""
        self._thread.query(f"consult('{arquivo}')")

    def query(self, consulta):
        """Executa uma consulta Prolog.

        Retorna sempre uma lista de dicts (vazia se falhou), mesma interface do pyswip.
        """
        resultado = self._thread.query(consulta)
        if resultado is False:
            return []
        if resultado is True:
            return [{}]
        if isinstance(resultado, list):
            # Normaliza: cada item é um dict ou True (sem variáveis livres)
            return [item if isinstance(item, dict) else {} for item in resultado]
        return []

    def assertz(self, termo):
        """Adiciona um fato ou regra à base."""
        self._thread.query(f"assertz({termo})")

    def close(self):
        """Libera os recursos do SWI-Prolog."""
        try:
            self._thread.close()
        except Exception:
            pass
        try:
            self._mqi.__exit__(None, None, None)
        except Exception:
            pass


# ===== Configurações =====
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
if not DEEPSEEK_API_KEY:
    raise RuntimeError(
        "Defina DEEPSEEK_API_KEY no arquivo .env ou como variável de ambiente."
    )
MODELO_DEEPSEEK = "deepseek-v4-flash"

client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com")

prolog = PrologWrapper()
prolog.consult("familia.pl")        # base corrigida

VOCABULARIO_FAMILIA = """
A base Prolog contém os seguintes predicados:

- pai(Filho, Pai)       % Filho é filho de Pai (primeiro argumento = filho, segundo = pai)
- mae(Filho, Mae)       % Filho é filho de Mae (primeiro argumento = filho, segundo = mãe)
- masculino(Pessoa)
- feminino(Pessoa)
- irmao(X, Y)           % X e Y são irmãos (mesmo pai e mesma mãe)
- irma(X, Y)            % X é irmã de Y
- irmao_ou_irma(X, Y)   % X é irmão(ã) de Y
- avo(Avo, Neto)        % Avo é avô ou avó de Neto (primeiro argumento = avô/avó, segundo = neto)
- tio(Tio, Sobrinho)    % Tio é tio(a) de Sobrinho

Os nomes estão em minúsculas e sem acentos.
Exemplos de nomes: joao, maria, pedro, ana, tereza, antonio, carmem.

**ORDEM DOS ARGUMENTOS (CRUCIAL):**
- Para perguntar "quem é o pai de X?" use: pai(X, Pai)
- Para perguntar "de quem X é pai?" use: pai(Filho, X)
- Para perguntar "quem é o filho de X?" use: pai(Filho, X)
- Para perguntar "quem é o avô/avó de X?" use: avo(Avo, X)
- Para perguntar "quem são os netos de X?" use: avo(X, Neto)
- Para "pai do avô de Maria":
    Primeiro ache o avô: avo(Avo, maria), masculino(Avo)
    Depois ache o pai desse avô: pai(Avo, PaiDoAvo)   (porque Avo é filho, PaiDoAvo é o pai)

**Mapeamento de termos informais:**
- "vô", "vovô", "avô" → avô (masculino)
  Use: avo(Avo, _), masculino(Avo)
- "vó", "vovó", "avó" → avó (feminino)
  Use: avo(Avo, _), feminino(Avo)
- "mamãe", "mãe", "mae" → mae/2
- "papai", "pai" → pai/2
- "filho(a)" → inverter o predicado pai/2 ou mae/2
- "neto(a)" → inverter avo/2 (avo(Avo, Neto))
- "irmãos" → irmao/2 ou irmao_ou_irma/2
- "tio" ou "tia" → tio/2

Ao receber uma pergunta, identifique o parentesco e gere a consulta Prolog apropriada, sempre respeitando os nomes disponíveis (apenas os citados acima).
"""


def montar_historico(historico):
    """Converte as últimas interações em texto para incluir no prompt."""
    if not historico:
        return ""
    linhas = ["\n--- Histórico das últimas interações ---"]
    for i, (perg, cons, res) in enumerate(historico, 1):
        linhas.append(f"{i}. Pergunta: {perg}")
        linhas.append(f"   Consulta Prolog: {cons}")
        linhas.append(f"   Resultado: {res}")
    linhas.append("--- Fim do histórico ---\n")
    linhas.append(
        "Use o histórico acima para resolver referências (pronomes, 'ele', 'ela', "
        "'o mesmo', 'o anterior', etc.). Se a pergunta atual for independente, "
        "ignore o histórico."
    )
    return "\n".join(linhas)


def gerar_consulta(pergunta, historico=None):
    historico = historico or []
    system_content = (
        "Você é um assistente que converte perguntas sobre árvore genealógica em consultas Prolog.\n"
        f"{VOCABULARIO_FAMILIA}\n"
        "Retorne APENAS a consulta Prolog (sem aspas em átomos, sem ponto final extra). "
        "Se não for uma pergunta sobre parentesco, retorne 'false'."
    )
    if historico:
        system_content += montar_historico(historico)

    resposta = client.chat.completions.create(
        model=MODELO_DEEPSEEK,
        messages=[
            {"role": "system", "content": system_content},
            {"role": "user", "content": pergunta}
        ],
        temperature=0
    )
    consulta = resposta.choices[0].message.content.strip()
    # Remove prefixo "?-" ou "? -" se existir
    if consulta.startswith('?-'):
        consulta = consulta[2:].strip()
    if consulta.endswith('.'):
        consulta = consulta[:-1].strip()
    return consulta

def executar_prolog(consulta):
    if consulta.lower() in ("false", "fail", "abort"):
        return []
    try:
        resultados = list(prolog.query(consulta))
        return resultados
    except Exception as e:
        return f"Erro: {e}"


def corrigir_consulta(consulta_original, mensagem_erro):
    """Pede ao DeepSeek para corrigir uma consulta Prolog com erro de sintaxe."""
    prompt = (
        f"A consulta Prolog abaixo gerou um erro de sintaxe:\n\n"
        f"Consulta: {consulta_original}\n"
        f"Erro: {mensagem_erro}\n\n"
        f"Corrija a consulta Prolog. Retorne APENAS a consulta corrigida "
        f"(sem '?-' prefixo, sem ponto final extra, sem aspas nos átomos). "
        f"Se não for possível corrigir, retorne 'false'."
    )
    resposta = client.chat.completions.create(
        model=MODELO_DEEPSEEK,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um assistente especializado em corrigir consultas Prolog. "
                    "Conhece a sintaxe do SWI-Prolog (pyswip). "
                    "Retorne APENAS a consulta corrigida, sem ponto final, sem '?-'."
                )
            },
            {"role": "user", "content": prompt}
        ],
        temperature=0
    )
    consulta = resposta.choices[0].message.content.strip()
    if consulta.startswith('?-'):
        consulta = consulta[2:].strip()
    if consulta.endswith('.'):
        consulta = consulta[:-1].strip()
    return consulta


def extrair_fatos_do_texto(texto):
    """Usa o DeepSeek para extrair fatos Prolog (pai/2, mae/2, masculino/1, feminino/1)
    de um texto narrativo sobre relações familiares e os insere na base Prolog ativa.
    Retorna a lista de strings dos fatos inseridos."""
    prompt = (
        "Extraia todas as relações familiares do texto abaixo e converta em fatos Prolog.\n\n"
        "Use APENAS os seguintes predicados:\n"
        "  pai(Filho, Pai).       % Filho é filho de Pai\n"
        "  mae(Filho, Mae).       % Filho é filho de Mae\n"
        "  masculino(Pessoa).     % Pessoa é do sexo masculino\n"
        "  feminino(Pessoa).      % Pessoa é do sexo feminino\n\n"
        "Regras:\n"
        "- Nomes em minúsculas, sem acentos, sem espaços (use _ se necessário).\n"
        "- Um fato POR linha, cada um terminado com ponto final.\n"
        "- NÃO inclua comentários, explicações, blocos de código ou marcadores.\n"
        "- Retorne APENAS os fatos, um por linha.\n"
        "- Se o texto não contiver relações familiares, retorne 'false'.\n\n"
        f"Texto:\n{texto}"
    )
    resposta = client.chat.completions.create(
        model=MODELO_DEEPSEEK,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um assistente que extrai relações familiares de textos "
                    "e as converte em fatos Prolog. Retorne APENAS os fatos, "
                    "um por linha, sem formatação adicional."
                )
            },
            {"role": "user", "content": prompt}
        ],
        temperature=0
    )
    conteudo = resposta.choices[0].message.content.strip()

    if conteudo.lower() in ("false", "nenhum", ""):
        print("📭 Nenhum fato encontrado no texto.")
        return []

    # Extrai linhas que parecem fatos Prolog (terminam com .)
    linhas = [linha.strip() for linha in conteudo.split("\n") if linha.strip()]
    fatos = [linha for linha in linhas if linha.endswith('.') and '(' in linha]

    if not fatos:
        print("⚠️  Resposta do modelo não continha fatos válidos.")
        return []

    # Insere cada fato na base Prolog ativa via assertz
    inseridos = []
    for fato_str in fatos:
        try:
            # Remove o ponto final para o assertz
            termo = fato_str[:-1].strip()
            prolog.assertz(termo)
            inseridos.append(fato_str)
        except Exception as e:
            print(f"⚠️  Erro ao inserir '{fato_str}': {e}")

    print(f"✅ {len(inseridos)} fato(s) inserido(s) na base Prolog.")

    # Verifica integridade após inserção
    incs = verificar_inconsistencias()
    if incs:
        print("\n⚠️  Inconsistências encontradas:")
        for inc in incs:
            print(f"  {inc}")
        print()

    return inseridos


def deduplicar_generico(resultados):
    unicos = []
    for d in resultados:
        if d not in unicos:
            unicos.append(d)
    return unicos


def verificar_inconsistencias():
    """Verifica regras de integridade na base Prolog e retorna
    uma lista de mensagens de inconsistência encontradas."""
    inconsistencias = []

    # 1. Ninguém pode ser pai de si mesmo
    try:
        for r in prolog.query("pai(X, X)"):
            inconsistencias.append(
                f"🔴 '{r['X']}' é pai de si mesmo (pai({r['X']}, {r['X']}))."
            )
    except Exception:
        pass

    # 2. Ninguém pode ser seu próprio avô
    try:
        for r in prolog.query("avo(X, X)"):
            inconsistencias.append(
                f"🔴 '{r['X']}' é avô/avó de si mesmo (avo({r['X']}, {r['X']}))."
            )
    except Exception:
        pass

    # 3. Uma pessoa não pode ser masculino e feminino ao mesmo tempo
    try:
        for r in prolog.query("masculino(X), feminino(X)"):
            inconsistencias.append(
                f"🔴 '{r['X']}' está cadastrado como masculino E feminino."
            )
    except Exception:
        pass

    # 4. Não pode haver fatos duplicados
    # Para cada predicado, agrupa e verifica repetições
    for predicado, aridade in [("pai", 2), ("mae", 2), ("masculino", 1), ("feminino", 1)]:
        try:
            if aridade == 2:
                resultados = list(prolog.query(f"{predicado}(X, Y)"))
                pares = [(r["X"], r["Y"]) for r in resultados]
            else:
                resultados = list(prolog.query(f"{predicado}(X)"))
                pares = [(r["X"],) for r in resultados]

            vistos = set()
            for par in pares:
                if par in vistos:
                    if aridade == 2:
                        inconsistencias.append(
                            f"🔴 Fato duplicado: {predicado}({par[0]}, {par[1]})."
                        )
                    else:
                        inconsistencias.append(
                            f"🔴 Fato duplicado: {predicado}({par[0]})."
                        )
                else:
                    vistos.add(par)
        except Exception:
            pass

    return inconsistencias

def exibir_resultados(consulta, resultados):
    if not resultados:
        print("📭 Nenhum resultado encontrado.\n")
        return

    resultados = deduplicar_generico(resultados)
    print("👨‍👩‍👧‍👦 Resultado(s):")
    for i, res in enumerate(resultados, 1):
        # Adapte a exibição conforme a consulta
        print(f"  {i}. {res}")
    print()

def formatar_resultado_para_historico(resultado):
    """Converte o resultado bruto em string legível para o histórico."""
    if isinstance(resultado, str):
        return resultado
    if not resultado:
        return "Nenhum resultado encontrado."
    return "; ".join(str(r) for r in resultado[:3])  # limita a 3 para não estourar o prompt


# ----- Correção de nomes na consulta -----

PREDICADOS_CONHECIDOS = {
    "pai", "mae", "masculino", "feminino",
    "irmao", "irma", "irmao_ou_irma", "avo", "tio",
}


def obter_nomes_conhecidos():
    """Retorna um set com todos os nomes de pessoas existentes na base Prolog."""
    nomes = set()
    try:
        for r in prolog.query("pai(Filho, Pai)"):
            nomes.add(r["Filho"])
            nomes.add(r["Pai"])
    except Exception:
        pass
    try:
        for r in prolog.query("mae(Filho, Mae)"):
            nomes.add(r["Filho"])
            nomes.add(r["Mae"])
    except Exception:
        pass
    for pred in ("masculino", "feminino"):
        try:
            for r in prolog.query(f"{pred}(Pessoa)"):
                nomes.add(r["Pessoa"])
        except Exception:
            pass
    return nomes


def extrair_nomes_da_consulta(consulta):
    """Extrai átomos (nomes em minúsculo) de uma consulta Prolog,
    excluindo predicados conhecidos."""
    import re
    tokens = re.findall(r'\b[a-z][a-zA-Z_]*\b', consulta)
    return [t for t in tokens if t not in PREDICADOS_CONHECIDOS]


def sugerir_correcao(nome_digitado, nomes_conhecidos):
    """Pede ao DeepSeek o nome mais próximo do digitado na base."""
    lista_nomes = ", ".join(sorted(nomes_conhecidos))
    prompt = (
        f"O nome '{nome_digitado}' não existe na base de conhecimento genealógica.\n"
        f"Nomes disponíveis: {lista_nomes}.\n\n"
        f"Qual destes é o mais parecido com '{nome_digitado}'?\n"
        f"Responda APENAS com o nome correto, sem pontuação ou explicação. "
        f"Se nenhum for parecido, responda 'NENHUM'."
    )
    resposta = client.chat.completions.create(
        model=MODELO_DEEPSEEK,
        messages=[
            {"role": "system", "content": "Você sugere correções de nomes próprios em português."},
            {"role": "user", "content": prompt}
        ],
        temperature=0
    )
    sugestao = resposta.choices[0].message.content.strip().lower()
    return sugestao if sugestao in nomes_conhecidos else None


def verificar_e_corrigir_nomes(consulta):
    """Verifica se os nomes na consulta existem na base.
    Se algum não existir, pede sugestão ao DeepSeek e pergunta ao usuário.
    Retorna a consulta possivelmente corrigida."""
    import re
    if consulta.lower() in ("false", "fail", "abort"):
        return consulta

    nomes_conhecidos = obter_nomes_conhecidos()
    if not nomes_conhecidos:
        return consulta

    nomes_na_consulta = extrair_nomes_da_consulta(consulta)
    nomes_desconhecidos = [n for n in nomes_na_consulta if n not in nomes_conhecidos]

    if not nomes_desconhecidos:
        return consulta

    consulta_corrigida = consulta
    for nome in nomes_desconhecidos:
        sugestao = sugerir_correcao(nome, nomes_conhecidos)
        if sugestao:
            print(f"⚠️  Nome '{nome}' não encontrado. Você quis dizer '{sugestao}'?")
            resp = input("   Usar correção? (S/N): ").strip().lower()
            if resp in ("s", "sim", "yes", ""):
                consulta_corrigida = re.sub(
                    r'\b' + re.escape(nome) + r'\b', sugestao, consulta_corrigida
                )
                print(f"   ✅ Consulta corrigida: {consulta_corrigida}")
        else:
            print(f"⚠️  Nome '{nome}' não encontrado e não foi possível sugerir correção.")

    return consulta_corrigida


def explicar(pergunta, consulta, resultado):
    """Gera uma explicação em linguagem natural de como a resposta foi obtida,
    usando o DeepSeek para descrever os fatos e regras Prolog envolvidos."""
    if isinstance(resultado, list) and resultado:
        resumo_resultados = "; ".join(str(r) for r in resultado[:5])
    elif isinstance(resultado, list) and not resultado:
        resumo_resultados = "Nenhum resultado encontrado."
    else:
        resumo_resultados = str(resultado)

    prompt = (
        f"Explique como a resposta para a pergunta abaixo foi obtida, "
        f"descrevendo quais fatos e regras Prolog foram usados no raciocínio.\n\n"
        f"Pergunta original: {pergunta}\n"
        f"Consulta Prolog executada: {consulta}\n"
        f"Resultado(s) obtido(s): {resumo_resultados}\n\n"
        f"Base de conhecimento disponível:\n"
        f"{VOCABULARIO_FAMILIA}\n\n"
        f"Explique de forma didática, em português, como a consulta foi resolvida: "
        f"quais fatos foram consultados, que regras foram aplicadas, "
        f"e como se chegou ao resultado. Se não houve resultados, explique por quê."
    )
    resposta = client.chat.completions.create(
        model=MODELO_DEEPSEEK,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um assistente didático que explica raciocínios lógicos "
                    "de consultas Prolog sobre árvores genealógicas. "
                    "Responda em português claro, como um professor explicando o passo a passo."
                )
            },
            {"role": "user", "content": prompt}
        ],
        temperature=0.3
    )
    explicacao = resposta.choices[0].message.content.strip()
    print(f"\n📖 Explicação:\n{explicacao}\n")
    return explicacao


def adicionar_regra_natural(descricao):
    """Recebe uma descrição em linguagem natural de uma regra de parentesco
    (ex: 'primo é filho de tio'), usa o DeepSeek para gerar a cláusula Prolog
    e a adiciona à base com assertz. Retorna a regra ou None em caso de erro."""
    prompt = (
        f"Converta a seguinte descrição de regra de parentesco em uma cláusula "
        f"Prolog válida (SWI-Prolog / pyswip):\n\n"
        f"Descrição: {descricao}\n\n"
        f"A base já contém os predicados:\n"
        f"  pai/2, mae/2, masculino/1, feminino/1,\n"
        f"  irmao/2, irma/2, irmao_ou_irma/2, avo/2, tio/2.\n\n"
        f"Regras:\n"
        f"- Sintaxe: cabeca(Args) :- corpo(Args).\n"
        f"- Variáveis em MAIÚSCULO, nomes de pessoas em minúsculo.\n"
        f"- Use os predicados existentes para definir a nova regra.\n"
        f"- Retorne APENAS a cláusula, sem comentários, sem ```.\n"
        f"- Termine com ponto final.\n"
        f"- Se a descrição não gerar uma regra válida, retorne 'false'."
    )
    resposta = client.chat.completions.create(
        model=MODELO_DEEPSEEK,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você gera regras Prolog a partir de descrições em "
                    "linguagem natural sobre relações familiares."
                )
            },
            {"role": "user", "content": prompt}
        ],
        temperature=0
    )
    regra = resposta.choices[0].message.content.strip()

    if regra.lower() == "false":
        print("❌ Não foi possível gerar uma regra com essa descrição.\n")
        return None

    # Garante ponto final
    if not regra.endswith('.'):
        regra += '.'

    # Verifica sintaxe tentando inserir — assertz lança exceção se inválido
    try:
        prolog.assertz(regra)
        # Extrai o nome do predicado e atualiza os conhecidos
        nome_pred = regra.split('(')[0].strip().lower()
        PREDICADOS_CONHECIDOS.add(nome_pred)
        print(f"✅ Regra adicionada: {regra}\n")

        # Verifica integridade após inserir a regra
        incs = verificar_inconsistencias()
        if incs:
            print("⚠️  Inconsistências encontradas (após adicionar regra):")
            for inc in incs:
                print(f"  {inc}")
            print()

        return regra
    except Exception as e:
        print(f"❌ Erro de sintaxe na regra gerada: {e}")
        print(f"   Regra: {regra}\n")
        return None


# ----- Chat interativo (CLI) -----
if __name__ == "__main__":
    print("🧬 Chat de Família (Prolog + DeepSeek)")
    print("Digite 'sair' para encerrar.\n")

    historico = deque(maxlen=5)  # mantém as últimas 5 interações

    while True:
        entrada = input("Você: ")
        if entrada.lower() in ("sair", "exit", "quit"):
            break

        # Comando: regra: <descrição>
        if entrada.lower().startswith("regra:"):
            descricao = entrada[len("regra:"):].strip()
            if not descricao:
                print("❌ Digite 'regra: <descrição>' com a descrição após os dois-pontos.\n")
                continue
            adicionar_regra_natural(descricao)
            continue

        modo_explicar = False
        if entrada.lower().startswith("explique:"):
            modo_explicar = True
            pergunta = entrada[len("explique:"):].strip()
            if not pergunta:
                print("❌ Digite 'explique: <pergunta>' com uma pergunta após os dois-pontos.\n")
                continue
        else:
            pergunta = entrada

        consulta = gerar_consulta(pergunta, historico=list(historico))
        print(f"🔍 Consulta gerada: {consulta}")

        # Verifica e corrige nomes antes de executar
        consulta = verificar_e_corrigir_nomes(consulta)

        # Tenta executar, com até 1 correção automática em caso de erro
        resultado = executar_prolog(consulta)
        tentativas = 1

        if isinstance(resultado, str) and resultado.startswith("Erro"):
            print(f"⚠️  Erro na consulta, tentando corrigir... ({resultado})")
            consulta_corrigida = corrigir_consulta(consulta, resultado)
            print(f"🔧 Consulta corrigida: {consulta_corrigida}")
            resultado = executar_prolog(consulta_corrigida)
            tentativas += 1

            # Se ainda der erro na corrigida, usa o resultado original do erro
            if isinstance(resultado, str) and resultado.startswith("Erro"):
                print(f"❌ Corrigida também falhou: {resultado}\n")
                resumo = f"Erro após {tentativas} tentativa(s): {resultado}"
                historico.append((entrada, f"{consulta} → {consulta_corrigida}", resumo))
                continue

            consulta = consulta_corrigida  # usa a corrigida pro histórico

        if modo_explicar:
            explicar(pergunta, consulta, resultado)
        else:
            exibir_resultados(consulta, resultado)

        resumo = formatar_resultado_para_historico(resultado)
        historico.append((entrada, consulta, resumo))