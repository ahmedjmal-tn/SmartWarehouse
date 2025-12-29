import mysql.connector
import os
import datetime
import hashlib
import secrets
import re
from dotenv import load_dotenv

load_dotenv()

def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "smart_warehouse"),
        buffered=True # Fixes 'Unread result found'
    )

def init_db():
    temp_conn = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "")
    )
    cursor = temp_conn.cursor()
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS {os.getenv('DB_NAME', 'smart_warehouse')}")
    temp_conn.close()

    conn = get_db_connection()
    cursor = conn.cursor()
    
    # --- SCHEMA DEFINITION ---
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS user ("
        "idUser INT PRIMARY KEY, "
        "email VARCHAR(100), "
        "motpass VARCHAR(100)"
        ")"
    )
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS client (
        idClient INT PRIMARY KEY,
        nom VARCHAR(100),
        adresse TEXT,
        telephone VARCHAR(20),
        idUser INT,
        FOREIGN KEY (idUser) REFERENCES user(idUser)
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS camion (
        idCamion INT PRIMARY KEY,
        type VARCHAR(50),
        plaque VARCHAR(20),
        idClient INT,
        FOREIGN KEY (idClient) REFERENCES client(idClient)
    )
    """)
    cursor.execute("CREATE TABLE IF NOT EXISTS gerant (idGerant INT PRIMARY KEY, nom VARCHAR(100))")
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS depot (
        idDepot INT PRIMARY KEY,
        nom VARCHAR(100),
        adresse TEXT,
        idGerant INT,
        FOREIGN KEY (idGerant) REFERENCES gerant(idGerant)
    )
    """)
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS produit ("
        "idProduit INT PRIMARY KEY, "
        "nom VARCHAR(100), "
        "Quantite INT, "
        "prix DECIMAL(10,2), "
        "seuil INT DEFAULT 20)"
    )
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS commande (
        idCommande INT PRIMARY KEY,
        idClient INT,
        idProduit INT,
        idDepot INT,
        quantite INT DEFAULT 0,
        dateCommande DATE,
        statut VARCHAR(30),
        FOREIGN KEY (idClient) REFERENCES client(idClient),
        FOREIGN KEY (idProduit) REFERENCES produit(idProduit),
        FOREIGN KEY (idDepot) REFERENCES depot(idDepot)
    )
    """)

    # --- MASSIVE DATA SEEDING (FROM DUMP) ---
    
    # 1. Users
    users = [(i, f"client{i}@mail.com", "pass123") for i in range(1, 51)]
    cursor.executemany("INSERT IGNORE INTO user (idUser, email, motpass) VALUES (%s, %s, %s)", users)

    # 2. Gerants
    gerants = [(1, 'Gérard Dupont'), (2, 'Sami Trabelsi'), (3, 'Nour Gharbi'), (4, 'Ali Miled'), (5, 'Sonia Lahmar')]
    cursor.executemany("INSERT IGNORE INTO gerant (idGerant, nom) VALUES (%s, %s)", gerants)

    # 3. Depots
    depots = [
        (1, 'Dépôt Nord', 'Ariana', 1), (2, 'Dépôt Sud', 'Sfax', 2),
        (3, 'Dépôt Est', 'Sousse', 3), (4, 'Dépôt Ouest', 'Le Kef', 4), (5, 'Dépôt Central', 'Tunis', 5)
    ]
    cursor.executemany("INSERT IGNORE INTO depot (idDepot, nom, adresse, idGerant) VALUES (%s, %s, %s, %s)", depots)

    # 4. Clients (Subset for brevity, but enough to make it feel full)
    clients_data = [
        (1, 'Client Alpha', 'Rue Carthage', '20010001', 1),
        (2, 'Client Beta', 'Rue Bourguiba', '20010002', 2),
        (3, 'Client Gamma', 'Rue Monastir', '20010003', 3),
        (4, 'Client Delta', 'Rue Bizerte', '20010004', 4),
        (5, 'Client Epsilon', 'Rue El Mourouj', '20010005', 5),
        (6, 'Client Zeta', 'Rue Ariana', '20010006', 6),
        (7, 'Client Eta', 'Rue Sfax', '20010007', 7),
        (8, 'Client Theta', 'Rue Sousse', '20010008', 8),
        (15, 'Client Omicron', 'Rue Béja', '20010015', 15),
        (24, 'Client Omega', 'Rue Tataouine', '20010024', 24)
    ]
    cursor.executemany("INSERT IGNORE INTO client (idClient, nom, adresse, telephone, idUser) VALUES (%s, %s, %s, %s, %s)", clients_data)

    # 5. Camions
    camions = [
        (1, 'Camion benne', '145 تونس 4862', 1),
        (2, 'Camion plateau', '302 تونس 1598', 2),
        (3, 'Camion frigorifique', '137 تونس 7481', 3),
        (4, 'Camion citerne', '410 تونس 2649', 4),
        (7, 'Camion fourgon', '111 تونس 8801', 7)
    ]
    cursor.executemany("INSERT IGNORE INTO camion (idCamion, type, plaque, idClient) VALUES (%s, %s, %s, %s)", camions)

    # 6. Produits
    produits = [
        (1, 'Cartons A4', 500, 15.00), (2, 'Claviers USB', 120, 35.00), (3, 'Souris Optiques', 140, 25.00),
        (5, 'Toners', 80, 120.00), (6, 'Écrans LED 24 pouces', 60, 300.00), (25, 'Climatiseurs portables', 10, 1450.00)
    ]
    cursor.executemany("INSERT IGNORE INTO produit (idProduit, nom, Quantite, prix) VALUES (%s, %s, %s, %s)", produits)

    # 7. Commandes
    commandes = [
        (1, 1, 3, 1, '2025-11-10', 'terminée'),
        (2, 2, 7, 2, '2025-12-03', 'en cours'),
        (3, 3, 12, 3, '2025-10-05', 'en attente'),
        (10, 10, 25, 5, '2025-11-13', 'en cours'),
        (20, 15, 1, 5, '2025-10-23', 'terminée')
    ]
    # Note: I used idClient=15 for order 20 to match my seeded clients
    cursor.executemany("INSERT IGNORE INTO commande (idCommande, idClient, idProduit, idDepot, dateCommande, statut) VALUES (%s, %s, %s, %s, %s, %s)", commandes)

    conn.commit()
    conn.close()
    print("✨ La base de données est maintenant riche en données réelles !")

def get_complete_arrival_info(plaque: str):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    query = """
    SELECT com.idCommande, cam.type as camion_type, cl.nom as client_nom, cl.telephone, 
           com.statut as commande_statut, com.dateCommande, com.quantite as quantite_commande,
           p.nom as produit_nom, p.Quantite as stock_disponible,
           d.nom as depot_nom
    FROM camion cam
    JOIN client cl ON cam.idClient = cl.idClient
    LEFT JOIN commande com ON cl.idClient = com.idClient
    LEFT JOIN produit p ON com.idProduit = p.idProduit
    LEFT JOIN depot d ON com.idDepot = d.idDepot
    WHERE cam.plaque = %s OR cam.plaque LIKE %s
    LIMIT 1
    """
    cursor.execute(query, (plaque, f"%{plaque}%"))
    result = cursor.fetchone()
    conn.close()
    return result

def get_truck_by_plate(plaque: str):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    normalized = plaque.replace(" ", "").replace("-", "")
    like_digits = f"%{normalized}%"
    query = """
    SELECT cam.idCamion, cam.type as camion_type, cam.plaque, cam.idClient,
           cl.nom as client_nom, cl.telephone
    FROM camion cam
    JOIN client cl ON cam.idClient = cl.idClient
    WHERE REPLACE(REPLACE(cam.plaque, ' ', ''), '-', '') = %s
       OR REPLACE(REPLACE(cam.plaque, ' ', ''), '-', '') LIKE %s
    LIMIT 1
    """
    cursor.execute(query, (normalized, like_digits))
    result = cursor.fetchone()
    conn.close()
    return result

def list_orders_by_client_id(client_id: int, limit: int = 3):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    query = """
    SELECT com.idCommande, com.statut as commande_statut, com.dateCommande,
           com.quantite as quantite_commande,
           p.nom as produit_nom, p.Quantite as stock_disponible,
           d.nom as depot_nom
    FROM commande com
    LEFT JOIN produit p ON com.idProduit = p.idProduit
    LEFT JOIN depot d ON com.idDepot = d.idDepot
    WHERE com.idClient = %s
    ORDER BY com.dateCommande DESC
    LIMIT %s
    """
    cursor.execute(query, (client_id, limit))
    results = cursor.fetchall()
    conn.close()
    return results

def get_active_order_by_client_id(client_id: int):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    query = """
    SELECT com.idCommande, com.statut as commande_statut, com.dateCommande,
           com.quantite as quantite_commande,
           p.nom as produit_nom, p.Quantite as stock_disponible,
           d.nom as depot_nom
    FROM commande com
    LEFT JOIN produit p ON com.idProduit = p.idProduit
    LEFT JOIN depot d ON com.idDepot = d.idDepot
    WHERE com.idClient = %s AND com.statut IN ('en cours', 'en attente')
    ORDER BY com.dateCommande DESC
    LIMIT 1
    """
    cursor.execute(query, (client_id,))
    result = cursor.fetchone()
    conn.close()
    return result

def update_order_status(idCommande: int, new_status: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE commande SET statut = %s WHERE idCommande = %s", (new_status, idCommande))
    conn.commit()
    conn.close()
    print(f"✅ Commande #{idCommande} mise à jour : {new_status}")

def update_stock(idProduit: int, quantity_change: int):
    """
    quantity_change can be positive (delivery) or negative (pickup)
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE produit SET Quantite = Quantite + %s WHERE idProduit = %s", (quantity_change, idProduit))
    conn.commit()
    conn.close()
    print(f"📦 Stock Produit #{idProduit} mis à jour (Variation: {quantity_change})")

