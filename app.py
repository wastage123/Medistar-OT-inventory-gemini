import streamlit as st
from datetime import datetime, timedelta
from supabase import create_client, Client

# Set up mobile-friendly page config
st.set_page_config(page_title="Medical Inventory Tracker", page_icon="🏥", layout="centered")

# 1. Database Connection Configuration
# (In production, these should be securely stored in Streamlit Secrets)
SUPABASE_URL = st.secrets.get("SUPABASE_URL", "YOUR_SUPABASE_URL_HERE")
SUPABASE_KEY = st.secrets.get("SUPABASE_KEY", "YOUR_SUPABASE_KEY_HERE")
ADMIN_PASSWORD = st.secrets.get("ADMIN_PASSWORD", "SuperSecretAdmin123")

@st.cache_resource
def init_connection():
    return create_client(SUPABASE_URL, SUPABASE_KEY)

try:
    supabase: Client = init_connection()
except Exception as e:
    st.error("Database connection failed. Please check your credentials.")

# --- HELPER FUNCTIONS ---
def fetch_inventory():
    res = supabase.table("inventory").select("*").order("product_name").execute()
    return res.data

def fetch_logs():
    res = supabase.table("audit_logs").select("*").order("created_at", desc=True).execute()
    return res.data

def log_action(action, product, details, user):
    supabase.table("audit_logs").insert({
        "action_type": action,
        "product_name": product,
        "details": details,
        "performed_by": user
    }).execute()

# --- UI HEADER ---
st.title("🏥 Nursing Inventory Portal")
st.write("Real-time central medical stock management.")

# --- EXPIRY NOTIFICATIONS (Visible to everyone) ---
st.subheader("⚠️ Expiry Alerts")
inventory_data = fetch_inventory()
today = datetime.today().date()
thirty_days_later = today + timedelta(days=30)

expired_count = 0
expiring_soon_count = 0

for item in inventory_data:
    exp_date = datetime.strptime(item['expiry_date'], "%Y-%m-%d").date()
    if exp_date <= today:
        st.error(f"🚨 **EXPIRED:** {item['product_name']} (Qty: {item['quantity']}) expired on {exp_date}")
        expired_count += 1
    elif today < exp_date <= thirty_days_later:
        st.warning(f"⚠️ **Expiring Soon:** {item['product_name']} (Qty: {item['quantity']}) expires on {exp_date}")
        expiring_soon_count += 1

if expired_count == 0 and expiring_soon_count == 0:
    st.success("✅ All stock is well within expiry dates.")

st.markdown("---")

# --- ROLE SELECTION ---
role = st.radio("Select Space:", ["Staff Portal", "Admin Dashboard"], horizontal=True)

# ==================== STAFF PORTAL ====================
if role == "Staff Portal":
    st.header("📋 Staff Operations")
    nurse_name = st.text_input("Enter Your Name/ID:", placeholder="e.g., Nurse Clara")
    
    if nurse_name:
        operation = st.selectbox("What do you want to do?", ["Update / Add Product", "View Current Stock"])
        
        if operation == "Update / Add Product":
            with st.form("product_form", clear_on_submit=True):
                p_name = st.text_input("Product Name:").strip().upper()
                p_qty = st.number_input("Current Quantity:", min_value=0, step=1)
                p_expiry = st.date_input("Expiry Date:")
                submit = st.form_submit_button("Save to Central Database")
                
                if submit:
                    if not p_name:
                        st.error("Product Name cannot be blank!")
                    else:
                        # Check if product exists
                        existing = supabase.table("inventory").select("*").eq("product_name", p_name).execute()
                        
                        if existing.data:
                            # Update existing record
                            old_qty = existing.data[0]['quantity']
                            supabase.table("inventory").update({
                                "quantity": p_qty,
                                "expiry_date": str(p_expiry),
                                "updated_by": nurse_name,
                                "updated_at": "now()"
                            }).eq("product_name", p_name).execute()
                            
                            log_action("UPDATE", p_name, f"Qty updated from {old_qty} to {p_qty}. Expiry: {p_expiry}", nurse_name)
                            st.success(f"Successfully updated {p_name}!")
                        else:
                            # Insert new record
                            supabase.table("inventory").insert({
                                "product_name": p_name,
                                "quantity": p_qty,
                                "expiry_date": str(p_expiry),
                                "updated_by": nurse_name
                            }).execute()
                            
                            log_action("ADD", p_name, f"Initial addition. Qty: {p_qty}, Expiry: {p_expiry}", nurse_name)
                            st.success(f"Successfully added new product: {p_name}!")
                            
        elif operation == "View Current Stock":
            st.subheader("Current Live Stock View")
            if inventory_data:
                st.dataframe(inventory_data, use_container_width=True)
            else:
                st.info("No items found in database.")
    else:
        st.info("👉 Please enter your name above to begin updating stock.")

# ==================== ADMIN DASHBOARD ====================
elif role == "Admin Dashboard":
    st.header("🔒 Admin Security Lock")
    password_input = st.text_input("Enter Admin Password:", type="password")
    
    if password_input == ADMIN_PASSWORD:
        st.success("Access Granted.")
        
        tab1, tab2 = st.tabs(["📊 Day-wise Audit Logs", "⚙️ Inventory Management"])
        
        with tab1:
            st.subheader("Complete System Modifications Log (Un-deletable by Staff)")
            logs = fetch_logs()
            if logs:
                st.dataframe(logs, use_container_width=True)
            else:
                st.info("No modifications logged yet.")
                
        with tab2:
            st.subheader("Danger Zone: Delete Records")
            if inventory_data:
                # Convert items to a list for a dropdown
                item_list = [item['product_name'] for item in inventory_data]
                item_to_delete = st.selectbox("Select product to completely delete:", ["-- Select Item --"] + item_list)
                
                if item_to_delete != "-- Select Item --":
                    confirm_delete = st.button(f"Permanently Delete {item_to_delete}")
                    if confirm_delete:
                        # Log deletion first
                        log_action("DELETE", item_to_delete, "Product completely removed from active inventory by Admin.", "Admin")
                        # Delete from inventory
                        supabase.table("inventory").delete().eq("product_name", item_to_delete).execute()
                        st.success(f"Removed {item_to_delete} from live stock.")
                        st.rerun()
            else:
                st.info("No products available to remove.")
    elif password_input:
        st.error("Incorrect Password. Entry Denied.")