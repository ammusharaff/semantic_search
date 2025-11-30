import os

# Define the expected path and file names
expected_dir = os.path.join(os.getcwd(), 'data')
expected_files = [
    '[Test] FInancial Model.xlsx',
    '[Test] Sales Dashboard.xlsx'
]

print(f"Current Working Directory: {os.getcwd()}")
print(f"Looking for data directory at: {expected_dir}")
print("---")

if not os.path.exists(expected_dir):
    print("🔴 ERROR: 'data/' directory DOES NOT EXIST.")
    print("ACTION: Create a folder named 'data' inside your current directory.")
else:
    print("🟢 'data/' directory exists.")
    all_found = True
    for file in expected_files:
        full_path = os.path.join(expected_dir, file)
        if os.path.exists(full_path):
            print(f"🟢 FOUND: {file}")
        else:
            print(f"🔴 MISSING: {file}")
            all_found = False

    if all_found:
        print("\n✅ Success! All files are in place. Now run the indexer.")
    else:
        print("\nACTION: Check the file names (including capitalization and spacing) and move them to the 'data' folder.")