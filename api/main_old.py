# api/main.py (UPDATED for Dynamic Indexing)

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os
from dotenv import load_dotenv
import google.generativeai as genai
import chromadb
from typing import List, Dict, Any

# Import the refactored parsing logic
from src.ingestion import parse_spreadsheet_content, SpreadsheetRow # <- NEW IMPORT

# --- Pydantic Data Models ---
class SearchRequest(BaseModel):
    query: str

class SearchResult(BaseModel):
    query: str
    result: str
    context: List[Dict[str, Any]]

# NEW: Model to receive file content from the frontend
class FileDocument(BaseModel):
    file_name: str
    content: str # The raw text/CSV content of the file

class IndexRequest(BaseModel):
    documents: List[FileDocument]

# --- CONFIGURATION & INITIALIZATION ---
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found in .env file.")

CHROMA_PATH = "chroma_db"
COLLECTION_NAME = "spreadsheet_concepts"
EMBEDDING_MODEL = "models/text-embedding-004"
GENERATIVE_MODEL = "gemini-2.5-flash"
K_RESULTS = 15

# Global variables for client and collection
gemini_client = None
chroma_client = None
collection = None
collection_count = 0

# Initialize FastAPI app
app = FastAPI(title="Semantic Search API")

# Add CORS middleware for the React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- CORE FUNCTIONS (Loaded at startup) ---

@app.on_event("startup")
def initialize_clients():
    global gemini_client, chroma_client
    # Initialize Gemini API
    try:
        genai.configure(api_key=API_KEY)
        gemini_client = genai 
        print("Gemini API configured successfully.")
    except Exception as e:
        print(f"Error configuring Gemini API: {e}")

    # Initialize ChromaDB Client (The collection itself will be created/updated on /index)
    try:
        chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
        # Attempt to load collection if it exists
        try:
            load_collection_status()
        except Exception:
             print("ChromaDB client initialized. Collection will be created upon first upload.")
    except Exception as e:
        print(f"Error initializing ChromaDB client: {e}")

def load_collection_status():
    """Helper to check and set global collection status."""
    global collection, collection_count
    if chroma_client:
        collection = chroma_client.get_collection(name=COLLECTION_NAME)
        collection_count = collection.count()
        print(f"ChromaDB collection loaded. Indexed concepts: {collection_count}")
    else:
        collection = None
        collection_count = 0
        
# Moved outside @app.on_event so it can be called by /index
def embed_query(query: str, model: str = EMBEDDING_MODEL):
    """Generates the vector embedding for the user's search query."""
    if not gemini_client:
        raise HTTPException(status_code=500, detail="Gemini API not initialized.")
    try:
        response = gemini_client.embed_content(
            model=model,
            content=query
        )
        return response['embedding']
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Embedding error: {e}")

def query_vector_db(query_embedding): 
    """Performs the vector search against the ChromaDB collection."""
    if collection is None or collection_count == 0:
        raise HTTPException(status_code=503, detail="Database not initialized or empty. Please upload and index data first.")
        
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=K_RESULTS,
        include=['documents', 'metadatas']
    )
    return results['documents'][0], results['metadatas'][0]

def synthesize_answer(query: str, retrieved_context: list, retrieved_metadata: list) -> str:
    """Uses the Gemini model to generate a natural language answer based on context."""
    
    # ... (synthesize_answer function remains the same) ...
    formatted_context = []
    for doc, meta in zip(retrieved_context, retrieved_metadata):
        formatted_context.append(f"* Source: **{meta.get('sheet', 'N/A')}** | Metric: **{meta.get('header', 'N/A')}** | Context: {doc}")
        
    context_str = "\n".join(formatted_context)
    
    # Use your improved system instruction
    full_prompt = (
        "You are a semantic search assistant for large spreadsheets. Your task is to use the "
        "provided context snippets (retrieved from a vector database) to answer the user's "
        "natural language query about the spreadsheet data. "
        "**Crucially, if the query requires a comparison (e.g., 'best', 'highest', 'who') or a simple calculation (e.g., percentage, total), you MUST perform that calculation/ranking based on the provided context before generating the final answer.** "
        "Only use the information provided in the context. If the context does not contain the answer, state that you cannot find the relevant information. "
        "Use relevant symbols like percentage(%) etc, wherever it is required."
        "Structure your answer clearly by grouping information by source sheet.\n\n"
        
        f"User Query: {query}\n\n"
        f"--- CONTEXT SNIPPETS ---\n"
        f"{context_str}\n\n"
        f"Please synthesize the answer to the User Query using ONLY the context provided above. "
        f"Provide the specific sheet and metric name for each piece of information."
    )

    try:
        model = genai.GenerativeModel(model_name=GENERATIVE_MODEL)
        response = model.generate_content(contents=[full_prompt])
        return response.text
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Synthesis error: {e}")
        

