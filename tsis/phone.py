import psycopg2
import json
import csv

conn = psycopg2.connect(
    dbname="mydb",
    user="postgres",
    password="13071307",
    host="localhost",
    port="5432"
)
cur = conn.cursor()

# ── helpers ──────────────────────────────────────────────────────────────────

def print_rows(rows):
    if not rows:
        print("  (no results)")
    for r in rows:
        print(" ", r)

# ══ 3.1  Extended Contact Model ══════════════════════════════════════════════

def add_phone_menu():
    name  = input("Contact name: ")
    phone = input("Phone number: ")
    ptype = input("Type (home/work/mobile): ").strip().lower()
    cur.execute("CALL add_phone(%s, %s, %s)", (name, phone, ptype))
    conn.commit()
    print("Phone added.")

def move_to_group_menu():
    name  = input("Contact name: ")
    group = input("Group (Family/Work/Friend/Other): ")
    cur.execute("CALL move_to_group(%s, %s)", (name, group))
    conn.commit()
    print("Moved to group.")

# ══ 3.2  Advanced Search & Filter ════════════════════════════════════════════

def filter_by_group():
    group = input("Group name: ")
    cur.execute("""
        SELECT c.name, c.email, c.birthday, g.name
        FROM contacts c
        JOIN groups g ON g.id = c.group_id
        WHERE g.name ILIKE %s
    """, (group,))
    print_rows(cur.fetchall())

def search_by_email():
    pattern = input("Email pattern: ")
    cur.execute("SELECT * FROM search_contacts(%s)", (pattern,))
    print_rows(cur.fetchall())

def sort_contacts():
    print("Sort by: 1-name  2-birthday  3-date added (id)")
    choice = input("Choice: ")
    col = {"1": "c.name", "2": "c.birthday", "3": "c.id"}.get(choice, "c.name")
    cur.execute(f"""
        SELECT c.name, c.email, c.birthday, g.name
        FROM contacts c
        LEFT JOIN groups g ON g.id = c.group_id
        ORDER BY {col}
    """)
    print_rows(cur.fetchall())

def paginate_menu():
    limit  = int(input("Limit: "))
    offset = int(input("Offset: "))
    while True:
        cur.execute("SELECT * FROM get_phonebook_paginated(%s, %s)", (limit, offset))
        rows = cur.fetchall()
        print_rows(rows)
        nav = input("next / prev / quit: ").strip().lower()
        if nav == "next":
            offset += limit
        elif nav == "prev":
            offset = max(0, offset - limit)
        else:
            break

# ══ 3.3  Import / Export ═════════════════════════════════════════════════════

