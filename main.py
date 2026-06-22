import os
from dotenv import load_dotenv
from youtube_transcript_api import YouTubeTranscriptApi, TranscriptsDisabled
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.prompts import PromptTemplate
from codecarbon import EmissionsTracker

# Load environment variables
load_dotenv()

def get_video_id(url):
    """Extract video ID from a YouTube URL."""
    if "v=" in url:
        return url.split("v=")[1].split("&")[0]
    elif "youtu.be/" in url:
        return url.split("youtu.be/")[1].split("?")[0]
    return url

def load_transcript(video_url):
    """Load transcript from YouTube."""
    video_id = get_video_id(video_url)
    try:
        transcript_list = YouTubeTranscriptApi.get_transcript(video_id)
        # Combine all parts of the transcript into a single string
        full_transcript = " ".join([part['text'] for part in transcript_list])
        return full_transcript
    except TranscriptsDisabled:
        print(f"Transcripts are disabled for video: {video_url}")
        return None
    except Exception as e:
        print(f"An error occurred: {e}")
        return None

def main():
    # Configuration
    video_url = "https://www.youtube.com/watch?v=Gfr50f6ZBvo" # Example video
    
    # Track emissions
    tracker = EmissionsTracker()
    tracker.start()

    try:
        # 1. Load Transcript
        print("Loading transcript...")
        transcript_text = load_transcript(video_url)
        if not transcript_text:
            return

        # 2. Split Text
        print("Splitting text...")
        text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
        docs = [Document(page_content=transcript_text, metadata={"source": video_url})]
        chunks = text_splitter.split_documents(docs)
        print(f"Split into {len(chunks)} chunks.")

        # 3. Create Embeddings and Vector Store
        print("Creating embeddings and vector store...")
        # Using the model shown in the image/notebook context
        embeddings = OllamaEmbeddings(model="nomic-embed-text")
        vector_store = FAISS.from_documents(chunks, embeddings)

        # 4. Retrieval
        print("Setting up retriever...")
        retriever = vector_store.as_retriever(search_kwargs={"k": 4})

        # 5. LLM and Prompt
        print("Initializing LLM and prompt...")
        llm = ChatOllama(model="llama2")

        template = """
        You are a helpful assistant.
        Answer ONLY from the provided transcript context.
        If the context is insufficient, just say you don't know.

        Context:
        {context}

        Question: {question}
        """
        prompt = PromptTemplate(template=template, input_variables=["context", "question"])

        # 6. Query
        query = "What is the main topic of this video?"
        print(f"Querying: {query}")
        
        retrieved_docs = retriever.invoke(query)
        context = "\n\n".join([doc.page_content for doc in retrieved_docs])
        
        final_prompt = prompt.format(context=context, question=query)
        
        if llm:
            response = llm.invoke(final_prompt)
            print("\nResponse:")
            print(response.content)
        else:
            print("\nFinal Prompt (skipping LLM call due to missing API key):")
            print(final_prompt)
    finally:
        emissions: float = tracker.stop()
        print(f"\nEmissions tracked: {emissions:.4f} kg CO2eq")

if __name__ == "__main__":
    main()
