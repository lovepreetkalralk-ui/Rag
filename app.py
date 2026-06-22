import os
import streamlit as st
from dotenv import load_dotenv
import time
from youtube_transcript_api import YouTubeTranscriptApi, TranscriptsDisabled
from langchain_community.document_loaders import YoutubeLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.prompts import PromptTemplate

load_dotenv()

st.set_page_config(page_title="YouTube Transcript Chatbot", layout="wide")
st.title("YouTube RAG Chatbot")

@st.cache_data(show_spinner=False)
def fetch_transcript(url: str):
    try:
        loader = YoutubeLoader.from_youtube_url(url, add_video_info=False)
        docs = loader.load()
        if not docs:
            raise ValueError("Unable to load transcript via YoutubeLoader")
        return docs[0].page_content
    except Exception as exc:
        raise RuntimeError(f"Transcript loading error: {exc}")

@st.cache_resource(show_spinner=False)
def build_retriever(text: str):
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    chunks = splitter.create_documents([text])
    print(f"[DEBUG] Split into {len(chunks)} chunks")

    t0 = time.time()
    embeddings = OllamaEmbeddings(model="nomic-embed-text")
    vector_store = FAISS.from_documents(chunks, embeddings)
    print(f"[DEBUG] Embeddings + FAISS built in {time.time()-t0:.1f}s")

    return vector_store.as_retriever(search_type="similarity", search_kwargs={"k": 4})

def get_llm():
    return ChatOllama(model="llama2")

url = st.text_input("YouTube video URL", value="https://www.youtube.com/watch?v=Gfr50f6ZBvo")
if st.button("Load/Refresh Transcript"):
    if not url.strip():
        st.error("Provide a valid YouTube URL")
    else:
        with st.spinner("Downloading transcript and building index..."):
            try:
                transcript = fetch_transcript(url)
                st.success("Transcript fetched")
                st.session_state["transcript"] = transcript
                st.session_state["retriever"] = build_retriever(transcript)
            except Exception as e:
                st.error(str(e))

if "retriever" in st.session_state:
    question = st.text_input("Ask a question about this video")
    if st.button("Ask") and question.strip():
        retriever = st.session_state["retriever"]
        docs = retriever.invoke(question)
        context = "\n\n".join([doc.page_content for doc in docs])
        template = """You are a helpful assistant. Answer ONLY from the provided transcript context.\nIf the context is insufficient, say you don't know.\n\n{context}\nQuestion: {question}"""
        prompt = PromptTemplate(template=template, input_variables=["context", "question"])
        final_prompt = prompt.format_prompt(context=context, question=question).to_string()
        llm = get_llm()
        from langchain_core.messages import HumanMessage
        response = llm.invoke([HumanMessage(content=final_prompt)])
        answer = response.content
        st.markdown("### Answer")
        st.write(answer)
        st.markdown("### Retrieved Context")
        st.write(context)
