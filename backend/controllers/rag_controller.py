from flask import current_app


_retriever_cache = {}


def _get_rag_dependencies():
    from youtube_transcript_api import (
        CouldNotRetrieveTranscript,
        IpBlocked,
        NoTranscriptFound,
        RequestBlocked,
        TranscriptsDisabled,
        YouTubeTranscriptApi,
    )
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from langchain_ollama import ChatOllama, OllamaEmbeddings
    from langchain_community.vectorstores import FAISS
    from langchain_core.documents import Document
    from langchain_core.prompts import PromptTemplate

    return {
        "CouldNotRetrieveTranscript": CouldNotRetrieveTranscript,
        "IpBlocked": IpBlocked,
        "NoTranscriptFound": NoTranscriptFound,
        "RequestBlocked": RequestBlocked,
        "TranscriptsDisabled": TranscriptsDisabled,
        "YouTubeTranscriptApi": YouTubeTranscriptApi,
        "RecursiveCharacterTextSplitter": RecursiveCharacterTextSplitter,
        "ChatOllama": ChatOllama,
        "OllamaEmbeddings": OllamaEmbeddings,
        "FAISS": FAISS,
        "Document": Document,
        "PromptTemplate": PromptTemplate,
    }


def get_video_id(url):
    if "v=" in url:
        return url.split("v=")[1].split("&")[0]
    if "youtu.be/" in url:
        return url.split("youtu.be/")[1].split("?")[0]
    return url.strip()


def load_transcript(video_url):
    deps = _get_rag_dependencies()
    YouTubeTranscriptApi = deps["YouTubeTranscriptApi"]
    transcript_errors = (
        deps["TranscriptsDisabled"],
        deps["RequestBlocked"],
        deps["IpBlocked"],
        deps["NoTranscriptFound"],
        deps["CouldNotRetrieveTranscript"],
    )

    video_id = get_video_id(video_url)
    unavailable_message = (
        "Transcript unavailable for this video. YouTube is blocking transcript requests from this network. "
        "Try another video, retry from a different network, or use a video with captions enabled."
    )

    # Newer youtube-transcript-api uses instance.fetch(video_id).
    # Fallback keeps compatibility with older releases.
    try:
        transcript_items = YouTubeTranscriptApi().fetch(video_id)
    except AttributeError:
        try:
            transcript_items = YouTubeTranscriptApi.get_transcript(video_id)
        except transcript_errors as exc:
            raise RuntimeError(unavailable_message) from exc
    except transcript_errors as exc:
        raise RuntimeError(unavailable_message) from exc

    text_parts = []
    for part in transcript_items:
        if isinstance(part, dict):
            text_parts.append(part.get("text", ""))
        else:
            text_parts.append(getattr(part, "text", ""))

    full_transcript = " ".join([text for text in text_parts if text])
    return full_transcript, video_id


def build_retriever(video_url, user_id):
    deps = _get_rag_dependencies()
    RecursiveCharacterTextSplitter = deps["RecursiveCharacterTextSplitter"]
    OllamaEmbeddings = deps["OllamaEmbeddings"]
    FAISS = deps["FAISS"]
    Document = deps["Document"]

    cache_key = f"{user_id}:{video_url.strip()}"
    if cache_key in _retriever_cache:
        return _retriever_cache[cache_key]

    transcript_text, video_id = load_transcript(video_url)
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    docs = [Document(page_content=transcript_text, metadata={"source": video_url, "video_id": video_id})]
    chunks = splitter.split_documents(docs)

    embed_model = current_app.config["OLLAMA_EMBED_MODEL"]
    embeddings = OllamaEmbeddings(model=embed_model)
    vector_store = FAISS.from_documents(chunks, embeddings)
    retriever = vector_store.as_retriever(search_kwargs={"k": 4})
    _retriever_cache[cache_key] = (retriever, video_id)
    return retriever, video_id


def _format_question(mode, question):
    if mode == "summarize":
        return "Give a concise summary of the full video based on the transcript."
    if mode == "key_points":
        return "Extract the top key points from the video transcript as bullet points."
    if mode == "quiz":
        return (
            "Generate a short quiz from the video transcript with 5 multiple-choice questions. "
            "For each question, provide 4 options and clearly mark the correct answer."
        )
    if mode == "important_timestamps":
        return (
            "Extract important moments from the transcript and present them as timestamps with brief descriptions. "
            "Use a clear list format like mm:ss - event."
        )
    return question


def ask_rag(video_url, question, user_id, mode="ask"):
    if not video_url or not question and mode == "ask":
        raise ValueError("video_url and question are required")

    try:
        deps = _get_rag_dependencies()
        ChatOllama = deps["ChatOllama"]
        PromptTemplate = deps["PromptTemplate"]

        retriever, video_id = build_retriever(video_url=video_url, user_id=user_id)
        effective_question = _format_question(mode, question)

        retrieved_docs = retriever.invoke(effective_question)
        context = "\n\n".join([doc.page_content for doc in retrieved_docs])

        template = """
You are a helpful assistant.
Answer ONLY from the provided transcript context.
If the context is insufficient, just say you don't know.

Context:
{context}

Question: {question}
"""
        prompt = PromptTemplate(template=template, input_variables=["context", "question"])
        final_prompt = prompt.format(context=context, question=effective_question)

        llm = ChatOllama(model=current_app.config["OLLAMA_CHAT_MODEL"])
        response = llm.invoke(final_prompt)
        answer = response.content if hasattr(response, "content") else str(response)

        return {
            "answer": answer,
            "video_id": video_id,
        }
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Failed to generate response: {exc}") from exc
