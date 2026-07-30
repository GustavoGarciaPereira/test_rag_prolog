from dotenv import load_dotenv
import os
load_dotenv()
from pyswip import Prolog
from openai import OpenAI

# ===== Configurações =====
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")  # substitua pela sua chave real
MODELO_DEEPSEEK = "deepseek-v4-flash"  # ou "deepseek-reasoner"

# Inicializa cliente DeepSeek
client = OpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

# Inicializa Prolog e carrega a base
prolog = Prolog()
prolog.consult("filmes.pl")

# ===== Funções =====
def gerar_consulta(pergunta):
    """Usa o DeepSeek para traduzir a pergunta em uma consulta Prolog."""
    resposta = client.chat.completions.create(
        model=MODELO_DEEPSEEK,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um assistente que converte perguntas sobre filmes em consultas Prolog. "
                    "A base de conhecimento tem o predicado genero/2 (genero(Filme, Genero)) "
                    "e a regra recomendar/2 (recomendar(Filme, OutroGenero)). "
                    "Retorne apenas a consulta Prolog, sem explicações, sem ponto final extra."
                )
            },
            {"role": "user", "content": pergunta}
        ],
        temperature=0
    )
    consulta = resposta.choices[0].message.content.strip()
    return consulta

def executar_prolog(consulta):
    """Executa a consulta Prolog e retorna os resultados."""
    try:
        resultados = list(prolog.query(consulta))
        return resultados
    except Exception as e:
        return f"Erro na consulta Prolog: {e}"

# ===== Chat interativo =====
print("🤖 Chat de Filmes (Prolog + DeepSeek)")
print("Digite 'sair' para encerrar.\n")

while True:
    pergunta = input("Você: ")
    if pergunta.lower() in ("sair", "exit", "quit"):
        break

    consulta = gerar_consulta(pergunta)
    print(f"🔍 Consulta Prolog gerada: {consulta}")

    resultado = executar_prolog(consulta)

    if isinstance(resultado, str) and resultado.startswith("Erro"):
        print(f"❌ {resultado}\n")
    elif not resultado:
        print("📭 Nenhum resultado encontrado.\n")
    else:
        print("📽️ Filmes encontrados:")
        for i, res in enumerate(resultado, 1):
            print(f"  {i}. {res}")
        print()