def export_json():
    cur.execute("""
        SELECT c.name, c.email, c.birthday::text, g.name AS grp,
               COALESCE(
                   json_agg(json_build_object('phone', p.phone, 'type', p.type))
                   FILTER (WHERE p.id IS NOT NULL), '[]'
               ) AS phones
        FROM contacts c
        LEFT JOIN groups g  ON g.id = c.group_id
        LEFT JOIN phones p  ON p.contact_id = c.id
        GROUP BY c.name, c.email, c.birthday, g.name
    """)
    rows = cur.fetchall()
    data = [
        {"name": r[0], "email": r[1], "birthday": r[2], "group": r[3], "phones": r[4]}
        for r in rows
    ]
    fname = input("Output filename (e.g. contacts.json): ").strip()
    with open(fname, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Exported {len(data)} contacts to {fname}.")

def import_json():
    fname = input("JSON filename: ").strip()
    with open(fname, encoding="utf-8") as f:
        data = json.load(f)

    for entry in data:
        name = entry.get("name", "").strip()
        if not name:
            continue

        # check duplicate
        cur.execute("SELECT id FROM contacts WHERE name = %s", (name,))
        existing = cur.fetchone()
        if existing:
            action = input(f"'{name}' already exists. skip / overwrite? ").strip().lower()
            if action != "overwrite":
                continue
            cur.execute("UPDATE contacts SET email=%s, birthday=%s WHERE name=%s",
                        (entry.get("email"), entry.get("birthday"), name))
        else:
            cur.execute("INSERT INTO contacts(name, email, birthday) VALUES (%s,%s,%s)",
                        (name, entry.get("email"), entry.get("birthday")))

        conn.commit()

        # group
        if entry.get("group"):
            cur.execute("CALL move_to_group(%s, %s)", (name, entry["group"]))
            conn.commit()

        # phones
        for ph in entry.get("phones", []):
            cur.execute("CALL add_phone(%s, %s, %s)",
                        (name, ph.get("phone", ""), ph.get("type", "mobile")))
        conn.commit()

    print("Import done.")

def import_csv_extended():
    """CSV columns: name, phone, type, email, birthday, group"""
    fname = input("CSV filename: ").strip()
    valid, invalid = [], []

    with open(fname, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name  = row.get("name", "").strip()
            phone = row.get("phone", "").strip()
            ptype = row.get("type", "mobile").strip()
            email = row.get("email", "").strip() or None
            bday  = row.get("birthday", "").strip() or None
            group = row.get("group", "").strip() or None

            # basic validation
            if not name or not phone.lstrip("+").isdigit():
                invalid.append(row)
                continue
            valid.append((name, phone, ptype, email, bday, group))

    print(f"Valid: {len(valid)}, Invalid: {len(invalid)}")
    if invalid:
        print("Skipped rows:", invalid)

    for name, phone, ptype, email, bday, group in valid:
        cur.execute("SELECT id FROM contacts WHERE name=%s", (name,))
        if not cur.fetchone():
            cur.execute("INSERT INTO contacts(name, email, birthday) VALUES (%s,%s,%s)",
                        (name, email, bday))
            conn.commit()
        cur.execute("CALL add_phone(%s, %s, %s)", (name, phone, ptype))
        if group:
            cur.execute("CALL move_to_group(%s, %s)", (name, group))
        conn.commit()
    print("CSV import done.")

# ══ Main menu ════════════════════════════════════════════════════════════════

while True:
    print("""
 1  Search (name/email/phone)
 2  Upsert contact
 3  Insert many (with validation)
 4  Pagination (prev/next)
 5  Delete contact
 6  Add phone to contact
 7  Move contact to group
 8  Filter by group
 9  Search by email
10  Sort contacts
11  Export to JSON
12  Import from JSON
13  Import from CSV (extended)
 0  Exit""")

    choice = input("Choose: ").strip()

    if choice == "1":
        pattern = input("Search: ")
        cur.execute("SELECT * FROM search_contacts(%s)", (pattern,))
        print_rows(cur.fetchall())
    elif choice == "2":
        name  = input("Name: ")
        phone = input("Phone: ")
        cur.execute("CALL upsert_user(%s, %s)", (name, phone))
        conn.commit()
        print("Done")
    elif choice == "3":
        count = int(input("How many contacts? "))
        names, phones = [], []
        for i in range(count):
            names.append(input(f"  Name {i+1}: "))
            phones.append(input(f"  Phone {i+1}: "))
        cur.execute("CALL insert_many_users(%s::TEXT[], %s::TEXT[])", (names, phones))
        conn.commit()
        print("Done")
    elif choice == "4":
        paginate_menu()
    elif choice == "5":
        value = input("Name or phone to delete: ")
        cur.execute("CALL delete_user(%s)", (value,))
        conn.commit()
        print("Deleted")
    elif choice == "6":
        add_phone_menu()
    elif choice == "7":
        move_to_group_menu()
    elif choice == "8":
        filter_by_group()
    elif choice == "9":
        search_by_email()
    elif choice == "10":
        sort_contacts()
    elif choice == "11":
        export_json()
    elif choice == "12":
        import_json()
    elif choice == "13":
        import_csv_extended()
    elif choice == "0":
        break

cur.close()
conn.close()