# index_data.py
import os
import glob
from dotenv import load_dotenv
from typing import List, Any
import google.generativeai as genai
import chromadb

# Assuming your SpreadsheetRow and SheetParser classes are saved in ingestion.py
from ingestion import SheetParser 

# --- CONFIGURATION ---
# Load environment variables from .env
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

# Check for API Key
if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found in .env file. Please check your .env file.")

# --- Initialize Gemini API (FIXED) ---
try:
    genai.configure(api_key=API_KEY)
    gemini_client = genai 
    print("Gemini API configured successfully.")
except Exception as e:
    print(f"Error configuring Gemini API: {e}")
    gemini_client = None

# ChromaDB Setup
CHROMA_PATH = "chroma_db"
COLLECTION_NAME = "spreadsheet_concepts"

# --- HELPER FUNCTION ---
# FIX APPLIED: Removed .embeddings
def get_embedding(text: str) -> List[float]:
    """Generates the vector embedding for a given text using the Gemini API."""
    if not gemini_client:
        raise ConnectionError("Gemini API not configured. Check your API key.")
    
    response = gemini_client.embed_content( # <--- FIX HERE
        model="models/text-embedding-004", 
        content=text # Pass text directly
    )
    return response['embedding']

# --- MAIN INDEXING FUNCTION ---

def index_spreadsheet_data():
    """Parses all Excel files, converts content to embeddings, and indexes in ChromaDB."""
    
    # 1. Initialize ChromaDB
    chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
    try:
        chroma_client.delete_collection(name=COLLECTION_NAME)
    except:
        pass 
        
    collection = chroma_client.create_collection(name=COLLECTION_NAME)

    # 2. Find all data files (EXPLICIT PATHS - Confirmed working in last step)
    BASE_DIR = os.path.join(os.getcwd(), 'data')
    data_files = [
        os.path.join(BASE_DIR, '[Test] FInancial Model.xlsx'),
        os.path.join(BASE_DIR, '[Test] Sales Dashboard.xlsx')
    ]
    
    final_data_files = [f for f in data_files if os.path.exists(f)]

    if not final_data_files:
        print("CRITICAL ERROR: Explicit file paths failed.")
        print("The two required Excel files could not be found, even with exact paths.")
        return

    all_semantic_rows = []
    
    # 3. Parse Data from all files
    for filepath in final_data_files:
        parser = SheetParser(filepath)
        parsed_rows = parser.parse()
        all_semantic_rows.extend(parsed_rows)
        print(f"Parsed {len(parsed_rows)} total rows from {os.path.basename(filepath)}")

    if not all_semantic_rows:
        print("No rows were successfully parsed. Exiting indexing.")
        return

    print(f"\nTotal rows ready for indexing: {len(all_semantic_rows)}")
    
    # 4. Generate Embeddings and Index (Batched for efficiency)
    
    documents = [row.semantic_text for row in all_semantic_rows]
    metadatas = [row.to_dict()['metadata'] for row in all_semantic_rows]
    ids = [f"doc_{i}" for i in range(len(all_semantic_rows))]

    print("Generating embeddings via Gemini API (Batched)...")
    
    BATCH_SIZE = 50 
    
    for i in range(0, len(documents), BATCH_SIZE):
        batch_docs = documents[i:i + BATCH_SIZE]
        batch_metadatas = metadatas[i:i + BATCH_SIZE]
        batch_ids = ids[i:i + BATCH_SIZE]
        
        try:
            # Generate embeddings for the batch using a single API call
            # FIX APPLIED: Removed .embeddings
            embeddings_response = gemini_client.embed_content( # <--- FIX HERE
                model="models/text-embedding-004", 
                content=batch_docs
            )
            embeddings = embeddings_response['embedding']

            collection.add(
                embeddings=embeddings,
                documents=batch_docs,
                metadatas=batch_metadatas,
                ids=batch_ids
            )
            print(f"Indexed batch {i//BATCH_SIZE + 1} ({len(batch_docs)} rows).")

        except Exception as e:
            print(f"An error occurred during indexing batch {i//BATCH_SIZE + 1}: {e}")
            break 

    print(f"\n--- Indexing Complete! Successfully indexed {collection.count()} total concepts. ---")


if __name__ == "__main__":
    index_spreadsheet_data()