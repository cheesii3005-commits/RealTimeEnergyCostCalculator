from database import SessionLocal
from models import Customer

def insert_customer():
    db = SessionLocal()
    customer = Customer(
        id=1,
        name="Shell Residential",
        region_id=1  # Make sure region with ID 1 exists!
    )
    db.add(customer)
    db.commit()
    print("✅ Customer inserted.")

if __name__ == "__main__":
    insert_customer()