# --- NEW API ENDPOINT FOR INDEXING ---

@app.post("/index")
def index_data(request: IndexRequest):
    """
    Receives document content from the frontend, parses it, creates embeddings,
    and indexes the data into a new ChromaDB collection.
    """
    global collection, collection_count
    
    if not chroma_client:
        raise HTTPException(status_code=500, detail="ChromaDB client is not initialized.")
        
    all_semantic_rows: List[SpreadsheetRow] = []
    
    # 1. Parse Data from all received documents
    for doc in request.documents:
        parsed_rows = parse_spreadsheet_content(doc.file_name, doc.content)
        all_semantic_rows.extend(parsed_rows)

    if not all_semantic_rows:
        return {"status": "error", "message": "No data rows were successfully parsed from the uploaded files."}

    # 2. Prepare Data for Indexing
    documents = [row.semantic_text for row in all_semantic_rows]
    metadatas = [row.to_dict()['metadata'] for row in all_semantic_rows]
    ids = [f"doc_{i}" for i in range(len(all_semantic_rows))]

    # 3. Create/Replace Collection
    try:
        # Delete old collection if it exists
        try:
            chroma_client.delete_collection(name=COLLECTION_NAME)
        except:
            pass 
            
        # Create new collection
        collection = chroma_client.create_collection(name=COLLECTION_NAME)

        # 4. Generate Embeddings and Index (Batched)
        BATCH_SIZE = 50 
        
        for i in range(0, len(documents), BATCH_SIZE):
            batch_docs = documents[i:i + BATCH_SIZE]
            batch_metadatas = metadatas[i:i + BATCH_SIZE]
            batch_ids = ids[i:i + BATCH_SIZE]
            
            # Generate embeddings for the batch
            embeddings_response = gemini_client.embed_content( 
                model=EMBEDDING_MODEL, 
                content=batch_docs
            )
            embeddings = embeddings_response['embedding']

            collection.add(
                embeddings=embeddings,
                documents=batch_docs,
                metadatas=batch_metadatas,
                ids=batch_ids
            )

        collection_count = collection.count()
        print(f"Indexing Complete. Indexed {collection_count} total concepts.")
        
        return {"status": "success", "indexed_concepts": collection_count, "message": "Files successfully uploaded and indexed."}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Indexing failed: {e}")


# --- API ENDPOINTS (REMAINING) ---

@app.get("/status")
def get_status():
    # Update status check to be dynamic
    load_collection_status()
    return {"status": "ok", "indexed_concepts": collection_count}

@app.post("/search", response_model=SearchResult)
def search_data(request: SearchRequest):
    """
    Performs the full RAG pipeline: embeds the query, searches ChromaDB, and synthesizes the answer.
    """
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    # 1. Embed Query
    query_vector = embed_query(query)

    # 2. Query Vector DB
    # This function now correctly raises 503 if the database is empty (not indexed)
    retrieved_docs, retrieved_metadatas = query_vector_db(query_vector)
    
    # 3. Synthesize Answer
    final_answer = synthesize_answer(query, retrieved_docs, retrieved_metadatas)

    # 4. Format Context for Frontend
    context_list = []
    for doc, meta in zip(retrieved_docs, retrieved_metadatas):
        context_list.append({
            "sheet": meta.get('sheet', 'N/A'),
            "metric": meta.get('header', 'N/A'),
            "snippet": doc
        })
        
    return SearchResult(
        query=query,
        result=final_answer,
        context=context_list
    )