import streamlit as st
import os
from dotenv import load_dotenv
import google.generativeai as genai
import chromadb

# --- CONFIGURATION (Must match index_data.py) ---
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

CHROMA_PATH = "chroma_db"
COLLECTION_NAME = "spreadsheet_concepts"
EMBEDDING_MODEL = "models/text-embedding-004"
GENERATIVE_MODEL = "gemini-2.5-flash"
K_RESULTS = 15 # Number of top results to retrieve

# --- INITIALIZATION FUNCTIONS ---

@st.cache_resource
def initialize_gemini():
    """Initializes and configures the Gemini API client once."""
    if not API_KEY:
        st.error("GEMINI_API_KEY not found in .env file. Please check your configuration.")
        st.stop()
    
    try:
        # Use configure() since this pattern worked reliably in the CLI
        genai.configure(api_key=API_KEY)
        return genai
    except Exception as e:
        st.error(f"Error configuring Gemini API: {e}")
        st.stop()

# NOTE: We remove @st.cache_resource here to ensure the connection is established correctly
# within the Streamlit execution flow and not potentially before setup is complete.
def get_db_connection():
    """Initializes and connects to the persistent ChromaDB client."""
    chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
    try:
        collection = chroma_client.get_collection(name=COLLECTION_NAME)
        return collection
    except ValueError:
        st.error(f"ERROR: Collection '{COLLECTION_NAME}' not found. Please run index_data.py first.")
        # We don't call st.stop() here, letting the search function handle the error.
        return None

# Initialize the Gemini client (cached resource)
gemini_client = initialize_gemini()


# --- CORE SEARCH LOGIC (Adapted from search_data.py) ---

def embed_query(query: str):
    """Generates the vector embedding for the user's search query."""
    try:
        response = gemini_client.embed_content(
            model=EMBEDDING_MODEL,
            content=query
        )
        return response['embedding']
    except Exception as e:
        st.error(f"Error generating query embedding: {e}")
        return None

# This function must accept the 'collection' object as the first argument
def query_vector_db(collection, query_embedding): 
    """Performs the vector search against the ChromaDB collection."""
    if collection is None:
        return [], []
        
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=K_RESULTS,
        include=['documents', 'metadatas']
    )
    return results['documents'][0], results['metadatas'][0]

def synthesize_answer(query: str, retrieved_context: list, retrieved_metadata: list) -> str:
    """Uses the Gemini model to generate a natural language answer based on context."""
    
    # Format the retrieved context for the LLM
    formatted_context = []
    for doc, meta in zip(retrieved_context, retrieved_metadata):
        # Using Markdown list format for clean presentation in the prompt
        formatted_context.append(f"* Source: **{meta.get('sheet', 'N/A')}** | Metric: **{meta.get('header', 'N/A')}** | Context: {doc}")
        
    context_str = "\n".join(formatted_context)
    
    # FINAL FIX: Inject the system instruction directly into the prompt (most robust method)
    full_prompt = (
        "You are a semantic search assistant for large spreadsheets. Your task is to use the "
        "provided context snippets (retrieved from a vector database) to answer the user's "
        "natural language query about the spreadsheet data. "
        
        "**Crucially, if the query requires a comparison (e.g., 'best', 'highest', 'who') or a simple calculation (e.g., percentage, total), you MUST perform that calculation/ranking based on the provided context before generating the final answer.** "
        "Only use the information provided in the context. If the context does not contain the answer, state that you cannot find the relevant information. "
        "Structure your answer clearly by grouping information by source sheet.\n\n"
        
        f"User Query: {query}\n\n"
        f"--- CONTEXT SNIPPETS ---\n"
        f"{context_str}\n\n"
        f"Please synthesize the answer to the User Query using ONLY the context provided above. "
        f"Provide the specific sheet and metric name for each piece of information."
    )

    try:
        # Initialize GenerativeModel
        model = genai.GenerativeModel(
            model_name=GENERATIVE_MODEL
        )
        
        # Call generate_content without a separate config object
        response = model.generate_content(
            contents=[full_prompt]
        )
        return response.text
    except Exception as e:
        st.error(f"Error generating final response: {e}")
        return None

# --- STREAMLIT UI ---

st.set_page_config(page_title="Semantic Spreadsheet Search Engine", layout="wide")
st.title("📄 Semantic Spreadsheet Search Engine")
st.markdown("Use natural language to query the concepts indexed from your financial and sales spreadsheets.")

# Display indexed count (must get connection here for display)
initial_collection = get_db_connection()

user_query = st.text_input(
    "Enter your query:",
    placeholder="e.g., What are my total costs and sales growth?"
)

search_button = st.button("Search Spreadsheet Data", type="primary")

if search_button and user_query:
    # 0. Get the collection (we call this inside the search flow now)
    collection = get_db_connection()
    if collection is None:
        st.stop()
        
    with st.spinner("Searching and synthesizing answer..."):
        # 1. Embed Query
        query_vector = embed_query(user_query)
        if query_vector is None:
            st.stop()

        # 2. Query Vector DB (Crucially, passing the 'collection' object)
        retrieved_docs, retrieved_metadatas = query_vector_db(collection, query_vector)
        
        # 3. Synthesize Answer
        final_answer = synthesize_answer(user_query, retrieved_docs, retrieved_metadatas)
        
        if final_answer:
            st.subheader("✅ Synthesis Result")
            # Display the final answer using markdown for good formatting
            st.markdown(final_answer)

            # Optional: Display the raw context retrieved for transparency
            with st.expander("Show Retrieved Context"):
                st.markdown("This is the exact data passed to the Gemini Model:")
                
                context_data = []
                for doc, meta in zip(retrieved_docs, retrieved_metadatas):
                    context_data.append({
                        "Sheet": meta.get('sheet', 'N/A'),
                        "Metric": meta.get('header', 'N/A'),
                        "Context Snippet": doc
                    })
                
                st.dataframe(context_data, use_container_width=True)