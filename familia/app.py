"""🧬 Streamlit app — Chat genealógico Prolog + DeepSeek."""

import streamlit as st
from io import BytesIO
from pypdf import PdfReader

from mian import (
    prolog, client, MODELO_DEEPSEEK, VOCABULARIO_FAMILIA,
    PREDICADOS_CONHECIDOS,
    gerar_consulta, executar_prolog, corrigir_consulta,
    extrair_fatos_do_texto, adicionar_regra_natural, explicar,
    formatar_resultado_para_historico, deduplicar_generico,
    obter_nomes_conhecidos, extrair_nomes_da_consulta, sugerir_correcao,
    verificar_inconsistencias,
)


# ---------------------------------------------------------------------------
# Helpers Streamlit-friendly
# ---------------------------------------------------------------------------

def auto_corrigir_nomes(consulta):
    """Versão para web: corrige nomes automaticamente sem pedir confirmação."""
    import re
    if consulta.lower() in ("false", "fail", "abort"):
        return consulta
    nomes_conhecidos = obter_nomes_conhecidos()
    if not nomes_conhecidos:
        return consulta
    nomes_na_consulta = extrair_nomes_da_consulta(consulta)
    alterada = consulta
    for nome in nomes_na_consulta:
        if nome not in nomes_conhecidos:
            sugestao = sugerir_correcao(nome, nomes_conhecidos)
            if sugestao:
                alterada = re.sub(
                    r'\b' + re.escape(nome) + r'\b', sugestao, alterada
                )
    return alterada


def processar_pergunta(pergunta, historico, modo_explicar=False):
    """Executa o pipeline completo: gerar consulta → corrigir → executar → explicar."""
    consulta = gerar_consulta(pergunta, historico=list(historico))
    consulta = auto_corrigir_nomes(consulta)

    resultado = executar_prolog(consulta)
    tentativas = 1

    if isinstance(resultado, str) and resultado.startswith("Erro"):
        consulta_corrigida = corrigir_consulta(consulta, resultado)
        resultado = executar_prolog(consulta_corrigida)
        tentativas += 1
        if isinstance(resultado, str) and resultado.startswith("Erro"):
            return None, f"Erro após {tentativas} tentativa(s): {resultado}", consulta
        consulta = consulta_corrigida

    explicacao = None
    if modo_explicar and not isinstance(resultado, str):
        explicacao = explicar(pergunta, consulta, resultado)

    return consulta, resultado, explicacao


def extrair_texto_pdf(bytes_pdf):
    """Extrai texto de bytes de um PDF usando pypdf."""
    reader = PdfReader(BytesIO(bytes_pdf))
    texto = []
    for page in reader.pages:
        t = page.extract_text()
        if t:
            texto.append(t)
    return "\n".join(texto)


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Chat de Família", page_icon="🧬", layout="wide")
st.title("🧬 Chat de Família — Prolog + DeepSeek")

# --- Session state ---
if "mensagens" not in st.session_state:
    st.session_state.mensagens = []
if "historico" not in st.session_state:
    st.session_state.historico = []  # para o prompt de contexto (últimas 5)
if "processou_idx" not in st.session_state:
    st.session_state.processou_idx = set()  # índices já processados pós-render

# --- Sidebar ---
with st.sidebar:
    st.header("⚙️ Configurações")

    api_key = st.text_input(
        "DeepSeek API Key",
        value=client.api_key,
        type="password",
        help="Chave da API DeepSeek. Altere se necessário.",
    )
    if api_key != client.api_key:
        client.api_key = api_key
        st.success("API Key atualizada!")

    st.divider()

    # --- PDF Upload ---
    st.header("📄 Upload PDF")
    pdf_file = st.file_uploader("Envie um PDF com relações familiares", type="pdf")
    if pdf_file is not None:
        if st.button("📥 Extrair Fatos", use_container_width=True):
            with st.spinner("Extraindo texto e gerando fatos Prolog..."):
                try:
                    texto = extrair_texto_pdf(pdf_file.read())
                    if texto.strip():
                        fatos = extrair_fatos_do_texto(texto)
                        if fatos:
                            st.success(f"✅ {len(fatos)} fato(s) inserido(s)!")
                            for f in fatos:
                                st.code(f, language="prolog")
                            # Mostra inconsistências
                            incs = verificar_inconsistencias()
                            if incs:
                                st.warning("⚠️ Inconsistências encontradas:")
                                for inc in incs:
                                    st.error(inc)
                        else:
                            st.info("📭 Nenhum fato encontrado no texto.")
                    else:
                        st.warning("Nenhum texto extraível encontrado no PDF.")
                except Exception as e:
                    st.error(f"Erro: {e}")

    st.divider()

    # --- Nova Regra ---
    st.header("➕ Nova Regra")
    desc_regra = st.text_input(
        "Descrição em português",
        placeholder="ex: primo é filho de tio",
        label_visibility="collapsed",
    )
    if st.button("Adicionar Regra", use_container_width=True):
        if desc_regra.strip():
            with st.spinner("Gerando regra Prolog..."):
                regra = adicionar_regra_natural(desc_regra.strip())
                if regra:
                    st.success("✅ Regra adicionada!")
                    st.code(regra, language="prolog")
                    incs = verificar_inconsistencias()
                    if incs:
                        st.warning("⚠️ Inconsistências encontradas:")
                        for inc in incs:
                            st.error(inc)
                else:
                    st.error("❌ Não foi possível gerar a regra.")
        else:
            st.warning("Digite uma descrição.")

    st.divider()

    # --- Help / info ---
    with st.expander("💡 Dicas"):
        st.markdown("""
        **Exemplos de perguntas:**
        - quem é o pai de maria?
        - quem são os filhos de joao?
        - maria e pedro são irmãos?
        - explique: quem é o avô de ana?

        **Comandos:**
        - `explique: <pergunta>` — mostra passo a passo
        - `regra: <descrição>` — define nova regra
        """)

    if st.button("🔄 Reiniciar Conversa", use_container_width=True):
        st.session_state.mensagens = []
        st.session_state.historico = []
        st.session_state.processou_idx = set()
        st.rerun()


