Steps:

1. Create a local python enironment.
python -m venv env (for windows)
python3 -m venv env (for linux)

2. Activate the environment.
For Windows
cd to root folder
venv\Scripts\activate

For Linux
cd to root folder
venv\bin\activate

3. Install dependencies 
pip install -r requirements.txt

4. Data Ingestion and indexing (Skip if file upload code is done)
in terminal, root folder run
python src/ingestion.py
python index.src/py

5. Create frontend React App
In root folder
npx create-react-app my-app
cd my-app
npm start

6. Run backend (FastAPI)
uvicorn main:app --reload
