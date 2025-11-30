import os
from dotenv import load_dotenv
import google.generativeai as genai
import chromadb

# --- CONFIGURATION ---
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found in .env file. Please check your .env file.")

# --- Initialize Gemini API (USING THE WORKING CONFIGURE PATTERN) ---
try:
    # This pattern worked for indexing and embedding, so we keep it.
    genai.configure(api_key=API_KEY)
    gemini_client = genai 
    print("Gemini API configured successfully.")
except Exception as e:
    print(f"Error configuring Gemini API: {e}")
    exit()

# ChromaDB Setup (Must match index_data.py)
CHROMA_PATH = "chroma_db"
COLLECTION_NAME = "spreadsheet_concepts"
EMBEDDING_MODEL = "models/text-embedding-004"
GENERATIVE_MODEL = "gemini-2.5-flash"
K_RESULTS = 15 # Number of top results to retrieve from the vector database

# --- CORE FUNCTIONS ---

def get_db_connection():
    """Initializes and connects to the persistent ChromaDB client."""
    chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
    try:
        collection = chroma_client.get_collection(name=COLLECTION_NAME)
        return collection
    except ValueError:
        print(f"ERROR: Collection '{COLLECTION_NAME}' not found. Please run index_data.py first.")
        exit()

def embed_query(query: str):
    """Generates the vector embedding for the user's search query."""
    try:
        # This call works correctly
        response = gemini_client.embed_content(
            model=EMBEDDING_MODEL,
            content=query
        )
        return response['embedding']
    except Exception as e:
        print(f"Error generating query embedding: {e}")
        return None

def query_vector_db(collection, query_embedding):
    """Performs the vector search against the ChromaDB collection."""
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
        formatted_context.append(f"Source: {meta['sheet']} | Metric: {meta['header']} | Context: {doc}")
        
    context_str = "\n".join(formatted_context)
    
    # FINAL FIX: Inject the system instruction directly into the prompt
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
        # Initialize GenerativeModel with just the model name
        model = genai.GenerativeModel(
            model_name=GENERATIVE_MODEL
        )
        
        # Call generate_content without a separate config object
        response = model.generate_content(
            contents=[full_prompt]
        )
        return response.text
    except Exception as e:
        return f"Error generating final response: {e}"

# --- MAIN EXECUTION ---

def main_search_loop():
    """The main loop for interactive searching."""
    collection = get_db_connection()
    
    print("\n--- Semantic Spreadsheet Search Engine Initialized ---")
    print(f"Indexed concepts: {collection.count()}")
    print("Enter 'quit' or 'exit' to stop the search.")

    while True:
        user_query = input("\nQuery (e.g., 'What are my total costs and sales growth?'): ")
        
        if user_query.lower() in ['quit', 'exit']:
            print("Exiting search engine. Goodbye!")
            break

        if not user_query.strip():
            continue

        # 1. Embed Query
        query_vector = embed_query(user_query)
        if query_vector is None:
            continue

        # 2. Query Vector DB
        print("Searching vector database...")
        retrieved_docs, retrieved_metadatas = query_vector_db(collection, query_vector)
        
        # 3. Synthesize Answer
        print("Synthesizing answer with Gemini...")
        final_answer = synthesize_answer(user_query, retrieved_docs, retrieved_metadatas)
        
        # 4. Display Results
        print("\n=============================================")
        print(f"Semantic Search Result for: '{user_query}'")
        print("=============================================")
        print(final_answer)
        print("=============================================\n")

if __name__ == "__main__":
    main_search_loop()