# ---------------------------------------------------------------------------
# Área principal — Chat
# ---------------------------------------------------------------------------

# Renderiza mensagens existentes
for i, msg in enumerate(st.session_state.mensagens):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

        if msg["role"] == "assistant" and msg.get("consulta"):
            with st.expander("🔍 Consulta Prolog", expanded=False):
                st.code(msg["consulta"], language="prolog")

            # Resultados
            resultados = msg.get("resultados")
            if isinstance(resultados, list):
                with st.expander("👨‍👩‍👧‍👦 Resultados", expanded=not msg.get("explicacao")):
                    if resultados:
                        for j, r in enumerate(deduplicar_generico(resultados), 1):
                            st.write(f"{j}. {r}")
                    else:
                        st.write("📭 Nenhum resultado encontrado.")

            # Botão Explicar (só se não veio de um explique: automático)
            if (
                not msg.get("explicacao")
                and not msg.get("explicacao_gerando")
                and isinstance(resultados, list)
            ):
                if st.button("📖 Explicar", key=f"explain_{i}", use_container_width=False):
                    msg["explicacao_gerando"] = True
                    with st.spinner("Gerando explicação..."):
                        explicacao = explicar(
                            msg.get("pergunta", ""),
                            msg["consulta"],
                            resultados,
                        )
                    msg["explicacao"] = explicacao
                    msg["explicacao_gerando"] = False
                    st.rerun()

            # Explicação já gerada
            if msg.get("explicacao"):
                with st.expander("📖 Explicação", expanded=True):
                    st.markdown(msg["explicacao"])

# --- Input do chat ---
if prompt := st.chat_input("Pergunte sobre a árvore genealógica..."):
    with st.chat_message("user"):
        st.markdown(prompt)

    st.session_state.mensagens.append({"role": "user", "content": prompt})

    with st.chat_message("assistant"):
        # ---- Comando: regra: ----
        if prompt.lower().startswith("regra:"):
            descricao = prompt[len("regra:"):].strip()
            if descricao:
                with st.spinner("Gerando regra Prolog..."):
                    regra = adicionar_regra_natural(descricao)
                resposta = f"✅ Regra adicionada: `{regra}`" if regra else "❌ Não foi possível gerar a regra."
            else:
                resposta = "❌ Use: `regra: descrição da regra`"
            st.markdown(resposta)
            st.session_state.mensagens.append({"role": "assistant", "content": resposta})
            st.rerun()

        # ---- Comando: explique: ou pergunta normal ----
        modo_explicar = prompt.lower().startswith("explique:")
        pergunta = prompt[len("explique:"):].strip() if modo_explicar else prompt

        with st.spinner("Processando..."):
            consulta, resultado, explicacao = processar_pergunta(
                pergunta, st.session_state.historico, modo_explicar
            )

        if consulta is None:
            # Erro irrecuperável
            st.markdown(f"❌ {resultado}")
            msg_assistant = {
                "role": "assistant",
                "content": f"❌ {resultado}",
            }
            st.session_state.mensagens.append(msg_assistant)
        else:
            # Monta conteúdo da resposta
            if isinstance(resultado, list) and resultado:
                resumo = formatar_resultado_para_historico(resultado)
                st.markdown(f"**Resultado:** {resumo}")
            elif isinstance(resultado, list):
                st.markdown("📭 Nenhum resultado encontrado.")
            else:
                st.markdown(f"❌ {resultado}")

            with st.expander("🔍 Consulta Prolog", expanded=False):
                st.code(consulta, language="prolog")

            msg_assistant = {
                "role": "assistant",
                "content": (
                    f"**Consulta:** `{consulta}`\n\n"
                    + (
                        f"**Resultados:** {formatar_resultado_para_historico(resultado)}"
                        if isinstance(resultado, list)
                        else f"❌ {resultado}"
                    )
                ),
                "consulta": consulta,
                "resultados": resultado if isinstance(resultado, list) else [],
                "pergunta": pergunta,
                "explicacao": explicacao,
            }
            st.session_state.mensagens.append(msg_assistant)

            # Atualiza histórico de contexto (últimas 5)
            resumo_hist = formatar_resultado_para_historico(
                resultado if isinstance(resultado, list) else []
            )
            st.session_state.historico.append((pergunta, consulta, resumo_hist))
            if len(st.session_state.historico) > 5:
                st.session_state.historico = st.session_state.historico[-5:]

    st.rerun()
