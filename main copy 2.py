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

# Vocabulário da base (para o LLM)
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
                    "Se não for uma pergunta sobre filmes, retorne 'false' (sem ponto)."
                )
            },
            {"role": "user", "content": pergunta}
        ],
        temperature=0
    )
    consulta = resposta.choices[0].message.content.strip()
    # Limpeza: remove ponto final solto, mas mantém o resto
    if consulta.endswith('.'):
        consulta = consulta[:-1]
    return consulta

def executar_prolog(consulta):
    # Se a consulta for irrelevante, retornamos vazio
    if consulta.lower() in ("false", "fail", "abort"):
        return []
    try:
        resultados = list(prolog.query(consulta))
        return resultados
    except Exception as e:
        return f"Erro na consulta: {e}"

def deduplicar_filmes(resultados):
    """Remove duplicatas (filmes iguais) mantendo a ordem."""
    filmes_vistos = set()
    unicos = []
    for item in resultados:
        filme = item.get('Filme')
        if filme and filme not in filmes_vistos:
            filmes_vistos.add(filme)
            unicos.append(item)
    return unicos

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
    elif not resultado:
        print("📭 Nenhum resultado encontrado.\n")
    else:
        # Se for lista com filmes duplicados, deduplica
        resultado = deduplicar_filmes(resultado)
        print("📽️ Filmes encontrados:")
        for i, res in enumerate(resultado, 1):
            print(f"  {i}. {res}")
        print()