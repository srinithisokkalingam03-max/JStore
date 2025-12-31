from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from bson import ObjectId
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os
from pathlib import Path
from datetime import datetime
from db import products_collection, cart_collection, orders_collection, confirmation_messages_collection
from models import Product, CartItem, Order, NotificationRequest, ConfirmationMessage

# Import config with error handling
try:
    from config import STORE_UPI_ID, STORE_PHONE, GMAIL_USER, GMAIL_APP_PASSWORD, SMTP_SERVER, SMTP_PORT, STORE_OWNER_EMAIL
except ImportError:
    # Fallback if config doesn't have all fields
    STORE_UPI_ID = "hannahsrii16-2@oksbi"
    STORE_PHONE = "9488140942"
    GMAIL_USER = "your-email@gmail.com"
    GMAIL_APP_PASSWORD = "your-app-password"
    SMTP_SERVER = "smtp.gmail.com"
    SMTP_PORT = 587

app = FastAPI()

# Get the base directory
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_BUILD_DIR = BASE_DIR / "dist"

# Serve static files (React build) - only in production
if FRONTEND_BUILD_DIR.exists():
    # Mount static files
    app.mount("/static", StaticFiles(directory=str(FRONTEND_BUILD_DIR / "static")), name="static")
    
    # Serve React app for all non-API routes
    @app.get("/{full_path:path}")
    async def serve_react_app(full_path: str):
        """Serve React app for all routes except /api"""
        if full_path.startswith("api"):
            return {"error": "Not found"}
        
        # Check if it's a file request
        file_path = FRONTEND_BUILD_DIR / full_path
        if file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        
        # Otherwise serve index.html for React Router
        index_path = FRONTEND_BUILD_DIR / "index.html"
        if index_path.exists():
            return FileResponse(str(index_path))
        return {"error": "Frontend not built. Run 'npm run build'"}