def get_order_by_id(order_id: int):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    query = """
    SELECT com.idCommande, com.statut as commande_statut, com.dateCommande,
           com.quantite as quantite_commande,
           cl.nom as client_nom, p.nom as produit_nom, p.Quantite as stock_disponible,
           d.nom as depot_nom
    FROM commande com
    JOIN client cl ON com.idClient = cl.idClient
    LEFT JOIN produit p ON com.idProduit = p.idProduit
    LEFT JOIN depot d ON com.idDepot = d.idDepot
    WHERE com.idCommande = %s
    LIMIT 1
    """
    cursor.execute(query, (order_id,))
    result = cursor.fetchone()
    conn.close()
    return result

def list_orders_by_client(client_name: str, limit: int = 3):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    query = """
    SELECT com.idCommande, com.statut as commande_statut, com.dateCommande,
           com.quantite as quantite_commande,
           cl.nom as client_nom, p.nom as produit_nom, p.Quantite as stock_disponible,
           d.nom as depot_nom
    FROM client cl
    LEFT JOIN commande com ON cl.idClient = com.idClient
    LEFT JOIN produit p ON com.idProduit = p.idProduit
    LEFT JOIN depot d ON com.idDepot = d.idDepot
    WHERE cl.nom LIKE %s
    ORDER BY com.dateCommande DESC
    LIMIT %s
    """
    cursor.execute(query, (f"%{client_name}%", limit))
    results = cursor.fetchall()
    conn.close()
    return results

