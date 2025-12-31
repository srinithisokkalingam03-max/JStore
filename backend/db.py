from pymongo import MongoClient

# Local MongoDB
client = MongoClient("mongodb://localhost:27017/")

db = client["jewellery_store"]
products_collection = db["products"]
cart_collection = db["cart"]
orders_collection = db["orders"]
confirmation_messages_collection = db["confirmation_messages"]  # Add this
