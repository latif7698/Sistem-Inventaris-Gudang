from sqlalchemy import text

from app.db.session import SessionLocal

def fix_sequence():
    print(" Memperbaiki mesin penghitung ID (Sequence) PostgreSQL...")
    db = SessionLocal()
    try:
        query = text("SELECT setval('inventory_id_seq', (SELECT MAX(id) FROM inventory));")
        db.execute(query)
        db.commit()
        print("PENYEMBUHAN SUKSES! Mesin penghitung sudah normal kembali!")
    except Exception as e:
        print(f" Gagal: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    fix_sequence()