def _normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def _resolve_client_id(cursor, client_name: str):
    if not client_name:
        return None
    cursor.execute("SELECT idClient FROM client WHERE nom = %s LIMIT 1", (client_name,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute("SELECT idClient FROM client WHERE nom LIKE %s LIMIT 1", (f"%{client_name}%",))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute("SELECT idClient, nom FROM client")
    rows = cursor.fetchall()
    target = _normalize_text(client_name)
    for client_id, name in rows:
        if _normalize_text(name) == target:
            return client_id
    return None


def _resolve_product_row(cursor, product_name: str):
    if not product_name:
        return None
    cursor.execute(
        "SELECT idProduit, nom, Quantite, seuil FROM produit WHERE nom = %s LIMIT 1",
        (product_name,),
    )
    row = cursor.fetchone()
    if row:
        return row
    cursor.execute(
        "SELECT idProduit, nom, Quantite, seuil FROM produit WHERE nom LIKE %s LIMIT 1",
        (f"%{product_name}%",),
    )
    row = cursor.fetchone()
    if row:
        return row
    cursor.execute("SELECT idProduit, nom, Quantite, seuil FROM produit")
    rows = cursor.fetchall()
    target = _normalize_text(product_name)
    for row in rows:
        if _normalize_text(row[1]) == target:
            return row
    return None


def create_new_order(client_name: str, product_name: str, quantity: int, order_date: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # 1. Find Client ID
        if not client_name:
            return {"error": "client_not_found"}
        client_id = _resolve_client_id(cursor, client_name)
        if not client_id:
            return {"error": "client_not_found"}

        # 2. Find Product ID + Stock
        product = _resolve_product_row(cursor, product_name)
        if not product:
            return {"error": "product_not_found"}

        product_id, _product_name, stock, _threshold = product
        stock_value = int(stock or 0)

        # 3. Validate order data
        if quantity is None or quantity <= 0:
            return {"error": "invalid_quantity"}
        if not order_date:
            return {"error": "invalid_date"}
        try:
            parsed_date = datetime.datetime.strptime(order_date, "%Y-%m-%d").date()
        except ValueError:
            return {"error": "invalid_date"}

        # 4. Check stock
        if quantity > stock_value:
            return {"error": "insufficient_stock", "available_stock": stock_value}

        # 5. Create Order + Update Stock
        new_id = int(datetime.datetime.now().timestamp()) # Simple unique ID for demo
        cursor.execute(
            """
            INSERT INTO commande (idCommande, idClient, idProduit, idDepot, quantite, dateCommande, statut)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (new_id, client_id, product_id, 5, quantity, parsed_date, "en attente"),
        )
        cursor.execute(
            "UPDATE produit SET Quantite = Quantite - %s WHERE idProduit = %s",
            (quantity, product_id),
        )

        conn.commit()
        return {"order_id": new_id, "remaining_stock": stock_value - quantity}
    except Exception:
        conn.rollback()
        return {"error": "db_error"}
    finally:
        conn.close()


def get_client_by_user_id(user_id: int):
    """Return client info for a given authenticated user id (idUser)."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT idClient, nom, adresse, telephone, idUser FROM client WHERE idUser = %s LIMIT 1",
            (user_id,),
        )
        return cursor.fetchone()
    finally:
        conn.close()


def create_new_order_by_client_id(client_id: int, product_name: str, quantity: int, order_date: str):
    """Create an order for a known client id (preferred for authenticated clients)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT idClient FROM client WHERE idClient = %s LIMIT 1", (client_id,))
        client = cursor.fetchone()
        if not client:
            return {"error": "client_not_found"}

        product = _resolve_product_row(cursor, product_name)
        if not product:
            return {"error": "product_not_found"}

        product_id, _product_name, stock, _threshold = product
        stock_value = int(stock or 0)

        if quantity is None or quantity <= 0:
            return {"error": "invalid_quantity"}
        if not order_date:
            return {"error": "invalid_date"}
        try:
            parsed_date = datetime.datetime.strptime(order_date, "%Y-%m-%d").date()
        except ValueError:
            return {"error": "invalid_date"}

        if quantity > stock_value:
            return {"error": "insufficient_stock", "available_stock": stock_value}

        new_id = int(datetime.datetime.now().timestamp())
        cursor.execute(
            """
            INSERT INTO commande (idCommande, idClient, idProduit, idDepot, quantite, dateCommande, statut)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (new_id, client_id, product_id, 5, quantity, parsed_date, "en attente"),
        )
        cursor.execute(
            "UPDATE produit SET Quantite = Quantite - %s WHERE idProduit = %s",
            (quantity, product_id),
        )
        conn.commit()
        return {"order_id": new_id, "remaining_stock": stock_value - quantity}
    except Exception:
        conn.rollback()
        return {"error": "db_error"}
    finally:
        conn.close()


def create_product(name: str, quantity: int, price: float, threshold: int = 20):
    if not name:
        return {"error": "missing_name"}
    if quantity is None or quantity < 0:
        return {"error": "invalid_quantity"}
    if price is None or price < 0:
        return {"error": "invalid_price"}

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT idProduit FROM produit WHERE nom = %s LIMIT 1", (name,))
        if cursor.fetchone():
            return {"error": "product_exists"}

        new_id = _next_int_id(cursor, "produit", "idProduit")
        cursor.execute(
            "INSERT INTO produit (idProduit, nom, Quantite, prix, seuil) VALUES (%s, %s, %s, %s, %s)",
            (new_id, name, int(quantity), float(price), int(threshold)),
        )
        conn.commit()
        return {"product_id": new_id}
    except Exception:
        conn.rollback()
        return {"error": "db_error"}
    finally:
        conn.close()


def update_product(name: str, quantity: int | None = None, price: float | None = None, threshold: int | None = None):
    if not name:
        return {"error": "missing_name"}
    if quantity is None and price is None and threshold is None:
        return {"error": "missing_fields"}

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        product = _resolve_product_row(cursor, name)
        if not product:
            return {"error": "product_not_found"}
        product_id = product[0]

        updates = []
        params = []
        if quantity is not None:
            if quantity < 0:
                return {"error": "invalid_quantity"}
            updates.append("Quantite = %s")
            params.append(int(quantity))
        if price is not None:
            if price < 0:
                return {"error": "invalid_price"}
            updates.append("prix = %s")
            params.append(float(price))
        if threshold is not None:
            if threshold < 0:
                return {"error": "invalid_threshold"}
            updates.append("seuil = %s")
            params.append(int(threshold))

        if not updates:
            return {"error": "missing_fields"}

        params.append(product_id)
        cursor.execute(f"UPDATE produit SET {', '.join(updates)} WHERE idProduit = %s", params)
        conn.commit()
        return {"product_id": product_id}
    except Exception:
        conn.rollback()
        return {"error": "db_error"}
    finally:
        conn.close()


def delete_product(name: str):
    if not name:
        return {"error": "missing_name"}
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        product = _resolve_product_row(cursor, name)
        if not product:
            return {"error": "product_not_found"}
        product_id = product[0]
        cursor.execute("DELETE FROM produit WHERE idProduit = %s", (product_id,))
        conn.commit()
        return {"product_id": product_id}
    except Exception:
        conn.rollback()
        return {"error": "db_error"}
    finally:
        conn.close()


def create_client_profile(name: str, address: str | None = None, phone: str | None = None, email: str | None = None):
    if not name:
        return {"error": "missing_name"}
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT idClient FROM client WHERE nom = %s LIMIT 1", (name,))
        if cursor.fetchone():
            return {"error": "client_exists"}

        user_id = None
        if email:
            cursor.execute("SELECT idUser FROM user WHERE email = %s LIMIT 1", (email,))
            if cursor.fetchone():
                return {"error": "email_exists"}
            user_id = _next_int_id(cursor, "user", "idUser")
            cursor.execute(
                "INSERT INTO user (idUser, email, motpass) VALUES (%s, %s, %s)",
                (user_id, email, "pass123"),
            )

        client_id = _next_int_id(cursor, "client", "idClient")
        cursor.execute(
            "INSERT INTO client (idClient, nom, adresse, telephone, idUser) VALUES (%s, %s, %s, %s, %s)",
            (client_id, name, address or "", phone or "", user_id),
        )
        conn.commit()
        return {"client_id": client_id, "user_id": user_id}
    except Exception:
        conn.rollback()
        return {"error": "db_error"}
    finally:
        conn.close()


def create_truck(plate: str, truck_type: str, client_name: str | None = None, client_id: int | None = None):
    if not plate:
        return {"error": "missing_plate"}
    if not truck_type:
        return {"error": "missing_type"}
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        normalized = re.sub(r"[^A-Za-z0-9]", "", plate)
        cursor.execute(
            "SELECT idCamion FROM camion WHERE REPLACE(REPLACE(plaque, ' ', ''), '-', '') = %s LIMIT 1",
            (normalized,),
        )
        if cursor.fetchone():
            return {"error": "truck_exists"}

        resolved_client_id = client_id
        if not resolved_client_id and client_name:
            resolved_client_id = _resolve_client_id(cursor, client_name)
        if not resolved_client_id:
            return {"error": "client_not_found"}

        new_id = _next_int_id(cursor, "camion", "idCamion")
        cursor.execute(
            "INSERT INTO camion (idCamion, type, plaque, idClient) VALUES (%s, %s, %s, %s)",
            (new_id, truck_type, plate, resolved_client_id),
        )
        conn.commit()
        return {"truck_id": new_id}
    except Exception:
        conn.rollback()
        return {"error": "db_error"}
    finally:
        conn.close()


def list_late_trucks(limit: int = 5, days_overdue: int = 0):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT cam.plaque, cam.type as camion_type, cl.nom as client_nom,
                   com.idCommande, com.dateCommande, com.statut as commande_statut
            FROM commande com
            JOIN client cl ON com.idClient = cl.idClient
            LEFT JOIN camion cam ON cam.idClient = cl.idClient
            WHERE com.statut IN ('en cours', 'en attente')
              AND com.dateCommande < DATE_SUB(CURDATE(), INTERVAL %s DAY)
            ORDER BY com.dateCommande ASC
            LIMIT %s
            """,
            (days_overdue, limit),
        )
        return cursor.fetchall()
    finally:
        conn.close()

def list_clients():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT nom FROM client")
    clients = [row[0] for row in cursor.fetchall()]
    conn.close()
    return clients

def list_products():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT nom, Quantite, prix, seuil FROM produit")
        rows = cursor.fetchall()
        products = [
            {
                "name": row[0],
                "stock": row[1],
                "price": float(row[2]),
                "threshold": row[3],
            }
            for row in rows
        ]
        return products
    except Exception:
        cursor.execute("SELECT nom, Quantite, prix FROM produit")
        rows = cursor.fetchall()
        products = [
            {
                "name": row[0],
                "stock": row[1],
                "price": float(row[2]),
                "threshold": 20,
            }
            for row in rows
        ]
        return products
    finally:
        conn.close()

def create_new_client(name: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # 1. Create a dummy user for this client first
        new_id = int(datetime.datetime.now().timestamp()) % 100000 
        cursor.execute("INSERT INTO user (idUser, email, motpass) VALUES (%s, %s, %s)", 
                       (new_id, f"{name.lower().replace(' ', '')}@mail.com", "pass123"))
        
        # 2. Create the client
        cursor.execute("INSERT INTO client (idClient, nom, adresse, telephone, idUser) VALUES (%s, %s, %s, %s, %s)", 
                       (new_id, name, "Nouvel Entrepôt", "00000000", new_id))
        conn.commit()
        return new_id
    except Exception as e:
        print(f"❌ DB Error: {e}")
        return None
    finally:
        conn.close()

def ensure_order_columns():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SHOW TABLES LIKE 'commande'")
        if not cursor.fetchone():
            return
        cursor.execute("SHOW COLUMNS FROM commande LIKE 'quantite'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE commande ADD COLUMN quantite INT DEFAULT 0")
            conn.commit()
    finally:
        conn.close()

def ensure_product_columns():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SHOW TABLES LIKE 'produit'")
        if not cursor.fetchone():
            return
        cursor.execute("SHOW COLUMNS FROM produit LIKE 'seuil'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE produit ADD COLUMN seuil INT DEFAULT 20")
            conn.commit()
    finally:
        conn.close()


def ensure_user_constraints():
    """Ensure `user` table has minimal constraints (unique email)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SHOW TABLES LIKE 'user'")
        if not cursor.fetchone():
            return

        # Make email unique when possible (ignore if it already exists or fails).
        try:
            cursor.execute("SHOW INDEX FROM user WHERE Key_name = 'uniq_user_email'")
            if not cursor.fetchone():
                cursor.execute("ALTER TABLE user ADD UNIQUE KEY uniq_user_email (email)")
        except Exception:
            pass

        conn.commit()
    finally:
        conn.close()


def cleanup_user_columns(drop_columns: bool = False) -> None:
    """Optional cleanup: remove legacy columns from `user` (nom/company/role).

    This is destructive. Set drop_columns=True only if you're sure.
    """
    if not drop_columns:
        return

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SHOW TABLES LIKE 'user'")
        if not cursor.fetchone():
            return

        for col in ("nom", "company", "role"):
            try:
                cursor.execute(f"SHOW COLUMNS FROM user LIKE '{col}'")
                if cursor.fetchone():
                    cursor.execute(f"ALTER TABLE user DROP COLUMN {col}")
            except Exception:
                # Ignore if column is missing or cannot be dropped.
                pass
        conn.commit()
    finally:
        conn.close()


def _gerant_has_user_column(cursor) -> bool:
    try:
        cursor.execute("SHOW COLUMNS FROM gerant LIKE 'idUser'")
        return cursor.fetchone() is not None
    except Exception:
        return False


def _fetch_gerant_by_user(cursor, user_id: int):
    if _gerant_has_user_column(cursor):
        cursor.execute("SELECT nom FROM gerant WHERE idUser = %s LIMIT 1", (user_id,))
    else:
        cursor.execute("SELECT nom FROM gerant WHERE idGerant = %s LIMIT 1", (user_id,))
    return cursor.fetchone()


def _hash_password(password: str, salt: str) -> str:
    # Simple salted SHA-256 hash (demo). For production, use bcrypt/argon2.
    payload = (salt + password).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _encode_password(password: str) -> str:
    salt = secrets.token_hex(8)
    digest = _hash_password(password, salt)
    return f"sha256${salt}${digest}"


def _verify_password(password: str, encoded: str) -> bool:
    if not encoded:
        return False
    if encoded.startswith("sha256$"):
        parts = encoded.split("$", 2)
        if len(parts) != 3:
            return False
        _algo, salt, digest = parts
        return _hash_password(password, salt) == digest
    # Backward compat with seeded plain passwords like "pass123"
    return secrets.compare_digest(password, encoded)


def _next_int_id(cursor, table: str, id_col: str) -> int:
    cursor.execute(f"SELECT COALESCE(MAX({id_col}), 0) + 1 FROM {table}")
    return int(cursor.fetchone()[0])


def create_client_user(email: str, password: str, full_name: str, company: str):
    """Business rule: signup always creates a CLIENT linked to a USER."""

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        ensure_user_constraints()

        cursor.execute("SELECT idUser FROM user WHERE email = %s LIMIT 1", (email,))
        if cursor.fetchone():
            return {"error": "email_exists"}

        new_id = _next_int_id(cursor, "user", "idUser")
        encoded = _encode_password(password)
        cursor.execute(
            "INSERT INTO user (idUser, email, motpass) VALUES (%s, %s, %s)",
            (new_id, email, encoded),
        )

        # Map "company" input to the existing domain field "adresse" (no schema change).
        cursor.execute(
            "INSERT INTO client (idClient, nom, adresse, telephone, idUser) VALUES (%s, %s, %s, %s, %s)",
            (new_id, full_name, company or "", "00000000", new_id),
        )

        conn.commit()
        return {
            "id": new_id,
            "email": email,
            "fullName": full_name,
            "company": company,
            "role": "client",
        }
    except mysql.connector.IntegrityError:
        conn.rollback()
        return {"error": "email_exists"}
    except Exception as exc:
        conn.rollback()
        return {"error": "db_error", "detail": str(exc)}
    finally:
        conn.close()


def authenticate_user(email: str, password: str):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        ensure_user_constraints()
        cursor.execute(
            "SELECT idUser, email, motpass FROM user WHERE email = %s LIMIT 1",
            (email,),
        )
        row = cursor.fetchone()
        if not row:
            return None
        if not _verify_password(password, row.get("motpass") or ""):
            return None

        user_id = int(row["idUser"])
        # Derive role + profile from domain tables.
        cursor.execute(
            "SELECT nom, adresse FROM client WHERE idUser = %s LIMIT 1",
            (user_id,),
        )
        client = cursor.fetchone()
        if client:
            return {
                "id": user_id,
                "email": row["email"],
                "fullName": client.get("nom") or "",
                "company": client.get("adresse") or "",
                "role": "client",
            }

        gerant = _fetch_gerant_by_user(cursor, user_id)
        if gerant:
            return {
                "id": user_id,
                "email": row["email"],
                "fullName": gerant.get("nom") if isinstance(gerant, dict) else gerant[0],
                "company": "",
                "role": "gerant",
            }

        # Fallback: credentials are valid but no domain row found.
        return {
            "id": user_id,
            "email": row["email"],
            "fullName": "",
            "company": "",
            "role": "client",
        }
    finally:
        conn.close()


def get_user_by_id(user_id: int):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        ensure_user_constraints()
        cursor.execute(
            "SELECT idUser, email FROM user WHERE idUser = %s LIMIT 1",
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None

        uid = int(row["idUser"])
        cursor.execute(
            "SELECT nom, adresse FROM client WHERE idUser = %s LIMIT 1",
            (uid,),
        )
        client = cursor.fetchone()
        if client:
            return {
                "id": uid,
                "email": row["email"],
                "fullName": client.get("nom") or "",
                "company": client.get("adresse") or "",
                "role": "client",
            }

        gerant = _fetch_gerant_by_user(cursor, uid)
        if gerant:
            return {
                "id": uid,
                "email": row["email"],
                "fullName": gerant.get("nom") if isinstance(gerant, dict) else gerant[0],
                "company": "",
                "role": "gerant",
            }

        return {
            "id": uid,
            "email": row["email"],
            "fullName": "",
            "company": "",
            "role": "client",
        }
    finally:
        conn.close()


def update_user_profile(user_id: int, full_name: str, company: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Update domain tables only.
        cursor.execute("SELECT idClient FROM client WHERE idUser = %s LIMIT 1", (user_id,))
        if cursor.fetchone():
            cursor.execute(
                "UPDATE client SET nom = %s, adresse = %s WHERE idUser = %s",
                (full_name, company, user_id),
            )
        else:
            if _gerant_has_user_column(cursor):
                cursor.execute("SELECT idGerant FROM gerant WHERE idUser = %s LIMIT 1", (user_id,))
                if cursor.fetchone():
                    cursor.execute(
                        "UPDATE gerant SET nom = %s WHERE idUser = %s",
                        (full_name, user_id),
                    )
            else:
                cursor.execute(
                    "SELECT idGerant FROM gerant WHERE idGerant = %s LIMIT 1", (user_id,)
                )
                if cursor.fetchone():
                    cursor.execute(
                        "UPDATE gerant SET nom = %s WHERE idGerant = %s",
                        (full_name, user_id),
                    )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()

if __name__ == "__main__":
    init_db()