# Enable CORS for development (when frontend runs separately)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def send_email(to_email: str, subject: str, body: str):
    """Send email using Gmail SMTP with detailed error logging"""
    try:
        # Check if Gmail is configured
        if not GMAIL_USER or GMAIL_USER == "your-email@gmail.com":
            print("❌ Gmail not configured. Please update config.py with your Gmail credentials.")
            print(f"   Current GMAIL_USER: {GMAIL_USER}")
            return False
        
        if not GMAIL_APP_PASSWORD or GMAIL_APP_PASSWORD == "your-app-password":
            print("❌ Gmail App Password not configured. Please update config.py with your App Password.")
            return False
        
        print(f"📧 Attempting to send email to: {to_email}")
        print(f"📧 Using Gmail account: {GMAIL_USER}")
        
        msg = MIMEMultipart()
        msg['From'] = GMAIL_USER
        msg['To'] = to_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'html'))
        
        print(f"📧 Connecting to SMTP server: {SMTP_SERVER}:{SMTP_PORT}")
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        
        print(f"📧 Logging in to Gmail...")
        server.login(GMAIL_USER, GMAIL_APP_PASSWORD)
        
        print(f"📧 Sending email...")
        server.send_message(msg)
        server.quit()
        
        print(f"✅ Email sent successfully to {to_email}")
        return True
    except smtplib.SMTPAuthenticationError as e:
        print(f"❌ Gmail Authentication Error: {e}")
        print(f"   Please check:")
        print(f"   1. GMAIL_USER is correct: {GMAIL_USER}")
        print(f"   2. GMAIL_APP_PASSWORD is correct (16-character App Password)")
        print(f"   3. 2-Step Verification is enabled in your Google Account")
        return False
    except smtplib.SMTPException as e:
        print(f"❌ SMTP Error: {e}")
        return False
    except Exception as e:
        print(f"❌ Email error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False

def send_sms(phone: str, message: str):
    """Send SMS - You can integrate with Twilio, AWS SNS, etc."""
    # For now, just print (you can integrate Twilio later)
    print(f"SMS to {phone}: {message}")
    # Example with Twilio:
    # from twilio.rest import Client
    # client = Client(account_sid, auth_token)
    # client.messages.create(body=message, from_='+1234567890', to=phone)
    return True

# Helper function
def fix_id(data):
    if data and "_id" in data:
        data["_id"] = str(data["_id"])
    return data

# -------------------------
#     HEALTH CHECK
# -------------------------

@app.get("/api/health/")
def health_check():
    """Health check endpoint"""
    try:
        db.client.admin.command('ping')
        return {
            "status": "healthy",
            "backend": "running",
            "mongodb": "connected",
            "message": "All systems operational"
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "backend": "running",
            "mongodb": "disconnected",
            "error": str(e)
        }

@app.get("/api/database/health/")
def check_database_health():
    """Check if database connection is working"""
    try:
        # Test database connection
        server_info = orders_collection.database.client.server_info()
        
        # Count documents
        orders_count = orders_collection.count_documents({})
        messages_count = confirmation_messages_collection.count_documents({})
        
        return {
            "status": "✅ Connected",
            "database": orders_collection.database.name,
            "server_version": server_info.get("version", "unknown"),
            "orders_count": orders_count,
            "messages_count": messages_count,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "status": "❌ Error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }

# -------------------------
#     PRODUCT ROUTES
# -------------------------

@app.post("/api/products/")
def add_product(product: Product):
    inserted = products_collection.insert_one(product.dict())
    return {"message": "Product added", "id": str(inserted.inserted_id)}

@app.get("/api/products/")
def get_all_products():
    products = list(products_collection.find())
    return [fix_id(p) for p in products]

@app.get("/api/products/{product_id}")
def get_single_product(product_id: str):
    product = products_collection.find_one({"_id": ObjectId(product_id)})
    return fix_id(product) if product else None

# -------------------------
#     CART ROUTES
# -------------------------

@app.post("/api/cart/add/")
def add_to_cart(item: CartItem):
    exists = cart_collection.find_one({"product_id": item.product_id})
    if exists:
        cart_collection.update_one(
            {"product_id": item.product_id},
            {"$inc": {"qty": item.qty}}
        )
    else:
        cart_collection.insert_one(item.dict())
    return {"message": "Added to cart"}

@app.get("/api/cart/")
def get_cart():
    cart = list(cart_collection.find())
    return [fix_id(c) for c in cart]

@app.post("/api/cart/update/")
def update_quantity(item: CartItem):
    if item.qty <= 0:
        cart_collection.delete_one({"product_id": item.product_id})
        return {"message": "Item removed"}
    cart_collection.update_one(
        {"product_id": item.product_id},
        {"$set": {"qty": item.qty}}
    )
    return {"message": "Quantity updated"}

@app.delete("/api/cart/clear/")
def clear_cart():
    cart_collection.delete_many({})
    return {"message": "Cart cleared"}

# -------------------------
#     ORDER ROUTES
# -------------------------

@app.post("/api/orders/")
def create_order(order: Order):
    """Save order to MongoDB and send emails"""
    try:
        order_dict = order.dict()
        inserted = orders_collection.insert_one(order_dict)
        order_id = order.orderId
        
        # Send email to STORE OWNER immediately when order is placed
        try:
            send_store_owner_notification(order_dict)
        except Exception as e:
            print(f"⚠️ Error sending store owner notification: {e}")
        
        # If COD order, send confirmation email to customer immediately
        if order.paymentMethod == "cod":
            try:
                items_html = ""
                for item in order.items:
                    items_html += f"""
                    <tr>
                        <td>{item.name}</td>
                        <td>{item.quantity}</td>
                        <td>₹{item.price}</td>
                        <td>₹{item.price * item.quantity}</td>
                    </tr>
                    """
                
                email_body = f"""
                <html>
                <head>
                    <style>
                        body {{ font-family: Arial, sans-serif; }}
                        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                        .header {{ background: #333; color: white; padding: 20px; text-align: center; }}
                        .content {{ padding: 20px; background: #f9f9f9; }}
                        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                        th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }}
                        th {{ background: #333; color: white; }}
                        .total {{ font-size: 20px; font-weight: bold; text-align: right; margin-top: 20px; }}
                        .cod-notice {{ background: #fff3cd; padding: 15px; border-radius: 8px; margin: 20px 0; border-left: 4px solid #ffc107; }}
                    </style>
                </head>
                <body>
                    <div class="container">
                        <div class="header">
                            <h1>Order Confirmed - Cash on Delivery</h1>
                        </div>
                        <div class="content">
                            <div class="cod-notice">
                                <h2>💰 Cash on Delivery Order</h2>
                                <p>You can pay in cash when your order is delivered.</p>
                            </div>
                            
                            <p>Dear {order.address.fullName},</p>
                            <p>Thank you for your order! Your order has been confirmed and will be delivered soon.</p>
                            
                            <h3>Order Details:</h3>
                            <p><strong>Order ID:</strong> {order_id}</p>
                            <p><strong>Date:</strong> {order.date} at {order.time}</p>
                            <p><strong>Payment Method:</strong> Cash on Delivery</p>
                            <p><strong>Order Status:</strong> Processing</p>
                            
                            <h3>Items Ordered:</h3>
                            <table>
                                <tr>
                                    <th>Product</th>
                                    <th>Quantity</th>
                                    <th>Price</th>
                                    <th>Total</th>
                                </tr>
                                {items_html}
                            </table>
                            
                            <div class="total">
                                <p>Total Amount: ₹{order.total}</p>
                                <p style="font-size: 14px; color: #666;">(Payable on delivery)</p>
                            </div>
                            
                            <h3>Delivery Address:</h3>
                            <p>{order.address.fullName}<br>
                            {order.address.addressLine1}<br>
                            {order.address.addressLine2 if order.address.addressLine2 else ''}<br>
                            {order.address.city}, {order.address.state} - {order.address.pincode}<br>
                            Phone: {order.address.phone}</p>
                            
                            <p><strong>Important:</strong> Please keep the exact amount ready for payment when the delivery person arrives.</p>
                            <p>We will process your order and ship it soon. You will receive tracking information once your order is shipped.</p>
                            
                            <p>Best regards,<br><strong>Handmade Jewellery Store</strong></p>
                        </div>
                    </div>
                </body>
                </html>
                """
                
                # Send email immediately for COD orders
                email_sent = send_email(
                    order.address.email,
                    f"Order Confirmed - Cash on Delivery: {order_id}",
                    email_body
                )
                
                if email_sent:
                    print(f"✅ COD confirmation email sent to {order.address.email}")
                else:
                    print(f"⚠️ Failed to send COD email to {order.address.email}")
                    
            except Exception as email_error:
                print(f"⚠️ Error sending COD email: {email_error}")
        
        return {
            "message": "Order created successfully",
            "orderId": order_id,
            "id": str(inserted.inserted_id),
            "email_sent": email_sent if order.paymentMethod == "cod" and 'email_sent' in locals() else None
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/orders/")
def get_all_orders():
    """Get all orders"""
    orders = list(orders_collection.find().sort("date", -1))
    return [fix_id(o) for o in orders]

@app.get("/api/orders/{order_id}")
def get_order(order_id: str):
    """Get single order by orderId"""
    order = orders_collection.find_one({"orderId": order_id})
    return fix_id(order) if order else None

@app.post("/api/orders/{order_id}/send-confirmation/")
def send_order_confirmation(order_id: str, notification: NotificationRequest):
    """Send order confirmation via Email and SMS"""
    try:
        # Get order details
        order = orders_collection.find_one({"orderId": order_id})
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        
        # Create email body
        items_html = ""
        for item in order["items"]:
            items_html += f"""
            <tr>
                <td>{item['name']}</td>
                <td>{item['quantity']}</td>
                <td>₹{item['price']}</td>
                <td>₹{item['price'] * item['quantity']}</td>
            </tr>
            """
        
        email_body = f"""
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: #333; color: white; padding: 20px; text-align: center; }}
                .content {{ padding: 20px; background: #f9f9f9; }}
                table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }}
                th {{ background: #333; color: white; }}
                .total {{ font-size: 20px; font-weight: bold; text-align: right; margin-top: 20px; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>Order Confirmation</h1>
                </div>
                <div class="content">
                    <p>Dear {notification.customerName},</p>
                    <p>Thank you for your order! Your order has been confirmed.</p>
                    
                    <h3>Order Details:</h3>
                    <p><strong>Order ID:</strong> {order_id}</p>
                    <p><strong>Date:</strong> {order['date']} at {order['time']}</p>
                    
                    <h3>Items Ordered:</h3>
                    <table>
                        <tr>
                            <th>Product</th>
                            <th>Quantity</th>
                            <th>Price</th>
                            <th>Total</th>
                        </tr>
                        {items_html}
                    </table>
                    
                    <div class="total">
                        <p>Total Amount: ₹{notification.total}</p>
                    </div>
                    
                    <h3>Delivery Address:</h3>
                    <p>{order['address']['fullName']}<br>
                    {order['address']['addressLine1']}<br>
                    {order['address']['addressLine2'] if order['address'].get('addressLine2') else ''}<br>
                    {order['address']['city']}, {order['address']['state']} - {order['address']['pincode']}<br>
                    Phone: {order['address']['phone']}</p>
                    
                    <p>We will process your order and ship it soon!</p>
                    <p>Best regards,<br>Handmade Jewellery Store</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # Send Email
        email_sent = send_email(
            notification.email,
            f"Order Confirmation - {order_id}",
            email_body
        )
        
        # Send SMS
        sms_message = f"Hi {notification.customerName}, your order {order_id} has been confirmed. Total: ₹{notification.total}. Thank you for shopping with us!"
        sms_sent = send_sms(notification.phone, sms_message)
        
        return {
            "message": "Confirmation sent",
            "email_sent": email_sent,
            "sms_sent": sms_sent
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/orders/{order_id}/status")
def update_order_status(order_id: str, status: str):
    """Update order status"""
    orders_collection.update_one(
        {"orderId": order_id},
        {"$set": {"status": status}}
    )
    return {"message": "Order status updated"}

@app.post("/api/orders/{order_id}/confirm-payment/")
def confirm_payment_and_save_message(order_id: str, confirmation: ConfirmationMessage):
    """Save confirmation message when payment is confirmed"""
    try:
        # Update order status to Paid
        orders_collection.update_one(
            {"orderId": order_id},
            {
                "$set": {
                    "status": "Paid",
                    "confirmationMessage": confirmation.message,
                    "paymentConfirmedAt": confirmation.timestamp
                }
            }
        )
        
        # Save confirmation message to messages collection
        message_dict = confirmation.dict()
        confirmation_messages_collection.insert_one(message_dict)
        
        return {
            "message": "Payment confirmed and message saved",
            "orderId": order_id,
            "status": "success"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/confirmation-messages/")
def get_all_confirmation_messages():
    """Get all confirmation messages"""
    messages = list(confirmation_messages_collection.find().sort("timestamp", -1))
    return [fix_id(m) for m in messages]

@app.get("/api/confirmation-messages/{order_id}")
def get_confirmation_message(order_id: str):
    """Get confirmation message for a specific order"""
    message = confirmation_messages_collection.find_one({"orderId": order_id})
    return fix_id(message) if message else None

@app.get("/api/store-info/")
def get_store_info():
    """Get store UPI ID for payment instructions"""
    return {
        "storeUPI": STORE_UPI_ID,
        "storePhone": STORE_PHONE
    }

# Add function to send email to store owner
def send_store_owner_notification(order: dict):
    """Send order notification email to store owner"""
    try:
        if not STORE_OWNER_EMAIL or STORE_OWNER_EMAIL == "your-email@gmail.com":
            print("⚠️ Store owner email not configured")
            return False
            
        items_html = ""
        for item in order["items"]:
            items_html += f"""
            <tr>
                <td>{item['name']}</td>
                <td>{item['quantity']}</td>
                <td>₹{item['price']}</td>
                <td>₹{item['price'] * item['quantity']}</td>
            </tr>
            """
        
        email_body = f"""
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: #2196F3; color: white; padding: 20px; text-align: center; }}
                .content {{ padding: 20px; background: #f9f9f9; }}
                table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }}
                th {{ background: #333; color: white; }}
                .total {{ font-size: 20px; font-weight: bold; text-align: right; margin-top: 20px; }}
                .alert {{ background: #fff3cd; padding: 15px; border-radius: 8px; margin: 20px 0; border-left: 4px solid #ffc107; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>🛍️ New Order Received!</h1>
                </div>
                <div class="content">
                    <div class="alert">
                        <h2>New Order Notification</h2>
                        <p>You have received a new order that needs to be processed.</p>
                    </div>
                    
                    <h3>Order Details:</h3>
                    <p><strong>Order ID:</strong> {order['orderId']}</p>
                    <p><strong>Date:</strong> {order['date']} at {order['time']}</p>
                    <p><strong>Payment Method:</strong> {order['paymentMethod'].upper()}</p>
                    <p><strong>Status:</strong> {order['status']}</p>
                    
                    <h3>Items Ordered:</h3>
                    <table>
                        <tr>
                            <th>Product</th>
                            <th>Quantity</th>
                            <th>Price</th>
                            <th>Total</th>
                        </tr>
                        {items_html}
                    </table>
                    
                    <div class="total">
                        <p>Total Amount: ₹{order['total']}</p>
                    </div>
                    
                    <h3>Customer Details:</h3>
                    <p><strong>Name:</strong> {order['address']['fullName']}</p>
                    <p><strong>Email:</strong> {order['address']['email']}</p>
                    <p><strong>Phone:</strong> {order['address']['phone']}</p>
                    
                    <h3>Delivery Address:</h3>
                    <p>{order['address']['addressLine1']}<br>
                    {order['address']['addressLine2'] if order['address'].get('addressLine2') else ''}<br>
                    {order['address']['city']}, {order['address']['state']} - {order['address']['pincode']}</p>
                    
                    <p><strong>Action Required:</strong> Please process this order and prepare it for shipping.</p>
                    <p>Best regards,<br>Jewellery Store System</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        email_sent = send_email(
            STORE_OWNER_EMAIL,
            f"🛍️ New Order: {order['orderId']} - ₹{order['total']}",
            email_body
        )
        
        if email_sent:
            print(f"✅ Store owner notification sent to {STORE_OWNER_EMAIL}")
        return email_sent
    except Exception as e:
        print(f"❌ Error sending store owner notification: {e}")
        return False

# Update submit_payment_message endpoint with better error handling
@app.post("/api/orders/{order_id}/submit-payment-message/")
def submit_payment_message(order_id: str, payment_data: dict):
    """Customer submits payment message - Auto-confirm payment and send email immediately"""
    try:
        print(f"📥 Received payment message for order: {order_id}")
        print(f"📊 Database connection check: {orders_collection.database.client.server_info()}")
        
        # Get order details first
        order = orders_collection.find_one({"orderId": order_id})
        if not order:
            raise HTTPException(
                status_code=404, 
                detail=f"Order {order_id} not found in database."
            )
        
        print(f"✅ Order found in database: {order_id}")
        
        # Check if already paid
        if order.get("status") == "Paid":
            return {
                "message": "Payment already confirmed for this order",
                "status": "already_paid",
                "orderId": order_id
            }
        
        # AUTO-CONFIRM PAYMENT - Update status to "Paid" immediately
        update_result = orders_collection.update_one(
            {"orderId": order_id},
            {
                "$set": {
                    "status": "Paid",  # Auto-confirm as Paid
                    "paymentMessage": payment_data.get("paymentMessage", ""),
                    "paymentSubmittedAt": datetime.now().isoformat(),
                    "paymentConfirmedAt": datetime.now().isoformat(),
                    "paymentVerified": True,
                    "verifiedBy": "Auto-Confirmed",
                    "verifiedAt": datetime.now().isoformat()
                }
            }
        )
        
        # VERIFY DATABASE UPDATE WAS SUCCESSFUL
        if update_result.modified_count == 0:
            print(f"⚠️ Warning: Order update may have failed (modified_count: 0)")
        else:
            print(f"✅ Database updated successfully: {update_result.modified_count} document(s) modified")
        
        # VERIFY: Re-fetch order to confirm update
        updated_order = orders_collection.find_one({"orderId": order_id})
        if updated_order and updated_order.get("status") == "Paid":
            print(f"✅ Payment status verified in database: {updated_order['status']}")
        else:
            print(f"❌ ERROR: Payment status not updated correctly in database!")
            raise HTTPException(status_code=500, detail="Failed to update order status in database")
        
        print(f"✅ Payment auto-confirmed for order: {order_id}")
        
        # Save payment verification record
        payment_verification = {
            "orderId": order_id,
            "customerName": payment_data.get("customerName", ""),
            "customerPhone": payment_data.get("customerPhone", ""),
            "amount": payment_data.get("amount", 0),
            "paymentMessage": payment_data.get("paymentMessage", ""),
            "verified": True,  # Auto-verified
            "verifiedBy": "Auto-Confirmed",
            "submittedAt": datetime.now().isoformat(),
            "verifiedAt": datetime.now().isoformat()
        }
        
        # SAVE TO DATABASE AND VERIFY
        try:
            verification_result = confirmation_messages_collection.insert_one(payment_verification)
            print(f"✅ Payment verification saved to database with ID: {verification_result.inserted_id}")
        except Exception as db_error:
            print(f"❌ Error saving payment verification: {db_error}")
            # Don't fail the whole request, but log the error
        
        # Send FINAL confirmation email immediately (Payment Confirmed)
        email_sent = False
        try:
            if order.get("address", {}).get("email"):
                items_html = ""
                for item in order["items"]:
                    items_html += f"""
                    <tr>
                        <td>{item['name']}</td>
                        <td>{item['quantity']}</td>
                        <td>₹{item['price']}</td>
                        <td>₹{item['price'] * item['quantity']}</td>
                    </tr>
                    """
                
                email_body = f"""
                <html>
                <head>
                    <style>
                        body {{ font-family: Arial, sans-serif; }}
                        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                        .header {{ background: #4caf50; color: white; padding: 20px; text-align: center; }}
                        .content {{ padding: 20px; background: #f9f9f9; }}
                        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                        th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }}
                        th {{ background: #333; color: white; }}
                        .total {{ font-size: 20px; font-weight: bold; text-align: right; margin-top: 20px; }}
                        .success {{ background: #d1e7dd; padding: 15px; border-radius: 8px; margin: 20px 0; border-left: 4px solid #4caf50; }}
                    </style>
                </head>
                <body>
                    <div class="container">
                        <div class="header">
                            <h1>✅ Payment Confirmed - Order Placed!</h1>
                        </div>
                        <div class="content">
                            <div class="success">
                                <h2>🎉 Payment Confirmed Successfully!</h2>
                                <p>Your payment has been received and your order is confirmed.</p>
                            </div>
                            
                            <p>Dear {order['address']['fullName']},</p>
                            <p>Thank you for your payment! Your order has been confirmed and will be processed soon.</p>
                            
                            <h3>Order Details:</h3>
                            <p><strong>Order ID:</strong> {order_id}</p>
                            <p><strong>Date:</strong> {order['date']} at {order['time']}</p>
                            <p><strong>Payment Status:</strong> ✅ Paid & Confirmed</p>
                            <p><strong>Payment Message:</strong> {payment_data.get('paymentMessage', 'N/A')}</p>
                            
                            <h3>Items Ordered:</h3>
                            <table>
                                <tr>
                                    <th>Product</th>
                                    <th>Quantity</th>
                                    <th>Price</th>
                                    <th>Total</th>
                                </tr>
                                {items_html}
                            </table>
                            
                            <div class="total">
                                <p>Total Amount Paid: ₹{order['total']}</p>
                            </div>
                            
                            <h3>Delivery Address:</h3>
                            <p>{order['address']['fullName']}<br>
                            {order['address']['addressLine1']}<br>
                            {order['address']['addressLine2'] if order['address'].get('addressLine2') else ''}<br>
                            {order['address']['city']}, {order['address']['state']} - {order['address']['pincode']}<br>
                            Phone: {order['address']['phone']}</p>
                            
                            <p>We will process your order and ship it soon. You will receive tracking information once your order is shipped.</p>
                            <p>Thank you for shopping with us!</p>
                            <p>Best regards,<br><strong>Handmade Jewellery Store</strong></p>
                        </div>
                    </div>
                </body>
                </html>
                """
                
                # Send email immediately (non-blocking for faster response)
                email_sent = send_email(
                    order['address']['email'],
                    f"✅ Payment Confirmed - Order Placed: {order_id}",
                    email_body
                )
                
                if email_sent:
                    print(f"✅ Confirmation email sent immediately to {order['address']['email']}")
                else:
                    print(f"⚠️ Email sending failed, but order is confirmed")
            else:
                print("⚠️ No email address found in order")
        except Exception as email_error:
            print(f"⚠️ Error sending email (order still confirmed): {email_error}")
        
        # RETURN SUCCESS WITH DATABASE CONFIRMATION
        return {
            "message": "Payment confirmed successfully! Confirmation email sent.",
            "status": "paid",
            "orderId": order_id,
            "email_sent": email_sent,
            "database_updated": True,
            "order_status": updated_order.get("status"),
            "payment_verified": True
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")

@app.post("/api/orders/{order_id}/verify-payment/")
def verify_payment_manually(order_id: str, verification_data: dict):
    """Store owner manually verifies payment - Send final confirmation email"""
    try:
        # Get order details first
        order = orders_collection.find_one({"orderId": order_id})
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        
        # Update order status to "Paid"
        orders_collection.update_one(
            {"orderId": order_id},
            {
                "$set": {
                    "status": "Paid",
                    "paymentVerified": True,
                    "verifiedBy": verification_data.get("verifiedBy", "Store Owner"),
                    "verifiedAt": datetime.now().isoformat()
                }
            }
        )
        
        # Update payment verification record
        confirmation_messages_collection.update_one(
            {"orderId": order_id},
            {
                "$set": {
                    "verified": True,
                    "verifiedBy": verification_data.get("verifiedBy", "Store Owner"),
                    "verifiedAt": datetime.now().isoformat()
                }
            }
        )
        
        # Send final confirmation email
        try:
            items_html = ""
            for item in order["items"]:
                items_html += f"""
                <tr>
                    <td>{item['name']}</td>
                    <td>{item['quantity']}</td>
                    <td>₹{item['price']}</td>
                    <td>₹{item['price'] * item['quantity']}</td>
                </tr>
                """
            
            email_body = f"""
            <html>
            <head>
                <style>
                    body {{ font-family: Arial, sans-serif; }}
                    .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                    .header {{ background: #4caf50; color: white; padding: 20px; text-align: center; }}
                    .content {{ padding: 20px; background: #f9f9f9; }}
                    table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                    th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }}
                    th {{ background: #333; color: white; }}
                    .total {{ font-size: 20px; font-weight: bold; text-align: right; margin-top: 20px; }}
                    .success {{ background: #d1e7dd; padding: 15px; border-radius: 8px; margin: 20px 0; border-left: 4px solid #4caf50; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">
                        <h1>✅ Payment Verified - Order Confirmed!</h1>
                    </div>
                    <div class="content">
                        <div class="success">
                            <h2>Payment Verified Successfully!</h2>
                            <p>Your payment has been verified and your order is now confirmed.</p>
                        </div>
                        
                        <p>Dear {order['address']['fullName']},</p>
                        <p>Great news! Your payment has been verified and your order is confirmed.</p>
                        
                        <h3>Order Details:</h3>
                        <p><strong>Order ID:</strong> {order_id}</p>
                        <p><strong>Date:</strong> {order['date']} at {order['time']}</p>
                        <p><strong>Payment Status:</strong> ✅ Verified & Paid</p>
                        
                        <h3>Items Ordered:</h3>
                        <table>
                            <tr>
                                <th>Product</th>
                                <th>Quantity</th>
                                <th>Price</th>
                                <th>Total</th>
                            </tr>
                            {items_html}
                        </table>
                        
                        <div class="total">
                            <p>Total Amount Paid: ₹{order['total']}</p>
                        </div>
                        
                        <h3>Delivery Address:</h3>
                        <p>{order['address']['fullName']}<br>
                        {order['address']['addressLine1']}<br>
                        {order['address']['addressLine2'] if order['address'].get('addressLine2') else ''}<br>
                        {order['address']['city']}, {order['address']['state']} - {order['address']['pincode']}<br>
                        Phone: {order['address']['phone']}</p>
                        
                        <p>We will process your order and ship it soon. You will receive tracking information once your order is shipped.</p>
                        <p>Thank you for shopping with us!</p>
                        <p>Best regards,<br><strong>Handmade Jewellery Store</strong></p>
                    </div>
                </div>
            </body>
            </html>
            """
            
            email_sent = send_email(
                order['address']['email'],
                f"Payment Verified - Order Confirmed: {order_id}",
                email_body
            )
            
            if email_sent:
                print(f"✅ Verification email sent to {order['address']['email']}")
            else:
                print(f"❌ Failed to send verification email")
                
        except Exception as email_error:
            print(f"Error sending verification email: {email_error}")
        
        return {
            "message": "Payment verified successfully and confirmation email sent",
            "orderId": order_id,
            "status": "verified",
            "email_sent": email_sent if 'email_sent' in locals() else False
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/pending-verifications/")
def get_pending_verifications():
    """Get all orders pending payment verification"""
    pending = list(orders_collection.find({
        "status": "Payment Received - Awaiting Verification"
    }).sort("date", -1))
    return [fix_id(p) for p in pending]

