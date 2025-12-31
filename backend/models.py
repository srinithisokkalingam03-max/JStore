from pydantic import BaseModel, EmailStr
from typing import List, Optional
from datetime import datetime

class Product(BaseModel):
    name: str
    price: float
    image: str   # image URL
    description: str = ""
    category: str = ""

class CartItem(BaseModel):
    product_id: str
    qty: int

class Address(BaseModel):
    fullName: str
    phone: str
    email: str  # Add email field
    addressLine1: str
    addressLine2: str = ""
    city: str
    state: str
    pincode: str

class OrderItem(BaseModel):
    id: str
    name: str
    price: float
    quantity: int
    image: str

class Order(BaseModel):
    orderId: str
    date: str
    time: str
    items: List[OrderItem]
    total: float
    address: Address
    paymentMethod: str
    status: str
    upiId: Optional[str] = None
    confirmationMessage: Optional[str] = None  # Add confirmation message
    paymentConfirmedAt: Optional[str] = None  # Add payment confirmation timestamp

class NotificationRequest(BaseModel):
    orderId: str
    email: str
    phone: str
    customerName: str
    total: float

class ConfirmationMessage(BaseModel):
    orderId: str
    customerName: str
    customerEmail: str
    customerPhone: str
    message: str
    timestamp: str
    orderTotal: float

class PaymentVerification(BaseModel):
    orderId: str
    customerName: str
    customerPhone: str
    amount: float
    paymentMessage: str  # Message sent by customer
    verified: bool = False
    verifiedBy: Optional[str] = None
    verifiedAt: Optional[str] = None
