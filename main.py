from dotenv import load_dotenv
import os
load_dotenv()
from pyswip import Prolog
from openai import OpenAI

# Configura o cliente do DeepSeek
client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY", ""),  # substitua pela sua chave de API do DeepSeek
    base_url="https://api.deepseek.com"
)

# Inicializa o Prolog e carrega a base
prolog = Prolog()
prolog.consult("filmes.pl")  # arquivo com os fatos e regras

def perguntar(pergunta_natural):
    """
    Recebe uma pergunta em linguagem natural, usa o DeepSeek para gerar 
    a consulta Prolog correspondente e a executa no motor lógico.
    """
    # 1. Pede ao DeepSeek para traduzir a pergunta em uma consulta Prolog
    resposta = client.chat.completions.create(
        model="deepseek-v4-pro",  # modelo de conversa do DeepSeek
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um assistente que converte perguntas sobre filmes em consultas Prolog. "
                    "A base de conhecimento tem o predicado genero/2 (genero(Filme, Genero)) "
                    "e a regra recomendar/2 (recomendar(Filme, OutroGenero)). "
                    "Retorne apenas a consulta Prolog, sem explicações."
                )
            },
            {
                "role": "user",
                "content": pergunta_natural
            }
        ],
        temperature=0  # zero para máxima determinismo na tradução
    )

    consulta_prolog = resposta.choices[0].message.content.strip()
    print(f"Consulta gerada: {consulta_prolog}")

    # 2. Executa a consulta no Prolog (ambiente seguro, sem alucinação)
    try:
        resultados = list(prolog.query(consulta_prolog))
    except Exception as e:
        return f"Erro na consulta Prolog: {e}"

    return resultados

# ----- Testes -----
if __name__ == "__main__":
    # Pergunta 1: "Quais filmes são de ficção científica e também de aventura?"
    resultado1 = perguntar(
        "Quais filmes são de ficção científica e também de aventura?"
    )
    print("Resultado 1:", resultado1)

    # Pergunta 2: "Me recomende um filme de sci-fi, menos os que têm drama."
    resultado2 = perguntar(
        "Me recomende um filme de ficção científica que também tenha outro gênero, mas sem drama."
    )
    print("Resultado 2:", resultado2)