from dotenv import load_dotenv
import os
load_dotenv()
from pyswip import Prolog
from openai import OpenAI

# ===== Configurações =====
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")         # sua chave real
MODELO_DEEPSEEK = "deepseek-v4-flash"   # ou "deepseek-reasoner"
client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com")

prolog = Prolog()
prolog.consult("filmes.pl")

VOCABULARIO = """
Os gêneros disponíveis são (exatamente assim, sem espaços, sem acentos, em minúsculas):
ficcao_cientifica, aventura, drama, suspense, acao.

Exemplos de fatos:
genero(star_wars, ficcao_cientifica).
genero(star_wars, aventura).
genero(matrix, acao).

A regra recomendar/2 está definida e recomenda filmes de ficcao_cientifica com outro gênero (exceto drama).
"""

def gerar_consulta(pergunta):
    resposta = client.chat.completions.create(
        model=MODELO_DEEPSEEK,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um assistente que converte perguntas sobre filmes em consultas Prolog.\n"
                    f"{VOCABULARIO}\n"
                    "Retorne APENAS a consulta Prolog (sem aspas em átomos, sem ponto final extra). "
                    "Se não for uma pergunta sobre filmes, retorne 'false'."
                )
            },
            {"role": "user", "content": pergunta}
        ],
        temperature=0
    )
    consulta = resposta.choices[0].message.content.strip()
    if consulta.endswith('.'):
        consulta = consulta[:-1]
    return consulta

def executar_prolog(consulta):
    if consulta.lower() in ("false", "fail", "abort"):
        return []
    try:
        resultados = list(prolog.query(consulta))
        return resultados
    except Exception as e:
        return f"Erro: {e}"

def deduplicar_generico(resultados):
    """
    Remove duplicatas completas de uma lista de dicionários.
    Funciona com qualquer nome de variável.
    """
    if not isinstance(resultados, list):
        return resultados
    unicos = []
    for d in resultados:
        if d not in unicos:
            unicos.append(d)
    return unicos

def exibir_resultados(consulta, resultados):
    """Exibe os resultados de forma amigável, adaptando ao tipo de consulta."""
    if not resultados:
        print("📭 Nenhum resultado encontrado.\n")
        return

    # Remove duplicatas
    resultados = deduplicar_generico(resultados)

    print("📽️ Resultado(s):")
    for i, res in enumerate(resultados, 1):
        # Se houver chave 'Filme' (ou qualquer variável que represente filme), destacamos
        filme_key = next((k for k in res if k.lower() in ['filme', 'm', 'f']), None)
        genero_key = next((k for k in res if k.lower() in ['genero', 'g', 'x', 'outrogenero']), None)

        if filme_key and genero_key:
            print(f"  {i}. {res[filme_key]} → {res[genero_key]}")
        elif filme_key:
            print(f"  {i}. {res[filme_key]}")
        elif genero_key:
            print(f"  {i}. gênero: {res[genero_key]}")
        else:
            # Caso geral: mostra o dicionário inteiro
            print(f"  {i}. {res}")
    print()

# ----- Chat interativo -----
print("🤖 Chat de Filmes (Prolog + DeepSeek)")
print("Digite 'sair' para encerrar.\n")

while True:
    pergunta = input("Você: ")
    if pergunta.lower() in ("sair", "exit", "quit"):
        break

    consulta = gerar_consulta(pergunta)
    print(f"🔍 Consulta gerada: {consulta}")

    resultado = executar_prolog(consulta)

    if isinstance(resultado, str) and "Erro" in resultado:
        print(f"❌ {resultado}\n")
    else:
        exibir_resultados(consulta, resultado)