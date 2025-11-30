# check_data.py

import os

DATA_DIR = os.path.join(os.getcwd(), "data")

print(f"Current Working Directory: {os.getcwd()}")
print(f"Looking for data directory at: {DATA_DIR}")
print("---")

if not os.path.exists(DATA_DIR):
    print("🔴 ERROR: 'data/' directory DOES NOT EXIST.")
    print("ACTION: Create a folder named 'data' inside your current directory.")
else:
    print("🟢 'data/' directory exists.")
    xlsx_files = [
        f for f in os.listdir(DATA_DIR)
        if f.lower().endswith((".xlsx", ".xls"))
    ]

    if not xlsx_files:
        print("🔴 No Excel files (.xlsx / .xls) found in 'data' folder.")
        print("ACTION: Move your Excel files into the 'data' folder.")
    else:
        print("🟢 Found the following Excel files:")
        for f in xlsx_files:
            print(f"   • {f}")

        print(
            "\n✅ You can now either:\n"
            "  - Run `python index_data.py` to index these files via the API, OR\n"
            "  - Use the React frontend upload to send them directly."
        )
