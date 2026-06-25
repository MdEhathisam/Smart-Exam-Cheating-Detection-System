import time

# In-memory OTP storage (use Redis in production)
# Format: {mobile: {"otp": code, "timestamp": time, "attempts": count}}
otp_store = {}

OTP_EXPIRATION_SECONDS = 600  # 10 minutes
MAX_OTP_ATTEMPTS = 3


def generate_otp(mobile):
    """Generate OTP for mobile number"""
    import random
    
    otp = random.randint(100000, 999999)
    current_time = time.time()
    
    otp_store[mobile] = {
        "otp": otp,
        "timestamp": current_time,
        "attempts": 0
    }
    
    return otp


def verify_otp(mobile, entered_otp):
    """Verify OTP for mobile number"""
    if mobile not in otp_store:
        return False
    
    otp_data = otp_store[mobile]
    current_time = time.time()
    
    # Check if OTP has expired
    if current_time - otp_data["timestamp"] > OTP_EXPIRATION_SECONDS:
        del otp_store[mobile]
        return False
    
    # Check attempt limit
    if otp_data["attempts"] >= MAX_OTP_ATTEMPTS:
        del otp_store[mobile]
        return False
    
    # Check if OTP matches
    try:
        entered_otp_int = int(entered_otp)
    except ValueError:
        otp_data["attempts"] += 1
        return False
    
    if otp_data["otp"] == entered_otp_int:
        # OTP verified successfully
        del otp_store[mobile]
        return True
    else:
        # Increment attempts
        otp_data["attempts"] += 1
        return False


def get_otp_expiration_time(mobile):
    """Get remaining time for OTP expiration"""
    if mobile not in otp_store:
        return 0
    
    otp_data = otp_store[mobile]
    elapsed = time.time() - otp_data["timestamp"]
    remaining = max(0, OTP_EXPIRATION_SECONDS - elapsed)
    
    return int(remaining)


def cleanup_expired_otps():
    """Remove expired OTPs from store"""
    current_time = time.time()
    expired_mobiles = [
        mobile for mobile, data in otp_store.items()
        if current_time - data["timestamp"] > OTP_EXPIRATION_SECONDS
    ]
    
    for mobile in expired_mobiles:
        del otp_store[mobile]
    
    return len(expired_mobiles)
